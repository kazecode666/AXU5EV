"""Compare formal runs by id, generate decision ledger, margins and key time series."""
import csv
from collections import Counter
from pathlib import Path
import math
import subprocess
import sys

from freeze import cases
from score import label

red, proto, green, dest = map(Path,sys.argv[1:])
dest.mkdir(parents=True)
def read(folder):
    return {int(x['id']): x for x in csv.DictReader((folder/'results.csv').open())}

before, test, after = map(read,(red,proto,green))
assert len(after)==len(test)==22252 and len(before)==21600
assert before.keys() <= after.keys() == test.keys()
def write(name,fields,rows):
    with (dest/name).open("w",newline="") as fp:
        w=csv.DictWriter(fp,fieldnames=fields,lineterminator="\n",extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
for i,x in after.items():
    assert all(x[k]==test[i][k] for k in x if k not in ("wrap","forward","back","last_x","last_v")),i
    if i in before:
        assert all(x[k]==before[i][k] for k in ("id","angle","fault","sign","shift","profile"))
    x["score"]=label(x)
    if i in before:
        y=before[i]
        x.update(previous=label(y),process0=y["process"],peak0=y["peak"],tick0=y["peak_n"],
                 reason0=y["reason"],err0=y["err"],direction0=y["direction"])
    if x["reason"] in ("0","9"):
        a,b,c,d,p,q=map(float,(x[k] for k in ("Ra","Rna","Rb","Rnb","check","Rq")))
        A=math.hypot(a-b,c-d)*.5
        common=(a+b+c+d)/4
        gap=float(x["pq"])-float(x["first"])
        def margin(u,v):
            tr=4*(v-u)
            return A/math.sqrt(6)-math.hypot(u-common-tr-A*4/3,tr)
        x.update(gap=gap,A=round(A,7),common=common,margin=round(margin(p,q),7))
        x["flips"]=" ".join(tag for tag,dx,dy in
            (("x+",1/21,0),("x-",-1/21,0),("y+",0,1/21),("y-",0,-1/21))
            if (margin(p+dx,q+dy)>=0 and gap>=100 and min(p+dx,q+dy)>=40)!=(x["ok"]=="1"))
fields=("id profile angle fault sign shift previous reason0 err0 direction0 process0 peak0 tick0 "
        "ok reason frames candidate score err latch_error actual_deg phi_deg cos direction unit "
        "Ra Rna Rb Rnb check Rq gap A common margin flips process offset fit_span path peak peak_n "
        "peak50 imax revoke_x revoke_v exit_x exit_v upper brake_N bound after700 stop settle "
        "forward back sat trip").split()
write("score.csv",fields,after.values())
keys=[1,34,533,572,861,925,929,2043,3553,3558,4648,4843,4926,12586,*range(90001,90007),
      *range(95001,95008),100000,100746,100931,110076,110256,110465,110645,120203,125280,132000]
write("cases.csv",fields,(after[i] for i in keys))
write("before.csv",list(before[1]),(before[i] for i in keys if i in before))
for d,name in ((red,"baseline_groups"),(green,"groups")):
    (dest/(name+".csv")).write_bytes((d/"groups.csv").read_bytes())
for name,table in (("R4",before),("R5",after)):
    for lo,hi in ((1,5104),(1,15904),(1,94174),(1,200000)):
        rows=[x for i,x in table.items() if lo<=i<=hi]
        print(name,lo,hi,len(rows),Counter(map(label,rows)),Counter(x['process'] for x in rows))
for name,part in (
    ("normal",[x for i,x in after.items() if i<=228 or 5104<i<=15904 or 92000<=i<92024]),
    ("mirror",[x for i,x in after.items() if x['fault'] in ('4','6')]),
    ("outside",[x for i,x in after.items() if x['fault']=='0' and abs(float(x["latch_error"]))>30.006])):
    active=[x for x in part if x.get("gap",0)>=100]
    closest=min(active,key=lambda x:abs(x["margin"]))
    print(name,len(part),len(active),"residual closest",closest["id"],closest["margin"],
          "one-count flips",sum(bool(x["flips"]) for x in active),
          "min gap",min(x["gap"] for x in active))
for key in ("peak","offset","path","fit_span","peak50","upper","bound","stop"):
    x=max((x for x in after.values() if math.isfinite(float(x[key]))),key=lambda x:abs(float(x[key])))
    print(key,x["id"],x[key])

# Store every active/moving tick once by lossless run-length encoding identical rows.
index={c[0]:" ".join(map(str,c[:-1]))+"\n" for c in cases}
with (dest/"frames.csv").open("w",newline="") as fp:
    w=csv.writer(fp,lineterminator="\n")
    w.writerow("version id start end raw x_mm v_mm_s d q bias angle alpha beta force reason".split())
    for name,folder,table in (("R4",red,before),("R5",green,after)):
        for i in (95001,95002,95003,95004,95005,95006,95007,100000,100746,100931,120203):
            a=subprocess.run([folder/"plant.exe",str(i)],text=True,input=index[i],capture_output=True,check=True)
            signal=csv.reader(a.stderr.splitlines())
            next(signal)
            start=0
            last=None
            for tick,*values in signal:
                tick=int(tick)
                if tick>42000:break
                if values!=last:
                    if last:w.writerow((name,i,start,tick-1,*last))
                    last,start=values,tick
            w.writerow((name,i,start,min(tick,42000),*last))
            assert min(tick,42000)==int(table[i]["frames"])
print("PASS")
