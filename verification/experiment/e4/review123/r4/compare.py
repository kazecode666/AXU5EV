"""Summarize two real ERT runs, compare the prototype, retain critical frames."""
import csv
import math
from collections import Counter
from pathlib import Path
import subprocess
import sys

red, proto, green, dest = map(Path, sys.argv[1:])
dest.mkdir(parents=True)

def read(folder):
    with (folder/"results.csv").open() as src:
        return list(csv.DictReader(src))

def verdict(r):
    if r['candidate']=='0':
        return 'NC'
    if r['truth']=='-1':
        return 'unknown'
    return (('TN','FN'),('FP','TP'))[int(r['ok'])][int(r['truth'])]

def response(r):
    amp=math.hypot(float(r["Ra"])-float(r["Rna"]),float(r["Rb"])-float(r["Rnb"]))/2
    if int(r["frames"])<40231:
        return amp, "", "", "", "", ""
    a,b=float(r['check']),float(r['Rq'])
    return amp,a,b,float(r["pq"])-float(r["first"]),a-4*(b-a)-amp,min(a,amp)-8*abs(b-a)

def group(r):
    i=int(r['id'])
    return ("normal" if i<=228 else "stress" if i<=836 else "fault"+r['fault'] if i<=2672 else
            r['profile'] if r['profile']!='appendix' else 'case'+r["id"])

a,b,c=map(read,(red,proto,green))
assert len(a)==16066 and len(b)==len(c)==16697
keys="profile angle fault sign shift id".split()
for x,y in zip(a,c[:len(a)],strict=True):
    assert all(x[k]==y[k] for k in keys), x
for x,y in zip(b,c,strict=True):
    assert all(x[k]==y[k] for k in keys+"ok reason candidate truth bias first check Rq frames err exit_x direction unit peak_n".split()), (x,y)

with (dest/"score.csv").open("w",newline="") as output:
    w=csv.writer(output,lineterminator="\n")
    fields="err cos direction unit old truth unit_ref".split()
    w.writerow(["id","R3","R4","reason",*["R3_"+k for k in fields],*fields])
    for j,row in enumerate(c):
        old=a[j] if j<len(a) else {}
        w.writerow([row["id"],verdict(old) if old else "",verdict(row),row["reason"],
                    *[old.get(k,"") for k in fields],*[row[k] for k in fields]])

selected={34,3553,3558,861,4648,925,929,*range(90001,90007)}
missed={int(x["id"]) for x in a[5104:15904] if x["ok"]=="0"}
assert len(missed)==16
with (dest/"cases.csv").open("w",newline="") as output:
    w=csv.writer(output,lineterminator="\n")
    w.writerow(["model",*a[0],"A","R1","R2","gap","long_margin","transverse_x8_margin"])
    for label,rows in (("R3",a),("R4",c)):
        for row in rows:
            if int(row["id"]) in selected|missed:
                values=response(row)
                w.writerow([label,*row.values(),*values[:4],*(values[4:] if label=="R4" else ("",""))])

with (dest/"groups.csv").open("w",newline="") as output:
    w=csv.writer(output,lineterminator="\n")
    w.writerow("model group N candidate NC unknown scored TP FP TN FN reverse accepted oldTP oldFP unitBelow30".split())
    for label,rows in (("R3",a),("R4",c)):
        groups={}
        for x in rows:
            groups.setdefault(group(x),[]).append(x)
        for key,part in [('original',rows[:5104]),*groups.items()]:
            scores=Counter(map(verdict,part))
            passed=[x for x in part if x["ok"]=="1"]
            counts=[scores[k] for k in ("TP","FP","TN","FN")]
            assert sum(counts)+scores['NC']+scores['unknown']==len(part)
            w.writerow([label,key,len(part),len(part)-scores["NC"],scores["NC"],scores["unknown"],
                        sum(counts),*counts,sum(float(x['direction'])<0 for x in passed),len(passed),
                        sum(x["old"]=="1" for x in passed),sum(x["old"]=="0" for x in passed),
                        sum(x["unit_ref"]=="0" for x in passed)])

normal=c[5104:15904]
for k in ("vmax","path","span","offset","coast","exit_v","imax","peak50","err"):
    r=max(normal,key=lambda x:abs(float(x[k])))
    print("worst",k,r["id"],r["angle"],r[k])
for j in [1,2,3,4,5]:
    r=min(normal,key=lambda x:response(x)[j])
    print("minimum",j,r["id"],r["angle"],response(r))
# Margin in endpoint counts for y alone, holding x and A fixed.
def margin(r):
    amp,x,y,g,along,side=response(r)
    return min(along/4,side/8)

for label,part in (("mirror",[x for x in c if x["fault"] in ("4","6")]),
                   ("outside",c[-631:-175]),("original-angle",c[2672:5104])):
    eligible=[x for x in part if x["truth"]=="0" and int(x["frames"])>=40311 and
              float(x["check"])>=40 and float(x["Rq"])>=40 and response(x)[3]>=100]
    worst=max(eligible,key=margin)
    print("closest",label,len(eligible),worst["id"],margin(worst),response(worst))
print("independent direction and prototype check PASS",len(c))
with (dest/"frames.csv").open("w",newline="") as output:
    w=csv.writer(output,lineterminator="\n")
    args=Path(__file__).with_name("r4_cases.py").read_text().split('"""')[1].splitlines()[3:9]
    for label,folder,rows in (("R3",red,a),("R4",green,c)):
        for arg in args:
            sid=arg.split()[0]
            row=next(x for x in rows if x["id"]==sid)
            res=subprocess.run([folder/"plant.exe",sid],input=arg+"\n",capture_output=True,text=True,check=True)
            trace=csv.DictReader(res.stderr.splitlines())
            if sid=="90001" and label=="R3":
                w.writerow(["model","id",*trace.fieldnames])
            points=[int(row["peak_n"]),16550,16600,16620,16650,17500,30000,30051,30231,30311,
                    40051,40231,40311,42000]
            for frame in trace:
                n=int(frame['n'])
                if any(abs(n-p)<=1 for p in points):
                    w.writerow([label,sid,*frame.values()])
                if n>42001:
                    break
