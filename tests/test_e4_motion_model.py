"""Compare every ERT trajectory sample with the Studio preview, offline."""
from pathlib import Path
import argparse
import os
import subprocess
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from e4_params import ERT, check_ert
from motor_control_studio.trajectory import segment


def check(folder, cc):
    check_ert(ERT.parent)
    folder.mkdir(parents=True)
    binary = folder / "motion.exe"
    if Path(cc).is_absolute():
        os.environ["PATH"] = str(Path(cc).parent) + os.pathsep + os.environ["PATH"]
    subprocess.run([cc, "-std=c11", "-Wall", "-Wextra", "-Werror", "-O2",
                    "-fno-fast-math", "-ffp-contract=off", f"-I{ERT}",
                    str(ROOT / "tests/e4_motion_model.c"), *map(str, sorted(ERT.glob("*.c"))),
                    "-lm", "-o", str(binary)], check=True)
    trace = folder / "motion.csv"
    with trace.open("xb") as output:
        subprocess.run([binary], stdout=output, check=True)
    print("PASS signed 20/30/10 mm/s slew and blocked-axis output clamp +/-22.5 mm/s")
    data = np.genfromtxt(trace, delimiter=",", names=True)
    moves = [(0, 40, 26, 200, 1000), (40, -10, 25, 125, 800), (-10, -9.6, 9, 20, 200)]
    for index, args in enumerate(moves, 1):
        rows = data[data["segment"] == index]
        times = rows["elapsed_s"]
        preview = segment(*args)
        x, v = np.array([preview.sample(t) for t in times]).T
        dx = max(abs(x - rows["position_ref_mm"]))
        dv = max(abs(v - rows["v_plan_mm_s"]))
        assert dx < 1e-9 and dv < 1e-9
        assert np.array_equal(rows["done"], times >= preview.duration)
        # First position event 9.9 ms, then one every 100 ACR frames.
        matched = abs(rows["position_mm"] - rows["adopted_position_mm"]) <= .02 + 1e-9
        events = ((np.rint(rows["time_s"] * 10000).astype(int) % 100) == 99)
        arrived = matched[events] & (rows["done"][events] == 1)
        assert np.count_nonzero(np.convolve(arrived, np.ones(5), "valid") == 5) == 1
        assert np.all(arrived[-5:]) and events[-1] and rows["ready"][-1]
        pos, ref = rows["position_loop_speed_ref_mm_s"], rows["speed_ref_mm_s"]
        assert max(abs(np.diff(ref))) <= .01 + 1e-9
        peaks = [max(abs(col)) for col in (v, pos, ref)]
        if index < 3:
            assert min(peaks) > 20
        else:
            assert preview.peak < args[2] and abs(preview.duration - 2*preview.ramp) < 1e-9
        print(f"PASS {args[0]} -> {args[1]} mm, {len(rows)} frames, "
              f"max delta x={dx:.3g} v={dv:.3g}, T={preview.duration:.6f} ready={times[-1]:.4f} s, "
              f"peaks plan/pos/ref={peaks[0]:.6f}/{peaks[1]:.6f}/{peaks[2]:.6f}")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cc", default="gcc")
    parser.add_argument("--output", type=Path, required=True)
    options = parser.parse_args()
    check(options.output, options.cc)
