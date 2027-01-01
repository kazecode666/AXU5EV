"""Run from checkout root with the Studio Python, GCC and d6/package27b. Offline only."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys

here=Path(__file__).resolve().parent
root=here.parents[4]
p=argparse.ArgumentParser()
p.add_argument("output",type=Path)
p.add_argument("--d6",type=Path,default=Path("D:/Project/AXU5EV/.runtime/e4/d6"))
p.add_argument("--vivado",type=Path,default=Path("E:/AMDDesignTools/2026.1/Vivado/bin"))
p.add_argument("--prototype",type=Path,help="Fresh MATLAB Coder output. Otherwise verify the saved alignment trace.")
options=p.parse_args()
out=options.output.resolve()
out.mkdir(parents=True)
package=options.d6.resolve()/"package27b"
python=sys.executable
os.chdir(root)
os.environ.update(E4_PACKAGE=str(package),QT_QPA_PLATFORM="offscreen",PYTHONUTF8="1",
                  PYTHONDONTWRITEBYTECODE="1",PYTHONPATH=os.pathsep.join([str(root/"tests"),str(root)]))

def run(name,*args,expected=0):
    print(name,flush=True)
    with (out/(name+".log")).open("x") as log:
        result=subprocess.run([python,"-u",*args],stdout=log,stderr=subprocess.STDOUT)
    if result.returncode!=expected:
        raise SystemExit(f"{name} returned {result.returncode}, expected {expected}")

replay=here/"r5_replay.py"
assert hashlib.sha256(replay.read_bytes()).hexdigest()=="70b02db640eb89d862fd39270672aef58bb6d9e5f538c6d0490a72bf06352809"
run("package","scripts/e4_params.py","verify",package)
run("red",here/"run.py",out/"red","--baseline","--trace","100746",expected=1)
run("negative",here/"check_score.py",out/"red")
run("seed",here.parent/"r4/run.py",out/"seed","--one","90006")
run("appendix",replay,out/"seed/plant.exe",out/"replay.csv","--grid",expected=1)
run("old_noise",here/"sensitivity.py",out/"point","e4_09",expected=1)
assert (out/"point/perturbed.csv").read_bytes()==(here/"app27_failure.csv").read_bytes()
run("new_noise",here/"sensitivity.py",out/"mean","e4_10")
assert (out/"mean/perturbed.csv").read_bytes()==(here/"app27b_noise.csv").read_bytes()
run("design",here/"directions.py",out/"vectors")
run("green",here/"run.py",out/"green","--trace","34")
assert (out/"green/alignment.csv").read_bytes()==(here/"angle34.csv").read_bytes()
run("variation",here/"variation.py",out/"red",out/"green",out/"variation.csv")
if options.prototype:
    run("prototype",here/"run.py",out/"prototype","--prototype",options.prototype,"--trace","34")
    run("compare",here/"collect.py",out/"red",out/"prototype",out/"green",out/"ledger")
run("irq","tests/test_e4_control.py","--params",package,"--output",out/"irq")
run("pair","tests/test_e4_pair.py","--profiles",package,"--output",out/"pair","--cc","gcc")
run("probes",here/"receipts.py",out/"pair",out/"probes")
run("rtl",here.parent/"r2/rtl.py",out/"green",options.vivado)
run("mixed",here.parents[1]/"review122/mixed.py",out/"loopback","120")
run("loops","-m","unittest","-v","test_e4_loops")
qt=here.parent/"r4/qt.py"
run("qt",qt,"test_e4_r3","test_e4_studio","test_e4_layout","test_ch5","test_e4_handshake",
    "test_e4_r4","test_e4_r5","test_e42_flow.Flow.test_servo")
for name in ("test_e4_studio.E4Studio.test_precharge_end","test_e4_handshake.Handshake.test_app22_rollback",
             "test_e42_flow.Flow.test_servo"):
    run(name,qt,name)
print("Offline checks passed. Hardware and target WCET NOT_RUN.")
