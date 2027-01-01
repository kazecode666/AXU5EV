from pathlib import Path
import csv, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

exe = Path(sys.argv[1]).resolve()
rows = """95001 38 5 .16 55 0 0 0 0 0 4 1 0
95002 322 5 .16 55 0 0 0 0 0 6 1 0
95003 359 6 .08 55 .75 1 0 0 0 0 1 -29
95004 93.1 2.1 .12 55 1 .5 0 0 0 0 1 0
95005 0 2.1 .10 55 1 .5 0 0 0 0 1 0
95006 0 5 .10 55 0 0 0 0 0 11 1 0
95007 0 5 .10 55 0 1.5 0 0 0 0 1 0""".splitlines()
if "--grid" in sys.argv:
    rows += [f"{100000+i} {i/10} 2.1 .12 55 1 .5 0 0 0 0 1 0" for i in range(3600)]
    rows += [f"{110000+2*i+j} {i} 5 .16 55 0 0 0 0 0 {f} 1 0"
             for i in range(360) for j,f in enumerate((4,6))]

def run(batch):
    p = subprocess.run([exe], input="\n".join(batch)+"\n", text=True,
                       stdout=subprocess.PIPE, check=True)
    return list(csv.reader(p.stdout.splitlines()))

with ThreadPoolExecutor(4) as pool:
    out = [r for block in pool.map(run,[rows[i:i+60] for i in range(0,len(rows),60)]) for r in block]
with Path(sys.argv[2]).open("x", newline="") as f:
    for line,r in zip(rows,out,strict=True):
        assert len(r)==55 and r[0]==line.split()[0]
        csv.writer(f).writerow([line,*r])
print("id ok reason truth err direction R1 R2 gap peak50 vmax tick")
for r in out[:7]:
    print(r[0],r[1],r[2],r[4],r[5],r[50],r[43],r[27],float(r[32])-float(r[46]),r[38],r[10],r[54])
over = [r for r in out[7:3607] if float(r[10])>35]
bad = [r[0] for r in out if r[1]=="1" and r[4]!="1"]
print("grid over/accepted",len(over),sum(int(r[1]) for r in over))
print("mirror ids",[r[0] for r in out[3607:] if r[1]=="1"])
print("bad",bad,"coast",out[5][14],out[6][14])
sys.exit(int(bool(bad) or any(float(r[10])>35 for r in out) or out[5][14]!=out[6][14]))
