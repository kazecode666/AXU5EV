"""Recompute descriptive statistics and plots from the four byte-preserved recordings."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean, median, pstdev

ROOT = Path(__file__).resolve().parent
HZ = 50_000_000
V_PER_COUNT = 10 / 65536
CHANNELS = ("CH1 Ia", "CH2 Ib", "CH3 Ic", "CH4 Idc", "CH5 Vdc")
RECORDS = {
    "initial_trend": "initial/AN706_MBDL4_PowerOn_Raw_60s.csv",
    "initial_trace": "initial/motor_control_record.ndjson",
    "corrected_trend": "corrected/AN706_MBDL4_PowerOn_Raw_Fixed_60s.csv",
    "corrected_trace": "corrected/AN706_MBDL4_PowerOn_Raw_Fixed_Trace.ndjson",
}


def load(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        if path.suffix == ".ndjson":
            header = json.loads(next(stream))["capture"]
            rows = [json.loads(line) for line in stream]
            assert len(rows) == header["count"] and header["pl_ticks_hz"] == HZ
            return header, rows
        rows = []
        for row in csv.DictReader(stream):
            rows.append(dict(tick=int(row["pl_tick [50 MHz ticks]"]), sample_id=int(row["sample_id"]),
                             adc_schema=int(row["adc_schema"]), raw_valid=row["raw_valid"] in ("True", "1"),
                             valid_mask=int(row["valid_mask"]), active_enable=int(row["active_enable"]),
                             adc_quality=int(row["adc_quality"]), measurement_fault=int(row["measurement_fault"]),
                             adc_lanes=json.loads(row["adc_lanes"])))
        return {}, rows


def counts(rows, fn):
    result = {}
    for row in rows:
        key = str(fn(row))
        result[key] = result.get(key, 0) + 1
    return result


def analyze(path):
    header, rows = load(path)
    distinct = []
    identities = set()
    for row in rows:
        tick, sid = row["tick"], row["sample_id"]
        assert row["adc_schema"] == 2 and len(row["adc_lanes"]) == 5
        if (tick, sid) not in identities:
            identities.add((tick, sid))
            distinct.append(row)
    start = rows[0]["tick"]
    dt = [b["tick"] - a["tick"] for a, b in zip(distinct, distinct[1:])]
    off_grid = sum(delta <= 0 or delta % 5000 or
                   (b["sample_id"] - a["sample_id"] - delta // 5000 * 500) % 2**32 != 0
                   for a, b, delta in zip(distinct, distinct[1:], dt))
    valid = []
    for row in distinct:
        quality = row["adc_quality"]
        assert row["raw_valid"] == ((quality & 0x780) == 0x80)
        lanes = [lane["raw"] for lane in row["adc_lanes"]]
        assert all(type(code) is int and -32768 <= code <= 32767 for code in lanes)
        if row["raw_valid"]:
            valid.append(((row["tick"] - start) / HZ, lanes))
    summaries = {}
    for index, name in enumerate(CHANNELS):
        values = [lanes[index] for _, lanes in valid]
        quarter = max(1, len(values) // 4)
        summaries[name] = dict(min_count=min(values), max_count=max(values), peak_to_peak_count=max(values)-min(values),
                               mean_count=mean(values), std_population_count=pstdev(values),
                               mean_nominal_v=mean(values)*V_PER_COUNT,
                               last_minus_first_quarter_count=mean(values[-quarter:])-mean(values[:quarter]))
    info = dict(sha256=sha256(path.read_bytes()).hexdigest(), rows=len(rows), raw_valid_rows=sum(r["raw_valid"] for r in rows),
                unique_raw_valid_rows=len(valid), duplicate_identity_rows=len(rows)-len(distinct),
                duplicate_tick_rows=len(rows)-len({r["tick"] for r in rows}),
                duplicate_sample_id_rows=len(rows)-len({r["sample_id"] for r in rows}),
                start_tick=start, end_tick=rows[-1]["tick"], duration_s=(rows[-1]["tick"]-start)/HZ,
                interval_ticks=dict(min=min(dt), median=median(dt), max=max(dt)),
                inconsistent_or_nonmonotonic_step=off_grid,
                adc_error_code=counts(rows, lambda r: (r["adc_quality"] >> 8) & 7),
                slot_revoked=counts(rows, lambda r: bool(r["adc_quality"] & 0x800)),
                physical_valid_mask=counts(rows, lambda r: r["valid_mask"]),
                active_enable=counts(rows, lambda r: r["active_enable"]),
                measurement_fault=counts(rows, lambda r: r["measurement_fault"]), channels=summaries)
    if header:
        info["capture"] = header
    return info, valid


def plot(path, kind, initial, corrected):
    width, height = 1080, 790
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" font-family="Arial,sans-serif" font-size="13">',
           f'<rect width="{width}" height="{height}" fill="white"/>',
           f'<text x="18" y="26" font-size="20" font-weight="bold">AN706 raw feedback · {kind}</text>',
           '<text x="18" y="51">Initial wiring (orange) and corrected wiring (blue) · each run starts at its first recorded PL tick</text>',
           '<text x="94" y="76" font-weight="bold">Nominal ADC input voltage (V)</text>',
           '<text x="629" y="76" font-weight="bold">Raw code minus its run mean (count)</text>']
    xmax = max(initial[-1][0], corrected[-1][0])
    for lane, name in enumerate(CHANNELS):
        sequences = [[(t, values[lane]) for t, values in run] for run in (initial, corrected)]
        y = 92 + lane * 135
        for col in range(2):
            x, w, h = 94 + col * 535, 416, 100
            series = []
            for seq in sequences:
                avg = mean(v for _, v in seq)
                series.append([(t, (v - avg) if col else v * V_PER_COUNT) for t, v in seq])
            low = min(v for seq in series for _, v in seq)
            high = max(v for seq in series for _, v in seq)
            pad = max((high-low)*.10, 1e-6)
            low, high = low-pad, high+pad
            for frac in (0, 0.5, 1):
                yy = y + frac*h
                svg.append(f'<path d="M{x} {yy}h{w}" stroke="#D9E1E8"/>')
                svg.append(f'<text x="{x-7}" y="{yy+4}" text-anchor="end">{high-frac*(high-low):.5g}</text>')
            svg.append(f'<text x="{x+4}" y="{y+13}" font-weight="bold">{name}</text>')
            for seq, color in zip(series, ("#B75517", "#186196")):
                points = " ".join(f"{x+w*t/xmax:.2f},{y+h*(high-v)/(high-low):.2f}" for t, v in seq)
                svg.append(f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="1" opacity=".85"/>')
            if lane == 4:
                svg.append(f'<text x="{x}" y="{y+h+19}">0</text>')
                svg.append(f'<text x="{x+w}" y="{y+h+19}" text-anchor="end">{xmax:.4g} s</text>')
    svg.append("</svg>")
    path.write_text("\n".join(svg) + "\n", encoding="utf-8", newline="\n")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, default=ROOT)
    output = cli.parse_args().output
    output.mkdir(parents=True, exist_ok=True)
    stats = {}
    series = {}
    for key, name in RECORDS.items():
        stats[key], series[key] = analyze(ROOT / "raw" / name)
        stats[key]["path"] = "raw/" + name
    result = dict(issue=83, tick_hz=HZ, nominal_v_per_count=V_PER_COUNT, recordings=stats)
    (output / "results.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
    for kind in ("trend", "trace"):
        plot(output / (kind + ".svg"), kind, series["initial_" + kind], series["corrected_" + kind])


if __name__ == "__main__":
    main()
