"""PR120 §11.1. Replay identical reversals against both unmodified ERTs."""
import argparse
import csv
import ctypes as c
from pathlib import Path
import subprocess
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
GEN = Path("generated/experiment/e4_04/r5")
parser = argparse.ArgumentParser()
parser.add_argument("work", type=Path)
parser.add_argument("--cc", default="gcc")
args = parser.parse_args()
work = args.work.resolve()
work.mkdir(parents=True)
subprocess.run(["git", "archive", "-o", str(work/"before.zip"), "a3677b8", str(GEN)], cwd=ROOT, check=True)
with ZipFile(work/"before.zip") as z:
    z.extractall(work)

probe = work/"probe.c"
probe.write_text('''#include "entry.c"
void observe(double *s) {
    s[0] = Y.position_mm;
    s[1] = D.v_ref_set_lim_z_DSTATE;
    s[2] = D.armed;
    s[3] = D.blocked;
    s[4] = D.last;
}
''')
rows = []
for model, path in (("1.184", work/GEN), ("1.185", ROOT/GEN)):
    lib = work/(model+".dll")
    subprocess.run([args.cc, "-O2", "-ffp-contract=off", "-fno-fast-math", "-DONLINE", "-shared",
                    "-I"+str(path), "-I"+str(HERE.parent), str(probe), *map(str, sorted(path.glob("*.c"))),
                    "-o", str(lib), "-lm"], check=True)
    api = c.CDLL(str(lib))
    for side in (1, -1):
        for hit in (999, 1000, 1001):
            api.begin()
            out, cmd, state = (c.c_double*69)(), (c.c_double*20)(), (c.c_double*5)()
            cfg = (c.c_double*6)(.03, .15, .6, 1, .10, 5)
            cmd[6] = cmd[7] = 1
            safe = peak = 0.
            starts = 0
            active = False
            first = None
            expected = int(model == "1.185" or hit != 1000)
            for k in range(3000):
                j = k-999
                cmd[1] = side*(0 if j <= 0 else 5 if j < 1000 else -5)
                # Pre-limit signal is local to the IRQ. Reconstruct it from the
                # measured previous safe state and the existing ±0.01 ramp step.
                pre = safe + min(.01, max(-.01, cmd[1]-safe))
                api.frame(k, side*(109999 if j < hit else 110000), cmd, cfg, out)
                api.observe(state)
                x, safe, armed, blocked, direction = state
                speed, f = out[53] == 0, out[65]
                if j < 0:
                    continue
                assert speed == (j%10 == 0)
                if speed:
                    starts += int(not active and f != 0)
                    active = f != 0
                if j == 990:
                    assert f == side*.1 and starts == 1
                if j == hit:
                    assert safe == 0 and pre*side > 0 and x == side*110
                else:
                    assert abs(safe-pre) < 1e-12
                if j == 1000:
                    assert direction == -side and armed == expected and f == 0
                if j >= 1000:
                    if f:
                        assert -side*safe > .5 and -side*f > 0
                        if first is None:
                            first = j
                    if speed and -side*safe <= .5:
                        assert not f
                    peak = max(peak, -side*f)
                if j in (990, 998, 999, 1000, 1001, 1002, 1010, 1040, 1050, 1060, 1240, 1250, 1510, 2000):
                    rows.append([model, side, hit, j, int(speed), x, cmd[1], pre, safe, out[60],
                                 int(direction), int(blocked), int(armed), f, starts, starts-1])
            assert starts == 1+expected and peak == .1*expected and safe == -side*5
            print("PASS", model, side, hit, "first", first, "reverse peak", -side*peak, "starts", starts-1)
with (work/"reversal.csv").open("w", newline="") as stream:
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(("model side hit frame speed_tick x_mm target pre_limit_r r_safe r_speed "
                     "speed_direction blocked armed F total_starts reverse_starts").split())
    writer.writerows(rows)
