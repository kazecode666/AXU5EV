"""Measurements on recorded device samples, independent of plot decimation and GUI state."""

from collections import Counter

import numpy as np

from scripts.motor_control_client import Mode
from .telemetry import SERIES, Timeline, TICK_HZ, display_value, load_record
from .trend_reader import PageStart, read_page


PAIRS = {
    "速度": ("speed_ref_mm_s", "speed_mm_s", "mm/s", (Mode.SPEED,)),
    "位置": ("position_ref_mm", "position_mm", "mm", (Mode.POSITION,)),
    "Id": ("id_ref_a", "id_a", "A", (Mode.CURRENT, Mode.SPEED, Mode.POSITION)),
    "Iq": ("iq_ref_a", "iq_a", "A", (Mode.CURRENT, Mode.SPEED, Mode.POSITION)),
}
LINES = {s[1]: s for s in SERIES}


def pair_problem(sample, pair):
    reference, feedback, _, modes = PAIRS[pair]
    if pair in ("速度", "位置") and sample.get("adc_schema") == 2 and (
            not sample.get("qep_feedback_qualified") or not sample.get("qep_buffer_requested")):
        return "编码器反馈未开启或未取得有效资格"
    if sample.get("mode") not in modes or sample.get("reference_permitted") is not True:
        return "缺少有效参考，检查控制模式和参考许可"
    if display_value(sample, LINES[reference]) is None:
        return "缺少有效参考"
    if display_value(sample, LINES[feedback]) is None:
        return "缺少有效反馈"
    return ""


def suggested_pair(rows):
    """Prefer a valid outer loop over its inner currents. Keep manual selection available."""
    samples = [s for _, s in rows if s]
    preferred = {Mode.SPEED: "速度", Mode.POSITION: "位置", Mode.CURRENT: "Id"}
    modes = Counter(preferred[s["mode"]] for s in samples if s.get("mode") in preferred)
    valid = {p: sum(not pair_problem(s, p) for s in samples) for p in PAIRS}
    if any(valid.values()):
        return max(PAIRS, key=lambda p: (bool(valid[p]), modes[p] if p in ("位置", "速度") else 0,
                                         valid[p]))
    return modes.most_common(1)[0][0] if modes else None


def segments(path):
    """Yield pages, keeping tick resets separate even when timestamps overlap."""
    if path.suffix.lower() == ".csv":
        page = PageStart()
        while page:
            rows, following = read_page(path, page)
            yield page.segment, rows
            page = following
    else:
        info, records = load_record(path)
        if info["pl_ticks_hz"] != TICK_HZ:
            raise ValueError("无法核对 Trace 的 PL 时基")
        timeline = Timeline(gap=.00015 if info.get("channel_mask") in (31, 47) else .03)
        for sample in records:
            if timeline.append(sample):
                raise ValueError("Trace 时间重启，请选择连续的记录")
        yield 1, timeline.rows


def analyze(path, pair, start, stop, segment=1, low=10, high=90, band=2, zero=None):
    if not 0 <= start < stop or not 0 < low < high < 100 or not 0 < band < 100:
        raise ValueError("请核对区间、上升阈值和误差带")
    reference, feedback, unit, _ = PAIRS[pair]
    points = []
    epochs = set()
    interrupted = False
    missing = set()
    for number, rows in segments(path):
        if number > segment:
            break
        if number != segment:
            continue
        for t, sample in rows:
            if not start <= t <= stop:
                continue
            if not sample:
                interrupted = True
                continue
            problem = pair_problem(sample, pair)
            if problem:
                missing.add(problem)
                interrupted = True
                continue
            r, y = (display_value(sample, LINES[k]) for k in (reference, feedback))
            epochs.add(sample.get("qep_feedback_epoch"))
            points.append((t, r, y, interrupted))
            interrupted = False
    if not points:
        raise ValueError("没有可配对样本 · " + ("、".join(sorted(missing)) or "请核对所选时间段"))
    if pair == "位置" and (len(epochs) > 1 or (epochs != {None} and zero not in epochs)):
        raise ValueError("位置零点未核实或反馈起点变化，请选用同一已核对起点的区间")
    result = metrics(*np.asarray(points).T, low, high, band, pair in ("Id", "Iq"))
    result.update(pair=pair, reference=reference, feedback=feedback, unit=unit,
                  interval=[start, stop], segment=segment, thresholds=[low, high, band],
                  clock="PL tick / 50 MHz · 段首帧起算", origin=zero if pair == "位置" else None)
    result["warnings"].extend(sorted(missing))
    if path.suffix.lower() != ".csv":
        info, _ = load_record(path)
        if info.get("discontinuous") or info.get("missed"):
            result["warnings"].append("Trace 报告帧不连续或跳过采样，请核对所选区间的 tick")
    if pair == "位置" and epochs == {None}:
        result["warnings"].append("使用记录内原始位置基准，缺少独立机械零点信息")
    return result


