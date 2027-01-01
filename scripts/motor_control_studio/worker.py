"""Single owner of the GEM3 connection and its blocking client."""

from itertools import count
from queue import Empty, PriorityQueue
from time import monotonic

from PySide6.QtCore import QThread, Signal

from scripts.motor_control_client import e4_firmware_matches, Action, Mode, MotorControlClient, RequestError
from .ch5 import CH5_MODE
from .e3_session import BUILD, E3Session, validate_identity
from .parameters import APP22_ID, APP23_ID, E4_APP, E4_BUILD, E4_PREVIOUS, E4_PL, config_for, matched


RO_ID = dict(transport_core="A53_0", control_core="R5F_0", read_only=True, build_id="mbdl4-ro-1")
E2_ID = dict(RO_ID, read_only=False, build_id="mbdl4-e2-1")
E4_ID = dict(E2_ID, build_id=E4_BUILD)
E4_HEARTBEAT = .080
E4_HANDSHAKE_SECONDS = 5.0
E4_WAIT_ERROR = "R5F 握手超时，请核对 R5F 启动及双核版本后重新连接"
_DISCONNECT, _STOP, _END, _PAUSE, _NORMAL, _DIAGNOSTICS = range(6)


def stop_unconfirmed(reply):
    return reply["decision"] or reply["armed"] or reply["drive_status"] & 31


def previous_e4(info):
    from .parameters import APP17, APP18, APP19, APP20, APP21
    if info.get("firmware_commit") in (APP17, APP18, APP19, APP20, APP21) and info.get("build_id") == E4_BUILD:
        return (info.get("application_id") == APP22_ID and info.get("e4_schema") == 8 and info.get("pl_interface_id") == E4_PL
                and matched(info))
    if info.get("build_id") != E4_PREVIOUS or not e4_firmware_matches(info, legacy=True):
        return False
    cfg = config_for(info)
    pair = (0x45344106, 0x45345004) if info["e4_schema"] == 6 else (0x45344107, 0x45345005)
    return ((info.get("application_id"), info.get("pl_interface_id")) == pair
            and info.get("hardware_profile") == 3 and info.get("adc_schema") == 2
            and info.get("pl_hash") == cfg["pl_hash"] and info.get("params") == cfg["fingerprint"])


def candidate(info):
    if info.get("build_id") == BUILD:
        validate_identity(info)
        return True
    if not RO_ID.keys() & info.keys():
        return False
    readonly = info.get("read_only")
    e4 = info.get("build_id") in (E4_BUILD, E4_PREVIOUS)
    expected = dict(E4_ID, build_id=info["build_id"]) if e4 else RO_ID if readonly else E2_ID
    if type(readonly) is not bool or not expected.items() <= info.items():
        raise RequestError("A53 构建身份不匹配")
    if info.get("data_valid") is False:
        return True
    if e4 and not previous_e4(info) and (info.get("build_id") != E4_BUILD or (info.get("e4_schema"), info.get("application_id")) not in ((8, APP22_ID), (9, APP23_ID), (10, E4_APP))
               or info.get("pl_interface_id") != E4_PL or info.get("hardware_profile") != 3):
        raise RequestError("E4 协议或 PL 身份不匹配")
    outputs = not readonly
    if (info.get("data_valid") is not True or info.get("external_outputs") is not outputs
            or info.get("mbdl4_control") is not True or info.get("dq_extension_id") != 0x41583501
            or not (matched(info) or previous_e4(info)) or not info.get("boot") or not info.get("net_boot")
            or type(info.get("r5_frame")) is not int):
        raise RequestError("A53 控制器身份或参数无效")
    return True


def ready_download(state):
    return (state.get("armed") and not state.get("stop_pending") and state.get("drive_status", 0) & 127 == 49
            and state.get("e4", {}).get("state") == 8 and not state["e4"].get("wait") and state["e4"].get("target") == 1)


def check_frame(identity, reply, previous):
    frame = reply.get("r5_frame")
    if (any(reply.get(k) != identity[k] for k in ("boot", "net_boot"))
            or type(frame) is not int or not 0 < (frame - previous) % 2**32 < 2**31):
        raise ConnectionError("R5F 数据失效，请重新握手")
    return frame


