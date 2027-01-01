"""Compare the actual Coder, R2 and R3 ERT runs. Generate small review tables."""
import csv
from itertools import groupby
import math
from pathlib import Path
import statistics
import subprocess
import sys

here = Path(__file__).resolve().parent
red, prototype, green, out = map(Path, sys.argv[1:])
out.mkdir(parents=True)

def read(folder):
    with (folder / "results.csv").open() as f:
        return list(csv.DictReader(f))

def verdict(x):
    if x["candidate"]=="0":
        return "NC"
    if x["truth"]=="-1":
        return "unknown"
    return (("TN","FN"),("FP","TP"))[int(x["ok"])][int(x["truth"])]

a, b, c = map(read, (red, prototype, green))
assert len(c)==5104
with (out/"comparison.csv").open("w",newline="") as f:
    w=csv.writer(f,lineterminator="\n")
    w.writerow("id R2 verdict candidate ok truth reason frame".split())
    for old, initial, final in zip(a,b,c,strict=True):
        assert all(old[k]==final[k] for k in ("id","angle","shift","profile","sign","fault"))
        assert all(initial[k]==final[k] for k in
                   "id ok reason candidate truth bias first check Rq frames err exit_x".split()), final
        w.writerow([final["id"],verdict(old),verdict(final),*[final[k] for k in
                    "candidate ok truth reason frames".split()]])
for name,rows in (("R2",a),("R3",c)):
    for label,part in (("normal",rows[:228]),("stress",rows[228:836]),("extra",rows[836:2672]),
                       ("new",rows[2672:]),("all",rows)):
        accepted=[x for x in part if x["ok"]=="1"]
        print(name,label,"N",len(part),"NC unknown TP FP TN FN",
              *[sum(verdict(x)==key for x in part) for key in ("NC","unknown","TP","FP","TN","FN")],
              "reverse",sum(float(x["cos"])<0 for x in accepted))
        if accepted:
            v=sorted(abs(float(x["err"])) for x in accepted)
            print("abs deg p50/p95/max",statistics.median(v),v[math.ceil(.95*len(v))-1],v[-1],
                  "min cos",min(float(x["cos"]) for x in accepted))
assert all(verdict(x)=="TP" for x in c if x["ok"]=="1")
# Keep the final samples of each window, plus all changes of raw count,
# d/q, bias and release verdict, up to and including the first DONE.
with (out/"edges.csv").open("w",newline="") as f:
    w=csv.writer(f,lineterminator="\n")
    w.writerow("id n_first n_last raw d q bias reason".split())
    for idx in (93,861,3553,3558,3835,4277,4648):
        folder=out/str(idx)
        subprocess.run([sys.executable,here/"run.py",folder,"--one",str(idx),"--trace",str(idx)],
                       check=True,stdout=subprocess.DEVNULL)
        assert read(folder)==[c[idx-1]]
        with (folder/"trace.csv").open() as trace:
            stream=(x for x in csv.DictReader(trace) if int(x["n"])<=42000)
            for data,group in groupby(stream,lambda row: tuple(row[k] for k in ("raw","d","q","bias","reason"))):
                block=list(group)
                w.writerow([idx,block[0]["n"],block[-1]["n"],*data])
print("PASS 5104 paired cases, seven traces")
