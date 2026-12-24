"""E3/ENCON field recorder. No connections on import or without explicit arguments."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import time

if __package__:
    from .e3_feedback import Feedback
    from .motor_control_client import Action, MotorControlClient
else:
    from e3_feedback import Feedback
    from motor_control_client import Action, MotorControlClient

EXPECTED = {
    "build_id": "mbdl4-e3-encon-1", "single_action": "e3-encon",
    "application_id": 0x45334102, "pl_interface_id": 0x45335002,
    "pl_hash": 663686924, "hardware_profile": 3, "schema": 1,
    "params": "7b364626acfac27e0b2da219eed2be9bacfda3f9bd00293bda2c433b36528847",
    "adc_schema": 2, "dq_extension_id": 0x41583501,
    "transport_core": "A53_0", "control_core": "R5F_0",
    "mbdl4_control": False, "data_valid": True,
}
CONTROL = dict(EXPECTED, build_id="mbdl4-e3-control-1", single_action="one-of-three",
               application_id=0x45334103, pl_interface_id=0x45335003)
COMMANDS = {"RELCON": ("e3-relcon", 1), "ENCON": ("e3-encon", 2), "F_Reset": ("e3-f-reset", 4)}
CLEAR_FEEDBACK = ("HEALTHY", "ERRI", "ERRU", "ERRI+ERRU")

DECISIONS = ("ACCEPT", "SESSION", "STALE", "NOT_IDLE", "BUFFER", "INVALID",
             "ERRI", "ERRU", "BOTH", "AGGREGATE", "UNQUALIFIED", "SPENT", "PL_VETO")
REASONS = ("NONE", "STOP_OR_BUFFER", "FAST_FAULT", "IRQ_OVERRUN",
           "FRAME_LOSS", "VETO", "LOCAL_EXPIRY", "DENIED")
ACTIONS = ("revoke", "stop", "expire")


def ticket(reply):
    s = reply["sample"]
    return (reply["boot"], reply["net_boot"], reply["stop_epoch"],
            s["sample_id"], s["tick"] & 0xffffffff, s["tick"] >> 32)


def identify(version, control=False):
    for key, value in (CONTROL if control else EXPECTED).items():
        if type(version.get(key)) is not type(value) or version[key] != value:
            raise ValueError(f"E3 ENCON 映像不匹配 {key}")
    if not version["boot"] or not version["net_boot"]:
        raise ValueError("双核启动代号无效")


def validate(mode, action, cause_cleared, control):
    if mode in ACTIONS:
        if action not in ("RELCON", "ENCON") or (not control and action != "ENCON"):
            raise ValueError("请明确本次动作 --confirm RELCON 或 --confirm ENCON")
    elif mode == "clear":
        if not control or action != "F_Reset" or not cause_cleared:
            raise ValueError("须核实故障原因已消除，并明确 --confirm F_Reset --cause-cleared")
    elif mode not in ("buffer", "stop-only", "read") or action:
        raise ValueError("操作与确认项不一致")
    if mode != "clear" and cause_cleared:
        raise ValueError("只有 clear 接受故障原因消除确认")


def run(client, mode, log, *, control=False, action=None, cause_cleared=False,
        pause=time.sleep, on_stopped=None):
    """One session, no command retries. Always keep the three evidence levels separate."""
    if not control and mode in ACTIONS and action is None:
        action = "ENCON"  # historical ENCON-only test API
    validate(mode, action, cause_cleared, control)
    feedback = Feedback()
    origin = time.monotonic_ns()

    def timed_request(request, *args):
        start = time.monotonic_ns()
        row = request(*args)
        end = time.monotonic_ns()
        row.update(pc_start_ns=start - origin, pc_end_ns=end - origin,
                   elapsed_ms=(end - start) // 1_000_000)
        return row

    version = timed_request(client.handshake)
    log("version", version)
    identify(version, control)
    boots = version["boot"], version["net_boot"]

    def call(verb, *args):
        row = timed_request(client.request, verb, *args)
        if verb == "sample":
            row["feedback"] = feedback.check(row)
        if verb in ("e3-open", "e3-encon", "e3-relcon", "e3-f-reset"):
            row["admission"] = DECISIONS[row["decision"]]
        row["cause"] = REASONS[row["e3_reason"]]
        log(verb, row)
        if (row["boot"], row["net_boot"]) != boots:
            raise RuntimeError("控制器重启，本次测试失效")
        return row

    stop_sent = False

    def cancel(revoke=False):
        nonlocal stop_sent
        if revoke:
            pause(0)
        stop_sent = not revoke
        receipt = call("e3-revoke") if revoke else call("command", int(Action.STOP), *([0] * 7))
        if receipt["decision"] or receipt["e3_status"] & 63:
            raise RuntimeError("撤销回执异常")
        if revoke:
            pause(0.005)
        else:
            time.sleep(0.005)
        status = call("status")
        after = call("sample")
        if (status["armed"] is not False or status["stop_pending"] is not False
                or (control and (status["stop_epoch"] != receipt["stop_epoch"]
                                 or after["stop_epoch"] != receipt["stop_epoch"]))
                or status["e3_status"] & 63
                or after["e3_status"] & 63 or after["feedback"] != "BUFFER_OFF"
                or after["sample"]["tick"] < receipt["receipt_tick"] + 10000):
            raise RuntimeError("STOP 后续新帧未确认，按仍可能有输出处理")
        if on_stopped:
            on_stopped(revoke)
        return receipt

    if mode == "stop-only":
        return cancel()
    if mode == "read":
        call("status")
        return call("sample")
    stopped = False
    try:
        pause(0)
        before = call("status")
        pause(0)
        sample = call("sample")
        if (before["armed"] is not False or before["stop_pending"] is not False
                or (before["e3_status"] | sample["e3_status"]) & 63
                or (control and before["stop_epoch"] != sample["stop_epoch"])
                or sample["feedback"] != "BUFFER_OFF" or (action and sample["e3_status"] & 128)):
            raise RuntimeError("未处于初始禁止状态或已使用本次机会")
        epoch = sample["stop_epoch"]
        pause(0)
        opened = call("e3-open", *ticket(sample))
        if (opened["decision"] or opened["e3_status"] & 31
                or (control and (opened["stop_epoch"] != epoch or opened["action_mask"] != 0))):
            raise RuntimeError("缓冲请求被拒绝或输出异常")
        previous_fault = None
        for _ in range(2):
            pause(0.005)
            sample = call("sample")
            state = sample["feedback"]
            if sample["e3_status"] & 31 or (control and (sample["stop_epoch"] != epoch
                                                        or sample["e3_status"] & 128)):
                raise RuntimeError("打开缓冲时出现意外动作、停机或机会已用")
            if mode == "buffer":
                if state not in (*CLEAR_FEEDBACK, "AGGREGATE_FAULT", "UNQUALIFIED"):
                    raise RuntimeError(f"共享缓冲反馈无效 {state}")
                continue
            if mode == "clear":
                if (state not in CLEAR_FEEDBACK or not sample["e3_status"] & 64 or
                        previous_fault not in (None, state)):
                    raise RuntimeError(f"清锁存被拒绝，反馈不稳定或无效 {state}")
                previous_fault = state
            elif state != "HEALTHY":
                raise RuntimeError(f"禁止使能或吸合 · {state}")
        if mode == "buffer":
            receipt = cancel()
            stopped = True
            return receipt
        verb, mask = COMMANDS[action]
        extra = ("CAUSE_CLEARED",) if mode == "clear" else ()
        pause(0)
        receipt = call(verb, *ticket(sample), *extra)
        if receipt["decision"] or (control and (receipt["action_mask"] != mask
                                                or receipt["stop_epoch"] != epoch)):
            raise RuntimeError(f'{action} 未确认 {receipt["admission"]}')
        if mode == "clear":
            # One 100 us low pulse may already be over at the first snapshot.
            if (receipt["e3_status"] & 159 != 132 and
                    not (receipt["e3_status"] & 159 == 128 and receipt["e3_reason"] == 6)):
                raise RuntimeError("复位回执异常")
            pause(0.010)
            after = call("sample")
            if (after["e3_status"] & 31 or after["e3_reason"] != 6 or
                    after["sample"]["tick"] < receipt["receipt_tick"] + 10000 or
                    after["feedback"] not in (*CLEAR_FEEDBACK, "UNQUALIFIED")):
                raise RuntimeError("未确认复位结束或结束后反馈无效")
            last = cancel()
            stopped = True
            return last
        if receipt["e3_status"] & 159 != (128 | mask):
            raise RuntimeError(f"{action} 逻辑输出未确认")
        # No heartbeat. Capture a distinct feedback frame before an early
        # cancellation, or stay completely silent until after hardware expiry.
        if mode == "expire":
            pause(0.125)
            after = call("status")
            if after["e3_status"] & 31 or after["e3_reason"] != 6:
                raise RuntimeError("未观察到本地到期撤销")
        else:
            pause(0.010)
            active = call("sample")
            if active["feedback"] != "HEALTHY" or active["e3_status"] & 31 != mask:
                raise RuntimeError(f"未观察到健康有效的 {action} 帧")
        last = cancel(mode == "revoke")
        stopped = True
        if mode != "expire" and last["e3_reason"] != 1:
            raise RuntimeError("提前撤销原因未确认，检查响应时刻与故障记录")
        return last
    finally:
        if not stopped and not stop_sent:
            # STOP is always permitted. Never resend an uncertain action.
            try:
                cancel()
            except Exception as exc:
                log("STOP_UNCONFIRMED", {"error": str(exc)})
                raise RuntimeError("STOP 未确认，按可能仍有输出处理并独立断能") from exc


def main(control=False):
    parser = argparse.ArgumentParser(description="E3 无母线整口控制记录" if control else "E3 单项 ENCON 记录")
    parser.add_argument("--host", required=True)
    parser.add_argument("--port", type=int, default=5002)
    modes = ("read", "buffer", *ACTIONS, "stop-only")
    parser.add_argument("--mode", choices=(*modes, "clear") if control else modes, required=True)
    parser.add_argument("--confirm", choices=tuple(COMMANDS) if control else ("ENCON",))
    if control:
        parser.add_argument("--cause-cleared", action="store_true", help="操作者已核实实际故障原因消除")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    cleared = getattr(args, "cause_cleared", False)
    try:
        validate(args.mode, args.confirm, cleared, control)
    except ValueError as exc:
        parser.error(str(exc))
    args.output.mkdir(parents=True, exist_ok=False)
    with (args.output / "session.ndjson").open("x", encoding="utf-8") as stream:
        def log(event, row):
            data = dict(row, event=event, mode=args.mode, requested_action=args.confirm,
                        cause_cleared=cleared, utc=datetime.now(timezone.utc).isoformat())
            stream.write(json.dumps(data, ensure_ascii=False) + "\n")
            stream.flush()
            print(event, row.get("id"), row.get("feedback", row.get("admission", "")),
                  row.get("e3_status"), row.get("cause", ""), flush=True)

        try:
            with MotorControlClient(args.host, args.port) as client:
                run(client, args.mode, log, control=control, action=args.confirm, cause_cleared=cleared)
        except (Exception, KeyboardInterrupt) as exc:
            log("ABORT", {"error": str(exc)})
            raise
    print("仅记录控制器结果。接口电平及驱动实际响应需独立测量。")


if __name__ == "__main__":
    main()
