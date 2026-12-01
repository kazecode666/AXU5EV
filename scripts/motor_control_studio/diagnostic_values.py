"""Decode the existing AX-04B / AX-05A readbacks for presentation."""

from .telemetry import TICK_HZ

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
)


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


def fault_summary(code):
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
    # A reset or numeric wrap cannot be distinguished with these fields alone.
    if (frames <= 0 or remainder or id_step != frames * 500 or changes[0] != frames
            or previous["words"][:2] != current["words"][:2]
            or any(delta < 0 or delta > frames for delta in changes)):
        return None, "端点不可比"
    return changes, "与上次手动读取比较"


def snapshot_fields(data, profile, previous, deltas):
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
