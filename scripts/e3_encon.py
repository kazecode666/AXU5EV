"""E3/ENCON field recorder. No connections on import or without explicit arguments."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import time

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
DECISIONS = ("ACCEPT", "SESSION", "STALE", "NOT_IDLE", "BUFFER", "INVALID",
             "ERRI", "ERRU", "BOTH", "AGGREGATE", "UNQUALIFIED", "SPENT", "PL_VETO")
REASONS = ("NONE", "STOP_OR_BUFFER", "FAST_FAULT", "IRQ_OVERRUN",
           "FRAME_LOSS", "VETO", "LOCAL_EXPIRY", "DENIED")
ACTIONS = ("revoke", "stop", "expire")


def ticket(reply):
    s = reply["sample"]
    return (reply["boot"], reply["net_boot"], reply["stop_epoch"],
            s["sample_id"], s["tick"] & 0xffffffff, s["tick"] >> 32)


def identify(version):
    for key, value in EXPECTED.items():
        if type(version.get(key)) is not type(value) or version[key] != value:
            raise ValueError(f"E3 ENCON 映像不匹配 {key}")
    if not version["boot"] or not version["net_boot"]:
        raise ValueError("双核启动代号无效")


def run(client, mode, log):
    """One session, no command retries. Always keep the three evidence levels separate."""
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
    identify(version)
    boots = version["boot"], version["net_boot"]

    def call(verb, *args):
        row = timed_request(client.request, verb, *args)
        if verb == "sample":
            row["feedback"] = feedback.check(row)
        if verb in ("e3-open", "e3-encon"):
            row["admission"] = DECISIONS[row["decision"]]
        row["cause"] = REASONS[row["e3_reason"]]
        log(verb, row)
        if (row["boot"], row["net_boot"]) != boots:
            raise RuntimeError("控制器重启，本次测试失效")
        return row

    def cancel(revoke=False):
        receipt = call("e3-revoke") if revoke else call("command", int(Action.STOP), *([0] * 7))
        if receipt["decision"] or receipt["e3_status"] & 63:
            raise RuntimeError("撤销回执异常")
        time.sleep(0.005)
        status = call("status")
        after = call("sample")
        if (status["armed"] or status["stop_pending"] or status["e3_status"] & 63
                or after["e3_status"] & 63 or after["feedback"] != "BUFFER_OFF"
                or after["sample"]["tick"] < receipt["receipt_tick"] + 10000):
            raise RuntimeError("STOP 后续新帧未确认，按仍可能有输出处理")
        return receipt

    if mode == "stop-only":
        return cancel()
    before = call("status")
    sample = call("sample")
    if mode == "read":
        return sample
    if mode not in (*ACTIONS, "buffer"):
        raise ValueError(mode)
    if (before["armed"] or before["stop_pending"] or before["e3_status"] & 63 or
            sample["feedback"] != "BUFFER_OFF" or (mode in ACTIONS and sample["e3_status"] & 128)):
        raise RuntimeError("未处于初始禁止状态或已使用本次机会")
    stopped = False
    try:
        opened = call("e3-open", *ticket(sample))
        if opened["decision"] or opened["e3_status"] & 31:
            raise RuntimeError("缓冲请求被拒绝或输出异常")
        for _ in range(2):
            time.sleep(0.005)
            sample = call("sample")
            if sample["feedback"] != "HEALTHY" or sample["e3_status"] & 31:
                raise RuntimeError(f'禁止使能 {sample["feedback"]}')
        if mode == "buffer":
            receipt = cancel()
            stopped = True
            return receipt
        receipt = call("e3-encon", *ticket(sample))
        if receipt["decision"] or receipt["e3_status"] & 159 != 130:
            raise RuntimeError(f'使能未确认 {receipt["admission"]}')
        # No heartbeat. Capture a distinct feedback frame before an early
        # cancellation, or stay completely silent until after hardware expiry.
        if mode == "expire":
            time.sleep(0.125)
            after = call("status")
            if after["e3_status"] & 31 or after["e3_reason"] != 6:
                raise RuntimeError("未观察到本地到期撤销")
        else:
            time.sleep(0.010)
            active = call("sample")
            if active["feedback"] != "HEALTHY" or active["e3_status"] & 31 != 2:
                raise RuntimeError("未观察到健康有效的使能帧")
        last = cancel(mode == "revoke")
        stopped = True
        if mode != "expire" and last["e3_reason"] != 1:
            raise RuntimeError("提前撤销原因未确认，检查响应时刻与故障记录")
        return last
    finally:
        if not stopped:
            # STOP is always permitted. Never resend an uncertain action.
            try:
                cancel()
            except Exception as exc:
                log("STOP_UNCONFIRMED", {"error": str(exc)})
                raise RuntimeError("STOP 未确认，按可能仍有输出处理并独立断能") from exc


def main():
    parser = argparse.ArgumentParser(description="E3 单次无母线 ENCON 接口记录")
    parser.add_argument("--host", required=True)
    parser.add_argument("--port", type=int, default=5002)
    parser.add_argument("--mode", choices=("read", "buffer", *ACTIONS, "stop-only"), required=True)
    parser.add_argument("--confirm", choices=("ENCON",))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.mode in ACTIONS and args.confirm != "ENCON":
        parser.error("需要本次明确请求 --confirm ENCON")
    args.output.mkdir(parents=True, exist_ok=False)
    with (args.output / "session.ndjson").open("x", encoding="utf-8") as stream:
        def log(event, row):
            data = dict(row, event=event, mode=args.mode, utc=datetime.now(timezone.utc).isoformat())
            stream.write(json.dumps(data, ensure_ascii=False) + "\n")
            stream.flush()
            print(event, row.get("id"), row.get("feedback", row.get("admission", "")),
                  row.get("e3_status"), row.get("cause", ""), flush=True)

        try:
            with MotorControlClient(args.host, args.port) as client:
                run(client, args.mode, log)
        except (Exception, KeyboardInterrupt) as exc:
            log("ABORT", {"error": str(exc)})
            raise
    print("仅记录控制器结果。接口电平、驱动允许与退出需独立测量。")


if __name__ == "__main__":
    main()
