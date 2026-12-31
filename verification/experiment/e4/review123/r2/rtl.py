"""Run after run.py <dir> --one 34 --trace 34. Uses only Vivado XSim."""
import csv
from math import tau
from pathlib import Path
import subprocess
import sys

bench = Path(__file__).resolve().with_name("r2_angle_tb.sv")
work = Path(sys.argv[1]).resolve()
bin_dir = Path(sys.argv[2]).resolve()
with (work/"trace.csv").open() as f, (work/"vectors.txt").open("w") as out:
    bias = 0
    for row in csv.DictReader(f):
        n, raw = int(row["n"]), int(row["raw"])
        # Choose a nonzero mechanical origin near rollover. Verify the same
        # relative position on both sides of zero and of signed int32.
        zero = 0xfffffff0 if n%2 else 0x7ffffff0
        x = (raw + 2**31) % 2**32 - 2**31
        phase = x % 30000
        fixed = int(n <= 30000)
        enc = (phase * 943231700270 + 524288) >> 20
        expected = 0 if fixed else (enc + bias) % round(tau*2**32)
        print(n, f"{(raw+zero)%2**32:08x}", f"{zero:08x}", fixed, bias, phase, expected, file=out)
        bias = round(float(row["bias"])*2**32)
        if n == 43000:
            break
assert n == 43000
def run(name, *args):
    subprocess.run([bin_dir/(name+".bat"), *args], cwd=work, check=True)
gen = Path("generated/experiment").resolve()
run("xvlog","-sv",*sorted((gen/"ax04_01/pl/AXU5EV_Experiment_Angle_HDL").glob("*.sv")),
    gen/"ax04b_01/pl/AXU5EV_Experiment_Control_Angle_HDL/AX04B_Angle_Control_Angle.sv",bench)
run("xelab","r2_angle_tb","-s","r2sim")
run("xsim","r2sim","-runall")
log = (work/"xsim.log").read_text(errors="replace")
assert "PASS d6 P0 encoder+selector rows=43001 latency=33" in log
