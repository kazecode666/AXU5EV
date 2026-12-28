"""Synthetic archived PC trend, no live transport, no verified calibration file."""
from copy import deepcopy
from pathlib import Path
import unittest
from unittest.mock import patch
from uuid import uuid4

from test_ch5 import device
from test_e42_recording import sample
from test_motor_control_studio import QApplication, QSettings, ROOT, Studio, until
from scripts.motor_control_studio.archive import write_manifest
from scripts.motor_control_studio.ch5 import P3, fit
from scripts.motor_control_studio.ch5_trend import has_points, recover_trend
from scripts.motor_control_studio.ch5_window import stats
from scripts.motor_control_studio.e42_recording import Evidence
from scripts.motor_control_studio.telemetry import TrendCsv


class Ch5Trend(unittest.TestCase):
    def setUp(self):
        self.root = ROOT / ".runtime/e4/ch5_tests" / uuid4().hex
        folder = self.root / "11_零偏校准" / "模拟三点_001"
        folder.mkdir(parents=True)
        self.path = folder / "trend.csv"
        writer = TrendCsv(self.path, e4=True)
        identity = device()
        evidence = Evidence(identity)
        windows = []
        try:
            for i, (volts, raw, count) in enumerate((("24", 7864, 6), ("36", 11796, 10), ("48", 15729, 10))):
                samples = []
                for j in range(count):
                    row = sample(1 + 10*i+j, calibrated=True)
                    row["e4"].update(first_reason=0, reset_epoch=0, bus_version=0, bus_pending=0,
                                     bus_gain_q24=0, flags=32768 | 8192 | 64 | 32 | 3, drive_status=161, target=1)
                    row["adc_lanes"][4].update(raw=raw, active_version=0, sample_version=0)
                    row.update(valid_mask=39, vdc_v=None, foc_vdc_v=None, foc_vdc_valid=False)
                    writer.append(row)
                    samples.append(row)
                w = stats(samples, identity, record=folder.name, measurement=P3)
                w.update(voltage_v=volts, chain="", meter_range="", fluctuation_v="")
                evidence.event("ch5_point", index=i, measurement=P3, voltage_v=volts, window=w)
                windows.append(w)
        finally:
            writer.close()
        self.pairs = [[w["voltage_v"], w["mean"]] for w in windows]
        preview = fit(self.pairs, False, windows=windows, measurement=P3)
        preview.update(reasons=["缺少有效仪表不确定度"], gain_q24=123, eligible=False)
        evidence.event("ch5_preview", preview=preview)
        self.record = dict(schema=1, category="零偏校准", name=folder.name, time="2026-01-01 12:00:00",
                           note="", events=[], source="PC 趋势", raw="trend.csv", state="已保存",
                           file=[self.path.stat().st_size, self.path.stat().st_mtime_ns],
                           device=identity, e42=evidence.report)
        write_manifest(folder, self.record)

    def test_reopen_studio_without_a_device(self):
        app = QApplication.instance() or QApplication([])
        settings = QSettings(str(self.root / "isolated.ini"), QSettings.Format.IniFormat)
        settings.setValue("experimentRoot", str(self.root))
        original = (self.path.parent / "experiment.json").read_bytes()
        for _ in range(2):
            with patch("scripts.motor_control_studio.window.QSettings", return_value=settings):
                w = Studio("127.0.0.1")
            w.show()
            w.go_task(1)
            until(lambda: not w.library.jobs.pending)
            f = w.an706_panel.bus
            f.list_trends()
            choice, = f.trends.actions()
            self.assertEqual(choice.text(), self.path.parent.name)
            choice.trigger()
            self.assertFalse(f.reviewed.isEnabled())
            until(lambda: not w.library.jobs.pending)
            self.assertIn("未应用", f.persist.text())
            self.assertEqual([p["n"] for p in f.windows], [6, 10, 10])
            self.assertEqual(f.measurement.currentData(), P3)
            self.assertEqual(f.evaluate()["pairs"], self.pairs)
            self.assertIn("G24 51202", f.preview.text())
            self.assertFalse(w.worker or f.draft or f.apply.isEnabled() or f.reviewed.isChecked())
            self.assertFalse(any(b.isEnabled() for b in (f.enter_mode, f.request_relay, f.confirm_contact, f.exit_mode)))
            choice.trigger()
            f.inputs[0][0].setText("25")
            until(lambda: not w.library.jobs.pending)
            self.assertIn("未覆盖", f.persist.text())
            self.assertFalse(f.windows[0] or f.draft)
            w.close()
            app.processEvents()
        self.assertEqual(original, (self.path.parent / "experiment.json").read_bytes())
        self.assertFalse((self.root / "CH5标定").exists())

    def test_recalculate_without_carrying_permissions_or_stale_fields(self):
        events = self.record["e42"]["events"]
        for subset in (events, events[:3], events[3:]):
            self.record["e42"]["events"] = subset
            subset[0].pop("voltage_v", None)
            self.assertTrue(has_points(self.record))
            write_manifest(self.path.parent, self.record)
            r = recover_trend(self.path, dict(device(), boot=8, net_boot=9), "")
            self.assertEqual(r["pairs"], self.pairs)
            self.assertEqual((r["gain_q24"], r["bias_q16"]), (51202, 0))
            self.assertFalse(r["eligible"] or r["reviewed"])
            self.assertNotIn("meter_range", r["windows"][0])

    def test_conflicting_evidence_and_different_hardware(self):
        for identity, chain in ((device(), "另一测量链"), (dict(device(), u_q24=1), ""),
                                (dict(device(), a53_commit="b"*40, r5_commit="b"*40, firmware_commit="b"*40), "")):
            with self.assertRaises(ValueError):
                recover_trend(self.path, identity, chain)
        for key, bad in (("flags", 8195), ("n", 10), ("last_tick", 234), ("voltage_v", "24.1"),
                         ("clipped", 1), ("firmware_commit", "b"*40)):
            record = deepcopy(self.record)
            record["e42"]["events"][0]["window"][key] = bad
            write_manifest(self.path.parent, record)
            with self.subTest(key=key), self.assertRaises(ValueError):
                recover_trend(self.path, {}, "")
