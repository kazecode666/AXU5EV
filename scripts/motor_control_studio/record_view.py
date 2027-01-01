"""Read-only presentation of archived fields. Never consult the connected controller."""

from .e42_stop import RESULTS
from .diagnostic_values import first_cause, alignment_text, exit_text
from .parameters import APP23, APP24, APP24B, APP25, ALIGNMENT_FIRMWARE, APP23_PR121, APP23_PR122, D5_FIRMWARE
from .selection import MODES, FIELDS, adopted
from .tuning import PARAMS


LIMITS = {"i_trip": ("相电流保护", "A"), "v_trip": ("速度保护", "mm/s"),
          "v_margin": ("速度余量", "mm/s")}


def snapshot_groups(entry):
    snapshot = entry.get("snapshot") or {}
    if not isinstance(snapshot, dict):
        snapshot = {}
    for prefix in ("设备回读", "本机构建", "开始时已确认"):
        yield next((v for k, v in snapshot.items() if k.startswith(prefix) and isinstance(v, dict)), {})


def parameters(entry):
    device, local, choice = snapshot_groups(entry)
    if device.get("build_label"):
        yield "回读 · 版本", device["build_label"], ""
    for name, value in choice.get("给定", {}).items():
        yield "启动前确认 · " + name, value, ""
    for key, value in device.items():
        if "_ref_" in key and value is not None:
            name, _, unit = key.partition(" [")
            yield "回读 · " + name, value, unit.rstrip("]")
    for key, value in local.items():
        field, _, unit = key.partition(" [")
        if isinstance(value, (int, float, str)):
            name, units = PARAMS.get(field, LIMITS.get(field, (field, unit.rstrip("]"))))
            if field == "v_trip" and device.get("firmware_commit") == D5_FIRMWARE:
                name = "速度保护（初始对齐除外）"
            if field == "v_trip" and device.get("firmware_commit") in (APP23_PR121, APP23_PR122, APP23, APP24, APP24B, APP25, ALIGNMENT_FIRMWARE):
                name = "速度保护（有 PWM 输出且非初始对齐）"
            if field in LIMITS and local.get("trip_ready", device.get("trip_ready")) is False:
                value = "未配置"
            yield "本地 · " + name, f"{value:.8g}" if isinstance(value, float) else value, units
    for window in (entry.get("e42") or {}).get("phase_windows", ()):
        if window.get("cal_version"):
            for i, value in enumerate(window.get("bias_count", ()), 1):
                yield f"CH{i} 零偏", value, "count"


def applied_text(sample):
    mode = sample.get("adopted_mode")
    if mode not in MODES or not mode or not sample.get("adopted_revision") or not sample.get("p0_valid"):
        return "采用值未知"
    readings = "  ".join(f"{FIELDS[k][0]} {v:+.7g} {FIELDS[k][1]}" for k, v in adopted(sample, mode).items())
    return f"{MODES[mode]} · 采用 #{sample['adopted_revision']}  {readings}".rstrip()


