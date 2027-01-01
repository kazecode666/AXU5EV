"""E4-only hardware and application pairing checks. No device access."""
import json
import re
from pathlib import Path
from hashlib import sha256
from xml.etree import ElementTree
from zipfile import ZipFile
from e3_pair import binaries, hashes
from e4_params import ROOT, STUDIO, configure


def io_check(reports):
    ports = {}
    for line in (reports / "io.rpt").read_text(errors="replace").splitlines():
        fields = [x.strip() for x in line.split("|")]
        if len(fields) > 10 and fields[2].startswith(("j16_", "adc_")):
            ports[fields[2]] = (fields[1], fields[6])
    base = ROOT / "hardware/axu5ev"
    for count, path in [(25, base / "an706/an706_j15.xdc"),
                        (16, base / "motor_control/constraints/j16_ax04b_real.xdc")]:
        expected = re.findall(r"PACKAGE_PIN (\w+) IOSTANDARD LVCMOS33\} \[get_ports \{([^}]+)\}\]",
                              path.read_text(encoding="utf8"))
        assert len(expected) == count
        for ball, port in expected:
            assert ports[port] == (ball, "LVCMOS33"), port
    return ports


def check_pl_sources(candidate, cfg):
    """Compare what Vivado actually received against the sealed package."""
    hw = candidate / "hardware"
    inputs = (hw / "reports/synthesis_sources.txt").read_text(encoding="utf8").splitlines()
    paths = [Path(x.strip()) for x in inputs if "AXU5EV_Experiment_FOC/" in x]
    sealed = candidate / "package27b/hdl/AXU5EV_Experiment_FOC"
    # Only the top-level wiring is replaced. The original generated DUT
    # stays sealed in the package and is the XSim comparison oracle.
    generated = {f.name for f in sealed.glob("*.sv")}
    generated.remove("AX04_FOC_FOC_DUT.sv")
    assert len(paths) == 28 and {p.name for p in paths} == generated
    connections = ROOT / "hardware/axu5ev/motor_control/rtl/control/e4_foc_connections.sv"
    assert inputs.count(connections.as_posix()) == 1
    for p in paths:
        assert p.read_bytes() == (sealed / p.name).read_bytes(), p
    roots = {p.parents[2] for p in paths}
    assert len(roots) == 1
    source = json.loads((roots.pop() / "motor.json").read_bytes())
    assert all(source[k] == cfg[k] for k in ("values", "pl_hash", "pl_sha256"))
    c = cfg["values"]
    expected = {"E4_CONTROL", "E4_U_Q24=" + str(int(c["u_q24"])), "MC_ID=" + str(int(c["id_q24"])), "MC_IQ=" + str(int(c["iq_q24"])),
                "MC_HASH=" + str(cfg["pl_hash"]), "E4_I_TRIP_Q24=" + str(int(c["trip_q24"]))}
    for ip in ("adc_observer", "ax04b_realtime"):
        name = "design_1_" + ip + "_0_0"
        tcl = hw / "project/ax02a_ps.runs" / (name + "_synth_1") / (name + ".tcl")
        script = tcl.read_text(encoding="utf8")
        macros = re.findall(r"set_property verilog_define \{([^}]+)\}", script)
        assert len(macros) == 1 and expected <= set(macros[0].split()), ip
        if ip == "adc_observer":
            assert connections.as_posix() in script
            assert set(paths) == {Path(l.strip()) for l in script.splitlines()
                                  if "AXU5EV_Experiment_FOC/" in l}
    print("E4 FOC inputs 28/28 plus d5 connections and both IP synthesis defines match", *sorted(expected))


def timing(reports):
    report = (reports / "timing_summary.rpt").read_text(errors="replace")
    slack = re.search(r"^\s*((?:[-\d.]+\s+[-\d.]+\s+\d+\s+\d+\s*){3})$", report, re.M)[1].split()
    assert all(float(slack[i]) >= 0 and int(slack[i+2]) == 0 for i in (0, 4, 8))
    return {k: float(v) for k, v in zip(("WNS", "WHS", "WPWS"), slack[::4])}


def interface_timing(reports):
    result = {}
    for name, count in (("adc_input_max", 17), ("adc_input_min", 17),
                        ("adc_output_max", 4), ("adc_output_min", 4), ("bus_skew", None)):
        report = (reports / (name + ".rpt")).read_text(errors="replace")
        good = re.findall(r"Slack \(MET\)\s*:\s*([+\d.-]+)ns", report)
        assert good and "VIOLATED" not in report and (count is None or len(good) == count), name
        result[name] = min(map(float, good))
    check = (reports / "check_timing.rpt").read_text(errors="replace")
    assert "unconstrained_internal_endpoints (0)" in check
    return result


