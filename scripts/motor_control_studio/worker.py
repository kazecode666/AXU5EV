"""Single owner of the GEM3 connection and its blocking client."""

from itertools import count
from queue import Empty, PriorityQueue
from time import monotonic

from PySide6.QtCore import QThread, Signal

from scripts.motor_control_client import Action, MotorControlClient, RequestError


class Connection(QThread):
    event = Signal(str, object)

    def __init__(self, host, port, parent=None):
        super().__init__(parent)
        self.host, self.port = host, port
        self._jobs = PriorityQueue()
        self._sequence = count()

    def submit(self, kind, *args):
        priority = 2
        if kind == "disconnect":
            priority = 0
        elif kind == "command" and args[0] == Action.STOP:
            priority = 1
        self._jobs.put((priority, next(self._sequence), kind, args))

    def run(self):
        transfer = None
        identity = {}
        try:
            with MotorControlClient(self.host, self.port, timeout=1.2) as client:
                identity = client.request("version")
                nominal = (identity.get("hardware_profile") == 3 and
                           identity.get("an706_nominal") is True)
                expected_app = 0x41585205
                if nominal:
                    qep = identity.get("qep_feedback")
                    if type(qep) is not bool:
                        raise RequestError("AN706 反馈能力标识无效")
                    expected_app = 0x41585207 if qep else 0x41585206
                if identity.get("t11_preview") is True:
                    if expected_app != 0x41585207 or identity.get("external_outputs") is not False:
                        raise RequestError("T11 输出状态不匹配")
                    expected_app = 0x41585208
                if identity.get("mbdl4_control") is True:
                    if (expected_app != 0x41585207 or identity.get("external_outputs") is not True
                            or identity.get("pl_interface_id") != 0x41584204):
                        raise RequestError("MBDL4 驱动输出或 PL 版本不匹配")
                    from .parameters import matched
                    if not matched(identity):
                        raise RequestError("本地参数与控制器版本不匹配")
                    expected_app = 0x4158520c
                    client.timeout = 0.35
                elif identity.get("external_outputs") or identity.get("pl_interface_id") == 0x41584204:
                    raise RequestError("未识别的驱动输出工程")
                if (identity.get("protocol"), identity.get("schema"), identity.get("application_id")) != (1, 1, expected_app):
                    raise RequestError("候选身份或协议版本不匹配")
                if identity.get("hardware_profile") == 3 and identity.get("adc_schema") != 2:
                    raise RequestError("AN706 诊断版本不匹配")
                self.event.emit("connected", identity)
                self.event.emit("status", client.request("status"))
                next_sample = monotonic()
                next_status = next_sample + 1
                operator = False
                stop_sequence = -1
                transfer_turn = False
                while True:
                    deadline = min(next_sample, next_status)
                    try:
                        wait = max(0, deadline - monotonic()) if transfer is None else 0
                        _, sequence, kind, args = self._jobs.get(timeout=wait)
                    except Empty:
                        kind = "poll"
                        args = ()

                    try:
                        if kind == "disconnect":
                            if identity.get("mbdl4_control"):
                                # A deliberate disconnect has priority over queued commands.
                                # The IRQ timeout remains active if the transport is lost.
                                try:
                                    client.command(Action.STOP)
                                except RequestError as error:
                                    self.event.emit("error", error.code)
                            return
                        if kind == "command":
                            if sequence < stop_sequence:
                                continue
                            action, mode, revision, values, *operation_ticket = args
                            if action == Action.STOP:
                                stop_sequence = sequence
                            if action == Action.ARM_MBDL4 and transfer is not None:
                                raise RequestError("请等待历史数据下载完成再准备驱动")
                            try:
                                reply = client.command(action, mode, revision, **values)
                            except RequestError:
                                if action == Action.STOP and identity.get("mbdl4_control"):
                                    raise ConnectionError("STOP 未确认，连接已关闭，请检查独立急停")
                                raise
                            if action == Action.ARM_MBDL4 and reply["decision"] == 0:
                                operator = True
                            elif action in (Action.PAUSE, Action.STOP) and identity.get("mbdl4_control"):
                                if action == Action.STOP and (reply["decision"] or reply["armed"]
                                                              or reply["drive_status"] & 31):
                                    raise ConnectionError("STOP 未确认，连接已关闭，请检查独立急停")
                                if reply["decision"] == 0 or not reply["armed"]:
                                    operator = False
                                next_status = monotonic()
                            if operation_ticket:
                                result = reply if reply["decision"] == 0 else {"error": "STOP_DENIED"}
                                self.event.emit("an706-operation-reply", (operation_ticket[0], "stop", result))
                                next_status = monotonic()
                            self.event.emit("reply", (action, reply))
                        elif kind == "an706-operation":
                            if sequence < stop_sequence:
                                continue
                            ticket, verb, *params = args
                            try:
                                data = client.request(verb, *params)
                            except RequestError as error:
                                data = {"error": error.code}
                            self.event.emit("an706-operation-reply", (ticket, verb, data))
                        elif kind == "request":
                            verb, *params = args
                            if verb == "calibration-gains" and sequence < stop_sequence:
                                continue
                            data = client.request(verb, *params)
                            topic = "trace" if verb.startswith("trace-") else verb
                            if verb == "calibration-gains":
                                if not data.get("staged"):
                                    raise RequestError("增益暂存未确认")
                                self.event.emit(topic, params)
                            else:
                                self.event.emit(topic, data)
                        elif kind == "download":
                            if operator or sequence < stop_sequence:
                                self.event.emit("download_error", "请停驱动后重新下载历史数据")
                            elif transfer is None:
                                transfer = client.download_steps(args[0])
                        else:
                            now = monotonic()
                            if transfer is not None and (transfer_turn or now < deadline):
                                transfer_turn = False
                                try:
                                    self.event.emit("progress", next(transfer))
                                except StopIteration as done:
                                    transfer = None
                                    self.event.emit("downloaded", done.value)
                                except (FileExistsError, PermissionError, RequestError) as error:
                                    transfer.close()
                                    transfer = None
                                    self.event.emit("download_error", str(error))
                            elif now >= next_sample:
                                try:
                                    self.event.emit("sample", client.sample())
                                except RequestError as error:
                                    if error.code != "NO_SAMPLE":
                                        raise
                                    self.event.emit("sample_gap", None)
                                next_sample = monotonic() + 0.1
                                transfer_turn = True
                            elif now >= next_status:
                                next_status = now + 1
                                state = client.request("drive-heartbeat" if operator else "status")
                                operator = operator and state["armed"]
                                self.event.emit("status", state)
                                transfer_turn = True
                    except RequestError as error:
                        self.event.emit("error", error.code)
        except (OSError, ValueError, KeyError, RequestError) as error:
            message = str(error)
            if identity.get("mbdl4_control"):
                message = "通信中断，停机状态未确认。请检查独立急停。 " + message
            self.event.emit("error", message)
        finally:
            if transfer is not None:
                transfer.close()