def overview(entry, rows=()):
    device, local, choice = snapshot_groups(entry)
    evidence = entry.get("e42") or {}
    windows = evidence.get("phase_windows", [])
    checks = evidence.get("stop_checks") or [{}]
    fault = evidence.get("first_fault") or {}
    # app16 stored the exit counters in the trend, separate from the latch.
    sample = next((r for _, r in rows if r and r.get("e4", {}).get("first_reason")
                   and r["e4"].get("first_sample") == fault.get("first_sample")), {})
    if sample:
        fault = {**sample["e4"], **fault}
    motion = evidence.get("motion") or fault
    # app16 did not store relative x at the latch. Only the matched fault
    # frame during alignment exit proves the travel reference for that run.
    packet = evidence.get("fault_sample") or {}
    position = packet.get("sample") or {}
    if not (motion is fault and fault.get("first_state") == 10 and fault.get("exit_mode", 4) == 4
            and position.get("sample_id") == fault.get("first_sample")
            and position.get("qep_feedback_epoch") and position.get("qep_feedback_qualified")
            and all(packet.get(k) == evidence.get("boot_ids", {}).get(k) and packet.get(k)
                    for k in ("boot", "net_boot"))):
        position = {}
    if motion.get("hold_position_mm") is not None:
        position = next((r for _, r in rows if r and r.get("position_valid")
                         and r.get("e4", {}).get("hold_position_mm") == motion["hold_position_mm"]), {})
    operation = checks[-1].get("operation", "STOP")
    stop = RESULTS.get(checks[-1].get("result"), "未知")
    zero = "未知"
    if windows:
        last = windows[-1]
        zero = ("已校准" if last.get("cal_version") else "校准前") + " · " + last.get("origin", "来源未知")
    mode = choice.get("已确认模式") or MODES.get(device.get("mode")) or device.get("模式") or "未知"
    if device.get("trip_ready") is False:
        mode = "监测与校准"
    refs = "  ".join(f"{k} {v}" for k, v in choice.get("给定", {}).items()
                     if v is not None and not (mode == "位置闭环" and k.startswith("x_ref")))
    if mode == "位置闭环" and choice:
        refs = ("保持当前位置  " + refs).rstrip()
    motor = entry.get("motor") or local.get("电机") or "未知"
    cause = first_cause(fault) if fault.get("first_reason") else "未记录"
    if fault:
        v = fault.get("first_speed_um_s") if fault.get("first_speed_valid") else None
        limit = fault.get("first_v_limit_um_s")
        speed = "未知" if v is None else f"{v/1000:+g} mm/s"
        trip = "未知" if limit is None else f"±{limit/1000:g} mm/s" if limit else "未启用"
        cause += f"\n{exit_text(fault)}\n故障拍速度 {speed} · 超速保护 {trip}"
    if device.get("e4_schema") == 10:
        motion = {"probe": None, **motion}
    if motion.get("angle_switched") or motion.get("speed_peaks") or motion.get("probe"):
        cause += "\n" + alignment_text(motion, position, history=True)
    trigger = entry.get("trigger_reference")
    detail = ("启动前确认  " + refs) if refs else ""
    if device.get("start_adoption") and not trigger:
        detail = (detail + "\n开始记录时  " + device["start_adoption"]).strip()
    if trigger:
        detail = (detail + "\n触发拍  " + trigger).strip()
    if entry.get("last_disconnect"):
        last = entry["last_disconnect"][-1]
        context = entry.get("link_context", {})
        history = context.get("last_status")
        detail += f"\n通信中断 · 输出未知 · 末次请求 #{last['id']} {last['verb']} · 已收 {last.get('rx_bytes', '未知')} B"
        if last.get("rx_reads") is not None:
            detail += f" · 读取 {last['rx_reads']} 次"
        if last.get("error"):
            detail += " · " + last["error"]
        if context.get("tcp_session"):
            detail += f"\n启动号 R5F / A53 {context.get('boot', '未知')} / {context.get('net_boot', '未知')} · TCP 会话 {context['tcp_session']}"
        if history:
            detail += f"\n断线前历史回读 · {history['source']} · {history['observed_at']} · R5F #{history['response'].get('r5_frame', '未知')}"
    return "\n".join((entry["name"], f"{entry['time'][:19]}   ·   {entry['source']}",
                      entry.get("sampling") or "采样信息未知", f"电机  {motor}    ·    模式  {mode.split(' · ')[-1]}",
                      detail, f"零偏  {zero}",
                      f"首故障  {cause}\n{operation} 逻辑核对  {stop}", "备注  " + (entry.get("note") or "—")))


def time_span(rows, scope):
    times = [t for t, s in rows if s]
    if len(times) < 2 or times[-1] <= times[0]:
        return scope + "时长与采样率未知"
    duration = times[-1] - times[0]
    return f"{scope} {duration:.4g} s · 平均点率 {(len(times)-1)/duration:.5g} Hz"
