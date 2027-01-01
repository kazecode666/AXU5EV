"""E4 PC trend evidence. Only observe messages already delivered by the worker."""

from datetime import datetime
import json
from math import sqrt
from pathlib import Path
import re
import subprocess
from time import monotonic

from .ch5 import CH5_MODE
from .parameters import EXIT_WARNING_FIRMWARE, build_label
from .e42_stop import RESULTS, observe_stop
from .diagnostic_values import alignment_complete, archived_motion, COUNTERS, counter_deltas, first_cause, EXIT_EVIDENCE, TAKEN_OVER, alignment_text, exit_text, exit_warning, MODES
from .telemetry import (SERIES, TICK_MASK, TICK_HZ, TREND_GAP, frame_match, adc_value, bus_valid,
                        first_peak_q24, first_peak_text, first_speed_um_s, first_sum_q24, first_sum_text,
                        foc_bus_valid, measured)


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


class BusCheck:
    """Verify one dispatch. Attach its evidence only when recording."""

    def __init__(self, cap, op, args):
        self.owner = cap
        self.args = tuple(args)
        self.boots = op.config.boots
        self.ticket = op.ticket
        self.request_id = None
        self.record = dict(ticket=op.ticket, boot=self.boots[0], net_boot=self.boots[1],
                           version=op.version, mask=op.mask, bias_q16=args[2], gain_q24=args[3],
                           result="pending", last_verified="本机提交", started=stamp())
        if cap:
            cap.evidence.report.setdefault("ch5_checks", []).append(self.record)

    def accept(self, topic, data):
        # Traffic is delivered in the worker's finally block, possibly after
        # a STOP has already replaced this operation. Match before recording.
        if topic == "traffic":
            if (self.request_id is not None or data.get("bus_ticket") != self.ticket
                    or tuple(data.get("bus_args") or ()) != self.args or type(data.get("id")) is not int):
                return False
            self.request_id = data["id"]
            self.record.update(request_id=self.request_id, last_verified="请求已记录")
            return True
        ticket, _, reply = data
        if ticket != self.ticket:
            return False
        if reply.get("error") and "id" not in reply:
            return True  # Local cancellation or RequestError from the same worker ticket.
        return self.request_id is not None and reply.get("id") == self.request_id

    def accepted(self, reply):
        self.record.update(last_verified="回执已核对", receipt_tick=reply["receipt_tick"],
                           receipt_frame=reply["r5_frame"], ipc_request_id=reply.get("ipc_request_id"))

    def finish(self, result, message, sample):
        row = self.record
        if result == "verified":
            lane = sample["adc_lanes"][4]
            row.update(last_verified="配置已回读", sample=dict(
                **pick(sample, "tick sample_id r5_frame valid_mask active_enable qep_feedback_epoch cal_samples"),
                **pick(lane, "raw bias_q16 active_version sample_version"),
                **pick(sample["e4"], "cal_version bus_version bus_sample bus_gain_q24 sample_bus_valid"),
                converted=bus_valid(sample), vdc_v=sample["vdc_v"],
                foc_vdc_valid=foc_bus_valid(sample), foc_vdc_v=sample.get("foc_vdc_v")))
        row.update(result=result, message=message, finished=stamp())
        if self.owner:
            self.owner.evidence.event("ch5_result", ticket=self.ticket, version=row["version"],
                                      result=result, message=message, last_verified=row["last_verified"])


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
HEALTHY, RESET_LOW, RESET_SPENT, RESET_PL, REOPEN = 1, 256, 512, 4096, 16384
COMMANDS = {"STOP": "STOP", "SERVO": "伺服使能", "PWM_OFF": "单独关闭 PWM", "HALT": "停止运动",
            "CAUSE_CLEARED": "驱动板复位（F_Reset）", "CLEAR": "申请许可 · 解除锁定", "ARM_MBDL4": "运行许可",
            "ENABLE": "驱动使能", "SELECT": "应用模式与给定", "SETPOINT": "更新给定",
            "ALIGN_START": "初始对齐", "START": "启动", "PAUSE": "伺服下使能", "END": "结束本轮",
            "PREPARE": "准备预充", "PRECHARGE": "确认预充", "RELAY": "请求继电器吸合", "CONTACT": "触点确认",
            "LIMIT": "申请运行上限", "PTP": "位置任务", "CANCEL_PTP": "取消后续段",
            "CH5_ENTER": "进入独立标定", "CH5_RELAY": "请求继电器吸合", "CH5_EXIT": "退出独立标定",
            "an706-bus": "CH5 请求", "qep-feedback": "开反馈", "an706-config": "配置", "an706-zero": "校准",
            "an706-clear": "清配置", "an706-abort": "取消"}


