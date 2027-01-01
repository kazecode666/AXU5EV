"""Perturb a single observed endpoint by one encoder count in the independent host.
The versioned ERT export, physical state, clocks and all acceptance criteria are unchanged.
"""
import csv
from pathlib import Path
import subprocess
import sys
from freeze import cases

here = Path(__file__).resolve().parent
out = Path(sys.argv[1])
out.mkdir(parents=True)
source = (here/"plant.c").read_text()
assert source.count("const uint32_t raw=")==1
fixture = source.replace("const uint32_t raw=", """
            if (n==atoi(argv[2])) count+=atoi(argv[3]);
            const uint32_t raw=""")
(out/"pulse.c").write_text(fixture)
gen = Path("generated/experiment",sys.argv[2],"r5")
exe=out/"sensitivity.exe"
subprocess.run(["gcc","-std=c11","-O2","-fno-fast-math","-ffp-contract=off","-I"+str(gen),
                "-DSIL","-DONLINE",out/"pulse.c",here/"../../review120/entry.c",*sorted(gen.glob("*.c")),
                "-lm","-o",exe],check=True)
# Freeze all 78 distinct IDs from the first point-observation sensitivity run.
ids = list(dict.fromkeys(int(x["id"]) for x in csv.DictReader((here/"app27_failure.csv").open())))
assert len(ids)==78
payload="".join(" ".join(map(str,c[:-1]))+"\n" for c in cases if c[0] in ids)
assert payload.count("\n")==len(ids)
errors=[]
with (out/"perturbed.csv").open("w",newline="") as fp:
    w=csv.writer(fp,lineterminator="\n")
    w.writerow("id n count ok reason truth err direction R1 R2".split())
    for tick in (30261,40261):
        for count in (-1,1):
            a=subprocess.run([exe,"-1",str(tick),str(count)],text=True,input=payload,capture_output=True,check=True)
            for i,row in zip(ids,csv.reader(a.stdout.splitlines()),strict=True):
                assert int(row[0])==i
                w.writerow([i,tick,count,*[row[k] for k in (1,2,4,5,50,43,27)]])
                if row[1]=="1" and row[4]!="1":errors.append((i,tick,count,"FP"))
                if row[1]=="0" and not 1000<i<=2672:errors.append((i,tick,count,"availability"))
print("runs",len(ids)*4,"errors",len(errors),"FP",[x for x in errors if x[-1]=="FP"])
if errors:sys.exit(1)
