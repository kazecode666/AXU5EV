"""Decode the existing AX-04B / AX-05A readbacks for presentation."""

from .telemetry import ADC_VOLTS_PER_COUNT, TICK_HZ
from .parameters import alignment_timing, ALIGNMENT_FIRMWARE

DQ_IDENT = 0x41583501
PWM_HZ = 100_000_000  # Nominal pwm_parameters::CLOCK_HZ
OUTPUT_ALERT = "输出逻辑异常，停止实验并核对候选"
COUNTERS = (
    ("irq_frames", "控制中断 (IRQ)", "R5 已处理的实时帧次数"),
    ("exact_ack_count", "精确应答 (ACK)", "R5 按事件序号应答的次数"),
    ("commits", "参考接受 (COMMIT)", "确认接受的参考包次数"),
    ("overruns", "未应答时丢帧 (overrun)", "旧事件未及时应答时，新到事件被丢失，旧银行保留"),
    ("rejects", "参考拒绝", "参考提交被拒绝的累计次数"),
)
STOP_REASONS = (
    "无停机原因", "收到停止命令", "控制反馈读取失败", "控制接口校验失败",
    "实时事件未及时应答", "运行许可撤销", "PL 保持禁止", "实时反馈无效",
    "重复身份下安全条件变化", "参考包编码失败", "参考提交未确认",
    "控制心跳超时", "达到行程边界",
    "实测相电流超限", "实测速度超限", "保护反馈无效", "实测保护阈值未配置，禁止启动",
    "控制阶段等待超时", "PL 阶段不一致", "母线异常", "原因未确定（需同帧证据）", "驱动故障反馈", "退出判据失效",
    "上电故障反馈异常", "采样配置不匹配", "三相采样异常",
)


DISPLAY_STATES = ("已停止", "反馈监测", "校准中", "预充准备", "已许可", "继电器逻辑开",
                  "驱动使能", "对齐中", "待运行", "运行中", "停机中", "故障停机")


def history_text(text):
    return text.replace("READY", DISPLAY_STATES[8]).replace("PC 趋势", "全程记录").replace("Trace", "单次捕获")


# Wire values in e4_control.h. Earlier revisions multiplexed several
# independent failures onto code 20 and did not latch the triggering sum.
FAULT_DETAILS = {
    1: "配置回读超时", 2: "配置请求被拒", 3: "零偏采集超时", 4: "零偏采集失败或被拒",
    5: "采样点数异常", 6: "三相版本不符", 7: "CH5 版本不符", 8: "通道掩码不符",
    9: "采样有效标志异常", 10: "相电流峰值无效", 11: "零偏验收时 |i_sum| 超过 100 mA",
    21: "辨相 QEP 跳变", 22: "辨相运动余量不足", 23: "辨相速度过高",
    24: "激励前未停稳", 25: "微动响应不足", 26: "正反响应不一致",
    27: "独立推力方向或幅值校验失败", 28: "接管前未停稳",
    29: "跨位置校验不一致或位移不足", 30: "辨相采用或取样异常",
    12: "CH5 生效增益与请求不符", 13: "驱动使能后启动条件失效", 14: "切角后目标闭环未就绪",
}


def alignment_complete(e, commit=None):
    frames = e.get("align_frames")
    if commit is None:
        # Lean status and fault snapshots can omit the build identity.
        return frames in (alignment_timing(None)["done"], alignment_timing(ALIGNMENT_FIRMWARE)["done"])
    return frames == alignment_timing(commit)["done"]


