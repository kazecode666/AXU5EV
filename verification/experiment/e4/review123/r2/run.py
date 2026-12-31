"""Run the single R2 design. Use --prototype with the local MATLAB Coder export."""
import argparse
import ast
import csv
import math
from pathlib import Path
import statistics
from itertools import groupby
import subprocess
here=Path(__file__).resolve().parent
args=argparse.ArgumentParser()
args.add_argument("out",type=Path)
args.add_argument("--prototype",type=Path)
args.add_argument("--trace",type=int)
args.add_argument("--one",type=int)
opts=args.parse_args()
out=opts.out.resolve()
out.mkdir(exist_ok=True,parents=True)
gen=opts.prototype or Path("generated/experiment/e4_05/r5")
exe=out/"plant.exe"
sources=[] if opts.prototype else ["-DSIL","-DONLINE",here/"../../review120/entry.c"]
subprocess.run(["gcc","-std=c11","-Wall","-Wextra","-O2","-fno-fast-math","-ffp-contract=off",
                "-I"+str(gen),here/"plant.c",*sources,*sorted(gen.glob("*.c")),"-lm","-o",exe],check=True)
# Import the R1 grid without running any of the former controllers.
tree=ast.parse((here.parent/"sweep.py").read_text(encoding="utf8"))
profiles=ast.literal_eval(next(x.value for x in tree.body if isinstance(x,ast.Assign)
                              and getattr(x.targets[0],"id",None)=="profiles"))
angles=sorted([*range(0,360,5),179,179.9,180.1,181])
cases=[]
def add(name,angle,fault=0,sign=1):
    cases.append((len(cases)+1,angle,*profiles[name],int(name=="locked"),fault,sign,name))
for name in profiles:
    for angle in angles: add(name,angle)
for f in range(1,18):
    for angle in (0,45,90,135,180,225,270,315):
        for direction in ([1,-1] if f>=16 else [1]): add("normal",angle,f,direction)
for a in (0,90,180,270):
    for offset in (-.1,0,.1):add("normal",(a+offset)%360,0,-1)
for f in [4,6]:
    for name in profiles:
        for angle in angles: add(name,angle,f)
if opts.one: cases=[cases[opts.one-1]]
payload="".join(" ".join(map(str,c[:-1]))+"\n" for c in cases)
with (out/"trace.csv").open("w") as trace:
    lines=subprocess.run([exe,str(opts.trace or -1)],text=True,input=payload,
                         stdout=subprocess.PIPE,stderr=trace,check=True).stdout.splitlines()
head=("id ok reason candidate truth err cos offset span path vmax imax exit_v exit_x coast frames "
      "wrap trip sat forward back last_x last_v Ra Rna Rb Rnb Rq pa pna pb pnb pq origin low high "
      "prev last50 peak50 initial bias error theta check latch path_um").split()
with (out/"results.csv").open("w",newline="") as file:
    w=csv.writer(file,lineterminator="\n")
    w.writerow(["profile","angle","fault","sign",*head])
    for c,row in zip(cases,lines,strict=True):
        assert len(row.split(","))==len(head) and int(row.split(",")[0])==c[0]
        w.writerow([c[-1],c[1],c[-3],c[-2],*row.split(",")])
rows=list(csv.DictReader((out/"results.csv").open()))
if opts.trace is not None:
    with (out/"trace.csv").open() as source, (out/"alignment.csv").open("w",newline="") as target:
        reader=csv.reader(source)
        writer=csv.writer(target,lineterminator="\n")
        writer.writerow(["n_first","n_last",*next(reader)[1:]])
        for data,block in groupby((x for x in reader if int(x[0])<=42005),lambda x:x[1:]):
            first=last=next(block)
            for last in block: pass
            writer.writerow([first[0],last[0],*data])
if opts.one:
    print(rows[0]); raise SystemExit()
from collections import Counter
for key,part in [("normal",rows[:228]),("stress",rows[228:836])]+[
                 ("fault"+str(i),[x for x in rows[836:] if int(x["fault"])==i]) for i in range(18)]:
    passed=[x for x in part if x["ok"]=="1"]
    err=sorted(abs(float(x["err"])) for x in passed)
    print(key,dict(Counter(x["ok"]+x["truth"] for x in part)),dict(Counter(x["reason"] for x in part)),
          "reverse",sum(float(x["cos"])<0 for x in passed),
          "deg", [statistics.median(err),err[math.ceil(.95*len(err))-1],max(err)] if err else [],
          "peak",*[round(max(abs(float(x[k])) for x in part),4) for k in
                   ("offset","span","path","vmax","imax","exit_v")])

# The truth score comes from the object, never from the controller.
assert len(rows)==2672
assert all(x["truth"]=="1" and x["trip"]=="0" for x in rows if x["ok"]=="1")
assert all(x["ok"]=="1" and x["frames"]=="42000" for x in rows[:228])
assert all(x["ok"]=="0" for x in rows if x["fault"] in {"1","2","3","4","5","6","7","14","15"})
assert all(float(x["offset"])==float(x["span"])==0 for x in rows if x["profile"] in ("edge+","edge-"))
if not opts.prototype:
    assert all(float(x["forward"])>0>float(x["back"]) and x["sat"]=="0" for x in rows[:228])
    assert all(x["ok"]=="1" and float(x["forward"])*int(x["sign"])>0
               for x in rows if x["fault"]=="16")
    assert all(x["ok"]=="1" and abs(float(x["last_x"])-float(x["exit_x"]))<.1
               for x in rows if x["fault"]=="17")
print("PASS",len(rows),"cases")
