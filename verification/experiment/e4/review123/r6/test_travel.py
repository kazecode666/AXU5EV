"""Line-level test of the reported endpoint. No reconstruction of missing extrema."""
import csv
import math
from io import StringIO
from pathlib import Path
import subprocess
import sys
from score import export, process, takeover

source = """id,x0,low,high,physical_revoke_mm,ok,candidate
99552,-109.6,-109785,-109132,-110.067841,0,0
"""
result = subprocess.run([sys.executable, Path(__file__).with_name("score.py")],
                        input=source, text=True, capture_output=True)
print(result.stdout, "exit", result.returncode)
row, = csv.DictReader(StringIO(result.stdout))
assert result.returncode == 1 and row["travel"] == "FAIL" and "travel" in row["process"]
assert abs(float(row["physical_revoke_mm"])+110.067841)<1e-10
assert (float(row["qep_min_mm"]), float(row["qep_max_mm"])) == (-109.785, -109.132)
assert row["physical_min_mm"] == "nan"
assert export(dict(x0=-109.6, revoke_x=-.467841))["travel"] == "FAIL"
assert export(dict(physical_revoke_mm=-110.067841))["travel"] == "FAIL"
for side in (-1, 1):
    data = dict(x0=109*side,low=-10,high=10,lo=-.5,hi=.5,ok=0,candidate=0,stop=.3,bound=.4,brake_N=1)
    assert export(data)["travel"]=="PASS" and export(data)["bound"]==.4
    assert "coast" in process(dict(data, bound=.2))
    assert export(dict(data, stop=side))["travel"]=="FAIL"
    assert export(dict(data,lo=None))["travel"]=="UNKNOWN"
    assert export(dict(data,lo=-1,hi=1))["travel"]=="FAIL"
    assert "travel" in process(dict(data,lo=-1,hi=1,ok=1,candidate=1))
known = dict(candidate=1, ok=1, frames=42000, exit_v=0, truth=1, trip=0)
assert takeover(dict(known, err=175.58, direction=-.9970), 42000) == "FAIL"
assert takeover(dict(known, err=-30.111, direction=math.cos(math.radians(-30.111))), 42000) == "FAIL"
assert takeover(known, 42000) == "UNKNOWN"
print("PASS absolute travel, both signs, missing extrema, NC, accepted and coast fields")
