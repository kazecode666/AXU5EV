"""Run the R5 design. Use --prototype with the local MATLAB Coder export."""
import argparse
import csv
import math
from pathlib import Path
from itertools import groupby
import subprocess
here=Path(__file__).resolve().parent
args=argparse.ArgumentParser()
args.add_argument("out",type=Path)
args.add_argument("--prototype",type=Path)
args.add_argument("--trace",type=int)
args.add_argument("--one",type=int)
args.add_argument("--screen",action="store_true",help="write pre-holdout inputs and stop")
args.add_argument("--baseline",action="store_true")
args.add_argument("--jobs",type=int,default=10)
opts=args.parse_args()
out=opts.out.resolve()
out.mkdir(exist_ok=True,parents=True)
gen=opts.prototype or Path("generated/experiment","e4_08" if opts.baseline else "e4_09","r5")
exe=out/"plant.exe"
sources=[] if opts.prototype else ["-DSIL","-DONLINE",here/"../../review120/entry.c"]
subprocess.run(["gcc","-std=c11","-Wall","-Wextra","-O2","-fno-fast-math","-ffp-contract=off",
                "-I"+str(gen),here/"plant.c",*sources,*sorted(gen.glob("*.c")),"-lm","-o",exe],check=True)
from freeze import cases
from score import audit,process
cases=cases.copy()
if opts.screen:
    (out/"training").write_text("".join(" ".join(map(str,c[:-1]))+"\n" for c in cases
         if c[0]<91000 or 95000<c[0]<120000))
    raise SystemExit()
if not opts.baseline:
    raw="".join(" ".join(map(str,c[:-1]))+"\n" for c in cases[:228])
    refs=subprocess.run([exe],text=True,input=raw,capture_output=True,check=True).stdout.splitlines()
    assert len(refs)==228
    for seed,line in enumerate(refs,1):
        ref=float(line.split(",")[47])
        assert math.isfinite(ref)
        c=cases[seed-1]
        for target in (-30.01,30.01):
            cases.append((130000+2*(seed-1)+(target>0),*c[1:-2],round(target-ref,7),"newOuter"))
    for j,seed in enumerate((1,19,34,39,59)):
        ref=float(refs[seed-1].split(",")[47])
        c=cases[seed-1]
        for k,target in enumerate((-90,-30,30,90,100,135,180)):
            for t,dx in enumerate((-.1,-.01,0,.01,.1)):
                cases.append((131000+35*j+5*k+t,*c[1:-2],round(target+dx-ref,7),"newEdge"))
    c=next(c for c in cases if c[0]==95003)
    line=subprocess.run([exe],text=True,input=" ".join(map(str,c[:-1]))+"\n",
                        capture_output=True,check=True).stdout
    ref=float(line.split(",")[47])-c[-2]
    for k,target in enumerate([-32.0185920912]+[a+b for a in (-90,-30,30,90) for b in (-.1,-.01,0,.01,.1)]):
        cases.append((132000+k,*c[1:-2],round(target-ref,9),"reviewEdge"))
if opts.one: cases=[next(c for c in cases if c[0]==opts.one)]
from concurrent.futures import ThreadPoolExecutor
import os

def part(chunk):
    payload="".join(" ".join(map(str,c[:-1]))+"\n" for c in chunk)
    trace=opts.trace in {c[0] for c in chunk}
    with ((out/"trace.csv").open("w") if trace else open(os.devnull,"w")) as sink:
        return subprocess.run([exe,str(opts.trace or -1)],text=True,input=payload,
                              stdout=subprocess.PIPE,stderr=sink,check=True).stdout.splitlines()

with ThreadPoolExecutor(opts.jobs) as pool:
    lines=[row for block in pool.map(part,[cases[i:i+80] for i in range(0,len(cases),80)]) for row in block]
head=("id ok reason candidate truth err cos offset span path vmax imax exit_v exit_x coast frames "
      "wrap trip sat forward back last_x last_v Ra Rna Rb Rnb Rq pa pna pb pnb pq origin low high "
      "prev last50 peak50 initial bias error theta check latch path_um first latch_error actual_deg phi_deg direction unit old unit_ref peak_n "
      "fit_span revoke_x revoke_v bound after700 stop settle brake_N ripple peak upper").split()
with (out/"results.csv").open("w",newline="") as file:
    w=csv.writer(file,lineterminator="\n")
    w.writerow(["profile","angle","fault","sign","shift",*head,"process"])
    for c,row in zip(cases,lines,strict=True):
        assert len(row.split(","))==len(head) and int(row.split(",")[0])==c[0]
        w.writerow([c[-1],c[1],c[-4],c[-3],c[-2],*row.split(","),process(dict(zip(head,row.split(","))),c)])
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
audit(rows,cases,out,not opts.prototype,not opts.baseline)
