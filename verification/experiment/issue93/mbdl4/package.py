"""Collect the reviewed MBDL4 control artifacts without programming hardware."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def collect(source, output):
    hardware, vitis = source / "hardware", source / "vitis"
    reports = hardware / "reports"
    startup = vitis / "startup_validation.json"
    info = json.loads(startup.read_text(encoding="utf8"))
    if (info["application_id"], info["launch"], info["profile"], info["sources_match"],
            info["matching_embedded_bit"]) != ("0x4158520a", "MBDL4_CONTROL_Manual", "AN706", True, True):
        raise ValueError("Wrong application or launch")
    bit, ltx, xsa = [hardware / ("ax04b_an706." + suffix) for suffix in ("bit", "ltx", "xsa")]
    with ZipFile(xsa) as archive:
        bits = [n for n in archive.namelist() if n.endswith(".bit")]
        if len(bits) != 1 or archive.read(bits[0]) != bit.read_bytes():
            raise ValueError("Embedded BIT mismatch")
    timing = (reports / "timing_summary.rpt").read_text(encoding="utf8")
    rows = timing.split("WNS(ns)", 1)[1].splitlines()
    slacks = [float(rows[2].split()[i]) for i in (0, 4, 8)]
    if min(slacks) < 0 or "All user specified timing constraints are met" not in timing:
        raise ValueError("Timing failed")
    drc = (reports / "drc.rpt").read_text(encoding="utf8")
    if re.search(r"\|\s*(Error|Critical Warning)\s*\|", drc) or "Rule" not in drc:
        raise ValueError("Review DRC")
    drivers = (reports / "mbdl4_drivers.txt").read_text(encoding="utf8").splitlines()
    pins = {name: pin for name, pin, kind, *_ in map(str.split, drivers) if kind not in ("GND", "VCC")}
    xdc = HERE.parents[3] / "hardware/axu5ev/motor_control/constraints/j16_ax04b_real.xdc"
    expected = {name: pin for pin, name in re.findall(
        r"PACKAGE_PIN (\w+).*?get_ports \{(j16_[^}]+)\}", xdc.read_text(encoding="utf8"))
        if name.endswith("_o") or "_o[" in name}
    expected.pop("j16_ctrl_enable_o")
    if len(pins) != 10 or expected != pins:
        raise ValueError(f"Unexpected routed drivers: {pins}")
    files = [bit, ltx, xsa, vitis / "ax04b_realtime/build/ax04b_realtime.elf",
             vitis / "ax04b_platform/export/ax04b_platform/sw/boot/fsbl.elf",
             vitis / "ax04b_realtime/_ide/launch.json", Path(info["psu_init"]), startup,
             HERE / "r1/README.md", HERE / "r1/verify.ps1", xdc]
    files += [reports / name for name in ("mbdl4_drivers.txt", "timing_summary.rpt", "io.rpt",
                                         "drc.rpt", "route_status.rpt", "cdc.rpt", "methodology.rpt",
                                         "j16_pin_audit.txt", "bus_skew.rpt", "ps_revoke_recovery.rpt",
                                         "ps_revoke_removal.rpt", "revoke_detail.rpt", "output_paths.rpt", "global_hold.rpt",
                                         "check_timing.rpt", "clock_interaction.rpt", "exceptions.rpt")]
    hashes = {p.name: digest(p) for p in files if p.stat().st_size}
    if len(hashes) != len(files):
        raise ValueError("Empty file or duplicate name")
    output.mkdir(parents=True, exist_ok=False)
    for item in files:
        if digest(Path(shutil.copyfile(item, output / item.name))) != hashes[item.name]:
            raise ValueError(item)
    manifest = dict(kind="MBDL4_CONTROL", application_id=info["application_id"], board="NOT_RUN", power="NOT_RUN", motion="NOT_RUN",
                    setup_hold_pulse_ns=slacks, sha256=hashes)
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf8")
    print("MBDL4_PACKAGE_PASS", output, slacks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    collect(args.source, args.output)
