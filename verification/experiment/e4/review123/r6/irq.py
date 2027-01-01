"""R6 directed IRQ and receipt checks. No mechanical plant or object scenarios."""
from pathlib import Path
import json
import os
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[5]
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "scripts")]
from test_e4_control import build
from e4_params import configure

cases = ["receipts", "blocked", "bias-corrupt", "tail-+", "tail--", "servo-pause",
         "servo-abort", "servo-invalid", "servo-reentry", "cancel-align", "cancel-start",
         "unload", "unload-invalid", "unload-stop", "unload-trip", "unload-post", "unload-timeout"]
cases += [f"done-{at}{sign}{v}" for at in (0,1) for sign in "+-" for v in "56x"]
for mode in ("speed", "position", "current"):
    cases.append(f"servo-{mode}")
    cases += [f"servo-{mode}-handoff-{kind}{sign}" for sign in "+-"
              for kind in ("done6","gap6","residual","check-2","check-3","check-5","check-6","check-x","trip")]
    cases += [f"servo-{mode}-handoff-cut-{cut}" for cut in ("version","stop","feedback","lost")]
cases += [f"guard-{cut}-{event}" for cut in range(10)
          for event in ("stop","disconnect","feedback","travel","current","p0","reset","overrun")]
cases += [stage+sign for stage in ("rise","hold","hold-edge","drop","switch","exit-speed") for sign in "+-"]
cases += [f"expire-{i}" for i in range(5)]

if __name__ == "__main__":
    run = Path(os.environ["E4_PACKAGE"])
    cfg = configure(run, verify=True)
    print(cfg["fingerprint"], json.dumps(cfg["values"]["probe_timing"]))
    folder = Path(sys.argv[1])
    binary = build(folder, run, os.environ.get("CC", "gcc"))
    failures = []
    for name in cases:
        result = subprocess.run([binary, name], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        (folder / (name+".log")).write_text(result.stdout, encoding="utf8")
        if result.returncode:
            failures.append(name)
        print(name, result.returncode, result.stdout.strip().splitlines()[-1], flush=True)
        if name in ("servo-speed", "receipts"):
            print("\n".join(s for s in result.stdout.splitlines() if s.startswith(("handoff","window","P0 "))))
    print("total", len(cases), "failures", failures)
    sys.exit(int(bool(failures)))