def metrics(t, ref, y, breaks, low=10, high=90, band=2, current=False):
    """Sampled crossings only. Never integrate across gaps, invalid rows or clock resets."""
    t, ref, y = map(lambda x: np.asarray(x, dtype=float), (t, ref, y))
    dt = np.diff(t)
    error = ref - y
    notes = []
    out = dict(samples=len(t), span=float(t[-1]-t[0]), warnings=notes,
               RMSE=float(np.sqrt(np.mean(error**2))), maximum=float(np.max(np.abs(error))))
    if not len(dt):
        notes.append("仅一个有效样本，积分及阶跃指标不可用")
        return out
    period = float(np.median(dt))
    good = (dt > 0) & (dt <= 1.8*period) & ~np.asarray(breaks[1:], dtype=bool)
    out.update(period=period, gaps=int((~good).sum()), integrated_s=float(dt[good].sum()))
    if good.any():
        for key, values in (("IAE", np.abs(error)), ("ISE", error**2)):
            out[key] = float(np.dot(dt[good], ((values[1:]+values[:-1])*.5)[good]))
    if not good.all():
        notes.append("采样断点或缺帧，仅积分连续片段，请重选连续区间分析阶跃")
        return out
    # A ramp, multiple steps or an isolated outlier is not a step response.
    changes = np.flatnonzero(np.abs(np.diff(ref)) > max(1e-9, np.ptp(ref)*.01)) + 1
    if len(changes) != 1:
        notes.append("多次变化或斜坡，请只选一次明确阶跃" if len(changes) else "一般跟踪区间，未检测到明确阶跃")
        return out
    k = int(changes[0])
    out["step"] = float(t[k])
    if k < 4 or len(t)-k < 10:
        notes.append("前后观察时长不足，请保留阶跃前后稳态")
        return out
    target = float(np.median(ref[k:]))
    amplitude = target - float(np.median(ref[:k]))
    if (not amplitude or max(np.ptp(ref[:k]), np.ptp(ref[k:])) > .02*abs(amplitude)):
        notes.append("参考平台不稳定，请重新选段")
        return out
    tail = max(4, (len(t)-k)//5)
    initial, final = float(np.mean(y[:k])), float(np.mean(y[-tail:]))
    out.update(initial=initial, target=target)
    if max(np.ptp(y[:k]), np.ptp(y[-tail:])) > abs(amplitude)*band/100:
        notes.append("初值或末段尚未稳定，阶跃指标不可用")
        return out
    out.update(final=final, steady_error=target-final)
    delta = final - initial
    if amplitude*delta <= 0 or abs(delta) < abs(amplitude)*.01:
        notes.append("未观测到同方向响应")
        return out
    z = (y[k:] - initial) / delta
    a, b = (int(np.argmax(z >= limit/100)) for limit in (low, high))
    out["tolerance"] = abs(delta)*band/100
    if b-a < 2 or (current and period > .001):
        notes.append("采样过稀，无法可靠测量动态指标，未插值")
        return out
    peak = int(np.argmax(z))
    out.update(Tr=float(t[k+b]-t[k+a]), Tp=float(t[k+peak]-t[k]), Mp=float(max(0, (z[peak]-1)*100)))
    outside = np.flatnonzero(np.abs(z-1) > band/100 + 1e-12)
    settled = int(outside[-1]+1) if len(outside) else 0
    if len(z)-settled >= tail:
        out["Ts"] = float(t[k+settled]-t[k])
    else:
        notes.append("误差带内观察时间不足，Ts 不可用")
    return out
