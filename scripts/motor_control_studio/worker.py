"""Single owner of the GEM3 connection and its blocking client."""

from itertools import count
from queue import Empty, PriorityQueue
from time import monotonic

from PySide6.QtCore import QThread, Signal

from scripts.motor_control_client import Action, MotorControlClient, RequestError


RO_ID = dict(transport_core="A53_0", control_core="R5F_0", read_only=True, build_id="mbdl4-ro-1")


def candidate(info):
    if not RO_ID.keys() & info.keys():
        return False
    if info.get("read_only") is not True or not RO_ID.items() <= info.items():
        raise RequestError("A53 只读身份不匹配")
    if info.get("data_valid") is False:
        return True
    from .parameters import matched
    if (info.get("data_valid") is not True or info.get("external_outputs") is not False
            or info.get("mbdl4_control") is not True or info.get("dq_extension_id") != 0x41583501
            or not matched(info) or not info.get("boot") or not info.get("net_boot")
            or type(info.get("r5_frame")) is not int):
        raise RequestError("A53 控制器身份或参数无效")
    return True


def check_frame(identity, reply, previous):
    frame = reply.get("r5_frame")
    if (any(reply.get(k) != identity[k] for k in ("boot", "net_boot"))
            or type(frame) is not int or not 0 < (frame - previous) % 2**32 < 2**31):
        raise ConnectionError("R5F 数据失效，请重新握手")
    return frame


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
                readonly = candidate(identity)
                if readonly:
                    self.event.emit("waiting", None)
                    client.timeout = 0.35
                    while not identity["data_valid"]:
                        try:
                            if self._jobs.get(timeout=0.1)[2] == "disconnect":
                                return
                        except Empty:
                            pass
                        identity = client.request("version")
                        if not candidate(identity):
                            raise RequestError("A53 身份改变")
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
                    outputs = not readonly
                    if (expected_app != 0x41585207 or identity.get("external_outputs") is not outputs
                            or identity.get("pl_interface_id") != 0x41584205):
                        raise RequestError("MBDL4 驱动输出或 PL 版本不匹配")
                    from .parameters import matched
                    if not matched(identity):
                        raise RequestError("本地参数与控制器版本不匹配")
                    expected_app = 0x4158520d
                    client.timeout = 0.35
                elif identity.get("external_outputs") or identity.get("pl_interface_id") == 0x41584205:
                    raise RequestError("未识别的驱动输出工程")
                if (identity.get("protocol"), identity.get("schema"), identity.get("application_id")) != (1, 1, expected_app):
                    raise RequestError("候选身份或协议版本不匹配")
                if identity.get("hardware_profile") == 3 and identity.get("adc_schema") != 2:
                    raise RequestError("AN706 诊断版本不匹配")
                if readonly:
                    self.observe(client, identity)
                    return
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
            if identity.get("transport_core") == "A53_0":
                self.event.emit("invalid", None)
            message = str(error)
            if identity.get("mbdl4_control"):
                message = "通信中断，停机状态未确认。请检查独立急停。 " + message
            self.event.emit("error", message)
        finally:
            if transfer is not None:
                transfer.close()

    def observe(self, client, identity):
        frame = identity["r5_frame"]
        first = True
        deadline = monotonic() + 0.1
        while True:
            try:
                if monotonic() >= deadline:
                    raise Empty
                _, _, kind, args = self._jobs.get(timeout=max(0, deadline - monotonic()))
            except Empty:
                kind, args = "poll", ()
            if kind == "disconnect" or (kind == "command" and args[0] == Action.STOP):
                reply = client.command(Action.STOP)
                if reply["decision"] or reply["armed"] or reply["drive_status"] & 31:
                    raise ConnectionError("STOP 未确认")
                if kind == "disconnect":
                    return
                if len(args) == 5:
                    self.event.emit("an706-operation-reply", (args[4], "stop", reply))
                self.event.emit("reply", (Action.STOP, reply))
                continue
            if kind == "request" and args == ("diagnostics",):
                diag = client.request("diagnostics")
                if any(diag.get(k) != identity[k] for k in ("boot", "net_boot")):
                    raise ConnectionError("控制器已重启")
                self.event.emit("diagnostics", diag)
                continue
            if kind != "poll":
                self.event.emit("error", "A53 只读")
                continue
            sample = client.request("sample")
            frame = check_frame(identity, sample, frame)
            status = client.request("status")
            if any(status.get(k) != identity[k] for k in ("boot", "net_boot")):
                raise ConnectionError("控制器已重启")
            if first:
                self.event.emit("connected", identity)
                first = False
            self.event.emit("status", status)
            self.event.emit("sample", sample["sample"])
            self.event.emit("frame", frame)
            deadline = monotonic() + 0.1
