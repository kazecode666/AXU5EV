"""One factor at a time around the 5 kg nominal plant. Use the same two ERT binaries."""
import csv
from pathlib import Path
import subprocess
import sys

base, newer, output = map(Path,sys.argv[1:])
rows=[]
for factor,ix,values in (("reference",0,(5,)),("v0",5,(-1,1)),("visc",2,(45,70)),
                         ("friction",1,(.08,.12)),("load",3,(-.25,.25))):
    for value in values:
        plant=[5,.1,55,0,0,0,0]
        plant[ix]=value
        for angle in range(0,360,15):
            for f in (0,4,6):
                rows.append((factor,value,150000+len(rows),angle+.013,*plant,0,f,1,0))
raw="".join(" ".join(map(str,x[2:]))+"\n" for x in rows)
errors=[]
with output.open("w",newline="") as fp:
    w=csv.writer(fp,lineterminator="\n")
    w.writerow("model factor value id angle fault accepted reason truth peak peak_n offset gap R1 R2 err direction".split())
    for model,folder in (("app26",base),("app27b",newer)):
        text=subprocess.check_output([folder/"plant.exe"],input=raw,text=True)
        for args,row in zip(rows,csv.reader(text.splitlines()),strict=True):
            assert args[2]==int(row[0])
            w.writerow([model,*args[:4],args[-3],*[row[i] for i in (1,2,4,10,54,7)],
                        float(row[32])-float(row[46]),*[row[i] for i in (43,27,5,50)]])
            if float(row[10])>35 or (row[1]=="1" and row[4]!="1"):
                errors.append((model,row[0]))
print(len(rows),"per version","violations",errors)
if any(model=="app27b" for model,i in errors):sys.exit(1)
