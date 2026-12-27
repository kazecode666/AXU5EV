"""Statistics for a selected, contiguous E4 PC trend interval. No device access."""
from decimal import Decimal, localcontext
from statistics import pstdev

from .ch5 import meter_problem
from .e42_recording import zero_feedback
from .parameters import E4_APP, E4_BUILD, E4_PL, matched
from .telemetry import TICK_MASK, Timeline, adc_value


def _configuration(s):
    lanes = s.get("adc_lanes")
    e = s.get("e4") or {}
    if (not isinstance(e, dict) or not isinstance(lanes, (tuple, list))
            or len(lanes) != 5 or not all(isinstance(x, dict) for x in lanes)):
        raise ValueError("缺少五路版本，无法确认同窗")
    return {
        **{k: s.get(k) for k in ("active_enable", "qep_feedback_epoch", "measurement_fault")},
        **{k: e.get(k) for k in ("state", "flags", "drive_status", "target", "first_reason", "reset_epoch",
                                 "cal_version", "bus_version", "bus_pending")},
        "active_versions": [x.get("active_version") for x in lanes],
        "sample_versions": [x.get("sample_version") for x in lanes],
        "biases_q16": [x.get("bias_q16") for x in lanes],
    }


def stats(samples, identity, *, record, supply, meter_range, fluctuation_v):
    """Use the same tick/sample continuity checks as the plotted trend.

    A None row or any transition inside the selection requires a smaller
    interval. A constant but unsuitable interval can still be inspected.
    """
    identity = identity if isinstance(identity, dict) else {}
    boots = {k: identity.get(k) for k in ("boot", "net_boot")}
    reasons = []
    if not all(type(v) is int and 0 < v < 2**32 for v in boots.values()):
        reasons.append("启动编号未知")
    if problem := meter_problem(meter_range, fluctuation_v):
        reasons.append(problem)
    if not (identity.get("build_id") == E4_BUILD and identity.get("pl_interface_id") == E4_PL
            and identity.get("application_id") == E4_APP and matched(identity)):
        reasons.append("采点工程未知或不匹配")
    timeline = Timeline()
    configuration = first = previous = None
    values = []
    observed = duplicates = clipped = 0
    for s in samples or ():
        if not isinstance(s, dict) or not s:
            raise ValueError("窗口含中断，请分段取点")
        if s.get("ch5_conflict"):
            raise ValueError("重复帧内容或事件冲突，请分段取点")
        duplicates += s.get("ch5_duplicates", 0)
        tick, sid = s.get("tick"), s.get("sample_id")
        if not (type(tick) is int and 0 <= tick <= TICK_MASK and type(sid) is int and 0 <= sid < 2**32):
            raise ValueError("窗口缺少有效 tick 或采样号")
        if any(k in s and (type(s[k]) is not int or s[k] != v) for k, v in boots.items()):
            raise ValueError("启动编号变化，请按会话分段")
        raw = adc_value(s, "adc_ch5_raw")
        current = _configuration(s)
        if not observed:
            first, configuration = tick, current
        elif current != configuration or s.get("e4_events"):
            raise ValueError("窗口含状态、版本或事件变化，请分段取点")
        if previous and (tick == previous[0] or sid == previous[1]):
            if (tick, sid, raw) != previous:
                raise ValueError("重复帧内容不一致，请分段取点")
            duplicates += 1
            continue
        if timeline.append(s) or (len(timeline.rows) > 1 and timeline.rows[-2][1] is None):
            raise ValueError("时基、采样号或 PC 趋势不连续，请分段取点")
        previous = (tick, sid, raw)
        observed += 1
        if raw in (-32768, 32767):
            clipped += 1
        elif raw is not None:
            values.append(raw)

    if not observed:
        raise ValueError("选中范围内没有 PC 观测")
    if (not all(type(x) is int for v in configuration.values() for x in (v if isinstance(v, list) else [v]))
            or configuration["active_versions"] != configuration["sample_versions"]):
        reasons.append("采样版本或状态未知、不一致")
    elif (not zero_feedback(configuration) or configuration["drive_status"] & 16
          or configuration["measurement_fault"] != 8
          or configuration["first_reason"] or configuration["bus_pending"]):
        reasons.append("非健康反馈或存在故障、待处理配置")
    n = len(values)
    if clipped:
        reasons.append("原码削顶")
    if observed != n + clipped:
        reasons.append("原码缺失或无效")
    if n < 2:
        reasons.append("有效点不足，无法核实波动")
    with localcontext() as ctx:
        ctx.prec = 50
        mean = str(Decimal(sum(values)) / n) if n else None
    low, high = min(values, default=None), max(values, default=None)
    return dict(record=record.strip() if isinstance(record, str) else "",
                supply=supply.strip() if isinstance(supply, str) else "",
                meter_range=str(meter_range).strip(), fluctuation_v=str(fluctuation_v).strip(), **boots, **configuration,
                params=identity.get("params"), firmware_commit=identity.get("firmware_commit"),
                first_tick=first, last_tick=previous[0], observed=observed, duplicates=duplicates,
                n=n, valid_rate=n / observed, clipped=clipped, mean=mean, minimum=low, maximum=high,
                sigma=pstdev(values) if n > 1 else None, peak_to_peak=high - low if n > 1 else None,
                reasons=reasons)
