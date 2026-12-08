"""Independently recalculate the follow-up archive and replay E3 as nominal Q24."""
import argparse
import csv
from decimal import Decimal
from fractions import Fraction
import json
from pathlib import Path
from statistics import mean, pstdev
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from analyze_feedback import HZ, V_PER_COUNT, analyze, load

GAIN_Q24 = round(Decimal("0.00346790660511364") * 2**24)
BIASES_Q16 = [round(Decimal(x) * 2**16) for x in ("10851.358", "10846.756", "10862.156")]


def scale(raw, bias, gain=GAIN_Q24):
    return round(Fraction(((raw << 16) - bias) * gain, 2**16))


def stats(values):
    return dict(mean=mean(values), std_population=pstdev(values), min=min(values), max=max(values),
                peak_to_peak=max(values) - min(values))


def replay(valid):
    values = [[scale(code, bias) for code, bias in zip(lanes[:3], BIASES_Q16)]
              for _, lanes in valid]
    assert all(-2**31 <= value < 2**31 for row in values for value in row)
    metrics = [stats([value / 2**24 for value in series]) for series in zip(*values)]
    return dict(phase_A_B_C=metrics, I_sum=stats([sum(row) / 2**24 for row in values]))


def check_nominal_record(path):
    """Validate a post-calibration F3 CSV or NDJSON against the stored per-frame values."""
    fields = ("ia_a", "ib_a", "ic_a", "current_sum_a")
    _, rows = load(path)
    if path.suffix == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as stream:
            for row, flat in zip(rows, csv.DictReader(stream), strict=True):
                row["gain_source"] = flat["gain_source"]
                row.update({field: float(flat[f"{field} [A]"]) if flat[f"{field} [A]"] else None
                            for field in fields})
    invalid = 0
    values = []
    version = None
    biases = None
    for row in rows:
        assert row["gain_source"] == "nominal" and row["active_enable"] == 7, row["tick"]
        assert row["valid_mask"] & 0x18 == 0, row["tick"]
        lanes = row["adc_lanes"][:3]
        versions = {lane["active_version"] for lane in lanes}
        assert len(versions) == 1 and 0 not in versions
        active_version = next(iter(versions))
        active_biases = [lane["bias_q16"] for lane in lanes]
        if version is None:
            version, biases = active_version, active_biases
        assert (active_version, active_biases) == (version, biases), row["tick"]
        if not row["raw_valid"] or (row["valid_mask"] & 0x27) != 0x27:
            invalid += 1
            continue
        assert all(lane["sample_version"] == version and -32768 < lane["raw"] < 32767
                   for lane in lanes), row["tick"]
        q24 = [scale(lane["raw"], bias) for lane, bias in zip(lanes, biases)]
        reference = [v / 2**24 for v in (*q24, sum(q24))]
        observed = [row[field] for field in fields]
        assert observed == reference, (row["tick"], observed, reference)
        values.append(reference)
    assert values, "No qualified frames"
    return dict(rows=len(rows), qualified=len(values), invalid=invalid, active_version=version,
                biases_q16=biases, statistics_A={field: stats(series) for field, series in zip(fields, zip(*values))})


