"""Directed checks of continuous E4 recording and historical readback, no device."""
import csv
import json
import os
from pathlib import Path
from statistics import mean
import unittest
import uuid

from scripts.motor_control_studio.diagnostic_values import alignment_text
from scripts.motor_control_studio.record_view import overview
from scripts.motor_control_studio.telemetry import ADC_FLAT_COLUMNS, TREND_FLAGS, TrendCsv, export_trend, load_record
from scripts.motor_control_studio.trend_reader import locate_tick


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


class Round(unittest.TestCase):
    def setUp(self):
        self.out = Path(".runtime/e4/history") / uuid.uuid4().hex
        self.out.mkdir(parents=True)

    def test_alignment_latch(self):
        e = dict(angle_switched=1, align_frames=42000, hold_position_mm=-6.234, drop_position_mm=-6.134,
                 hold_count=2**32-6235, drop_count=2**32-6135)
        entry = dict(name="回移", time="", source="", e42=dict(motion=e))
        for text in (alignment_text(e, {}), overview(entry)):
            for value in ("x_align -6.2340 mm", "+74.808°", "x_rel -6.1340 mm", "回移 +0.100 mm"):
                self.assertIn(value, text)
        del e["hold_position_mm"]
        unrelated = dict(position_mm=30, qep_count=-6235, position_valid=True, e4=e)
        self.assertIn("x_align 未知", overview(entry, [(0, unrelated)]))
        self.assertIn("x_align 未知", alignment_text(e, unrelated))

    def test_wrap_and_missing_lanes(self):
        path = self.out / "trend.csv"
        stream = TrendCsv(path, e4=True)
        try:
            for n in range(410):
                stream.append(dict(tick=5000 * (n + 1), sample_id=(500 * (n - 400)) % 2**32,
                                   r5_frame=n, groups=0, adc_schema=2, raw_valid=n != 400,
                                   adc_lanes=[dict(raw=-1024)], e4=dict(state=8, v_limit=25.5, ptp={"cycles": n}),
                                   **dict.fromkeys(TREND_FLAGS, False)))
        finally:
            stream.close()
        pages, samples, _ = locate_tick(path, 401 * 5000)
        self.assertEqual(len(pages), 2)
        t, sample = samples[0]
        self.assertAlmostEqual(t, .04)
        self.assertEqual(sample["sample_id"], 0)
        self.assertEqual(sample["e4"]["ptp"]["cycles"], 400)
        self.assertEqual(sample["e4"]["v_limit"], 25.5)
        slim, expanded = self.out / "slim.csv", self.out / "expanded.csv"
        export_trend(path, slim, False)
        export_trend(slim, expanded, True)
        data = rows(expanded)
        self.assertFalse(any(data[400][k] for k in ADC_FLAT_COLUMNS))
        self.assertEqual([data[401][k] for k in ADC_FLAT_COLUMNS], ["-1024"] + [""]*4 + ["-0.15625"] + [""]*4)

    @unittest.skipUnless(os.getenv("E4_HISTORY"), "Local 003 and 004 archives required")
    def test_app16_history(self):
        root = Path(os.environ["E4_HISTORY"])
        pc, = root.glob("20261229_*E4-4B*_003")
        trace, = root.glob("20261229_*E4-4B*_004")
        manifest = json.loads((pc / "experiment.json").read_bytes())
        sample = manifest["e42"]["fault_sample"]
        info, window = load_record(trace / "trace.ndjson")
        for key in ("boot", "net_boot"):
            self.assertEqual(info[key], manifest["device"][key])
            self.assertEqual(info[key], sample[key])
        self.assertEqual((info["capture_id"], len(window)), (1, 256))
        self.assertEqual(window[0]["tick"], info["trigger_tick"])
        self.assertEqual(window[-1]["tick"] - window[0]["tick"], 1275000)
        tick = sample["sample"]["tick"]
        self.assertEqual(tick - window[0]["tick"], 260005000)
        path = pc / "trend.csv"
        pages, samples, _ = locate_tick(path, tick)
        self.assertGreater(len(pages), 1)
        text = overview(manifest, samples)
        for item in ("初始对齐已完成，退出时卸流等待超时", "等待 10001 拍", "连续达标 41 拍", "上次中断 未知",
                     "故障拍速度 无效", "±30 mm/s", "QEP -6235", "回移 +0.000 mm", "+74.808°"):
            self.assertIn(item, text)
        sample["boot"] += 1
        self.assertIn("x_align 未知", overview(manifest, samples))
        sample["boot"] -= 1
        original = rows(path)
        hold = [r for r in original if r["e4_state"] == "7" and 10000 <= int(r["e4_align_frames"]) < 40000]
        self.assertEqual(len(hold), 27)
        for key, expected in (("id_a [A]", .5042), ("iq_a [A]", .0005)):
            self.assertAlmostEqual(mean(float(r[key]) for r in hold), expected, places=4)
        self.assertFalse(any(int(r["idc_a_valid"]) for r in original))
        slim, expanded = self.out / "slim.csv", self.out / "expanded.csv"
        export_trend(path, slim, False)
        export_trend(slim, expanded, True)
        reread = rows(expanded)
        self.assertEqual(len(reread), 5343)
        for key in ADC_FLAT_COLUMNS:
            self.assertEqual([r[key] for r in original], [r[key] for r in reread])
        print(text, "5343 × 10 ADC fields verified", sep="\n")