class ObservedClient(MotorControlClient):
    """Time the actual wire requests, including nested Trace transfers."""

    queued = bus_ticket = None
    last_tick = last_advance = None

    def request(self, verb, *args):
        started = monotonic()
        queued, self.queued = self.queued, None
        self.sent_at = self.received_at = None
        error = None
        try:
            reply = super().request(verb, *args)
            if verb == "sample":
                tick = reply["sample"].get("tick")
                if tick is not None and tick != self.last_tick:
                    self.last_tick, self.last_advance = tick, monotonic()
            return reply
        except (OSError, ValueError, KeyError, RequestError) as exc:
            error = f"{type(exc).__name__} {exc}"
            raise
        finally:
            self.publish("traffic", dict(
                id=self._request_id, verb=verb, action=args[0] if verb == "command" else None,
                command_args=list(args) if verb == "command" else None,
                bus_args=list(args) if verb == "an706-bus" else None, bus_ticket=self.bus_ticket,
                queued=queued if queued is not None else started, started=started,
                sent=self.sent_at, first_byte=self.first_byte, last_byte=self.last_byte,
                rx_bytes=self.rx_bytes, rx_reads=self.rx_reads,
                received=self.received_at, finished=monotonic(),
                tick=self.last_tick, advanced=self.last_advance, error=error))


