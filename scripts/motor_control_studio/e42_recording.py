"""E4 PC trend evidence. Only observe messages already delivered by the worker."""

from datetime import datetime
import json
from math import sqrt
from pathlib import Path
import re
import subprocess
from time import monotonic

from .diagnostic_values import COUNTERS, counter_deltas
from .telemetry import SERIES, TICK_MASK, adc_value, bus_valid, first_speed_um_s, foc_bus_valid, measured


def studio_revision():
    """Run only on the archive thread, never delay control or STOP."""
    root = Path(__file__).resolve().parents[2]

    def git(*args):
        return subprocess.run(["git", "-C", str(root), *args], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              check=True, timeout=2, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.strip()

    try:
        head = git("rev-parse", "HEAD")
        if re.fullmatch(rb"[0-9a-f]{40}", head):
            changed = git("status", "--porcelain", "--", "scripts/motor_control_client.py", "scripts/motor_control_studio")
            return {"head": head.decode("ascii"), "local_edits": bool(changed)}
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def stamp():
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


def pick(row, fields):
    return {key: row.get(key) for key in fields.split()}


class Moments:
    """Online population statistics over eligible PC observations, never PL's 1024 samples."""

    def __init__(self):
        self.n = self.mean = self.m2 = 0

    def add(self, value):
        if value is None:
            return
        self.n += 1
        diff = value - self.mean
        self.mean += diff / self.n
        self.m2 += diff * (value - self.mean)
        if self.n == 1:
            self.low = self.high = value
        self.low, self.high = min(self.low, value), max(self.high, value)

    def result(self):
        return {"n": self.n, "mean": self.mean if self.n else None,
                "min": self.low if self.n else None, "max": self.high if self.n else None,
                "sigma": sqrt(max(0, self.m2) / self.n) if self.n >= 2 else None,
                "peak_to_peak": self.high - self.low if self.n >= 2 else None}


CHANNELS = [f"adc_ch{i}_raw" for i in range(1, 4)]
PHASES = {line[1]: line for line in SERIES if line[1] in ("ia_a", "ib_a", "ic_a", "current_sum_a")}
COUNTER_NAMES = [k for k, *_ in COUNTERS]
COMMANDS = {"STOP": "STOP", "CAUSE_CLEARED": "复位", "CLEAR": "CLEAR", "ARM_MBDL4": "ARM",
            "ALIGN_START": "对齐", "START": "启动", "PAUSE": "暂停", "END": "结束",
            "qep-feedback": "开反馈", "an706-config": "配置", "an706-zero": "校准",
            "an706-clear": "清配置", "an706-abort": "取消"}


def summary(data):
    if not data.get("device", {}).get("e4_schema") and "e42" not in data:
        return []
    out = ["", "E4 复核 · PC 趋势观测，缺项为未知", "现场备注 · " + (data.get("note") or "未知")]
    revision = data.get("studio_revision")
    if revision:
        out.append("Studio 工作树 · " + revision["head"] + ("（有本地修改）" if revision["local_edits"] else ""))
    else:
        out.append("Studio 源码版本 · 未知")
    report = data.get("e42")
    if not report:
        return out + ["复位、灯态、校准、STOP 后新帧及诊断增量 · 未知"]
    out.append(report.get("fault_i_observation") or "现场 Fault_I 灯态 · 未知")
    out.append("固件源码版本 · " + (report.get("firmware_commit") or "未知"))
    out.append("CH5 原码 (count) · " + readings(report.get("ch5_raw_count")))
    for window in report["phase_windows"]:
        slot = "校准后" if window["stage"] == "after" else "校准前"
        out.append(f"{slot} · 掩码 {window['mask']} · PL 点数 {window['cal_samples']}")
        out.append(f"三相版本 {window['versions']} · 零偏 {window['bias_count']} count")
        for key in (*CHANNELS, *PHASES):
            out.append(key + " · " + readings(window["pc"][key]))
    if not report["phase_windows"]:
        out.append("三相窗口 · 未知")
    out.append("STOP 回执及新帧 · " + json.dumps(report["stop_checks"] or "未知", ensure_ascii=False, indent=2))
    out.append("诊断累计与增量 · " + json.dumps(report["diagnostics"] or "未知", ensure_ascii=False, indent=2))
    return out


def readings(stats):
    if not stats or not stats["n"]:
        return "未知"
    spread = f"σ {stats['sigma']:.6g} · 峰峰 {stats['peak_to_peak']:.6g}" if stats["n"] > 1 else "波动未知"
    return f"{stats['n']} 点 · 均值 {stats['mean']:.6g} · {spread}"


class Evidence:
    """Each session belongs to one pair of boot IDs. No communication or control authority."""

    def __init__(self, identity):
        self.boots = pick(identity, "boot net_boot")
        self.report = dict(boot_ids=self.boots, firmware_commit=identity.get("firmware_commit"),
                           events=[], diagnostics=[], phase_windows=[], stop_checks=[], first_fault=None,
                           fault_i_observation=None)
        self.pending = []
        self.previous = self.feedback = self.flags = self.diagnostic = self.window = None
        self.raw = Moments()
        self.latency = {}

    def event(self, kind, label=None, **data):
        self.report["events"].append(dict(time=stamp(), kind=kind, **data))
        if label and label not in self.pending:
            self.pending.append(label)

    def lamp(self, message):
        # Never infer the physical light from a pin, feedback, or an accepted command.
        self.report["fault_i_observation"] = message
        self.event("operator_note", "灯态确认", text=message)

    def status(self, r):
        e = r.get("e4", {})
        flags = e.get("flags")
        if type(flags) is not int:
            return
        frame = r.get("r5_frame")
        if flags & 4096 and (self.flags is None or not self.flags & 4096):
            self.event("pl_reset_ack", "PL复位", r5_frame=frame, flags=flags)
        if flags & 4096 and flags & 1 and (self.flags is None or not self.flags & 1):
            self.event("healthy_after_reset", "双高", r5_frame=frame, healthy=e.get("healthy"))
        if e.get("first_reason") and not self.report["first_fault"]:
            fault = {k: v for k, v in e.items() if k.startswith("first_")}
            fault["first_speed_um_s"] = first_speed_um_s(e)
            self.report["first_fault"] = fault
            self.event("first_fault", f"故障{e['first_reason']}", r5_frame=frame, **fault)
        self.flags = flags

    def receipt(self, operation, row, **request):
        fields = pick(row, "id ipc_request_id firmware_request_id decision receipt_tick error r5_frame "
                           "version submitted armed stop_pending drive_status")
        label = COMMANDS.get(operation)
        if row.get("error") or row.get("decision"):
            label = "拒绝" + (label or "")
        self.event("receipt", label, operation=operation, request=request, **fields)
        if operation == "STOP" and row.get("decision") == 0:
            self.report["stop_checks"].append(dict(receipt=fields, fresh_sample=None))
        self.status(row)

    def observe(self, topic, data):
        if topic == "traffic":
            verb = data["verb"]
            if not data["error"]:
                stats = self.latency.setdefault(verb, {})
                times = dict(data, gui=monotonic())
                for name, start, end in (("queue", "queued", "started"), ("round_trip", "sent", "received"),
                                         ("ui", "finished", "gui")):
                    if times.get(start) is not None and times.get(end) is not None:
                        stats.setdefault(name, Moments()).add((times[end] - times[start]) * 1000)
                self.report.setdefault("pc_latency_ms", {})[verb] = {k: m.result() for k, m in stats.items()}
        elif topic == "reply":
            action, reply, mode, revision, values = data
            self.receipt(action.name, reply, action=int(action), mode=int(mode), revision=revision, values=values)
        elif topic == "an706-operation-reply":
            ticket, verb, response = data
            # The worker can also emit a STOP copy for the calibration panel.
            if verb != "stop":
                self.receipt(verb, response, ticket=ticket)
        elif topic == "status":
            self.status(data)
        elif topic in ("sample_gap", "error", "diagnostic_error"):
            self.event(topic, "采样中断" if topic == "sample_gap" else "异常", message=str(data))
            self.diagnostic = self.feedback = self.window = None
        elif topic == "diagnostics":
            self.counters(data)
        elif topic == "sample":
            self.sample(data)

    def counters(self, row):
        fields = pick(row, "boot net_boot r5_frame rt_sample_id rt_tick rt_ctrl_enable rt_drive_flags "
                           "rt_fault status stop_reason")
        fields.update(time=stamp(), totals={k: row.get(k) for k in COUNTER_NAMES}, delta=None)
        pair = pick(row, "boot net_boot")
        valid = (pair == self.boots and None not in pair.values() and
                 row.get("diagnostic_epoch") == 0x41374301 and row.get("words", [])[:2] == [0x41374331, 2])
        if valid:
            try:
                delta, _ = counter_deltas(self.diagnostic, row)
                if delta is not None:
                    fields["delta"] = dict(zip(COUNTER_NAMES, delta))
                    if fields["delta"]["overruns"] or fields["delta"]["rejects"]:
                        self.event("counter_warning", "诊断异常", r5_frame=row.get("r5_frame"))
            except (KeyError, TypeError, ValueError):
                valid = False
        self.diagnostic = row if valid else None
        fields["same_session"] = valid
        self.report["diagnostics"].append(fields)

    def sample(self, s):
        e = s["e4"]
        tick = s["tick"]
        if self.previous is not None and (tick - self.previous) & TICK_MASK >= 1 << 63:
            self.diagnostic = self.feedback = self.window = None
            self.event("tick_reset", "时基重启")
        if tick == self.previous:
            return
        self.previous = tick
        self.status(s)
        point = pick(s, "tick sample_id r5_frame qep_buffer_requested qep_feedback_qualified measurement_fault "
                        "raw_valid active_enable valid_mask cal_samples")
        point.update(pick(e, "state flags reset_fault reset_epoch drive_status cal_version first_reason"))
        raw = adc_value(s, "adc_ch5_raw")
        point.update(ch5_raw=raw, ch5_converted=bus_valid(s), ch5_foc=foc_bus_valid(s))
        self.raw.add(raw)
        self.report["ch5_raw_count"] = self.raw.result()
        key = tuple(point[k] for k in ("state", "flags", "reset_epoch", "reset_fault", "measurement_fault",
                                      "qep_buffer_requested", "qep_feedback_qualified", "active_enable", "cal_version"))
        if key != self.feedback:
            self.event("feedback", **point)
            self.feedback = key
        stops = self.report["stop_checks"]
        if stops and stops[-1]["fresh_sample"] is None:
            ack = stops[-1]["receipt"]
            watermark, frame = ack["receipt_tick"], ack["r5_frame"]
            if (type(watermark) is int and type(frame) is int and type(point["r5_frame"]) is int
                    and 10000 <= (tick - watermark) & TICK_MASK < 1 << 63
                    and 0 < (point["r5_frame"] - frame) % 2**32 < 2**31):
                # Record the first eligible new frame even if it contradicts the receipt.
                idle = (e.get("state") in (0, 11) and type(e.get("drive_status")) is int and
                        not e["drive_status"] & 0x5f and s.get("qep_buffer_requested") is False)
                stops[-1]["fresh_sample"] = dict(point, idle_readback=idle)
                self.event("post_stop", "禁止回读" if idle else "停机待查", **point)
        self.phase(s)
        if self.pending:
            s["e4_events"] = " · ".join(self.pending)
            self.pending.clear()

    def phase(self, sample):
        e = sample["e4"]
        lanes = sample.get("adc_lanes", [])[:3]
        if (e.get("state") != 1 or not (e.get("flags", 0) & 1) or sample.get("measurement_fault") != 8
                or sample.get("qep_feedback_qualified") is not True or len(lanes) != 3
                or sample.get("active_enable", 0) & 7 != 7 or sample.get("raw_valid") is not True
                or sample.get("adc_quality", 0) & (1 << 12)):
            self.window = None
            return
        versions = [lane.get("active_version") for lane in lanes]
        if not all(v and v == lane.get("sample_version") for v, lane in zip(versions, lanes)):
            self.window = None
            return
        calibrated = bool(e["flags"] & 2)
        if calibrated and (sample.get("cal_samples") != 1024 or versions != [e.get("cal_version")] * 3):
            self.window = None
            return
        biases = [lane.get("bias_q16") for lane in lanes]
        key = (sample["active_enable"], versions, biases, calibrated)
        if self.window != key:
            self.window = key
            self.phase_stats = {k: Moments() for k in (*CHANNELS, *PHASES)}
            self.report["phase_windows"].append(dict(
                stage="after" if calibrated else "before", first_tick=sample["tick"],
                mask=key[0], versions=versions, bias_q16=biases,
                bias_count=[b/65536 if type(b) is int else None for b in biases],
                cal_samples=sample.get("cal_samples"), source=sample.get("gain_source")))
            self.event("phase_window", "校准生效" if calibrated else "配置生效", tick=sample["tick"])
        for field in CHANNELS:
            self.phase_stats[field].add(adc_value(sample, field))
        for key, line in PHASES.items():
            self.phase_stats[key].add(measured(sample, line))
        self.report["phase_windows"][-1].update(last_tick=sample["tick"], pc={k: v.result() for k, v in self.phase_stats.items()})
