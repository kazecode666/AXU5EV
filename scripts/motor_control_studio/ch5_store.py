"""CH5 measurement records only. A new boot still needs live calibration and approval."""
from datetime import datetime
import json
from math import isfinite
from pathlib import Path

from .ch5 import ADC_RANGE, P3_D4_PARAMS, REVIEW_REQUIRED, approved_p3, fit
from .ch5_window import configuration_problem
from .parameters import APP22, APP22_ID, APP22_CONFIG, ALIGNMENT_FIRMWARE, D5_CONFIG, D5_FIRMWARE, E4_APP, E4_BUILD, E4_PL, matched


def measurement_profile(identity, chain):
    # Older PC trends may not identify a particular board. An empty label
    # only matches another empty label, never an arbitrary named chain.
    if not isinstance(chain, str):
        raise ValueError("测量链标识无效")
    if (not isinstance(identity, dict) or identity.get("build_id") != E4_BUILD
            or identity.get("application_id") != {8: APP22_ID, 10: E4_APP}.get(identity.get("e4_schema")) or identity.get("pl_interface_id") != E4_PL
            or not matched(identity)):
        raise ValueError("请先核对当前配套工程")
    keys = ("application_id", "pl_interface_id", "e4_abi", "e4_schema", "pl_hash", "params", "firmware_commit")
    return dict(chain=chain.strip(), adc_range=ADC_RANGE, **{key: identity[key] for key in keys})


def compatible_windows(windows, profile):
    if all(w["firmware_commit"] == profile["firmware_commit"] for w in windows):
        return all(w["params"] == profile["params"] for w in windows)
    if (profile["firmware_commit"] == ALIGNMENT_FIRMWARE and
            all(w["firmware_commit"] == APP22 and w["params"] == APP22_CONFIG["fingerprint"] for w in windows)):
        return True
    return (profile["firmware_commit"] in (APP22, ALIGNMENT_FIRMWARE) and not profile["chain"]
            and profile["adc_range"] == ADC_RANGE and approved_p3(windows))


def p3_origin():
    return dict(chain="", adc_range=ADC_RANGE, application_id=0x45344106,
                pl_interface_id=0x45345004, e4_abi=0x45340006, e4_schema=6,
                pl_hash=803490539, params=P3_D4_PARAMS,
                firmware_commit="100e965fbf7b6d346aa9fa467284df8163ff5114")


def app22_profile(profile):
    # Same d6 ADC and PL seal. Only the ABI and R5 program changed.
    return dict(profile, application_id=APP22_ID, e4_schema=8, e4_abi=0x45340008,
                params=APP22_CONFIG["fingerprint"], firmware_commit=APP22)


def load_pending(root, identity, chain):
    """A measurement proposal, never an active calibration or a permission."""
    profile = measurement_profile(identity, chain)
    path = Path(root) / "CH5标定" / "待下发" / "P3.json"
    if profile["firmware_commit"] not in (APP22, ALIGNMENT_FIRMWARE) or not path.is_file():
        return None
    record = json.loads(path.read_bytes())
    # App16's pending file stays byte-for-byte usable by the rollback Studio.
    # Only its exact profile and the already approved, rechecked P3 windows carry over.
    prior = dict(chain="", adc_range=ADC_RANGE, application_id=0x45344107,
                 pl_interface_id=0x45345005, e4_abi=0x45340007, e4_schema=7,
                 pl_hash=D5_CONFIG["pl_hash"], params=D5_CONFIG["fingerprint"], firmware_commit=D5_FIRMWARE)
    targets = (profile,) if profile["chain"] else (profile, prior)
    if profile["firmware_commit"] == ALIGNMENT_FIRMWARE and not profile["chain"]:
        targets += (app22_profile(profile),)
    if not isinstance(record, dict) or record.get("state") != "pending" or record.get("profile") not in targets:
        return None
    result = _verify(record.get("result"), profile)
    if (record.get("origin") != p3_origin() or not approved_p3(result["windows"])
            or record["origin"] == profile or result["source"] != result["windows"][0]["record"]):
        raise ValueError("CH5 待下发来源不匹配")
    return result


def _verify(result, profile):
    """Recompute the coefficients and both residuals from the original observations."""
    try:
        if (result["chain"] != profile["chain"] or result["adc_range"] != profile["adc_range"]
                or len(result["windows"]) != 3
                or not compatible_windows(result["windows"], profile)):
            raise ValueError("测量链、ADC 量程、配套或原始窗口不匹配")
        for i, w in enumerate(result["windows"]):
            if (w["measurement"] != result["measurement"] or configuration_problem(w, result["measurement"])
                    or w["voltage_v"] != result["pairs"][i][0].strip()
                    or w["chain"] != result["chain"]
                    or not all(isinstance(w[k], str) for k in ("mean", "supply"))
                    or type(w["duplicates"]) is not int or not isfinite(w["sigma"]) or not w["minimum"] <= float(w["mean"]) <= w["maximum"]
                    or w["maximum"] - w["minimum"] != w["peak_to_peak"]):
                raise ValueError("CH5 同窗统计不完整或不一致")
        saved = fit(result["pairs"], result["zero"], result.get("source", ""),
                    **{k: result[k] for k in ("windows", "measurement", "reviewed", "chain")})
        # Recheck both residuals and all computed fields. Source comes from
        # the original windows if the optional note was blank.
        # Older records can contain additional, obsolete meter annotations.
        if not saved["eligible"] or any(result[k] != v for k, v in saved.items() if k != "source"):
            raise ValueError("CH5 记录不完整或重算结果不一致")
    except (KeyError, IndexError, TypeError, ArithmeticError, AttributeError) as exc:
        raise ValueError("CH5 标定资料不完整") from exc
    return saved


def save_calibration(root, result, identity, chain):
    """Preserve prior calibrations, including the original meter and trend evidence."""
    profile = measurement_profile(identity, chain)
    result = _verify(result, profile)
    path = Path(root) / "CH5标定" / datetime.now().strftime("%Y%m%d_%H%M%S_%f.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(dict(profile=profile, result=result), ensure_ascii=False, indent=2, allow_nan=False)
    temporary = path.with_suffix(".tmp")
    with temporary.open("x", encoding="utf8") as file:
        file.write(data)
    temporary.rename(path)
    return path


def load_calibration(root, identity, chain):
    """Bring back measurements from the latest match, never a previous session's permission."""
    profile = measurement_profile(identity, chain)
    skipped = []
    for path in sorted((Path(root) / "CH5标定").glob("*.json"), reverse=True):
        try:
            record = json.loads(path.read_bytes())
            if not isinstance(record, dict) or not isinstance(record.get("profile"), dict):
                raise ValueError("缺少配套信息")
            if record["profile"] != profile:
                if profile["firmware_commit"] != ALIGNMENT_FIRMWARE or record["profile"] != app22_profile(profile):
                    continue
                _verify(record.get("result"), record["profile"])
            result = _verify(record.get("result"), profile)
        except (OSError, ValueError):
            skipped.append(path.name)
            continue
        result.update(reviewed=False, eligible=False, reasons=[REVIEW_REQUIRED],
                      record_file=path.name, skipped_files=skipped)
        return result
    warning = " · 已跳过损坏记录 " + "、".join(skipped) if skipped else ""
    raise ValueError("未找到测量链、ADC 量程及工程匹配的 CH5 合格记录" + warning)