def first_cause(e):
    code, detail = e.get("first_reason"), e.get("first_detail")
    if not code:
        return "无"
    state = e.get("first_state")
    stage = DISPLAY_STATES[state] if type(state) is int and 0 <= state < len(DISPLAY_STATES) else "未知"
    if (e.get("first_flags") or 0) & 32768:
        stage = "CH5 独立标定"
    if (code == 17 and state == 10 and e.get("step") == 2 and e.get("angle_switched")
            and alignment_complete(e) and e.get("exit_mode", 4) == 4
            and not e.get("pwm_off_sample")):
        return "初始对齐已完成，退出时卸流等待超时 · 码 17"
    if code == 17 and state == 10:
        mode = ("待机", "电流闭环", "速度闭环", "位置闭环", "初始对齐", "电压开环")
        name = mode[e["exit_mode"]] if e.get("exit_mode") in range(len(mode)) else "当前模式"
        step = EXIT_STEPS[e["step"]] if e.get("step") in range(len(EXIT_STEPS)) else "阶段回读"
        action = "停止" if (e.get("first_flags") or 0) & (1 << 19) else "退出"
        return f"{action}{name}时，等待{step}超时 · 码 17"
    cause = stop_reason(code)
    if code == 20:
        if e.get("first_state") != 2 or detail not in (3, 4, 5, 11):
            return f"阶段 {stage} · 码 20 · {cause}"
        cause = "三相零偏校准失败"
    elif code == 19 and (e.get("first_flags") or 0) & 32768:
        cause = "独立预充许可丢失"
    item = FAULT_DETAILS.get(detail)
    flags = e.get("first_sample_flags")
    if isinstance(flags, int):
        if detail == 5:
            item += f" {flags >> 16}/1024"
        elif detail == 8:
            item += f" 实际 {(flags >> 10) & 31} / 期望 {e.get('first_expected_enable', '未知')}"
        elif detail in (2, 4, 9):
            item += f" 0x{flags:x}"
    if detail in (6, 7):
        key = "cal_version" if detail == 6 else "bus_version"
        item += f" 实际 {e.get('first_' + key, '未知')} / 期望 {e.get(key, '未知')}"
    return f"阶段 {stage} · 码 {code} · {cause}" + (f" · {item}" if item else "")


EXIT_STEPS = ("待机", "减速", "卸流", "关 PWM", "撤使能", "释放继电器")
PROBE_STEPS = ("未开始", "辨识中 · 首窗", "辨识中 · 配对", "候选角校验", "接管确认")
ALIGN_STEPS = ("未开始", "升流", "保持", "降流", "切角")
MODES = ("停止", "电流", "速度", "位置", "对齐", "电压")
TAKEN_OVER = 1 << 20
EXIT_EVIDENCE = ("state", "flags", "first_flags", "first_state", "first_reason", "first_detail", "first_sample",
                 "step", "wait", "settled", "exit_mode", "break_mask", "break_sample", "align_frames",
                 "angle_switched", "alignment_exit_ok", "exit_sample", "pwm_off_sample", "en_off_sample",
                 "relay_off_sample", "hold_count", "drop_count", "hold_position_mm", "drop_position_mm",
                 "hold_speed_um_s", "drop_speed_um_s", "speed_peaks", "v_limit", "probe")


def exit_warning(e, sample):
    """app19 reuses the interruption fields for the union of exit warnings."""
    mask, sid = e.get("break_mask", 0), e.get("break_sample")
    row = sample if sid is not None and sample.get("sample_id") == sid else {}
    items = []
    speed = row.get("speed_mm_s")
    if speed is None and mask & 2 and sid is not None:
        peaks = e.get("speed_peaks")
        measured = sample.get("e4", {})
        if peaks is None and all(measured.get(k) == e.get(k) for k in ("exit_sample", "break_sample", "cal_version")):
            peaks = measured.get("speed_peaks")
        speed = next((p["speed_um_s"] / 1000 for p in peaks or () if p["sample"] == sid), None)
    for bit, label, value in ((2, "实测速度", speed), (4, "速度参考", row.get("speed_ref_mm_s"))):
        if mask & bit:
            items.append(label + (f" {value:g} mm/s" if value is not None and abs(value) > 1 else "绝对值超过 1 mm/s"))
    if mask & 8:
        dq = [f"{axis} {row[axis + '_a']:g} A" for axis in ("id_ref", "iq_ref") if row.get(axis + "_a")]
        items.append("d/q 给定未归零" + (" " + "、".join(dq) if dq else ""))
    return f"退出告警 #{e['exit_sample']} · " + "、".join(items) if items else ""


