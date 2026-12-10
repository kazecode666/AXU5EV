"""Verify the saved ADC split and the four common HDL boundaries."""

import io
import json
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET
import zipfile


ROOT = Path(__file__).resolve().parents[3]
SOURCE = "simulation/experiment/pl/AXU5EV_Experiment_PL_HDL.slx"
BASELINE = "93562f86e64a73504d207c733e21a5d5c2bf831b"
LEGACY = "c84ba4111abd5756ac4a2f9e9908a159539bcad7"
COMMON = {"Encoder", "Angle_Selection", "FOC", "Duty_Compare"}
ROOT_SYSTEM = "simulink/systems/system_root.xml"


def git_source(commit):
    return subprocess.check_output(["git", "show", f"{commit}:{SOURCE}"], cwd=ROOT)


def system(archive, entry):
    return ET.fromstring(archive.read(entry))


def children(archive, entry):
    return {block.attrib["Name"]: f"simulink/systems/{block.find('System').attrib['Ref']}.xml"
            for block in system(archive, entry).findall("Block") if block.find("System") is not None}


def subtree(archive, entry):
    result = {entry: archive.read(entry)}
    for child in children(archive, entry).values():
        result.update(subtree(archive, child))
    return result


def matlab_functions(archive):
    charts = (system(archive, name) for name in archive.namelist()
              if name.startswith("simulink/stateflow/chart_") and name.endswith(".xml"))
    return {chart.findtext('P[@Name="name"]'): chart.findtext('.//P[@Name="script"]')
            for chart in charts if chart.findtext('P[@Name="type"]') == "EML_CHART"}


def verify():
    saved = ROOT / SOURCE
    legacy_path = saved.parent / "legacy/AXU5EV_Experiment_PL_HDL_AN9238.slx"
    assert legacy_path.read_bytes() == git_source(LEGACY)
    with zipfile.ZipFile(io.BytesIO(git_source(BASELINE))) as old, zipfile.ZipFile(saved) as active, \
            zipfile.ZipFile(legacy_path) as legacy:
        before = children(old, ROOT_SYSTEM)
        current = children(active, ROOT_SYSTEM)
        historical = children(legacy, ROOT_SYSTEM)
        assert set(current) == COMMON | {"AN706_Sampling"}
        assert set(historical) == COMMON | {"Current_Sampling"}
        assert all(not block.attrib["Name"].startswith("Current_")
                   for block in system(active, ROOT_SYSTEM).findall("Block"))
        counts = {}
        for name in sorted(COMMON):
            baseline = subtree(old, before[name])
            assert baseline == subtree(active, current[name]) == subtree(legacy, historical[name]), name
            counts[name] = len(baseline)
        an706 = subtree(active, current["AN706_Sampling"])
        assert all(b"MATLAB Function" not in content and b"Stateflow" not in content
                   for content in an706.values())
        charts = matlab_functions(active)
        before_charts = matlab_functions(old)
        assert all(name.split("/")[0] in COMMON and code == before_charts[name]
                   for name, code in charts.items())
        assert not any(name.startswith("AN706_Sampling/") for name in charts)
    return {"status": "PASS", "baseline": BASELINE, "legacy_source": LEGACY,
            "common_system_xml_byte_identical": counts,
            "ad7606_subsystems": sorted(current), "an9238_subsystems": sorted(historical),
            "an706_matlab_functions": 0, "ad7606_retained_matlab_functions": sorted(charts)}


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