def main():
    assert GAIN_Q24 == 58182
    assert [scale(0, b, 1) for b in (-32768, -98304, 32768, 98304)] == [0, 2, 0, -2]
    assert scale(1, 0, -GAIN_Q24) == -GAIN_Q24
    manifest = []
    for line in (HERE / "README.md").read_text(encoding="utf-8").splitlines():
        if line.startswith("| E") and line.split("|")[1].strip().endswith((".csv", ".ndjson")):
            _, name, _, _, expected, _ = line.split("|")
            manifest.append((name.strip(), expected.strip()))
    assert len(manifest) == 7
    result = dict(gain_q24=GAIN_Q24, biases_q16=BIASES_Q16, records={})
    for name, expected in manifest:
        path = HERE / "raw" / name
        info, valid = analyze(path)
        assert info["sha256"] == expected
        assert info["inconsistent_or_nonmonotonic_step"] == 0
        assert info["raw_valid_rows"] == info["rows"] and info["physical_valid_mask"] == {"0": info["rows"]}
        _, rows = load(path)
        info["sample_id_wraps"] = sum(a["sample_id"] > b["sample_id"] for a, b in zip(rows, rows[1:]))
        if path.suffix == ".csv":
            with path.open(encoding="utf-8-sig", newline="") as stream:
                for flat, row in zip(csv.DictReader(stream), rows, strict=True):
                    if "adc_ch1_raw [count]" in flat:
                        assert [int(flat[f"adc_ch{i}_raw [count]"]) for i in range(1, 6)] == [
                            lane["raw"] for lane in row["adc_lanes"]]
        if name.startswith("E2_") and path.suffix == ".csv":
            window = [lanes for t, lanes in valid if t >= valid[-1][0] - 60]
            info["last_60s"] = dict(rows=len(window), CH1_to_CH5=[stats(codes) for codes in zip(*window)])
        if name.startswith("E3_"):
            assert all(-32768 < code < 32767 for _, lanes in valid for code in lanes[:3])
            info["nominal_replay_A"] = replay(valid)
        if name.startswith("E4_"):
            negative = [(t, lanes[4]) for t, lanes in valid if lanes[4] < 0]
            minimum = min(negative, key=lambda item: item[1])
            info["CH5_negative"] = dict(rows=len(negative), first=negative[0], last=negative[-1],
                                         min_tick_s=minimum[0], min_count=minimum[1],
                                         min_nominal_ADC_input_V=minimum[1] * V_PER_COUNT)
        result["records"][name] = info
    entries = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((HERE / "diagnostics").glob("*.json"))]
    assert len(entries) == 5 and all(len(d["words"]) == 80 for d in entries)
    keys = ("irq_frames", "exact_ack_count", "overruns", "commits", "rejects")
    finish = max(entries, key=lambda d: d["rt_tick"])
    start = min(entries, key=lambda d: d["rt_tick"])
    result["diagnostic_endpoints"] = dict(
        elapsed_s=(finish["rt_tick"] - start["rt_tick"]) / HZ,
        **{key: (finish[key] - start[key]) % 2**32 for key in keys})
    result["raw_valid_total"] = sum(info["raw_valid_rows"] for info in result["records"].values())
    print(json.dumps(result, indent=2))


def run_rtl(output):
    root = HERE.parents[4]
    sys.path.insert(0, str(root / "scripts"))
    from ax04_validate_foc_rtl import run_tool

    output = output.resolve()
    output.mkdir(parents=True)
    with (output / "e3_vectors.txt").open("x", encoding="ascii") as stream:
        for name in ("E3_AuxOn_Steady_300s.csv", "E3_AuxOn_Trace_01.ndjson"):
            _, frames = analyze(HERE / "raw" / name)
            for _, lanes in frames:
                raw = lanes[:3]
                q24 = [scale(code, bias) for code, bias in zip(raw, BIASES_Q16)]
                print(*raw, *q24, sum(q24), file=stream)
    rtl = root / "generated/experiment/ax03c_t3_01/pl/AXU5EV_Experiment_AN706_HDL"
    sources = sorted(rtl.glob("*.sv"), key=lambda path: (not path.name.endswith("_pkg.sv"), path.name))
    bin_dir = Path("E:/AMDDesignTools/2026.1/Vivado/bin")
    run_tool(bin_dir, "xvlog", ["-sv", *map(str, sources), str(HERE / "an706_nominal_tb.sv")], output)
    run_tool(bin_dir, "xelab", ["an706_nominal_tb", "-s", "an706_nominal_sim"], output)
    run_tool(bin_dir, "xsim", ["an706_nominal_sim", "-runall"], output)
    log = (output / "xsim.console.log").read_text(encoding="utf-8", errors="replace")
    markers = [line for line in log.splitlines() if line.startswith(("AN706_CAL_FIXTURE_PASS", "AN706_NOMINAL_RTL_PASS"))]
    assert markers == [
        "AN706_CAL_FIXTURE_PASS version=19 samples=1024",
        "AN706_CAL_FIXTURE_PASS version=20 samples=1024",
        "AN706_NOMINAL_RTL_PASS replay=3165 calibration_windows=2",
    ], log
    print("\n".join(markers))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--nominal-record", type=Path, action="append",
                        help="Check a post-calibration F3 CSV or NDJSON (repeat for both)")
    parser.add_argument("--rtl-run-dir", type=Path, help="Run generated HDL against E3 and calibration fixtures")
    args = parser.parse_args()
    if args.nominal_record:
        print(json.dumps({str(path): check_nominal_record(path) for path in args.nominal_record}, indent=2))
    elif args.rtl_run_dir:
        run_rtl(args.rtl_run_dir)
    else:
        main()
