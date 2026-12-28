"""Deterministic Qt packet boundaries. No network, no timers driving the worker."""

import json
import os
from pathlib import Path
import sys
from time import monotonic
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from test_e4_studio import Wire, until
from scripts.motor_control_client import Action, Mode
from scripts.motor_control_studio.ch5 import CH5_MODE
from scripts.motor_control_studio.e4 import permissions
from scripts.motor_control_studio.telemetry import SERIES, measured
from scripts.motor_control_studio import parameters
from scripts.motor_control_studio.an706_panel import AppliedConfig
from scripts.motor_control_studio.window import Studio


class Session(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.root = ROOT / ".runtime/e4/review109" / uuid4().hex
        cls.root.mkdir(parents=True)
        print("Isolated CH5 sessions", cls.root, flush=True)

    def setUp(self):
        cfg = QSettings(str(self.root / "offline.ini"), QSettings.Format.IniFormat)
        cfg.setValue("experimentRoot", str(self.root / "records"))
        with patch("scripts.motor_control_studio.window.QSettings", return_value=cfg):
            self.w = w = Studio("127.0.0.1", 5002, demo_port=5002)
        self.addCleanup(self.close)
        w.timer.stop()
        w.worker = Mock()
        self.wire = wire = Wire(parameters.config_for(dict(build_id=parameters.E4_BUILD)))
        wire.phase, wire.lamp, wire.reopen = 1, True, True
        self.a = w.an706_panel
        self.form = self.a.bus
        w.on_event("connected", dict(wire.version(), boot=101, net_boot=202))
        w.e4.gate.reopen = w.e4.gate.lamp = True
        wire.sendall(b"1 status")
        status = json.loads(wire.reply)
        status["e4"].update(flags=24579, cal_version=2)
        w.on_event("status", status)
        self.a.applied = AppliedConfig(7, 1, (0,)*5, 1, 2)
        self.push(7, 0)
        self.open_record()

    def close(self):
        self.w.worker = None
        self.w.connection_finished()
        until(lambda: not self.w.library.jobs.pending)
        self.w.close()

    def open_record(self):
        self.w.library.begin("PC 趋势")
        until(lambda: self.w.trend_file is not None and not self.w.library.jobs.pending)
        self.cap = self.w.experiments.pc
        self.path = self.cap.path.parent / "experiment.json"

    def push(self, mask, version, raw=101, bad=False, *, paired=True, status_valid=None, ps=True):
        self.wire.sendall(b"2 sample")
        data = json.loads(self.wire.reply)
        s = data.pop("sample")
        s.update(data)
        valid = mask == 23 and raw >= 101
        s.update(valid_mask=55 if valid else 39, active_enable=mask,
                 vdc_v=((raw-100.5)*51200/2**24 if not bad else 3.0) if valid else None,
                 foc_vdc_valid=False, foc_vdc_v=None)
        s["adc_lanes"][4].update(active_version=version, sample_version=version, raw=raw,
                                 bias_q16=6586368 if mask == 23 else 0)
        if status_valid is None:
            status_valid = valid
        if not ps:
            # Without a matching PS history entry, the wire has no QEP epoch either.
            s.update(groups=s["groups"] & ~1, qep_receiver_ready=None,
                     qep_feedback_qualified=False, qep_feedback_epoch=0)
        if paired and ps:
            s["e4"]["sample_bus_valid"] = valid
        else:
            s["e4"].pop("sample_bus_valid", None)
        s["e4"].update(flags=24587 if status_valid else 24579, cal_version=2, bus_pending=0,
                       bus_gain_q24=51200 if mask & 16 else 0,
                       bus_version=version, bus_sample=s["sample_id"])
        self.w.status_time = monotonic()
        self.w.control["e4"].update(flags=s["e4"]["flags"], bus_version=version)
        self.w.on_event("sample", s)
        return s

    def submit(self, enable=True):
        # Start immediately after the UI's single approval. Full meter/confirmation
        # entry and a real worker talking to the host C fixture live in test_e42_flow.
        a, w = self.a, self.w
        mask, bias, gain = (23, 6586368, 51200) if enable else (7, 0, 0)
        version = 3 if enable else 4
        w.status_time = w.monitor.received = a.received = monotonic()
        self.assertTrue(w.e4.can_apply(w.fresh_status(), w.e4.fresh_sample()), vars(w.e4.gate))
        a.bus.draft = dict(gain_q24=gain, bias_q16=bias) if enable else None
        w.e4.approval = (a.bus.apply if enable else a.bus.revoke, "")
        a.begin("an706-bus", "CH5 已请求", version, mask, bias, gain,
                version=version, mask=mask, biases=(0, 0, 0, 0, bias))
        w.e4.approval = None
        self.assertIsNotNone(a.operation, a.summary.text())
        ticket = a.operation.ticket
        w.worker.submit.assert_called_with("an706-operation", ticket, "an706-bus", version, mask, bias, gain)
        self.traffic = dict(id=60+ticket, verb="an706-bus", bus_ticket=ticket,
                            bus_args=[version, mask, bias, gain], error=None, finished=monotonic())
        self.ack = (ticket, "an706-bus", dict(id=60+ticket, boot=101, net_boot=202, version=version,
                    r5_frame=self.wire.frame, receipt_tick=self.wire.frame*5000,
                    mask=mask, submitted=True, ipc_request_id=20+ticket))

    def reply(self):
        self.w.on_event("traffic", self.traffic)
        self.w.on_event("an706-operation-reply", self.ack)

    def show_ch5(self):
        self.w.resize(1520, 960)
        self.w.show()
        self.w.e4.open_bus()
        self.app.processEvents()

    def ch5_state(self, flags=0):
        w = self.w
        drive = int(bool(flags & 32))
        state = dict(w.control["e4"], flags=24579 | flags, target=drive, drive_status=drive)
        status = dict(w.control, e4=state, drive_status=drive)
        w.status_time = w.monitor.received = self.a.received = monotonic()
        w.on_event("status", status)
        w.on_event("sample", dict(w.latest, e4=state, tick=w.latest["tick"] + 5000,
                                  sample_id=w.latest["sample_id"] + 500))
        self.app.processEvents()
        return status

    def test_ch5_click_refresh(self):
        self.show_ch5()
        w = self.w
        for action, flags in ((Action.CH5_EXIT, CH5_MODE | 32 | 64), (Action.CH5_ENTER, 0),
                              (Action.CH5_RELAY, CH5_MODE), (Action.CONTACT, CH5_MODE | 32)):
            with self.subTest(action=action):
                status = self.ch5_state(flags)
                w.worker.submit.reset_mock()
                button = w.e4.ch5_buttons[action]
                self.assertTrue(button.isVisible() and button.isEnabled())
                QTest.mousePress(button, Qt.LeftButton)
                self.assertTrue(button.isDown())
                w.on_event("status", status)
                w.worker.submit.assert_not_called()
                QTest.mouseRelease(button, Qt.LeftButton)
                revision = 2 if action == Action.CH5_RELAY else 0
                w.worker.submit.assert_called_once_with("command", action, Mode.IDLE, revision, {})
                w.on_event("reply", (action, dict(status, decision=0, firmware_request_id=4,
                                                   accepted_revision=revision), Mode.IDLE, revision, {}))

    def test_ch5_fixed_buttons(self):
        self.show_ch5()
        w, f = self.w, self.form
        buttons = (f.enter_mode, f.request_relay, f.confirm_contact, f.exit_mode)
        self.assertFalse(f.inputs[0][0].hasFocus())
        self.assertTrue(all(not u.text() for u, _ in f.inputs))
        self.ch5_state()
        self.assertTrue(f.enter_mode.isEnabled())
        centers = [b.mapTo(w, b.rect().center()) for b in buttons]
        self.assertTrue(all(a.x() < b.x() for a, b in zip(centers, centers[1:])))
        w.worker.submit.reset_mock()
        QTest.mouseClick(w.childAt(centers[0]), Qt.LeftButton)
        entered = self.ch5_state(CH5_MODE)
        w.on_event("reply", (Action.CH5_ENTER, dict(entered, decision=0, firmware_request_id=5,
                                                    accepted_revision=0), Mode.IDLE, 0, {}))
        self.assertTrue(f.request_relay.isEnabled())
        QTest.mouseClick(w.childAt(centers[0]), Qt.LeftButton)
        w.worker.submit.assert_called_once_with("command", Action.CH5_ENTER, Mode.IDLE, 0, {})
        w.worker.submit.reset_mock()
        for flags in (CH5_MODE, CH5_MODE | 32, CH5_MODE | 32 | 64):
            self.ch5_state(flags)
            self.assertEqual([w.childAt(p) for p in centers], list(buttons))
            self.assertFalse(f.enter_mode.isEnabled())
            self.assertTrue(f.exit_mode.isEnabled())
        field = f.inputs[1][0]
        field.setFocus()
        QTest.keyClicks(field, "36.2")
        w.on_event("status", w.control)
        self.assertTrue(field.hasFocus())
        self.assertEqual(field.text(), "36.2")
        QTest.mousePress(f.exit_mode, Qt.LeftButton)
        self.assertTrue(f.exit_mode.isDown())
        w.on_event("status", dict(w.control, stop_pending=True))
        self.assertFalse(f.exit_mode.isEnabled())
        QTest.mouseRelease(f.exit_mode, Qt.LeftButton)
        w.worker.submit.assert_not_called()

    def begin_calibration(self):
        w, a = self.w, self.a
        w.status_time = w.monitor.received = a.received = monotonic()
        w.refresh_controls()
        self.assertTrue(a.apply.isEnabled())
        a.apply.click()
        self.assertTrue(w.e4.confirm.isEnabled())
        w.e4.confirm.click()
        op = a.operation
        self.assertEqual(op.verb, "an706-config")
        self.assertFalse(w.e4.pending)
        tick = w.latest["tick"]
        w.on_event("an706-operation-reply", (op.ticket, op.verb, dict(
            submitted=True, gain_source="nominal", version=op.version, receipt_tick=tick)))
        state = dict(w.control["e4"], flags=24577, cal_version=0)
        w.on_event("status", dict(w.control, e4=state))
        lanes = [dict(lane, sample_version=op.version, active_version=op.version, bias_q16=bias)
                 for lane, bias in zip(w.latest["adc_lanes"], op.biases)]
        return dict(w.latest, adc_lanes=lanes, active_enable=op.mask, e4=state, adc_quality=0,
                    cal_samples=0, tick=tick + 20000, sample_id=w.latest["sample_id"] + 2000)

    def calibration_requests(self):
        return [call.args[2] for call in self.w.worker.submit.call_args_list if call.args[0] == "an706-operation"]

    def test_calibration_readback_then_stop(self):
        row = self.begin_calibration()
        self.w.on_event("sample", dict(row, tick=row["tick"] - 15000))
        self.w.on_event("sample", dict(row, tick=row["tick"] - 5000, active_enable=0))
        self.assertEqual(self.calibration_requests(), ["an706-config"])
        self.assertEqual(self.a.operation.verb, "an706-config")
        self.w.actions[Action.STOP].click()
        self.w.on_event("sample", row)
        self.assertEqual(self.calibration_requests(), ["an706-config"])
        self.assertEqual(self.a.operation.verb, "stop")

    def test_calibration_qualification_lost(self):
        row = self.begin_calibration()
        self.w.on_event("sample", dict(row, tick=row["tick"] - 5000, qep_feedback_qualified=False))
        self.w.on_event("sample", row)
        self.assertIsNone(self.a.operation)
        self.assertEqual(self.calibration_requests(), ["an706-config"])

    def test_calibration_disconnect(self):
        row = self.begin_calibration()
        self.w.disconnect_target()
        self.w.on_event("sample", row)
        self.assertIsNone(self.a.operation)
        self.assertEqual(self.calibration_requests(), ["an706-config"])

    def test_calibration_rejected(self):
        row = self.begin_calibration()
        self.w.on_event("sample", dict(row, tick=row["tick"] - 5000, adc_quality=1 << 13))
        self.w.on_event("sample", row)
        self.assertIsNone(self.a.operation)
        self.assertEqual(self.calibration_requests(), ["an706-config"])

    def test_ch5_adjacent_frames(self):
        self.submit()
        self.reply()
        # The new application is still pending without a consistent readback.
        self.push(23, 3, 100, paired=False)
        self.assertIsNotNone(self.a.operation)
        self.push(23, 3, 100)
        cfg = self.a.applied
        self.assertEqual((cfg.cal_version, cfg.bus_version, cfg.biases[4]), (2, 3, 6586368))
        voltage = next(row for row in SERIES if row[1] == "vdc_v")
        # Hold the independent status gates open to isolate the sample gate.
        status = dict(self.w.control, e4=dict(self.w.control["e4"], flags=24591))
        for raw, paired, live in ((100, True, True), (101, True, True), (101, True, False),
                                  (100, True, False), (101, False, True), (101, True, True)):
            point = self.push(23, 3, raw, paired=paired, status_valid=live)
            self.assertIs(self.a.applied, cfg)
            self.assertIs(self.a.verified_for(point), cfg)
            self.assertEqual(measured(self.w.latest, voltage), 25600 / 2**24 if raw == 101 else None)
            self.assertIn("已应用" if raw == 101 else "当前电压无效", self.form.result.text())
            allowed = permissions(status, point, Mode.IDLE, False, True)
            self.assertEqual(Action.PREPARE in allowed, raw == 101 and paired and live)
        self.assertTrue(self.form.revoke.isEnabled())
        self.assertFalse(self.a.operation)
        gap = self.push(23, 3, 100, ps=False)
        self.assertIs(self.a.applied, cfg)
        self.assertIsNone(self.a.verified_for(gap))
        self.assertFalse(cfg.matches(dict(gap, e4=dict(gap["e4"], bus_gain_q24=51201)), retaining=True))
        self.assertFalse(self.w.e4.calibrated(status, gap))
        self.assertIsNone(measured(self.w.latest, voltage))
        self.assertFalse(self.form.revoke.isEnabled())
        point = self.push(23, 3, 101)
        self.assertIs(self.a.applied, cfg)
        self.assertTrue(self.form.revoke.isEnabled())
        self.assertFalse(cfg.matches(dict(point, qep_feedback_qualified=False), retaining=True))
        self.assertFalse(cfg.matches(dict(point, qep_feedback_epoch=2), retaining=True))
        # Independent mismatches still invalidate the configuration.
        for key, value in (("bus_gain_q24", 51201), ("bus_version", 4), ("sample_bus_valid", False)):
            self.assertFalse(cfg.matches(dict(point, e4={**point["e4"], key: value})), key)
        self.assertFalse(cfg.matches(dict(point, active_enable=7)))
        for key, value in (("bias_q16", 6586369), ("active_version", 4), ("sample_version", 4)):
            lanes = [*point["adc_lanes"][:4], {**point["adc_lanes"][4], key: value}]
            self.assertFalse(cfg.matches(dict(point, adc_lanes=lanes)), key)
        self.a.update_sample(dict(point, e4=dict(point["e4"], sample_bus_valid=False)))
        self.assertIsNone(self.a.applied)

    def test_low_frame_and_conflicting_recovery(self):
        self.submit()
        self.reply()
        self.push(23, 3, raw=100)
        self.assertIsNone(self.a.operation)
        self.assertIn("配置已回读 · 当前电压无效", self.form.result.text())
        self.assertIsNotNone(self.a.applied)
        self.push(23, 3, bad=True)
        self.assertIsNone(self.a.applied)
        self.assertFalse(self.form.revoke.isEnabled())
        self.assertFalse(self.w.actions[Action.PREPARE].isEnabled())

    def test_end_guards(self):
        for enable in (True, False):
            self.submit(enable)
            for phase in ("queued", "accepted"):
                if phase == "accepted":
                    self.reply()
                self.w.refresh_controls()
                self.assertFalse(self.w.stop_trend_button.isEnabled(), phase)
                self.w.stop_trend_button.click()
                self.w.stop_trend()
                self.assertIs(self.cap, self.w.experiments.pc)
            self.push(23 if enable else 7, 3 if enable else 4, raw=100)
            self.assertIsNone(self.a.operation)
            self.assertTrue(self.w.stop_trend_button.isEnabled())
        self.w.stop_trend()
        until(lambda: not self.w.library.jobs.pending)
        e = json.loads(self.path.read_bytes())["e42"]
        self.assertEqual([x["mask"] for x in e["events"] if x["kind"] == "ch5_request"], [23, 7])
        receipts = [x for x in e["events"] if x.get("operation") == "an706-bus"]
        self.assertEqual([x["version"] for x in receipts], [3, 4])
        self.assertEqual(len(e["ch5_checks"]), 2)
        for version, check, receipt, slot in zip((3, 4), e["ch5_checks"], receipts, e["phase_windows"]):
            self.assertEqual((check["boot"], check["net_boot"]), (101, 202))
            self.assertEqual(check["result"], "verified")
            self.assertEqual(check["ticket"], receipt["request"]["ticket"])
            self.assertEqual(check["request_id"], receipt["id"])
            point = check["sample"]
            self.assertEqual(point["tick"], slot["first_tick"])
            self.assertGreaterEqual(point["tick"] - check["receipt_tick"], 10000)
            self.assertEqual(point["sample_version"], version)
            self.assertEqual(point["active_version"], version)
            self.assertFalse(point["converted"])
            self.assertIsNone(point["vdc_v"])
        self.assertEqual(len(e["phase_windows"]), 2)

    def interrupted(self, enable, after_ack):
        w, a = self.w, self.a
        if not enable:
            self.submit()
            self.reply()
            self.push(23, 3)
        self.submit(enable)
        if after_ack:
            self.reply()
        self.assertTrue(w.actions[Action.STOP].isEnabled())
        w.actions[Action.STOP].click()
        self.assertEqual(a.operation.verb, "stop")
        self.assertEqual(w.worker.submit.call_args.args[:2], ("command", Action.STOP))
        self.assertFalse(w.e4.pending or self.form.draft)
        self.assertTrue(w.stop_trend_button.isEnabled())
        w.go_task(1)
        w.nav[0].click()
        w.go_task(1)
        self.assertIn("已中断", self.form.result.text())
        self.assertFalse(self.form.apply.isEnabled() or self.form.revoke.isEnabled())
        w.stop_trend()
        until(lambda: not w.library.jobs.pending)
        old = self.path
        old_bytes = old.read_bytes()
        check = json.loads(old_bytes)["e42"]["ch5_checks"][-1]
        self.assertEqual(check["result"], "interrupted")
        self.assertIn("STOP", check["message"])
        self.assertEqual(check["last_verified"], "回执已核对" if after_ack else "本机提交")
        self.assertNotIn("sample", check)
        self.open_record()
        self.reply()  # Deliver A's delayed traffic and reply after B has opened.
        self.push(23 if enable else 7, 3 if enable else 4)
        self.assertIsNone(a.applied)
        self.assertIn("已中断", self.form.result.text())
        self.assertEqual(sum(c.args[0] == "an706-operation" for c in w.worker.submit.call_args_list),
                         1 if enable else 2)
        w.stop_trend()
        until(lambda: not w.library.jobs.pending)
        self.assertEqual(old.read_bytes(), old_bytes)
        saved = json.loads(self.path.read_bytes())
        self.assertFalse(any("an706-bus" in item for item in saved["events"]))
        e = saved["e42"]
        self.assertFalse(e.get("ch5_checks") or e["phase_windows"])
        self.assertFalse(any(x["kind"].startswith("ch5_") or x.get("operation") == "an706-bus"
                             for x in e["events"]))
        print("STOP", check["mask"], check["last_verified"], "A interrupted, B clean", flush=True)

    def test_stop_apply_before_receipt(self):
        self.interrupted(True, False)

    def test_stop_apply_before_sample(self):
        self.interrupted(True, True)

    def test_stop_revoke_before_receipt(self):
        self.interrupted(False, False)

    def test_stop_revoke_before_sample(self):
        self.interrupted(False, True)

    def test_disconnect(self):
        self.submit()
        self.reply()
        self.w.disconnect_target()
        self.w.worker.submit.assert_called_with("disconnect")
        self.assertIsNone(self.a.operation)
        self.assertIn("已中断", self.form.result.text())
        self.w.worker = None
        self.w.connection_finished()
        until(lambda: not self.w.library.jobs.pending)
        check, = json.loads(self.path.read_bytes())["e42"]["ch5_checks"]
        self.assertEqual(check["result"], "interrupted")
        self.assertIn("断开", check["message"])

    def test_write_error(self):
        self.submit()
        self.reply()
        self.w.trend_file.error = OSError("injected CSV failure")
        self.push(23, 3)
        self.assertIsNone(self.a.operation)
        self.assertIsNone(self.w.trend_file)
        until(lambda: not self.w.library.jobs.pending)
        self.assertIn("记录不完整", self.w.notice.text())
        record = json.loads(self.path.read_bytes())
        check, = record["e42"]["ch5_checks"]
        self.assertTrue(record["incomplete"])
        self.assertEqual(check["result"], "interrupted")
        self.assertNotIn("sample", check)
        self.assertFalse(record["e42"]["phase_windows"])

    def test_manifest_error(self):
        self.submit()
        def fail(*_):
            raise OSError("injected manifest failure")
        with patch("scripts.motor_control_studio.library.write_manifest", fail):
            self.w.library.checkpoint(self.cap, "记录中")
            until(lambda: not self.w.library.jobs.pending)
        self.assertIsNone(self.w.trend_file)
        self.assertIn("记录不完整", self.w.notice.text())
        self.assertEqual(self.cap.evidence.report["ch5_checks"][0]["result"], "interrupted")

    def test_old_write_failure_does_not_interrupt_new_record(self):
        w = self.w
        old = self.cap
        w.stop_trend()
        until(lambda: not w.library.jobs.pending)
        self.open_record()
        self.submit()
        w.recording_failed(old, "injected late A failure")
        self.assertIs(w.experiments.pc, self.cap)
        self.assertFalse(w.stop_trend_button.isEnabled())
        self.reply()
        self.push(23, 3)
        self.assertTrue(w.stop_trend_button.isEnabled())
        self.assertEqual(self.cap.evidence.report["ch5_checks"][0]["result"], "verified")

    def test_boot_change_after_receipt(self):
        self.submit()
        self.reply()
        self.w.on_event("status", dict(self.w.control, boot=102))
        self.assertIsNone(self.a.operation)
        self.assertTrue(self.w.stop_trend_button.isEnabled())
        self.assertIn("启动对变化", self.form.result.text())
        self.push(23, 3)
        self.assertIsNone(self.a.applied)
        check, = self.cap.evidence.report["ch5_checks"]
        self.assertEqual(check["result"], "interrupted")

    def test_timeout_and_late_reply(self):
        self.submit()
        w = self.w
        w.on_event("traffic", dict(self.traffic, bus_ticket=99))
        w.on_event("an706-operation-reply", self.ack)
        self.assertFalse(self.a.operation.acknowledged)
        w.on_event("traffic", self.traffic)
        w.on_event("an706-operation-reply", (*self.ack[:2], dict(self.ack[2], id=999)))
        self.assertFalse(self.a.operation.acknowledged)
        self.a.operation.deadline = monotonic()-1
        self.a.tick()
        self.assertTrue(w.stop_trend_button.isEnabled())
        self.reply()
        self.push(23, 3)
        self.assertIsNone(self.a.applied)
        check, = self.cap.evidence.report["ch5_checks"]
        self.assertEqual((check["result"], check["last_verified"]), ("timeout", "请求已记录"))

    def test_denied(self):
        self.submit()
        self.w.on_event("traffic", dict(self.traffic, error="AN706_CONFIG_DENIED"))
        self.w.on_event("an706-operation-reply", (*self.ack[:2], dict(error="AN706_CONFIG_DENIED")))
        check, = self.cap.evidence.report["ch5_checks"]
        self.assertEqual(check["result"], "rejected")
        self.assertTrue(self.w.stop_trend_button.isEnabled())
        self.assertFalse(self.a.applied or self.a.operation)

    def test_reconfigure_and_clear(self):
        for verb in ("an706-config", "an706-clear"):
            self.a.applied = AppliedConfig(7, 1, (0,)*5, 1, 2)
            self.submit()
            self.reply()
            self.push(23, 3)
            self.assertIn("已应用", self.form.result.text())
            ticket = self.a.new_operation(verb, "确认中", 7, 7, (0,)*5)
            self.assertIn("本轮待核", self.form.result.text())
            self.a.receipt(ticket, verb, dict(receipt_tick=self.w.latest["tick"], submitted=True,
                                            version=7, gain_source="nominal"))
            row = dict(self.w.latest, tick=self.w.latest["tick"]+50000, active_enable=7 if verb == "an706-config" else 0,
                       cal_samples=0, valid_mask=0, adc_quality=0, vdc_v=None,
                       e4=dict(self.w.latest["e4"], flags=24577, cal_version=0, bus_version=0))
            row["adc_lanes"] = [dict(x, active_version=7, sample_version=7, bias_q16=0)
                                for x in row["adc_lanes"]]
            self.w.latest = row
            self.a.update_sample(row)
            self.w.go_task(1)
            self.w.nav[0].click()
            self.w.go_task(1)
            self.reply()
            self.assertIsNone(self.a.operation)
            self.assertIn("未标定", self.form.result.text())
            self.assertIn("未标定", self.form.readback.text())
            self.assertFalse(self.form.apply.isEnabled() or self.form.revoke.isEnabled() or self.w.e4.pending)
            self.push(7, 0)
