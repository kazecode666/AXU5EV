"""Verify the saved ADC split and the four common HDL boundaries."""

import io
from itertools import combinations
import json
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET
import zipfile


ROOT = Path(__file__).resolve().parents[3]
SOURCE = "simulation/experiment/pl/AXU5EV_Experiment_PL_HDL.slx"
BASELINE = "93562f86e64a73504d207c733e21a5d5c2bf831b"
LEGACY = "c84ba4111abd5756ac4a2f9e9908a159539bcad7"
R1 = "83c3b56c6cbe3aef9fc4ca01c27436a41d258f54"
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


def root_connections(root, exclude_current=False):
    blocks = {b.get("SID"): b for b in root.findall("Block")}
    excluded = {sid for sid, b in blocks.items()
                if exclude_current and b.get("Name").startswith("Current_")}
    sources, sinks, edges = set(), set(), set()
    for sid, block in blocks.items():
        if sid in excluded:
            continue
        kind = block.get("BlockType")
        if kind == "SubSystem":
            counts = block.find("PortCounts")
            inputs, outputs = int(counts.get("in")), int(counts.get("out"))
        else:
            assert kind in {"Inport", "Outport"}, kind
            inputs, outputs = int(kind == "Outport"), int(kind == "Inport")
        sources.update(f"{sid}#out:{i+1}" for i in range(outputs))
        sinks.update(f"{sid}#in:{i+1}" for i in range(inputs))
    for line in root.findall("Line"):
        src = line.findtext('P[@Name="Src"]')
        dst = line.findtext('P[@Name="Dst"]')
        assert src and dst and line.find("Branch") is None, ET.tostring(line)
        if src.split("#")[0] in excluded:
            assert dst.split("#")[0] in excluded
            continue
        assert src in sources and dst in sinks, (src, dst)
        sources.remove(src)
        sinks.remove(dst)
        edges.add((src, dst))
    assert not sources and not sinks, (sources, sinks)
    return edges


def check_layout(contents):
    for path, data in contents.items():
        system_xml = ET.fromstring(data)
        boxes = {}
        for block in system_xml.findall("Block"):
            rect = json.loads(block.findtext('P[@Name="Position"]'))
            boxes[block.get("Name")] = rect
        for (a, (x, y, r, b)), (c, (u, v, w, h)) in combinations(boxes.items(), 2):
            assert min(r, w) <= max(x, u) or min(b, h) <= max(y, v), (path, a, c)
        for line in system_xml.findall("Line"):
            assert line.findtext('P[@Name="Src"]'), path
            for leaf in [line, *line.iter("Branch")]:
                assert leaf.find("Branch") is not None or leaf.findtext('P[@Name="Dst"]'), path


def physical_graph(data):
    """Resolve local From/Goto pairs to the computational source of each port."""
    root = ET.fromstring(data)
    incoming = {}
    for line in root.findall("Line"):
        source = line.findtext('P[@Name="Src"]')
        for endpoint in line.iter("P"):
            if endpoint.get("Name") == "Dst":
                assert endpoint.text not in incoming
                incoming[endpoint.text] = source
    send, read, blocks = {}, {}, {}
    for b in root.findall("Block"):
        sid, kind = b.get("SID"), b.get("BlockType")
        if kind in {"From", "Goto"}:
            tag = b.findtext('P[@Name="GotoTag"]')
            if kind == "Goto":
                assert tag not in send and b.findtext('P[@Name="TagVisibility"]', "local") == "local"
                send[tag] = incoming.pop(sid + "#in:1")
            else:
                read[sid + "#out:1"] = tag
            continue
        for field in b.findall("P"):
            if field.get("Name") in {"Position", "ZOrder", "ShowName"}:
                b.remove(field)
        ET.indent(b)
        blocks[sid] = ET.tostring(b).strip()
    assert set(read.values()) == set(send) and set(read) <= set(incoming.values())
    return blocks, {d: send[read[s]] if s in read else s for d, s in incoming.items()}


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
        root = system(active, ROOT_SYSTEM)
        systems = subtree(active, ROOT_SYSTEM)
        check_layout(systems)
        edges = root_connections(root)
        assert edges == root_connections(system(old, ROOT_SYSTEM), exclude_current=True)
        for kind, count in [("Inport", 39), ("Outport", 38)]:
            ports = [int(b.findtext('P[@Name="Port"]', "1"))
                     for b in root.findall(f'Block[@BlockType="{kind}"]')]
            assert sorted(ports) == list(range(1, count + 1))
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
        with zipfile.ZipFile(io.BytesIO(git_source(R1))) as reviewed:
            ref = subtree(reviewed, children(reviewed, ROOT_SYSTEM)["AN706_Sampling"])
            assert ref.keys() == an706.keys()
            destinations = 0
            for path, data in an706.items():
                graph = physical_graph(data)
                assert graph == physical_graph(ref[path]), path
                destinations += len(graph[1])
        charts = matlab_functions(active)
        before_charts = matlab_functions(old)
        assert all(name.split("/")[0] in COMMON and code == before_charts[name]
                   for name, code in charts.items())
        assert not any(name.startswith("AN706_Sampling/") for name in charts)
    return {"status": "PASS", "baseline": BASELINE, "legacy_source": LEGACY,
            "an706_reference": R1, "resolved_destinations": destinations,
            "layout": {"systems": len(systems), "block_overlaps": 0, "open_lines": 0},
            "root": {"inputs": 39, "outputs": 38, "baseline_edges": len(edges),
                     "dangling": 0, "branches": 0},
            "common_system_xml_byte_identical": counts,
            "ad7606_subsystems": sorted(current), "an9238_subsystems": sorted(historical),
            "an706_matlab_functions": 0, "ad7606_retained_matlab_functions": sorted(charts)}


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
