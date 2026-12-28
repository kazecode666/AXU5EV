"""CH5 meter fit, independent verification and candidate eligibility. No I/O."""
from copy import deepcopy
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN, localcontext
from itertools import combinations

from .parameters import E4_BUILD, config_for


DCIN = "DCIN1+ 对 MOT_GND"
P3 = "P3（DC1+ 对 MOT_GND，吸合后）"
ADC_RANGE = "AN706 CH5 ±5 V"
CH5_MODE = 32768


def valid_zero_load(sample):
    """After calibration the phase sum is telemetry, not a CH5 interlock."""
    return sample.get("reference_permitted") is False and sample.get("current_valid") is True


def p3_connected(state):
    # Independent CH5 mode, manual precharge permission, verified contacts and
    # relay-only PL readback must all belong to the selected interval.
    required = CH5_MODE | 32 | 64 | 8192 | 2 | 1
    flags, drive = state.get("flags"), state.get("drive_status")
    return (state.get("state") == 1 and state.get("target") == 1
            and type(flags) is int and flags & required == required
            and type(drive) is int and 0 <= drive < 256 and drive & 0x5f == 1
            and state.get("first_reason") == state.get("bus_pending") == 0)


def quantize(value, bits):
    code = (value * (1 << bits)).to_integral_value(rounding=ROUND_HALF_EVEN)
    if not code.is_finite() or not -2**31 <= code < 2**31:
        raise ValueError("定点系数越界")
    return int(code)


def _number(text):
    try:
        value = Decimal(str(text).strip())
    except InvalidOperation:
        return None
    if not value.is_finite() or abs(value.adjusted()) > 100:
        return None
    return value


def meter_problem(meter_range, fluctuation_v, voltage=None):
    """With only a peak-to-peak swing, use its full width as a conservative bound."""
    span, swing = _number(meter_range), _number(fluctuation_v)
    if (voltage is not None or meter_range) and (span is None or span <= 0):
        return "缺少有效仪表量程"
    if fluctuation_v and (swing is None or swing < 0):
        return "缺少有效仪表峰峰波动"
    if span is not None and (voltage or 0) + (swing or 0) > span:
        return "读数与峰峰波动超出仪表量程"
    return ""


def _point(row, name, maximum):
    if not isinstance(row, (list, tuple)) or len(row) != 2:
        raise ValueError(f"{name}需填写电压和同窗原码均值")
    u, n = map(_number, row)
    if u is None or not 0 <= u <= maximum:
        raise ValueError(f"{name}电压应在 0～{maximum} V")
    if n is None or not -32768 < n < 32767:
        raise ValueError(f"{name}有符号原码缺失、越界或削顶")
    return u, n


def _check(g, b, u, n):
    predicted = g * (n - b)
    error = predicted - u
    return dict(predicted_v=str(predicted), error_v=str(error), abs_error_v=str(abs(error)),
                relative_pct=str(100 * error / u) if u else None)


def _check_windows(points, windows, uncertainty, cfg, reasons, measurement):
    """Check each selected interval separately. Never pool different operating conditions."""
    usable = []
    for i, (u, n) in enumerate(points):
        name = ("拟合 1", "拟合 2", "复核点")[i]
        w = windows[i] if i < len(windows) else None
        if not w:
            reasons.append(f"{name}缺少同窗统计")
            continue
        if (not isinstance(w, dict) or not isinstance(w.get("reasons"), list)
                or w.get("params") != cfg["fingerprint"]):
            reasons.append(f"{name}窗口缺少配套依据")
            continue
        if w["reasons"]:
            reasons.append(f"{name} · " + "、".join(map(str, w["reasons"])))
            continue
        if (not all(type(w.get(k)) is int and 0 < w[k] < 2**32 for k in ("boot", "net_boot"))
                or not all(type(w.get(k)) is int for k in ("first_tick", "last_tick", "peak_to_peak", "n"))
                or not w.get("firmware_commit") or w["first_tick"] >= w["last_tick"] or w["n"] < 2
                or w.get("observed") != w["n"] or w.get("clipped") != 0):
            reasons.append(f"{name}窗口证据不完整或含无效观测")
            continue
        if w.get("measurement", DCIN) != measurement:
            reasons.append(f"{name}测点与原窗口不符")
        if measurement == P3 and not p3_connected(w):
            reasons.append(f"{name}缺少 P3 吸合及触点确认")
        if not w.get("record") or not w.get("supply"):
            reasons.append(f"{name}缺少记录编号或供电状态")
        if "voltage_v" in w and _number(w["voltage_v"]) != u:
            reasons.append(f"{name}表读数与采集时不符，请重采")
        if _number(w.get("mean")) != n:
            reasons.append(f"{name}原码与所选窗口均值不符")
        if problem := meter_problem(w.get("meter_range"), w.get("fluctuation_v"), u):
            reasons.append(name + problem)
            continue
        # When no separate meter swing was entered, it is included in the
        # reviewed uncertainty. Keep the recorded field blank.
        usable.append((name, u, n, w, _number(w.get("fluctuation_v")) or Decimal(0)))

    for (a, u1, n1, w1, s1), (b, u2, n2, w2, s2) in combinations(usable, 2):
        if w1["firmware_commit"] != w2["firmware_commit"]:
            reasons.append(f"{a}和{b}固件来源不一致")
        if ((w1["boot"], w1["net_boot"]) == (w2["boot"], w2["net_boot"])
                and max(w1["first_tick"], w2["first_tick"]) <= min(w1["last_tick"], w2["last_tick"])):
            reasons.append(f"{a}和{b}窗口重叠")
        if (abs(n1 - n2) <= w1["peak_to_peak"] + w2["peak_to_peak"]
                or uncertainty and abs(u1 - u2) <= s1 + s2 + 2 * uncertainty):
            reasons.append(f"{a}和{b}间距不足，请核实波动与不确定度")


