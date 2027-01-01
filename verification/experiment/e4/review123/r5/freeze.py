"""Reconstruct R4 exactly, including its 631 actual shifts. No controller needed."""
import ast
import math
import csv
from pathlib import Path
here=Path(__file__).resolve().parent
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
assert len(cases)==5104
for name in ("normal","light","heavy"):
    for i in range(3600): add(name,i/10)
cases[5104:]=[(*c[:-1],0,"dense-"+c[-1]) for c in cases[5104:]]
appendix=(here.parent/"r4/r4_cases.py").read_text().split('"""')[1].splitlines()[3:9]
for line in appendix:
    tokens=line.split()
    cases.append((int(tokens[0]),*map(float,tokens[1:9]),*map(int,tokens[9:12]),float(tokens[12]),"appendix"))
seeds=cases[-6:-3]
for j,seed in enumerate(seeds):
    for m in (-.25,0,.25):
        for load in (-.125,0,.125):
            for angle in (-1.25,-.05,0,.05,1.25):
                if m or angle or load:
                    cases.append((91000+len(cases)-15910,seed[1]+angle,seed[2]+m,
                                  seed[3],seed[4],seed[5]+load,*seed[6:-1],"hold"+str(seed[0])))
for name,miss in (("normal",[11.9,281.9]),("heavy",[283,283.4,283.6,283.7,283.8,283.9,284,284.6,284.7,
                                                        285.2,285.3,285.7,285.8,285.9])):
    for angle in miss:
        for dx in (-.05,.05):
            t=(92000+len(cases)-16042,round(angle+dx,2),*profiles[name],0,0,1,0,"near-"+name)
            if not any(c[1:]==t[1:] for c in cases[16042:]): cases.append(t)
for x in csv.DictReader((here/"edges.csv").open()):
    i=int(x['id'])
    seed=(i-93000)//2+1 if i<94000 else (1,19,34,39,59)[(i-94000)//35]
    cases.append((i,*cases[seed-1][1:-2],float(x['shift']),"R4Outer" if i<94000 else "R4Edge"))
assert len(cases)==16697
for row in csv.DictReader((here/"red.csv").open()):
    t=row["input"].split()
    i=int(t[0])
    group="review" if i<100000 else "light2" if i<110000 else "reverse5" if t[10]=="4" else "phases5"
    cases.append((i,*map(float,t[1:9]),*map(int,t[9:12]),float(t[12]),group))
assert len(cases)==21024
# Non-lattice, held out until the selected waveform is frozen.
for j in range(48):
    for k,(mass,drag,b,load,cog,v) in enumerate(((4.85,.157,59,.09,.08,-.65),
                                               (5.25,.163,52,-.12,.1,.55),
                                               (6.1,.085,58,.68,.94,.35))):
        for h in range(2):
            cases.append((120000+6*j+2*k+h,round((.037+j*137.507764+1.41*k)%360,6),
                          mass,drag,b,load,cog,v,0,0,0 if k==2 else (4,6)[h],1,
                          (-34,34)[h] if k==2 else 0,"blind"+str(k)))
assert len(cases)==21312
# Fresh independent check after the initial holdout exposed a common-mode error.
for j in range(48):
    for k,(mass,drag,b,load,cog,v) in enumerate(((4.95,.154,57,.08,.09,-.45),
                                               (5.15,.166,53,-.14,.12,.7),
                                               (6.25,.082,56,.71,.97,-.25))):
        for h in range(2):
            cases.append((125000+6*j+2*k+h,round((2.413+j*97.71357+3.619*k)%360,6),
                          mass,drag,b,load,cog,v,0,0,0 if k==2 else (4,6)[h],1,
                          (-34,34)[h] if k==2 else 0,"fresh"+str(k)))
assert len(cases)==21600
if __name__=="__main__":
    print("id angle mass drag damping load cog v0 x0 jam fault sign shift group")
    for c in cases:print(*c)
