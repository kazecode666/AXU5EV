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

from test_e42_stop import ACK, BOOTS, REQUEST, SAMPLE, STATUS
from scripts.motor_control_client import Action, Mode
from scripts.motor_control_studio.an706_panel import AppliedConfig, An706Panel, CAL_DONE
from scripts.motor_control_studio.charts import Charts
from scripts.motor_control_studio.e4 import FeedbackGate
from scripts.motor_control_studio.e42_recording import Evidence, summary
from scripts.motor_control_studio.telemetry import TrendCsv, bus_valid, foc_bus_valid
from scripts.motor_control_studio.trend_reader import PageStart, read_page


def sample(frame, mask=7, calibrated=False, offset=0):
    ver = 4 if calibrated else 3
    return dict(reference_permitted=False, tick=frame*5000, sample_id=frame*500, r5_frame=frame, groups=7, raw_valid=True,
                active_enable=mask, valid_mask=55, measurement_fault=8, adc_schema=2, adc_quality=CAL_DONE if calibrated else 0,
                qep_feedback_epoch=9, gain_source="nominal",
                adc_lanes=[dict(active_version=ver, sample_version=ver, bias_q16=32768,
                                raw=raw + offset) for raw in (10, -12, 2, 0, -3656)],
                cal_samples=1024 if calibrated else 0, qep_buffer_requested=True,
                qep_feedback_qualified=True, current_valid=True, position_valid=True,
                speed_valid=True, ia_a=.1, ib_a=-.12, ic_a=.02, current_sum_a=0,
                vdc_v=48, foc_vdc_valid=True, foc_vdc_v=48,
                e4=dict(state=1, target=0, flags=4096 | 512 | (3 if calibrated else 1),
                        cal_version=ver if calibrated else 0, drive_status=0))


