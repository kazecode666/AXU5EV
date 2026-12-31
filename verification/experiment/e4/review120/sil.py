"""Compare frozen and new ERTs using the exact input matrix from compare_model.m."""
import argparse
import csv
import ctypes as c
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
vec = c.c_double
parser = argparse.ArgumentParser()
parser.add_argument("work", type=Path, help="directory containing replay.csv")
parser.add_argument("--cc", default="gcc")
parser.add_argument("--baseline-only", action="store_true", help="stop before writing theory results")
args = parser.parse_args()
work = args.work.resolve()


def build(name, online):
    src = ROOT / "generated/experiment" / name / "r5"
    lib = work / (name + ".dll")
    subprocess.run([args.cc, "-O2", "-std=c11", "-ffp-contract=off", "-fno-fast-math", "-shared",
                    "-I"+str(src), *(["-DONLINE"] if online else []), str(HERE/"entry.c"),
                    *map(str, sorted(src.glob("*.c"))), "-o", str(lib), "-lm"], check=True)
    x = c.CDLL(str(lib))
    x.begin()
    return x


old, new = build("e4_03", False), build("e4_04", True)
a, b, cmd, cfg = (vec*69)(), (vec*69)(), (vec*20)(), (vec*6)()
maxerr = saturated = clear = 0
with (work/"replay.csv").open() as f:
    for k, row in enumerate(csv.reader(f)):
        raw, *values = map(float, row)
        cmd[:], cfg[:] = values[:20], values[20:26]
        new.frame(k, int(raw), cmd, cfg, b)
        if k < 10000:
            old.frame(k, int(raw), cmd, cfg, a)
            if b[53] == 0:
                saturated += int(b[50] != 0)
                clear += int(b[67] and not b[66])
            assert a[:55] == b[:55], (k, [(i, a[i], b[i]) for i in range(55) if a[i] != b[i]])
        maxerr = max(maxerr, max(abs(x-y) for x, y in zip(values[26:], b[55:])))
        if k in (9999, 10499):
            assert abs(b[52] - (.5 if k == 9999 else .4)) < 1e-10
            print("position", k, b[52])
print("maxerr, saturated, clear",maxerr,saturated,clear)
assert maxerr < 1e-11 and saturated and clear
print("matched saturated and overshoot reset ticks", saturated, clear)
print("baseline 10000 x 55 identical, replay", k+1, "frames, CSV error", maxerr)
events = []


def mark(name):
    assert b[53] == 0
    events.append([name, (index-1)*500, (index-1)*5000, *b[55:68], b[51], b[49], b[50]])
    print(name, *(round(x, 10) for x in events[-1][8:]))


def frames(count=10, slope=0):
    global index, raw
    for _ in range(count):
        raw += slope
        new.frame(index, int(round(raw)), cmd, cfg, b)
        index += 1


def start(kp, ki, limit=.4, amp=0, initial=10000):
    global index, raw
    raw, index = initial, 0
    new.begin()
    cmd[:] = [0]*20
    cmd[6] = cmd[7] = 1
    cfg[:] = kp, ki, limit, int(amp > 0), amp, 5
    frames(1000)


for name, kp, ki, q2 in (("short", .01314, .3551, .0674755), ("5kg_T3", .04191, 3.775682, .22842841)):
    start(kp, ki)
    cmd[1], cmd[8] = 5, 1
    frames(600)
    cmd[8] = 0
    frames()
    mark(name+" first")
    assert abs(b[62]-5) < 1e-12 and b[64] == 0 and abs(b[51]-kp*5) < 1e-12
    assert abs(b[49]-ki*.005) < 1e-12
    frames()
    mark(name+" second")
    assert abs(b[51]-q2) < 1e-12
frames(400)
mark("charged")
assert b[49] == .4
cfg[2] = .1
frames()
mark("lower L")
assert b[49] == b[64] == .1
cfg[1], cfg[2] = .15, .6
frames()
mark("raise L and change Ki")
assert b[64] == .1 and abs(b[49]-.10075) < 1e-12
cfg[0] = (1.30-b[49])/5
frames()
mark("u=1.30")
assert b[51] == 1.2 and abs(b[50]-.1) < 1e-12
cfg[0] = .03
frames()
mark("delayed Kaw")
assert abs(b[49]-b[64]-.00075+.04) < 1e-12
cmd[1] = 0
frames(600)
mark("zero")
assert b[64] > 0
cmd[1] = -5
for ms in range(1, 2000):
    frames()
    if b[51] < 0:
        mark("reverse "+str(ms)+"ms")
        break
else:
    raise AssertionError("missing reversal")
