"""Replay AN706 Simulink vectors and the qualified FOC cases in Vivado XSim."""

import argparse
import json
from pathlib import Path
import shutil

from ax04_validate_foc_rtl import ROOT, run_tool, validate as validate_foc


def verify(generated_dir, numeric_dir, run_dir, vivado_bin):
    numeric = json.loads((numeric_dir / "numeric.json").read_text())
    assert numeric["status"] == "PASS"
    rows = numeric["cycle_rows"]
    frames = numeric["frame_rows"]
    run_dir.mkdir(parents=True, exist_ok=False)
    work = run_dir / "preprocess"
    work.mkdir()
    for filename in ("stimulus.hex", "model_outputs.hex"):
        shutil.copyfile(numeric_dir / filename, work / filename)

    sources = sorted(generated_dir.glob("AX03C_AN706_*.sv"),
                     key=lambda file: (not file.name.endswith("_pkg.sv"), file.name))
    assert sources and sources[0].name == "AX03C_AN706_AN706_Preprocess_pkg.sv"
    testbench = ROOT / "verification/experiment/an706_t3/an706_preprocess_tb.sv"
    run_tool(vivado_bin, "xvlog", ["-sv", *map(str, sources), str(testbench)], work)
    run_tool(vivado_bin, "xelab", ["an706_preprocess_tb", "-s", "an706_preprocess_sim"], work)
    run_tool(vivado_bin, "xsim", ["an706_preprocess_sim", "-runall", "-testplusarg", f"rows={rows}"], work)
    log = (work / "xsim.console.log").read_text(encoding="utf-8", errors="replace")
    comparisons = 36 * rows
    assert f"AX03C_AN706_RTL_PASS rows={rows} frames={frames} comparisons={comparisons}" in log, log

    overlay = ROOT / "generated/experiment/ax05a_03/pl/AXU5EV_Experiment_FOC"
    foc = validate_foc(numeric_dir / "foc_model.csv", run_dir / "foc", vivado_bin, None,
                       source_dir=overlay, dq_vectors=numeric_dir / "foc_dq_vectors.hex")
    result = {
        "status": "PASS", "preprocess_cycles": rows, "preprocess_frames": frames,
        "preprocess_port_comparisons": comparisons, "foc_frames": foc["frames"],
        "foc_duty_checks": foc["checks"], "foc_dq_checks": foc["dq_checks"],
        "foc_result_phase": foc["output_phase"],
    }
    (run_dir / "results.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--generated-dir", type=Path, required=True)
    parser.add_argument("--numeric-dir", type=Path, required=True)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--vivado-bin", type=Path, default=Path("E:/AMDDesignTools/2026.1/Vivado/bin"))
    args = parser.parse_args()
    print(json.dumps(verify(args.generated_dir.resolve(), args.numeric_dir.resolve(),
                            args.run_dir.resolve(), args.vivado_bin.resolve()), indent=2))