class Recording(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.root = ROOT / ".runtime/e4/unified_records" / uuid.uuid4().hex
        cls.root.mkdir(parents=True)
        print("E4 simulated PC trend", cls.root)

    def test_ch5_fit(self):
        from decimal import Decimal
        from scripts.motor_control_studio.ch5 import fit, quantize
        for n in (-3, -2, 2, 3):
            self.assertEqual(quantize((Decimal(n)+Decimal(".5")) / 65536, 16), n + n % 2)
        points = [["5", "1738.4"], ["30", "9930.4"], ["49", "16156.32"]]
        result = fit(points, False, "simulated")
        self.assertEqual((result["gain_q24"], result["bias_q16"]), (51200, 100 << 16))
        self.assertEqual(Decimal(result["check_error_v"]), 0)
        for bad in (points[:2]+[points[1]], points[:2]+[["49","17156.16"]],
                    [["0","100"]]+points[1:], [["5","2800"]]+points[1:],
                    [["5","-32768"]]+points[1:]):
            try:
                v = fit(bad, False, "simulated")
            except ValueError:
                continue  # No usable line through the first two samples.
            self.assertFalse(v["eligible"])
            self.assertTrue(any("增益" in reason or "偏差" in reason or "重复" in reason
                                for reason in v["reasons"]))

    def test_offline_ch5_preview_never_writes(self):
        from test_ch5 import PAIRS
        requests = []
        panel = An706Panel(lambda *args: requests.append(args))
        self.addCleanup(panel.close)
        form = panel.bus
        for i, (u, n) in enumerate(PAIRS):
            form.inputs[i][0].setText(u)
            form.inputs[i][1].setText(n)
            if i == 1:
                form.compute.click()
                self.assertIn("待独立复核", form.result.text())
        form.compute.click()
        self.assertIn("B16 6569984 · G24 51200", form.calculation.text())
        self.assertIn("缺少同窗统计", form.calculation.text())
        form.inputs[1][0].setText("37.51")
        form.compute.click()
        self.assertIn("仅预览", form.result.text())
        self.assertIn("51220", form.calculation.text())
        self.assertIn("量化复核", form.calculation.text())
        form.apply.click()
        self.assertFalse(requests or form.draft or form.apply.isEnabled())

    def test_ch5_failed_retake_cannot_pair_new_voltage_with_old_window(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from test_ch5 import device, sample as raw
        from scripts.motor_control_studio.ch5_store import load_calibration, save_calibration

        requests = []
        panel = An706Panel(lambda *args: requests.append(args))
        self.addCleanup(panel.close)
        form = panel.bus
        form.studio = SimpleNamespace(e4=SimpleNamespace(active=False, pending=None), trend_file=None)
        form.measurement.setCurrentIndex(0)
        form.chain.setText("模拟 A")

        def collect(i, volts, code):
            form.inputs[i][0].setText(volts)
            samples = [raw(i*10+j, code) for j in range(3)]
            with patch("scripts.motor_control_studio.ch5_form.selection", return_value=(samples, device(), "模拟窗")):
                form.capture(i)
            self.assertEqual(form.windows[i]["mean"], str(code))

        for i, (volts, code) in enumerate((("24", 7864), ("36", 11796), ("48", 15729))):
            collect(i, volts, code)
        form.reviewed.setChecked(True)
        self.assertTrue(form.evaluate()["eligible"])
        old = list(form.windows)
        form.inputs[2][0].setText("48.015625")
        self.assertFalse(form.reviewed.isChecked())
        self.assertIsNone(form.windows[2])
        form.capture(2, live=True)  # no trend, failed recapture
        self.assertIn("待采集", form.result.text())
        self.assertEqual(form.inputs[2][1].text(), "")
        self.assertEqual(form.windows[:2], old[:2])
        form.inputs[2][1].setText("15729")  # even manually restoring the old code is preview only
        form.reviewed.setChecked(True)
        bad = form.evaluate()
        self.assertFalse(bad["eligible"])
        with self.assertRaises(ValueError):
            save_calibration(self.root, bad, device(), "模拟 A")
        with self.assertRaises(ValueError):
            load_calibration(self.root, device(), "模拟 A")
        form.compute.click()
        form.apply.click()
        self.assertFalse(requests or form.draft)
        collect(2, "48.015625", 15733)
        form.reviewed.setChecked(True)
        recovered = form.evaluate()
        self.assertTrue(recovered["eligible"], recovered["reasons"])
        save_calibration(self.root, recovered, device(), "模拟 A")
        record = load_calibration(self.root, device(), "模拟 A")
        self.assertEqual(record["pairs"][2], ["48.015625", "15733"])
        self.assertEqual(record["gain_q24"], 51202)
        form.inputs[2][0].setText("48.1")
        self.assertIsNone(form.windows[2])
        self.assertEqual(form.windows[:2], old[:2])
        form.capture(1, live=True)  # same voltage, but the request failed
        self.assertIsNone(form.windows[1])
        self.assertEqual(form.windows[0], old[0])
        form.chain.setText("模拟 B")
        self.assertFalse(any(form.windows))

    def test_ch5_duplicate_csv_provenance(self):
        from copy import deepcopy
        from test_ch5 import interval
        rows = [sample(i, calibrated=True) for i in range(1, 402)]
        for row in rows:
            row["e4"].update(first_reason=0, reset_epoch=0, bus_version=0, bus_pending=0)
        rows[398]["adc_lanes"][4]["raw"] += 2
        for kind in ("same", "multiple", "changed", "clipped", "event", "late_event", "same_id", "same_tick"):
            with self.subTest(kind=kind):
                duplicate = deepcopy(rows[399])
                if kind in ("changed", "clipped"):
                    duplicate["adc_lanes"][4]["raw"] = 32767 if kind == "clipped" else -3655
                elif kind in ("event", "late_event"):
                    duplicate["e4_events"] = "STOP"
                elif kind == "same_id":
                    duplicate["tick"] += 1
                elif kind == "same_tick":
                    duplicate["sample_id"] += 1
                repeats = ([rows[399], duplicate, rows[399]] if kind in ("multiple", "late_event")
                           else [duplicate])
                trend = TrendCsv(self.root / f"ch5_{kind}.csv", e4=True)
                try:
                    for row in (*rows[:400], *repeats, rows[400]):
                        trend.append(row)
                finally:
                    trend.close()

                # Check the very same selection before the operator opens page two.
                whole, end = read_page(trend.path, PageStart(), limit=500)
                self.assertIsNone(end)
                first, following = read_page(trend.path, PageStart())
                self.assertEqual((len(whole), len(first)), (401, 400))
                for selection in (whole[398:400], first[-2:]):
                    points = [s for _, s in selection]
                    if kind in ("same", "multiple"):
                        v = interval(points)
                        self.assertEqual((v["n"], v["observed"], v["duplicates"], v["mean"], v["valid_rate"]),
                                         (2, 2, len(repeats), "-3655", 1.0))
                        self.assertFalse(v["reasons"])
                    else:
                        with self.assertRaisesRegex(ValueError, "重复帧"):
                            interval(points)
                self.assertEqual(first[-1][1]["ch5_duplicates"], len(repeats))
                second, end = read_page(trend.path, following)
                self.assertIsNone(end)
                self.assertEqual([s["tick"] for _, s in second], [rows[400]["tick"]])
                self.assertEqual(first + second, whole)

    def test_ch5_reply_session_and_readback(self):
        from copy import deepcopy
        from types import SimpleNamespace
        from scripts.motor_control_studio.an706_panel import Operation
        from scripts.motor_control_studio.e42_recording import BusCheck
        a = An706Panel(lambda *args: None)
        self.addCleanup(a.close)
        a.e4 = True
        cfg = AppliedConfig(23, 3, (32768,) * 5, 9, 4, 5, {"gain_q24": 51202}, (7, 9))
        ack = dict(boot=7, net_boot=9, submitted=True, version=5, mask=23, r5_frame=10, receipt_tick=50000)
        for mismatch in (dict(net_boot=10), dict(boot=6), dict(version=6), dict(mask=7), dict(submitted=False), {}):
            a.operation = Operation("an706-bus", 12, 0, version=5, mask=23, config=cfg)
            a.receipt(12, "an706-bus", dict(ack, **mismatch))
            self.assertEqual(a.operation is None, bool(mismatch))
        voltage = 4096.5*51202/2**24
        row = dict(sample(12, 23, True), boot=7, net_boot=9, vdc_v=voltage, foc_vdc_v=voltage)
        row["e4"].update(flags=12811, bus_version=5, bus_pending=0, first_reason=0, bus_gain_q24=51202,
                         sample_bus_valid=True)
        row["adc_lanes"][4].update(active_version=5, sample_version=5, raw=4097)
        self.assertEqual(a.verified_for(row), cfg)
        capture = SimpleNamespace(evidence=Evidence(dict(boot=7, net_boot=9)))
        check = BusCheck(capture, a.operation, (5, 23, 32768, 51202))
        check.finish("verified", "已回读", row)
        self.assertEqual(check.record["sample"]["bus_gain_q24"], 51202)
        self.assertEqual(check.record["sample"]["foc_vdc_v"], voltage)
        self.assertIn("B16 32768 · G24 51202", "\n".join(summary(dict(e42=capture.evidence.report))))
        invalid = deepcopy(row)
        invalid.update(valid_mask=39, vdc_v=None, foc_vdc_valid=False, foc_vdc_v=None)
        invalid["adc_lanes"][4]["raw"] = 0  # −0.5 count, still a valid coefficient readback.
        self.assertIsNone(a.verified_for(dict(row, e4=dict(row["e4"], sample_bus_valid=None))))
        invalid["e4"]["flags"] &= ~8
        invalid["e4"]["sample_bus_valid"] = False
        self.assertEqual(a.verified_for(invalid), cfg)
        for point in (row, invalid):
            for gain in (0, 51200, None):
                self.assertIsNone(a.verified_for(dict(point, e4=dict(point["e4"], bus_gain_q24=gain))))
        for changes in (dict(foc_vdc_v=48), dict(vdc_v=4096.5*51200/2**24), dict(net_boot=10), dict(boot=8), dict(tick=59999), dict(r5_frame=10),
                        dict(valid_mask=39), dict(cal_samples=0), dict(vdc_v=0), dict(vdc_v=None),
                        dict(current_valid=False), dict(active_enable=31), dict(reference_permitted=True)):
            self.assertIsNone(a.verified_for(dict(row, **changes)), changes)
        # The sum is diagnostic. The valid mask and actual sample quality remain mandatory.
        for value in (None, .100, .101, -.101, .2, .2, -.2):
            self.assertEqual(a.verified_for(dict(row, current_sum_a=value)), cfg)
        for i in (0, 4):
            for field in ("bias_q16", "sample_version", "active_version"):
                bad = deepcopy(row)
                bad["adc_lanes"][i][field] += 1
                self.assertIsNone(a.verified_for(bad))
        a.invalidate_config()
        self.assertIsNone(a.verified_for(row))

    def test_ch5_replay_distinguishes_p3_from_released_feedback(self):
        from test_ch5 import device
        from scripts.motor_control_studio.ch5 import DCIN, P3
        from scripts.motor_control_studio.ch5_window import stats

        evidence = Evidence(BOOTS)
        writer = TrendCsv(self.root / "ch5_feedback_and_relay.csv", e4=True)
        config = AppliedConfig(7, 3, (32768,) * 5, 9, 4)
        sums = [.101, .2, .2, -.2, -.2, -.101]
        try:
            for i, value in enumerate(sums, 1):
                row = sample(i, calibrated=True)
                row.update(current_sum_a=value, ia_a=value+.10)
                row["e4"].update(first_reason=0, reset_epoch=0, bus_version=0, bus_pending=0,
                                 flags=8192 | 3, drive_status=32)
                if i > 3:
                    row["e4"].update(flags=8192 | 3 | 32768 | 32 | 64, drive_status=33, target=1)
                evidence.observe("sample", row, config)
                writer.append(row)
        finally:
            writer.close()
        self.assertEqual(len(evidence.report["phase_windows"]), 1)
        feedback = evidence.report["phase_windows"][0]
        self.assertEqual(feedback["pc"]["current_sum_a"]["max"], .2)
        self.assertEqual(feedback["observations"], 3)
        with writer.path.open(encoding="utf-8-sig") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual([r["e4_ch5_manual_permit"] for r in rows], [""] * 3 + ["True"] * 3)
        self.assertEqual([r["e4_precharged"] for r in rows], ["False"] * 3 + [""] * 3)
        points = [row for _, row in read_page(writer.path, PageStart())[0]]
        self.assertEqual([row["current_sum_a"] for row in points], sums)
        for measurement, part in ((DCIN, points[:3]), (P3, points[3:])):
            window = stats(part, device(), record="模拟", measurement=measurement)
            self.assertFalse(window["reasons"])
            self.assertEqual(window["measurement"], measurement)
        with self.assertRaisesRegex(ValueError, "P3"):
            stats(points[:3], device(), record="模拟", measurement=P3)

    def test_ch5_summary_keeps_origin_and_distinguishes_requests(self):
        from types import SimpleNamespace
        from scripts.motor_control_studio.ch5 import P3
        from scripts.motor_control_studio.experiments import Experiments
        pc = SimpleNamespace(evidence=Evidence(BOOTS), duration=None)
        view = SimpleNamespace(pc=pc, trace=None)
        for action in (Action.CH5_ENTER, Action.CH5_RELAY, Action.CONTACT, Action.CH5_EXIT):
            if action == Action.CH5_RELAY:
                Experiments.ch5_event(view, "ch5_manual_request", cal_version=5)
            Experiments.observe_packet(view, "reply", (action, dict(decision=0, r5_frame=20), 0, 5, {}))
            if action in (Action.CH5_RELAY, Action.CH5_EXIT):
                row = sample(20 + int(action))
                if action == Action.CH5_RELAY:
                    row["e4"].update(target=1, drive_status=33, flags=32768 | 32 | 3)
                pc.evidence.observe("sample", row)
        origin = dict(measurement=P3, chain="模拟链路", source="原记录")
        Experiments.ch5_event(view, "ch5_point", index=2, measurement=P3, voltage_v="48.02",
                              window=dict(mean="15736", n=6, record="原记录", first_tick=1, last_tick=6))
        Experiments.ch5_event(view, "ch5_preview", preview=dict(origin, adc_range="AN706 CH5 ±5 V"))
        Experiments.ch5_event(view, "ch5_saved", record="模拟标定.json", **origin)
        Experiments.ch5_event(view, "ch5_reuse", **origin)
        detail = "\n".join(summary(dict(e42=pc.evidence.report)))
        for text in ("手动请求继电器吸合 · 人工确认预充 · 三相校准 #5", "RELCON 逻辑回读 1", "RELCON 逻辑回读 0",
                     "请求继电器吸合 · 受理", "触点确认 · 受理", "退出独立标定", "独立复核", "48.02 V",
                     "15736 count", P3, "AN706 CH5 ±5 V", "模拟链路", "模拟标定.json", "载入复核（未应用）", "原记录"):
            self.assertIn(text, detail)
        self.assertNotIn("电容侧", detail)

    def test_sidecar(self):
        from types import SimpleNamespace
        from scripts.motor_control_studio.experiments import Experiments
        def capture():
            return SimpleNamespace(time=7, duration=None, evidence=Evidence(BOOTS))
        pc, trace = capture(), capture()
        view = SimpleNamespace(pc=pc, trace=trace, w=SimpleNamespace(
            an706_panel=SimpleNamespace(verified_for=lambda _: None)))
        for action in (Action.PREPARE, Action.RELAY, Action.CONTACT):
            Experiments.observe_packet(view, "reply", (action, dict(decision=0, r5_frame=20),
                                       0, 5, {}))
        row = sample(25)
        Experiments.observe_packet(view, "sample", row)
        self.assertEqual(row["e4_events"].count("继电器吸合请求已受理"), 1)
        for cap in (pc, trace):
            data = cap.evidence.report
            self.assertEqual(len([e for e in data["events"] if e["kind"] == "receipt"]), 3)
            detail = "\n".join(summary(dict(e42=data)))
            self.assertIn("请求继电器吸合 · 受理", detail)
            self.assertNotIn("电容侧", detail)
            self.assertIn("触点确认 · 受理", detail)
        trace.duration = 2
        Experiments.observe_packet(view, "sample_gap", None)
        self.assertEqual(len(pc.evidence.report["events"]), 1 + len(trace.evidence.report["events"]))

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
        self.assertIn("未知", "\n".join(summary(dict(device=dict(e4_schema=3)))))

    def test_phases_and_reset_receipt_first(self):
        e = Evidence(dict(boot=7, net_boot=9))
        reply = dict(decision=0, r5_frame=900, e4=dict(state=1, flags=4096 | 512))
        e.observe("reply", (Action.CAUSE_CLEARED, reply, Mode.IDLE, 19, {"position_mm": 13}))
        self.assertIsNone(e.report["fault_i_observation"])
        for f in range(1, 5):
            config = AppliedConfig(7, 3, (32768,) * 5, 9, 4 if f >= 3 else 0)
            e.observe("sample", sample(f * 1000, calibrated=f >= 3, offset=f % 2), config)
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
        self.assertEqual(report["baseline"]["origin"], "本轮复位回执")
        json.dumps(report, allow_nan=False)

    def test_feedback_windows_end_before_power(self):
        evidence = Evidence(BOOTS)
        path = self.root / "zero_to_run.csv"
        writer = TrendCsv(path, e4=True)
        try:
            for i, state in enumerate((1, 1, 1, 1, 1, 1, 3, 7, 9, 10, 8, 10, 0), 1):
                mask = 7 if i <= 4 else 23
                config = AppliedConfig(mask, 3, (32768,)*5, 9, 4 if i>2 else 0, 5 if i>4 else 0)
                row = sample(i, mask, i>2)
                if i>4:
                    row["adc_lanes"][4].update(active_version=5, sample_version=5)
                    row["e4"]["bus_version"] = 5
                drive = {1:16, 3:48, 7:63, 9:63, 8:49, 10:51, 0:0}[state]
                row["e4"].update(state=state, drive_status=drive, target=drive & 7)
                row.update(ia_a=(0.0625 if i%2 else -0.0625) if i<=6 else 1.25,
                           reference_permitted=state in (7, 9))
                if state not in (0, 1):
                    self.assertTrue(config.matches(row))
                evidence.observe("sample", row, config)
                writer.append(row)
                if i == 6:
                    baseline = json.dumps(evidence.report["phase_windows"])
        finally:
            writer.close()
        archive = path.with_name("experiment.json")
        archive.write_text(json.dumps(dict(e42=evidence.report), allow_nan=False), encoding="utf8")
        saved = json.loads(archive.read_bytes())
        windows = saved["e42"]["phase_windows"]
        self.assertEqual(json.dumps(windows), baseline)
        self.assertEqual([w["origin"] for w in windows], ["配置生效", "校准生效", "CH5 更新"])
        for i, w in enumerate(windows):
            self.assertEqual((w["observations"], w["first_tick"], w["last_tick"]),
                             (2, 5000+i*10000, 10000+i*10000))
            stat = w["pc"]["ia_a"]
            self.assertEqual((stat["n"], stat["mean"], stat["sigma"], stat["peak_to_peak"]), (2, 0, .0625, .125))
        self.assertIn("PC 观测 2 帧", "\n".join(summary(saved)))
        page = read_page(path, PageStart())[0]
        self.assertEqual([x["e4"]["state"] for _, x in page[6:]], [3,7,9,10,8,10,0])
        self.assertEqual(page[8][1]["ia_a"], 1.25)
        print("PASS zero windows before/after/bus", [(w["first_tick"], w["last_tick"], w["pc"]["ia_a"])
                                                       for w in windows], "RUN replay", page[8][1]["ia_a"])
        for bad in (dict(drive_status=49), dict(target=1), dict(drive_status=80)):
            row = sample(14, calibrated=True)
            row["e4"].update(bad)
            other = Evidence(BOOTS)
            other.observe("sample", row, AppliedConfig(7,3,(32768,)*5,9,4))
            self.assertFalse(other.report["phase_windows"])

    def test_first_fault_preserves_stage_and_signed_sum(self):
        from scripts.motor_control_studio.e4 import first_fault
        e = dict(first_sample=3260384500, first_reason=20, first_peak_q24=652633,
                 first_current_valid=1, first_i_limit_q24=25165824, first_v_limit_um_s=30000)
        old = first_fault(e)
        self.assertIn("码 20 · 原因未确定", old)
        self.assertIn("i_sum 未知", old)
        self.assertNotIn("校准失败", old)
        e.update(first_state=2, first_detail=11, first_sum_valid=1, first_sum_q24=-2516582)
        self.assertIn("三相零偏校准失败", first_fault(e))
        self.assertIn("-150.00 mA", first_fault(e))
        e.update(first_state=1, first_flags=32768, first_detail=8, first_reason=24,
                 first_sample_flags=7 << 10, first_expected_enable=15)
        self.assertIn("CH5 独立标定", first_fault(e))
        self.assertIn("实际 7 / 期望 15", first_fault(e))
        e.update(first_state=7, first_flags=0, first_reason=13, first_v_limit_um_s=0, first_speed_valid=1, first_speed_um_s=-40000)
        self.assertIn("-40 / 本阶段未启用超速判停", first_fault(e))
        self.assertIn("未知 / 本阶段未启用超速判停", first_fault(dict(e, first_speed_valid=0)))
        path = self.root / "first_frame.csv"
        writer = TrendCsv(path, e4=True)
        row = sample(1)
        row["e4"].update(e)
        row["speed_trip_enabled"] = 0
        row["v_trip"] = 0
        writer.append(row)
        writer.close()
        restored = read_page(path, PageStart())[0][0][1]["e4"]
        self.assertEqual(first_fault(restored), first_fault(e))
        self.assertEqual((restored["speed_trip_enabled"], restored["v_trip"]), (0, 0))
        e.update(first_flags=0, first_reason=25, first_detail=9, first_sum_valid=0)
        self.assertIn("三相采样异常", first_fault(e))
        self.assertNotIn("校准失败", first_fault(e))
        self.assertIn("i_sum 未知", first_fault(e))

    def test_first_current_in_legacy_records(self):
        from scripts.motor_control_studio.e4 import first_fault
        from scripts.motor_control_studio.telemetry import first_peak_q24
        e = dict(first_peak_q24=0, first_sample=500, first_reason=22, first_i_limit_q24=25165824,
                 first_v_limit_um_s=30000, first_speed_valid=0)
        self.assertIn("峰值 / 阈值 未知 /", first_fault(e))
        for bad in (-1, True, 0.5, 2**27, None):
            self.assertIsNone(first_peak_q24(dict(e, first_current_valid=1, first_peak_q24=bad)))
        path = self.root / "legacy.csv"
        writer = TrendCsv(path, e4=True)
        row = sample(1)
        row["e4"].update(e)
        writer.append(row)
        writer.close()
        with path.open(encoding="utf-8-sig") as f:
            old = next(csv.DictReader(f))
        for key in ("e4_first_current_valid", "e4_first_peak_raw_q24"):
            old.pop(key)
        old["e4_first_peak_q24"] = "0"
        with path.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, old)
            writer.writeheader()
            writer.writerow(old)
        restored = read_page(path, PageStart())[0][0][1]["e4"]
        self.assertEqual(restored["first_peak_raw_q24"], 0)
        self.assertIsNone(restored["first_peak_q24"])
        self.assertIn("峰值 / 阈值 未知 /", first_fault(restored))

    def test_short_recovery_between_pc_samples(self):
        low = dict(state=1, flags=0, healthy=0, reset_fault=13, reset_epoch=37)
        gate = FeedbackGate()
        gate.observe(dict(e4=low))
        gate.observe(dict(e4=dict(low, reset_epoch=38)))
        self.assertTrue(gate.blocked)
        gate = FeedbackGate()
        gate.observe(dict(e4=low))
        gate.observe(dict(e4=dict(low, reset_epoch=0, reset_fault=0, healthy=20)))
        self.assertTrue(gate.high_seen)
        self.assertFalse(gate.blocked)
        self.assertIsNone(gate.low_epoch)
        gate.observe(dict(e4=low))
        self.assertTrue(gate.blocked)

    def test_first_high_can_lead_the_raw_sample_by_one_slot(self):
        low = dict(state=1, flags=0, healthy=0, reset_fault=13, reset_epoch=37)
        first = dict(low, reset_fault=0, reset_epoch=0, healthy=1)
        for raw in (0, 4, 13, 14, 15):
            with self.subTest(raw=raw):
                gate, evidence = FeedbackGate(), Evidence(BOOTS)
                if raw == 13:
                    gate.observe(dict(e4=low))
                    evidence.status(dict(e4=low, r5_frame=1))
                lag = dict(e4=first, measurement_fault=raw, qep_buffer_requested=raw >= 8, r5_frame=2)
                gate.observe(lag, sample=True)
                evidence.status(lag)
                if raw in (14, 15):
                    self.assertTrue(gate.blocked)
                    continue
                self.assertFalse(gate.blocked)
                self.assertTrue(gate.high_seen)
                self.assertIsNone(gate.low_epoch)
                self.assertFalse(gate.can_confirm(lag, lag))
                done = dict(lag, measurement_fault=8, qep_buffer_requested=True, r5_frame=3,
                            e4=dict(first, healthy=100, flags=1))
                gate.observe(done, sample=True)
                evidence.status(done)
                self.assertFalse(gate.blocked)
                events = evidence.report["events"]
                if raw == 13:
                    self.assertEqual((events[0]["kind"], events[0]["r5_frame"], events[0]["reset_epoch"]),
                                     ("reset_window_closed", 2, 37))
                self.assertEqual(events[-1]["kind"], "direct_high")
                gate.observe(dict(lag, e4=dict(first, healthy=2)), sample=True)
                self.assertTrue(gate.blocked)

    def test_manual_reset_waits_for_qualified_high(self):
        gate = FeedbackGate()
        gate.reset_sent = gate.reset_accepted = True
        for raw, count, flags in ((8, 0, 4864), (13, 0, 4608), (13, 1, 4608), (8, 100, 4609)):
            row = dict(qep_buffer_requested=True, measurement_fault=raw, e4=dict(
                state=1, healthy=count, flags=flags, reset_epoch=0, reset_fault=0))
            gate.observe(row, sample=True)
            self.assertFalse(gate.blocked)
            self.assertTrue(gate.reset_accepted)
        gate.observe(dict(e4=dict(state=11, first_reason=23)))
        self.assertTrue(gate.blocked)

    def test_feedback_paths_without_reset(self):
        e = Evidence(BOOTS)
        for frame, state, flags, count, epoch in (
                (1, 1, 0, 0, 37), (2, 1, 0, 1, 0), (3, 1, 0, 99, 0), (4, 1, 1, 100, 0),
                (5, 1, 8193, 100, 0), (6, 0, 0, 0, 0), (7, 1, 16385, 100, 0),
                (8, 11, 1024, 0, 0), (9, 0, 0, 0, 0), (10, 1, 1, 100, 0)):
            e.status(dict(r5_frame=frame, e4=dict(state=state, flags=flags, healthy=count,
                                                  reset_fault=13 if epoch else 0, reset_epoch=epoch)))
        events = e.report["events"]
        self.assertEqual([(x["kind"], x["r5_frame"]) for x in events],
                         [("reset_window_closed", 2), ("direct_high", 4), ("reopen_high", 7), ("direct_high", 10)])
        self.assertEqual(events[0]["reset_epoch"], 37)
        self.assertIsNone(e.report["fault_i_observation"])

    def test_no_reset_events_without_receipt(self):
        for initial in (0, 4608, 4609, 1, 16385):
            e = Evidence(BOOTS)
            for frame, flags in enumerate((initial, 4608, 4609, 4609)):
                e.status(dict(r5_frame=frame, e4=dict(state=1, flags=flags)))
            self.assertFalse(e.report["events"])

    def test_history_and_repeated_packets(self):
        def reset_events(evidence):
            return [x["kind"] for x in evidence.report["events"]
                    if x["kind"] in ("pl_reset_ack", "healthy_after_reset")]
        for state, flags in ((0, 4608), (1, 4609)):
            e = Evidence(dict(boot=7, net_boot=9))
            initial = dict(state=state, flags=flags)
            e.observe("status", dict(e4=initial, r5_frame=11))
            self.assertEqual(e.report["baseline"]["flags"], flags)
            self.assertEqual(e.report["baseline"]["r5_frame"], 11)
            self.assertIn("记录开始前已存在", "\n".join(summary(dict(e42=e.report))))
            e.observe("reply", (Action.STOP, dict(decision=0, e4=initial, r5_frame=12), Mode.IDLE, 0, {}))
            for n in (13, 14):
                row = sample(n)
                row["e4"]["flags"] = 1
                e.observe("sample", row)
                self.assertNotIn("PL复位", row.get("e4_events", ""))
            self.assertFalse(reset_events(e))
            self.assertFalse(e.report["phase_windows"])
        e = Evidence(dict(boot=7, net_boot=9))
        e.observe("status", dict(e4=dict(state=1, flags=0), r5_frame=2**32-1))
        row = dict(decision=0, e4=dict(state=1, flags=4608), r5_frame=0)
        e.observe("status", row)
        e.observe("reply", (Action.CAUSE_CLEARED, row, Mode.IDLE, 2, {"position_mm": 13}))
        e.observe("sample", sample(1))
        e.observe("status", row)  # old snapshot cannot rearm the edge
        e.observe("sample", sample(2))
        self.assertEqual(reset_events(e), ["pl_reset_ack", "healthy_after_reset"])

    def test_application_readback_and_invalidation(self):
        a = An706Panel(lambda *args: None)
        self.addCleanup(a.close)
        a.e4 = a.nominal = True
        a.sample = sample(9, 7)
        def request():
            return a.new_operation("an706-config", "test", 3, 7, (32768,)*5)
        ack = dict(gain_source="nominal", version=3, submitted=True, receipt_tick=50000)
        a.receipt(request(), "an706-config", dict(ack, version=4))
        a.update_sample(sample(12, 7))
        self.assertIsNone(a.applied)
        a.receipt(request(), "an706-config", ack)
        a.update_sample(sample(11, 7))  # within two-slot watermark
        self.assertIsNone(a.applied)
        for key in ("active_version", "sample_version", "bias_q16"):
            row = sample(12, 7)
            row["adc_lanes"][2][key] += 1
            a.update_sample(row)
            self.assertIsNone(a.applied)
        row = sample(13, 7)
        row["adc_lanes"][3]["sample_version"] = 0  # disabled CH4
        a.update_sample(row)
        self.assertTrue(a.can_zero(row))
        a.update_sample(sample(14, 15))
        a.update_sample(sample(15, 7))
        self.assertFalse(a.can_zero(a.sample))
        self.assertIsNone(a.applied)
        a.receipt(request(), "an706-config", ack)
        a.update_sample(sample(16, 7))
        self.assertTrue(a.applied)
        ticket = a.new_operation("an706-zero", "test", 4)
        a.receipt(ticket, "an706-zero", dict(submitted=True, version=5, receipt_tick=90000))
        self.assertIsNone(a.applied)
        self.assertIsNone(a.operation)

    def test_window_requires_current_readback(self):
        e = Evidence(dict(boot=7, net_boot=9))
        config = AppliedConfig(31, 3, (32768,) * 5, 9, 4, 5)
        for i, changes in enumerate((dict(cal_samples=1023), dict(valid_mask=7),
                                     dict(current_valid=False), dict(adc_quality=0),
                                     dict(qep_feedback_epoch=10), dict(raw_valid=False), {}), 1):
            row = sample(i, 31, True)
            row["adc_lanes"][3].update(active_version=3, sample_version=3)
            row["adc_lanes"][4].update(active_version=5, sample_version=5)
            row["e4"]["bus_version"] = 5
            row.update(changes)
            e.observe("sample", row, config)
            self.assertEqual(len(e.report["phase_windows"]), int(not changes))
        e.observe("sample_gap", None)
        e.observe("sample", dict(row, tick=40000, r5_frame=8), config)
        self.assertEqual(len(e.report["phase_windows"]), 2)
        e.report["stop_checks"] = [dict(fresh_sample=dict(idle_readback=True))]
        self.assertIn("STOP 逻辑核对 · 未知", "\n".join(summary(dict(e42=e.report))))

    def test_reopen_trend_does_not_reapply_or_recalibrate(self):
        for calibrated in (False, True):
            config = AppliedConfig(7, 3, (32768,) * 5, 9, 4 if calibrated else 0)
            e = Evidence(BOOTS, existing=config)
            for frame in (1, 2, 3):
                s = sample(frame, calibrated=calibrated)
                if frame == 1:
                    s["raw_valid"] = False
                e.observe("sample", s, config)
                if frame == 1:
                    self.assertFalse(e.report["phase_windows"])
                elif frame == 2:
                    self.assertIn("记录前已生效", s["e4_events"])
                    e.observe("sample_gap", None)
                else:
                    self.assertIn("恢复统计", s["e4_events"])
                self.assertNotIn("配置生效", s.get("e4_events", ""))
                self.assertNotIn("校准生效", s.get("e4_events", ""))
            windows = e.report["phase_windows"]
            self.assertEqual([(x["origin"], x["first_tick"]) for x in windows],
                             [("记录前已生效", 10000), ("恢复统计", 15000)])
            self.assertEqual(windows[0]["pc"]["ia_a"]["n"], 1)
            if not calibrated:
                s = sample(4, calibrated=True)
                e.observe("sample", s, AppliedConfig(7, 3, config.biases, 9, 4))
                self.assertIn("校准生效", s["e4_events"])
                self.assertEqual(windows[-1]["first_tick"], s["tick"])

    def test_first_eligible_frame_immediately_followed_by_next_operation(self):
        a = An706Panel(lambda *args: None)
        self.addCleanup(a.close)
        a.e4 = a.nominal = True
        a.sample = sample(5)
        evidence = Evidence(BOOTS)
        for frame, verb in ((10, "an706-config"), (12, "an706-zero")):
            version = 3 if frame == 10 else 4
            ticket = a.new_operation(verb, "test", version, 7, (32768,)*5)
            a.receipt(ticket, verb, dict(gain_source="nominal", version=version,
                                         submitted=True, receipt_tick=(frame-2)*5000))
            s = sample(frame, calibrated=frame == 12)
            evidence.observe("sample", s, a.verified_for(s))
            a.update_sample(s)
            self.assertEqual(a.applied.version, 3)
            self.assertEqual(a.applied.cal_version, 4 if frame == 12 else 0)
        a.start_stop()
        self.assertIsNone(a.applied)
        self.assertEqual([w["stage"] for w in evidence.report["phase_windows"]], ["before", "after"])
        self.assertTrue(all(w["pc"]["adc_ch1_raw"]["n"] == 1 for w in evidence.report["phase_windows"]))

    def test_incomplete_stop_ui_and_archive(self):
        for pending, result, label in ((None, "unknown", "未知"), (True, "conflict", "待查")):
            panel = An706Panel(lambda *args: None)
            self.addCleanup(panel.close)
            panel.e4 = True
            evidence = Evidence(BOOTS)
            def packet(topic, data):
                panel.observe_stop(BOOTS, topic, data)
                evidence.observe(topic, data)
            ticket = panel.start_stop()
            packet("traffic", REQUEST)
            panel.receipt(ticket, "stop", ACK)
            packet("reply", (Action.STOP, ACK, Mode.IDLE, 0, {}))
            s = dict(sample(102), **SAMPLE)
            packet("sample", s)
            panel.update_sample(s)
            self.assertEqual(panel.stop_check.text, "待确认")
            self.assertIn("停机待确认", s["e4_events"])
            if pending:
                packet("status", dict(STATUS, stop_pending=True))
                packet("status", dict(STATUS, id=34, r5_frame=103))
            else:
                panel.operation.deadline = 0
                panel.tick()
                evidence.finish()
            self.assertIn(label, panel.summary.text())
            self.assertIsNotNone(panel.operation)
            saved = json.loads(json.dumps(evidence.report))
            self.assertEqual(saved["stop_checks"][0]["result"], result)
            self.assertIn("STOP 逻辑核对 · " + label, "\n".join(summary(dict(e42=saved))))
            self.assertNotIn("核对通过", str(saved))
            self.assertEqual([x["result"] for x in saved["events"] if x["kind"] == "post_stop"], [result])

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
