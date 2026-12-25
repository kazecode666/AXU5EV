"""E4 standalone build. Never start Vivado for an offline-only generation."""
from e4_params import ROOT, STUDIO, configure, stage
from pathlib import Path
import argparse
import os
import subprocess


def build(args):
    candidate = args.candidate.resolve()
    if candidate.exists():
        raise FileExistsError("Choose a fresh candidate")
    run = candidate / "package"
    stage(args.frozen, run, "power" if args.power else "disabled", args.bench)
    cfg = configure(run, verify=True)
    values = cfg["values"]
    if not args.power and (run / "motor.json").read_bytes() != STUDIO.read_bytes():
        raise ValueError("Studio default does not match this disabled build")
    (candidate / "e4_motor.json").write_bytes((run / "motor.json").read_bytes())
    vendor = args.base / ".runtime/ax03b2/vendor_ps/design_1.bd"
    env = dict(os.environ, MC_FOC_DIR=str(run / "hdl/AXU5EV_Experiment_FOC"),
               MC_ID=str(int(values["id_q24"])), MC_IQ=str(int(values["iq_q24"])),
               MC_HASH=str(cfg["pl_hash"]), MC_TRIP=str(int(values["trip_q24"])),
               MC_E4="1", MC_E3="0", MC_MBDL4="1", MC_T11="0", MC_QEP_DEBUG="0",
               MC_AUTO="1", MC_ENCODER="1", MC_PWM="1", MC_AX05A="1", MC_AX04B="AN706",
               MC_AN706_PREPROCESS_LIST=str(ROOT / "verification/experiment/issue91/an706_candidate_sources.list"))
    subprocess.run([args.vivado, "-mode", "batch", "-source", ROOT / "hardware/axu5ev/motor_control/build.tcl",
                    "-tclargs", candidate / "hardware", "an706_candidate", vendor.resolve(strict=True)],
                   cwd=candidate, env=env, check=True)
    if not (candidate / "hardware/ax04b_an706.xsa").is_file():
        raise RuntimeError("Vivado export incomplete")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--base", type=Path, default=Path("D:/Project/AXU5EV"))
    parser.add_argument("--frozen", type=Path, required=True)
    parser.add_argument("--bench", type=Path, help="T06 motor_config snapshot from bench-v1")
    parser.add_argument("--power", action="store_true", help="Require matching reviewed bench-v1 generation")
    parser.add_argument("--vivado", default="E:/AMDDesignTools/2026.1/Vivado/bin/vivado.bat")
    build(parser.parse_args())