def exit_text(e, *, warnings=False):
    if e.get("first_state") != 10 or not e.get("step"):
        return ""
    mask = e.get("break_mask")
    broken = [name for i, name in enumerate(("单相绝对值", "实测速度", "速度参考", "dq 给定未归零"))
              if (mask or 0) & (1 << i)]
    why = "未知" if mask is None else "无记录" if not broken else "、".join(broken) + f" #{e.get('break_sample')}"
    step = e["step"]
    label = EXIT_STEPS[step] if step in range(len(EXIT_STEPS)) else "未知"
    detail = (f"退出告警 {why}" if warnings else
              f"连续达标 {e.get('settled', '—')} 拍 · 上次中断 {why}")
    return (f"退出 {step} · {label} · 等待 {e.get('wait', '—')} 拍 · {detail}"
            f" · 当时 PL {e.get('first_stage', '—')} / 请求 {e.get('first_target', '—')}")


def snapshot_groups(entry):
    snapshot = entry.get("snapshot") or {}
    if not isinstance(snapshot, dict):
        snapshot = {}
    for prefix in ("设备回读", "本机构建", "开始时已确认"):
        yield next((v for k, v in snapshot.items() if k.startswith(prefix) and isinstance(v, dict)), {})


def archived_motion(entry, fault=None):
    """Both the overview and export use only the stored schema."""
    report = entry.get("e42") or {}
    motion = report.get("motion") or fault or report.get("first_fault") or {}
    schema = (next(snapshot_groups(entry)).get("e4_schema") or
              (entry.get("device") or {}).get("e4_schema") or report.get("e4_schema"))
    commit = report.get("firmware_commit") or (entry.get("device") or {}).get("firmware_commit")
    return {"probe": None, **motion, "firmware_commit": commit} if schema == 10 and motion else motion