class Connection(QThread):
    event = Signal(str, object)

    def __init__(self, host, port, parent=None):
        super().__init__(parent)
        self.host, self.port = host, port
        self._jobs = PriorityQueue()
        self._sequence = count()
        self._e4 = False
        self.e3 = E3Session(self.event.emit)

    def submit(self, kind, *args):
        if kind == "disconnect" or (kind == "command" and args[0] == Action.STOP):
            self.e3.interrupt(kind == "disconnect")
        if self.e3.active:
            return
        priority = _NORMAL
        if kind == "disconnect":
            priority = _DISCONNECT
        elif kind == "command" and args[0] == Action.STOP:
            priority = _STOP
        elif self._e4 and kind == "command" and args[0] in (Action.END, Action.PAUSE, Action.HALT, Action.PWM_OFF):
            priority = _END if args[0] == Action.END else _PAUSE
        elif kind == "request" and args == ("diagnostics",):
            priority = _DIAGNOSTICS
        self._jobs.put((priority, next(self._sequence), kind, args, monotonic()))

    def run(self):
        transfer = None
        identity = {}
        try:
            with ObservedClient(self.host, self.port, timeout=1.2) as client:
                client.publish = self.event.emit
                deadline = monotonic() + E4_HANDSHAKE_SECONDS
                identity = client.request("version")
                dual = candidate(identity)
                if dual:
                    build = identity["build_id"]
                    self.event.emit("waiting", build)
                    client.timeout = 0.35
                    while not identity["data_valid"]:
                        remaining = deadline - monotonic() if build in (E4_BUILD, E4_PREVIOUS) else .35
                        if remaining <= 0:
                            raise TimeoutError(E4_WAIT_ERROR)
                        try:
                            if self._jobs.get(timeout=min(.1, remaining))[2] == "disconnect":
                                return
                        except Empty:
                            pass
                        if build in (E4_BUILD, E4_PREVIOUS):
                            client.timeout = min(.35, deadline - monotonic())
                            if client.timeout <= 0:
                                raise TimeoutError(E4_WAIT_ERROR)
                        try:
                            identity = client.request("version")
                        except TimeoutError as error:
                            if build in (E4_BUILD, E4_PREVIOUS):
                                raise TimeoutError(E4_WAIT_ERROR) from error
                            raise
                        if build in (E4_BUILD, E4_PREVIOUS) and monotonic() >= deadline:
                            raise TimeoutError(E4_WAIT_ERROR)
                        if not candidate(identity) or identity["build_id"] != build:
                            raise RequestError("A53 身份改变")
                    client.timeout = .35
                if identity.get("build_id") == BUILD:
                    self.e3.serve(client, identity)
                    return
                e4 = identity.get("build_id") == E4_BUILD
                if e4 and identity["protection_source"] == "offline-only" and self.host != "127.0.0.1":
                    raise RequestError("离线夹具仅允许本机回环")
                if previous_e4(identity):
                    self.observe(client, dict(identity, read_only=True))
                    return
                readonly = dual and identity["read_only"]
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
                            or identity.get("pl_interface_id") != (E4_PL if e4 else 0x41584205)):
                        raise RequestError("MBDL4 驱动输出或 PL 版本不匹配")
                    if not matched(identity):
                        raise RequestError("本地参数与控制器版本不匹配")
                    expected_app = {8: APP22_ID, 9: APP23_ID, 10: E4_APP}[identity["e4_schema"]] if e4 else 0x4158520d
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
                state = client.request("status")
                if dual and (state["armed"] or state["drive_status"] & 31 or
                             e4 and (state["stop_pending"] or state["e4"]["state"] not in (0, 11))):
                    client.command(Action.STOP)
                    raise ConnectionError("新会话检测到驱动输出，请独立核对停机")
                self._e4 = e4
                self.event.emit("connected", identity)
                self.event.emit("status", state)
                next_sample = monotonic()
                next_status = next_sample + (.1 if e4 else 1)
                operator = False
                stop_sequence = -1
                exit_sequence = exit_priority = -1
                verify_exit = False
                sample_turn = False
                transfer_turn = False
                while True:
                    deadline = min(next_sample, next_status)
                    try:
                        wait = max(0, deadline - monotonic()) if transfer is None else 0
                        job = self._jobs.get(timeout=wait)
                        priority, sequence, kind, args, queued = job
                        if (kind == "command" and priority > _STOP and
                                sequence < exit_sequence and priority >= exit_priority):
                            if args[0] in (Action.SPEED_CONFIG, Action.POSITION_CONFIG):
                                self.event.emit("loop_cancelled", args[0])
                            continue
                        # Alternate due E4 samples with ordinary work under load.
                        poll_at = deadline if e4 and sample_turn else next_status
                        # E4 exits get the next slot after the in-flight request.
                        # Disconnect / STOP also preempt a pending idle readback.
                        if ((priority > _STOP and verify_exit) or
                                (priority >= _NORMAL and operator and monotonic() >= poll_at)):
                            self._jobs.put(job)
                            transfer_turn = False
                            raise Empty
                        sample_turn = True
                        client.queued = queued
                    except Empty:
                        kind = "poll"
                        args = ()

                    try:
                        if kind == "disconnect":
                            if identity.get("mbdl4_control"):
                                # A deliberate disconnect has priority over queued commands.
                                # The IRQ timeout remains active if the transport is lost.
                                try:
                                    reply = client.command(Action.STOP)
                                    if e4 and stop_unconfirmed(reply):
                                        raise ConnectionError("STOP 未确认")
                                except RequestError as error:
                                    self.event.emit("error", error.code)
                            return
                        if kind == "an706-operation" and sequence < exit_sequence:
                            self.event.emit("an706-operation-reply", (*args[:2], {"error": "E4_EXIT"}))
                            continue
                        # STOP supersedes queued writes. Keep read-only evidence
                        # requests alive behind it, including a pending first trip.
                        evidence = kind == "request" and args in (("fault-sample",), ("trace-status",))
                        if kind not in ("poll", "download") and sequence < stop_sequence and not evidence:
                            if kind == "command" and args[0] in (Action.SPEED_CONFIG, Action.POSITION_CONFIG):
                                self.event.emit("loop_cancelled", args[0])
                            if args == ("diagnostics",):
                                self.event.emit("diagnostic_error", "STOP 优先，本次读取已取消")
                            elif kind == "request" and args[:1] == ("trace-start",):
                                self.event.emit("trace-cancelled", None)
                            continue
                        if kind == "command":
                            action, mode, revision, values, *operation_ticket = args
                            if action == Action.STOP:
                                stop_sequence = sequence
                                verify_exit = False
                            if action > Action.PAUSE and not e4:
                                raise RequestError("仅 E4 工程支持该操作")
                            if action == Action.CH5_RELAY and transfer is not None:
                                self.event.emit("ch5_deferred", "请等待 Trace 下载完成后再请求吸合")
                                continue
                            if action == Action.ARM_MBDL4 and transfer is not None:
                                raise RequestError("请等待历史数据下载完成再准备驱动")
                            try:
                                payload = values
                                if mode == Mode.VOLTAGE and action in (Action.SELECT, Action.SETPOINT):
                                    # AX05A reuses both d/q slots in volts only in voltage mode.
                                    payload = dict(id_a=values["ud_v"], iq_a=values["uq_v"],
                                                   fine_phase_rad=values["fine_phase_rad"])
                                reply = client.command(action, mode, revision, **payload)
                            except RequestError:
                                if action == Action.STOP and identity.get("mbdl4_control"):
                                    raise ConnectionError("STOP 未确认，连接已关闭，请检查独立急停")
                                raise
                            finally:
                                if e4 and action in (Action.END, Action.PAUSE, Action.STOP, Action.HALT, Action.PWM_OFF):
                                    # Drop overtaken motion jobs, including requests queued
                                    # during the reply. A subsequent END can escalate PAUSE.
                                    exit_sequence, exit_priority = next(self._sequence), priority
                            if action in (Action.ARM_MBDL4, Action.CH5_RELAY) and reply["decision"] == 0:
                                operator = True
                                if e4:
                                    next_status = monotonic()
                            elif e4 and action == Action.CH5_EXIT and reply["decision"] == 0:
                                operator = False
                                next_status = monotonic()
                            elif (action == Action.STOP or action == Action.PAUSE and not e4) and identity.get("mbdl4_control"):
                                if action == Action.STOP and stop_unconfirmed(reply):
                                    if e4:
                                        self.event.emit("reply", (action, reply, mode, revision, values))
                                    raise ConnectionError("STOP 未确认，连接已关闭，请检查独立急停")
                                if reply["decision"] == 0 or not reply["armed"]:
                                    operator = False
                                next_status = monotonic()
                            if operation_ticket and action in (Action.CLEAR, Action.ARM_MBDL4):
                                reply = dict(reply, permit_ticket=operation_ticket[0])
                                next_status = monotonic()
                            elif operation_ticket:
                                result = reply if reply["decision"] == 0 else {"error": "STOP_DENIED"}
                                self.event.emit("an706-operation-reply", (operation_ticket[0], "stop", result))
                                next_status = monotonic()
                            # Keep the exact sent payload paired with its own reply, even
                            # when STOP cancels other queued commands or an input changes.
                            self.event.emit("reply", (action, reply, mode, revision, values))
                        elif kind == "an706-operation":
                            ticket, verb, *params = args
                            # Local provenance only. Never add a ticket to the wire protocol.
                            client.bus_ticket = ticket if verb == "an706-bus" else None
                            try:
                                data = client.request(verb, *params)
                            except RequestError as error:
                                data = {"error": error.code}
                            finally:
                                client.bus_ticket = None
                            self.event.emit("an706-operation-reply", (ticket, verb, data))
                        elif kind == "request":
                            verb, *params = args
                            data = client.request(verb, *params)
                            if verb == "trace-start":
                                self.event.emit("trace-started", data["capture_id"])
                            topic = "trace" if verb.startswith("trace-") else verb
                            if verb == "calibration-gains":
                                if not data.get("staged"):
                                    raise RequestError("增益暂存未确认")
                                self.event.emit(topic, params)
                            else:
                                self.event.emit(topic, data)
                        elif kind == "download":
                            if (operator and not (e4 and ready_download(state))) or sequence < stop_sequence:
                                self.event.emit("download_error", "请停驱动后重新下载历史数据")
                            elif transfer is None:
                                transfer = client.download_steps(args[0])
                        else:
                            now = monotonic()
                            if transfer is not None and (not operator or now < next_status) and (transfer_turn or now < deadline):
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
                            elif now >= next_sample and not verify_exit and not (operator and now >= next_status):
                                client.queued = next_sample
                                try:
                                    if e4:
                                        row = client.request("sample")
                                        sample = dict(row["sample"], e4=row["e4"], r5_frame=row["r5_frame"],
                                                      id=row.get("id"), boot=row.get("boot"), net_boot=row.get("net_boot"))
                                        self.event.emit("sample", sample)
                                    else:
                                        self.event.emit("sample", client.sample())
                                except RequestError as error:
                                    if error.code != "NO_SAMPLE":
                                        raise
                                    self.event.emit("sample_gap", None)
                                next_sample = monotonic() + 0.1
                                sample_turn = False
                                transfer_turn = True
                            elif now >= next_status:
                                client.queued = next_status
                                # READY and STOPPING keep the same relay owner through
                                # the last confirmed exit. Polls and Trace never renew it.
                                next_status = now + ((E4_HEARTBEAT if operator else .1) if e4 else 1)
                                try:
                                    status_verb = "drive-heartbeat" if operator else "status"
                                    state = client.request(status_verb)
                                except RequestError as error:
                                    if verify_exit:
                                        raise ConnectionError("心跳被拒绝，驱动退出未确认") from error
                                    if not (e4 and operator and error.code == "NOT_ARMED"):
                                        raise
                                    # R5F may finish END or trip between two heartbeats.
                                    # Never retry a renewal or infer STOP from the refusal.
                                    operator = False
                                    verify_exit = True
                                    next_status = monotonic()
                                    continue
                                finally:
                                    # Skip missed renewals. Keep the 80 ms send target
                                    # on fast links and leave room for samples on slow ones.
                                    if e4 and operator and (finished := monotonic()) >= next_status:
                                        next_status = finished + E4_HEARTBEAT
                                if verify_exit:
                                    if (state["armed"] or state["drive_status"] & 31 or
                                            state["e4"]["state"] not in (0, 11)):
                                        raise ConnectionError("心跳被拒绝，驱动退出未确认")
                                    verify_exit = False
                                relay = e4 and state["e4"]["flags"] & CH5_MODE and state["e4"]["target"] == 1
                                operator = operator and bool(state["armed"] or relay)
                                if e4 and "drive-heartbeat" == status_verb:
                                    state["heartbeat_reply"] = True
                                self.event.emit("status", state)
                                transfer_turn = True
                    except RequestError as error:
                        if kind == "command" and args[0] in (Action.SPEED_CONFIG, Action.POSITION_CONFIG):
                            self.event.emit("loop_cancelled", args[0])
                        if kind == "request" and args == ("fault-sample",):
                            self.event.emit("fault-sample", {"error": error.code})
                            continue
                        if kind == "request" and args == ("diagnostics",):
                            self.event.emit("diagnostic_error", error.code)
                            continue
                        if dual and error.code == "NOT_ARMED":
                            operator = False
                            next_status = monotonic()
                        self.event.emit("error", error.code)
        except (OSError, ValueError, KeyError, RequestError) as error:
            if identity.get("transport_core") == "A53_0":
                self.event.emit("invalid", None)
            message = f"连接超时 · {error}" if isinstance(error, TimeoutError) else str(error)
            if identity.get("build_id") == BUILD:
                message = "E3 状态未知，请独立断能。 " + message
            elif identity.get("mbdl4_control"):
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
                _, _, kind, args, client.queued = self._jobs.get(timeout=max(0, deadline - monotonic()))
            except Empty:
                kind, args = "poll", ()
            if kind == "disconnect" or (kind == "command" and args[0] == Action.STOP):
                reply = client.command(Action.STOP)
                if stop_unconfirmed(reply):
                    raise ConnectionError("STOP 未确认")
                if kind == "disconnect":
                    return
                if len(args) == 5:
                    self.event.emit("an706-operation-reply", (args[4], "stop", reply))
                self.event.emit("reply", (Action.STOP, reply, Mode.IDLE, 0, {}))
                continue
            if kind == "request" and args == ("diagnostics",):
                try:
                    diag = client.request("diagnostics")
                except RequestError as error:
                    self.event.emit("diagnostic_error", error.code)
                    continue
                if any(diag.get(k) != identity[k] for k in ("boot", "net_boot")):
                    raise ConnectionError("控制器已重启")
                self.event.emit("diagnostics", diag)
                continue
            if kind != "poll":
                self.event.emit("error", "A53 只读")
                continue
            client.queued = deadline
            sample = client.request("sample")
            frame = check_frame(identity, sample, frame)
            status = client.request("status")
            if any(status.get(k) != identity[k] for k in ("boot", "net_boot")):
                raise ConnectionError("控制器已重启")
            if first:
                self.event.emit("connected", identity)
                first = False
            self.event.emit("status", status)
            packet = sample["sample"]
            if previous_e4(identity):
                packet = dict(packet, e4=sample["e4"], boot=sample["boot"], net_boot=sample["net_boot"],
                              r5_frame=sample["r5_frame"])
            self.event.emit("sample", packet)
            self.event.emit("frame", frame)
            deadline = monotonic() + 0.1
