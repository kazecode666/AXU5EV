"""PR120 §10.1. Observe both unmodified ERTs at every 100 us IRQ."""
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
subprocess.run(["git", "archive", "-o", str(work/"before.zip"), "7ad70da", str(GEN)], cwd=ROOT, check=True)
with ZipFile(work/"before.zip") as z:
    z.extractall(work)

# Use the real IRQ adapter. Expose held states, not a second implementation.
probe = work/"probe.c"
probe.write_text('''#include "entry.c"
void observe(double *a) {
    a[0] = Y.position_mm;
    a[1] = D.v_ref_set_lim_z_DSTATE;
    a[2] = D.armed;
    a[3] = D.age;
    a[4] = D.blocked;
}
''')
rows = []
for version, path in (("1.183", work/GEN), ("1.184", ROOT/GEN)):
    current = version == "1.184"
    lib = work/(version+".dll")
    subprocess.run([args.cc, "-O2", "-ffp-contract=off", "-fno-fast-math", "-DONLINE", "-shared",
                    "-I"+str(path), "-I"+str(HERE.parent),
                    str(probe), *map(str, sorted(path.glob("*.c"))), "-o", str(lib), "-lm"], check=True)
    api = c.CDLL(str(lib))
    for direction in (1, -1):
        for case, first, hold in (("early", 2, 5), ("late", 12, 5), ("1ms", 12, 10),
                                  ("repeat", 2, 5), ("reverse", 2, 5), ("normal", 0, 0)):
            out, cmd, obs = (c.c_double*69)(), (c.c_double*20)(), (c.c_double*5)()
            cfg = (c.c_double*6)(.03, .15, .6, 1, .10, 5)
            api.begin()
            cmd[6] = cmd[7] = 1
            starts, active, peak = 0, False, 0
            # An actual reversal at tick 10 must survive the old outward block.
            reverse = case == "reverse"
            expected = int(reverse or not hold or (not current and first == 2))
            for k in range(3050):
                j = k - 999  # j=0,10,20,... are speed calculations
                target = 5 if 0 < j < 1000 else -5 if j >= 1100 else 0
                if reverse and j >= 10:
                    target = -5
                if case == "repeat" and 550 <= j < 650:
                    target = 4
                cmd[1] = direction * target
                limited = first <= j < first+hold
                api.frame(k, direction * (110000 if limited else 109999), cmd, cfg, out)
                api.observe(obs)
                x, safe, armed, age, blocked = obs
                speed, f = out[53] == 0, out[65]
                if j < 0:
                    continue
                assert speed == (j % 10 == 0)
                if speed:
                    starts += int(not active and f != 0)
                    active = f != 0
                if j < 1000:
                    peak = max(peak, abs(f))
                    if not expected:
                        assert f == starts == 0, (case, j, f, starts)
                if j in (0, 1, 2, 6, 7, 9, 10, 12, 16, 17, 19, 20, 21, 22, 30, 60, 70, 250, 260,
                         520, 550, 650, 990, 1090, 1100, 1580, 1990):
                    rows.append([version, case, direction, j, int(speed), x, cmd[1], round(safe, 7),
                                 round(out[60], 7), int(blocked), int(armed), f, starts])
                if limited:
                    assert abs(x) == 110 and safe == 0
                    if hold == 5:
                        assert not speed
                if hold == 5 and j == first+7:
                    assert blocked == (direction if current else 1)
                if j == 10:
                    assert not blocked and bool(armed) == (first != 2 or bool(expected))
                if hold and j == 20 and not reverse:
                    assert bool(armed) == bool(expected) and not blocked
                if j == 60 and first == 2 and not reverse:
                    assert abs(f - direction*.005*expected) < 1e-15, (case, j, f, expected)
                if j in (260 if reverse else 250, 990):
                    assert f == (-1 if reverse else 1)*direction*.1*expected, rows[-1]
                    assert starts == expected and peak == expected*.1
                if j == 990:
                    assert safe == cmd[1] == (-5 if reverse else 5)*direction
                if j == 1090 and not reverse:
                    assert not f and not armed
            assert starts == expected+int(not reverse) and f == -direction*.1, rows[-1]
            print("PASS", version, direction, case, "peak", peak, "starts at 990 / final", expected, starts)
with (work/"soft.csv").open("w", newline="") as stream:
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow("model case direction frame speed_tick x_mm target r_safe r_speed blocked armed F starts".split())
    writer.writerows(rows)
