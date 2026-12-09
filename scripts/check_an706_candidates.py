"""Check the two AN706 bundles and prepare explicit XSDB commands. Offline only."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from xml.etree import ElementTree
from zipfile import ZipFile

from an706_irq_stack import check_irq_stack
from motor_control_studio.prepare import tcl_path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "firmware/r5/motor_control/build_config.gem3.an706.json"
EVIDENCE = ROOT / "verification/experiment/an706_t6"
ARM_BIN = Path("E:/AMDDesignTools/2026.1/Vitis/gnu/armr5/nt/gcc-arm-none-eabi/bin")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def column(result, pattern):
    match = re.search(pattern, result, re.MULTILINE)
    require(match, f"Missing report data for {pattern}")
    return match.groups()


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def bitstream_files(candidate, stem):
    return tuple(candidate / "hardware" / f"{stem}.{kind}" for kind in ("bit", "ltx", "xsa"))


def control_startup_files(candidate):
    app = candidate / "vitis/ax04b_realtime"
    platform = candidate / "vitis/ax04b_platform"
    elf = app / "build/ax04b_realtime.elf"
    return (elf, elf.with_suffix(".map"), platform / "hw/sdt/psu_init.tcl",
            platform / "export/ax04b_platform/sw/boot/fsbl.elf", app / "_ide/launch.json")


def require_fingerprint(member, actual, expected):
    require(actual == expected, f"SHA-256 mismatch: {member} (expected {expected}, found {actual})")


def review_reports(capture, control, expected):
    archive = EVIDENCE / "routed_reports.zip"
    require_fingerprint(archive.name, sha(archive), expected)
    candidates = {"capture": capture, "control": control}
    with ZipFile(archive) as reports:
        for member in reports.namelist():
            candidate, name = member.split("/")
            data = (candidates[candidate] / "hardware/reports" / name).read_bytes()
            # The published archive omits only the local host header.
            data = b"\n".join(line for line in data.split(b"\n") if not line.startswith(b"| Host "))
            require_fingerprint(f"{candidate}/reports/{name}", sha256(data).hexdigest(),
                                sha256(reports.read(member)).hexdigest())


def pin_audit(io, capture_only):
    adc = ROOT / "hardware/axu5ev/an706/an706_j15.xdc"
    drive = ROOT / "hardware/axu5ev/motor_control/constraints/j16_ax04b_real.xdc"
    pattern = r"PACKAGE_PIN ([A-Z0-9]+) IOSTANDARD LVCMOS33\} \[get_ports \{([^}]+)\}"
    adc_pins = dict(re.findall(pattern, adc.read_text()))
    drive_pins = {pin: port for pin, port in re.findall(pattern, drive.read_text())
                  if not capture_only or re.search(r"_o(?:\[\d+\])?$", port)}
    require(len(adc_pins) == 25 and len(drive_pins) == (11 if capture_only else 16),
            "Unexpected J15 or J16 constraint source")
    routed = {}
    for line in io.read_text().splitlines():
        cols = [field.strip() for field in line.split("|")]
        if len(cols) > 7 and cols[6] == "LVCMOS33" and cols[1] in adc_pins.keys() | drive_pins.keys():
            routed[cols[1]] = cols[2]
    require(routed == adc_pins | drive_pins, "Routed package pin or I/O standard differs from constraint")
    return dict(j15=len(adc_pins), j16=len(drive_pins))


def read_reports(hardware, capture_only):
    reports = hardware / "reports"
    summary = (reports / "timing_summary.rpt").read_text()
    fields = summary.split("| Design Timing Summary", 1)[1].splitlines()
    slacks = next(line.split() for line in fields if re.match(r"^\s*-?\d+\.\d+\s+", line))
    timing = {name: float(slacks[index]) for name, index in
              (("WNS", 0), ("TNS", 1), ("WHS", 4), ("THS", 5), ("WPWS", 8), ("TPWS", 9))}
    require(all(timing[key] >= 0 for key in ("WNS", "WHS", "WPWS")) and
            all(int(slacks[index]) == 0 for index in (2, 6, 10)), "Failing STA endpoints")
    timing_checks = (reports / "check_timing.rpt").read_text()
    counts = dict(re.findall(r"^\d+\. checking (\w+) \((\d+)\)$", timing_checks, re.MULTILINE))
    require(len(counts) == 12 and all(count == "0" for key, count in counts.items()
                                      if key not in {"no_input_delay", "no_output_delay"}),
            "Unconstrained timing endpoints or clocks")
    require(counts["no_input_delay"] == ("1" if capture_only else "6") and
            counts["no_output_delay"] == ("0" if capture_only else "1"),
            "Unexpected timed or asynchronous port classification")
    expected_async = {"adc_busy_i"}
    if not capture_only:
        expected_async.update({"j16_erri_n_i", "j16_erru_n_i", "j16_qepa_i", "j16_qepb_i", "j16_qepz_i"})
    untimed = timing_checks.rsplit("5. checking no_input_delay", 1)[1].split("7. checking multiple_clock")[0]
    ports = set(re.findall(r"^(?:adc|j16)_\w+$", untimed, re.MULTILINE))
    require(ports == expected_async | (set() if capture_only else {"j16_ctrl_enable_o"}),
            "An unexpected port lacks an external delay contract")

    clocks = (reports / "clocks.rpt").read_text()
    require(re.search(r"^clk_pl_0\s+20\.000\s", clocks, re.MULTILINE), "Missing 50 MHz acquisition clock")
    pwm_clock = re.search(r"^clk_out1_design_1_pwm_clock_0\s+10\.000\s", clocks, re.MULTILINE)
    require(bool(pwm_clock) == (not capture_only), "Unexpected 100 MHz PWM clock")
    adc_slack = {}
    for delay in ("max", "min"):
        adc = (reports / f"adc_input_{delay}.rpt").read_text()
        paths = re.findall(r"^Slack \((MET|VIOLATED)\)\s*:\s*(-?[\d.]+)ns", adc, re.MULTILINE)
        require(len(paths) == 17 and all(state == "MET" and float(value) >= 0 for state, value in paths),
                f"Not all 17 ADC input paths pass {delay} timing")
        adc_slack[delay] = min(float(value) for _, value in paths)

    route = (reports / "route_status.rpt").read_text()
    routable, = column(route, r"^\s*# of routable nets\.+\s*:\s*(\d+)")
    routed, = column(route, r"^\s*# of fully routed nets\.+\s*:\s*(\d+)")
    errors, = column(route, r"^\s*# of nets with routing errors\.+\s*:\s*(\d+)")
    require(routable == routed and errors == "0", "Routing is incomplete")

    drc = (reports / "drc.rpt").read_text()
    drc_rules = re.findall(r"^\|\s*([\w-]+)\s*\|\s*(Warning|Critical Warning|Error)\s*\|[^|]+\|\s*(\d+)",
                           drc, re.MULTILINE)
    require("Checks found:" in drc and all(sev == "Warning" for _, sev, _ in drc_rules),
            "Blocking DRC or missing DRC report")
    cdc = (reports / "cdc.rpt").read_text()
    rules = re.findall(r"^\s*(CDC-\d+)\s+(Info|Warning|Critical)\s+(\d+)", cdc, re.MULTILINE)
    require(rules and all(sev == "Info" or (rule == "CDC-15" and sev == "Warning")
                          for rule, sev, _ in rules), "Unexpected CDC summary")
    warnings = [line for line in cdc.splitlines() if re.match(r"^\s*\d+\s+CDC-15\s+Warning", line)]
    require(len(warnings) == sum(int(count) for rule, _, count in rules if rule == "CDC-15")
            and all("dbg_hub/" in line for line in warnings), "Unexpected CDC warning outside the debug IP")
    skew_summary = (reports / "bus_skew.rpt").read_text().split("2. Bus Skew Report Per Constraint")[-2]
    skew_slack = [float(value) for value in re.findall(
        r"(?:Slow|Fast)\s+\d+\.\d+\s+\d+\.\d+\s+(-?\d+\.\d+)\s*$", skew_summary, re.MULTILINE)]
    require(skew_slack and min(skew_slack) >= 0, "Failing or missing bus skew constraints")

    resources = {}
    util = (reports / "utilization.rpt").read_text()
    for label in ("CLB LUTs", "CLB Registers", "Block RAM Tile", "DSPs"):
        used, = column(util, r"^\|\s*" + label + r"\s*\|\s*([\d.]+)")
        resources[label] = float(used)

    rows = (reports / "power_hard_inhibit.txt").read_text().splitlines()[1:]
    expected = {f"j16_pwm_{kind}_o[{index}]": "GND" for kind in ("h", "l") for index in range(3)}
    expected.update(j16_pwm_enable_o="GND", j16_encon_o="GND", j16_relcon_o="GND", j16_f_reset_n_o="VCC")
    if capture_only:
        expected["j16_ctrl_enable_o"] = "GND"
    actual = dict(tuple(row.split()[:2]) for row in rows)
    require(actual == expected, "Routed power inhibit differs from the expected ties")
    return dict(timing_ns=timing, adc_input_slack_ns=adc_slack, external_port_exceptions=sorted(ports), routed_nets=int(routed),
                drc_checks=dict((rule, int(count)) for rule, _, count in drc_rules),
                cdc=dict((rule, int(count)) for rule, _, count in rules), min_bus_skew_slack_ns=min(skew_slack), resources=resources,
                io_pins=pin_audit(reports / "io.rpt", capture_only), hard_inhibit=actual)


def hardware_bundle(bitstream, capture_only):
    bit, ltx, xsa = bitstream
    result = read_reports(bit.parent, capture_only)
    with ZipFile(xsa) as archive:
        embedded = [name for name in archive.namelist() if name.endswith(".bit")]
        require(len(embedded) == 1 and archive.read(embedded[0]) == bit.read_bytes(), "XSA and bit differ")
        part = ElementTree.fromstring(archive.read("sysdef.xml")).find("SYSTEMINFO").get("PART")
        require(part == "xczu5ev-sfvc784-2-i", f"Incorrect device {part}")
        hwh = ElementTree.fromstring(archive.read("design_1.hwh"))
        modules = {node.get("INSTANCE"): node for node in hwh.findall(".//MODULE")}
        name = "capture_ila" if capture_only else "realtime_ila"
        depth = "2048" if capture_only else "8192"
        widths = (32, 96, 128, 128) if capture_only else (6, 32, 32, 128)
        signals = (("capture_0_acquisition_o", "capture_0_frame_identity_o", "capture_0_frame_words_o",
                    "capture_0_counters_o") if capture_only else
                   ("ax04b_probe_flags_dout", "adc_observer_0_ax04b_p0_id_o",
                    "ax04b_realtime_0_active_target_o", "pwm_control_0_debug_o"))
        present = {node.get("NAME"): node.get("VALUE") for node in modules[name].findall(".//PARAMETER")}
        require(present.get("C_DATA_DEPTH") == depth, f"Incorrect {name} depth")
        require(present.get("C_NUM_OF_PROBES") == str(len(widths)), f"Incorrect {name} probe count")
        if capture_only:
            require("an706_capture_test" in modules["capture_0"].get("VLNV", "") and
                    not {"ax04b_realtime_0", "adc_observer_0", "pwm_control_0"} & modules.keys(),
                    "Capture XSA contains the wrong design")
            reset = {node.get("NAME"): node.get("VALUE") for node in
                     modules["reset_pl0"].findall("./PARAMETERS/PARAMETER")}
            require(reset.get("C_EXT_RESET_HIGH") == reset.get("C_AUX_RESET_HIGH") == "0",
                    "Unexpected capture reset polarity")
        clock = modules["zynq_ultra_ps_e_0"].find(
            "./PARAMETERS/PARAMETER[@NAME='PSU__CRL_APB__PL0_REF_CTRL__ACT_FREQMHZ']")
        clock_mhz = float(clock.get("VALUE"))
        require(clock_mhz in (49.9995, 50.0), "PS clock is not the 50 MHz preset")
        init = archive.read("psu_init.tcl")

    probes = json.loads(ltx.read_text())["ltx_root"]["ltx_data"]
    cores = [core for device in probes for core in device["debug_cores"] if core["type"] == "ILA_V3"]
    require(len(cores) == 1 and cores[0]["name"].rsplit("/", 1)[-1] == name, "LTX core differs from XSA")
    pins = {pin["name"]: pin for pin in cores[0]["pins"]}
    require(set(pins) == {f"probe{i}" for i in range(len(widths))}, "Incomplete LTX probes")
    for i, (width, signal) in enumerate(zip(widths, signals)):
        pin = pins[f"probe{i}"]
        require(sorted((int(pin["leftIndex"]), int(pin["rightIndex"]))) == [0, width - 1],
                f"LTX probe {i} width differs")
        require([net["name"] for net in pin["nets"]] == ["design_1_i/" + signal],
                f"LTX probe {i} net differs")
    result.update(ps_pl0_mhz=clock_mhz, ila={name: dict(depth=int(depth), widths=widths, uuid=cores[0]["uuid"])})
    return init, result


def elf_layout(elf, arm_bin):
    def tool(name, *args):
        return subprocess.check_output([arm_bin / f"armr5-none-eabi-{name}.exe", *args, elf], text=True)

    sections = {name: (int(start, 16), int(start, 16) + int(length, 16)) for name, start, length in
                re.findall(r"^\s*\[\s*\d+\]\s+(\.\S+)\s+\S+\s+([a-fA-F\d]+)\s+\S+\s+([a-fA-F\d]+)",
                           tool("readelf", "-W", "-S"), re.MULTILINE)}
    memory = {sec: sections[sec] for sec in (".vectors", ".bootdata", ".text", ".data", ".bss", ".heap", ".stack")}
    require(memory[".vectors"][0] == 0 and memory[".bootdata"][1] <= 0x10000, "Vectors/boot spill outside R5 ATCM")
    for name in (".text", ".data", ".bss", ".heap", ".stack"):
        start, end = memory[name]
        require(0x100000 <= start <= end <= 0x10000000, f"{name} outside the low DDR mapping")
    symbols = {name: (int(address, 16), int(size, 16) if size else None) for address, size, name in re.findall(
        r"^([0-9a-f]+) (?:([0-9a-f]+) )?[a-zA-Z] (\S+)$", tool("nm", "-S"), re.MULTILINE)}
    irq_low, irq_top = (symbols[name][0] for name in ("_irq_stack_end", "__irq_stack"))
    stack_low, stack_top = (symbols[name][0] for name in ("_stack_end", "__stack"))
    trace, trace_bytes = symbols["trace_storage"]
    dma, dma_bytes = symbols["emac_bd_space"]
    bss_start, bss_end = memory[".bss"]
    require(irq_top - irq_low == 0x4000 and stack_top - stack_low == 0x10000, "Unexpected IRQ/main stack allocation")
    require(trace_bytes == 126976 and bss_start <= trace < trace + trace_bytes <= bss_end,
            "Trace buffer is outside BSS or has changed capacity")
    require(dma % 0x100000 == 0 and dma_bytes == 0x100000 and bss_start <= dma < dma + dma_bytes <= bss_end
            and (dma >= trace + trace_bytes or trace >= dma + dma_bytes), "GEM DMA layout conflicts with Trace")
    return dict(sections={name: [hex(low), hex(high)] for name, (low, high) in memory.items()},
                trace=dict(base=hex(trace), bytes=trace_bytes), dma=dict(base=hex(dma), bytes=dma_bytes),
                irq_stack=dict(base=hex(irq_low), bytes=irq_top-irq_low), stack=dict(base=hex(stack_low), bytes=stack_top-stack_low))


def write_launch(path, action, bit, init):
    capture_only = action == "an706_start_capture"
    ps = '    targets -set -filter {name == "Cortex-A53 #0"}\n'
    pl = '    targets -set -filter {name == "PL"}\n'
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(f"# Offline preparation only. Review the field guide before invoking {action}.\n"
                     f"proc {action} {{}} {{\n")
        load_init = f"    uplevel #0 [list source {tcl_path(init)}]\n"
        if capture_only:
            stream.write(ps + load_init + "    psu_init\n")
        stream.write(pl + f"    fpga -file {tcl_path(bit)}\n" + ps)
        if not capture_only:
            stream.write(load_init)
        stream.write("    psu_ps_pl_isolation_removal\n    psu_ps_pl_reset_config\n")
        if not capture_only:
            stream.write('    targets -set -filter {name == "Cortex-R5 #0"}\n'
                         '    puts "Matched PL initialized. Verify and manually resume R5_0."\n')
        stream.write("}\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", required=True, type=Path)
    parser.add_argument("--control", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--arm-bin", type=Path, default=ARM_BIN)
    parser.add_argument("--record-unreviewed", action="store_true",
                        help="Record structurally checked files for future review. Generates no startup scripts.")
    args = parser.parse_args()
    capture, control = args.capture.resolve(), args.control.resolve()
    capture_bits = bitstream_files(capture, "an706_capture")
    control_bits = bitstream_files(control, "ax04b_an706")
    startup_files = control_startup_files(control)
    capture_hashes = {path.name: sha(path) for path in capture_bits}
    control_hashes = {path.name: sha(path) for path in (*control_bits, *startup_files)}
    capture_init_name = "capture_psu_init.tcl"
    reviewed = None if args.record_unreviewed else json.loads((EVIDENCE / "results.json").read_text(encoding="utf-8"))
    require(args.record_unreviewed or isinstance(reviewed, dict), "Invalid reviewed manifest")
    if reviewed is not None:
        for candidate, hashes in (("capture", capture_hashes), ("control", control_hashes)):
            expected = reviewed[candidate]["files"]
            names = hashes.keys() | ({capture_init_name} if candidate == "capture" else set())
            require(names == expected.keys(), f"Unexpected reviewed manifest entries: {candidate}")
            for name, digest in hashes.items():
                require_fingerprint(f"{candidate}/{name}", digest, expected[name])
        review_reports(capture, control, reviewed["routed_reports_zip_sha256"])

    capture_init, capture_result = hardware_bundle(capture_bits, True)
    control_init, control_result = hardware_bundle(control_bits, False)
    capture_hashes[capture_init_name] = sha256(capture_init).hexdigest()
    if reviewed is not None:
        require_fingerprint(f"capture/{capture_init_name}", capture_hashes[capture_init_name],
                            reviewed["capture"]["files"][capture_init_name])

    env = dict(os.environ, MOTOR_CONTROL_CONFIG=str(CONFIG), MOTOR_CONTROL_AN706_CANDIDATE=str(control))
    if reviewed is not None:
        env["MOTOR_CONTROL_AN706_REVIEWED_BASELINE"] = reviewed["baseline"]
    startup = json.loads(subprocess.check_output(
        [sys.executable, ROOT / "scripts/motor_control_build.py", "--check-startup"], env=env, text=True))
    elf, mapping, init, _, _ = startup_files
    require((elf, mapping, init) == tuple(Path(startup[name]) for name in ("elf", "map", "psu_init")),
            "Vitis startup checker resolved a different file set")
    require(init.read_bytes().replace(b"\r\n", b"\n") == control_init.replace(b"\r\n", b"\n"),
            "Vitis PS initialization differs from the selected XSA")
    control_result.update(r5=elf_layout(elf, args.arm_bin), startup=startup)
    control_result["r5"]["irq_call_chain"] = check_irq_stack(elf, args.arm_bin, control_result["r5"]["irq_stack"]["bytes"])
    capture_result["files"] = capture_hashes
    control_result["files"] = control_hashes

    output = args.output.resolve()
    output.mkdir(parents=True)
    if reviewed is not None:
        capture_init_path = output / capture_init_name
        capture_init_path.write_bytes(capture_init)
        write_launch(output / "prepare_capture.tcl", "an706_start_capture", capture_bits[0], capture_init_path)
        write_launch(output / "prepare_control.tcl", "an706_load_control_pl", control_bits[0], init)
    results = dict(capture=capture_result, control=control_result, board="NOT_RUN",
                   verification="REVIEWED_MATCH" if reviewed is not None else "UNREVIEWED")
    receipt = output / "candidates.json"
    receipt.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    marker = "AN706_BUNDLE_CHECK_PASS" if reviewed is not None else "AN706_UNREVIEWED_MANIFEST_WRITTEN"
    print(f"{marker} {receipt}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        raise SystemExit(f"AN706_CHECK_FAILED: {exc}") from exc
