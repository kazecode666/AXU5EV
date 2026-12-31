"""Inspect production A53 JSON with the host IRQ, ERT and simulated PL. No sockets."""
import json
from pathlib import Path
import sys
from unittest.mock import patch

from test_e4_review import pair, RUN
from test_e4_mode_pair import Action, Mode, Modes
from scripts.motor_control_studio.parameters import ALIGNMENT_FIRMWARE
from scripts.motor_control_studio.telemetry import TrendCsv
from scripts.motor_control_studio.trend_reader import read_page, PageStart


def check(root):
    root.mkdir(parents=True)
    with patch("test_motor_control_ethernet.fixture_commit", return_value=ALIGNMENT_FIRMWARE):
        lib = pair(root)
    d = Modes(lib)
    d.build_commit = ALIGNMENT_FIRMWARE
    d.start_test(RUN, Mode.ALIGNMENT, d=0, start=False)
    rows = []
    path = root / "trend.csv"
    writer = TrendCsv(path, e4=True)

    def capture(state, active):
        packet = d.request("sample")
        sample, e = packet["sample"], packet["e4"]
        assert e["state"] == state and sample["control_state"] == state
        assert (sample["speed_trip_enabled"], sample["v_trip"]) == (active, 100*active)
        assert sample["speed_valid"]
        sample.update(e4=e, r5_frame=packet["r5_frame"])
        writer.append(sample)
        row = {k:sample[k] for k in ("sample_id", "stage_readback", "control_state", "speed_valid",
                                     "speed_mm_s", "speed_trip_enabled", "v_trip")}
        rows.append(row)
        print(row, flush=True)

    capture(6, 0)
    d.command(Action.ALIGN_START)
    d.run_frames(12000)
    capture(7, 0)
    d.run_frames(31000)
    capture(8, 0)
    d.select(Mode.SPEED)
    d.command(Action.ENABLE)
    d.command(Action.START)
    d.run_frames(500)
    capture(9, 1)
    d.pause()
    capture(8, 0)
    writer.close()
    history = [s for _, s in read_page(path, PageStart())[0] if s]
    assert len(rows) == len(history)
    for row, sample in zip(rows, history):
        for k in ("sample_id", "speed_trip_enabled", "v_trip"):
            assert row[k] == sample[k] == sample.get("e4", {}).get(k, sample[k])
    (root / "policy.json").write_text(json.dumps(rows, indent=2)+"\n", encoding="utf8")
    print("PASS A53 sample + trend round trip")


if __name__ == "__main__":
    check(Path(sys.argv[1]))