def fit(rows, zero, source, *, windows=None, meter="", accuracy="", uncertainty_v="",
        tolerance_v="", basis="", reviewed=False, measurement=DCIN, contact_drop_v="", chain=""):
    """Two points define the line. The third can only check it, never change it.

    Eligibility covers measurement evidence only. The live session and actual
    device readback must be checked independently by the submission path.
    """
    if not isinstance(rows, (list, tuple)) or len(rows) not in (2, 3):
        raise ValueError("请填写两个拟合点，另留独立复核点")
    if measurement not in (DCIN, P3):
        raise ValueError("请选取 DCIN1+ 或吸合后的 P3 测点")
    cfg = config_for({"build_id": E4_BUILD})
    c = cfg["values"]
    policy = c["e4"]
    reasons = []
    windows = deepcopy(windows) if isinstance(windows, (list, tuple)) else []
    with localcontext() as ctx:
        ctx.prec = 50
        points = [_point(row, f"拟合 {i+1} ", c["udc_max"]) for i, row in enumerate(rows[:2])]
        (u1, n1), (u2, n2) = points
        if (u1 == 0) is not zero or u2 == 0:
            raise ValueError("仅在独立核实首点为真零、量程有效且未削顶时勾选真零")
        if u1 == u2 or n1 == n2:
            raise ValueError("拟合点重复，请取彼此分离的两个点")
        g = (u2 - u1) / (n2 - n1)
        if g <= 0:
            raise ValueError("斜率异常，请检查测点与极性")
        # Avoid dividing by a rounded slope before subtracting two large counts.
        b = n1 if zero else (n1 * u2 - n2 * u1) / (u2 - u1)
        evidence = {k: v.strip() if isinstance(v, str) else ""
                    for k, v in dict(source=source, meter=meter, accuracy=accuracy, basis=basis).items()}
        result = dict(**evidence, pairs=deepcopy(rows), zero=zero, windows=windows,
                      uncertainty_v=str(uncertainty_v).strip(), tolerance_v=str(tolerance_v).strip(), reviewed=reviewed,
                      measurement=measurement, adc_range=ADC_RANGE, chain=str(chain).strip(),
                      contact_drop_v=str(contact_drop_v).strip() if measurement == P3 else "",
                      params=cfg["fingerprint"], nominal_g=str(c["u_gain"]), nominal_q24=c["u_q24"],
                      b=str(b), g=str(g), bias_q16=None, gain_q24=None, deployed_b=None, deployed_g=None,
                      delta_b=None, delta_g=None, fit_check=None, quantized_check=None, check_error_v=None,
                      coarse_limit_v=str(Decimal(policy["vdc_diff_mv"]) / 1000))
        try:
            gain, bias = quantize(g, 24), quantize(b, 16)
        except ValueError as error:
            reasons.append(str(error))
        else:
            gd, bd = Decimal(gain) / 2**24, Decimal(bias) / 2**16
            result.update(bias_q16=bias, gain_q24=gain, deployed_b=str(bd), deployed_g=str(gd),
                          delta_b=str(bd - b), delta_g=str(gd - g))
            if gain <= 0:
                reasons.append("量化增益 G24 必须为正")

        third = rows[2] if len(rows) == 3 else None
        if third is None or (isinstance(third, (list, tuple)) and not any(str(x).strip() for x in third)):
            reasons.append("待独立复核")
        else:
            try:
                u3, n3 = _point(third, "独立复核点", c["udc_max"])
            except ValueError as error:
                reasons.append(str(error))
            else:
                if u3 in (u1, u2) or n3 in (n1, n2):
                    reasons.append("复核点与拟合点重复")
                if not policy["vdc_lo_mv"] <= u3 * 1000 <= policy["vdc_hi_mv"]:
                    reasons.append("复核点须在工作区")
                points.append((u3, n3))
                result["fit_check"] = _check(g, b, u3, n3)
                if result["gain_q24"] is not None:
                    result["quantized_check"] = _check(gd, bd, u3, n3)
                    result["check_error_v"] = result["quantized_check"]["error_v"]

        uncertainty, tolerance = _number(uncertainty_v), _number(tolerance_v)
        if uncertainty is None or uncertainty <= 0:
            reasons.append("缺少有效仪表不确定度")
            uncertainty = None
        if tolerance is None or tolerance <= 0 or not result["basis"]:
            reasons.append("缺少允许误差或评审依据")
        if measurement == P3:
            drop = _number(contact_drop_v)
            if drop is None or drop < 0:
                reasons.append("缺少有效触点压降上界")
            elif uncertainty is not None:
                uncertainty += drop
        if result["quantized_check"]:
            error = max(Decimal(result[k]["abs_error_v"]) for k in ("fit_check", "quantized_check"))
            if error * 1000 > policy["vdc_diff_mv"]:
                reasons.append("第三点偏差超出预充压差粗筛")
            if tolerance and uncertainty and error + uncertainty > tolerance:
                additions = "仪表不确定度与触点压降" if measurement == P3 else "仪表不确定度"
                reasons.append(f"第三点最大绝对误差加{additions}超出允许误差")
        if not result["source"] or not result["meter"] or not result["accuracy"]:
            reasons.append("缺少来源、仪表型号或精度")
        _check_windows(points, windows, uncertainty, cfg, reasons, measurement)
        if reviewed is not True:
            reasons.append("待人工核对同窗、线性区与独立复核依据")
        return dict(result, reasons=reasons, eligible=not reasons)
