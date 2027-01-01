"""Separate process compliance up to withdrawal from independent takeover truth."""
import csv
import math
import sys
from collections import Counter
from pathlib import Path


def process(x,c):
    keys="peak peak_n peak50 imax offset fit_span path low high frames".split()
    if not all(math.isfinite(float(x[k])) for k in keys):
        return "missing"
    if abs(c[8])>=110 and int(x["frames"])==0 and float(x["offset"])==0:
        return "initial-stop"
    limits={"peak":35,"peak50":175,"imax":.50000001,"offset":3,"fit_span":2}
    hits=[k for k,v in limits.items() if float(x[k])>v]
    if max(abs(float(x[k])) for k in ("low","high"))>=110000:
        hits.append("travel")
    return "+".join(hits) or "OK"


def label(x):
    if x["candidate"]=="0":
        return "NC"
    if x["truth"]=="-1":
        return "unknown"
    return (("TN","FN"),("FP","TP"))[int(x["ok"])][int(x["truth"])]


def check(rows,cases):
    specs={str(c[0]):c for c in cases}
    failures=[]
    for k,n in (Counter(x["id"] for x in rows)-Counter(specs.keys())).items():
        failures.append((k,"duplicate/unexpected"))
    for k in specs.keys()-{x["id"] for x in rows}:
        failures.append((k,"missing"))
    for x in rows:
        k=x["id"]
        if k not in specs:continue
        status=process(x,specs[k])
        if status not in ("OK","initial-stop") or status!=x["process"]:
            failures.append((k,status))
        if x["ok"]=="1" and (label(x)!="TP" or x["trip"]!="0" or status!="OK"
                or not (abs(float(x["err"]))<=30 and float(x["direction"])>=math.cos(math.pi/6)
                        and abs(float(x["exit_v"]))<=1 and int(x["frames"])==42000)):
            failures.append((k,"takeover"))
        if x["ok"]=="0" and math.isfinite(float(x["brake_N"])):
            if not abs(float(x["stop"]))<=float(x["bound"])+1e-9:
                failures.append((k,"coast"))
    return failures


def audit(rows,cases,out,formal,new):
    errors=check(rows,cases)
    by={int(x["id"]):x for x in rows}
    def group(x):
        i=int(x["id"])
        if i<=228:return "normal"
        if i<=836:return "stress"
        if i<=2672:return "fault"+x["fault"]
        return x["profile"]
    with (out/"groups.csv").open("w",newline="") as fp:
        w=csv.writer(fp,lineterminator="\n")
        w.writerow("group N candidates NC unknown scored TP FP TN FN reverse accepted rate violations peak offset path max50 upper unknown_upper".split())
        for g in dict.fromkeys(map(group,rows)):
            part=[x for x in rows if group(x)==g]
            n=len(part)
            a=Counter(map(label,part))
            scores=[a[k] for k in ("TP","FP","TN","FN")]
            passed=[x for x in part if x["ok"]=="1"]
            bounds=[float(x["upper"]) for x in part if math.isfinite(float(x["upper"]))]
            w.writerow([g,n,n-a["NC"],a["NC"],a["unknown"],sum(scores),*scores,
                sum(float(x["direction"])<0 for x in passed),len(passed),len(passed)/n,
                sum(x["process"] not in ("OK","initial-stop") for x in part),
                *[max(float(x[k]) for x in part) for k in ("peak","offset","path","peak50")],
                max(bounds,default=""),n-len(bounds)])
    for i,x in by.items():
        normal=i<=228 or 5104<i<=15904 or 92000<=i<92024 or i in (90004,90005)
        if normal and (label(x)!="TP" or x["sat"]!="0" or
                       formal and not float(x["forward"])>0>float(x["back"])):
            errors.append((i,"availability"))
        reject=(228<i<=836 or 4648<=i<=5104 or i in (3553,3558,861,90001,90002,90003,95001,95002)
                or int(x["fault"]) in (1,2,3,4,5,6,7,14,15) or x["profile"]=="newOuter")
        if reject and x["ok"]!="0":errors.append((i,"required rejection"))
        if x["profile"] in ("edge+","edge-") and not float(x["offset"])==float(x["span"])==0:
            errors.append((i,"edge"))
        if formal and x["fault"]=="16" and not (x["ok"]=="1" and float(x["forward"])*int(x["sign"])>0):
            errors.append((i,"current"))
        if formal and x["fault"]=="17" and not (x["ok"]=="1" and abs(float(x["last_x"])-float(x["exit_x"]))<.1):
            errors.append((i,"position"))
    if new:
        extra=[x for x in rows if x["profile"]=="newOuter"]
        assert len(extra)==456 and all(abs(abs(float(x["latch_error"]))-30.01)<1e-5 for x in extra)
    assert len(rows)==(22252 if new else 21600)
    assert all(by[95006][k]==by[95007][k] for k in "frames ok peak path revoke_x revoke_v bound after700 stop upper".split())
    with (out/"errors.csv").open("w",newline="") as fp:
        csv.writer(fp,lineterminator="\n").writerows(errors)
    print(len(rows),Counter(e[1] for e in errors),errors[:12])
    if errors:raise SystemExit(1)
    print("PASS")


if __name__=="__main__":
    from freeze import cases
    errors=check(list(csv.DictReader(Path(sys.argv[1]).open())),[c for c in cases if c[0]==int(sys.argv[3])][:int(sys.argv[2])])
    print(errors)
    sys.exit(int(bool(errors)))