def hardware(candidate):
    cfg = configure(candidate / "package27b", verify=True)
    old = json.loads((candidate / "e4_motor.json").read_bytes())
    assert all(cfg[k] == old[k] for k in ("values", "pl_hash", "pl_sha256"))
    assert (candidate / "e4_motor.json").read_bytes() == (candidate / "package/motor.json").read_bytes()
    check_pl_sources(candidate, cfg)
    c = cfg["values"]
    hw = candidate / "hardware"
    reports = hw / "reports"
    with ZipFile(hw / "ax04b_an706.xsa") as z:
        assert z.read("ax04b_an706.bit") == (hw / "ax04b_an706.bit").read_bytes()
        tree = ElementTree.fromstring(z.read("design_1.hwh"))
    modules = {m.get("INSTANCE"): m for m in tree.iter("MODULE")}
    for instance, expected in {
        "ax04b_realtime_0": dict(E4_BUS_GAIN=str(int(c["u_q24"])),
                                 E4_THRESHOLD=str(int(c["trip_q24"])), E4_HASH=str(cfg["pl_hash"]),
                                 SELFTEST="0", E3_PROFILE="0", MBDL4="1", AN706_PROFILE="1",
                                 FRAME_CYCLES="5000", C_BASEADDR="0x80002000"),
        "adc_observer_0": dict(CAL_WINDOW_FRAMES="2048", MBDL4="1", T11_PREVIEW="0", C_BASEADDR="0x80000000"),
    }.items():
        module = modules[instance]
        for key, value in expected.items():
            actual = module.find(f"./PARAMETERS/PARAMETER[@NAME='{key}']")
            assert actual is not None and actual.get("VALUE") == value, (instance, key, value)
        assert module.find("./PORTS/PORT[@NAME='s_axi_aclk']").get("CLKFREQUENCY") == "49999500"
    out = modules["adc_observer_0"].find("./PORTS/PORT[@NAME='e4_frame_o']")
    inp = modules["ax04b_realtime_0"].find("./PORTS/PORT[@NAME='e4_frame_i']")
    assert out.get("SIGNAME") and inp.get("SIGNAME") == out.get("SIGNAME")
    assert out.get("LEFT") == inp.get("LEFT") == "322"
    def signal(instance, port):
        return modules[instance].find(f"./PORTS/PORT[@NAME='{port}']").attrib["SIGNAME"]
    assert signal("ax04b_realtime_0", "ch5_relay_o") == signal("adc_observer_0", "ch5_relay_i")
    assert modules["ax04b_realtime_0"].find("./PORTS/PORT[@NAME='ch5_precharged_i']") is None
    constant = modules["zero"].find("./PARAMETERS/PARAMETER[@NAME='CONST_VAL']")
    assert int(constant.attrib["VALUE"], 0) == 0
    print("E4 ADC trip + CH5 323-bit frame, relay path, manual PS permit (no external precharge input)")
    ports = io_check(reports)
    print("E4 ADC and bus skew slack (ns)", interface_timing(reports))
    assert c["trip_ready"] and STUDIO.read_bytes() == (candidate / "package27b/motor.json").read_bytes()
    assert STUDIO.with_name("e4_motor_app22.json").read_bytes() == (candidate / "e4_motor.json").read_bytes()
    drivers = (reports / "mbdl4_drivers.txt").read_text().splitlines()
    assert len(drivers) == 11
    for row in drivers:
        name, ball, driver, cell = row.split()
        assert ports[name] == (ball, "LVCMOS33") and driver not in ("GND", "VCC")
    assert re.search(r"nets with routing errors\.*\s*:\s*0\s*:", (reports / "route_status.rpt").read_text())
    print("E4 hardware, J15 25/25 J16 16/16", timing(reports), hashes(hw))
    return cfg


def make_bsp(source, apps, profile):
    target = apps / "headers" / source.name
    target.parent.mkdir()
    target.write_text(source.read_text().replace("0x4158520dU", "0x4534410aU"))
    return target


def source_commit(run):
    identities = set()
    for app in ("control", "network"):
        for row in json.loads((run / app / "compile_commands.json").read_text()):
            match = re.search(r"-DE4_SOURCE_GIT=([a-f0-9]{40})\b", row["command"])
            assert match, "Missing E4 source commit"
            identities.add(match[1])
    assert len(identities) == 1, "Mixed E4 commits"
    sha = identities.pop()
    for app in ("network", "control"):
        assert sha.encode() + b"\0" in (run / app / "build" / (app + ".elf")).read_bytes(), app
    return sha