def zero_feedback(e):
    # CTRL_EN, CAL history and reset toggle may remain high. No PWM,
    # RELCON, ENCON, reset pulse or pending power target is permissible.
    drive = e.get("drive_status")
    return (e.get("state") == 1 and e.get("target") == 0 and type(drive) is int
            and 0 <= drive < 256 and not drive & 0x4f and e.get("flags", 0) & 1)


def _ch5_source(result):
    point = result.get("measurement") or "测点未知"
    if result.get("chain"):
        point += " · " + result["chain"]
    if result.get("adc_range"):
        point += " · " + result["adc_range"]
    return point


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
    for core in ("a53", "r5"):
        out.append(("A53" if core == "a53" else "R5F") + " 固件提交 · " + (report.get(core + "_commit") or "未知"))
    if report.get("build_label"):
        out.append("配套版本 · " + report["build_label"])
    if motion := archived_motion(data):
        out.append(alignment_text(motion, {}, history=True))
    if fault := report.get("first_fault"):
        out.append(f"首故障 #{fault.get('first_sample', '未知')} · {first_cause(fault)}"
                   f" · 三相代数和 {first_sum_text(fault)} · 单相电流峰值 {first_peak_text(fault)} A")
        if detail := exit_text(fault, warnings=report.get("firmware_commit") in EXIT_WARNING_FIRMWARE):
            out.append(detail)
    if packet := report.get("fault_sample"):
        row, latch = packet["sample"], packet["latch"]
        tick = row.get("tick")
        out.append(f"首故障拍 #{row['sample_id']} · tick {tick if tick is not None else '未知'} · 同拍有效组 {row['groups']:#x}")
        phase = latch.get("first_phase")
        if phase in (1, 2, 3):
            out.append(f"{'ABC'[phase-1]} 相 {latch['first_signed_q24']/2**24:+.5f} Apeak"
                       f" · 门限 {latch['first_i_limit_q24']/2**24:g} Apeak")
    out.append("CH5 原码 (count) · " + readings(report.get("ch5_raw_count")))
    previews = [x for x in report.get("events", ()) if x.get("kind") == "ch5_preview"]
    if previews:
        latest = previews[-1]
        out.append(f"CH5 预览 {len(previews)} 次（不代表生效） · {_ch5_source(latest.get('preview') or {})}"
                   f" · 末次 {latest.get('result', '未知')}")
    for check in report.get("ch5_checks", ()):
        out.append(f"CH5 #{check['version']} · {check['last_verified']} · {check.get('message', '结果未确认')}")
        if verified := check.get("sample"):
            out.append(f"设备回读 · B16 {verified.get('bias_q16', '未知')} · G24 {verified.get('bus_gain_q24', '未知')}"
                       f" · CH5 #{verified.get('bus_version', '未知')} · 换算有效 {verified.get('converted', '未知')}")
    in_ch5 = False
    for event in report.get("events", ()):
        kind = event.get("kind")
        if kind == "relay_request":
            out.append("人工判断预充完成 · 单击请求继电器吸合")
        elif kind == "ch5_manual_request":
            out.append(f"手动请求继电器吸合 · 人工确认预充 · 三相校准 #{event.get('cal_version', '未知')}")
        elif kind == "feedback":
            standalone = bool((event.get("flags") or 0) & CH5_MODE)
            if standalone or in_ch5:
                drive = event.get("drive_status")
                logic = str(drive & 1) if type(drive) is int else "未知"
                out.append(f"CH5 反馈 · R5F #{event.get('r5_frame', '未知')} · RELCON 逻辑回读 {logic}")
            in_ch5 = standalone
        elif kind == "ch5_point":
            window = event.get("window") or {}
            name = {0: "拟合 1", 1: "拟合 2", 2: "独立复核"}.get(event.get("index"), "未知")
            out.append(f"CH5 {name} · {event.get('measurement') or '测点未知'} · 表读 {event.get('voltage_v') or '未知'} V"
                       f" · 均值 {window.get('mean') or '未知'} count · 有效 {window.get('n', '未知')} 个"
                       f" · {window.get('record') or '记录未知'} · tick {window.get('first_tick')}–{window.get('last_tick')}")
        elif kind in ("ch5_saved", "ch5_reuse"):
            action = "已保存" if kind == "ch5_saved" else "载入复核（未应用）"
            out.append(f"CH5 {action} · {event.get('measurement') or '测点未知'} · {event.get('chain') or '测量链未知'}"
                       f" · {event.get('record') or event.get('source') or '来源未知'}")
        if kind != "receipt" or event.get("operation") not in (
                "PREPARE", "PRECHARGE", "RELAY", "CONTACT", "END", "CH5_ENTER", "CH5_RELAY", "CH5_EXIT"):
            continue
        decision = "受理" if event.get("decision") == 0 and not event.get("error") else "未确认"
        values = event.get("request", {}).get("values") or {}
        meters = (f" · 电源侧 {values.get('position_mm', '未知')} V · 电容侧 {values.get('speed_mm_s', '未知')} V"
                  if event["operation"] == "PRECHARGE" else "")
        out.append(f"{COMMANDS[event['operation']]} · {decision} · R5F #{event.get('r5_frame', '未知')}{meters}")
    baseline = report.get("baseline")
    out.append("复位与双高基线 · " + json.dumps(baseline or "未知", ensure_ascii=False))
    for window in report["phase_windows"]:
        slot = "校准后" if window["stage"] == "after" else "校准前"
        out.append(f"{slot} · {window.get('origin', '来源未知')} · 掩码 {window['mask']} · 本轮配置 {window.get('config_version', '未知')}"
                   f" · PL 点数 {window['cal_samples']}")
        out.append(f"PC 观测 {window.get('observations', '未知')} 帧 · tick {window.get('first_tick', '未知')}–"
                   f"{window.get('last_tick', '未知')} · {window.get('condition', '旧记录，工况未分离')}")
        out.append(f"三相版本 {window['versions']} · 零偏 {window['bias_count']} count")
        if window.get("bus_version"):
            ch5 = window.get("ch5") or {}
            out.append(f"CH5 #{window['bus_version']} · {ch5.get('source', '已撤销' if not window['mask'] & 16 else '来源未知')}"
                       f" · Q16 {ch5.get('bias_q16', '—')} · Q24 {ch5.get('gain_q24', '—')}"
                       f" · 独立复核偏差 {ch5.get('check_error_v', '未知')} V · 首帧换算 {window.get('ch5_converted', '未知')}")
            if ch5:
                out.append(_ch5_source(ch5))
            if first := window.get("first_conversion"):
                out.append(f"首次有效换算 · tick {first['tick']} · 原码 {first['raw']} → {first['vdc_v']} V")
        for key in (*CHANNELS, *PHASES):
            out.append(key + " · " + readings(window["pc"][key]))
    if not report["phase_windows"]:
        out.append("三相窗口 · 未知")
    for stop in report.get("stop_checks") or [{}]:
        result = RESULTS.get(stop.get("result"), "未知")
        out.append(stop.get("operation", "STOP") + " 逻辑核对 · " + result + " · 引脚及触点实物待现场核实")
        out.append(json.dumps(stop or "未知", ensure_ascii=False, indent=2))
    out.append("诊断累计与增量 · " + json.dumps(report["diagnostics"] or "未知", ensure_ascii=False, indent=2))
    return out


