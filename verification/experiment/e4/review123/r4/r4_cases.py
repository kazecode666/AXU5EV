import csv, subprocess, sys
from pathlib import Path

exe = Path(".runtime/r4red/plant.exe").resolve()
def replay(lines):
    data = subprocess.run([exe], input=lines, text=True, check=True,
                          stdout=subprocess.PIPE).stdout.splitlines()
    rows = list(csv.reader(data))
    assert len(rows) == len(lines.splitlines())
    assert all(len(r) == 48 and r[0] == s.split()[0]
               for r, s in zip(rows, lines.splitlines()))
    return rows

cases = """34 165 5 .10 55 0 0 0 0 0 0 1 0
3553 165 5 .10 55 0 0 0 0 0 0 1 90
3558 165 5 .10 55 0 0 0 0 0 0 1 95
90001 110 8 .15 70 -1 0 0 0 0 4 1 0
90002 54 5 .19 70 1 0 0 0 0 6 1 0
90003 49 8 .06 55 .5 0 0 0 0 0 1 30
90004 11.9 5 .1 55 0 0 0 0 0 0 1 0
90005 284 8 .1 70 -.25 .15 -1 .001 0 0 1 0
90006 0 2.1 .12 55 1 .5 0 0 0 0 1 0
925 0 5 .10 55 0 0 0 0 0 12 1 0
929 180 5 .10 55 0 0 0 0 0 12 1 0
"""
print("id ok reason truth err cos vmax peak50")
for r in replay(cases):
    print(r[0], r[1], r[2], r[4], r[5], r[6], r[10], r[38])
if "--grid" in sys.argv:
    for name, p in (("normal", "5 .1 55 0 0 0 0"),
                    ("light", "3.8 .05 45 .25 .15 1 -.001"),
                    ("heavy", "8 .1 70 -.25 .15 -1 .001")):
        group = replay("".join(f"{i+1} {i/10} {p} 0 0 1 0\n" for i in range(3600)))
        print(name, "reject_deg", [(int(r[0])-1)/10 for r in group if r[1]=="0"],
              "bad_accept", sum(r[1]=="1" and r[4]!="1" for r in group))
