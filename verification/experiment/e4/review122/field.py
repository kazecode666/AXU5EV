"""Join the two archival PR122 JSON blocks to the local 019 recording. Read only."""
from collections import Counter
import csv
from datetime import datetime
import hashlib
import json
from pathlib import Path
from statistics import median
import sys

folder, traffic, reconnect = map(Path, sys.argv[1:])
meta = folder/"experiment.json"
csv_path = folder/"trend.csv"
data, pc, diag = [json.loads(f.read_bytes()) for f in (meta, traffic, reconnect)]
for f in (meta, csv_path):
    print(f.name, hashlib.sha256(f.read_bytes()).hexdigest())
for name in ("link_context", "last_disconnect"):
    assert pc[name] == data[name]
context = pc["link_context"]
reply = context["last_status"]["response"]
e = data["e42"]
for key, value in e["boot_ids"].items():
    assert data["device"][key] == reply[key] == diag[key] == value
print("boots",e["boot_ids"],"firmware",e["firmware_commit"],"Studio",data["studio_revision"])
assert pc["recent_requests"][-20:] == pc["last_disconnect"]
rows = {r["id"]: r for r in pc["recent_requests"] + pc["last_disconnect"]}
assert list(rows) == list(range(9763,9803))
print(Counter(r["verb"] for r in rows.values()))
for i in (9800,9801,9802):
    r = rows[i]
    print(i, r["verb"], r["rx_bytes"], "queue/first/end ms",
          *(round(1000*x,4) for x in (r["started"]-r["queued"],r["first_byte"]-r["sent"],
                                    (r["received"] or r["finished"])-r["sent"])),r["error"])
r = rows[9802]
print("9802 timer_lag, ui_lag ms", r["timer_lag"]*1000, r["ui_lag"]*1000)
print("9800", {k:reply[k] for k in ("id","r5_frame","ipc_request_id","armed")},
      {k:reply["e4"][k] for k in ("state","target","heartbeat","first_reason")})
for verb in ("drive-heartbeat", "sample", "diagnostics"):
    good = [x["rx_bytes"] for x in rows.values() if x["verb"] == verb and x["received"]]
    print(verb, "successful n/min/max bytes", len(good), min(good), max(good))
latency = [(r["received"]-r["sent"])*1000 for r in rows.values()
           if r["verb"]=="drive-heartbeat" and r["received"]]
print("successful heartbeat count, median, max ms",len(latency),median(latency),max(latency))
print("9802 gap, after first byte, from 9801, diagnostic age at send (ms)",
      *(round(1000*x,4) for x in (r["sent"]-rows[9800]["sent"],r["finished"]-r["first_byte"],
                                 r["finished"]-rows[9801]["sent"],r["sent"]-rows[9780]["received"])))
for k in ("speed_peaks", "ptp"):
    print("9800 compact bytes incl comma",k,len(json.dumps({k:reply["e4"][k]},separators=(",",":")))-1)
with csv_path.open(encoding="utf-8-sig",newline="") as stream:
    trend = list(csv.DictReader(stream))
last = trend[-1]
tick = int(last["pl_tick [50 MHz ticks]"])
sid = int(last["sample_id"])
assert tick == rows[9801]["tick"] and sid == tick//10+500
print(data["sampling"], "tail",tick, sid, last["e4_state"],last["e4_target"],last["e4_first_reason"])
run = [p for p in trend if p["e4_state"]=="9"]
for k in ("adopted_speed_mm_s [mm/s]", "speed_ref_mm_s [mm/s]", "speed_mm_s [mm/s]", "position_mm [mm]"):
    series = [float(p[k]) for p in run if p[k]]
    print(k,len(series),min(series),max(series))
armed = next(a for a in e["events"] if a.get("operation")=="SERVO" and a["decision"]==0
             and a["request"]["mode"]==2)
end = datetime.fromisoformat(context["disconnected_at"])
start = datetime.fromisoformat(armed["time"]).replace(tzinfo=None)
print("SERVO", armed["id"], start, end, (end-start).total_seconds(), "s")
print("last experiment event", e["events"][-1]["time"])
print("controller peak", [p for p in reply["e4"]["speed_peaks"] if p["state"]==9])
print("reconnected", {k:diag[k] for k in ("id","r5_frame","rt_tick","rt_sample_id","pwm_adopted_sequence")})
print("PWM adoption delta frames",(diag["pwm_adopted_sequence"]-sid)//500)
for name,link in [("9780",context["diagnostics"]["current"]),("159",diag["a53_link"]),
                  ("159 previous",diag["a53_previous_link"])]:
    print(name,link)
counts=[r["totals"]["overruns"] for r in e["diagnostics"]]
print("overruns",len(counts),min(counts),max(counts),"reconnected",diag["overruns"])
print({k:diag.get(k,diag["e4"].get(k)) for k in ("state","target","drive_status","rt_ctrl_enable",
       "pwm_use_permission","stop_reason","first_reason","rt_fault","pwm_off_sample")})

# Historical reader imports only the PC application, without connecting.
from scripts.motor_control_studio.record_view import overview, parameters
description = overview(data)
assert "9802" in description and "1460 B" in description
print(next(x for x in description.splitlines() if "9802" in x))
print([r for r in parameters(data) if "速度保护" in r[0]])