def readings(stats):
    if not stats or not stats["n"]:
        return "未知"
    spread = f"σ {stats['sigma']:.6g} · 峰峰 {stats['peak_to_peak']:.6g}" if stats["n"] > 1 else "波动未知"
    return f"{stats['n']} 点 · 均值 {stats['mean']:.6g} · {spread}"


LOOP_EVENTS = (("速度环", "speed", "speed_version"), ("位置环", "position", "position_version"),
               ("补偿开始", "start", "starts"), ("补偿结束", "end", "ends"))


class Evidence:
    """Each session belongs to one pair of boot IDs. No communication or control authority."""

    def __init__(self, identity, *, existing=None):
        # An immutable snapshot of this feedback interval's verified configuration.
        # A gap may split statistics without producing another operation.
        self.existing = existing
        self.last_applied = None
        self.boots = pick(identity, "boot net_boot")
        self.prior_fault = None
        self.report = dict(boot_ids=self.boots, firmware_commit=identity.get("firmware_commit"),
                           a53_commit=identity.get("a53_commit"), r5_commit=identity.get("r5_commit"),
                           events=[], diagnostics=[], phase_windows=[], stop_checks=[], first_fault=None,
                           fault_i_observation=None)
        if identity.get("e4_schema"):
            self.report["e4_schema"] = identity["e4_schema"]
            self.report["build_label"] = build_label(identity)
        self.pending = []
        self.loop_events = {}
        self.loop_start = None
        self.motion = self.anchor = self.last_arrival = self.last_warning = None
        self.report["markers"] = []
        self.previous = self.feedback = self.flags = self.diagnostic = self.window = None
        self.frame = self.stop = self.last_stop = None
        self.low_epoch = None
        self.reset_ack = False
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

    def prior_latch(self, e):
        return self.prior_fault == (self.boots["boot"], self.boots["net_boot"], e.get("first_sample"))

    def status(self, r, accepted_reset=False):
        e = r.get("e4", {})
        flags, frame, state = e.get("flags"), r.get("r5_frame"), e.get("state")
        if (type(flags) is not int or type(frame) is not int or not 0 <= frame < 2**32
                or type(state) is not int or state not in range(12)
                or any(k in r and r[k] != value for k, value in self.boots.items())):
            return
        # A status can arrive just before the matching command receipt.
        same_frame = accepted_reset and frame == self.frame and flags == self.flags
        if self.frame is not None and not same_frame and not 0 < (frame - self.frame) % 2**32 < 2**31:
            return
        if e.get("first_reason") == 0 and state != 11:
            self.prior_fault = None
        first = self.flags is None
        if first:
            self.report["baseline"] = dict(
                r5_frame=frame, state=state, flags=flags, healthy=e.get("healthy"),
                reset_fault=e.get("reset_fault"), reset_epoch=e.get("reset_epoch"),
                origin="本轮复位回执" if accepted_reset else "记录开始前已存在")
            if self.prior_latch(e):
                self.report["baseline"].update(pick(e, "first_reason first_sample"))
        # The PL toggle survives STOP. Only an accepted command in this
        # recording can attribute recovery to a reset.
        reset = flags & (RESET_SPENT | RESET_PL)
        if state != 1:
            self.low_epoch = None
            self.reset_ack = False
        elif reset:
            self.low_epoch = None
            if accepted_reset and not self.reset_ack and reset == RESET_SPENT | RESET_PL:
                self.reset_ack = True
                self.event("pl_reset_ack", "PL复位", r5_frame=frame, flags=flags)
        elif e.get("healthy") or flags & HEALTHY or r.get("measurement_fault") == 8:
            # The raw sample can lag the first healthy R5F slot.
            if self.low_epoch is not None:
                self.event("reset_window_closed", "低电平已恢复", r5_frame=frame, reset_epoch=self.low_epoch)
                self.low_epoch = None
        elif e.get("reset_fault") == 13 or r.get("measurement_fault") == 13:
            self.low_epoch = e.get("reset_epoch", 0)
        rising = accepted_reset if first else not self.flags & HEALTHY
        if rising and state == 1 and flags & HEALTHY and not flags & RESET_LOW:
            high = dict(r5_frame=frame, healthy=e.get("healthy"))
            if reset == RESET_SPENT | RESET_PL and self.reset_ack:
                self.event("healthy_after_reset", "双高", **high)
            elif not reset:
                if flags & REOPEN:
                    self.event("reopen_high", "重开双高", **high)
                else:
                    self.event("direct_high", "直接双高", **high)
        self.frame = frame
        if not zero_feedback(e):
            self.window = None
        self.capture_motion(e)
        if e.get("first_reason") and not self.report["first_fault"] and not self.prior_latch(e):
            fault = {k: v for k, v in e.items() if k.startswith("first_") or k in EXIT_EVIDENCE}
            fault["first_sum_q24"] = first_sum_q24(e)
            fault.update(pick(e, "cal_version bus_version"))
            fault["first_peak_raw_q24"] = e.get("first_peak_q24")
            fault["first_peak_q24"] = first_peak_q24(e)
            fault["first_speed_um_s"] = first_speed_um_s(e)
            self.report["first_fault"] = fault
            self.event("first_fault", f"{first_cause(e)} · 三相代数和 {first_sum_text(e)} · 单相电流峰值 {first_peak_text(e)} A", r5_frame=frame, **fault)
        self.flags = flags

    def receipt(self, operation, row, **request):
        fields = pick(row, "id ipc_request_id firmware_request_id decision receipt_tick error r5_frame "
                           "version submitted armed stop_pending drive_status")
        if operation == "an706-bus":
            fields.update(pick(row, "mask boot net_boot"))
        label = COMMANDS.get(operation)
        if row.get("error") or row.get("decision"):
            label = "拒绝" + (label or "")
        elif operation == "RELAY" and row.get("decision") == 0:
            label = "继电器吸合请求已受理"
        self.event("receipt", label, operation=operation, request=request, **fields)
        self.status(row, operation == "CAUSE_CLEARED" and row.get("decision") == 0 and not row.get("error"))

    def stop_result(self, check):
        if check and check.result != "pending" and self.last_stop != (check, check.result):
            self.event("post_stop", check.label + " 停机" + check.text, result=check.result, operation=check.label,
                       request_id=check.record["request"].get("id"))
            self.last_stop = (check, check.result)

    def interrupt_stop(self, reason):
        if self.stop:
            self.stop.interrupt(reason)
            self.stop_result(self.stop)

    def begin_loops(self, sample):
        # Anchor to the last board observation at capture start. A change
        # after this tick can already appear in the first recorded row.
        if not sample or not sample.get("loops") or not all(
                sample.get(k) == v for k, v in self.boots.items()):
            return
        loops = sample["loops"]
        self.loop_start = sample["tick"]
        self.loop_events = {k: loops[c] for _, k, c in LOOP_EVENTS}
        self.report["initial_loops"] = dict(tick=self.loop_start, values=dict(loops))

    def interrupt_assist(self):
        # No post-STOP sample on a broken link. Do not invent a board time
        # or borrow the next session's end counter.
        if self.loop_events.get("start") == self.loop_events.get("end"):
            return
        label = "补偿中断 · 断线，结束时刻未知"
        self.event("assist_interrupted", label, tick=None)
        self.report["markers"].append(dict(label=label, tick=None, sample_id=None, revision=None,
                                           exact=False, observed=self.previous or self.loop_start,
                                           loop="end", reason="link_unknown"))
        self.loop_events["end"] = self.loop_events["start"]

    def finish(self):
        self.interrupt_stop("记录结束，缺少完整停机回读")

    def observe(self, topic, data, applied=None):
        previous = self.stop
        self.stop = observe_stop(previous, self.boots, topic, data)
        if self.stop is not previous:
            self.stop_result(previous)
            self.report["stop_checks"].append(self.stop.record)
            self.event("stop_request", self.stop.label + " 停机待确认", operation=self.stop.label, request_id=data.get("id"))
        self.stop_result(self.stop)
        if topic == "traffic":
            verb = data["verb"]
            if verb == "an706-bus" and data.get("bus_args"):
                version, mask, bias, gain = data["bus_args"]
                self.event("ch5_request", id=data["id"], ticket=data.get("bus_ticket"), **self.boots,
                           version=version, mask=mask, bias_q16=bias,
                           gain_q24=gain, error=data.get("error"))
            if not data.get("error"):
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
            self.diagnostic = None
            if topic != "diagnostic_error":
                self.feedback = self.window = None
        elif topic == "diagnostics":
            self.counters(data)
        elif topic == "sample":
            self.sample(data, applied)

    def counters(self, row):
        if "a53_link" in row:
            self.report["last_link"] = pick(row, "id boot net_boot r5_frame a53_link a53_previous_link")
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

    def sample(self, s, applied=None):
        e = s["e4"]
        tick = s["tick"]
        if self.previous is not None and (tick - self.previous) & TICK_MASK >= 1 << 63:
            self.diagnostic = self.feedback = self.window = None
            self.event("tick_reset", "时基重启")
            applied = None
        if tick == self.previous:
            return
        self.previous = tick
        self.status(s)
        point = pick(s, "tick sample_id r5_frame qep_buffer_requested qep_feedback_qualified measurement_fault "
                        "raw_valid active_enable valid_mask cal_samples")
        point.update(pick(e, "state flags reset_fault reset_epoch drive_status cal_version first_reason "
                             "bus_version bus_sample bus_gain_q24 bus_pending target step"))
        point.update(adc_lanes=s.get("adc_lanes"), vdc_v=s.get("vdc_v") if bus_valid(s) else None)
        raw = adc_value(s, "adc_ch5_raw")
        point.update(ch5_raw=raw, ch5_converted=bus_valid(s), ch5_foc=foc_bus_valid(s))
        fresh = self.stop and self.stop.record["fresh_sample"]
        if fresh and fresh["id"] == s.get("id"):
            fresh.update(pick(point, "ch5_raw ch5_converted ch5_foc"))
        self.raw.add(raw)
        self.report["ch5_raw_count"] = self.raw.result()
        key = tuple(point[k] for k in ("state", "flags", "reset_epoch", "reset_fault", "measurement_fault",
                                      "qep_buffer_requested", "qep_feedback_qualified", "active_enable", "cal_version", "bus_version", "bus_gain_q24", "bus_pending", "target", "step",
                                      "drive_status", "ch5_converted", "ch5_foc"))
        if key != self.feedback:
            self.event("feedback", **point)
            self.feedback = key
        self.mark_motion(s)
        self.phase(s, applied)
        if self.pending:
            s["e4_events"] = " · ".join(self.pending)
            self.pending.clear()

    def mark_motion(self, s):
        e = s["e4"]
        phase, mode = e.get("state"), s.get("adopted_mode")
        revision = s.get("adopted_revision") if phase in (7, 9) and s.get("groups", 0) & 1 else None
        previous, adopted, arrived, last_exit = self.motion or (None, None, False, None)
        now, sid = s["tick"], s["sample_id"]
        # Bound conversion to a verified pair of PC observations in this boot.
        paired = all(value and s.get(k) == value for k, value in self.boots.items())
        span = 0
        if paired and self.anchor:
            delta = now - self.anchor[0]
            if 0 < delta <= TREND_GAP * TICK_HZ and frame_match(delta, sid - self.anchor[1]):
                span = delta // 5000
        self.anchor = (now, sid) if paired else None
        if phase == 11 and self.prior_latch(e):
            # Keep the time anchor without consuming the next fault transition.
            return

        def mark(label, *, tick=None, sample=None, rev=revision, **details):
            if tick is not None:
                frames, remainder = divmod(now - tick, 5000)
                if not remainder and 0 <= frames <= span:
                    sample = (sid - frames * 500) % 2**32
            elif sample is not None:
                frames, remainder = divmod((sid - sample) % 2**32, 500)
                if not remainder and frames <= span:
                    tick = now - frames * 5000
            self.pending.append(label)
            self.report["markers"].append(dict(label=label, tick=tick, sample_id=sample, revision=rev,
                                               exact=tick is not None, observed=now, observed_sample_id=sid, **details))

        loops = s.get("loops")
        if paired and loops:
            if self.loop_start is None:
                self.begin_loops(s)
            for name, key, counter in LOOP_EVENTS:
                value, at = loops[counter], loops[key + "_tick"]
                changed = value != self.loop_events.get(key)
                self.loop_events[key] = value
                elapsed = (at - self.loop_start) & TICK_MASK
                if not changed or not value or (at and not 0 < elapsed < 1 << 63):
                    continue
                reason = loops.get("end_reason", 0) if key == "end" else 0
                kind = {1: "STOP", 2: "故障", 3: "失联"}.get(reason)
                origin = "本机自动恢复" if loops.get(key + "_auto") else ""
                label = f"{name} #{value}"
                if kind or origin:
                    label += f"（{kind or origin}）"
                mark(label, tick=at or None, sample=loops.get(key + "_sample"), rev=None,
                     loop=key, count=value, request=loops.get(key + "_request"),
                     origin=origin, reason=kind)

        ptp = e.get("ptp") or {}
        settled = ptp.get("arrival_revision")
        new_leg = previous is not None and settled and settled != self.last_arrival
        self.last_arrival = settled

        def endpoint():
            leg = ptp["arrival_leg"]
            name = ("单程到位", "首段到 A", "到 B", "返 A")[leg]
            suffix = ""
            if leg == ptp["leg"]:
                suffix = {3: " · 最终保持", 4: " · 取消后保持"}.get(ptp["phase"], "")
            mark(name + suffix, sample=ptp["arrival_sample"], rev=settled, leg=leg, cycles=ptp["cycles"])

        # A zero-dwell reversal may already be adopted at this observation.
        if new_leg and settled != revision:
            endpoint()
        if phase not in (7, 9) or (phase == 9 and previous == 7):
            # Direct takeover starts a new closed loop without an intermediate READY.
            adopted, arrived = None, False
        if revision and mode in range(1, len(MODES)):
            if revision != adopted:
                mark(f"{MODES[mode]}{'给定' if adopted else '启动'}已采用 #{revision}", tick=s.get("adopted_tick"))
                adopted, arrived = revision, False
            if mode == 3 and s.get("host_ready") and not ptp.get("phase") and not arrived:
                mark("位置到位")
                arrived = True
        if new_leg and settled == revision:
            endpoint()
        exit_id = e.get("exit_sample")
        warning = (exit_id, e.get("break_mask"))
        if self.report["firmware_commit"] in EXIT_WARNING_FIRMWARE and warning != self.last_warning:
            self.last_warning = warning
            if previous is not None and (text := exit_warning(e, s)):
                mark(text, sample=e["break_sample"], exit_sample=exit_id, break_mask=warning[1])
        # READY proves a normal exit. Immediate STOP keeps the prior exit ID.
        # If polling missed STOPPING, an accepted END can also prove a wrapped ID of zero.
        exiting = (phase == 10 and previous != 10) or (previous in (7, 9) and phase == 8)
        if phase == 0 and previous not in (0, 10) and self.stop and self.stop.label == "END":
            ack = self.stop.record["receipt"] or {}
            end = ack.get("e4") or {}
            exiting = ack.get("decision") == 0 and end.get("state") == 10 and end.get("exit_sample") == exit_id
        if previous is not None and exit_id is not None and (exiting or (exit_id and exit_id != last_exit)):
            mark("退出模式", sample=exit_id)
        if phase != previous and phase in (0, 8, 11):
            mark({0: "已停止", 8: "READY", 11: "首故障"}[phase], sample=e.get("first_sample") if phase == 11 else None)
        self.motion = phase, adopted, arrived, exit_id
        # Full stamped replies already passed the monotonic frame gate in status().
        if paired and "r5_frame" not in s:
            self.capture_motion(e)

    def capture_motion(self, e):
        # Evidence already belongs to one boot pair. Within it the first
        # sampled P0 (sample, version) identifies a probe, even across wrap.
        def first_p0(p):
            rows = p.get("windows")
            return rows[0][2:4] if rows and p.get("seen", 0) & 1 else None

        probe = e.get("probe") or {}
        frames = e.get("align_frames") or 0
        prior = self.report.get("motion", {})
        prev = prior.get("probe") or {}
        old, new = first_p0(prev), first_p0(probe)
        active = e.get("state") == 7
        # The same latched failure can be read many times (including
        # lean heartbeats). A new frame alone never starts a new probe.
        fault = self.report["first_fault"] or {}
        changed = (old and new and old != new) or (
            "cal_version" in e and "cal_version" in prior and e["cal_version"] != prior["cal_version"])
        latched = e.get("state") == 11 and e.get("first_reason")
        same = latched and fault and not changed and all(
            e[k] == fault[k] for k in ("first_sample", "first_reason", "first_detail")
            if k in e and k in fault)
        # The PWM receipt can fail before ALIGNMENT is visible to the PC.
        failed = latched and (e.get("first_state") == 7 or (
            e.get("first_state") == 6 and e.get("first_target") == 7))
        # A failed first PWM receipt can still report stage 3. A later
        # failure on the same stamped probe cannot start another round.
        if old and new:
            restart = changed
        else:
            restart = (active or failed) and (
                changed or fault or prior.get("flags", 0) & TAKEN_OVER or prior.get("alignment_exit_ok")
                or ("align_frames" in e and frames < prior.get("align_frames", 0)))
        if prior and restart and not same:
            # Keep previous observations (including the captured sample)
            # with their own transaction, never in the new motion summary.
            self.report.setdefault("prior_rounds", []).append(dict(
                motion=prior, first_fault=self.report["first_fault"],
                fault_sample=self.report.pop("fault_sample", None)))
            self.report["first_fault"] = None
            prior = {}
            prev = {}
        if not (active or failed or frames or probe.get("seen") or e.get("angle_switched") or e.get("speed_peaks")):
            return
        if prior and not active and not failed and not frames and not new:
            return  # A cleared STOP/unlock snapshot proves no new outcome.
        row = {k: e[k] for k in (*EXIT_EVIDENCE, "cal_version") if e.get(k) is not None}
        if not probe or probe.get("seen", 0) < prev.get("seen", 0):
            row.pop("probe", None)
        if prior.get("first_reason"):
            row.update({k: v for k, v in prior.items() if k.startswith("first_")})
        for k in ("flags", "first_flags"):
            if prior.get(k, 0) & TAKEN_OVER:
                row[k] = row.get(k, 0) | TAKEN_OVER
        if prior.get("angle_switched") and alignment_complete(prior, self.report["firmware_commit"]):
            row.update(angle_switched=True, align_frames=prior["align_frames"])
        if prior.get("alignment_exit_ok"):
            row["alignment_exit_ok"] = True
        self.report["motion"] = prior | row

    def phase(self, sample, applied):
        # Include the very first matching readback, even if STOP is next.
        if (not zero_feedback(sample["e4"]) or sample.get("reference_permitted") is not False
                or not applied or not applied.matches(sample)):
            self.window = None
            return
        lanes = sample["adc_lanes"][:3]
        versions = [lane["active_version"] for lane in lanes]
        calibrated = bool(applied.cal_version)
        biases = [lane.get("bias_q16") for lane in lanes]
        key = (sample["active_enable"], applied)
        if self.window != key:
            self.window = key
            origin = ("恢复统计" if applied == self.last_applied else
                      "记录前已生效" if applied == self.existing else
                      "CH5 更新" if applied.bus_version and applied.mask & 16 else
                      "CH5 撤销" if applied.bus_version else
                      "校准生效" if calibrated else "配置生效")
            if applied.bus_version and applied.boots and origin in ("CH5 更新", "CH5 撤销"):
                checks = self.report.get("ch5_checks")
                if not checks or checks[-1]["version"] != applied.bus_version or checks[-1]["result"] != "pending":
                    origin = "仅观察设备状态"
            self.last_applied = applied
            self.phase_stats = {k: Moments() for k in (*CHANNELS, *PHASES)}
            self.report["phase_windows"].append(dict(
                condition="仅反馈、输出禁止，零流稳定性须人工核实", observations=0,
                stage="after" if calibrated else "before", first_tick=sample["tick"], origin=origin,
                mask=key[0], config_version=applied.version, qep_epoch=applied.epoch,
                bus_version=applied.bus_version, ch5=applied.evidence, active_lanes=sample["adc_lanes"],
                bus_sample=sample["e4"].get("bus_sample"), bus_gain_q24=sample["e4"].get("bus_gain_q24"),
                valid_mask=sample.get("valid_mask"),
                sample_id=sample.get("sample_id"), vdc_v=sample.get("vdc_v") if bus_valid(sample) else None,
                ch5_converted=bus_valid(sample), ch5_foc=foc_bus_valid(sample), first_conversion=None,
                cal_version=applied.cal_version, versions=versions, bias_q16=biases,
                bias_count=[b/65536 if type(b) is int else None for b in biases],
                cal_samples=sample.get("cal_samples"), source=sample.get("gain_source")))
            self.event("phase_window", origin, origin=origin, tick=sample["tick"])
        window = self.report["phase_windows"][-1]
        if applied.bus_version and applied.mask & 16 and applied.evidence and applied.boots and (
                window["first_conversion"] is None and bus_valid(sample)):
            window["first_conversion"] = dict(tick=sample["tick"], sample_id=sample.get("sample_id"),
                                               raw=adc_value(sample, "adc_ch5_raw"), vdc_v=sample["vdc_v"])
        for field in CHANNELS:
            self.phase_stats[field].add(adc_value(sample, field))
        for key, line in PHASES.items():
            self.phase_stats[key].add(measured(sample, line))
        self.report["phase_windows"][-1]["observations"] += 1
        self.report["phase_windows"][-1].update(last_tick=sample["tick"], pc={k: v.result() for k, v in self.phase_stats.items()})
