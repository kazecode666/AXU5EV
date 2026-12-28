"""CH5 measurement records only. A new boot still needs live calibration and approval."""
from datetime import datetime
import json
from math import isfinite
from pathlib import Path

from .ch5 import ADC_RANGE, fit
from .ch5_window import configuration_problem
from .parameters import E4_APP, E4_BUILD, E4_PL, matched


def _profile(identity, chain):
    if not isinstance(chain, str) or not chain.strip():
        raise ValueError("请填写测量链与量程标识")
    if (not isinstance(identity, dict) or identity.get("build_id") != E4_BUILD
            or identity.get("application_id") != E4_APP or identity.get("pl_interface_id") != E4_PL
            or not matched(identity)):
        raise ValueError("请先核对当前配套工程")
    keys = ("application_id", "pl_interface_id", "e4_abi", "e4_schema", "pl_hash", "params", "firmware_commit")
    return dict(chain=chain.strip(), adc_range=ADC_RANGE, **{key: identity[key] for key in keys})


def _verify(result, profile):
    """Recompute the coefficients and both residuals from the original observations."""
    try:
        if (result["chain"] != profile["chain"] or result["adc_range"] != profile["adc_range"]
                or result["params"] != profile["params"] or len(result["windows"]) != 3
                or any(w["firmware_commit"] != profile["firmware_commit"] for w in result["windows"])):
            raise ValueError("测量链、量程、配套或原始窗口不匹配")
        for w in result["windows"]:
            if (w["measurement"] != result["measurement"] or configuration_problem(w, result["measurement"])
                    or not all(isinstance(w[k], str) for k in ("mean", "supply", "meter_range", "fluctuation_v"))
                    or not isfinite(w["sigma"]) or not w["minimum"] <= float(w["mean"]) <= w["maximum"]
                    or w["maximum"] - w["minimum"] != w["peak_to_peak"]):
                raise ValueError("CH5 同窗统计不完整或不一致")
        saved = fit(result["pairs"], result["zero"], result["source"],
                    **{k: result[k] for k in ("windows", "meter", "accuracy", "uncertainty_v", "tolerance_v",
                                              "basis", "measurement", "reviewed", "chain", "contact_drop_v")})
    except (KeyError, TypeError, ArithmeticError, AttributeError) as exc:
        raise ValueError("CH5 标定资料不完整") from exc
    if not saved["eligible"] or saved != result:
        raise ValueError("CH5 记录不完整或复核未通过，请重新标定")
    return saved


def save_calibration(root, result, identity, chain):
    """Preserve prior calibrations, including the original meter and trend evidence."""
    profile = _profile(identity, chain)
    result = _verify(result, profile)
    path = Path(root) / "CH5标定" / datetime.now().strftime("%Y%m%d_%H%M%S_%f.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(dict(profile=profile, result=result), ensure_ascii=False, indent=2, allow_nan=False)
    with path.open("x", encoding="utf8") as file:
        file.write(data)
    return path


def load_calibration(root, identity, chain):
    """Bring back measurements from the latest match, never a previous session's permission."""
    profile = _profile(identity, chain)
    for path in sorted((Path(root) / "CH5标定").glob("*.json"), reverse=True):
        try:
            record = json.loads(path.read_bytes())
        except ValueError as error:
            raise ValueError(f"CH5 记录无法解析 · {path.name}") from error
        if isinstance(record, dict) and record.get("profile") == profile:
            result = _verify(record.get("result"), profile)
            result.update(reviewed=False, eligible=False, reasons=["待人工核对同窗、线性区与独立复核依据"])
            return result
    raise ValueError("未找到测量链、量程及工程匹配的 CH5 合格记录")
