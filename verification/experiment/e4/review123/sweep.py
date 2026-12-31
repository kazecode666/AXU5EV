"""Run from repository root. CSV stdout of phase.c is one record per independent run."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
from pathlib import Path
import statistics
import subprocess
import sys

HERE = Path(__file__).resolve().parent
OUT = Path(sys.argv[1]).resolve()
OUT.mkdir(exist_ok=True, parents=True)
exe = OUT / "phase.exe"
gen = Path("generated/experiment/e4_04/r5")
subprocess.run(["gcc", "-std=c11", "-DONLINE", "-O2", "-Wall", "-Wextra", "-fno-fast-math",
                "-ffp-contract=off", "-I"+str(gen), HERE/"phase.c", HERE/"../review120/entry.c",
                *sorted(gen.glob("*.c")), "-lm", "-o", exe], check=True)

# Mass in kg, Coulomb drag in equivalent A, damping in N s/m, load and cogging
# in N, initial velocity in mm/s, initial coordinate in mm. Same grid for every arm.
profiles = {
    "normal": (5, .10, 55, 0, 0, 0, 0),
    "light": (3.8, .05, 45, .25, .15, 1, -.001),
    "heavy": (8, .10, 70, -.25, .15, -1, .001),
    "drag30": (5, .30, 55, 0, 0, 0, 0),
    "drag50": (5, .50, 55, 0, 0, 0, 0),
    "positive": (5, .15, 35, 2, .5, 0, 0),
    "negative": (5, .15, 35, -2, .5, 0, 0),
    "ring": (8, .005, 2, 0, 0, 0, 0),
    "locked": (5, .1, 55, 0, 0, 0, 0),
    "edge+": (5, .1, 55, 0, 0, 0, 118),
    "edge-": (5, .1, 55, 0, 0, 0, -118),
}
angles = sorted([*range(0, 360, 5), 179, 179.9, 180.1, 181])
paths = {"A": (.5, 0), "B": (.6, 0), "C": (.5, 90), "D": (.6, 90),
         "60": (.5, 60), "120": (.5, 120), "early": (.5, 90), "late": (.5, 90)}
inputs = "arm profile deg kg drag_A viscous load_N cog_N v0 x0 amps angle pre end jam fault target id"
outputs = ("allow truth reason err_deg projection pre_x hold_x residual_mm max_x vmax joules amps_peak "
           "slew tail_A exit_v drop_x wrap trip n sat_ms max_q phase_peak first_N v1 dx1 last_x last_v "
           "reverse_v reverse_dx span_mm coast_bound_mm last_v5")
columns = (inputs+" "+outputs).split()


def trial(arm, profile, phase, fault=0, target=5, tag=0):
    timing = {"early": (14000, 26000), "late": (23000, 35000)}.get(arm, (18000, 30000))
    return (arm, profile, phase, *profiles[profile], *paths[arm], *timing, int(profile == "locked"),
            fault, target, tag)


def simulate(name, cases):
    payload = "".join(" ".join(map(str, c[2:]))+"\n" for c in cases)
    with (OUT/(name+"-timeline.csv")).open("w") as trace:
        lines = subprocess.run([exe], text=True, input=payload,
                               stdout=subprocess.PIPE, stderr=trace, check=True).stdout.splitlines()
    with (OUT/(name+".csv")).open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(columns)
        for case, line in zip(cases, lines, strict=True):
            record = (*case, *line.split(","))
            assert len(record) == len(columns)
            writer.writerow(record)
    with (OUT/(name+".csv")).open() as f:
        return list(csv.DictReader(f))


def summarize(arm, scope, rows):
    complete = [r for r in rows if int(r["n"]) >= 42000]
    passed = [r for r in rows if int(r["allow"])]
    errors = sorted(abs(float(r["err_deg"])) for r in complete)
    counts = Counter((r["allow"], r["truth"]) for r in rows)
    def peak(key):
        return max(abs(float(r[key])) for r in rows)
    return [arm, scope, len(rows), *(counts[a,b] for a,b in ("11","10","00","01")),
            sum(float(r["projection"])<0 for r in passed), statistics.median(errors),
            errors[int(.95*(len(errors)-1))], max(errors), min(float(r["projection"]) for r in passed),
            *(peak(k) for k in ("max_x","vmax","joules","amps_peak","slew","tail_A","max_q","phase_peak")),
            sum(int(r["sat_ms"])>0 for r in passed),sum(int(r["trip"])==14 for r in passed),
            sum(int(r["trip"])==0 and not int(r["sat_ms"]) and float(r["dx1"])>0 and
                float(r["reverse_dx"])<0 and float(r["v1"])>0 and float(r["reverse_v"])<0 for r in passed),
            *(sum(r["reason"]==s for r in rows) for s in ("geometry","travel","unstable","exit"))]


if __name__ == "__main__":
    tests = [trial(a, "normal", p, target=s) for a in "ABCD" for p in (0,180) for s in (5,-5)]
    tests.extend(trial("A","normal",0,fault=f) for f in range(1,6))
    rows = simulate("sign", [(*t[:-1],i+1) for i,t in enumerate(tests)])
    for r in rows:
        print(*(r[k] for k in "id arm deg fault target allow first_N trip last_v5 dx1 reverse_dx".split()),flush=True)
    for r in rows[:8]:
        sign = int(r["target"])
        if r["deg"] == "180":
            assert r["trip"]=="14" and float(r["last_v5"])*sign<0 and float(r["max_q"])==1.2
        else:
            assert r["trip"]=="0" and float(r["dx1"])*sign>0 and float(r["reverse_dx"])*sign<0
    # Additional current pulses and position-hold disturbances use the same
    # ERT. These directed cases do not enter the phase sweep confusion matrix.
    modes = [trial(a, "normal", p, fault=f, target=s)
             for a in "ABCD" for p in (0, 180) for f in (6, 7) for s in (1, -1)]
    modes.extend(trial(a, "normal", 180, fault=4) for a in "CD")
    for r in simulate("modes", [(*t[:-1], i+1) for i,t in enumerate(modes)]):
        print(*(r[k] for k in "id arm deg fault target allow first_N trip max_q dx1 last_v5".split()))
        opposite = r["arm"] in ("A","B") and r["deg"]=="180"
        direction = int(r["target"]) * (-1 if opposite else 1)
        if r["fault"]=="6":
            assert float(r["first_N"])*direction>0 and float(r["dx1"])*direction>0
        elif r["fault"]=="7":
            assert float(r["first_N"])*direction<0 and int(r["trip"])==(14 if opposite else 0)
        else:
            assert r["allow"]=="1" and r["trip"]=="14" and float(r["last_v5"])<=-100
    if "--directed" in sys.argv:
        sys.exit()
    summaries = []
    def sweep(arm):
        selected = profiles if arm in "ABCD" else list(profiles)[:3]
        return simulate(arm, [trial(arm, profile, phase) for profile in selected for phase in angles])

    # Separate processes keep the ERT's global state private to each arm.
    with ThreadPoolExecutor(max_workers=4) as pool:
        runs = list(pool.map(sweep, paths))
    for arm,data in zip(paths,runs):
        assert any(int(r["wrap"]) for r in data)
        for scope, part in (("normal",data[:228]),("stress",data[228:])):
            if part:
                row = summarize(arm, scope, part)
                print(*row,flush=True)
                summaries.append(row)
    with (OUT/"summary.csv").open("w",newline="") as f:
        w = csv.writer(f,lineterminator="\n")
        w.writerow(("arm scope N TP FP TN FN reverse_pass p50_abs p95_abs max_abs min_pass_cos "
                    "max_x vmax joules amps_peak slew tail_A max_q phase_peak saturated trips bidirectional "
                    "geometry travel unstable exit").split())
        w.writerows(summaries)
