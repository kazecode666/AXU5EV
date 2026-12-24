"""Offline, profile-bound E3 checks shared by Vitis and the ELF audit."""
from hashlib import sha256
from pathlib import Path
import json
import re
import sys
from xml.etree import ElementTree
from zipfile import ZipFile

if sys.flags.optimize:
    raise RuntimeError("Run verification without -O")

ROOT = Path(__file__).resolve().parents[1]
NAMES = {1: "relcon", 2: "encon", 3: "control"}


def hashes(folder):
    return {ext: sha256((folder / ("ax04b_an706." + ext)).read_bytes()).hexdigest()
            for ext in ("bit", "xsa", "ltx")}


def binaries(candidate, run):
    paths = (candidate / 'platform/dual/export/dual/sw/boot/fsbl.elf',
             run / 'control/build/control.elf', run / 'network/build/network.elf')
    return {p.name: sha256(p.read_bytes()).hexdigest() for p in paths}


def hardware(candidate):
    hw = candidate / "hardware"
    action = (hw / "e3_profile.txt").read_text().strip().lower()
    assert action in NAMES.values()
    profile = next(i for i, name in NAMES.items() if name == action)
    with ZipFile(hw / "ax04b_an706.xsa") as z:
        assert z.read("ax04b_an706.bit") == (hw / "ax04b_an706.bit").read_bytes()
        tree = ElementTree.fromstring(z.read("design_1.hwh"))
    modules = {m.get("INSTANCE"): m for m in tree.iter("MODULE")}
    for instance, expected in {
        "ax04b_realtime_0": {"E3_PROFILE": str(profile), "SELFTEST": "0", "AN706_PROFILE": "1",
                             "FRAME_CYCLES": "5000", "MBDL4": "1", "C_BASEADDR": "0x80002000"},
        "adc_observer_0": {"MBDL4": "0", "T11_PREVIEW": "0", "C_BASEADDR": "0x80000000"},
    }.items():
        module = modules[instance]
        for key, value in expected.items():
            actual = module.find(f"./PARAMETERS/PARAMETER[@NAME='{key}']")
            assert actual is not None and actual.get("VALUE") == value, (instance, key, value)
        clk = module.find("./PORTS/PORT[@NAME='s_axi_aclk']")
        assert clk.get("CLKFREQUENCY") == "49999500"
    expected = ({"e3_relcon_o": "j16_relcon_o", "e3_encon_o": "j16_encon_o",
                 "e3_reset_n_o": "j16_f_reset_n_o"} if profile == 3 else
                {"e3_pulse_o": f"j16_{action}_o"})
    rt = modules["ax04b_realtime_0"]
    for signal, pin in expected.items():
        connections = rt.findall(f"./PORTS/PORT[@NAME='{signal}']/CONNECTIONS/CONNECTION")
        assert [(c.get("INSTANCE"), c.get("PORT")) for c in connections] == [("External_Ports", pin)]
    if profile == 3:
        source = modules["adc_observer_0"].find("./PORTS/PORT[@NAME='ax04b_ctrl_enable_o']")
        monitor = rt.find("./PORTS/PORT[@NAME='e3_buffer_active_i']")
        assert source.get("SIGNAME") and source.get("SIGNAME") == monitor.get("SIGNAME")
    reports = hw / "reports"
    pins = (reports / "j16_pin_audit.txt").read_text()
    assert len(re.findall(r"^j16_\S+ \w+ LVCMOS33$", pins, re.M)) == 16
    outputs = (reports / "e3_outputs.txt").read_text().splitlines()
    assert len(outputs) == 11
    seen = set()
    for line in outputs:
        name, ball, io, driver, _ = line.split(maxsplit=4)
        assert f"{name} {ball} {io}" in pins and io == "LVCMOS33"
        seen.add(name)
        if name in expected.values() or name == "j16_ctrl_enable_o":
            assert driver not in ("VCC", "GND")
        else:
            assert driver == ("VCC" if name == "j16_f_reset_n_o" else "GND")
    assert seen == {f"j16_pwm_{leg}_o[{i}]" for i in range(3) for leg in "hl"} | {
        "j16_ctrl_enable_o", "j16_pwm_enable_o", "j16_encon_o", "j16_relcon_o", "j16_f_reset_n_o"}
    stop = (reports / "e3_stop.rpt").read_text(errors="replace")
    assert "Slack (MET)" in stop and "Slack (VIOLATED)" not in stop
    assert re.search(r"nets with routing errors\.*\s*:\s*0\s*:", (reports / "route_status.rpt").read_text())
    report = (reports / "timing_summary.rpt").read_text(errors="replace")
    rows = re.findall(r"^\s*([-\d.]+\s+[-\d.]+\s+\d+\s+\d+\s+[-\d.]+\s+[-\d.]+\s+\d+\s+\d+\s+[-\d.]+\s+[-\d.]+\s+\d+\s+\d+)\s*$", report, re.M)
    slack = rows[0].split()
    assert all(float(slack[i]) >= 0 and int(slack[i+2]) == 0 for i in (0, 4, 8))
    print("E3 hardware", action, "WNS/WHS/WPWS", *slack[::4], hashes(hw))
    return profile


def make_bsp(source, apps, profile):
    # Only the application identity differs from the verified E2 register map.
    target = apps / "headers" / source.name
    target.parent.mkdir()
    target.write_text(source.read_text().replace("0x4158520dU", f"0x4533410{profile}U"))
    return target


def check_apps(base, run, profile, launch):
    name = NAMES[profile]
    assert launch["name"] == f"MBDL4_E3_{name.upper()}_Manual"
    assert json.loads((run / "hardware.json").read_text()) == hashes(base / "hardware")
    assert json.loads((run / "binaries.json").read_text()) == binaries(base, run)
    assert (run / "network/_ide/bitstream/ax04b_an706.bit").read_bytes() == (
        base / "hardware/ax04b_an706.bit").read_bytes()
    assert f"mbdl4-e3-{name}-1".encode() in (run / "network/build/network.elf").read_bytes()
    assert f"AX04B_APPLICATION_ID 0x4533410{profile}U" in (run / "control/ax04b_bsp.h").read_text()
    for app in ("network", "control"):
        folder = run / app
        flags = json.loads((folder / "compile_commands.json").read_text())
        assert flags and all(f"-DE3_PROFILE={profile}" in row["command"] for row in flags)
        for src in json.loads((run / (app + "_sources.json")).read_text()):
            orig = ROOT / src
            assert orig.read_bytes() == (folder / orig.name).read_bytes(), src
        print("E3 imports verified", app, len(flags), "compilation units")
