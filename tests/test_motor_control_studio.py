"""Exercise actual Studio widgets against the C firmware host loopback."""

import argparse
from contextlib import ExitStack
import csv
import ctypes
import json
import os
from pathlib import Path
import sys
import socket
from threading import Event, Thread
from time import monotonic
import unittest
from unittest.mock import patch
import uuid

from run_motor_control_studio_demo import native_compiler
from test_motor_control_ethernet import Loopback, ROOT, build_fixture

sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt, QSettings, QTimer, QEventLoop
from PySide6.QtGui import QFontDatabase
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox, QScrollArea, QToolButton

from scripts.motor_control_client import Action, Mode
from scripts.motor_control_studio.worker import Connection
from scripts.motor_control_studio import prepare
from scripts.motor_control_studio.gains import gain_preview
from scripts.motor_control_studio.diagnostic_values import counter_deltas, snapshot_fields, stop_reason
from scripts.motor_control_studio.prepare import Candidate
from scripts.motor_control_studio.style import style
from scripts.motor_control_studio.telemetry import SERIES, Timeline, TrendCsv, load_record, measured
from scripts.motor_control_studio.window import ACTION_NAMES, Studio


def until(predicate, seconds=5):
    deadline = monotonic() + seconds
    while not predicate():
        if monotonic() >= deadline:
            raise AssertionError("Studio event did not arrive before timeout")
        # Run the normal Qt dispatcher while the Python worker and loopback
        # server share this process. Keep the original assertion deadline.
        loop = QEventLoop()
        QTimer.singleShot(20, loop.quit)
        loop.exec()


def csv_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


