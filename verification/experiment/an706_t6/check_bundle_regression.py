"""Exercise the offline checker with reviewed and deliberately mismatched files."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
from check_an706_candidates import ARM_BIN, bitstream_files, control_startup_files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, required=True)
    parser.add_argument("--control", type=Path, required=True)
    parser.add_argument("--other-fsbl", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--arm-bin", type=Path, default=ARM_BIN)
    args = parser.parse_args()
    args.output.mkdir(parents=True)

    def check(capture, control, output, *flags):
        return subprocess.run([sys.executable, ROOT / "scripts/check_an706_candidates.py",
                               "--capture", capture, "--control", control, "--output", output,
                               "--arm-bin", args.arm_bin, *flags], capture_output=True, text=True)

    verified = args.output / "reviewed"
    normal = check(args.capture, args.control, verified)
    assert normal.returncode == 0 and "AN706_BUNDLE_CHECK_PASS" in normal.stdout, normal.stderr
    assert json.loads((verified / "candidates.json").read_text())["verification"] == "REVIEWED_MATCH"
    assert {file.name for file in verified.iterdir()} == {
        "candidates.json", "prepare_capture.tcl", "prepare_control.tcl", "capture_psu_init.tcl"}
    print("PASS reviewed pair")

    unreviewed = args.output / "unreviewed"
    draft = check(args.capture, args.control, unreviewed, "--record-unreviewed")
    assert draft.returncode == 0 and "AN706_UNREVIEWED_MANIFEST_WRITTEN" in draft.stdout, draft.stderr
    assert list(unreviewed.iterdir()) == [unreviewed / "candidates.json"]
    assert json.loads((unreviewed / "candidates.json").read_text())["verification"] == "UNREVIEWED"
    print("PASS unreviewed manifest generates no launchers")

    capture = args.output / "copy_capture"
    control = args.output / "copy_control"
    for source, copy, stem in ((args.capture, capture, "an706_capture"), (args.control, control, "ax04b_an706")):
        paths = (*bitstream_files(source, stem), *((source / "hardware/reports").iterdir()))
        if source == args.control:
            paths += control_startup_files(source)
        for file in paths:
            target = copy / file.relative_to(source)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(file, target)

    capture_bit = bitstream_files(capture, "an706_capture")[0]
    control_ltx = bitstream_files(control, "ax04b_an706")[1]
    control_fsbl = control_startup_files(control)[3]
    control_sta = control / "hardware/reports/timing_summary.rpt"
    ltx = control_ltx.read_bytes()
    core = next(core for device in json.loads(ltx)["ltx_root"]["ltx_data"]
                for core in device["debug_cores"] if core["type"] == "ILA_V3")
    uuid = core["uuid"].encode("ascii")
    other_uuid = (b"1" if uuid.startswith(b"0") else b"0") + uuid[1:]
    bit = capture_bit.read_bytes()
    for name, member, file, replacement in (
        ("bit", "capture/an706_capture.bit", capture_bit, bit[:-1] + bytes([bit[-1] ^ 1])),
        ("ltx", "control/ax04b_an706.ltx", control_ltx, ltx.replace(uuid, other_uuid, 1)),
        ("fsbl", "control/fsbl.elf", control_fsbl, args.other_fsbl.read_bytes()),
        ("sta", "control/reports/timing_summary.rpt", control_sta, control_sta.read_bytes() + b"\n"),
    ):
        original = file.read_bytes()
        assert replacement != original, f"Test fixture did not change {member}"
        file.write_bytes(replacement)
        output = args.output / f"rejected_{name}"
        try:
            failed = check(capture, control, output)
            assert failed.returncode != 0 and f"SHA-256 mismatch: {member}" in failed.stderr, failed
            assert not output.exists(), f"Mismatch produced a boot output directory: {output}"
        finally:
            file.write_bytes(original)
        print(f"PASS rejected {member} before generating startup files")

    print("AN706_BUNDLE_REGRESSION_PASS cases=6")


if __name__ == "__main__":
    main()
