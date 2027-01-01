"""Run the R3 design. Use --prototype with the local MATLAB Coder export."""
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
args.add_argument("--r2",action="store_true")
args.add_argument("--intermediate",action="store_true",help="reproduce app25 #4648 before the final bound")
opts=args.parse_args()
out=opts.out.resolve()
out.mkdir(exist_ok=True,parents=True)
gen=opts.prototype or Path("generated/experiment", "e4_05" if opts.r2 else "e4_06" if opts.intermediate else "e4_07","r5")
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
assert len(cases)==2672
cases=[(*c[:-1],0,c[-1]) for c in cases]
baseline=list(csv.DictReader((here.parent/"r2/results.csv").open()))
for seed,init in zip((1,19,34,39,59),(0,90,165,180,270)):
    c=cases[seed-1]
    assert c[1]==init
    unshifted=math.remainder(math.degrees(float(baseline[seed-1]["bias"]))-init,360)
    shifts=[*range(360),*(round(target+offset-unshifted,7)
                          for target in (-90,-30,30,90,100,135,180)
                          for offset in (-.1,-.01,0,.01,.1))]
    for shift in shifts:
        cases.append((len(cases)+1,*c[1:-2],shift,"shift"+str(seed)))
# Hold out the extra 40-degree counterexample, then test both sides
# outside the allowed cone for every normal initial angle and load.
cases.append((4648,*cases[8][1:-2],33,"extra9"))
for c,ref in zip(cases[:228],baseline[:228],strict=True):
    bias=math.degrees(float(ref["bias"]))+12*c[8]-c[1]
    for target in (-30.01,30.01):
        cases.append((len(cases)+1,*c[1:-2],round(math.remainder(target-bias,360),7),"outer"))
if opts.one: cases=[cases[opts.one-1]]
payload="".join(" ".join(map(str,c[:-1]))+"\n" for c in cases)
with (out/"trace.csv").open("w") as trace:
    lines=subprocess.run([exe,str(opts.trace or -1)],text=True,input=payload,
                         stdout=subprocess.PIPE,stderr=trace,check=True).stdout.splitlines()
head=("id ok reason candidate truth err cos offset span path vmax imax exit_v exit_x coast frames "
      "wrap trip sat forward back last_x last_v Ra Rna Rb Rnb Rq pa pna pb pnb pq origin low high "
      "prev last50 peak50 initial bias error theta check latch path_um first latch_error").split()
with (out/"results.csv").open("w",newline="") as file:
    w=csv.writer(file,lineterminator="\n")
    w.writerow(["profile","angle","fault","sign","shift",*head])
    for c,row in zip(cases,lines,strict=True):
        assert len(row.split(","))==len(head) and int(row.split(",")[0])==c[0]
        w.writerow([c[-1],c[1],c[-4],c[-3],c[-2],*row.split(",")])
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
    if opts.intermediate and opts.one==4648:
        assert rows[0]["ok"]=="1" and float(rows[0]["err"])>30
    print(rows[0]); raise SystemExit()
from collections import Counter

def classify(x):
    accepted=x["ok"]=="1"
    if x["candidate"]=="0":
        assert not accepted
        return "NC"
    if x["truth"]=="-1":
        assert not accepted
        return "unknown"
    return ("FP","TP")[int(x["truth"])] if accepted else ("TN","FN")[int(x["truth"])]

assert len(rows)==5104
groups=[("normal",rows[:228]),("stress",rows[228:836])]+[
    ("fault"+str(i),[x for x in rows[836:2672] if int(x["fault"])==i]) for i in range(18)]+[
    (key,list(g)) for key,g in groupby(rows[2672:],lambda x:x["profile"])]
assert Counter(x["id"] for _,part in groups for x in part)==Counter(map(str,range(1,len(rows)+1)))
print("group N candidate NC unknown scored TP FP TN FN reverse accepted/N")
for key,part in groups:
    score=Counter(map(classify,part))
    passed=[x for x in part if x["ok"]=="1"]
    err=sorted(abs(float(x["err"])) for x in passed)
    counts=[score[k] for k in ("TP","FP","TN","FN")]
    assert sum(counts)+score["NC"]+score["unknown"]==len(part)
    print(key,len(part),len(part)-score["NC"],score["NC"],score["unknown"],sum(counts),
          *counts,sum(float(x["cos"])<0 for x in passed),f"{len(passed)}/{len(part)}")
    if passed:
        print("abs_deg_p50_p95_max",statistics.median(err),err[math.ceil(.95*len(err))-1],max(err),
              "min_cos",min(float(x["cos"]) for x in passed),"offset_span_path_vmax_imax_exit_coast",
              *[max(abs(float(x[k])) for x in passed) for k in
                ("offset","span","path","vmax","imax","exit_v","coast")])
if opts.r2:
    assert all(rows[i-1]["ok"]=="1" and float(rows[i-1]["cos"])<0 for i in (3553,3558))
    print("RED: R2 accepts both reverse projections")
    raise SystemExit()
assert all(classify(x)=="TP" and x["trip"]=="0" for x in rows if x["ok"]=="1")
assert all(rows[i-1]["ok"]=="0" for i in (3553,3558,861,4648))
assert all(x["ok"]=="0" for x in rows[228:836]+rows[4647:])
assert all(abs(abs(float(x["latch_error"]))-30.01)<1e-5 for x in rows[4648:])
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
