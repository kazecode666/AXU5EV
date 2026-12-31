"""PR120 §9.1. Observe both unmodified ERTs at every 100 us IRQ."""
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
subprocess.run(["git", "archive", "-o", str(work/"before.zip"), "0911a42", str(GEN)], cwd=ROOT, check=True)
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
#ifdef CURRENT
    a[4] = D.blocked;
#else
    a[4] = -1;
#endif
}
''')
rows = []
for version, path in (("1.181", work/GEN), ("1.183", ROOT/GEN)):
    current = version == "1.183"
    lib = work/(version+".dll")
    subprocess.run([args.cc, "-O2", "-ffp-contract=off", "-fno-fast-math", "-DONLINE", "-shared",
                    *(["-DCURRENT"] if current else []), "-I"+str(path), "-I"+str(HERE.parent),
                    str(probe), *map(str, sorted(path.glob("*.c"))), "-o", str(lib), "-lm"], check=True)
    api = c.CDLL(str(lib))
    for direction in (1, -1):
        for hold in (5, 10, 0):
            out, cmd, obs = (c.c_double*69)(), (c.c_double*20)(), (c.c_double*5)()
            cfg = (c.c_double*6)(.03, .15, .6, 1, .10, 5)
            api.begin()
            cmd[6] = cmd[7] = 1
            starts, active, peak = 0, False, 0
            for k in range(3050):
                j = k - 999  # j=0,10,20,... are speed calculations
                cmd[1] = direction*(5 if 0 < j < 1000 else -5 if j >= 1100 else 0)
                raw = direction * (110000 if 12 <= j < 12+hold else 109999)
                api.frame(k, raw, cmd, cfg, out)
                api.observe(obs)
                x, safe, armed, age, blocked = obs
                speed = out[53] == 0
                f = out[65]
                if j < 0:
                    continue
                assert speed == (j % 10 == 0)
                if speed:
                    starts += int(not active and f != 0)
                    active = f != 0
                if j < 1000:
                    peak = max(peak, abs(f))
                if j in (0, 10, 11, 12, 16, 17, 19, 20, 21, 22, 30, 50, 60, 70, 250, 990, 1090, 1200, 1480, 1580, 1990):
                    rows.append([version, direction, hold, j, int(speed), x, cmd[1], round(safe, 7),
                                 round(out[60], 7), int(armed), int(age), int(blocked), f, starts])
                if j == 10:
                    assert armed and not age and not f
                if hold and 12 <= j < 12+hold:
                    assert abs(x) == 110 and safe == 0
                    if hold == 5:
                        assert not speed
                if current and hold == 5 and j == 19:
                    assert blocked and armed and 0 < direction*safe < .5
                if current and hold and j == 20:
                    assert not armed and not blocked
                if j == 990:
                    assert direction*safe > .5
                    expected = 0 if hold and (current or hold == 10) else 1
                    assert starts == expected and peak == expected*.1, rows[-1]
                if j == 1090:
                    assert not f and not armed
            assert starts == expected+1 and f == -direction*.1, rows[-1]
            print("PASS", version, direction, hold, "peak", peak, "starts before/after new target", expected, starts)
with (work/"soft.csv").open("w", newline="") as stream:
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow("model direction held_frames frame speed_tick x_mm target r_safe r_speed armed age blocked F starts".split())
    writer.writerows(rows)
