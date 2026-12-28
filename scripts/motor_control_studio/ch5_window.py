"""Statistics for a selected, contiguous E4 PC trend interval. No device access."""
from collections import deque
from decimal import Decimal, localcontext
from statistics import pstdev

from .ch5 import DCIN, P3, meter_problem, p3_connected
from .e42_recording import zero_feedback
from .parameters import E4_APP, E4_BUILD, E4_PL, matched
from .telemetry import TICK_MASK, Timeline, adc_value


STABLE_SAMPLES = 10
_SAMPLE = ("active_enable", "qep_feedback_epoch", "measurement_fault")
_STATE = ("state", "flags", "drive_status", "target", "first_reason", "reset_epoch",
          "cal_version", "bus_version", "bus_pending")


def _configuration(s):
    lanes = s.get("adc_lanes")
    e = s.get("e4") or {}
    if (not isinstance(e, dict) or not isinstance(lanes, (tuple, list))
            or len(lanes) != 5 or not all(isinstance(x, dict) for x in lanes)):
        raise ValueError("缺少五路版本，无法确认同窗")
    return {
        **{k: s.get(k) for k in _SAMPLE},
        **{k: e.get(k) for k in _STATE},
        # Pre-d4 recordings have no gain readback. Keep it unknown for historical inspection.
        **({"bus_gain_q24": e["bus_gain_q24"]} if "bus_gain_q24" in e else {}),
        "active_versions": [x.get("active_version") for x in lanes],
        "sample_versions": [x.get("sample_version") for x in lanes],
        "biases_q16": [x.get("bias_q16") for x in lanes],
    }


def configuration_problem(w, measurement):
    """The same calibration evidence is needed at capture and after reopening a record."""
    if (any(type(w.get(k)) is not int for k in (*_SAMPLE, *_STATE))
            or any(not isinstance(w.get(k), list) or len(w[k]) != 5 or any(type(x) is not int for x in w[k])
                   for k in ("active_versions", "sample_versions", "biases_q16"))
            or w["active_versions"] != w["sample_versions"]
            or "bus_gain_q24" in w and type(w["bus_gain_q24"]) is not int):
        return "采样版本或状态未知、不一致"
    if (w["measurement_fault"] != 8 or w["first_reason"] or w["bus_pending"]
            or w["flags"] & (256 | 1024) or not w["flags"] & 2 or not w["cal_version"]
            or w["active_enable"] not in (7, 15, 23, 31) or w["active_versions"][:3] != [w["cal_version"]] * 3
            or measurement == DCIN and (not zero_feedback(w) or w["drive_status"] & 16)
            or measurement == P3 and not p3_connected(w)):
        return "非健康反馈或存在故障、待处理配置"
    return ""


def _interrupted(s):
    mask = s.get("valid_mask")
    return (s.get("reference_permitted") is True or s.get("current_valid") is False
            or s.get("qep_feedback_qualified") is False or "cal_samples" in s and s["cal_samples"] != 1024
            or "valid_mask" in s and (type(mask) is not int or mask & 39 != 39))


def stats(samples, identity, *, record, supply="", meter_range="", fluctuation_v="", measurement=DCIN):
    """Use the same tick/sample continuity checks as the plotted trend.

    A None row or any transition inside the selection requires a smaller
    interval. A constant but unsuitable interval can still be inspected.
    """
    if measurement not in (DCIN, P3):
        raise ValueError("未知测点")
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
        if measurement == P3 and not p3_connected(current):
            raise ValueError("P3 须在独立标定中确认吸合后取点")
        if _interrupted(s):
            raise ValueError("窗口含运行许可或无效反馈，请分段取点")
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
    if problem := configuration_problem(configuration, measurement):
        reasons.append(problem)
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
    supply = supply.strip() if isinstance(supply, str) else ""
    return dict(record=record.strip() if isinstance(record, str) else "", measurement=measurement,
                supply=supply or ("RELCON 已吸合 · 触点已确认" if measurement == P3 else "仅反馈"),
                meter_range=str(meter_range).strip(), fluctuation_v=str(fluctuation_v).strip(), **boots, **configuration,
                params=identity.get("params"), firmware_commit=identity.get("firmware_commit"),
                first_tick=first, last_tick=previous[0], observed=observed, duplicates=duplicates,
                n=n, valid_rate=n / observed, clipped=clipped, mean=mean, minimum=low, maximum=high,
                sigma=pstdev(values) if n > 1 else None, peak_to_peak=high - low if n > 1 else None,
                reasons=reasons)


def stable_window(samples, identity, *, record, **options):
    """Pick the newest plateau only. Never fall back to a stale earlier voltage.

    The two app7 field trends on 2026-12-28 showed up to four counts
    peak-to-peak over ten PC observations. Use this for automatic selection
    only. An explicit cursor interval still uses stats() directly.
    """
    timeline = Timeline()
    for s in deque(samples or (), maxlen=STABLE_SAMPLES):
        if (not isinstance(s, dict) or type(s.get("tick")) is not int or type(s.get("sample_id")) is not int
                or s.get("ch5_conflict") or s.get("e4_events") or _interrupted(s)):
            timeline = Timeline()
        else:
            timeline.append(s)

    tail = []
    direction = steps = 0
    for _, sample in reversed(timeline.rows):
        raw = adc_value(sample, "adc_ch5_raw")
        if raw is None or raw in (-32768, 32767) or sample.get("ch5_conflict"):
            break
        current = _configuration(sample)
        if not tail:
            config, low, high = current, raw, raw
        if current != config:
            break
        low, high = min(low, raw), max(high, raw)
        if high - low > 4:
            break
        # Exclude a slow ramp even when its last few steps fit the noise band.
        if tail and raw != previous:
            sign = 1 if raw > previous else -1
            if sign != direction:
                direction, steps, end = sign, 0, len(tail)
            steps += 1
            if steps >= 3:
                tail = tail[:end]
                break
        tail.append(sample)
        previous = raw
    if len(tail) < 2:
        raise ValueError("当前原码未稳定或新观测不足，请在稳定后采集")
    result = stats(reversed(tail), identity, record=record, **options)
    if result["reasons"]:
        raise ValueError("、".join(result["reasons"]))
    return result
