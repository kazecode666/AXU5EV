"""Check the R02_NOMINAL or R03_UNIFIED bundle and prepare manual PL-loading Tcl offline."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

from check_an706_candidates import ARM_BIN, EVIDENCE, ROOT, check_irq_stack, elf_layout, sha, write_launch

MANIFEST = ROOT / "verification/experiment/an706_board_feedback/20261208/nominal_candidate.json"
CONFIG = ROOT / "firmware/r5/motor_control/build_config.gem3.an706.nominal.json"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--unified", action="store_true", help="check the independent R03_UNIFIED candidate")
    args = parser.parse_args()
    control = args.control.resolve()
    config = CONFIG.with_name("build_config.gem3.an706.unified.json") if args.unified else CONFIG
    manifest_path = (ROOT / "verification/experiment/issue89/unified_candidate.json"
                     if args.unified else MANIFEST)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    frozen = json.loads((EVIDENCE / "results.json").read_text(encoding="utf-8"))["control"]["files"]
    for relative, expected in manifest["files"].items():
        path = control.parent / relative
        if sha(path) != expected:
            raise ValueError(f"Artifact SHA-256 mismatch: {path}")
        if relative.startswith("R01/") and frozen[path.name] != expected:
            raise ValueError(f"Artifact differs from accepted R01 fingerprint: {path}")
        if relative.startswith(control.name + "/hardware/") and frozen[path.name] != expected:
            raise ValueError(f"Candidate hardware differs from accepted R01: {path}")
    env = dict(os.environ, MOTOR_CONTROL_CONFIG=str(config), MOTOR_CONTROL_AN706_CANDIDATE=str(control))
    if not args.unified:
        env["MOTOR_CONTROL_AN706_REVIEWED_BASELINE"] = "a79355671b51b2f8784f0f646fd9e84b9059423a"
    startup = json.loads(subprocess.check_output(
        [sys.executable, ROOT / "scripts/motor_control_build.py", "--check-startup"], env=env, text=True))
    if (startup["status"] != "OFFLINE_STARTUP_CHECK_PASS" or
        startup["application_id"] != manifest["application_id"] or startup["launch"] != manifest["launch"]):
        raise ValueError("Candidate startup identity mismatch")
    elf = Path(startup["elf"])
    layout = elf_layout(elf, ARM_BIN)
    layout["irq_call_chain"] = check_irq_stack(elf, ARM_BIN, layout["irq_stack"]["bytes"])
    output = args.output.resolve()
    output.mkdir(parents=True)
    write_launch(output / "prepare_control.tcl", "an706_load_control_pl",
                 Path(startup["bitstream"]), Path(startup["psu_init"]))
    (output / "nominal_startup.json").write_text(
        json.dumps(dict(startup=startup, r5=layout, manifest=manifest), indent=2) + "\n",
        encoding="utf-8")
    kind = "UNIFIED" if args.unified else "NOMINAL"
    print(f"AN706_{kind}_BUNDLE_CHECK_PASS {output}")


if __name__ == "__main__":
    main()