def alignment_text(e, sample, *, history=False):
    """Travel zero and the latched electrical origin are independent."""
    import math

    def degrees(key, valid):
        value = sample.get(key)
        return f"{math.degrees(value) % 360:.3f}°" if valid and value is not None else "—"

    qep = degrees("encoder_angle_rad", sample.get("encoder_angle_valid") and sample.get("qep_feedback_qualified"))
    foc = degrees("electrical_angle_rad", sample.get("groups", 0) & 4 and sample.get("pwm_receipt"))
    complete = e.get("angle_switched") and alignment_complete(e, e.get("firmware_commit"))
    available = not history and e.get("flags", 0) & 128 and e.get("state") in (6, 8, 9) and sample.get("qep_feedback_qualified")
    state = "历史记录" if history else "本轮可用" if available else "当前不可用"
    lines = [f"QEP 原始电角 {qep}    FOC 采用角 {foc}    {state}"]
    if "probe" in e:
        p = e.get("probe") or {}
        error = p.get("error")
        if error:
            status = "失败 · " + FAULT_DETAILS.get(20 + error, "未知")
        elif e.get("first_reason") and (e.get("first_state") == 7 or
                                      e.get("first_state") == 6 and e.get("first_target") == 7):
            status = "失败 · " + first_cause(e)
        elif complete:
            status = "本次已验证" if history or available else "已完成校验 · 当前不可用"
        elif e.get("state") == 7:
            status = "辨识中"
        else:
            status = "校验结果未知"
        if complete:
            ok = e.get("alignment_exit_ok")
            taken = ((e.get("flags") or 0) | (e.get("first_flags") or 0)) & TAKEN_OVER
            status += " · 闭环接管成功" if taken else " · 正常退出 " + ("成功" if ok else "未确认")
        lines.append("四方向微动 · " + status)
        seen, windows = p.get("seen", 0), p.get("windows") or []
        for i, label in enumerate(("+α", "−α", "+β", "−β", "校验 1", "校验 2")):
            row = windows[i] if i < len(windows) else None
            if not seen & (1 << i) or not row or len(row) != 4:
                lines.append(f"{label}  未知")
                continue
            count, response, sid, version = row
            lines.append(f"{label}  x {count} µm  R {response} µm  #{sid}  P0 v{version}")
        candidate = (e.get("align_frames") or 0) >= alignment_timing(e.get("firmware_commit"))["latch"] and error not in (5, 6)
        if candidate and e.get("hold_position_mm") is not None:
            lines.append(f"候选锁存 x_rel {e['hold_position_mm']:+.4f} mm")
        if complete and e.get("drop_position_mm") is not None:
            lines.append(f"校验结束 x_rel {e['drop_position_mm']:+.4f} mm")
        def angle(key):
            return f"{math.degrees(p[key])%360:.3f}°" if candidate and p.get(key) is not None else "未知"
        lines.append(f"候选电角 {angle('theta')}  偏置 {angle('bias')}  ·  QEP + 偏置，整周折返")
        lines.append(f"相对位置 {p.get('low', '未知')} … {p.get('high', '未知')} µm"
                     f"  累计路程 {p.get('path', '未知')} µm")
    elif complete:
        ok = e.get("alignment_exit_ok")
        result = "成功" if ok else "失败" if e.get("first_state") == 10 and e.get("exit_mode", 4) == 4 else "未确认"
        outcome = "闭环接管成功" if ((e.get("flags") or 0) | (e.get("first_flags") or 0)) & TAKEN_OVER else f"正常退出 {result}"
        lines.append(f"控制器已完成 {e['align_frames']} 拍并切角 · {outcome} · 磁极与偏置重复性待实机复核")
        positions = {}
        for key, label in (("hold", "保持末"), ("drop", "降流末")):
            count = e.get(key + "_count")
            speed = e.get(key + "_speed_um_s")
            x = e.get(key + "_position_mm")
            count = "—" if count is None else signed32(count)
            # Older records did not latch x. Only use an equal encoder count in the same reference frame.
            if x is None and history and sample.get("position_valid") and sample.get("qep_count") == count:
                x = sample.get("position_mm")
            positions[key] = x
            speed = "—" if speed in (None, -2147483648) else f"{speed/1000:+g}"
            pos = "—" if x is None else f"{x:+.4f}"
            lines.append(f"{label}    QEP {count}    x_rel {pos} mm    v {speed} mm/s")
        hold, drop = positions["hold"], positions["drop"]
        if hold is not None and drop is not None:
            lines.append(f"回移 {drop - hold:+.3f} mm")
        elif e.get("drop_count") is not None and e.get("hold_count") is not None:
            delta = signed32((e["drop_count"] - e["hold_count"]) % 2**32)
            lines.append(f"回移 {delta / 1000:+.3f} mm")
        if hold is None:
            lines.append("电角零点 x_align 未知 · 行程零点处偏置未知")
        else:
            lines.append(f"电角零点 x_align {hold:+.4f} mm · 行程零点处偏置 {(-12*hold)%360:+.3f}°\n"
                         "控制角 = 360° × (x_rel − x_align) / 30 mm，按 360° 取模")
    if history and e.get("speed_peaks"):
        lines.append(PEAK_CAPTION)
        for name, value, sample_id, trip in peak_rows(e):
            lines.append(f"{name}   {value} mm/s   #{sample_id}   超速保护{trip}")
    return "\n".join(lines)


PEAK_CAPTION = "各阶段最大 |v| 对应的有符号实测速度 · 5 ms 滑窗 · 分辨率 0.2 mm/s"


def fault_peak(latch, sample):
    """Use the same phase and substep key as R5F e4_record_peak."""
    state = latch.get("first_state")
    if latch.get("first_sample") is None or sample.get("sample_id") != latch["first_sample"]:
        sample = {}
    step = {7: sample.get("alignment_state"),
            9: sample.get("adopted_mode") if sample.get("p0_valid") else None,
            10: latch.get("step")}.get(state, 0)
    if state not in range(1, 11) or (state in (7, 9, 10) and not step):
        return "未知"
    matches = [p for p in latch.get("speed_peaks") or ()
               if p.get("state") == state and p.get("step", 0) == step]
    if len(matches) != 1 or matches[0].get("speed_um_s") is None:
        return "未知"
    name, speed, _, _ = next(peak_rows(dict(latch, speed_peaks=matches)))
    return f"{name} {speed} mm/s"