class StudioTests(unittest.TestCase):
    screenshots = None
    candidate_root = ROOT

    @classmethod
    def setUpClass(cls):
        if not hasattr(cls, "compiler"):
            cls.compiler = native_compiler()
            if not cls.compiler:
                raise unittest.SkipTest("native GCC is needed for the Studio loopback")
            cls.output = ROOT / ".runtime/studio" / uuid.uuid4().hex
            cls.output.mkdir(parents=True)
        cls.app = QApplication.instance() or QApplication([])
        # The Qt offscreen platform on Windows has no system font fallback.
        font = Path("C:/Windows/Fonts/msyh.ttc")
        if cls.app.platformName() == "offscreen" and font.is_file():
            QFontDatabase.addApplicationFont(str(font))
        style(cls.app)

    def setUp(self):
        local = QSettings(str(self.output / (self._testMethodName + ".ini")), QSettings.Format.IniFormat)
        local.setValue("experimentRoot", str(self.output / self._testMethodName))
        settings = patch("scripts.motor_control_studio.window.QSettings", return_value=local)
        settings.start()
        self.addCleanup(settings.stop)

    def setup_window(self, board):
        window = Studio("127.0.0.1", board.port, demo_port=board.port)
        window.resize(1366, 768)
        window.show()
        self.addCleanup(self.close_window, window)
        # Let Windows lay out both views before the one-shot fixture tick.
        QApplication.processEvents()
        self.assertIsNone(window.worker)
        self.assertFalse(window.actions[Action.STOP].isEnabled())
        window.connect_button.click()
        try:
            until(lambda: window.control and window.latest)
        except AssertionError:
            print("Startup", window.notice.text(), window.sample_line.text(),
                  list(window.requests)[:4], list(window.requests)[-1:])
            self.close_window(window)
            raise
        return window

    def close_window(self, window):
        window.close()
        until(lambda: window.worker is None)

    def action(self, window, action, decision="已接受"):
        self.assertTrue(window.actions[action].isEnabled(), action)
        window.actions[action].click()
        until(lambda: window.receipt.text().startswith(f"{ACTION_NAMES[action]} · {decision}"))

    def test_a53_stop_receipt(self):
        window = Studio()
        self.addCleanup(window.close)
        panel = window.an706_panel
        ticket = panel.start_stop()
        worker = Connection("127.0.0.1", 5002)
        events = []

        def receive(topic, data):
            events.append(topic)
            if topic == "an706-operation-reply":
                window.on_event(topic, data)
            if topic == "reply":
                worker.submit("disconnect")

        worker.event.connect(receive)
        worker.submit("command", Action.STOP, 0, 0, {}, ticket)
        with patch("scripts.motor_control_studio.worker.ObservedClient") as client:
            client.command.return_value = dict(decision=0, armed=False, drive_status=0, receipt_tick=123,
                                               firmware_request_id=7, accepted_revision=0)
            worker.observe(client, dict(r5_frame=1))
        self.assertEqual(events, ["an706-operation-reply", "reply"])
        self.assertEqual(panel.operation.receipt_tick, 123)
        self.assertFalse(panel.operation.stopped_status)
        panel.update_status(dict(armed=False, stop_pending=False, drive_status=8))
        self.assertFalse(panel.operation.stopped_status)
        panel.update_status(dict(armed=False, stop_pending=False, drive_status=32))
        self.assertTrue(panel.operation.stopped_status)
        sample = dict(tick=123, adc_quality=0, active_enable=0, qep_buffer_requested=False,
                      adc_lanes=[dict(bias_q16=0)] * 5)
        panel.update_sample(sample)
        self.assertIsNotNone(panel.operation)
        panel.update_sample(dict(sample, tick=10123))
        self.assertIsNone(panel.operation)
        self.assertIn("控制器已停止", panel.summary.text())

    def test_a53_read_only(self):
        from scripts.motor_control_studio.parameters import CONFIG
        from scripts.motor_control_studio.worker import RO_ID, check_frame
        info = dict(RO_ID, data_valid=True, protocol=1, schema=1, application_id=0x4158520d,
                    hardware_profile=3, an706_nominal=True, qep_feedback=True, adc_schema=2,
                    pl_interface_id=0x41584205, dq_extension_id=0x41583501, link_mbps=1000,
                    mbdl4_control=True, external_outputs=False, params=CONFIG["fingerprint"],
                    pl_hash=CONFIG["pl_hash"], boot=2, net_boot=3, r5_frame=10)
        for field in ("boot", "net_boot", "r5_frame"):
            with self.assertRaises(ConnectionError):
                check_frame(info, dict(info, r5_frame=11) | {field: 10}, 10)
        window = Studio()
        self.addCleanup(window.close)
        window.on_event("waiting", None)
        self.assertFalse(window.identity)
        window.on_event("connected", info)
        window.on_event("frame", 11)
        self.assertIn("A53_0", window.identity_line.text())
        self.assertTrue(window.actions[Action.STOP].isEnabled())
        self.assertFalse(any(b.isEnabled() for k, b in window.actions.items() if k != Action.STOP))
        window.on_event("invalid", None)
        window.connection_finished()
        self.assertFalse(window.identity)
        self.assertIn("失效", window.identity_line.text())
        for change in ({"pl_interface_id": 1}, {"params": "wrong"}, {"external_outputs": True},
                       {"qep_feedback": False}, {"adc_schema": 1}, {}):
            events = []
            worker = Connection("127.0.0.1", 5002)
            worker.event.connect(lambda k, v: events.append(k))
            with patch("scripts.motor_control_studio.worker.ObservedClient") as factory:
                client = factory.return_value.__enter__.return_value
                client.request.side_effect = [dict(RO_ID, data_valid=False), info | change,
                                              dict(info, r5_frame=11, sample={}), info, info]
                worker.submit("command", Action.START)
                worker.run()
                client.command.assert_not_called()
            self.assertEqual("connected" in events, not change)
            self.assertIn("invalid", events)

    def test_an706_raw_observation_offline(self):
        from scripts.motor_control_studio.telemetry import ADC_SERIES, ADC_VOLTS_PER_COUNT, export_csv
        from scripts.motor_control_studio.trend_reader import PageStart, read_page

        window = Studio("127.0.0.1", 0)
        window.resize(1240, 840)
        window.resize(1366, 768)
        window.show()
        self.addCleanup(self.close_window, window)
        # Let Windows lay out both views before the one-shot fixture tick.
        QApplication.processEvents()
        self.assertIsNone(window.worker)
        if os.environ.get("STUDIO_EXPECTED_DPR"):
            self.assertAlmostEqual(window.devicePixelRatioF(), float(os.environ["STUDIO_EXPECTED_DPR"]))
        sample = dict(tick=100000, sample_id=10000, groups=0, adc_schema=2, raw_valid=True,
                      active_enable=0, valid_mask=0, current_valid=False, position_valid=False, speed_valid=False,
                      adc_lanes=[{"raw": raw} for raw in (-32768, 0, 12, 30, 100)])
        self.assertEqual([measured(sample, line) for line in ADC_SERIES][:7],
                         [-32768, 0, 12, 30, 100, -5.0, 0.0])
        self.assertIsNone(measured(dict(sample, raw_valid=False), ADC_SERIES[0]))
        self.assertIsNone(measured(dict(sample, adc_schema=1), ADC_SERIES[0]))
        self.assertIsNone(measured(dict(sample, adc_lanes=[{"raw": 65535}]), ADC_SERIES[0]))
        next_sample = dict(sample, tick=5100000, sample_id=510000, raw_valid=False)
        last = dict(sample, tick=10100000, sample_id=1010000)
        timeline = Timeline()
        for row in (sample, sample, next_sample, last):
            timeline.append(row)
        self.assertEqual(len(timeline.rows), 3)
        self.assertFalse(timeline.append(dict(last, tick=10105000)))
        window.charts.show_rows(timeline.rows, 10)
        window.charts.set_preset((7,))
        window.charts.stats_action.setChecked(True)
        window.charts.more.setChecked(True)
        window.charts.update_stats()
        self.assertIn("有效 2", window.charts.stats.text())
        self.assertIn("峰峰 0", window.charts.stats.text())
        self.assertTrue(timeline.append(dict(sample, tick=0, sample_id=0)))
        self.assertEqual(len(timeline.rows), 1)
        writer = TrendCsv(self.output / "raw_flat_trend.csv", flat_adc=True)
        self.addCleanup(writer.close)
        for row in (sample, next_sample, last):
            writer.append(row)
        writer.close()
        saved = csv_rows(self.output / "raw_flat_trend.csv")
        self.assertEqual(saved[0]["adc_ch2_raw [count]"], "0")
        self.assertEqual(saved[0]["adc_ch1_input_v [V]"], "-5.0")
        self.assertEqual(saved[1]["adc_ch1_raw [count]"], "")
        self.assertEqual(len(json.loads(saved[0]["adc_lanes"])), 5)
        rows, _ = read_page(self.output / "raw_flat_trend.csv", PageStart())
        self.assertEqual(measured(rows[0][1], ADC_SERIES[7]), 12 * ADC_VOLTS_PER_COUNT)
        self.assertIsNone(measured(rows[1][1], ADC_SERIES[7]))
        flat = self.output / "raw_flat_trace.csv"
        export_csv(flat, {"capture_id": 1, "pl_ticks_hz": 50000000}, [sample, next_sample], flat_adc=True)
        self.assertEqual(csv_rows(flat)[0]["adc_ch2_input_v [V]"], "0.0")
        self.assertEqual(csv_rows(flat)[1]["adc_ch2_input_v [V]"], "")
        reference = ROOT / "verification/experiment/an706_board_feedback/20261208/raw/corrected"
        window.open_tool(window.records)
        window.records.open_record(reference / "AN706_MBDL4_PowerOn_Raw_Fixed_Trace.ndjson")
        chart = window.records.charts
        tool = next(button for button in window.records.findChildren(QToolButton) if button.text().startswith("信号 · "))
        menu = {action.text(): action for action in tool.menu().actions()}
        menu["AN706 ADC 名义输入电压"].trigger()
        chart.stats_action.setChecked(True)
        chart.more.setChecked(True)
        QApplication.processEvents()
        full_min, full_max = chart.plots[8].getViewBox().viewRange()[1]
        self.assertGreater(full_max - full_min, 1.)
        single_voltage = menu["AN706 单通道观测"].menu().actions()[1].menu()
        next(action for action in single_voltage.actions() if action.text() == "CH1 ia").trigger()
        QApplication.processEvents()
        single_min, single_max = chart.plots[8].getViewBox().viewRange()[1]
        self.assertLess(single_max - single_min, 0.01)
        self.assertEqual(chart.selection.currentData(), "adc_ch1_input_v")
        self.assertIn("有效 256", chart.stats.text())
        self.assertIn("RMS 含直流", chart.stats.text())
        if self.screenshots:
            self.assertTrue(window.grab().save(str(self.screenshots / "adc-single-voltage.png")))
        for label, name in (("AN706 ADC 原码", "adc-raw-trace"), ("AN706 ADC 名义输入电压", "adc-voltage-trace")):
            menu[label].trigger()
            QApplication.processEvents()
            self.assertIn("有效 256", chart.stats.text())
            if self.screenshots:
                self.assertTrue(window.grab().save(str(self.screenshots / (name + ".png"))))

        diag = window.diagnostics
        window.go_task(5)
        diag.set_identity({"hardware_profile": 3, "application_id": 0x41585205, "pl_interface_id": 0x41584201})
        words = [0] * 80
        words[0:10] = [0x41374331, 2, 0x8C0, 10000, 100000, 0, 0x8000, 0, 0, 0x7FFFFFEE]
        words[22] = 20
        snap = dict(words=words, diagnostic_epoch=0x41374301, status=64, rt_fault=0, rt_tick=100000,
                    rt_sample_id=10000, rt_ctrl_enable=False, rt_drive_flags=0, rt_quality=0, stop_reason=0,
                    pwm_period=0, pwm_deadtime=0, irq_frames=20, exact_ack_count=20, overruns=0, commits=0, rejects=0)
        diag.update_snapshot(snap)
        self.assertIn("CH1   -32768 count / -5.000000 V", diag.fields["an706_raw"].text())
        self.assertIn("CH2   0 count / +0.000000 V", diag.fields["an706_raw"].text())
        self.assertIn("CH7   -18 count", diag.fields["an706_raw"].text())
        self.assertIn("CH8   32767 count", diag.fields["an706_raw"].text())
        self.assertTrue(diag.realtime_group.isVisible())
        after = dict(snap, rt_tick=115000, rt_sample_id=11500, irq_frames=22, exact_ack_count=22, overruns=1)
        diag.update_snapshot(after)
        self.assertEqual(diag.counter_cells["overruns"][1].text(), "+1")
        diag.set_identity(dict(diag.identity, read_only=True))
        diag.previous = None
        diag.update_snapshot(dict(snap, overruns=37))
        self.assertIn("启动累计", diag.fields["counter_note"].text())
        self.assertEqual(diag.counter_cells["overruns"][1].text(), "—")
        diag.pin.click()
        diag.update_snapshot(dict(after, overruns=37))
        self.assertIn("新增 overrun +0", diag.fields["counter_note"].text())
        diag.update_snapshot(dict(after, rt_tick=120000, rt_sample_id=12000,
                                  irq_frames=23, exact_ack_count=23, overruns=38))
        self.assertIn("新增 overrun +1", diag.fields["counter_note"].text())
        self.assertEqual(diag.counter_cells["irq_frames"][1].text(), "+3")
        self.assertIn("固定基线", diag.fields["counter_note"].text())
        diag.pin.click()
        QApplication.processEvents()
        scroll = diag.findChild(QScrollArea)
        self.assertGreater(scroll.verticalScrollBar().maximum(), 0)
        adc = diag.fields["an706_raw"]
        self.assertGreaterEqual(adc.height(), 11 * adc.fontMetrics().lineSpacing())
        scroll.verticalScrollBar().setValue(scroll.verticalScrollBar().maximum())
        if self.screenshots:
            QApplication.processEvents()
            self.assertTrue(window.grab().save(str(self.screenshots / "adc-raw-diagnostics.png")))
        diag.received -= 6
        diag.refresh_age()
        self.assertIn("历史诊断", diag.stamp.text())
        self.assertIn("CH8", diag.fields["an706_raw"].text())
        diag.copy_raw.click()
        self.assertEqual(json.loads(QApplication.clipboard().text()), diag.snapshot)
        invalid = words.copy()
        invalid[2] |= 2 << 8
        diag.update_snapshot(dict(snap, words=invalid))
        self.assertIn("错误码 2", diag.fields["an706_raw"].text())
        self.assertIn("CH1   — / —", diag.fields["an706_raw"].text())

    def test_an706_diagnostic_comparison_across_sample_id_wrap(self):
        slots = 2**32 // 500
        before = dict(rt_tick=slots * 5000, rt_sample_id=slots * 500, status=64,
                      irq_frames=slots, exact_ack_count=slots, commits=29, overruns=1,
                      rejects=3, words=[0x41374331, 2])
        after = dict(before, rt_tick=(slots + 2)*5000, rt_sample_id=704,
                     irq_frames=slots+2, exact_ack_count=slots+2, commits=30)
        delta, note = counter_deltas(before, after)
        self.assertEqual(delta, [2, 2, 1, 0, 0])
        self.assertIn("跨采样 ID 回卷", note)
        bad = (dict(rt_tick=5000, rt_sample_id=500, irq_frames=1, exact_ack_count=1),
               dict(rt_sample_id=500), dict(exact_ack_count=0), dict(status=0),
               dict(rt_tick=after["rt_tick"] + 2**32 * 5000))
        for reset_or_mismatch in bad:
            self.assertEqual(counter_deltas(before, dict(after, **reset_or_mismatch)), (None, "端点不可比"))

    def test_an706_window_expires_repeats_and_recovers(self):
        for first_expiry in ("sample", "timer"):
            with self.subTest(first_expiry=first_expiry):
                window = Studio("127.0.0.1", 0)
                self.addCleanup(self.close_window, window)
                window.show()
                window.timer.stop()
                window.identity = {"hardware_profile": 3}
                window.control = {"selected_revision": 1, "armed": False}
                window.status_time = monotonic()
                window.refresh_controls()
                window.charts.set_preset((7,))
                window.charts.stats_action.setChecked(True)
                log = self.output / f"age-{first_expiry}.csv"
                window.begin_trend(log)
                self.addCleanup(window.stop_trend)
                lanes = [{"raw": n, "bias_q16": 0, "active_version": 0, "sample_version": 0}
                         for n in (10, -20, 0, 1, 2)]
                sample = dict(tick=10000, sample_id=1000, adc_schema=2, raw_valid=True, adc_quality=0x80,
                              groups=2, valid_mask=1, ia_a=0.125, current_valid=False,
                              position_valid=False, speed_valid=False, active_enable=0, adc_lanes=lanes)
                with patch("scripts.motor_control_studio.monitor.monotonic", return_value=1.) as clock, \
                     patch("scripts.motor_control_studio.an706_panel.monotonic", side_effect=lambda: clock.return_value):
                    window.on_event("sample", sample)
                    first_received = window.monitor.received
                    clock.return_value = 1.4
                    window.on_event("sample", sample)
                    self.assertEqual(window.monitor.received, first_received)
                    self.assertEqual(window.sample_line.text(), "实时反馈")
                    self.assertEqual(window.monitor.values["ia_a"].text(), "0.1250")
                    self.assertTrue(window.an706_panel.apply.isEnabled())
                    self.assertEqual(len(window.timeline.rows), 1)
                    clock.return_value = 1.76
                    if first_expiry == "timer":
                        window.timer.timeout.emit()
                    else:
                        window.on_event("sample", sample)
                    self.assertIn("已过期", window.sample_line.text())
                    self.assertIn("过期", window.monitor.status.text())
                    self.assertTrue(all(v.text() == "—" for v in window.monitor.values.values()))
                    self.assertIsNone(window.an706_panel.sample)
                    self.assertFalse(window.an706_panel.apply.isEnabled())
                    self.assertTrue(window.actions[Action.STOP].isEnabled())

                    clock.return_value = 1.9
                    window.on_event("sample", sample)
                    window.on_event("sample", dict(sample, tick=15000))  # Same ID, different tick
                    window.timer.timeout.emit()
                    window.draw_trend()
                    self.assertIn("已过期", window.sample_line.text())
                    self.assertIsNone(window.monitor.received)
                    self.assertFalse(window.latest)
                    self.assertEqual(len(window.charts.rows), 2)
                    self.assertIsNone(window.charts.rows[1][1])
                    self.assertIn("有效 1", window.charts.stats.text())
                    self.assertIn("均值 10", window.charts.stats.text())
                    if self.screenshots and first_expiry == "sample":
                        QApplication.processEvents()
                        self.assertTrue(window.grab().save(str(self.screenshots / "an706-repeated-expired.png")))

                    clock.return_value = 2.0
                    window.on_event("sample", dict(sample, tick=15000, sample_id=1500, ia_a=0.25))
                    window.draw_trend()
                    self.assertEqual(window.sample_line.text(), "实时反馈")
                    self.assertEqual(window.monitor.values["ia_a"].text(), "0.2500")
                    self.assertTrue(window.an706_panel.apply.isEnabled())
                    self.assertIsNone(window.charts.rows[1][1])
                    self.assertIn("有效 2", window.charts.stats.text())
                window.stop_trend()
                self.assertEqual(len(csv_rows(log)), 6 if first_expiry == "sample" else 5)

    def test_an706_nominal_candidate_confirms_active_sample(self):
        with Loopback(build_fixture(self.compiler, self.output, 3, nominal=True)) as board:
            window = self.setup_window(board)
            try:
                panel = window.an706_panel
                self.assertTrue(panel.nominal)
                self.assertFalse(panel.qep.isEnabled())
                self.assertEqual(panel.apply.text(), "应用名义参数")
                with patch.object(panel, "confirmation", return_value=True):
                    panel.apply.click()
                until(lambda: panel.operation and panel.operation.acknowledged)
                self.assertIn("确认生效", panel.summary.text())
                with board.lock:
                    board.c.fixture_an706_calibration(1)
                until(lambda: "名义参数已生效" in panel.summary.text())
                self.assertEqual(window.latest["gain_source"], "nominal")
            finally:
                self.close_window(window)

    def test_an706_feedback_diagnostics_and_trend(self):
        from scripts.motor_control_studio.trend_reader import PageStart, read_page

        with Loopback(build_fixture(self.compiler, self.output, 3)) as board, ExitStack() as cleanup:
            window = self.setup_window(board)
            cleanup.callback(self.close_window, window)
            panel = window.an706_panel
            self.assertEqual(self.app.platformName(), os.environ.get("QT_QPA_PLATFORM", "offscreen"))
            if os.environ.get("STUDIO_EXPECTED_DPR"):
                self.assertAlmostEqual(window.devicePixelRatioF(), float(os.environ["STUDIO_EXPECTED_DPR"]))

            def capture(name):
                if self.screenshots:
                    QApplication.processEvents()
                    self.assertTrue(window.grab().save(str(self.screenshots / f"an706-{name}.png")))

            def result(outcome):
                with board.lock:
                    board.c.fixture_an706_calibration(outcome)

            def submit(widget):
                # The C fixture only advances on demand. Wait for the new PL
                # tick to reach the UI before clicking a freshness-gated button.
                previous_tick = window.timeline.last_tick
                with board.lock:
                    board.c.fixture_an706_refresh()
                until(lambda: window.timeline.last_tick != previous_tick and widget.isEnabled())
                with patch.object(panel, "confirmation", return_value=True):
                    widget.click()
                until(lambda: panel.operation and panel.operation.acknowledged)

            def qep(count, fault, frames):
                with board.lock:
                    board.c.fixture_an706_qep(count, fault, frames)

            self.assertEqual(window.identity["adc_schema"], 2)
            self.assertTrue(window.actions[Action.STOP].isEnabled())
            self.assertFalse(window.actions[Action.ARM].isEnabled())
            self.assertFalse(window.actions[Action.ALIGN_START].isEnabled())
            self.assertFalse(window.actions[Action.START].isVisible())
            self.assertEqual(window.monitor.values["vdc_v"].text(), "0.0000")
            self.assertEqual(window.monitor.values["idc_a"].text(), "-1.0000")
            self.assertEqual(window.monitor.values["position_mm"].text(), "—")
            self.assertIn("CH3", window.monitor.values["ic_a"].toolTip())
            for index, (use, bias, gain) in enumerate(panel.columns):
                use.setChecked(True)
                bias.setText(str(index - 2.5))
                gain.setText("-0.01" if index == 1 else "0.02")
            self.assertIn("5 路已填写", panel.preview_text.text())
            with patch.object(panel, "confirmation", return_value=False) as confirmation:
                panel.apply.click()
                confirmation.assert_called_once()
                self.assertIsNone(panel.operation)
            capture("parameters")
            submit(panel.apply)
            self.assertEqual(panel.operation.version, 20)
            self.assertFalse(panel.apply.isEnabled())
            result(1)
            until(lambda: "测量参数已生效" in panel.summary.text())

            submit(panel.zero)
            result(2)
            until(lambda: panel.progress.value() == 512)
            capture("calibrating")
            self.assertTrue(panel.abort.isEnabled())
            with board.lock:
                panel.abort.click()
                board.c.fixture_an706_calibration(0)
            until(lambda: panel.operation and panel.operation.acknowledged)
            abort = panel.operation
            until(lambda: panel.sample and panel.sample["tick"] == abort.receipt_tick)
            self.assertIn("正在确认标定停止", panel.summary.text())
            result(2)
            until(lambda: panel.sample and panel.sample["tick"] - abort.receipt_tick >= 10000)
            self.assertIs(panel.operation, abort)
            result(0)
            until(lambda: panel.summary.text() == "已确认当前标定停止")

            submit(panel.zero)
            result(3)
            until(lambda: "三相零偏标定完成" in panel.summary.text())
            self.assertEqual([bias.text() for _, bias, _ in panel.columns], ["100", "-60", "-20", "0.5", "1.5"])
            gain_drafts = [gain.text() for _, _, gain in panel.columns]
            self.assertEqual(gain_drafts, ["0.02", "-0.01", "0.02", "0.02", "0.02"])
            self.assertIn("A 100", panel.active.text())
            self.assertIn("Idc 0.5", panel.active.text())
            self.assertIn("Vdc 1.5", panel.active.text())
            capture("result")
            submit(panel.apply)
            with board.lock:
                board.c.fixture_an706_register.restype = ctypes.c_uint32
                self.assertEqual([board.c.fixture_an706_register(index) for index in range(3)],
                                 [100 << 16, (-60 << 16) & 0xffffffff, (-20 << 16) & 0xffffffff])
            result(1)
            until(lambda: "测量参数已生效" in panel.summary.text())
            self.assertEqual([lane["bias_q16"] for lane in panel.sample["adc_lanes"][:3]],
                             [100 << 16, -60 << 16, -20 << 16])

            # Make the draft stale, then commit exactly as the operator clicks
            # Cancel. The real C reply is sent after this hidden PL completion.
            panel.columns[0][1].setText("3")
            submit(panel.zero)
            result(2)
            until(lambda: panel.progress.value() == 512)
            version = panel.operation.version
            with board.lock:
                panel.abort.click()
                board.c.fixture_an706_calibration(3)
            until(lambda: panel.operation and panel.operation.acknowledged)
            abort = panel.operation
            until(lambda: panel.sample and panel.sample["tick"] == abort.receipt_tick)
            self.assertEqual(panel.columns[0][1].text(), "3")
            result(8)
            until(lambda: "标定已先完成" in panel.summary.text())
            self.assertEqual(panel.sample["cal_samples"], 0)
            self.assertEqual(panel.sample["adc_lanes"][0]["active_version"], version)
            self.assertEqual(panel.columns[0][1].text(), "100")
            capture("abort-after-commit")
            submit(panel.apply)
            self.assertEqual(board.c.fixture_an706_register(0), 100 << 16)
            result(1)
            until(lambda: "测量参数已生效" in panel.summary.text())

            # A calibration started without this panel has no tracked version.
            panel.columns[0][1].setText("4")
            result(2)
            until(panel.abort.isEnabled)
            panel.abort.click()
            until(lambda: panel.operation and panel.operation.acknowledged)
            result(0)
            until(lambda: panel.bias_sync_required)
            self.assertIn("结果未知", panel.summary.text())
            self.assertFalse(panel.apply.isEnabled())
            capture("abort-sync-required")
            panel.sync_bias.click()
            self.assertTrue(panel.apply.isEnabled())
            self.assertEqual(panel.columns[0][1].text(), "100")
            self.assertEqual([gain.text() for _, _, gain in panel.columns], gain_drafts)

            submit(panel.apply)
            previous = panel.operation
            result(4)
            until(lambda: "拒绝了配置" in panel.summary.text())
            # The operator clicks while a newer PL snapshot is still undisplayed.
            with board.lock, patch.object(panel, "confirmation", return_value=True):
                panel.apply.click()
                board.c.fixture_an706_calibration(4)
            current = panel.operation
            self.assertNotEqual(current.version, previous.version)
            panel.receipt(previous.ticket, previous.verb, {"error": "AN706_CONFIG_DENIED"})
            self.assertIs(panel.operation, current)
            until(lambda: current.acknowledged and panel.sample and panel.sample["tick"] == current.receipt_tick)
            with board.lock:
                board.c.fixture_an706_refresh()
            until(lambda: panel.sample and panel.sample["tick"] == current.receipt_tick + 5000)
            self.assertTrue(panel.sample["adc_quality"] & (1 << 13))
            self.assertIn("正在确认生效", panel.summary.text())
            result(1)
            until(lambda: "测量参数已生效" in panel.summary.text())

            submit(panel.zero)
            result(5)
            until(lambda: "标定超时" in panel.summary.text())
            capture("error")
            with board.lock, patch.object(panel, "confirmation", return_value=True):
                panel.zero.click()
                board.c.fixture_an706_calibration(5)
            retry = panel.operation
            until(lambda: retry.acknowledged and panel.sample and panel.sample["tick"] == retry.receipt_tick)
            self.assertIn("等待有效样本", panel.summary.text())
            result(2)
            until(lambda: panel.progress.value() == 512)
            retry.deadline = monotonic()
            until(lambda: "等待结果超时" in panel.summary.text())
            self.assertFalse(panel.zero.isEnabled() or panel.apply.isEnabled())
            self.assertTrue(panel.abort.isEnabled())
            self.assertTrue(window.actions[Action.STOP].isEnabled())
            capture("timeout-busy")
            panel.abort.click()
            until(lambda: panel.operation and panel.operation.acknowledged)
            abort = panel.operation
            result(2)
            until(lambda: panel.sample and panel.sample["tick"] - abort.receipt_tick >= 10000)
            self.assertIn("正在确认标定停止", panel.summary.text())
            self.assertFalse(panel.zero.isEnabled())
            capture("cancel-pending")
            result(0)
            until(lambda: "已确认当前标定停止" in panel.summary.text())
            submit(panel.zero)
            result(7)
            until(lambda: "拒绝了本次请求" in panel.summary.text())

            result(0)
            submit(panel.qep)
            qep(100, 0x0d, 1)
            until(lambda: window.latest.get("qep_buffer_requested"))
            self.assertEqual(window.monitor.values["position_mm"].text(), "—")
            qep(110, 0x0d, 1)
            until(lambda: "编码器反馈已开启" in panel.summary.text())
            self.assertEqual(window.monitor.values["speed_mm_s"].text(), "—")
            qep(125, 0x0f, 50)
            until(lambda: window.latest.get("speed_valid"))
            self.assertGreater(window.latest["position_mm"], 0)

            window.go_task(5)
            until(lambda: window.diagnostics.snapshot is not None)
            self.assertFalse(window.diagnostics.advanced_toggle.isChecked())
            self.assertIn("未标定", window.diagnostics.fields["encoder_angle"].text())
            adc = window.diagnostics.fields["an706_adc"]
            until(lambda: adc.height() >= adc.fontMetrics().lineSpacing() * 7)
            capture("diagnostics")
            window.diagnostics.advanced_toggle.click()
            self.assertEqual(window.diagnostics.raw.rowCount(), 80)
            capture("advanced")
            window.diagnostics.advanced_toggle.click()
            window.tabs.setCurrentIndex(0)
            path = self.output / "an706_trend.csv"
            window.begin_trend(path)
            window.charts.set_preset((0, 5, 6))
            for index in range(1, 7):
                tick = window.latest["tick"]
                qep(125 + index * 4, 0x0c, 2000)
                until(lambda: window.latest and window.latest["tick"] != tick)
            window.draw_trend()
            self.assertGreaterEqual(len(window.charts.curves["idc_a"].getData()[0]), 6)
            self.assertGreaterEqual(len(window.charts.curves["current_sum_a"].getData()[0]), 6)
            capture("live")
            window.stop_trend_button.click()
            rows, _ = read_page(path, PageStart())
            self.assertEqual(rows[0][1]["vdc_v"], 0)
            self.assertEqual(rows[0][1]["current_sum_a"], 2)
            self.assertIsNone(rows[0][1]["foc_vdc_v"])
            self.assertEqual(csv_rows(path)[-1]["qep_feedback_qualified"], "True")

            window.open_tool(window.records)
            window.records.start.click()
            until(lambda: window.records.info.get("active"))
            for now in range(100, 112, 2):
                board.advance(20, now)
            window.records.freeze.click()
            until(window.records.download.isEnabled)
            trace = self.output / "studio_an706_trace.ndjson"
            window.records.begin_download(trace)
            until(lambda: window.records.loaded is not None)
            _, records = load_record(trace)
            self.assertTrue(records)
            self.assertTrue(all(record["qep_feedback_qualified"] and record["foc_vdc_v"] is None
                                for record in records))
            trace_csv = self.output / "studio_an706_trace.csv"
            window.records.export_record(trace_csv)
            self.assertEqual(len(csv_rows(trace_csv)), len(records))
            self.assertEqual(int(csv_rows(trace_csv)[0]["adc_quality"]), records[0]["adc_quality"])
            window.tabs.setCurrentIndex(0)

            snapshot = dict(window.diagnostics.snapshot)
            snapshot["pwm_compare"] = [0, 1250, 2500]
            snapshot["pwm_receipt_coherent"] = True
            snapshot["words"] = words = snapshot["words"].copy()
            words[41], words[42:45] = 3, words[3:6]
            words[49], words[50] = 1 << 24, 2 << 24
            words[75], words[76] = 1 << 20, 2 << 20
            values = snapshot_fields(snapshot, 3, None, None)
            self.assertEqual(values["pwm_duty"], "0.00% / 50.00% / 100.00%")
            self.assertEqual(values["voltage"], "1.0000 / 2.0000 V")
            self.assertIn("Iq 2.0000 A", values["foc_reference"])
            self.assertEqual(values["r5_reference"], "无请求")
            self.assertEqual(values["pwm_stop"], "无快速禁止信号回读")
            words[43] ^= 1
            snapshot["pwm_receipt_coherent"] = False
            self.assertEqual(snapshot_fields(snapshot, 3, None, None)["voltage"], "无同帧计算电压")
            self.assertEqual(snapshot_fields(snapshot, 3, None, None)["pwm_duty"], "—")
            window.diagnostics.received -= 5
            window.diagnostics.refresh_age()
            self.assertIn("历史诊断", window.diagnostics.stamp.text())

            with board.lock:
                board.c.fixture_an706(4, 0xd0, 0x81, 0)
            until(lambda: window.monitor.values["idc_a"].text() == "—" and
                  window.monitor.values["vdc_v"].text() == "0.0000")
            self.assertEqual(window.monitor.values["vdc_v"].text(), "0.0000")
            self.assertIsNone(window.latest["current_sum_a"])
            self.assertFalse(window.latest["position_valid"])
            capture("invalid")
            self.assertTrue(window.monitor.values["vdc_v"].width() >=
                            window.monitor.values["vdc_v"].fontMetrics().horizontalAdvance("0.0000"))
            until(lambda: window.monitor.values["vdc_v"].text() == "—", seconds=2)
            self.action(window, Action.STOP)
            self.assertTrue(window.control["stop_pending"])
            self.assertIn("正在确认停机", panel.summary.text())
            self.assertFalse(panel.apply.isEnabled() or panel.zero.isEnabled())
            capture("stop-pending")
            self.assertEqual(window.monitor.values["position_mm"].text(), "—")
            self.assertFalse(window.latest.get("position_valid", False))
            result(0)
            until(lambda: not window.control["stop_pending"])
            with board.lock:
                board.c.fixture_an706_refresh()
            until(lambda: "控制器已停止" in panel.summary.text())
            self.assertFalse(window.control["stop_pending"])
            self.assertIn("物理状态待测", panel.summary.text())
            capture("stop-confirmed")
            submit(panel.clear)
            result(6)
            until(lambda: "五路换算已停用" in panel.summary.text())
            self.assertIn("A —", panel.active.text())
            self.assertEqual([gain.text() for _, _, gain in panel.columns], gain_drafts)
            capture("cleared")
            submit(panel.apply)
            window.disconnect_button.click()
            until(lambda: window.worker is None)
            self.assertIsNone(panel.operation)
            self.assertIn("断开", panel.summary.text())
            self.assertTrue(all(field.text() == "—" for field in window.monitor.values.values()))
            result(1)
            window.connect_button.click()
            until(lambda: window.worker is not None and panel.sample is not None)
            self.assertEqual([gain.text() for _, _, gain in panel.columns], gain_drafts)
            self.assertIn("A 100", panel.active.text())
            self.assertIsNone(panel.operation)
            self.assertIn("增益为本地草稿", panel.summary.text())
            self.action(window, Action.STOP)
            self.assertIn("正在确认停机", panel.summary.text())
            board.reply_hook = lambda _: False
            until(lambda: window.worker is None)
            self.assertIn("结果无法确认", panel.summary.text())
            self.close_window(window)

    def test_selftest_widgets_and_stop_during_download(self):
        with Loopback(build_fixture(self.compiler, self.output, 1)) as board:
            responded = []
            first_batch = Event()
            release = Event()

            def watch(packet):
                data = json.loads(packet)
                responded.append(data)
                if "records" in data and not first_batch.is_set():
                    first_batch.set()
                    release.wait(.9)

            board.reply_hook = watch
            window = self.setup_window(board)
            try:
                self.assertIn("离线回环", window.findChild(QLabel, "demo").text())
                self.assertEqual(window.identity["hardware_profile"], 1)
                self.assertFalse(window.control["armed"])
                self.assertFalse(any("decision" in reply for reply in responded))
                window.mode.setCurrentIndex(Mode.CURRENT)
                window.refs["iq_a"].setValue(.1)
                self.action(window, Action.SELECT)
                self.action(window, Action.CONFIRM)
                self.action(window, Action.CLEAR)
                board.advance(1, 1)
                until(lambda: window.control.get("clear_confirmed"))
                self.action(window, Action.ARM)
                board.advance(1, 2)
                self.action(window, Action.START)
                board.advance(3, 4)
                until(lambda: window.latest.get("mode") == Mode.CURRENT)
                window.refs["iq_a"].setValue(.12)
                self.action(window, Action.SETPOINT)
                board.advance(5, 6)
                until(lambda: window.latest.get("commit_accepted") and "PL 当前使用" in window.frame_receipt.text())
                self.assertIn("控制模型读取给定", window.frame_receipt.text())
                until(lambda: window.charts.curves["ia_a"].xData is not None
                      and len(window.charts.curves["ia_a"].xData) > 1)
                self.assertTrue(window.grab().save(str(self.output / "studio_selftest.png")))

                window.start_trend_button.click()
                until(lambda: window.trend_file is not None)
                trend_path = window.trend_file.path
                drawn = window.charts.curves["ia_a"].xData.copy()
                before = window.timeline.last_id
                self.assertEqual(trend_path.name, "trend.csv")
                self.assertEqual(trend_path.parents[2], self.output / self._testMethodName)
                self.assertTrue(window.stop_trend_button.isEnabled())
                window.pause_draw.setChecked(True)
                board.advance(20, 8)
                until(lambda: window.latest and window.latest["sample_id"] != before)
                paused_sample = window.latest
                self.assertGreater(window.trend_file.count, 0)
                self.assertEqual(window.charts.curves["ia_a"].xData.tolist(), drawn.tolist())
                window.pause_draw.setChecked(False)
                until(lambda: len(window.charts.curves["ia_a"].xData) > len(drawn))

                window.go_task(5)
                window.diagnostics.read.click()
                until(lambda: window.diagnostics.raw.rowCount() == 80)
                self.assertGreaterEqual(len(window.diagnostics.fields), 12)
                window.open_tool(window.records)
                window.records.start.click()
                until(lambda: window.records.info.get("active"))
                for t in range(10, 22, 2):
                    board.advance(20, t)
                window.records.freeze.click()
                until(lambda: window.records.download.isEnabled())
                path = self.output / "studio_capture.ndjson"
                window.records.begin_download(path)
                until(first_batch.is_set)
                window.actions[Action.STOP].click()
                release.set()
                until(lambda: window.receipt.text().startswith("STOP 停止 · 已接受"))
                first = next(i for i, reply in enumerate(responded) if "records" in reply)
                self.assertIn("decision", responded[first + 1])
                until(lambda: not window.records.downloading)
                self.assertIsNotNone(window.records.loaded, window.notice.text())
                info, samples = load_record(path)
                self.assertEqual(info["count"], 6)
                self.assertEqual(samples[1]["tick"] - samples[0]["tick"], 100_000)
                output = self.output / "studio_capture.csv"
                window.records.export_record(output)
                data = csv_rows(output)
                self.assertEqual(len(data), len(samples))
                self.assertEqual(int(data[0]["sample_id"]), samples[0]["sample_id"])
                self.assertTrue(window.stop_trend_button.isEnabled())
                window.tabs.setCurrentIndex(0)
                window.stop_trend_button.click()
                self.assertIsNone(window.trend_file)
                until(lambda: str(trend_path.absolute()) in window.experiments.index)
                trend_rows = csv_rows(trend_path)
                self.assertTrue(any(
                    int(row["pl_tick [50 MHz ticks]"]) == paused_sample["tick"]
                    and int(row["sample_id"]) == paused_sample["sample_id"]
                    and int(row["groups"]) == paused_sample["groups"]
                    for row in trend_rows
                ))
                before = window.timeline.last_id
                board.advance(20, 24)
                until(lambda: window.latest and window.latest["sample_id"] != before)
                self.assertEqual(csv_rows(trend_path), trend_rows)
                window.disconnect_button.click()
                until(lambda: window.worker is None)
                self.assertIsNone(window.timeline.rows[-1][1])
                self.assertTrue(all(v.text() == "—" for v in window.monitor.values.values()))
                before = sum("decision" in reply for reply in responded)
                window.connect_button.click()
                until(lambda: window.control and window.latest)
                self.assertEqual(sum("decision" in reply for reply in responded), before)
                self.assertFalse(window.control["armed"])
            finally:
                release.set()
                self.close_window(window)

    def test_real_widgets_calibrate_without_motion(self):
        with Loopback(build_fixture(self.compiler, self.output, 2)) as board:
            window = self.setup_window(board)
            try:
                self.assertIn("设计为功率禁止", window.profile_badge.text())
                self.assertFalse(window.latest["groups"] & (4 | 8))
                self.assertEqual(window.monitor.values["id_a"].text(), "—")
                window.mode.setCurrentIndex(Mode.CURRENT)
                for action in (Action.ARM, Action.START, Action.SETPOINT, Action.ALIGN_START, Action.DRIVER_RESET):
                    self.assertFalse(window.actions[action].isEnabled())
                self.action(window, Action.CALIBRATE, "操作条件未满足")
                window.gain_a.setText("-65536")
                window.gain_b.setText("65536")
                window.gain_button.click()
                until(lambda: "已暂存" in window.notice.text())
                self.assertIn("-65536 / 65536", window.gain_status.text())
                window.cal_read.click()
                until(lambda: window.diagnostics.raw.rowCount() == 80)
                self.assertIn("OTR", window.cal_snapshot.text())
                self.action(window, Action.CALIBRATE)
                self.assertFalse(window.control["armed"])
                close_path = self.output / "motor_control_REAL_IO_close_trend.csv"
                window.begin_trend(close_path)
                until(lambda: window.trend_file.count > 0)
                self.close_window(window)
                self.assertIsNone(window.trend_file)
                closed = csv_rows(close_path)
                self.assertTrue(closed)
                self.assertTrue(all(row["ud_v [V]"] == "" and row["ud_v_valid"] == "0" for row in closed))

                window = self.setup_window(board)
                loss_path = self.output / "motor_control_REAL_IO_disconnect_trend.csv"
                window.begin_trend(loss_path)
                until(lambda: window.trend_file.count > 0)
                board.reply_hook = lambda _: False
                until(lambda: window.worker is None)
                self.assertIsNone(window.trend_file)
                self.assertFalse(window.stop_trend_button.isEnabled())
                self.assertTrue(csv_rows(loss_path))
            finally:
                self.close_window(window)

    def test_real_system_diagnostics(self):
        with Loopback(build_fixture(self.compiler, self.output, 2)) as board, ExitStack() as cleanup:
            with board.lock:
                board.c.fixture_real_diagnostics(0, 0, 0)
            window = self.setup_window(board)
            cleanup.callback(self.close_window, window)
            window.resize(1080, 570)
            diag = window.diagnostics
            diag.period.setCurrentIndex(0)
            window.go_task(5)
            fields = {key: widget.text for key, widget in diag.fields.items()}
            scroll = diag.findChild(QScrollArea)

            def capture(name):
                QApplication.processEvents()
                self.assertEqual(scroll.horizontalScrollBar().maximum(), 0)
                self.assertTrue(window.actions[Action.STOP].isVisible())
                if self.screenshots:
                    path = self.screenshots / f"{name}.png"
                    self.assertTrue(window.grab().save(str(path), "PNG"))

            def read_snapshot():
                before = diag.snapshot
                diag.read.click()
                until(lambda: diag.snapshot is not None and diag.snapshot is not before)

            read_snapshot()
            self.assertEqual((diag.snapshot["words"][78] >> 7) & 31, 0x08)
            self.assertEqual(fields["ctrl_en"](), "关闭")
            self.assertIn("读取", diag.stamp.text())
            self.assertEqual(window.monitor.values["ic_a"].accessibleName(), "C 相电流")
            self.assertIn("Ic = −(Ia + Ib)", window.monitor.values["ic_a"].toolTip())
            self.assertEqual(fields["ctrl_request"](), "未请求")
            self.assertIn("反馈不可判定", fields["erri"]())
            self.assertIn("反馈不可判定", fields["erru"]())
            with board.lock:
                board.c.fixture_real_diagnostics(0, 0, 0)
            until(lambda: "ERRI、ERRU" in window.live_state.text())
            self.assertEqual(fields["offset_a"](), "未完成")
            self.assertEqual(fields["currents"](), "无有效电流")
            self.assertEqual(fields["z_count"](), "—")
            self.assertEqual(fields["z_time"](), "—")
            self.assertEqual(fields["qep_count"](), "-123 count")
            self.assertIn("输入缓冲关闭", fields["qep_source"]())
            self.assertIn("上次 PL 读回", diag.overview.text())
            capture("real-before-calibration")
            scroll.ensureWidgetVisible(diag.fields["currents"])
            capture("real-before-calibration-feedback")
            scroll.verticalScrollBar().setValue(0)

            window.gain_a.setText("1029585")
            window.gain_b.setText("1029585")
            window.gain_button.click()
            until(lambda: "1029585 / 1029585" in window.gain_status.text())
            self.assertIn("已暂存 Q24 增益（来源未验证）", window.notice.text())
            self.assertNotIn("已暂存实测", window.notice.text())
            self.assertIn("真实零流及物理隔离", window.notice.text())
            self.assertIn("来源未验证", window.gain_status.text())
            self.assertIn("已应用值无回读", window.gain_status.text())
            self.action(window, Action.CALIBRATE)
            with board.lock:
                board.c.fixture_real_diagnostics(1, 1, 2)
            read_snapshot()
            self.assertEqual((diag.snapshot["words"][78] >> 7) & 31, 0x18)
            self.assertEqual(fields["ctrl_en"](), "开启")
            self.assertEqual(fields["ctrl_request"](), "请求")
            self.assertEqual(fields["f_reset"](), "未请求")
            self.assertEqual(fields["pwm_stop"](), "禁止")
            for key in ("pwm_en", "relcon", "encon"):
                self.assertEqual(fields[key](), "关闭")
            self.assertEqual(fields["erri"](), "低有效判故障")
            self.assertEqual(fields["erru"](), "低有效判故障")
            self.assertEqual(fields["z_seen"](), "已见")
            self.assertEqual(fields["z_count"](), "-45 count")
            self.assertTrue(fields["z_time"]().endswith(" s"))
            self.assertIn("增量 +2", fields["illegal"]())
            self.assertEqual(fields["accum_a"](), "1024")
            self.assertEqual(fields["cal_version"](), "3")
            self.assertEqual(fields["offset_a"](), "2048.500")
            self.assertIn("Apeak", fields["currents"]())
            self.assertEqual(fields["encoder_angle"](), "0.25000 rad")
            self.assertEqual(fields["foc_angle"](), "无同帧控制角")
            self.assertEqual(fields["foc_reference"](), "—")
            self.assertEqual(fields["pwm_permission"](), "禁止（总许可关闭）")
            self.assertEqual(fields["voltage"](), "无有效计算电压")
            self.assertIn("物理反馈未确认", fields["qep_source"]())
            self.assertIn("设计为功率禁止", window.profile_badge.text())
            self.assertIn("物理输出待测", diag.overview.text())
            self.assertIn("快速禁止有效", diag.overview.text())
            capture("real-after-calibration")
            scroll.ensureWidgetVisible(diag.fields["currents"])
            capture("real-after-calibration-feedback")
            scroll.verticalScrollBar().setValue(scroll.verticalScrollBar().maximum())
            capture("real-counters-and-pwm")

            diag.advanced_toggle.setChecked(True)
            diag.copy_raw.click()
            raw = json.loads(QApplication.clipboard().text())
            self.assertEqual(raw, diag.snapshot)
            self.assertEqual(len(raw["words"]), 80)
            diag.copy_reply.click()
            self.assertEqual(json.loads(QApplication.clipboard().text())["action"], "CALIBRATE")
            capture("real-advanced")

            # Online lifetime and sample validity are independent of the frozen snapshot.
            saved = diag.snapshot
            latest = dict(window.latest, groups=1, position_mm=0, speed_mm_s=0, position_valid=True,
                          speed_valid=False, tick=window.latest["tick"] + 5000,
                          sample_id=window.latest["sample_id"] + 500)
            worker = window.worker
            worker.event.disconnect(window.on_event)
            window.on_event("sample", latest)
            self.assertIn("0.0000 mm", fields["position"]())
            self.assertIn("物理反馈未确认", fields["position"]())
            self.assertIn("无有效", fields["speed"]())
            self.assertIs(diag.snapshot, saved)
            window.on_event("error", "NO_DIAGNOSTICS")
            self.assertIs(diag.snapshot, saved)
            self.assertIn("NO_DIAGNOSTICS", diag.stamp.text())
            self.assertIn("0.0000 mm", fields["position"]())
            diag.update_snapshot(saved)
            window.monitor.received -= 1
            window.refresh_feedback()
            self.assertEqual(window.live_state.text(), "在线状态已过期")
            self.assertIn("无有效", fields["position"]())
            self.assertIs(diag.snapshot, saved)
            window.on_event("sample", dict(latest, tick=0, sample_id=0))
            self.assertTrue(diag.historical)
            self.assertIs(diag.snapshot, saved)
            self.assertIsNone(diag.previous)
            self.assertEqual(diag.raw.rowCount(), 80)
            self.assertTrue(diag.copy_raw.isEnabled())
            self.assertFalse(diag.copy_reply.isEnabled())
            worker.event.connect(window.on_event)

            self.action(window, Action.STOP)
            with board.lock:
                board.c.fixture_real_diagnostics(0, 0, 0)
            read_snapshot()
            self.assertEqual(fields["ctrl_en"](), "关闭")
            self.assertFalse(window.control["armed"])
            normal = diag.snapshot
            diag.advanced_toggle.setChecked(False)
            scroll.verticalScrollBar().setValue(0)
            # Synthetic readbacks deliberately violate the REAL output contract.
            for bit in (7, 8, 9, 10):
                with self.subTest(output_bit=bit):
                    words = normal["words"].copy()
                    words[78] ^= 1 << bit
                    window.on_event("diagnostics", dict(normal, words=words))
                    self.assertTrue(diag.overview.property("alert"))
                    self.assertEqual(diag.overview.text(), "上次 PL 读回 · 输出逻辑异常，停止实验并核对候选")
                    self.assertTrue(window.actions[Action.STOP].isEnabled())
            self.assertEqual(fields["f_reset"](), "复位请求")
            diag.received -= 120
            window.refresh_feedback()
            self.assertIn("120 s 前", diag.stamp.text())
            self.assertIn("上次 PL 读回", diag.overview.text())
            capture("real-output-anomaly")
            words[77] = 0
            window.on_event("diagnostics", dict(normal, words=words))
            self.assertEqual(diag.overview.text(), "上次诊断无 PL 输出逻辑回读")
            self.assertFalse(diag.overview.property("alert"))
            window.on_event("error", "NO_DIAGNOSTICS")
            self.assertIn("读取失败", diag.stamp.text())
            self.close_window(window)
            self.assertTrue(diag.historical)
            self.assertIsNotNone(diag.snapshot)
            self.assertIsNone(diag.last_reply)
            self.assertFalse(diag.read.isEnabled())

    def test_diagnostic_decode_uses_contract_and_no_invalid_pwm(self):
        words = [0] * 80
        words[:3] = [0x4D435431, 3, 7]
        words[77] = 0x41583501
        words[78] = (1 << 7) | (1 << 9) | (1 << 11)
        data = dict(words=words, status=64, rt_sample_id=0, rt_tick=0, rt_ctrl_enable=1, rt_drive_flags=0xD2,
                    rt_fault=0x83, stop_reason=67, pwm_receipt_coherent=False, pwm_period=10000,
                    pwm_deadtime=0x00320064, pwm_compare=[1000, 2500, 4000], pwm_adopted_sequence=1,
                    pwm_use_permission=0x7F)
        fields = snapshot_fields(data, 2, None, None)
        self.assertEqual(fields["pwm_en"], "开启")
        self.assertEqual(fields["relcon"], "关闭")
        self.assertEqual(fields["encon"], "开启")
        self.assertEqual(fields["f_reset"], "复位请求")
        self.assertEqual(fields["r5_reference"], "PWM、RELCON、F_Reset、缓冲禁止")
        self.assertIn("异常", fields["output_warning"])
        self.assertEqual(fields["stop_reason"], "未知代码 (67)")
        self.assertEqual(stop_reason(1), "收到停止命令")
        self.assertIn("0x83", fields["fault_summary"])
        self.assertEqual(fields["pwm_period"], "100.000 µs　·　10.000 kHz")
        self.assertEqual(fields["deadtime"], "1.000 / 0.500 µs")
        self.assertEqual(fields["pwm_duty"], "—")
        self.assertEqual(fields["pwm_permission"], "全部许可")
        for mask, description in ((0x3F, "禁止（总许可关闭）"), (0x40, "禁止（六路均关闭）"),
                                  (0x62, "部分许可（B 上管、C 下管）"), (0x80, "未知")):
            with self.subTest(permission=mask):
                self.assertEqual(snapshot_fields(dict(data, pwm_use_permission=mask), 2, None, None)
                                 ["pwm_permission"], description)
        self.assertEqual(snapshot_fields(dict(data, pwm_period=0), 2, None, None)["pwm_permission"], "未知")
        fields = snapshot_fields(dict(data, pwm_receipt_coherent=True), 2, None, None)
        self.assertEqual(fields["pwm_duty"], "20.00% / 50.00% / 80.00%")
        fields = snapshot_fields(dict(data, pwm_receipt_coherent=True, pwm_compare=[5001, 0, 0]), 2, None, None)
        self.assertEqual(fields["pwm_duty"], "—")
        self.assertIn("待核对", snapshot_fields(dict(data, rt_sample_id=1), 2, None, None)["erri"])
        words[41], words[45] = 2, 17
        self.assertEqual(snapshot_fields(data, 2, None, None)["foc_reference"], "17")
        words[42] = 500
        self.assertEqual(snapshot_fields(data, 2, None, None)["foc_reference"], "—")

    def test_live_window_switch_preserves_history_when_paused(self):
        window = Studio()
        self.addCleanup(self.close_window, window)
        self.assertEqual(window.trend_window.currentData(), 20)
        for tenth in range(751):
            window.timeline.append({"tick": tenth * 5_000_000})
        window.draw_trend()
        retained = window.charts.curves["ia_a"].xData.copy()
        self.assertAlmostEqual(retained[0], 15)
        window.pause_draw.setChecked(True)
        window.timeline.append({"tick": 3_800_000_000})
        for seconds in (10, 60, 20):
            window.trend_window.setCurrentIndex(window.trend_window.findData(seconds))
            for i in window.charts.indices:
                left, right = window.charts.plots[i].getViewBox().viewRange()[0]
                self.assertAlmostEqual(right, 75)
                self.assertAlmostEqual(right - left, seconds)
            self.assertEqual(window.charts.curves["ia_a"].xData.tolist(), retained.tolist())

    def test_validity_and_tick_gaps(self):
        timeline = Timeline(frequency=50_000_000)
        ia = SERIES[0]
        sample = {"tick": (1 << 64) - 10, "groups": 2, "current_valid": True, "ia_a": 2.0}
        timeline.append(sample)
        timeline.append({**sample, "tick": 4990, "groups": 0})
        self.assertAlmostEqual(timeline.rows[-1][0], .0001)
        self.assertIsNone(measured(timeline.rows[-1][1], ia))
        timeline.interrupt()
        timeline.append({**sample, "tick": 9990, "current_valid": False})
        self.assertIsNone(timeline.rows[-2][1])
        self.assertIsNone(measured(timeline.rows[-1][1], ia))
        self.assertIsNone(measured({**sample, "ia_a": None}, ia))

        path = self.output / "motor_control_sample_validity.csv"
        recording = TrendCsv(path)
        recording.append({**sample, "sample_id": 4_294_967_295, "groups": 11,
                          "id_a": 0, "id_ref_a": .5, "ud_v": 8,
                          "position_mm": 0, "speed_mm_s": -2,
                          "position_valid": False, "speed_valid": True})
        recording.close()
        row, = csv_rows(path)
        self.assertEqual(int(row["pl_tick [50 MHz ticks]"]), sample["tick"])
        self.assertEqual(row["sample_id"], "4294967295")
        self.assertEqual(row["groups"], "11")
        self.assertEqual(row["position_valid"], "0")
        self.assertEqual((row["id_a [A]"], row["id_a_valid"]), ("0", "1"))
        self.assertEqual((row["id_ref_a [A]"], row["id_ref_a_valid"]), ("", "0"))
        self.assertEqual((row["ib_a [A]"], row["ib_a_valid"]), ("", "0"))
        self.assertEqual((row["position_mm [mm]"], row["position_mm_valid"]), ("", "0"))
        self.assertEqual(row["ud_v [V]"], "8")
        self.assertEqual(row["speed_mm_s [mm/s]"], "-2")

    def test_visible_statistics_timebase_and_gaps(self):
        window = Studio()
        self.addCleanup(self.close_window, window)
        charts = window.charts
        charts.stats_bar.show()
        charts.more.setChecked(True)
        timeline = Timeline()
        start = 500_000_000
        base = {"current_valid": True, "groups": 2}
        for i, value in enumerate((1, 3, None, 9)):
            sample = dict(base, tick=start + i * 5_000_000, sample_id=i * 500_000, ia_a=value)
            timeline.append(sample)
            timeline.append(sample)
        self.assertEqual(len(timeline.rows), 4)
        charts.show_rows(timeline.rows, 10)
        for expected in ("有效 3", "均值 4.333", "总体 σ 3.399", "RMS 5.508", "峰峰 8", "最小 1", "最大 9"):
            self.assertIn(expected, charts.stats.text())
        charts.set_timebase(True)
        self.assertEqual(charts.x.tolist(), [10., 10.1, 10.2, 10.3])
        window.pause_draw.click()
        charts.plots[1].setXRange(10.05, 10.25, padding=0)
        charts.manual_view(1, (True, True))
        charts.show_rows(timeline.rows, 10)
        self.assertIn("有效 1", charts.stats.text())
        self.assertIn("均值 3", charts.stats.text())
        charts.set_window(20)
        self.assertIn("有效 3", charts.stats.text())
        timeline.append(dict(sample, tick=sample["tick"] + 5000, sample_id=2))
        self.assertIsNone(timeline.rows[-2][1])
        timeline.append(dict(sample, tick=5000))
        self.assertEqual(len(timeline.rows), 1)
        for i in range(1800):
            timeline.append({"tick": 10000 + i*5000})
        self.assertEqual(len(timeline.rows), 1000)

    def test_tick_restart_discards_cursor_manual_view_and_statistics(self):
        window = Studio()
        self.addCleanup(self.close_window, window)
        window.show()
        charts = window.charts
        charts.stats_bar.show()
        base = {"groups": 2, "current_valid": True, "sample_id": 0}
        for second in (0, 15, 20):
            window.on_event("sample", dict(base, tick=(second + 1)*50_000_000, ia_a=12))
        window.draw_trend()
        plot = charts.plots[0]
        plot.setXRange(10, 20, padding=0)
        charts.manual_view(0, (True, True))
        QTest.qWait(100)
        center = plot.mapFromScene(plot.getViewBox().sceneBoundingRect().center())
        QTest.mouseClick(plot.viewport(), Qt.MouseButton.LeftButton, pos=center)
        self.assertFalse(window.pause_draw.isChecked())
        self.assertIn("15.000000", charts.cursor.text())
        self.assertFalse(charts.cursor.isHidden())
        window.pause_draw.setChecked(True)
        window.on_event("sample", dict(base, tick=5000, ia_a=-3))
        self.assertTrue(charts.cursor.isHidden())
        self.assertTrue(all(not marker.isVisible() for marker in charts.markers))
        self.assertTrue(window.pause_draw.isChecked())
        self.assertFalse(charts.follow)
        self.assertEqual(charts.stats.text(), "—")
        window.pause_draw.setChecked(False)
        self.assertTrue(charts.follow)
        window.draw_trend()
        self.assertEqual(plot.getViewBox().viewRange()[0], [-10, 0])
        self.assertIn("有效 1", charts.stats.text())
        self.assertIn("均值 -3", charts.stats.text())

    def test_wrap_gap_and_vertical_zoom_preserve_horizontal_view(self):
        window = Studio()
        self.addCleanup(self.close_window, window)
        timeline, charts = window.timeline, window.charts
        sample = {"groups": 2, "ia_a": 1, "current_valid": True}
        self.assertFalse(timeline.append(dict(sample, tick=2**64 - 5000)))
        self.assertFalse(timeline.append(dict(sample, tick=0)))
        self.assertFalse(timeline.append(dict(sample, tick=50_000_000)))
        self.assertAlmostEqual(timeline.rows[-1][0], 1.0001)
        self.assertEqual(sum(row is None for _, row in timeline.rows), 2)
        charts.show_rows(timeline.rows, 10)
        view = charts.plots[0].getViewBox()
        view.setYRange(-2, 2, padding=0)
        for axes in ((False, True), (True, True)):
            view.sigRangeChangedManually.emit(axes)
            self.assertTrue(charts.follow)
        self.assertFalse(timeline.append(dict(sample, tick=600_000_000)))
        charts.show_rows(timeline.rows, 10)
        self.assertAlmostEqual(view.viewRange()[0][1], 12.0001)
        self.assertEqual(view.viewRange()[1], [-2, 2])

    def test_global_feedback_lifetime(self):
        window = Studio()
        self.addCleanup(self.close_window, window)
        window.show()
        window.pause_draw.setChecked(True)
        bar = window.monitor
        self.assertTrue(all(v.text() == "—" for v in bar.values.values()))
        sample = dict(tick=5000, sample_id=500, groups=11, current_valid=True, ia_a=0,
                      ib_a=0.125, ic_a=-0.125, id_a=1, iq_a=None, position_valid=True,
                      speed_valid=False, position_mm=3, speed_mm_s=7, p0_valid=False,
                      commit_accepted=False, commit_result=0, mode=0, fault=0, alignment_state=0,
                      command_revision=0, host_receipt_revision=0)
        with patch("scripts.motor_control_studio.monitor.monotonic", return_value=1.) as clock:
            for tab in range(4):
                if tab == 2:
                    window.open_tool(window.records)
                elif tab == 3:
                    window.open_tool(window.watch)
                else:
                    window.tabs.setCurrentIndex(tab)
                sample["tick"] += 5000
                sample["ia_a"] = tab
                window.on_event("sample", sample.copy())
                self.assertTrue(bar.isVisible())
                self.assertEqual(bar.values["ia_a"].text(), f"{tab:.4f}")
                self.assertEqual(bar.values["ic_a"].text(), "-0.1250")
                self.assertEqual(bar.values["position_mm"].text(), "3.0000")
                self.assertEqual(bar.values["speed_mm_s"].text(), "—")
                self.assertEqual(bar.values["iq_a"].text(), "—")
            clock.return_value = 1.8
            window.on_event("sample", sample)
            self.assertTrue(all(v.text() == "—" for v in bar.values.values()))
            window.on_event("sample", dict(sample, tick=5000, groups=2, ib_a=float("nan")))
            self.assertEqual(bar.values["id_a"].text(), "—")
            self.assertEqual(bar.values["ib_a"].text(), "—")
            self.assertEqual(bar.values["ia_a"].text(), "3.0000")
            window.on_event("sample_gap", None)
            window.on_event("sample", dict(sample, tick=5000))
            self.assertTrue(all(v.text() == "—" for v in bar.values.values()))
            window.on_event("sample", dict(sample, tick=10000, current_valid=False))
            self.assertEqual(bar.values["ia_a"].text(), "—")
            self.assertEqual(bar.values["id_a"].text(), "1.0000")
            clock.return_value = 3.
            window.timer.timeout.emit()
            self.assertEqual(bar.values["id_a"].text(), "—")

    def test_encoder_angle_strip_qualification_and_wrap(self):
        from scripts.motor_control_studio.monitor import FeedbackStrip
        strip = FeedbackStrip()
        value = strip.values["encoder_angle_rad"]
        sample = dict(groups=3, adc_schema=2, encoder_angle_valid=True,
                      qep_buffer_requested=True, qep_feedback_qualified=True,
                      encoder_angle_rad=6.282975868, electrical_angle_rad=0.5)
        strip.update_sample(sample)
        self.assertEqual(value.text(), "6.2830")
        strip.update_sample(dict(sample, encoder_angle_rad=0.0))
        self.assertEqual(value.text(), "0.0000")
        for flag in ("encoder_angle_valid", "qep_buffer_requested", "qep_feedback_qualified"):
            strip.update_sample(dict(sample, **{flag: False}))
            self.assertEqual(value.text(), "—")
        strip.update_sample(sample)
        with patch("scripts.motor_control_studio.monitor.monotonic", return_value=strip.received+1):
            self.assertTrue(strip.expire())
        self.assertEqual(value.text(), "—")
        strip.update_sample(sample)
        strip.reset_session()
        self.assertEqual(value.text(), "—")

    def test_mbdl4_worker(self):
        # Real QThread, client and TCP. Only the remote response timing and
        # firmware decisions are scripted here. C decisions have separate tests.
        for case in ("retry", "slow", "trickle", "disconnect", "stop_timeout", "stop_mismatch"):
            with self.subTest(case=case), socket.socket() as listener:
                listener.bind(("127.0.0.1", 0))
                listener.listen()
                worker = Connection(*listener.getsockname())
                events, seen = [], []
                worker.event.connect(lambda topic, data: events.append((topic, data)))
                blocked, release, done = Event(), Event(), Event()

                def serve():
                    armed = False
                    try:
                        with listener.accept()[0] as conn, conn.makefile("rb") as stream:
                            for line in stream:
                                seq, verb, *args = line.split()
                                key = Action(int(args[0])) if verb == b"command" else verb.decode()
                                seen.append(key)
                                response = dict(id=int(seq))
                                if key == "version":
                                    response.update(protocol=1, schema=1, hardware_profile=3,
                                        application_id=0x4158520d, pl_interface_id=0x41584205,
                                        adc_schema=2, an706_nominal=True, qep_feedback=True,
                                        mbdl4_control=True, external_outputs=True)
                                    from scripts.motor_control_studio.parameters import CONFIG
                                    response.update(params=CONFIG["fingerprint"], pl_hash=CONFIG["pl_hash"])
                                elif key == "sample":
                                    response.update(sample={})
                                elif key == "diagnostics":
                                    blocked.set()
                                    if case == "slow":
                                        release.wait(1)
                                        done.wait(.12)
                                    elif case == "disconnect":
                                        release.wait(1)
                                        return
                                    elif case == "trickle":
                                        for _ in range(15):
                                            conn.sendall(b" ")
                                            if done.wait(.1):
                                                return
                                elif isinstance(key, Action):
                                    decision = 0
                                    if key == Action.ARM_MBDL4:
                                        armed = True
                                    if key == Action.PAUSE:
                                        decision = (6 if seen.count(key) == 1 else 0) if case == "retry" else 7
                                        armed = bool(decision)
                                    if key == Action.STOP:
                                        if case == "stop_timeout":
                                            done.wait(2)
                                            return
                                        armed = False
                                    response.update(decision=decision)
                                response.update(armed=armed, drive_status=63 if armed else 32)
                                if case == "stop_mismatch" and key == Action.STOP:
                                    response["drive_status"] = 63
                                conn.sendall((json.dumps(response)+"\n").encode())
                    except ConnectionError:
                        pass

                def command(action):
                    worker.submit("command", action, Mode.CURRENT, 1, {})

                thread = Thread(target=serve, daemon=True)
                thread.start()
                worker.start()
                try:
                    until(lambda: "sample" in seen)
                    command(Action.ARM_MBDL4)
                    command(Action.PAUSE)
                    until(lambda: "drive-heartbeat" in seen)
                    worker.submit("download", self.output / "blocked.csv")
                    until(lambda: any(t == "download_error" for t, _ in events))
                    self.assertNotIn("trace-status", seen)
                    if case == "retry":
                        command(Action.PAUSE)
                        until(lambda: seen.count(Action.PAUSE) == 2 and "status" in seen[seen.index("drive-heartbeat"):])
                        before = seen.count("drive-heartbeat")
                        QTest.qWait(1100)
                        self.assertEqual(seen.count("drive-heartbeat"), before)
                        continue
                    worker.submit("request", "diagnostics")
                    until(blocked.is_set)
                    command(Action.SETPOINT)
                    started = monotonic()
                    command(Action.STOP)
                    release.set()
                    if case == "slow":
                        until(lambda: any(t == "reply" and data[0] == Action.STOP for t, data in events))
                        self.assertEqual(seen[seen.index("diagnostics")+1], Action.STOP)
                    else:
                        until(lambda: not worker.isRunning())
                        until(lambda: any(t == "error" and "未确认" in data for t, data in events))
                        self.assertEqual(Action.STOP in seen, case.startswith("stop_"))
                    elapsed = monotonic()-started
                    print("MBDL4_STOP", case, round(elapsed, 3))
                    self.assertLess(elapsed, .95)
                    QTest.qWait(60)
                    self.assertNotIn(Action.SETPOINT, seen)
                finally:
                    release.set()
                    done.set()
                    worker.submit("disconnect")
                    self.assertTrue(worker.wait(2500))
                    thread.join(2)
                    QTest.qWait(10)

    @unittest.skipUnless(os.getenv("MC_TEST_ROOT"), "requires paired offline exports")
    def test_mbdl4_studio_limits(self):
        from scripts.motor_control_studio.parameters import CONFIG
        for name in ("formal_test", "reduced_test"):
            run = Path(os.environ["MC_TEST_ROOT"]) / name
            cfg = json.loads((run / "motor.json").read_text())
            with patch.dict(CONFIG, cfg), Loopback(build_fixture(
                    self.compiler, self.output, 3, unified=True, mbdl4=True, run=run)) as board:
                window = self.setup_window(board)
                try:
                    self.assertTrue(window.params.property("confirmed"))
                    for field, key in (("iq_a","iq_limit"), ("position_mm","x_soft"), ("speed_mm_s","v_limit")):
                        self.assertEqual(window.refs[field].maximum(), cfg["values"][key])
                    self.assertIn(str(cfg["values"]["align_n"]), window.params.toPlainText())
                    self.assertIn("仅限离线模拟", window.params.toPlainText())
                    self.assertIn("构建保护值", window.params.toPlainText())
                    self.assertIn(f"{cfg['values']['i_trip']:g} A峰值", window.params.toPlainText())
                finally:
                    window.close()

    def test_saved_workspace_and_experiment_comparison(self):
        window = Studio()
        self.addCleanup(self.close_window, window)
        window.resize(2560, 1440)
        window.show()
        QApplication.processEvents()
        ws = window.workspace
        self.assertEqual([item.text() for item in window.nav], ["实时控制", "设备状态", "实验记录"])
        sizes = window.columns.sizes()
        for width, pct in zip(sizes, (18, 62, 20)):
            self.assertAlmostEqual(width/sum(sizes), pct/100, delta=.001)
        window.charts.set_preset((3, 2))
        window.charts.resize_plots([60, 40])
        heights = window.charts.heights()
        window.charts.maximize(3)
        ws.maximize()
        self.assertEqual(window.columns.sizes()[::2], [0, 0])
        self.assertTrue(window.actions[Action.STOP].isVisible())
        ws.maximize()
        window.charts.maximize(3)
        self.assertEqual(window.charts.heights(), heights)
        self.assertEqual(window.columns.sizes(), sizes)
        for side in (0, 2):
            ws.fold(side)
            self.assertEqual(window.columns.sizes()[side], 0)
            ws.fold(side)
            self.assertEqual(window.columns.sizes(), sizes)
        ws.activate("调参优先")
        window.go_task(2)
        window.open_tool(window.watch)
        from scripts.motor_control_studio.monitor import FIELDS
        window.watch.table.selectRow(list(FIELDS).index("qep_count"))
        window.favorite(plot=True)
        self.assertIn("qep_count", ws.tuning.favorites)
        self.assertEqual(window.charts.indices, (3, 2, 9))
        window.charts.set_color("qep_count", "#2264ad")
        window.charts.channels["speed_ref_mm_s"].setChecked(False)
        window.trend_window.setCurrentIndex(0)
        window.prep_summary.setChecked(False)
        window.refs["speed_mm_s"].setValue(3)
        ws.name.setText("速度环实验")
        ws.save_as()
        ws.name.setText("编码器调试")
        ws.rename()
        ws.activate("全屏观测")
        ws.activate("编码器调试")
        self.assertEqual(ws.weights, [15, 55, 30])
        window.close()
        fresh = Studio()
        self.addCleanup(self.close_window, fresh)
        fresh.resize(1366, 768)
        fresh.show()
        QApplication.processEvents()
        self.assertIsNone(fresh.worker)
        self.assertEqual(fresh.mode.currentData(), Mode.IDLE)
        self.assertEqual(fresh.refs["speed_mm_s"].value(), 0)
        self.assertEqual(fresh.workspace.layouts.currentText(), "编码器调试")
        self.assertEqual(fresh.charts.indices, (3, 2, 9))
        self.assertEqual(fresh.charts.colors["qep_count"], "#2264ad")
        self.assertFalse(fresh.charts.channels["speed_ref_mm_s"].isChecked())
        self.assertIn("qep_count", fresh.workspace.tuning.favorites)
        self.assertFalse(fresh.prep_summary.isChecked())
        self.assertEqual(fresh.trend_window.currentIndex(), 0)
        fresh.workspace.remove()
        self.assertFalse(fresh.workspace.custom)
        self.assertEqual(fresh.workspace.weights, [18, 62, 20])

        exp = fresh.experiments
        fresh.nav[2].click()
        for session in (1, 2):
            path = self.output / f"overlay-{session}.csv"
            trend = TrendCsv(path)
            for i in range(5):
                trend.append(dict(tick=5000*(i+session), sample_id=500*i, groups=1,
                                  speed_valid=i != 2, speed_mm_s=i*session,
                                  current_valid=False, position_valid=False))
            trend.close()
            fresh.records.open_record(path)
            until(lambda: fresh.records.csv_job is None)
            exp.list.item(0).setCheckState(Qt.CheckState.Checked)
        exp.name.setText("第二次")
        exp.note.setText("测试无效点")
        exp.save()
        exp.query.setText("无效点")
        self.assertTrue(exp.list.item(1).isHidden())
        exp.query.clear()
        exp.compare.click()
        until(lambda: exp.stack.currentIndex() == 1)
        self.assertIn("第二次", exp.overlay.stats.toPlainText())
        self.assertEqual(exp.overlay.stats.toPlainText().count("4 点"), 2)
        self.assertEqual(exp.overlay.lines[0][1][0], 0)
        path = self.output / "comparison.csv"
        exp.overlay.export(path)
        self.assertEqual(len(csv_rows(path)), 10)
        self.assertIsNone(fresh.worker)

    def test_symbols_search_and_header(self):
        from scripts.motor_control_studio.monitor import LIVE
        from scripts.motor_control_studio.telemetry import REFERENCE_FIELDS
        window = Studio()
        self.addCleanup(self.close_window, window)
        window.resize(1366, 768)
        window.show()
        QTest.qWait(120)
        controls = window.workspace.tuning
        chart = window.charts
        self.assertEqual(window.connection_state.text(), "未连接")
        self.assertEqual(chart.hints[0].toPlainText(), "未连接")
        self.assertEqual(chart.stats.text(), "—")
        labels = [x.text() for x in window.findChildren(QLabel) if x.isVisible()]
        self.assertEqual(sum("未连接" in x for x in labels), 1)
        self.assertFalse(any("未知" in x or "未提交" in x or "无新鲜" in x for x in labels))
        for text, key in (("v_ref", "speed_ref_mm_s"), ("速度参考", "speed_ref_mm_s"),
                          ("速度 参考", "speed_ref_mm_s"), ("speed_ref_mm_s", "speed_ref_mm_s"),
                          ("ia", "ia_a"), ("A相电流", "ia_a"), ("θe", "encoder_angle_rad")):
            controls.query.setText(text)
            self.assertEqual(list(controls.rows), [key])
            window.watch.search.setText(text)
            visible = [window.watch.table.item(i, 2).text() for i in range(window.watch.table.rowCount())
                       if not window.watch.table.isRowHidden(i)]
            self.assertEqual(visible, [key])
        controls.query.clear()
        self.assertEqual({LIVE[k][0] for k in REFERENCE_FIELDS}, {"v_ref", "x_ref", "id_ref", "iq_ref"})
        for key in LIVE:
            pen = chart.curves[key].opts["pen"]
            self.assertEqual(pen.style(), Qt.PenStyle.DashLine if key in REFERENCE_FIELDS else Qt.PenStyle.SolidLine)
        for i in (0, 1, 2, 0):
            window.tabs.setCurrentIndex(i)
            if i == 0:
                window.workspace.maximize()
            QApplication.processEvents()
            buttons = (window.connect_button, window.settings_button, window.actions[Action.STOP])
            for btn in buttons:
                self.assertTrue(btn.isVisible())
                self.assertEqual((btn.width(), btn.height()), (134 if btn is buttons[-1] else 76, 36))
            self.assertEqual([b.x()-a.x()-a.width() for a, b in zip(buttons, buttons[1:])], [8, 8])
            self.assertEqual(window.disconnect_button.size(), buttons[0].size())

    def test_setpoint_readback_identity_and_quality(self):
        from scripts.motor_control_studio.selection import Edits, Phase
        from test_studio_performance import speed_sample
        edits = Edits()
        values = {"speed_mm_s": 2., "id_a": 0.}
        edits.begin(Mode.SPEED, values)
        self.assertEqual(edits.phase, Phase.SENDING)
        edits.reply(Action.SETPOINT, dict(decision=2), Mode.SPEED, values, "超限")
        self.assertEqual(edits.phase, Phase.REJECTED)
        self.assertEqual(edits.baseline["speed_mm_s"], 0)
        edits.reply(Action.SETPOINT, dict(decision=0, accepted_revision=11), Mode.SPEED, values, "")
        status = dict(selection_confirmed=True, selected_mode=Mode.SPEED, dispatched_revision=11)
        sample = dict(speed_sample(1, 2, 1.7), command_revision=11)
        for mismatch in ({"command_revision": 10}, {"speed_ref_mm_s": -2}, {"speed_valid": False},
                         {"mode": 3}, {"groups": 0}, {"reference_permitted": False}):
            edits.readback(status, sample | mismatch)
            self.assertEqual(edits.phase, Phase.WAITING)
        edits.readback(status, sample)
        self.assertEqual(edits.field_phase("speed_mm_s"), Phase.APPLIED)
        self.assertEqual(edits.field_phase("id_a"), Phase.WAITING)
        edits.readback({}, {})
        self.assertEqual(edits.phase, Phase.UNKNOWN)

    def test_legend_clicks(self):
        from test_studio_performance import speed_sample
        w = Studio()
        self.addCleanup(self.close_window, w)
        w.resize(1366, 768)
        w.show()
        w.draw_trend()
        rows = [(i/10, speed_sample(i, 2, i/10)) for i in range(100)]
        for case in ("follow", "paused", "cursors", "replay"):
            with self.subTest(case=case):
                if case == "replay":
                    w.open_tool(w.records)
                c = w.records.charts if case == "replay" else w.charts
                c.choose((3,))
                c.show_rows(rows)
                w.pause_draw.setChecked(case != "follow")
                c.mode_button.setChecked(case == "cursors")
                c.stats_action.setChecked(True)
                c.selection.setCurrentIndex(c.selection.findData("speed_mm_s"))
                plot = c.plots[3]
                QTest.qWait(90)
                def snapshot():
                    return (c.follow, w.pause_draw.isChecked(), tuple(c.positions), plot.viewRange()[0],
                            c.mode_button.isChecked(), w.trend_file, c.window, w.trend_status.text())
                before = snapshot()
                self.assertEqual(len(c.positions), 2 if case == "cursors" else 0)
                for visible in (False, True):
                    sample = c.legends[3].items[0][0]
                    pos = plot.mapFromScene(sample.mapToScene(sample.boundingRect().center()))
                    QTest.mouseClick(plot.viewport(), Qt.MouseButton.LeftButton, pos=pos)
                    QApplication.processEvents()
                    self.assertEqual(c.curves["speed_mm_s"].isVisible(), visible)
                    self.assertEqual(c.channels["speed_mm_s"].isChecked(), visible)
                    self.assertEqual(snapshot(), before)
                    self.assertEqual("均值" in c.stats.text(), visible)

    def test_analysis_selection(self):
        from test_studio_performance import speed_sample
        w = Studio()
        self.addCleanup(self.close_window, w)
        w.show()
        r, panel = w.records, w.experiments.analysis
        w.open_tool(r)
        def record(name, mode, valid=True, count=50):
            path = self.output / (name + ".csv")
            writer = TrendCsv(path)
            for i in range(count):
                writer.append(dict(speed_sample(i, 1, .7), mode=mode, reference_permitted=valid,
                                   position_valid=True, position_ref_mm=1., position_mm=.7,
                                   groups=13, iq_ref_a=1, iq_a=.7, id_ref_a=.5, id_a=.2))
            writer.close()
            return path
        speed = record("speed", 2)
        position = record("position", 3)
        current = record("current", 1, count=410)
        missing = record("invalid", 3, False)
        def check(path, pair, index):
            r.open_record(path)
            until(lambda: r.csv_job is None)
            self.assertEqual(panel.pair.currentData(), pair)
            self.assertIs(panel.plot, r.charts.plots[index])
            self.assertIn(index, r.charts.indices)
            self.assertIn(panel.region, panel.plot.getPlotItem().items)
            self.assertFalse(panel.step.isVisible())
        for first, index, name in ((position, 2, "位置"), (current, 1, "Id")):
            with self.subTest(first=name):
                panel.path = None
                panel.pair.setCurrentIndex(0)
                check(first, name, index)
        check(speed, "速度", 3)
        check(position, "位置", 2)
        panel.run.click()
        until(lambda: not w.library.jobs.pending)
        self.assertEqual(panel.values["RMSE"].text(), "0.3 mm", panel.message.text())
        self.assertIn("50 点", panel.message.text())
        check(current, "Id", 1)
        panel.pair.setCurrentIndex(panel.pair.findData("Iq"))
        panel.region.setRegion((1., 3.))
        r.next_page.click()
        until(lambda: r.csv_job is None)
        self.assertEqual(panel.pair.currentData(), "Iq")
        self.assertEqual(panel.region.getRegion(), (1., 3.))
        panel.run.click()
        until(lambda: not w.library.jobs.pending)
        check(speed, "速度", 3)
        check(current, "Iq", 12)
        self.assertEqual(panel.values["RMSE"].text(), "0.3 A")
        self.assertEqual(panel.region.getRegion(), (1., 3.))
        check(missing, "位置", 2)
        panel.run.click()
        until(lambda: not w.library.jobs.pending)
        self.assertIn("有效参考", panel.message.text())
        self.assertNotIn("文件操作失败", panel.message.text())
        self.assertTrue(panel.grid.isHidden())
        split = self.output / "two-segments.csv"
        split.write_bytes(speed.read_bytes() + position.read_bytes().split(b"\n", 1)[1])
        check(split, "速度", 3)
        r.next_page.click()
        until(lambda: r.csv_job is None)
        self.assertEqual((panel.segment, panel.pair.currentData()), (2, "位置"))
        self.assertIs(panel.plot, r.charts.plots[2])
        panel.run.click()
        until(lambda: not w.library.jobs.pending)
        r.prev_page.click()
        until(lambda: r.csv_job is None)
        self.assertEqual((panel.segment, panel.pair.currentData()), (1, "速度"))
        self.assertTrue(panel.grid.isHidden())
        r.next_page.click()
        until(lambda: r.csv_job is None)
        self.assertFalse(panel.grid.isHidden())
        self.assertEqual(panel.values["RMSE"].text(), "0.3 mm")

    def sample_workspace(self):
        w = Studio()
        self.addCleanup(self.close_window, w)
        w.resize(1920, 1080)
        w.show()
        QApplication.processEvents()
        w.draw_trend()
        rows = [(n / 10, dict(groups=15, mode=Mode.SPEED, reference_permitted=True,
                              tick=n * 5_000_000, sample_id=n * 500_000,
                              current_valid=True, speed_valid=True, position_valid=True,
                              ia_a=n % 5 - 2, ib_a=1., ic_a=1 - n % 5, current_sum_a=0.,
                              id_a=-.1, iq_a=.2, id_ref_a=0., iq_ref_a=.25,
                              speed_ref_mm_s=-2., speed_mm_s=-1.9, position_mm=-n / 10,
                              idc_a=.5, vdc_v=24., foc_vdc_v=23.9,
                              qep_buffer_requested=True, qep_feedback_qualified=True, qep_count=-n,
                              encoder_angle_rad=n / 20, encoder_angle_valid=True)) for n in range(100)]
        w.charts.show_rows(rows, 20)
        return w

    def click_wave(self, w, task):
        from PySide6.QtWidgets import QPushButton
        for btn in (w.nav[1], w.device.buttons[task]):
            QTest.mouseClick(btn, Qt.MouseButton.LeftButton)
            QApplication.processEvents()
        panel = w.device.pages[task].parentWidget()
        wave = next(b for b in panel.findChildren(QPushButton) if "查看波形" in b.text())
        self.assertTrue(wave.isVisible())
        QTest.mouseClick(wave, Qt.MouseButton.LeftButton)
        QApplication.processEvents()
        self.assertIs(w.tabs.currentWidget(), w.live)

    def test_display_scale(self):
        from scripts.motor_control_studio.style import configure_scale, saved_scale
        w = Studio()
        self.addCleanup(self.close_window, w)
        w.open_tool(w.connection)
        with patch.dict(os.environ, {"QT_SCALE_FACTOR": "1.25"}):
            self.assertEqual(w.ui_scale.currentText(), "跟随系统")
            configure_scale(w.settings)
            self.assertEqual(os.environ["QT_SCALE_FACTOR"], "1.25")
            w.ui_scale.setCurrentIndex(w.ui_scale.findData(110))
            self.assertEqual(os.environ["QT_SCALE_FACTOR"], "1.25")
            w.close()
            reopened = Studio()
            self.addCleanup(self.close_window, reopened)
            self.assertEqual(reopened.ui_scale.currentData(), 110)
            configure_scale(reopened.settings)
            self.assertAlmostEqual(float(os.environ["QT_SCALE_FACTOR"]), 1.375)
            reopened.scale_reset.click()
            self.assertEqual(saved_scale(reopened.settings), 100)
            reopened.settings.setValue("uiScale", "invalid")
            self.assertEqual(saved_scale(reopened.settings), 100)

    def test_scope_readability(self):
        w = self.sample_workspace()
        t = w.workspace.tuning
        from scripts.motor_control_studio.telemetry import REFERENCE_FIELDS
        for ref, key in REFERENCE_FIELDS.items():
            self.assertEqual(t.rows[ref]+1, t.rows[key])
        self.assertNotIn("kp_acr", t.rows)
        t.filter.setCurrentText("全部变量")
        self.assertEqual(t.table.item(t.rows["iq_limit"], 0).text(), "iq 给定限幅")
        for key in ("kp_acr", "v_limit", "rs"):
            self.assertTrue(t.table.item(t.rows[key], 0).data(Qt.ItemDataRole.UserRole + 1))
        c = w.charts
        c.choose((3, 2))
        c.more.setChecked(True)
        c.place(1)
        c.place(4)
        c.scope_range.setCurrentIndex(1)
        for width, height in ((2560, 1440), (1920, 1080), (1536, 864), (1366, 768)):
            w.resize(width, height)
            QTest.qWait(80)
            buttons = (w.channel_menu, w.plot_config, w.trend_window, w.record_button)
            self.assertEqual(len({(b.y(), b.height()) for b in buttons}), 1)
            for label in (c.stats, c.cursor):
                for group in label.groups:
                    for field in group:
                        self.assertIn(field, label.text())
                for line in label.text().splitlines():
                    self.assertLessEqual(label.fontMetrics().horizontalAdvance(line), label.width())
                self.assertGreaterEqual(label.height(), label.sizeHint().height())
            self.assertIn("均值 -1.9", c.stats.text())
            self.assertIn("Δy  +0 mm/s", c.cursor.text())
            self.assertFalse(w.mode.isVisible())
            self.assertTrue(w.welcome.isVisible())
        from PySide6.QtWidgets import QStyle, QStyleOptionComboBox
        c.choose((9, 10))
        QApplication.processEvents()
        for combo in (c.selection, c.scope_range, w.trend_window):
            option = QStyleOptionComboBox()
            combo.initStyleOption(option)
            box = combo.style().subControlRect(QStyle.ComplexControl.CC_ComboBox, option,
                                               QStyle.SubControl.SC_ComboBoxEditField, combo)
            self.assertGreaterEqual(box.width(), combo.fontMetrics().horizontalAdvance(combo.currentText()))
        w.go_task(2)
        QApplication.processEvents()
        for button in (w.device.mark_button, w.device.monitor_button):
            self.assertGreaterEqual(button.width(), button.sizeHint().width())
            self.assertLessEqual(button.width(), 200)

    def test_device_waveforms(self):
        import numpy as np
        targets = [((0,), {"ia_a": "A", "ib_a": "A", "ic_a": "A"}),
                   ((9, 10), {"qep_count": "count", "encoder_angle_rad": "rad"}),
                   ((5, 6), {"idc_a": "A", "vdc_v": "V", "foc_vdc_v": "V"}),
                   ((3, 2), {"speed_mm_s": "mm/s", "speed_ref_mm_s": "mm/s",
                             "position_mm": "mm", "position_ref_mm": "mm"}),
                   ((1, 12), {"id_a": "A", "iq_a": "A", "id_ref_a": "A", "iq_ref_a": "A"})]
        w = self.sample_workspace()
        for restart in (False, True):
            for task, (indices, fields) in zip((1, 2, 3, 4, 0), targets):
                with self.subTest(restart=restart, task=task):
                    w.workspace.reset_standard()
                    if restart:
                        w.close()
                        w = self.sample_workspace()
                    c = w.charts
                    rows = c.rows
                    with patch.object(w, "send") as sent:
                        self.click_wave(w, task)
                        sent.assert_not_called()
                    self.assertEqual(c.indices, indices)
                    for key, unit in fields.items():
                        curve = c.curves[key]
                        self.assertTrue(c.channels[key].isChecked(), key)
                        self.assertTrue(curve.isVisible(), key)
                        self.assertTrue(any(c.legends[i].getLabel(curve) is not None for i in indices))
                        self.assertEqual(c.units[key], unit)
                        self.assertEqual(len(curve.yData), 100)
                        if key == "position_ref_mm":
                            self.assertTrue(np.isnan(curve.yData).all())
                        else:
                            np.testing.assert_array_equal(curve.yData, [row[key] for _, row in rows])
                    self.assertEqual(c.signal_button.text(), "信号 · " + c.presets[indices].text())

    def test_standard_statistics(self):
        w = self.sample_workspace()
        c = w.charts
        self.assertTrue(w.show_mode.isChecked())
        w.show_mode.setChecked(False)
        c.add_signal("current_sum_a")
        c.selection.setCurrentIndex(c.selection.findData("current_sum_a"))
        self.assertIn("有效 100", c.stats.text())
        self.assertIn("均值 0", c.stats.text())
        c.channels["ib_a"].setChecked(False)
        w.workspace.name.setText("收藏视图")
        w.workspace.save_as()
        w.workspace.activate("标准布局")
        self.assertEqual(c.selection.currentData(), "current_sum_a")
        self.assertIn("有效 100", c.stats.text())
        w.close()
        w = self.sample_workspace()
        self.assertFalse(w.show_mode.isChecked())
        self.assertEqual(w.charts.selection.currentData(), "current_sum_a")
        w.charts.stats_action.setChecked(False)
        w.charts.scope_range.setCurrentIndex(1)
        w.workspace.reset_standard()
        self.assertTrue(w.charts.stats_bar.isVisible())
        self.assertEqual(w.charts.scope_range.currentIndex(), 0)
        for restart in (False, True):
            if restart:
                w.close()
                w = self.sample_workspace()
            c = w.charts
            self.assertEqual(c.selection.currentData(), "ia_a")
            self.assertTrue(w.show_mode.isChecked())
            for metric in ("有效 100", "最小 -2", "最大 2", "均值 0"):
                self.assertIn(metric, c.stats.text())
        stale = w.workspace.snapshot()
        stale["stat"] = "current_sum_a"
        w.workspace.restore(stale)
        self.assertEqual(c.selection.currentData(), "ia_a")
        w.workspace.activate("收藏视图")
        self.assertFalse(w.show_mode.isChecked())
        self.assertFalse(c.channels["ib_a"].isChecked())
        self.assertEqual(c.selection.currentData(), "current_sum_a")
        c.choose((0,))
        self.assertEqual(c.selection.currentData(), "ia_a")
        c.channels["ia_a"].setChecked(False)
        c.set_preset((0, 3))
        self.assertEqual(c.selection.currentData(), "ib_a")
        c.maximize(3)
        self.assertEqual(c.selection.currentData(), "speed_mm_s")
        c.maximize(3)
        self.assertEqual(c.selection.currentData(), "ib_a")
        for key in ("ib_a", "ic_a"):
            c.channels[key].setChecked(False)
        c.set_preset((0,))
        self.assertEqual(c.stats.text(), "—")
        c.choose((0,))
        c.show_rows([])
        self.assertEqual(c.stats.text(), "—")

    def test_restore_standard(self):
        from PySide6.QtWidgets import QPushButton
        def reopen():
            window = Studio()
            window.resize(1920, 1080)
            window.show()
            QApplication.processEvents()
            self.addCleanup(self.close_window, window)
            return window
        w = reopen()
        ws, c = w.workspace, w.charts
        self.assertEqual(c.indices, (0,))
        c.channels["current_sum_a"].setChecked(True)
        c.set_preset((0, 11))
        ws.tuning.favorites.add("ia_a")
        ws.name.setText("旧双图")
        ws.save_as()
        ws.activate("波形优先")
        ws.activate("标准布局")
        self.assertEqual(c.indices, (0, 11))
        w.close()
        w = reopen()
        ws, c = w.workspace, w.charts
        self.assertEqual(c.indices, (0, 11))
        with patch.object(w, "send") as sent:
            ws.maximize()
            ws.manage.click()
            next(b for b in ws.editor.findChildren(QPushButton) if b.text() == "恢复标准").click()
            self.assertEqual(c.indices, (0,))
            self.assertFalse(c.channels["current_sum_a"].isChecked())
            self.assertEqual(c.signal_button.text(), "信号 · 三相电流")
            self.assertEqual(ws.weights, [18, 62, 20])
            self.assertEqual({k for k, a in c.channels.items() if a.isChecked()}, {"ia_a", "ib_a", "ic_a"})
            self.assertEqual(len(c.legends[0].items), 3)
            c.add_signal("current_sum_a")
            self.assertEqual(len(c.legends[0].items), 4)
            ws.reset_standard()
            self.assertIsNone(c.solo)
            sent.assert_not_called()
        w.close()
        w = reopen()
        self.assertEqual(w.charts.indices, (0,))
        self.assertIn("ia_a", w.workspace.tuning.favorites)
        w.workspace.activate("旧双图")
        self.assertEqual(w.charts.indices, (0, 11))
        self.assertTrue(w.charts.channels["current_sum_a"].isChecked())

    def test_scope_measurements(self):
        window = Studio()
        self.addCleanup(self.close_window, window)
        window.show()
        QApplication.processEvents()
        c = window.charts
        self.assertEqual(c.indices, (0,))
        self.assertFalse(c.curves["current_sum_a"].isVisible())
        with patch.object(window, "send") as sent:
            c.choose((3,))
            c.add_signal("position_mm")
            self.assertEqual(c.indices, (3, 2))
            timeline = Timeline()
            for n, v in enumerate((0, -1, None, 1, 2)):
                sample = dict(tick=n*5000000, sample_id=n*500000, speed_valid=True, groups=1,
                              speed_mm_s=v, speed_ref_mm_s=0, mode=2, reference_permitted=True)
                timeline.append(sample)
                timeline.append(sample)
            c.show_rows(timeline.rows)
            c.more.setChecked(True)
            c.update_stats()
            self.assertIn("有效 4", c.stats.text())
            self.assertIn("中位数 0.5", c.stats.text())
            c.place(.1)
            c.place(.3)
            c.scope_range.setCurrentIndex(1)
            self.assertIn("有效 2", c.stats.text())
            for value in ("Δy  +2 mm/s", "Δt  0.2 s", "5 Hz"):
                self.assertIn(value, c.cursor.text())
            for i in c.indices:
                self.assertAlmostEqual(c.markers[i].value(), .1)
                self.assertAlmostEqual(c.second[i].value(), .3)
            c.place(0)
            c.place(0)
            self.assertIn("不可用", c.cursor.text())
            c.drag_mode("框选放大")
            view = c.plots[3].getViewBox()
            self.assertEqual(view.state["mouseMode"], view.RectMode)
            view.setRange(xRange=(.1, .3), yRange=(-2, 3), padding=0)
            c.manual_view(3, [True, True])
            self.assertEqual(c.plots[2].viewRange()[0], [.1, .3])
            for mode, expected in (("仅横轴", [True, False]), ("仅纵轴", [False, True]), ("平移", [True, True])):
                c.drag_mode(mode)
                self.assertEqual(view.state["mouseEnabled"], expected)
            c.curves["speed_mm_s"].hide()
            self.assertFalse(c.channels["speed_mm_s"].isChecked())
            c.channels["speed_mm_s"].trigger()
            c.configure("speed_mm_s", 3, 2.5)
            window.return_live()
            self.assertTrue(c.follow)
            self.assertFalse(window.pause_draw.isChecked())
            sent.assert_not_called()

    def test_portable_experiments(self):
        import shutil
        import math
        from scripts.motor_control_studio.archive import discover, reserve, write_manifest
        from test_studio_performance import speed_sample

        window = Studio("127.0.0.1", 5555, demo_port=5555)
        self.addCleanup(self.close_window, window)
        window.resize(1920, 1080)
        window.show()
        lib = window.library
        until(lambda: not lib.jobs.pending)
        self.assertFalse(lib.root.exists())
        group = "06_速度环实验"
        # Deterministic device-shaped CSV, independent of the network fixture.
        for num, name in enumerate(("速度阶跃", "反向阶跃", "算法对照")):
            if num == 2:
                group = "08_控制算法对比"
            path, data = reserve(lib.root, group, name, "PC 趋势",
                                 dict(time=f"2026-12-23 14:3{num}:00", events=["14:30:00  参考切换"],
                                      snapshot={"设备回读": {"模式": "速度控制", "参考 (mm/s)": 2},
                                                "本机构建": {"速度环 Kp": "只读"}}))
            csv = TrendCsv(path)
            sign = -1 if num == 1 else 1
            for i in range(240):
                t = max(0, i-40)*.1
                y = 2 - 2*math.exp(-.65*t)*(math.cos(1.1*t)+.59*math.sin(1.1*t))
                csv.append(speed_sample(i, sign*2 if i >= 40 else 0, sign*y))
            csv.close()
            data.update(state="已保存", sampling="离线示例 · 240 帧")
            write_manifest(path.parent, data)
        lib.scan(lib.root)
        e = window.experiments
        until(lambda: e.list.count() == 3)
        window.open_tool(window.records)
        e.list.setCurrentRow(2)
        e.note.setText("离线模拟 · 单次阶跃")
        e.save()
        e.open_entry()
        until(lambda: window.records.csv_job is None)
        panel = e.analysis
        panel.region.setRegion((1, 22))
        panel.run.click()
        until(lambda: not lib.jobs.pending)
        self.assertNotEqual(panel.values["Tr"].text(), "—", panel.message.text())
        self.assertTrue(panel.step.isVisible())
        window.records.png.click()
        until(lambda: not window.records.png_timer.isActive() and not lib.jobs.pending)
        window.records.export.click()
        until(lambda: not lib.jobs.pending)
        panel.region.setRegion((2, 23))
        panel.run.click()
        until(lambda: not lib.jobs.pending)
        self.assertEqual(panel.saved.count(), 2)
        if self.screenshots:
            for width, height in ((1920, 1080), (1366, 768)):
                window.resize(width, height)
                QApplication.processEvents()
                QApplication.processEvents()
                self.assertTrue(window.grab().save(str(self.screenshots / f"analysis-{width}.png")))
        copy = self.output / "portable"
        shutil.copytree(lib.root, copy)
        entries, errors = discover(copy)
        self.assertFalse(errors)
        self.assertEqual(len(entries), 3)
        local = QSettings(str(self.output / "fresh-library.ini"), QSettings.Format.IniFormat)
        local.setValue("experimentRoot", str(copy))
        with patch("scripts.motor_control_studio.window.QSettings", return_value=local):
            fresh = Studio()
        self.addCleanup(self.close_window, fresh)
        fresh.show()
        fresh.open_tool(fresh.records)
        e = fresh.experiments
        until(lambda: e.list.count() == 3)
        e.query.setText("离线模拟")
        e.list.setCurrentRow(2)
        entry = e.index[e.selected()]
        self.assertIn("参考切换", e.timeline.toPlainText())
        self.assertEqual(entry["snapshot"]["设备回读"]["参考 (mm/s)"], 2)
        self.assertEqual(len(entry["exports"]), 2)
        for file in entry["exports"]:
            self.assertTrue((Path(e.selected()).parent / file).exists())
        e.open_entry()
        until(lambda: fresh.records.csv_job is None)
        self.assertEqual(e.analysis.saved.count(), 2)
        self.assertTrue(e.analysis.step.isVisible())
        e.query.clear()
        for i in (1, 2):
            e.list.item(i).setCheckState(Qt.CheckState.Checked)
        e.start_compare()
        until(lambda: e.compare.isEnabled())
        self.assertEqual(len(e.overlay.lines), 2)

    def test_record_categories(self):
        with Loopback(build_fixture(self.compiler, self.output, 3, unified=True, mbdl4=True, e2=True)) as board:
            board.c.fixture_e2_stream(1)
            w = self.setup_window(board)
            lib = w.library
            root = lib.root
            self.assertFalse(root.exists())
            for n, group in enumerate((5, 5, 6)):
                lib.category.setCurrentIndex(group)
                w.start_trend_button.click()
                until(lambda: w.trend_file is not None)
                path = w.trend_file.path
                self.assertTrue(path.parents[1].name.startswith(f"{group+1:02}_"))
                self.assertTrue(path.parent.name.endswith("_002" if n == 1 else "_001"))
                w.pause_draw.setChecked(True)
                w.go_task(2)
                until(lambda: w.trend_file.count > 1)
                w.stop_trend()
                until(lambda: not lib.jobs.pending)
                self.assertTrue(path.is_file())
                self.assertEqual(json.loads((path.parent / "experiment.json").read_text(encoding="utf8"))["state"], "已保存")
                w.tabs.setCurrentIndex(0)
            lib.root = path
            w.start_trend_button.click()
            until(lambda: not lib.busy)
            self.assertIsNone(w.trend_file)
            self.assertIn("记录失败", w.trend_status.text())
            lib.root = root
            w.trace_buttons["开始 Trace"].click()
            until(lambda: w.records.info.get("active"))
            cap = w.experiments.trace
            lib.category.setCurrentIndex(0)
            lib.root = root / "changed"
            until(lambda: cap.count >= 3)
            w.trace_buttons["结束"].click()
            until(w.records.download.isEnabled)
            self.assertEqual(cap.record["state"], "待下载")
            until(lambda: w.download_now.isVisible() and w.download_now.isEnabled())
            w.download_now.click()
            until(lambda: cap.path.exists() and not w.records.downloading and not lib.jobs.pending)
            self.assertEqual(cap.record["state"], "已保存")
            self.assertTrue(cap.path.parent.parent.name.startswith("07_"))
            self.assertEqual(cap.path.parents[2], root)
            self.close_window(w)

    def test_e2_start_selection_and_recording(self):
        from scripts.motor_control_studio.experiments import snapshot

        with Loopback(build_fixture(self.compiler, self.output, 3, unified=True, mbdl4=True, e2=True)) as board:
            board.c.fixture_e2_stream(1)
            window = self.setup_window(board)
            window.mode.setCurrentIndex(window.mode.findData(Mode.SPEED))
            editor = window.workspace.tuning.editors["speed_ref_mm_s"]

            def confirm():
                old = window.control["selected_revision"]
                window.actions[Action.SELECT].click()
                until(lambda: window.control["selected_revision"] != old)
                self.assertIsNone(window.confirmed_selection())
                window.actions[Action.CONFIRM].click()
                until(lambda: window.control["selection_confirmed"])
                return window.control["confirmed_revision"]

            def start_prompt():
                # Exercise the existing dialog only. The formal build remains inhibited.
                with patch.object(window.an706_panel, "confirmation", return_value=False) as dialog, \
                        patch.object(window, "send") as send:
                    window.send_action(Action.START)
                    dialog.assert_called_once()
                    send.assert_not_called()
                    return dialog.call_args.args[1]

            window.refs["speed_mm_s"].setValue(2)
            first = confirm()
            origin = window.refs["speed_mm_s"]
            self.assertFalse(editor.undo.isVisible())
            self.assertEqual(window.disconnect_button.size(), window.settings_button.size())
            with patch.object(window, "send") as send:
                editor.setValue(-2)
                self.assertEqual(origin.value(), -2)
                self.assertTrue(editor.undo.isVisible() and origin.undo.isVisible())
                self.assertFalse(window.refs["id_a"].undo.isVisible())
                self.assertGreater(editor.lineEdit().width(), editor.fontMetrics().horizontalAdvance(editor.text())+20)
                editor.undo.trigger()
                self.assertEqual((editor.value(), origin.value()), (2, 2))
                origin.setValue(-2)
                origin.setValue(2)
                self.assertFalse(editor.undo.isVisible() or origin.undo.isVisible())
                origin.setValue(-2)
                window.workspace.tuning.table.selectRow(window.workspace.tuning.rows["ia_a"])
                window.workspace.reset_standard()
                self.assertEqual(editor.value(), -2)
                send.assert_not_called()
            used, draft = start_prompt().split("草稿 · 未提交")
            self.assertIn(f"速度控制  ·  已确认版本 #{first}", used)
            self.assertIn("+2 mm/s", used)
            self.assertIn("-2 mm/s", draft)
            self.assertNotIn("-2 mm/s", used)

            path = self.output / "confirmed-selection.csv"
            window.begin_trend(path)
            self.assertIn("记录中", window.trend_status.text())
            initial = window.experiments.pc.params
            self.assertIsNone(initial["设备回读 · null 表示未知"]["speed_ref_mm_s [mm/s]"])
            selection = initial["开始时已确认的给定"]
            self.assertEqual(selection["已确认版本"], first)
            self.assertEqual(selection["给定"], {"速度 (mm/s)": 2, "Id (A)": 0})
            second = confirm()
            self.assertNotEqual(second, first)
            message = start_prompt()
            self.assertIn(f"已确认版本 #{second}", message)
            self.assertIn("-2 mm/s", message)
            self.assertNotIn("未提交", message)
            window.stop_trend()
            exp = window.experiments.index[str(path.absolute())]
            self.assertEqual(exp["snapshot"]["开始时已确认的给定"], selection)
            self.assertTrue(any("速度 -2 mm/s" in event for event in exp["events"]))

            # A different revision, or the same number after reconnect, cannot
            # identify the local payload from the previous controller session.
            old_status = dict(window.control)
            window.update_status(dict(old_status, selected_revision=second + 20, confirmed_revision=second + 20))
            self.assertIn("数值未知", start_prompt())
            self.assertIsNone(snapshot(window)["开始时已确认的给定"]["给定"]["速度 (mm/s)"])
            previous = confirm()
            before_disconnect = dict(window.control)
            window.disconnect_button.click()
            until(lambda: window.worker is None)
            self.assertIsNone(window.confirmed_selection())
            window.connect_button.click()
            until(lambda: window.control and window.latest)
            window.update_status(before_disconnect)
            self.assertEqual(window.confirmed_selection().revision, previous)
            self.assertIsNone(window.confirmed_selection().values)
            self.assertIn("数值未知", start_prompt())
            self.close_window(window)

    def test_e2_dual_studio(self):
        from scripts.motor_control_studio.device import TASKS

        with Loopback(build_fixture(self.compiler, self.output, 3, unified=True, mbdl4=True, e2=True)) as board:
            board.c.fixture_e2_stream(1)
            window = self.setup_window(board)
            try:
                self.assertIn("实机控制", window.profile_badge.text())
                self.assertEqual(window.identity["build_id"], "mbdl4-e2-1")
                self.assertTrue(window.records.start.isEnabled())
                self.assertFalse(window.actions[Action.ARM].isEnabled())
                self.assertIn("禁止启动", window.drive_line.text())
                worker = window.worker
                window.mode.setCurrentIndex(window.mode.findData(Mode.SPEED))
                window.workspace.tuning.editors["speed_ref_mm_s"].setValue(-2)
                self.assertEqual(window.refs["speed_mm_s"].value(), -2)
                self.assertNotIn("kp_acr", window.workspace.tuning.editors)
                self.assertNotIn("speed_mm_s", window.workspace.tuning.editors)
                window.begin_trend(self.output / "workspace.csv")
                recording = window.trend_file
                until(lambda: recording.count >= 2)
                c = window.charts
                window.draw_trend()
                plot = c.plots[0]
                sample = c.legends[0].items[0][0]
                for visible in (False, True):
                    pos = plot.mapFromScene(sample.mapToScene(sample.boundingRect().center()))
                    QTest.mouseClick(plot.viewport(), Qt.MouseButton.LeftButton, pos=pos)
                    self.assertEqual(c.curves["ia_a"].isVisible(), visible)
                    self.assertFalse(window.pause_draw.isChecked())
                    self.assertFalse(c.positions)
                    self.assertIs(window.trend_file, recording)
                window.workspace.reset_standard()
                count = recording.count
                until(lambda: recording.count > count)
                self.assertIs(window.trend_file, recording)
                for layout in ("波形优先", "控制优先", "调参优先", "全屏观测", "标准布局"):
                    window.workspace.activate(layout)
                    self.assertTrue(window.actions[Action.STOP].isVisible())
                window.conditions[1].click()
                encoder = TASKS.index("编码器")
                self.assertEqual(window.device.stack.currentIndex(), encoder)
                until(lambda: window.diagnostics.snapshot is not None)
                diag = window.diagnostics
                diag.freeze.click()
                frozen, tick = diag.snapshot, window.latest["tick"]
                until(lambda: window.latest["tick"] != tick)
                for metric, key in zip(window.device.metrics, ("position_mm", "speed_mm_s", "qep_count")):
                    self.assertEqual(metric.text(), window.monitor.values[key].text())
                self.assertIs(diag.snapshot, frozen)
                diag.read.click()
                until(lambda: diag.snapshot is not frozen)
                count = recording.count
                self.click_wave(window, encoder)
                self.assertEqual(c.indices, (9, 10))
                for key in ("qep_count", "encoder_angle_rad"):
                    self.assertTrue(c.channels[key].isChecked())
                    self.assertTrue(c.curves[key].isVisible())
                until(lambda: recording.count > count)
                self.assertIs(window.trend_file, recording)
                self.assertEqual(window.mode.currentData(), Mode.SPEED)
                self.assertEqual(window.refs["speed_mm_s"].value(), -2)
                self.assertIs(window.worker, worker)
                self.assertFalse(any(r["verb"] in ("command", "drive-heartbeat") for r in window.requests))
                self.action(window, Action.SELECT)
                until(lambda: window.control.get("selected_revision"))
                self.assertIn("核间", window.receipt.toolTip())
                window.actions[Action.CONFIRM].click()
                until(lambda: window.control["selection_confirmed"])
                window.send("command", Action.ARM, Mode.SPEED, window.control["confirmed_revision"], {})
                until(lambda: "控制器请求 #3" in window.receipt.text())
                self.assertFalse(window.control["armed"])
                self.assertNotIn("已接受", window.receipt.text())
                window.stop_trend()
                self.assertIn("提交模式", window.experiments.details.toPlainText())
                self.assertIn("设备回读", window.experiments.details.toPlainText())
                self.assertIn("本机构建", window.experiments.details.toPlainText())
                window.trace_buttons["开始 Trace"].click()
                until(lambda: window.records.info.get("active"))
                until(lambda: window.latest["sample_id"] > 0)
                # Allow several distinct sample replies while the capture runs.
                before = window.latest["tick"]
                until(lambda: window.latest and window.latest["tick"] >= before + 150000)
                window.trace_buttons["结束"].click()
                until(lambda: window.records.download.isEnabled())
                path = self.output / "e2.ndjson"
                window.records.begin_download(path)
                until(lambda: path.exists() and not window.records.downloading)
                self.assertGreater(len(path.read_text().splitlines()), 1)
                self.assertEqual(window.experiments.list.count(), 2)
                self.assertIn("设备回读", window.experiments.details.toPlainText())
                window.open_tool(window.watch)
                self.assertTrue(window.actions[Action.STOP].isVisible())
                window.actions[Action.STOP].click()
                until(lambda: "控制器已停止" in window.an706_panel.summary.text())
                with board.lock:
                    board.c.fixture_e2_restart()
                until(lambda: window.worker is None)
                self.assertTrue(window.diagnostics.historical)
                self.assertIn("输出未知", window.live_state.text())
                self.assertFalse(window.identity or window.control or window.an706_panel.operation)
                self.assertFalse(window.records.info)
                window.connect_button.click()
                until(lambda: window.control and window.latest)
                self.assertFalse(window.control["armed"] or window.control["selection_confirmed"])
                self.assertFalse(window.actions[Action.START].isEnabled())
            finally:
                self.close_window(window)

    def test_mbdl4_studio(self):
        with Loopback(build_fixture(self.compiler, self.output, 3, unified=True, mbdl4=True)) as board:
            window = self.setup_window(board)
            try:
                self.assertIn("实际驱动输出", window.identity_line.text())
                self.assertTrue(window.an706_panel.mbdl4)
                self.assertTrue(window.params.isReadOnly())
                self.assertIn("实测电流、速度保护未配置，禁止启动", window.params.toPlainText())
                for name in ("i_trip", "v_trip", "v_margin"):
                    self.assertNotIn(name, window.params.toPlainText())
                self.assertTrue(window.params.property("confirmed"))
                self.assertEqual(window.refs["iq_a"].maximum(), 1.2)
                self.assertTrue(window.mode.view().isRowHidden(window.mode.findData(Mode.CURRENT)))
                self.assertFalse(window.actions[Action.ARM].isEnabled())
                self.assertFalse(window.actions[Action.RELAY].isEnabled())
                self.assertTrue(window.actions[Action.STOP].isEnabled())
                with patch.object(window.an706_panel, "confirmation", return_value=False), patch.object(window, "send") as send:
                    window.send_action(Action.DRIVER_RESET)
                    send.assert_not_called()
                status = dict(window.control, selected_revision=1, confirmed_revision=1,
                              selection_confirmed=True, clear_confirmed=True, drive_status=32,
                              selected_mode=Mode.CURRENT, position_flags=1)
                window.update_status(status)
                self.assertFalse(window.actions[Action.ARM].isEnabled())
                self.assertFalse(window.actions[Action.DRIVER_RESET].isEnabled())
                status["position_flags"] = 3
                window.update_status(status)
                self.assertFalse(window.actions[Action.ARM].isEnabled())
                self.assertIn("禁止启动", window.drive_line.text())
                with patch.object(window.an706_panel, "confirmation", return_value=True), patch.object(window, "send") as send:
                    window.send_action(Action.ARM)
                    send.assert_not_called()
                for bits, expected in ((48, Action.RELAY), (49, Action.ENABLE), (51, Action.START), (63, None)):
                    window.update_status(dict(status, armed=True, drive_status=bits, selected_mode=Mode.CURRENT))
                    for action in (Action.RELAY, Action.ENABLE, Action.START):
                        self.assertEqual(window.actions[action].isEnabled(), action == expected)
                self.assertIn("PWM_EN 1", window.drive_line.text())
                self.assertTrue(window.actions[Action.PAUSE].isEnabled())
                self.assertFalse(window.actions[Action.FINE_PHASE].isEnabled())
                self.assertFalse(window.fine.isEnabled())
                self.assertEqual(window.fine.value(), 0)
                window.records.info = {"schema": 1, "active": False}
                window.records.update_buttons()
                self.assertFalse(window.records.download.isEnabled())
            finally:
                self.close_window(window)

    def test_t11_preview_studio(self):
        with Loopback(build_fixture(self.compiler, self.output, 3, unified=True, preview=True)) as board:
            window = self.setup_window(board)
            try:
                self.assertIn("外部输出已关闭", window.identity_line.text())
                self.assertFalse(window.actions[Action.DRIVER_RESET].isEnabled())
                for index in (3, 4):
                    use, bias, gain = window.an706_panel.columns[index]
                    self.assertTrue(use.isEnabled())
                    self.assertFalse(use.isChecked())
                    self.assertEqual(bias.text(), "")
                    self.assertTrue(gain.text())
                self.assertFalse(window.legacy_commands.isHidden())
                self.assertFalse(window.actions[Action.RELAY].isEnabled())
                self.assertTrue(window.actions[Action.STOP].isEnabled())
                self.assertTrue(window.an706_panel.unified)
            finally:
                self.close_window(window)

    def test_an706_unified_studio_profile(self):
        with Loopback(build_fixture(self.compiler, self.output, 3, unified=True)) as board:
            window = self.setup_window(board)
            try:
                self.assertEqual(window.identity["application_id"], 0x41585207)
                self.assertTrue(window.an706_panel.nominal and window.an706_panel.unified)
                self.assertTrue(window.an706_panel.qep.isEnabled())
                angle = window.monitor.values["encoder_angle_rad"]
                self.assertEqual(angle.text(), "—")
                with patch.object(window.an706_panel, "confirmation", return_value=True):
                    window.an706_panel.qep.click()
                until(lambda: window.an706_panel.operation and window.an706_panel.operation.acknowledged)
                with board.lock:
                    board.c.fixture_an706_qep(1250, 0x0d, 3)
                until(lambda: angle.text() == "0.0000")
                window.actions[Action.STOP].click()
                self.assertEqual(angle.text(), "—")
            finally:
                self.close_window(window)

    def test_an706_unified_polarity_draft_after_reconnect(self):
        with Loopback(build_fixture(self.compiler, self.output, 3, unified=True)) as board, ExitStack() as cleanup:
            window = self.setup_window(board)
            cleanup.callback(self.close_window, window)
            panel = window.an706_panel
            gains = [gain for _, _, gain in panel.columns[:3]]
            positive = "0.00346790660511364"
            self.assertEqual([gain.text() for gain in gains], [positive] * 3)
            gains[0].setText(f"-{positive}")

            def confirm_apply(answer):
                self.assertTrue(panel.apply.isEnabled())
                with patch.object(QMessageBox, "question", return_value=answer) as question:
                    panel.apply.click()
                question.assert_called_once()
                dialog = question.call_args.args
                self.assertIn("生效增益及极性未回读", dialog[2])
                self.assertIn("有符号 Q24", dialog[2])
                self.assertIn("Ia -58182 / Ib +58182 / Ic +58182", dialog[2])
                self.assertEqual(dialog[3], QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
                self.assertEqual(dialog[4], QMessageBox.StandardButton.No)

            def staged():
                with board.lock:
                    return tuple(board.c.fixture_an706_register(index) for index in (11, 5, 6, 7))

            confirm_apply(QMessageBox.StandardButton.Yes)
            until(lambda: panel.operation and panel.operation.acknowledged)
            before = staged()
            self.assertEqual(before[1:], (-58182, 58182, 58182))
            with board.lock:
                board.c.fixture_an706_calibration(1)
            until(lambda: "名义参数已生效" in panel.summary.text())

            window.disconnect_button.click()
            until(lambda: window.worker is None)
            window.connect_button.click()
            until(lambda: panel.apply.isEnabled())
            self.assertEqual([gain.text() for gain in gains], [f"-{positive}", positive, positive])
            self.assertIn("生效极性未回读", panel.preview_text.text())

            confirm_apply(QMessageBox.StandardButton.No)
            self.assertIsNone(panel.operation)
            self.assertEqual(staged(), before)
            confirm_apply(QMessageBox.StandardButton.Yes)
            until(lambda: panel.operation and panel.operation.acknowledged)
            after = staged()
            self.assertNotEqual(after[0], before[0])
            self.assertEqual(after[1:], before[1:])
            with board.lock:
                board.c.fixture_an706_calibration(1)
            until(lambda: "名义参数已生效" in panel.summary.text())

    def test_csv_review_pages_and_png(self):
        clock = patch("scripts.motor_control_studio.monitor.monotonic", return_value=1.0)
        clock.start()
        self.addCleanup(clock.stop)
        window = Studio()
        self.addCleanup(self.close_window, window)
        window.show()
        window.open_tool(window.records)
        records = window.records
        path = self.output / "review_trend.csv"
        trend = TrendCsv(path)
        sample = dict(groups=2, current_valid=True, ia_a=1., speed_valid=False, position_valid=False)
        for i in range(401):
            trend.append(dict(sample, sample_id=i*500, tick=5000*i))
        trend.append(dict(sample, sample_id=200000, tick=2000000))
        trend.append(dict(sample, sample_id=0, tick=0, ia_a=-2))
        trend.close()
        window.monitor.update_sample(dict(sample, tick=42, ia_a=7.))
        records.open_record(path)
        until(lambda: records.csv_job is None)
        self.assertEqual(len(records.charts.rows), 400)
        records.next_page.click()
        until(lambda: records.csv_job is None)
        self.assertEqual(len(records.charts.rows), 1)
        self.assertAlmostEqual(records.charts.x[0], .04)
        records.next_page.click()
        until(lambda: records.csv_job is None)
        self.assertEqual(records.file_state.text(), "整次实验 · 第 3 页")
        self.assertEqual(records.file_state.toolTip(), f"{path.name} · 时间段 2 · 第 3 页")
        self.assertEqual(records.charts.x.tolist(), [0.])
        self.assertEqual(records.charts.curves["ia_a"].yData.tolist(), [-2.])
        self.assertEqual(window.monitor.values["ia_a"].text(), "7.0000")
        records.prev_page.click()
        until(lambda: records.csv_job is None)
        self.assertAlmostEqual(records.charts.x[0], .04)
        image = self.output / "offline_wave.png"
        records.save_png(image)
        self.assertEqual(image.read_bytes()[:8], bytes.fromhex("89504e470d0a1a0a"))
        invalid = self.output / "invalid.csv"
        invalid.write_text("wrong header", encoding="utf8")
        records.open_record(invalid)
        until(lambda: records.csv_job is None)
        self.assertIn("无法读取", window.notice.text())
        self.assertAlmostEqual(records.charts.x[0], .04)
        self.assertIsNone(window.worker)

    def test_monitor_width_across_signed_readings(self):
        window = Studio()
        self.addCleanup(self.close_window, window)
        window.resize(1080, 570)
        window.show()
        QTest.qWait(50)
        cells = window.monitor.values
        geometry = [v.geometry() for v in cells.values()]
        for tick, value in enumerate((0., -127.9999, 2147483.647, -1e300), 1):
            window.monitor.update_sample(dict(tick=tick, groups=11, current_valid=True,
                                              position_valid=True, speed_valid=True,
                                              **dict.fromkeys(cells, value)))
            QApplication.processEvents()
            self.assertEqual([v.geometry() for v in cells.values()], geometry)
            for cell in cells.values():
                self.assertLessEqual(cell.fontMetrics().horizontalAdvance(cell.text()), cell.width())

    def test_an706_nominal_trend_reopens_in_records(self):
        from scripts.motor_control_studio.trend_reader import PageStart, read_page

        path = self.output / "nominal_review_trend.csv"
        sample = dict(tick=5000, sample_id=500, groups=2, adc_schema=2, valid_mask=0x27,
                      active_enable=7, raw_valid=True, current_valid=True, position_valid=False,
                      speed_valid=False, ia_a=0.125, ib_a=-0.25, ic_a=0.0625, current_sum_a=-0.0625)
        trend = TrendCsv(path)
        try:
            trend.append(sample)
            trend.append(dict(sample, tick=10000, sample_id=1000, gain_source="nominal"))
        finally:
            trend.close()

        rows, next_page = read_page(path, PageStart())
        self.assertIsNone(next_page)
        self.assertNotIn("gain_source", rows[0][1])
        self.assertEqual(rows[1][1]["gain_source"], "nominal")

        legacy = self.output / "legacy_an706_review_trend.csv"
        with path.open(encoding="utf-8-sig", newline="") as stream:
            header, blank, _ = csv.reader(stream)
        source = header.index("gain_source")
        with legacy.open("x", encoding="utf-8-sig", newline="") as stream:
            csv.writer(stream).writerows([row[:source] + row[source+1:] for row in (header, blank)])
        legacy_rows, _ = read_page(legacy, PageStart())
        self.assertNotIn("gain_source", legacy_rows[0][1])

        window = Studio()
        self.addCleanup(self.close_window, window)
        window.show()
        records = window.records
        window.open_tool(records)
        records.open_record(path)
        until(lambda: records.csv_job is None)
        self.assertEqual(records.charts.rows[-1][1]["gain_source"], "nominal")
        for key in ("ia_a", "ib_a", "ic_a", "current_sum_a"):
            self.assertEqual(records.charts.curves[key].yData.tolist(), [sample[key]] * 2)

    def test_csv_channel_schema(self):
        window = Studio()
        self.addCleanup(self.close_window, window)
        records = window.records
        path = self.output / "schema.csv"
        trend = TrendCsv(path)
        trend.append(dict(tick=5000, sample_id=500, groups=8, current_valid=False,
                          position_valid=False, speed_valid=False, id_a=2.5))
        trend.close()
        with path.open(encoding="utf-8-sig", newline="") as stream:
            header, row = list(csv.reader(stream))
        def load(names, values):
            with path.open("w", encoding="utf-8-sig", newline="") as stream:
                csv.writer(stream).writerows((names, values))
            records.open_record(path)
            until(lambda: records.csv_job is None)
        load(header, row)
        self.assertFalse(records.charts.dq_empty)
        original = records.charts.rows
        flag = header.index("id_a_valid")
        for names, values in (
            (header[:flag]+header[flag+1:], row[:flag]+row[flag+1:]),
            (header+[header[flag]], row+["1"]),
            (header, row[:flag]+["2"]+row[flag+1:]),
        ):
            load(names, values)
            self.assertIn("无法读取", window.notice.text())
            self.assertIs(records.charts.rows, original)
            self.assertTrue(records.open_file.isEnabled())
        row[flag] = "0"
        load(header, row)
        self.assertTrue(records.charts.dq_empty)
        self.assertIsNone(records.charts.rows[0][1]["id_a"])
        self.assertIsNone(records.charts.rows[0][1]["iq_a"])

        keep = [index for index, name in enumerate(header) if not name.startswith("current_sum_a")]
        load([header[index] for index in keep], [row[index] for index in keep])
        self.assertIsNone(records.charts.rows[0][1].get("current_sum_a"))

    def test_gain_preview_and_counter_endpoints(self):
        window = Studio()
        self.addCleanup(self.close_window, window)
        window.preview_gains()
        self.assertFalse(window.gain_dialog.isModal())
        field, result = window.gain_dialog.channels[0]
        field.setText("-0.00390625")
        self.assertIn("-65536 Q24", result.text())
        self.assertEqual(window.gain_dialog.channels[1][1].text(), "—")
        self.assertFalse(window.gain_a.text())
        self.assertFalse(window.gain_b.text())
        window.gain_dialog.close()
        self.assertEqual(gain_preview("-0.0000000298023223876953125", False)[0], -1)
        self.assertEqual(gain_preview("-65536", True)[1], -0.00390625)
        for bad in ("0", "2147483648", "NaN", "1.2"):
            with self.assertRaises(ValueError):
                gain_preview(bad, True)
        before = dict(rt_tick=5000, rt_sample_id=500, irq_frames=1, exact_ack_count=1,
                      commits=1, overruns=0, rejects=0, words=[1, 2])
        after = dict(before, rt_tick=15000, rt_sample_id=1500, irq_frames=3, exact_ack_count=3)
        self.assertEqual(counter_deltas(before, after)[0], [2, 2, 0, 0, 0])
        self.assertIsNone(counter_deltas(None, after)[0])
        for bad in (dict(rt_tick=0), dict(commits=0), dict(words=[1, 3]), dict(rt_sample_id=1)):
            self.assertEqual(counter_deltas(before, dict(after, **bad)), (None, "端点不可比"))

    def test_preparation_script_offline(self):
        from tkinter import Tcl

        candidates = {"SELFTEST": "P61_TIMING_R02", "REAL": "GEM3_Control_REAL_IO_R03"}
        for profile, directory in candidates.items():
            with self.subTest(profile=profile), patch.object(prepare, "ROOT", self.candidate_root):
                candidate = Candidate.load(profile)
                root = self.candidate_root / ".runtime/experiment/final" / directory
                self.assertEqual(candidate.workspace, root / "vitis")
                for artifact in (candidate.bit, candidate.ltx, candidate.xsa):
                    self.assertEqual(artifact.parent, root / "hardware")
                    self.assertEqual(artifact.stem, f"ax04b_{profile.lower()}")
                path = self.output / f"prepare_{profile}.tcl"
                candidate.save_xsdb(path)
                tcl = Tcl()
                tcl.eval("set calls {}; rename source real_source; rename puts real_puts")
                for name in ("targets", "fpga", "source", "puts", "psu_ps_pl_isolation_removal",
                             "psu_ps_pl_reset_config"):
                    tcl.eval(f"proc {name} {{args}} {{lappend ::calls [linsert $args 0 {name}]}}")
                tcl.eval(path.read_text(encoding="utf-8"))
                calls = [tcl.splitlist(call) for call in tcl.splitlist(tcl.eval("set calls"))]
                self.assertEqual([call[0] for call in calls],
                                 ["targets", "fpga", "targets", "source", "psu_ps_pl_isolation_removal",
                                  "psu_ps_pl_reset_config", "targets", "puts"])
                self.assertEqual(calls[1][-1], candidate.bit.as_posix())
                self.assertEqual(calls[3][-1], candidate.psu_init.as_posix())

                launch_config = json.loads(candidate.config.read_text(encoding="utf-8"))
                launch = next(option for option in launch_config["configurations"]
                              if option["name"] == candidate.launch)
                setup = launch["targetSetup"]
                fsbl = setup["zuInitialization"]["usingFSBL"]
                files = ((setup["downloadElf"][0], "elfFile"), (fsbl, "fsblFile"))
                read_text = Path.read_text

                def read_launch_config(path, *args, **kwargs):
                    if path == candidate.config:
                        return json.dumps(launch_config)
                    return read_text(path, *args, **kwargs)

                with patch.object(Path, "read_text", read_launch_config):
                    for separator in ("/", "\\"):
                        with self.subTest(separator=separator):
                            for entry, field in files:
                                entry[field] = entry[field].replace("\\", "/").replace("/", separator)
                            self.assertEqual(Candidate.load(profile), candidate)

                    for entry, field in files:
                        with self.subTest(wrong_file=field):
                            original = entry[field]
                            entry[field] = original.rsplit("\\", 1)[0] + r"\different.elf"
                            with self.assertRaises(ValueError):
                                Candidate.load(profile)
                            entry[field] = original


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cc", default=native_compiler())
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--screenshots", type=Path)
    parser.add_argument("--candidate-root", type=Path, default=ROOT,
                        help="checkout with read-only local Vitis/PL candidate files")
    args, rest = parser.parse_known_args()
    if not args.cc:
        parser.error("provide native GCC via --cc")
    args.output.mkdir(parents=True)
    StudioTests.compiler = args.cc
    StudioTests.output = args.output.resolve()
    StudioTests.candidate_root = args.candidate_root.resolve()
    StudioTests.screenshots = args.screenshots
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    unittest.main(argv=[__file__, *rest])
