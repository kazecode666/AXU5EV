"""GEM3 motor-control console and record downloader for the no-power profiles."""

import argparse
from math import isfinite
from sys import float_info
from enum import IntEnum
import json
from pathlib import Path
import re
import socket
import time


E4_BUILD = "mbdl4-e4-unified-4"
E4_PREVIOUS = "mbdl4-e4-unified-3"


def validate_tuning(action, values):
    if not values or len(values) != (5 if action == Action.SPEED_CONFIG else 1):
        raise ValueError("调参字段不完整")
    if not all(map(isfinite, values)):
        raise ValueError("请填写有限数值")
    if action == Action.POSITION_CONFIG:
        if not 4 <= values[0] <= 6:
            raise ValueError("位置 Kp 范围 4～6")
        return
    kp, ki, limit, enable, amp = values
    if enable not in (0, 1):
        raise ValueError("起步补偿开关应为 0 或 1")
    if min(kp, ki) <= 0:
        raise ValueError("Kp 和 Ki 必须为正数")
    if not all(float_info.min <= x <= float_info.max / 2**63 for x in (kp, ki * .001)):
        raise ValueError("增益超出双精度控制运算范围")
    if not .1 <= limit <= .6 or not 0 <= amp <= .1:
        raise ValueError("L 范围 0.10～0.60，起步幅值 0～0.10 Apeak")


def e4_firmware_matches(info, *, legacy=False):
    commit = info.get("a53_commit")
    schema = info.get("e4_schema")
    return ((schema in (6, 7) if legacy else schema in (8, 9, 10)) and info.get("e4_abi") == 0x45340000 + schema
            and isinstance(commit, str) and bool(re.fullmatch("[a-f0-9]{40}", commit))
            and commit == info.get("r5_commit") == info.get("firmware_commit"))


class Action(IntEnum):
    SELECT = 0
    SETPOINT = 1
    CONFIRM = 2
    START = 3
    STOP = 4
    ARM = 5
    ALIGN_START = 6
    ALIGN_RESET = 7
    CALIBRATE = 8
    FINE_PHASE = 9
    PI_RESET = 10
    CLEAR = 11
    DRIVER_RESET = 12
    RELAY = 13
    ENABLE = 14
    ARM_MBDL4 = 15
    REFERENCE = 16
    PAUSE = 17
    PRECHARGE = 18  # Retired. Keep the wire numbers of subsequent actions.
    CONTACT = 19
    END = 20
    CAUSE_CLEARED = 21
    ACK_FAULT = 22
    LAMP = 23
    PREPARE = 24
    CH5_ENTER = 25
    CH5_RELAY = 26
    CH5_EXIT = 27
    LIMIT = 28
    PTP = 29
    CANCEL_PTP = 30
    SERVO = 31
    PWM_OFF = 32
    HALT = 33
    SPEED_CONFIG = 34
    POSITION_CONFIG = 35


class Mode(IntEnum):
    IDLE = 0
    CURRENT = 1
    SPEED = 2
    POSITION = 3
    ALIGNMENT = 4
    VOLTAGE = 5


class RequestError(Exception):
    """A complete error response from the firmware."""

    def __init__(self, code):
        self.code = code
        super().__init__(code)


