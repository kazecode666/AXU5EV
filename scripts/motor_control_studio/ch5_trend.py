"""Read a completed PC trend into an unreviewed CH5 preview. Never write the archive."""
import csv
import json
from pathlib import Path

from .ch5 import ADC_RANGE, REVIEW_REQUIRED, fit
from .ch5_store import measurement_profile
from .ch5_window import stats
from .trend_reader import PageStart, read_page


def has_points(data):
    """Limit the menu to saved PC trends with a third point or a three-window preview."""
    if data.get("raw") != "trend.csv" or data.get("state") != "已保存":
        return False
    report = data.get("e42")
    if not isinstance(report, dict) or not isinstance(report.get("events"), list):
        return False
    for event in report["events"]:
        if not isinstance(event, dict):
            continue
        if event.get("kind") == "ch5_point" and event.get("index") == 2:
            return True
        preview = event.get("preview")
        if event.get("kind") == "ch5_preview" and isinstance(preview, dict):
            windows = preview.get("windows")
            if isinstance(windows, list) and len(windows) == 3 and all(windows):
                return True
    return False


def _observations(events):
    """Use the latest set only. A retake invalidates the previous preview."""
    points = {}
    preview = None
    for event in events:
        if event["kind"] == "ch5_point":
            points[event["index"]] = event
            preview = None
        elif event["kind"] == "ch5_preview":
            preview = event["preview"]
    if preview is not None:
        if (len(preview["windows"]) != 3 or len(preview["pairs"]) != 3
                or preview["adc_range"] != ADC_RANGE):
            raise ValueError("末次预览缺少三点或 ADC 量程不匹配")
    elif set(points) != {0, 1, 2}:
        raise ValueError("未找到完整的 CH5 三点记录")

    windows = []
    for i in range(3):
        event = points.get(i)
        w = event["window"] if event else preview["windows"][i]
        readings = [w.get("voltage_v")]
        if event:
            if event["measurement"] != w["measurement"]:
                raise ValueError("采集事件与测点不一致")
            readings.append(event.get("voltage_v"))
        if preview is not None:
            pair, original = preview["pairs"][i], preview["windows"][i]
            keys = ("record", "measurement", "boot", "net_boot", "first_tick", "last_tick",
                    "mean", "params", "firmware_commit", "chain")
            if (pair[1] != w["mean"] or preview["measurement"] != w["measurement"]
                    or any(original[k] != w[k] for k in keys)):
                raise ValueError("预览与原采集窗口不一致")
            readings.extend((pair[0], original.get("voltage_v")))
        values = {s.strip() for s in readings if s is not None and s.strip()}
        if len(values) != 1:
            raise ValueError(f"第 {i+1} 点表读缺失或不一致")
        windows.append(dict(w, voltage_v=values.pop()))
    return windows, preview


def _check_csv(path, device, windows):
    """Reproduce exactly the recorded intervals, including a short first plateau."""
    groups = [[], [], []]
    start = PageStart()
    while start:
        rows, start = read_page(path, start)
        for _, sample in rows:
            if sample:
                for w, group in zip(windows, groups):
                    if w["first_tick"] <= sample["tick"] <= w["last_tick"]:
                        group.append(sample)
    checked = []
    for w, group in zip(windows, groups):
        actual = stats(group, device, record=path.parent.name, measurement=w["measurement"])
        # Old reasons may include obsolete meter checks. Re-evaluate validity
        # from the recorded samples and compare the facts, not those decisions.
        if any(w[k] != value for k, value in actual.items() if k != "reasons"):
            raise ValueError("趋势原码、时段、触点状态或配置与采集窗口不符")
        checked.append(dict(actual, voltage_v=w["voltage_v"], chain=w["chain"]))
    return checked


def recover_trend(path, identity, chain):
    """Match the recorded project offline and, if connected, also the current device."""
    path = Path(path)
    try:
        data = json.loads((path.parent / "experiment.json").read_bytes())
        if (data["schema"] != 1 or data["raw"] != path.name or path.name != "trend.csv"
                or data["source"] != "PC 趋势" or data["state"] != "已保存"
                or data["file"][0] != path.stat().st_size):
            raise ValueError("请选择完整保存的原始 PC 趋势")
        device, report = data["device"], data["e42"]
        profile = measurement_profile(device, chain)
        if identity and measurement_profile(identity, chain) != profile:
            raise ValueError("当前工程与记录不匹配")
        if (any(report[k] != device[k] for k in ("firmware_commit", "a53_commit", "r5_commit"))
                or any(report["boot_ids"][k] != device[k] for k in ("boot", "net_boot"))):
            raise ValueError("固件或启动编号与记录不符")
        windows, preview = _observations(report["events"])
        if any(w["chain"] != profile["chain"] for w in windows) or (preview and (
                preview["chain"] != profile["chain"] or preview["params"] != profile["params"])):
            raise ValueError("测量链标识或工程与记录不匹配")
        checked = _check_csv(path, device, windows)
        pairs = [[w["voltage_v"], w["mean"]] for w in checked]
        result = fit(pairs, preview["zero"] if preview else False, windows=checked,
                     measurement=checked[0]["measurement"], chain=profile["chain"])
        if result["reasons"] != [REVIEW_REQUIRED]:
            raise ValueError("、".join(result["reasons"]))
        return dict(result, record_file=path.parent.name, skipped_files=[])
    except (KeyError, IndexError, TypeError, ArithmeticError, AttributeError, csv.Error) as exc:
        raise ValueError("PC 趋势缺少有效的 CH5 采集证据") from exc
