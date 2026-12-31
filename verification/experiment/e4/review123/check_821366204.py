#!/usr/bin/env python3
"""Read-only check of the 2026-12-31 AXU5EV #821366204 archive. Standard library only."""
import argparse
import csv
import hashlib
import json
import math
import statistics
from pathlib import Path

HASHES = {
    "experiment.json": "7c2928e5f584e178a7c6861915db0d70be480afd87618f6a90cea00f83e4122e",
    "trend.csv": "939849c06c258af858cfa2f115f3431c33a1a387b43590b2280ed8e93c4838b7",
    "fault_131203_821366204_001.json": "d76596e81448cfe8ccc94fc9aaf9d042702fa152968e0d939f17eefc00acabb8",
}
HZ = 50_000_000

def check(test, msg):
    if not test:
        raise ValueError(msg)

def dq(row):
    ia, ib, ic, angle = (float(row[k]) for k in ("ia_a", "ib_a", "ic_a", "electrical_angle_rad"))
    alpha = (2*ia-ib-ic)/3
    beta = (ib-ic)/math.sqrt(3)
    c, s = math.cos(angle), math.sin(angle)
    return alpha*c+beta*s, beta*c-alpha*s

def main(root):
    for key, value in HASHES.items():
        check(hashlib.sha256((root/key).read_bytes()).hexdigest() == value,
              f"Wrong archive or changed file: {key}. This checker only accepts the original test.")
    e = json.loads((root/"experiment.json").read_text(encoding="utf-8-sig"))
    f = json.loads((root/list(HASHES)[2]).read_text(encoding="utf-8-sig"))
    a = e["e42"]
    check(f == a["fault_sample"], "Sidecar and embedded fault sample differ")
    for k in ("boot", "net_boot", "firmware_commit", "params"):
        check(f[k] == e["device"][k], k)
    latch, shot = f["latch"], f["sample"]
    check(shot["sample_id"] == latch["first_sample"] == a["first_fault"]["first_sample"] == 821366204, "fault id")
    check(shot["stop_reason"] == latch["first_reason"] == 14 and shot["speed_valid"] and
          latch["first_speed_valid"] and shot["speed_mm_s"] == latch["first_speed_um_s"]/1000, "fault speed")
    tick0 = shot["adopted_tick"]
    ms = lambda t: (int(t)-tick0)/(HZ/1000)
    align, hold, zero, short, frozen, err = [], [], [], [], [], []
    keys = "ia_a ib_a ic_a electrical_angle_rad id_a iq_a".split()
    fields = set(("pl_tick sample_id qep_count position_mm speed_mm_s speed_ref_mm_s adopted_tick "
                  "id_a iq_a iq_ref_a current_sum_a loop_tick loop_sample loop_r loop_v loop_e "
                  "loop_p loop_i loop_f loop_u loop_q loop_dq_match loop_revision loop_saturated loop_dx").split())
    with (root/"trend.csv").open(encoding="utf-8-sig", newline="") as fp:
        rd = csv.DictReader(fp)
        rd.fieldnames = [x.split(" [")[0] for x in rd.fieldnames]
        for n, r in enumerate(rd, 2):
            if all(r[k] and r[k+"_valid"]=="1" for k in keys):
                est = dq(r)
                err.append(tuple(abs(x-float(r[k])) for x,k in zip(est,("id_a","iq_a"))))
            state = r["e4_state"]
            slim = {k:r[k] for k in fields}
            slim["row"] = n
            if state == "7":
                align.append(slim)
                if r["alignment_state"]=="2":
                    hold.append(slim)
            if state == "9" and r["adopted_revision"] in {"6","7","8"}:
                check(r["speed_valid"]=="1" and r["position_valid"]=="1", "RUN invalid")
                (short if r["adopted_revision"]=="8" else zero).append(slim)
            if state=="11" and r["e4_first_sample"]==str(shot["sample_id"]):
                frozen.append(slim)
    check(len({r["loop_tick"] for r in frozen})==1, "Multiple loop snapshots, inspect timestamps")
    z, last = zero[0], frozen[0]
    check(last["loop_revision"]=="8" and ms(last["loop_tick"])<ms(shot["tick"]), "loop clock")
    check(all(int(r["adopted_tick"])==tick0 for r in short), "SETPOINT clock")
    check(all(float(r[k])==0 for r in zero for k in ("position_mm","speed_mm_s","iq_ref_a")), "zero history")
    check(all(int(r["qep_count"])==1 for r in zero), "QEP changed during zero")
    check(shot["groups"]==7 and shot["iq_a"] is None and not shot["pwm_receipt"], "DQ group")
    check(len(err)==4356 and max(max(x) for x in err)<3e-6, "Park cross-check")
    print("PASS archive, fault identity, time base and valid groups")
    print("SHA-256", json.dumps(HASHES))
    print(e["name"], e["round_id"], f["firmware_commit"], e["studio_revision"])
    print("ALIGN points / HOLD points",len(align),len(hold))
    for rows, col in ((hold,"id_a"),(hold,"iq_a"),(zero,"current_sum_a")):
        print(col, "mean A", round(statistics.mean(float(r[col]) for r in rows),8))
    print("HOLD/DROP mm",latch["hold_position_mm"],latch["drop_position_mm"])
    print("ZERO n / adopted seconds",len(zero), -ms(z["adopted_tick"])/1000)
    print("rev8 adopted_tick",tick0,"target mm/s",shot["adopted_speed_mm_s"])
    for r in short:
        print("PC row, dt ms, x, v, ref, iq_ref, iq",r["row"],ms(r["pl_tick"]),
              *(round(float(r[k]),7) for k in ("position_mm","speed_mm_s","speed_ref_mm_s","iq_ref_a","iq_a")))
    print("FAULT rows sharing ONE retained speed-loop calculation",len(frozen))
    print("retained loop dt ms",ms(last["loop_tick"]),{k:v for k,v in sorted(last.items()) if k.startswith("loop_")})
    print("first fault dt ms",ms(shot["tick"]),"gap from last PC RUN ms",round(ms(shot["tick"])-ms(short[-1]["pl_tick"]),4))
    print("first fault", {k:shot[k] for k in "sample_id tick qep_count position_mm speed_mm_s iq_ref_a iq_a groups".split()})
    print("phase peak A",latch["first_peak_q24"]/2**24,"trip A",latch["first_i_limit_q24"]/2**24)
    print("electrical angle deg (signed)",round(math.degrees(shot["electrical_angle_rad"])-360,6))
    print("PC Park check N, max abs d/q error A",len(err),*(max(v) for v in zip(*err)))
    print("offline estimate only in CONTROL axes id/iq A",*dq(shot))
    diags=[d["totals"] for d in a["diagnostics"]]
    print("diagnostics",len(diags),"overruns",{d["overruns"] for d in diags},"rejects",{d["rejects"] for d in diags})
    print("No interpolation, no absolute magnetic phase measurement, no claim of bench validation.")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory",type=Path,help="Folder with the three unchanged files")
    main(p.parse_args().directory)

