"""Run the P1/P2 input vectors through the unmodified before and after ERTs."""
import argparse
import csv
import ctypes as c
from pathlib import Path
import subprocess
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
ap = argparse.ArgumentParser()
ap.add_argument("work", type=Path)
ap.add_argument("--cc", default="gcc")
args = ap.parse_args()
work = args.work.resolve()
gen = Path("generated/experiment/e4_04/r5")
work.mkdir(parents=True, exist_ok=True)
subprocess.run(["git", "archive", "-o", str(work/"old.zip"), "018751d", str(gen)], cwd=ROOT, check=True)
with ZipFile(work/"old.zip") as archive:
    archive.extractall(work)
out, cmd, cfg = (c.c_double*69)(), (c.c_double*20)(), (c.c_double*6)()
rows = []


def frame(raw=0, count=10):
    global k
    for _ in range(count):
        api.frame(k, raw, cmd, cfg, out)
        k += 1
    assert out[53] == 0


def start(config, raw=0):
    global k
    k = 0
    api.begin()
    cmd[:] = [0]*20
    cmd[6] = cmd[7] = 1
    cfg[:] = config
    frame(raw, 1000)


def log(case, phase):
    rows.append([ver, case, phase, k-1, *out[60:68], out[49], out[50], out[51], out[42], out[48]])


for ver, src in (("1.180", work/gen), ("1.181", ROOT/gen)):
    old = ver == "1.180"
    lib = work/(ver+".dll")
    subprocess.run([args.cc, "-O2", "-ffp-contract=off", "-fno-fast-math", "-DONLINE", "-shared",
                    "-I"+str(src), str(HERE.parent/"entry.c"), *map(str, sorted(src.glob("*.c"))),
                    "-o", str(lib), "-lm"], check=True)
    api = c.CDLL(str(lib))
    for sign in (1, -1):
        for kp, ki, step, residual in ((1., .05, 10, .32), (.041910, 3.775682, 150, .02292)):
            start([kp, ki, .4, 0, 0, 5])
            case = f"hard {kp} v{sign*step/5}"
            cmd[8] = 1
            frame(sign*step)
            log(case, "reset")
            assert out[66] and out[51] == out[49] == out[42] == 0
            assert abs(out[50] - (-sign*residual/.4 if old else 0)) < 1e-12
            cmd[8] = 0
            for n in range(1, 4):
                frame()
                log(case, n)
                expected = sign*residual if old else 0
                assert out[62] == out[66] == 0 and out[48] == 1, rows[-1]
                assert abs(out[49]-expected) < 1e-12
                assert abs(out[42]-(expected if n > 1 else 0)) < 1e-12, rows[-1]
                assert out[42] == out[51]
        # Saturate on an active speed tick, PAUSE with drive request off,
        # then restore it immediately at zero error for three speed ticks.
        start([1, .05, .4, 0, 0, 5])
        case = f"PAUSE v{2*sign}"
        frame(sign*10)
        log(case, "saturated")
        assert not out[66] and out[42] == -sign*1.2 and abs(out[50]+sign*.8) < 1e-12
        cmd[7], cmd[8] = 0, 1
        frame(sign*10)
        log(case, "pause")
        assert out[66] and out[42] == out[49] == out[51] == 0
        assert abs(out[50] - (-sign*.8001 if old else 0)) < 1e-12, rows[-2:]
        cmd[7], cmd[8] = 1, 0
        for n in range(1, 4):
            frame()
            log(case, n)
            assert out[62] == out[66] == 0 and out[48] == 1
            assert abs(out[42] - (sign*.32004 if old and n > 1 else 0)) < 1e-12
            assert old or out[49] == out[50] == out[51] == 0
        for name, raw in (("moving", 0), ("blocked", sign*110000), ("normal", 0)):
            start([.03, .15, .60, 1, .10, 5], raw)
            cmd[1] = sign*5
            peak = 0
            for n in range(1, 101):
                if name == "moving" and n == 3:
                    raw = 10*sign
                if name == "blocked" and n == 20:
                    raw -= sign
                frame(raw)
                peak = max(peak, abs(out[65]))
                if n in (1, 3, 6, 20, 50, 100):
                    log(name+str(sign), n)
            assert peak == (.10 if old or name == "normal" else 0), (ver, name, peak)
            if name != "normal":
                cfg[0] = .035
                frame(raw, 100)
                assert old or out[65] == 0
        start([.03, .15, .6, 1, .1, 5])
        cmd[1] = sign*5
        frame(0, 300)
        frame(15*sign, 50)
        assert out[65] == sign*.1
        frame(30*sign, 50)
        frame(45*sign, 50)
        log("fade"+str(sign), "two windows")
        assert 0 < out[65]*sign < .10
        frame(45*sign, 2100)
        assert not out[65]
        cmd[1] = -sign*5
        frame(45*sign, 1200)
        log("reverse"+str(sign), "new direction")
        assert out[65] == -sign*.1
        cmd[5] = 1
        frame(45*sign)
        assert out[65] == 0
    start([.26, .15, .40, 0, 0, 5])
    cmd[1], cmd[8] = 5, 1
    frame(0, 600)
    cmd[8] = 0
    frame()
    log("Kaw", "saturated")
    assert abs(out[50]-.10)<1e-12
    cfg[0] = .03
    frame()
    log("Kaw", "next")
    assert abs(out[49]-out[64]-.00075+.04)<1e-12
    print("PASS", ver, len(rows))
with (work/"speed.csv").open("w", newline="") as f:
    wr = csv.writer(f, lineterminator="\n")
    wr.writerow("model case phase frame r v e P I F hard clear_I I_next delta q iq_ref valid".split())
    wr.writerows(rows)