cmd[7], cmd[8] = 0, 1
frames()
mark("disable")
assert b[51] == b[49] == 0
cmd[1], cmd[7], cmd[8] = 0, 1, 0
frames()
mark("reentry")
assert b[64] == 0
for sign in (1, -1):
    start(.03, .15, .6, .10)
    cmd[1] = sign*5
    frames(50)
    if b[65] == 0: frames()
    mark("start")
    assert abs(b[65]-.005*sign)<1e-12
    frames(190)
    mark("peak")
    assert b[65] == sign*.1
    frames(150, sign*.3)
    mark("two windows")
    frames(1000, sign*.3)
    mark("fade")
    assert 0 < sign*b[65] < .1
    frames(1100)
    mark("retired")
    assert b[65] == 0
    cfg[3] = 0
    frames()
    cfg[3] = 1
    frames(600)
    assert b[65] == 0
    cmd[1] = -sign*5
    frames(1200)
    mark("new direction")
    assert b[65] == -sign*.1
    cmd[1] = 0
    frames()
    assert b[65] == 0
start(.03, .15, .6, .1)
cmd[1] = 5
frames(10040)
mark("timeout")
assert b[65] == .1
frames(2000)
mark("timeout retired")
assert b[65] == 0
for reason in ("off", "zero", "opposite", "disable", "reset", "position", "overshoot", "limit", "fault", "encoder"):
    start(.03, .15, .6, .1, 109999 if reason == "limit" else 10000)
    cmd[1] = 5
    frames(300)
    assert b[65] == .1
    if reason == "off": cfg[3] = 0
    if reason == "zero": cmd[1] = 0
    if reason == "opposite": cmd[1] = -5
    if reason == "disable": cmd[7] = 0
    if reason == "reset": cmd[8] = 1
    if reason == "position": cmd[5] = 1
    if reason == "limit": raw = 110000
    if reason == "encoder": new.invalid(1)
    if reason == "fault": new.invalid(2)
    frames(10, 4 if reason == "overshoot" else 0)
    if reason == "encoder":
        assert b[42] == b[46] == b[48] == 0  # zero command, no PWM, invalid reference
        print("encoder invalid held observation", b[65], "committed q, PWM, valid", b[42],b[46],b[48])
        new.invalid(0)
        for recovery in range(1, 101):
            frames(1)
            if b[53] == 0 and not b[65]:
                break
            assert b[42] == b[46] == 0
        print("recovery frames", recovery)
    mark("cancel "+reason)
    assert not b[65], reason
    if reason == "limit": assert b[60] == 0 and abs(b[61]) <= .201 and not b[66]
with (work/"terms.csv").open("w", newline="") as f:
    writer = csv.writer(f, lineterminator="\n")
    writer.writerow("case sample tick kp ki L enable amp r v e P I_used F hard reset q next_I delta".split())
    writer.writerows(events)
print("PASS")

if args.baseline_only:
    raise SystemExit

# Feed back the Qt run's accepted parameter values for the theory groups.
import json
import numpy as np
from study import cases, export, summary, KF

online = {row["case"]: row for row in json.loads((HERE/"online.json").read_bytes())["events"]}
data, waves = [], []
new.simulate.argtypes = [vec, vec, vec, c.POINTER(vec), c.POINTER(vec)]
for mass in (1.9, 3.8, 5.):
    for name, (kp, ki, limit) in cases(mass).items():
        if name.startswith("T") or name == "short":
            record = online[name+"-"+str(mass if name != "short" else 1.9)]
            assert (kp, ki, limit) == (record["kp_asr"], record["ki_asr"], record["iq_int_limit"])
            kp, ki, limit = record["kp_asr"], record["ki_asr"], record["iq_int_limit"]
        cfg[:] = kp, ki, limit, int(name == "D"), .1 if name == "D" else 0, 5
        for drag in (0., .3, .5):
            for target in (5, -5, 10, -10):
                result = np.full((6000,12), np.nan)
                new.simulate(1000*KF/mass, drag, target, cfg, result.ctypes.data_as(c.POINTER(vec)))
                assert np.isfinite(result).all() and np.max(np.abs(result[:,8])) <= 1.2
                data.append((name,mass,drag,target,*summary(result.T,target),
                             np.sum(abs(result[:3000,5]) >= limit-1.e-12)))
                if mass == 1.9 and target == 5 and drag == .3 and name in ("B","D"):
                    waves.extend((name,*r) for r in result[::10])
header = (HERE/"response.csv").read_text().splitlines()[0].replace(",", " ")
export("ert_response.csv",header,data)
export("ert_wave.csv","case t cmd r v P I F u q iq dx mechanical_v",waves)
print("Cortex-R generated code, host plant", len(data), "cases")
