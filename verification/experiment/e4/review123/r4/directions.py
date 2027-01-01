"""Evaluate pulse choices with a reduced mechanics fixture, independently of the ERT gates."""
from pathlib import Path
import subprocess
import sys

import numpy as np

folder=Path(sys.argv[1])
exe=folder/"compare.exe"
subprocess.run(["gcc","-O3","-ffp-contract=off",Path(__file__).with_name("compare.c"),"-o",exe],check=True)
training=(folder/"training").read_text().splitlines()
assert len(training)==15910

def observe(args, lines):
    result=subprocess.check_output([exe,*args.split()],input="\n".join(lines)+"\n",text=True)
    return np.fromstring(result,sep=" ").reshape(-1,14).T

def check(args, lines, mirror=False):
    i,b,e,a,x,y,g,v,u,t,*axes=observe(args,lines)
    normal=(i<=228)|((i>5104)&(i<90000))
    fault=np.ones(len(i),bool) if mirror else (i>1000)&(i<=2672)
    eligible=(x>=40)&(y>=40)&(g>=100)&(b==0)&(u<=3)&(v<=35)
    bad=fault&eligible
    ratio=np.divide(y,x,out=np.zeros_like(x),where=x!=0)
    margin=np.maximum(abs(y-x)-np.minimum(x,a)/8,(a+4*(y-x)-x)/4)
    if mirror:
        assert len(i)==21600
        for group in (slice(None,10800),slice(10800,None)):
            m=margin[group][bad[group]]
            print("dense mirror",len(m),sum(m<=0),min(m))
        assert not any(margin[bad]<=0)
        return
    good=normal&eligible
    low,high=np.min(ratio[good]),np.max(ratio[good])
    overlap=bad&(ratio>=low)&(ratio<=high)
    print(args,"eligible normal",sum(good),sum(normal),"ratio",round(low,5),round(high,5),
          "mirror",sum(bad),"overlap",sum(overlap),"example",i[overlap][:1],
          "min R1 R2 gap",min(x[good]),min(y[good]),min(g[good]),
          "peak offset",max(u[good]))
    if args==chosen:
        assert not any(margin[bad]<=0)
        assert all(margin[good]<=0)
        print("minimum mirror margin",min(margin[bad]),"normal",-max(margin[good]))

chosen="110 220 180 260 .24 .35 .30 .35"
for vector in ("120 120 180 180 .29 .335 .35 .335",
               "110 220 180 260 0 .35 0 .35",
               "110 220 180 260 0 .35 .30 .35",
               "110 220 180 260 .15 .35 .30 .35",chosen):
    check(vector,training)
check(chosen,[f"{j+1} "+" ".join(row.split()[1:-3])+f" {fault} 1 0"
              for fault in [4,6] for j,row in enumerate(training[5104:15904])],True)