class MotorControlClient:
    def __init__(self, host="192.168.50.10", port=5002, timeout=3.0):
        self._socket = socket.create_connection((host, port), timeout=timeout)
        self.timeout = timeout
        self._request_id = 0
        self._boots = None
        self._sample_frame = None
        self._reply_size = 4129

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self):
        self._socket.close()

    def request(self, verb, *args):
        self.first_byte = self.last_byte = None
        self.rx_bytes = self.rx_reads = 0
        if verb == "command" and args and int(args[0]) == Action.PREPARE:
            from scripts.motor_control_studio.parameters import power_ready
            if not power_ready(getattr(self, "_e4_identity", {})):
                raise RequestError("E4 配套或保护配置不匹配，请核对工作区")
        self._request_id = self._request_id % 0xFFFFFFFF + 1
        line = " ".join(map(str, (self._request_id, verb, *args))) + "\n"
        try:
            # One outstanding request. A slow trickle must not renew the
            # deadline and indefinitely postpone a queued STOP.
            deadline = time.monotonic() + self.timeout
            self._socket.settimeout(self.timeout)
            self._socket.sendall(line.encode("ascii"))
            self.sent_at = time.monotonic()
            data = bytearray()
            while len(data) < self._reply_size:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("motor-control response deadline")
                self._socket.settimeout(remaining)
                chunk = self._socket.recv(self._reply_size - len(data))
                if not chunk:
                    break
                self.last_byte = time.monotonic()
                if not data:
                    self.first_byte = self.last_byte
                data.extend(chunk)
                self.rx_reads += 1
                self.rx_bytes = len(data)
                if b"\n" in chunk:
                    break
            if time.monotonic() > deadline:
                raise TimeoutError("motor-control response deadline")
            if not data:
                raise ConnectionError("对端已关闭连接")
            if not data.endswith(b"\n"):
                raise ConnectionError("incomplete motor-control response")
            self.received_at = self.last_byte
            response = json.loads(data)
            if response["id"] != self._request_id:
                raise ConnectionError("reply ID does not match request")
            if response.get("error") == "R5_ABI_MISMATCH":
                raise ConnectionError("R5_ABI_MISMATCH · R5F 使用旧版 ABI，与 A53 不兼容，请核对双核配套后重新连接")
            if response.get("error") in ("R5_INVALID", "R5_IDENTITY", "R5_COMMIT_MISSING",
                                         "R5_COMMIT_MISMATCH", "STOP_UNCONFIRMED", "STALE_REQUEST"):
                raise ConnectionError(response["error"])
            if "error" not in response:
                if (verb == "version" and response.get("build_id") in (E4_BUILD, E4_PREVIOUS)
                        and response.get("data_valid") is True
                        and not e4_firmware_matches(response, legacy=response["build_id"] == E4_PREVIOUS)):
                    raise ConnectionError("E4 双核固件版本缺失或不匹配，请核对工作区")
                boots = (response.get("net_boot"), response.get("boot"))
                if self._boots is not None:
                    frame = response.get("r5_frame")
                    if boots != self._boots or type(frame) is not int:
                        raise ConnectionError("双核已重启或数据失效，请重新连接")
                    if verb == "sample":
                        if (self._sample_frame is not None and
                                not 0 < (frame - self._sample_frame) % 2**32 < 2**31):
                            raise ConnectionError("R5 采样未推进，请重新连接")
                        self._sample_frame = frame
                elif (verb == "version" and response.get("build_id") in ("mbdl4-e2-1", E4_BUILD, E4_PREVIOUS)
                      and response.get("data_valid") is True):
                    self._boots = boots
                    if response["build_id"] in (E4_BUILD, E4_PREVIOUS):
                        self._e4_identity = dict(response)
                        self._reply_size = 12288 if response["build_id"] == E4_BUILD else 8192
        except (OSError, ValueError, KeyError):
            self.close()
            raise
        if "error" in response:
            raise RequestError(response["error"])
        return response

    def handshake(self):
        """Wait for the paired publisher on a new connection. Never replay a command."""
        deadline = time.monotonic() + self.timeout
        identity = self.request("version")
        build = identity.get("build_id")
        while identity.get("data_valid") is False:
            if time.monotonic() >= deadline:
                raise TimeoutError("R5 handshake timeout")
            time.sleep(0.1)
            identity = self.request("version")
            if identity.get("build_id") != build:
                raise ConnectionError("controller changed during handshake")
        return identity

    def command(self, action, mode=Mode.IDLE, revision=0, *,
                position_mm=0.0, speed_mm_s=0.0, id_a=0.0, iq_a=0.0, fine_phase_rad=0.0,
                tuning=None, b_mm=0., v_pos=0., v_traj=0., a_traj=0., j_traj=0., repeat=0, cycles=0, dwell_ms=0):
        if action in (Action.SPEED_CONFIG, Action.POSITION_CONFIG):
            if mode or revision or any((position_mm, speed_mm_s, id_a, iq_a, fine_phase_rad, b_mm,
                                        v_pos, v_traj, a_traj, j_traj, repeat, cycles, dwell_ms)):
                raise ValueError("调参不可携带运动字段")
            if getattr(self, "_e4_identity", {}).get("e4_schema") != 10:
                raise RequestError("当前固件不支持环路调参")
            validate_tuning(action, tuning)
            return self.request("command", int(action), 0, 0, *tuning, *([0] * (5 - len(tuning))))
        task = (b_mm, v_pos, v_traj, a_traj, j_traj, int(repeat), cycles, dwell_ms) if action == Action.PTP else ()
        return self.request("command", int(action), int(mode), revision, position_mm,
                            speed_mm_s, id_a, iq_a, fine_phase_rad, *task)

    def sample(self):
        return self.request("sample")["sample"]

    def download(self, path):
        """Download only a frozen capture, preserving its metadata and frame identity."""
        steps = self.download_steps(path)
        while True:
            try:
                next(steps)
            except StopIteration as done:
                return done.value

    def download_steps(self, path):
        """Yield (downloaded, total) between TCP batches, then return capture metadata."""
        info = self.request("trace-status")
        if info["active"] or not info["schema"]:
            raise RequestError("TRACE_UNAVAILABLE")
        path = Path(path)
        partial = path.with_name(path.name + ".partial")
        if path.exists():
            raise FileExistsError(path)
        with partial.open("x", encoding="utf-8") as out:
            out.write(json.dumps({"capture": info}) + "\n")
            index = 0
            yield index, info["count"]
            while index < info["count"]:
                data = self.request("trace-read", info["capture_id"], index)
                records = data["records"]
                end = data["next_index"]
                if (data["capture_id"] != info["capture_id"] or data["index"] != index
                        or not records or end != index + len(records) or end > info["count"]):
                    raise RequestError("Trace 传输序号或长度不符，已保留部分文件。请重新下载")
                for sample in records:
                    out.write(json.dumps(sample) + "\n")
                index = end
                yield index, info["count"]
        partial.rename(path)
        return info

    def timing_download(self, path):
        info = self.request("timing-status")
        schema = info.get("timing_schema")
        if info["active"] or schema not in (1, 2):
            raise RequestError("TRACE_UNAVAILABLE")
        capture_id = info["capture_id"]
        version = self.request("version")
        rates = [self.request("timing-rate", capture_id, rate) for rate in range(3)]
        if any(row["capture_id"] != capture_id or row["rate"] != rate
               for rate, row in enumerate(rates)):
            raise RequestError("TRACE_UNAVAILABLE")
        header = {"capture": info, "version": version, "rates": rates}
        if schema == 2:
            evidence = self.request("timing-evidence", capture_id)
            if evidence["capture_id"] != capture_id or evidence["active"]:
                raise RequestError("TRACE_UNAVAILABLE")
            header["evidence"] = {key: evidence[key] for key in
                                  ("first_anomaly", "anomaly_peak", "transition_peak")}
        path = Path(path)
        partial = path.with_name(path.name + ".partial")
        if path.exists():
            raise FileExistsError(path)
        with partial.open("x", encoding="utf-8") as out:
            out.write(json.dumps(header) + "\n")
            index = 0
            while index < info["count"]:
                data = self.request("timing-read", capture_id, index)
                records = data["records"]
                end = data["next_index"]
                if (data["capture_id"] != capture_id or data["index"] != index
                        or not records or end != index + len(records) or end > info["count"]):
                    raise RequestError("Trace 传输序号或长度不符，已保留部分文件。请重新下载")
                for record in records:
                    out.write(json.dumps(record) + "\n")
                index = end
        partial.rename(path)
        return info


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="192.168.50.10")
    parser.add_argument("--port", type=int, default=5002)
    commands = parser.add_subparsers(dest="verb", required=True)
    for name in ("version", "status", "sample", "diagnostics", "trace-status", "trace-stop",
                 "timing-status", "timing-stop"):
        commands.add_parser(name)
    qep = commands.add_parser("qep-feedback", help="request the shared buffer on AN706 or the no-power QEP debug candidate")
    qep.add_argument("request", choices=["enable"])
    timing = commands.add_parser("timing-start")
    timing.add_argument("--delay-ms", type=int, default=0)
    timing.add_argument("--duration-ms", type=int, required=True)
    timing.add_argument("--detail", action="store_true")
    commands.add_parser("timing-download").add_argument("path", type=Path)
    start = commands.add_parser("trace-start")
    start.add_argument("--groups", type=int, default=15)
    gains = commands.add_parser("calibration-gains", help="stage measured signed Q24 ADC gains for REAL")
    gains.add_argument("gain_a_q24", type=int)
    gains.add_argument("gain_b_q24", type=int)
    config = commands.add_parser("an706-config", help="submit five signed bias Q16/gain Q24 pairs")
    config.add_argument("version", type=int)
    config.add_argument("enable_mask", type=int)
    config.add_argument("coefficients", nargs=10, type=int)
    source = config.add_mutually_exclusive_group(required=True)
    source.add_argument("--measured", action="store_true")
    source.add_argument("--nominal", action="store_true")
    zero = commands.add_parser("an706-zero", help="request explicit no-power 1024-frame zero calibration")
    zero.add_argument("version", type=int)
    zero.add_argument("--isolated", action="store_true", required=True)
    zero.add_argument("--zero-current", action="store_true", required=True)
    commands.add_parser("an706-abort")
    commands.add_parser("an706-clear")
    download = commands.add_parser("download")
    download.add_argument("path", type=Path)
    watch = commands.add_parser("watch", help="poll the latest sample at 10 Hz")
    watch.add_argument("--count", type=int, default=10)
    command = commands.add_parser("command")
    command.add_argument("action", type=str.upper, choices=list(Action.__members__))
    command.add_argument("--mode", type=str.upper, choices=list(Mode.__members__), default="IDLE")
    command.add_argument("--revision", type=int, default=0)
    for param in ("position-mm", "speed-mm-s", "id-a", "iq-a", "fine-phase-rad"):
        command.add_argument("--" + param, type=float, default=0.0)
    args = parser.parse_args()
    try:
        with MotorControlClient(args.host, args.port) as client:
            # STOP bypasses handshake, including on a stale or stopped publisher.
            if args.verb != "command" or args.action != "STOP":
                identity = client.handshake()
            if args.verb == "version":
                result = identity
            elif args.verb == "command":
                result = client.command(Action[args.action], Mode[args.mode], args.revision,
                                        position_mm=args.position_mm, speed_mm_s=args.speed_mm_s,
                                        id_a=args.id_a, iq_a=args.iq_a, fine_phase_rad=args.fine_phase_rad)
            elif args.verb == "qep-feedback":
                result = client.request("qep-feedback", args.request)
            elif args.verb == "trace-start":
                result = client.request("trace-start", args.groups)
            elif args.verb == "calibration-gains":
                result = client.request("calibration-gains", args.gain_a_q24, args.gain_b_q24)
            elif args.verb == "an706-config":
                result = client.request(args.verb, args.version, args.enable_mask, "nominal" if args.nominal else "measured", *args.coefficients)
            elif args.verb == "an706-zero":
                result = client.request(args.verb, args.version, "isolated", "zero-current")
            elif args.verb == "download":
                result = client.download(args.path)
            elif args.verb == "timing-start":
                result = client.request("timing-start", args.delay_ms, args.duration_ms, int(args.detail))
            elif args.verb == "timing-download":
                result = client.timing_download(args.path)
            elif args.verb == "watch":
                for i in range(args.count):
                    if i:
                        time.sleep(0.1)
                    try:
                        print(json.dumps(client.sample()), flush=True)
                    except RequestError as error:
                        if error.code != "NO_SAMPLE":
                            raise
                        print(json.dumps({"error": error.code}), flush=True)
                return
            else:
                result = client.request(args.verb)
            print(json.dumps(result))
    except (OSError, ValueError, RequestError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
