"""Summarize actual six-lane PWM transitions and archive the exact XSim CSV."""
import argparse
import csv
import gzip
import json
from hashlib import sha256
from pathlib import Path

PERIOD = 10_000
LEGS = ("U", "V", "W")
KEYS = tuple(side + leg for side in ("L", "H") for leg in LEGS)
DEAD = 100


def describe(values):
    return {"count": len(values), "min_ticks": min(values, default=None),
            "max_ticks": max(values, default=None)}


def summarize(raw):
    periods = {}
    pulses = {name: [] for name in KEYS}
    rises = dict.fromkeys(KEYS)
    falls = dict.fromkeys(KEYS)
    deadtimes = {leg: {"L_to_H": [], "H_to_L": []} for leg in LEGS}
    previous = (0,) * 6
    last_tick = None
    first_tick = None
    rows = csv.reader(raw.decode("ascii").splitlines())
    assert next(rows) == ["tick", "phase", "seq", "permit", "high", "low", "expected_high", "expected_low"]
    for row in rows:
        t, phase, seq, permit, high, low, expected_high, expected_low = map(int, row)
        if last_tick is None:
            first_tick = t
        else:
            assert t == last_tick + 1, row
        last_tick = t
        assert phase == t % PERIOD
        assert (high, low) == (expected_high, expected_low) and not high & low, row
        if t == 33456:
            assert high | low
        if 33457 <= t < 40000:
            assert not (permit or high or low)
        if 40000 <= t < 40100:
            assert permit and not (high or low)
        actual = tuple((side >> leg) & 1 for side in (low, high) for leg in range(3))
        period = periods.setdefault(t // PERIOD, {"seq": seq, "samples": 0, "on_ticks": dict.fromkeys(KEYS, 0)})
        assert period["seq"] == seq
        period["samples"] += 1
        for i, name in enumerate(KEYS):
            on = actual[i]
            period["on_ticks"][name] += on
            if previous[i] and not on:
                start = rises[name]
                assert start is not None
                pulses[name].append({"rise_tick": start, "width_ticks": t - start})
                rises[name] = None
                falls[name] = t if permit else None
        for i, name in enumerate(KEYS):
            if actual[i] and not previous[i]:
                rises[name] = t
                opposite = KEYS[(i + 3) % 6]
                off = falls[opposite]
                if off is not None:
                    deadtimes[name[1:]]["L_to_H" if name[0] == "H" else "H_to_L"].append(t - off)
                # Single use of each falling edge. Also discard a prior edge
                # of this same output if its opposite pulse was suppressed.
                falls[name] = falls[opposite] = None
        if not permit:
            falls = dict.fromkeys(KEYS)
        previous = actual

    assert (first_tick, last_tick) == (-5002, 91234)
    steady = periods[1]["on_ticks"]
    assert steady == periods[2]["on_ticks"]
    assert steady == {"LU": 8900, "LV": 4900, "LW": 2900, "HU": 900, "HV": 4900, "HW": 6900}
    assert [periods[p]["seq"] for p in range(9)] == [1, 1, 1, 2, 2, 3, 4, 5, 6]
    assert all(periods[p]["samples"] == PERIOD for p in range(9))
    assert periods[5]["on_ticks"]["HU"] == periods[5]["on_ticks"]["LV"] == 0
    assert periods[5]["on_ticks"]["LU"] == PERIOD - DEAD
    assert periods[5]["on_ticks"]["HV"] == PERIOD
    assert periods[6]["on_ticks"]["HU"] == periods[6]["on_ticks"]["LW"] == 0
    assert periods[6]["on_ticks"]["LV"] == 2
    assert periods[7]["on_ticks"]["HU"] == PERIOD - 49 and periods[7]["on_ticks"]["HV"] == 0
    assert periods[8]["on_ticks"]["LW"] == 2
    for directions in deadtimes.values():
        for values in directions.values():
            assert values and min(values) == max(values) == DEAD
    return {"first_tick": first_tick, "last_tick": last_tick, "sample_count": last_tick-first_tick+1,
            "periods": periods, "deadtime": {
                leg: {direction: describe(values) for direction, values in directions.items()}
                for leg, directions in deadtimes.items()},
            "completed_pulses": pulses, "still_on_at_final_sample_since": rises,
            "csv_sha256": sha256(raw).hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="pwm_samples.csv or pwm_samples.csv.gz")
    parser.add_argument("--archive", type=Path, help="optional exact CSV archive")
    args = parser.parse_args()
    raw = args.source.read_bytes()
    if args.source.suffix == ".gz":
        raw = gzip.decompress(raw)
    summary = summarize(raw)
    if args.archive:
        with args.archive.open("xb") as stream:
            stream.write(gzip.compress(raw, compresslevel=9, mtime=0))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
