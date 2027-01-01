"""CLI must reject unsafe NC as well as accepted unsafe, missing and duplicate records."""
import csv
from pathlib import Path
import subprocess
import sys

here=Path(__file__).resolve().parent
folder=Path(sys.argv[1])
rows={x["id"]:x for x in csv.DictReader((folder/"results.csv").open())}
for name,ids,expected in (("take",["1"],0),("safe",["90006"],0),("over",["95005"],1),
                          ("unsafe",["95004"],1),("missing",[],1),("dup",["1","1"],1)):
    p=folder/(name+".csv")
    with p.open("w",newline="") as fp:
        w=csv.DictWriter(fp,fieldnames=rows["1"])
        w.writeheader()
        w.writerows(rows[i] for i in ids)
    result=subprocess.run([sys.executable,here/"score.py",p,"1",ids[0] if ids else "1"],
                          text=True,capture_output=True)
    print(name,result.returncode,result.stdout.strip())
    assert result.returncode==expected and not result.stderr
    if expected:assert (ids or ["1"])[0] in result.stdout