def check_apps(base, run, profile, launch):
    print("E4 firmware source", source_commit(run))
    assert launch["name"] == "MBDL4_E4_Unified_Manual"
    assert json.loads((run / "hardware.json").read_text()) == hashes(base / "hardware")
    assert json.loads((run / "binaries.json").read_text()) == binaries(base, run)
    assert (run / "network/_ide/bitstream/ax04b_an706.bit").read_bytes() == (
        base / "hardware/ax04b_an706.bit").read_bytes()
    assert b"mbdl4-e4-unified-4" in (run / "network/build/network.elf").read_bytes()
    assert "AX04B_APPLICATION_ID 0x4534410aU" in (run / "control/ax04b_bsp.h").read_text()
    for app in ("network", "control"):
        folder = run / app
        flags = json.loads((folder / "compile_commands.json").read_text())
        assert flags and all("-DE4_CONTROL=1" in row["command"] and "-DE4_HOST_TEST" not in row["command"]
                             and "-DE3_PROFILE" not in row["command"] for row in flags)
        for src in json.loads((run / (app + "_sources.json")).read_text()):
            orig = ROOT / src
            assert orig.read_bytes() == (folder / orig.name).read_bytes(), src
        assert profile["fingerprint"].encode() in (folder / "build" / (app + ".elf")).read_bytes()
        print("E4 imports verified", app, len(flags), "compilation units")
    print("E4 identity", profile["fingerprint"], "PL", profile["pl_hash"],
          "trip_ready", profile["values"]["trip_ready"])

def manifest(base, run, profile):
    """Seal the verified startup set after the common ELF checks succeed."""
    reports = base / "hardware/reports"
    files = [base / "hardware" / ("ax04b_an706." + ext) for ext in ("bit", "xsa", "ltx")]
    files += [base / "platform/dual/export/dual/sw/boot/fsbl.elf", run / "network/build/network.elf",
              run / "control/build/control.elf", run / "network/_ide/launch.json", base / "package27b/motor.json",
              base / "package27b/motor_params.h", base / "package27b/params.json", base / "package27b/generation.json"]
    files += [reports / name for name in ("synthesis_sources.txt", "io.rpt", "route_status.rpt",
                                          "timing_summary.rpt", "check_timing.rpt", "cdc.rpt", "drc.rpt",
                                          "methodology.rpt", "bus_skew.rpt", "j16_pin_audit.txt",
                                          "adc_input_min.rpt", "adc_input_max.rpt",
                                          "adc_output_min.rpt", "adc_output_max.rpt",
                                          "mbdl4_drivers.txt" if profile["values"]["trip_ready"]
                                          else "e4_outputs.txt")]
    source = source_commit(run)
    value = dict(launch="MBDL4_E4_Unified_Auto", fallback="MBDL4_E4_Unified_Manual",
                 ch5_precharge="manual request, R5 0xd8 permit + 0xd0 control", app="0x4534410a", interface="0x45345006",
                 build="mbdl4-e4-unified-4", firmware_commit=source, a53_commit=source, r5_commit=source,
                 u_q24=profile["values"]["u_q24"], schema=10, abi="0x4534000a", model="1.191", hardware_test="NOT_RUN",
                 timing_ns=timing(reports), io_timing_ns=interface_timing(reports), pins={"J15": 25, "J16": 16},
                 protection=profile["values"].get("protection_source", "disabled"),
                 thresholds={k: profile["values"][k] for k in ("i_trip", "v_trip", "v_margin", "v_limit", "v_max")},
                 field_release="NOT_RUN", trip_ready=profile["values"]["trip_ready"], trip_q24=profile["values"]["trip_q24"],
                 fingerprint=profile["fingerprint"], pl_hash=profile["pl_hash"],
                 pl_sha256=profile["pl_sha256"], r5_sha256=profile["r5_sha256"],
                 sha256={f.relative_to(base).as_posix(): sha256(f.read_bytes()).hexdigest() for f in files})
    path = run / "manifest.json"
    if path.exists():
        assert value == json.loads(path.read_bytes()), "E4 previously verified artifacts changed"
    else:
        with path.open("x", encoding="utf8", newline="\n") as f:
            json.dump(value, f, indent=2)
            f.write("\n")
    print("E4 manifest", path, sha256(path.read_bytes()).hexdigest())
