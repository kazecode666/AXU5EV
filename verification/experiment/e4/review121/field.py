"""Read-only 018 correlation. Supply the existing experiment directory."""
import csv
import hashlib
import json
from pathlib import Path
import sys

folder = Path(sys.argv[1])
event = folder/"fault_428507339_1421147000_001.json"
meta, trend = folder/"experiment.json", folder/"trend.csv"
f = json.loads(event.read_bytes())
e = json.loads(meta.read_bytes())["e42"]
s, a = f["sample"], f["latch"]
assert e["fault_sample"] == f and all(e["first_fault"][k] == v for k,v in a.items())
assert e["motion"]["speed_peaks"] == a["speed_peaks"] and not e["phase_windows"]
assert s["sample_id"] == a["first_sample"] == s["p0_target"] == 1421147000
assert s["tick"] == next(m["tick"] for m in e["markers"] if m["label"]=="首故障")
assert s["stop_reason"] == a["first_reason"] == 14 and s["speed_valid"] and a["first_speed_valid"]
assert s["control_state"] == a["first_state"] == 7 and s["alignment_state"] == 2
assert s["speed_mm_s"]*1000 == a["first_speed_um_s"] == a["first_v_limit_um_s"]
assert s["speed_trip_enabled"] and s["qep_feedback_qualified"]
with trend.open(encoding="utf-8-sig") as stream:
    rows = list(csv.DictReader(stream))
tick = "pl_tick [50 MHz ticks]"
speed = "speed_mm_s [mm/s]"
prev = next(i for i,r in enumerate(rows) if int(r[tick]) >= s["tick"])-1
before, after = rows[prev:prev+2]
assert int(before[tick]) < s["tick"] < int(after[tick])
assert before["sample_id"] == "1420606000" and after["e4_first_sample"] == str(s["sample_id"])
assert float(before[speed]) == max(abs(float(r[speed])) for r in rows if r[speed]) == .8
assert not after[speed]
print("sha256", *(p.name+" "+hashlib.sha256(p.read_bytes()).hexdigest() for p in (event, meta, trend)), sep="\n")
print(len(rows), "rows. PC abs max", before[speed], "mm/s")
print("source sample tick elapsed_s delta_ms QEP speed_mm_s state step id_ref_a id_a")
for r in (before, s, after):
    x = ([s[k] for k in ("sample_id","tick","qep_count","speed_mm_s","control_state","alignment_state","id_ref_a","id_a")]
         if r is s else [r[k] or "?" for k in ("sample_id",tick,"qep_count",speed,"e4_state","alignment_state","id_ref_a [A]","id_a [A]")])
    t = int(x[1])
    print("R5F" if r is s else "PC",*x[:2],(t-int(rows[0][tick]))/5e7,(t-s["tick"])/5e4,*x[2:])
for p in a["speed_peaks"]:
    if p["state"] == 7:
        print("alignment", p)
print("peak A",a["first_peak_q24"]/2**24,"sum A",a["first_sum_q24"]/2**24,
      "elapsed from adoption", (s["tick"]-s["adopted_tick"])/5e7)