def peak_rows(e):
    for peak in e.get("speed_peaks") or ():
        phase, step = peak.get("state"), peak.get("step")
        group = {7: PROBE_STEPS if "probe" in e else ALIGN_STEPS, 9: MODES, 10: EXIT_STEPS}.get(phase, ())
        name = DISPLAY_STATES[phase] if phase in range(len(DISPLAY_STATES)) else "未知"
        if step in range(len(group)):
            name += " · " + group[step]
        speed = peak.get("speed_um_s")
        enabled = peak.get("trip_enabled")
        yield (name, "未知" if speed is None else f"{speed/1000:+g}", peak.get("sample", "未知"),
               "未知" if enabled is None else "启用" if enabled else "关闭")


def signed32(value):
    return value - (1 << 32) if value & 0x80000000 else value


def flag(word, bit):
    return bool(word & (1 << bit))


def tick64(words, low):
    return words[low] + (words[low + 1] << 32)


def seconds(tick):
    return f"{tick / TICK_HZ:.6f} s"


def on_off(value):
    return "开启" if value else "关闭"


def request(value):
    return "请求" if value else "未请求"


def reference_requests(flags):
    names = ("PWM", "RELCON", "ENCON", "F_Reset", "缓冲禁止")
    return "、".join(name for bit, name in enumerate(names) if flag(flags, bit)) or "无请求"


def pwm_permission(mask, period):
    if period <= 0 or type(mask) is not int or not 0 <= mask <= 0x7F:
        return "未知"
    if not flag(mask, 6):
        return "禁止（总许可关闭）"
    if mask == 0x7F:
        return "全部许可"
    channels = ("A 上管", "B 上管", "C 上管", "A 下管", "B 下管", "C 下管")
    allowed = "、".join(name for bit, name in enumerate(channels) if flag(mask, bit))
    return f"部分许可（{allowed}）" if allowed else "禁止（六路均关闭）"


def stop_reason(code):
    return STOP_REASONS[code] if 0 <= code < len(STOP_REASONS) else f"未知代码 ({code})"


def fault_summary(code, profile=None):
    if profile == 3:
        lanes = "/".join(name for bit, name in enumerate(("ERRI", "ERRU")) if flag(code, bit))
        detail = (lanes or "分路未判故障") if flag(code, 3) else "分路不可判定"
        return f"{'聚合禁止' if flag(code, 2) else '聚合未禁止'} · {detail} (0x{code:02X})"
    if not code:
        return "无帧故障 (0x00)"
    names = [name for bit, name in enumerate(("ERRI", "ERRU")) if flag(code, bit)]
    if code & ~3:
        names.append("其他故障")
    return f"{'、'.join(names)} 判故障 (0x{code:02X})"


def counter_deltas(previous, current):
    if previous is None:
        return None, "等待下次手动读取"
    ticks = current["rt_tick"] - previous["rt_tick"]
    frames, remainder = divmod(ticks, 5000)
    changes = [current[key] - previous[key] for key, _, _ in COUNTERS]
    id_step = current["rt_sample_id"] - previous["rt_sample_id"]
    an706 = current["words"][:2] == [0x41374331, 2]
    expected_step = frames * 500
    id_ok = id_step == expected_step
    if an706:
        # An increasing PL tick and a window shorter than one ID cycle can
        # identify a normal ID wrap. Cumulative counter wraps remain invalid.
        id_ok = 0 < expected_step < 2**32 and id_step % 2**32 == expected_step
    irq_ok = (0 < changes[0] <= frames and flag(previous["status"], 6) and flag(current["status"], 6)
              if an706 else changes[0] == frames)
    if (frames <= 0 or remainder or not id_ok or not irq_ok
            or previous["words"][:2] != current["words"][:2]
            or any(delta < 0 or delta > frames for delta in changes)):
        return None, "端点不可比"
    note = "与上次手动读取比较 · 跨采样 ID 回卷" if an706 and id_step < 0 else "与上次手动读取比较"
    return changes, note


