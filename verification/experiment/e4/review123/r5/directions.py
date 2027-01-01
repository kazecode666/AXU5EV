"""Common plant comparison. Does not score the release or consume held-out combinations."""
from pathlib import Path
import csv
import math
import subprocess
import sys
import numpy as np
from freeze import cases

here = Path(__file__).resolve().parent
out = Path(sys.argv[1])
out.mkdir(parents=True)
exe=out/"compare.exe"
subprocess.run(["gcc","-O3","-ffp-contract=off",here.parent/"r4/compare.c","-o",exe],check=True)
# The reduced R4 simulator does not implement ring, soft stops or active perturbations.
inputs=[c for c in cases if (c[0]<91000 or 95000<c[0]<120000) and c[-4] in (0,4,6)
        and not c[9] and abs(c[8])<100 and c[3]>=.01]
raw="".join(" ".join(map(str,c[:-1]))+"\n" for c in inputs)
np.seterr(all="ignore")
with (out/"directions.csv").open("w",newline="") as fp:
    w=csv.writer(fp,lineterminator="\n")
    w.writerow("fit observe width centre d1 q1 d2 q2 angle normal basic_loss gap_min peak_normal min_ratio max_ratio mirror_eligible mirror_overlap mirror_min_margin mirror_overlap_pm1".split())
    for arg in ("110 220 180 260 .24 .35 .30 .35","95 205 160 210 0 .38 .31 .38",
                "95 205 160 210 -.26 .38 .26 .38","95 205 160 210 -.15 .38 -.31 .38",
                "95 205 160 210 .26 .38 .31 .38","95 205 160 210 -.31 .38 -.26 .38",
                "95 205 180 240 -.25 .35 -.30 .35","95 205 160 210 -.26 .38 -.31 .38"):
        data=subprocess.check_output([exe,*arg.split()],input=raw,text=True)
        i,b,e,a,x,y,g,v,u,t,*axes=np.fromstring(data,sep=" ").reshape(-1,14).T
        assert list(i)==[c[0] for c in inputs]
        normal=(i<=228)|((i>5104)&(i<90000))
        mirror=np.array([c[-4] in (4,6) for c in inputs])
        eligible=(x>=40)&(y>=40)&(g>=100)&(b==0)
        good=normal&eligible
        bad=mirror&eligible
        vals=list(map(float,arg.split()))
        d1,q1,d2,q2=vals[4:]
        ratio=y/x
        low,high=min(ratio[good]),max(ratio[good])
        # Signed distance (counts) to the normal ratio band, positive outside.
        delta=np.maximum(y-high*x,low*x-y)
        w.writerow([*vals,math.degrees(abs(math.atan2(d1,q1)-math.atan2(d2,q2))),sum(normal),
                    sum(normal&~eligible),min(g[normal]),max(v[normal]),low,high,sum(bad),
                    sum(delta[bad]<=0),min(delta[bad],default=""),sum(delta[bad]<=max(1,high))])
        fp.flush()
