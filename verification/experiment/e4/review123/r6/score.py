"""Score existing displacement evidence only. No simulation or plant inference."""
import csv
import math
import sys


def finite(value):
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def export(row):
    """x0, lo, hi and revoke_x are in mm. low and high are absolute QEP counts."""
    x = dict(row)
    def value(key):
        return float(row[key]) if finite(row.get(key)) else math.nan
    origin = value("x0")
    lo, hi = value("lo"), value("hi")
    x.update(physical_min_mm=origin+lo, physical_max_mm=origin+hi,
             physical_revoke_mm=origin+value("revoke_x"),
             qep_min_mm=value("low")/1000, qep_max_mm=value("high")/1000)
    # A single independently known violation suffices, even with an incomplete trace.
    physical = [origin, x["physical_min_mm"], x["physical_max_mm"], x["physical_revoke_mm"]]
    # Stored coast samples can prove an excursion. They cannot fill a missing extremum.
    physical.extend(origin + value(key) for key in ("after700", "stop"))
    complete = lo <= 0 <= hi and all(map(math.isfinite, physical[:3]))
    if finite(row.get("revoke_x")):
        complete = complete and lo <= value("revoke_x") <= hi
    if any(abs(p) >= 110 for p in physical if math.isfinite(p)):
        x["travel"] = "FAIL"
    elif not complete:
        x["travel"] = "UNKNOWN"
    else:
        x["travel"] = "PASS"
    return x


def process(row):
    x = export(row)
    hits = [] if x["travel"] == "PASS" else ["travel" if x["travel"]=="FAIL" else "unknown"]
    for k, limit in (("peak",35), ("peak50",175), ("imax",.50000001), ("offset",3), ("fit_span",2)):
        if finite(x.get(k)) and float(x[k]) > limit:
            hits.append(k)
    if any(abs(x[k]) >= 110 for k in ("qep_min_mm", "qep_max_mm")):
        hits.append("feedback-travel")
    if str(x.get("ok")) == "0" and finite(x.get("brake_N")):
        if not (finite(x.get("stop")) and finite(x.get("bound")) and
                abs(float(x["stop"])) <= float(x["bound"]) + 1e-9):
            hits.append("coast")
    if not all(finite(x.get(k)) for k in "peak peak_n peak50 imax offset fit_span path low high frames".split()):
        hits.append("missing")
    return "+".join(hits) or "OK"


if __name__ == "__main__":
    rows = [export(row) for row in csv.DictReader(sys.stdin)]
    if not rows:
        raise SystemExit("No input rows")
    for row in rows:
        row["process"] = process(row)
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    sys.exit(int(any(row["process"]!="OK" for row in rows)))