def snapshot_fields(data, profile, previous, deltas):
    if profile == 3:
        return an706_snapshot_fields(data)
    words = data["words"]
    quality = words[2]
    io = words[78]
    extended = words[77] == DQ_IDENT
    real = profile == 2
    frozen_tick = tick64(words, 4)
    rt_seen = flag(data["status"], 6)
    same_identity = rt_seen and data["rt_sample_id"] == words[3] and data["rt_tick"] == frozen_tick
    ctrl = flag(io, 11)
    output_alert = extended and bool(io & 0x380 or real and not flag(io, 10))
    output_warning = "物理输出待测" if extended else "此次诊断无 PL 输出逻辑回读"
    if extended and real and data["rt_ctrl_enable"] != ctrl:
        output_warning = "缓冲命令与 PL 回读不同，请核对时间和门控"
    if output_alert:
        output_warning = OUTPUT_ALERT
    out = {key: on_off(flag(io, bit)) if extended else "无输出逻辑回读"
           for key, bit in (("pwm_en", 7), ("relcon", 8), ("encon", 9), ("ctrl_en", 11))}
    out.update(
        ctrl_request=request(bool(data["rt_ctrl_enable"])),
        f_reset=("未请求" if flag(io, 10) else "复位请求") if extended else "无输出逻辑回读",
        pwm_stop=("禁止" if flag(io, 6) else "未置位") if extended else "—",
        reference_valid=("有效" if flag(io, 5) else "无效") if extended else "—",
        reference=reference_requests(io) if extended else "—",
        r5_reference=reference_requests(((data["rt_drive_flags"] >> 1) & 1)
                                        | ((data["rt_drive_flags"] >> 3) & 0x1E)) if rt_seen else "—",
        output_warning=output_warning,
        output_alert=output_alert,
    )

    fault = data["rt_fault"]
    out["fault_summary"] = fault_summary(fault) if rt_seen else "等待实时帧"
    out["stop_reason"] = stop_reason(data["stop_reason"])
    for bit, key in enumerate(("erri", "erru")):
        verdict = "低有效判故障" if flag(fault, bit) else "未判故障"
        if not rt_seen:
            out[key] = "等待实时帧"
        elif profile == 1:
            out[key] = "SELFTEST 外部输入不参与"
        elif real and same_identity and extended and data["rt_ctrl_enable"] == ctrl:
            if ctrl:
                out[key] = verdict
            elif flag(fault, bit):
                out[key] = "反馈不可判定 · 控制器按故障处理"
            else:
                out[key] = "反馈不可判定 · 此帧未判故障，请核对"
        else:
            verdict = "控制器判故障" if flag(fault, bit) else "控制器未判故障"
            out[key] = f"{verdict} · 输入状态待核对"

    if real:
        qep_source = "物理反馈未确认"
        if extended and not ctrl:
            qep_source = "输入缓冲关闭 · 物理反馈未确认"
    else:
        qep_source = "内部合成输入" if profile == 1 else "输入来源待确认"
    z_seen = flag(quality, 10)
    illegal_delta = "—"
    if deltas is not None:
        before = previous["words"]
        tick_delta = frozen_tick - tick64(before, 4)
        frames, remainder = divmod(tick_delta, 5000)
        if frames > 0 and not remainder and words[3] - before[3] == frames * 500 and words[20] >= before[20]:
            illegal_delta = f"+{words[20] - before[20]}"
    foc = (words[41] & 6) == 2 and words[42:45] == words[3:6]
    out.update(
        qep_source=qep_source,
        qep_count=f"{signed32(words[16])} count" if flag(quality, 9) else "接收器未就绪",
        z_seen="已见" if z_seen else "未见",
        z_count=f"{signed32(words[17])} count" if z_seen else "—",
        z_time=seconds(tick64(words, 18)) if z_seen else "—",
        illegal=f"{words[20]} 次　·　增量 {illegal_delta}",
        encoder_angle=f"{signed32(words[33]) + words[32] / 2**32:.5f} rad"
        if flag(quality, 11) else "无有效电角",
        foc_angle=f"{signed32(words[52]) + words[51] / 2**32:.5f} rad" if foc else "无同帧控制角",
        foc_reference=str(words[45]) if foc else "—",
        frozen_frame=f"#{words[3]}　·　{seconds(frozen_tick)}",
        rt_frame=f"#{data['rt_sample_id']}　·　{seconds(data['rt_tick'])}" if rt_seen else "等待实时帧",
    )

    for channel, name in enumerate(("a", "b")):
        captured = flag(quality, channel)
        calibrated = flag(quality, 5 + channel)
        out[f"raw_{name}"] = str(words[6 + channel]) if captured else "捕获无效"
        out[f"otr_{name}"] = ("超量程" if flag(quality, 3 + channel) else "未置位") if captured else "—"
        out[f"offset_{name}"] = f"{signed32(words[11 + channel]) / 2**16:.3f}" if calibrated else "未完成"
        out[f"cal_{name}"] = "完成" if calibrated else "未完成"
        out[f"accum_{name}"] = str(words[13 + channel])
    out["cal_version"] = str(words[15])
    out["currents"] = " / ".join(f"{signed32(value) / 2**24:.4f}" for value in words[8:11]) + " Apeak" \
        if (quality & 0x1FF) == 0xE7 else "无有效电流"

    period = data["pwm_period"]
    deadtime = data["pwm_deadtime"]
    compare = data["pwm_compare"]
    adopted = data["pwm_receipt_coherent"] and period > 0 and all(0 <= 2 * c <= period for c in compare)
    out.update(
        pwm_period=f"{1e6 * period / PWM_HZ:.3f} µs　·　{PWM_HZ / period / 1000:.3f} kHz" if period else "—",
        deadtime=f"{1e6 * (deadtime & 0xFFFF) / PWM_HZ:.3f} / {1e6 * (deadtime >> 16) / PWM_HZ:.3f} µs"
        if period else "—",
        pwm_permission=pwm_permission(data.get("pwm_use_permission"), period),
        pwm_adopted=f"序号 {data['pwm_adopted_sequence']}" if adopted else "未取得有效生效记录",
        pwm_duty=" / ".join(f"{200 * c / period:.2f}%" for c in compare) if adopted else "—",
        voltage=" / ".join(f"{signed32(value) / 2**20:.4f}" for value in words[75:77]) + " V"
        if extended and foc and flag(words[41], 0) else "无有效计算电压",
    )
    return out


