"""Offline reference/feedback and storage acceptance examples for Studio."""

import json
from pathlib import Path
import unittest
from uuid import uuid4

import numpy as np

from scripts.motor_control_studio.archive import discover, reserve
from scripts.motor_control_studio.performance import analyze, metrics
from scripts.motor_control_studio.telemetry import TrendCsv


def speed_sample(i, reference, value):
    return dict(tick=i*5_000_000, sample_id=i*500_000, groups=1, mode=2, reference_permitted=True,
                speed_valid=True, current_valid=False, position_valid=False, speed_mm_s=value,
                speed_ref_mm_s=reference)


class PerformanceTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(".runtime/pr105") / uuid4().hex
        self.root.mkdir(parents=True)

    def test_signed_nonzero_steps(self):
        for sign in (-1, 1):
            t = np.arange(30) / 10
            ref = np.r_[np.zeros(6), np.ones(24)] * (sign*10) + 3
            y = np.r_[np.zeros(6), 0, 1, 4, 6, 9, 11, 10.5, np.full(17, 10)]*sign + 3
            out = metrics(t, ref, y, np.zeros(len(t)))
            for key, expected in dict(step=.6, Tr=.3, Tp=.5, Mp=10, Ts=.7, steady_error=0).items():
                self.assertAlmostEqual(out[key], expected)
            self.assertFalse(out["warnings"])
            late = metrics(t, ref, y + .2, np.zeros(len(t)))
            self.assertAlmostEqual(late["steady_error"], -.2)
            sparse = metrics(t, ref, ref, np.zeros(len(t)))
            self.assertIn("采样过稀", sparse["warnings"][0])
            self.assertNotIn("Tr", sparse)
            multi = metrics(t, np.r_[ref[:20], np.ones(10)], y, np.zeros(len(t)))
            self.assertIn("多次", multi["warnings"][0])
            y[-1] += 1
            self.assertIn("尚未稳定", metrics(t, ref, y, np.zeros(len(t)))["warnings"][0])

    def test_tracking_nonuniform_intervals_and_gap(self):
        result = metrics([0, .1, .25, 2, 2.1], [1, 2, 3, 4, 5], [1, 1, 1, 1, 1], [0]*5)
        for key, expected in dict(RMSE=np.sqrt(6), maximum=4, gaps=1, IAE=.625, ISE=1.675).items():
            self.assertAlmostEqual(result[key], expected)
        self.assertNotIn("Ts", result)

    def test_paged_csv_reference_validity(self):
        path = self.root / "raw.csv"
        writer = TrendCsv(path)
        for i in range(850):
            sample = speed_sample(i, 1, 0)
            if i == 410:
                sample["reference_permitted"] = False
            if i == 415:
                sample["mode"] = 3
            writer.append(sample)
            if i == 405:
                writer.append(sample)
        writer.close()
        before = path.read_bytes()
        result = analyze(path, "速度", 39, 83)
        self.assertEqual(result["samples"], 439)
        self.assertEqual(result["gaps"], 2)
        self.assertAlmostEqual(result["integrated_s"], 43.6)
        self.assertEqual(path.read_bytes(), before)
        with self.assertRaisesRegex(ValueError, "参考"):
            analyze(path, "速度", 41, 41.05)

    def test_page_boundary_break(self):
        path = self.root / "boundary.csv"
        writer = TrendCsv(path)
        for i in range(405):
            writer.append(dict(speed_sample(i, 1, 0), sample_id=i*500_000 + int(i >= 400)))
        writer.close()
        result = analyze(path, "速度", 39, 41)
        self.assertEqual(result["gaps"], 1)
        self.assertAlmostEqual(result["integrated_s"], 1.3)

    def test_trace_permission_and_position_origin(self):
        path = self.root / "raw.ndjson"
        samples = [dict(speed_sample(i, 1, 0), mode=3, position_valid=True, position_mm=2,
                        position_ref_mm=3, qep_feedback_epoch=9, tick=i*100000, sample_id=i*10000)
                   for i in range(50)]
        header = dict(capture=dict(capture_id=4, count=len(samples), pl_ticks_hz=50_000_000))
        path.write_text("\n".join(map(json.dumps, [header, *samples])), encoding="utf8")
        with self.assertRaisesRegex(ValueError, "零点"):
            analyze(path, "位置", 0, 1)
        self.assertAlmostEqual(analyze(path, "位置", 0, 1, zero=9)["IAE"], .098)
        with self.assertRaisesRegex(ValueError, "有效参考"):
            analyze(path, "速度", 0, 1)

    def test_collision_and_write_failure(self):
        self.assertFalse(discover(self.root)[0])
        args = (self.root, "06_速度环实验", "速度/阶跃", "PC 趋势")
        p, _ = reserve(*args, {})
        p.write_bytes(b"original")
        q, _ = reserve(*args, {})
        self.assertTrue(p.parent.name.endswith("_001"))
        self.assertTrue(q.parent.name.endswith("_002"))
        with self.assertRaises(OSError):
            reserve(p, *args[1:], {})
        self.assertEqual(p.read_bytes(), b"original")


if __name__ == "__main__":
    unittest.main()
