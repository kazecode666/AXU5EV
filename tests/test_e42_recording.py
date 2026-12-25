"""E4-2 traceability on the existing PC trend and archive. No connection."""

import csv
import json
import os
from pathlib import Path
import sys
import unittest
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from scripts.motor_control_client import Action, Mode
from scripts.motor_control_studio.charts import Charts
from scripts.motor_control_studio.e42_recording import Evidence, summary
from scripts.motor_control_studio.telemetry import TrendCsv, bus_valid, foc_bus_valid
from scripts.motor_control_studio.trend_reader import PageStart, read_page


def sample(frame, mask=7, calibrated=False, offset=0):
    ver = 4 if calibrated else 3
    return dict(tick=frame*5000, sample_id=frame*500, r5_frame=frame, groups=7, raw_valid=True,
                active_enable=mask, valid_mask=55, measurement_fault=8, adc_schema=2, adc_quality=0,
                adc_lanes=[dict(active_version=ver, sample_version=ver, bias_q16=32768,
                                raw=raw + offset) for raw in (10, -12, 2, 0, -3656)],
                cal_samples=1024 if calibrated else 0, qep_buffer_requested=True,
                qep_feedback_qualified=True, current_valid=True, position_valid=True,
                speed_valid=True, ia_a=.1, ib_a=-.12, ic_a=.02, current_sum_a=0,
                vdc_v=48, foc_vdc_valid=True, foc_vdc_v=48,
                e4=dict(state=1, flags=4096 | 512 | (3 if calibrated else 1),
                        cal_version=ver if calibrated else 0, drive_status=0))


class Recording(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.root = ROOT / ".runtime/e4/app3/records" / uuid.uuid4().hex
        cls.root.mkdir(parents=True)
        print("E4 simulated PC trend", cls.root)

    def test_conversion_and_markers(self):
        path = self.root / "trend.csv"
        trend = TrendCsv(path, e4=True)
        evidence = Evidence(dict(boot=7, net_boot=9))
        try:
            for i, row in enumerate((sample(1000, 23), sample(2000), sample(3000, 15),
                                     sample(4000, 31), sample(5000, 23)), 1):
                if i == 4:
                    row["adc_lanes"][4]["sample_version"] -= 1
                if i == 5:
                    row.update(raw_valid=False)
                    evidence.observe("sample_gap", None)
                self.assertEqual(bus_valid(row), i == 1)
                self.assertEqual(foc_bus_valid(row), i == 1)
                evidence.observe("sample", row)
                trend.append(row)
        finally:
            trend.close()
        with path.open(encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual([r["vdc_v [V]"] for r in rows], ["48", "", "", "", ""])
        self.assertEqual([r["foc_vdc_v [V]"] for r in rows], ["48", "", "", "", ""])
        self.assertEqual([r["vdc_v_valid"] for r in rows], ["1", "0", "0", "0", "0"])
        self.assertEqual(rows[1]["adc_ch5_raw [count]"], "-3656")
        self.assertEqual(float(rows[1]["adc_ch5_input_v [V]"]), -3656*10/65536)
        self.assertEqual(rows[1]["e4_ch5_foc_valid"], "False")
        self.assertEqual(rows[1]["e4_precharged"], "False")
        self.assertEqual(rows[-1]["adc_ch5_raw [count]"], "")
        charts = Charts()
        self.addCleanup(charts.close)
        page, _ = read_page(path, PageStart())
        self.assertIsNone(page[1][1]["vdc_v"])
        self.assertIn("采样中断", page[-1][1]["e4_events"])
        charts.show_rows(page)
        self.assertTrue(any("采样中断" in e for _, _, e in charts.event_lines))
        charts.show_rows(())
        self.assertFalse(charts.event_lines)
        self.assertIsNone(bus_valid({}))
        self.assertIn("未知", "\n".join(summary(dict(device=dict(e4_schema=2)))))

    def test_phases_and_stop(self):
        e = Evidence(dict(boot=7, net_boot=9))
        reply = dict(decision=0, r5_frame=900, e4=dict(flags=4096 | 512))
        e.observe("reply", (Action.CAUSE_CLEARED, reply, Mode.IDLE, 19, {"position_mm": 13}))
        self.assertIsNone(e.report["fault_i_observation"])
        for f in range(1, 5):
            e.observe("sample", sample(f * 1000, calibrated=f >= 3, offset=f % 2))
        report = e.report
        self.assertEqual([r["kind"] for r in report["events"]][:3],
                         ["receipt", "pl_reset_ack", "healthy_after_reset"])
        self.assertEqual([w["stage"] for w in report["phase_windows"]], ["before", "after"])
        before, after = report["phase_windows"]
        self.assertEqual(before["pc"]["adc_ch1_raw"]["mean"], 10.5)
        self.assertEqual(before["pc"]["adc_ch1_raw"]["sigma"], .5)
        self.assertEqual(after["pc"]["current_sum_a"]["mean"], 0)
        self.assertEqual(after["cal_samples"], 1024)
        self.assertEqual(after["bias_count"], [.5, .5, .5])
        self.assertEqual(after["pc"]["ia_a"]["n"], 2)
        e.observe("reply", (Action.STOP, dict(decision=0, r5_frame=4999, receipt_tick=4999*5000),
                            Mode.IDLE, 0, {}))
        for frame in (5000, 5001):
            s = sample(frame)
            s.update(e4=dict(state=0, flags=0, drive_status=0), qep_buffer_requested=False, measurement_fault=0)
            e.observe("sample", s)
            self.assertEqual(report["stop_checks"][0]["fresh_sample"] is None, frame == 5000)
        self.assertTrue(report["stop_checks"][0]["fresh_sample"]["idle_readback"])
        json.dumps(report, allow_nan=False)

    def test_diagnostic_endpoints(self):
        e = Evidence(dict(boot=7, net_boot=9))
        for i, boot in enumerate((7, 7, 8, 7)):
            e.observe("diagnostics", dict(boot=boot, net_boot=9, status=64, diagnostic_epoch=0x41374301,
                      words=[0x41374331, 2], rt_tick=i*5000, rt_sample_id=i*500,
                      irq_frames=i, exact_ack_count=i, commits=0, overruns=8, rejects=1))
        rows = e.report["diagnostics"]
        self.assertIsNone(rows[0]["delta"])
        self.assertEqual(rows[1]["delta"], dict(irq_frames=1, exact_ack_count=1, commits=0, overruns=0, rejects=0))
        self.assertIsNone(rows[2]["delta"])
        self.assertIsNone(rows[3]["delta"])


if __name__ == "__main__":
    unittest.main()