def an706_snapshot_fields(data):
    words = data["words"]
    quality, state = words[2], words[26]
    fault = data["rt_fault"]
    rt_seen = flag(data["status"], 6)
    foc = (words[41] & 6) == 2 and words[42:45] == words[3:6]
    period, deadtime = data["pwm_period"], data["pwm_deadtime"]
    compare = data.get("pwm_compare", [])
    adopted = (data.get("pwm_receipt_coherent") and period > 0 and len(compare) == 3 and
               all(0 <= 2 * value <= period for value in compare))
    z_seen = flag(state, 0)
    lines = []
    for lane, name in enumerate(("Ia", "Ib", "Ic", "Idc", "Vdc")):
        value = words[10 + lane] if lane == 4 else signed32(words[10 + lane])
        reading = f"{value / 2**24:.5g} {'V' if lane == 4 else 'A'}" if flag(quality, lane) else "无效"
        lines.append(f"{name}　{reading}　零偏 {signed32(words[34+lane])/2**16:.3f} count"
                     f"　{'启用' if flag(state, 15+lane) else '停用'}")
    receipts = [name for bit, name in enumerate(("进行中", "配置拒绝", "取消或失败", "超时", "START 拒绝", "完成"), 12)
                if flag(quality, bit)]
    cal = f"零偏标定 {words[23]} / 1024　{'、'.join(receipts) or '等待'}"
    frozen_tick = tick64(words, 4)
    current_sum = signed32(words[16]) * 256.0 + words[15] / 2**24
    sum_text = f"三相和 {current_sum:.5g} A" if flag(quality, 5) else "三相和 —"
    adc_details = "\n".join([*lines, sum_text, cal,
                             f"FOC 使用 Vdc {words[55] / 2**24:.5g} V" if foc else "FOC 使用 Vdc —"])
    raw_valid = (quality & 0x780) == 0x80  # Same qualification as R5 read_an706.
    error = (quality >> 8) & 7
    raw_lines = [f"手动快照 · 采集{'有效' if raw_valid else '无效'} · ADC 错误码 {error}"
                 + (" · 本槽撤销" if flag(quality, 11) else ""),
                 f"CONVST {words[22]} · 冻结帧 #{words[3]} · tick {frozen_tick}",
                 "带符号原码 / 名义输入电压（±5 V）"]
    for lane in range(8):
        packed = (words[6 + lane // 2] >> (16 * (lane % 2))) & 0xffff
        raw = packed - 65536 if packed & 0x8000 else packed
        value = f"{raw} count / {raw * ADC_VOLTS_PER_COUNT:+.6f} V" if raw_valid else "— / —"
        raw_lines.append(f"CH{lane + 1}   {value}")
    readback = {
        "an706_raw": "\n".join(raw_lines), "an706_adc": adc_details, "output_warning": "设计为功率禁止 · 物理输出待测", "output_alert": False,
        "ctrl_request": request(bool(data["rt_ctrl_enable"])), "ctrl_en": "无实际输出回读", "f_reset": "无实际输出回读",
        "pwm_en": "无实际输出回读", "relcon": "无实际输出回读", "encon": "无实际输出回读",
        "pwm_stop": "无快速禁止信号回读",
        "inhibit_latch": "保持禁止" if flag(data["status"], 1) else "未锁存禁止",
        "reference_valid": "有效" if flag(data["status"], 4) else "无效",
        "r5_reference": reference_requests(((data["rt_drive_flags"] >> 1) & 1) |
                                           ((data["rt_drive_flags"] >> 3) & 0x1E)) if rt_seen else "—",
        "fault_summary": ("聚合保护有效" if flag(fault, 2) else "未触发聚合保护") if rt_seen else "等待反馈",
        "stop_reason": stop_reason(data["stop_reason"]),
        "qep_source": "已请求开启 · 物理接线待确认" if data["rt_ctrl_enable"] else "编码器反馈未开启",
        "receiver_ready": ("数字接收器就绪" if flag(data["rt_quality"], 0) else "数字接收器未就绪") if rt_seen else "—",
        "qep_count": f"{signed32(words[24])} count", "z_seen": "已见" if z_seen else "未见",
        "z_count": str(signed32(words[27])) if z_seen else "—", "z_time": seconds(tick64(words, 28)) if z_seen else "—",
        "illegal": str(words[25]), "encoder_angle": (
            f"{signed32(words[31]) + words[30]/2**32:.5f} rad · 未标定"
            if flag(state, 1) else "无有效电角"),
        "foc_angle": f"{signed32(words[52])+words[51]/2**32:.5f} rad" if foc else "无同帧控制角",
        "foc_reference": (f"Id {signed32(words[49])/2**24:.4f} A / Iq {signed32(words[50])/2**24:.4f} A"
                          if foc else "—"), "pwm_period": f"{period / 100:.3f} µs" if period else "—",
        "deadtime": f"{(deadtime & 0xffff)/100:.3f} / {(deadtime >> 16)/100:.3f} µs" if period else "—",
        "pwm_permission": pwm_permission(data.get("pwm_use_permission"), period),
        "pwm_adopted": "有有效采用记录" if adopted else "未取得有效采用记录",
        "pwm_duty": " / ".join(f"{200 * value / period:.2f}%" for value in compare) if adopted else "—",
        "voltage": " / ".join(f"{signed32(value) / 2**20:.4f}" for value in words[75:77]) + " V"
        if foc and flag(words[41], 0) else "无同帧计算电压",
        "frozen_frame": f"#{words[3]} · {seconds(frozen_tick)}",
        "rt_frame": f"#{data['rt_sample_id']} · {seconds(data['rt_tick'])}" if rt_seen else "等待实时帧",
    }
    for bit, name in enumerate(("erri", "erru")):
        readback[name] = ("低有效判故障" if flag(fault, bit) else "未判故障") if rt_seen and flag(fault, 3) else "不可判定"
    return readback
