"""Qt checks of E4 operator intent. The transport is a test double, never a board."""
import csv
import json
import os
from pathlib import Path
from time import monotonic
import unittest
from unittest.mock import patch
import uuid

from test_motor_control_studio import (Action, QApplication, Mode, QFontDatabase, QSettings, ROOT,
                                       Studio, csv_rows, style, until, native_compiler, Loopback, build_fixture)
from PySide6.QtCore import QEvent, Qt
from PySide6.QtTest import QTest
from scripts.motor_control_studio import parameters
from scripts.motor_control_studio.an706_panel import AppliedConfig
from scripts.motor_control_studio.e4 import healthy_feedback
from scripts.motor_control_studio.trend_reader import PageStart, read_page
from scripts.motor_control_studio.worker import candidate, RequestError

E4_PACKAGE = Path(os.environ.get("E4_PACKAGE", "D:/Project/AXU5EV/.runtime/e4/d6/package28"))


class Wire:
    def __init__(self, cfg):
        self.cfg = cfg
        self.commit = parameters.ALIGNMENT_FIRMWARE
        self.requests = []
        self.timings = []
        self.frame = 1000
        self.select(Mode.IDLE, 0)
        self.step = 0
        self.phase = 0
        self.pos_ready = False
        self.position = 0.
        self.target = 0.
        self.position_id = 0.
        self.position_revisions = iter(())
        self.position_sample = {}
        self.fault = 0
        self.lamp = False
        self.reset_pair = (0, 0)
        self.reset_ack = False
        self.reopen = False
        self.config = self.cal_version = 0
        self.startup_pair = None
        self.high_frames = 100
        self.qep_epoch = 1
        self.first_speed = -30000
        self.first_peak = None
        self.clear = False
        self.charge = self.contact = False
        self.run = 0
        self.aligned = self.hold = False
        self.reply = None
        self.unaligned_ready = self.reject_start = False
        self.reject_selection = False
        self.reject_setpoint = False

    def connect(self, address, **kwargs):
        assert address == ("127.0.0.1", 5002)
        self.session = getattr(self, "session", 0) + 1
        return self

    def settimeout(self, timeout):
        pass

    def close(self):
        pass

    def version(self):
        c = self.cfg["values"]
        info = dict(tcp_session=getattr(self, "session", 0), application_id=0x4534410a, pl_interface_id=0x45345006,
                    transport_core="A53_0", control_core="R5F_0",
                    build_id="mbdl4-e4-unified-4", protocol=1, schema=1, hardware_profile=3, link_mbps=1000, adc_schema=2,
                    dq_extension_id=0x41583501, read_only=False, data_valid=True, external_outputs=True, mbdl4_control=True,
                    an706_nominal=True, qep_feedback=True, params=self.cfg["fingerprint"], pl_hash=self.cfg["pl_hash"],
                    e4_schema=10, e4_abi=0x4534000a, u_q24=c["u_q24"],
                    firmware_commit=self.commit, a53_commit=self.commit, r5_commit=self.commit,
                    i_trip=c["i_trip"], v_trip=c["v_trip"], v_margin=c["v_margin"], v_max=c["v_max"], trip_ready=c["trip_ready"], trip_q24=c["trip_q24"],
                    protection_source=c.get("protection_source", "disabled"), protection_record=c.get("protection_record", ""))
        if self.commit == "2e5613c80e7d9da27fe2144b660ad296213fbffb":
            info.update(build_id=parameters.E4_PREVIOUS, application_id=0x45344106, pl_interface_id=0x45345004, e4_schema=6, e4_abi=0x45340006,
                        pl_hash=803490539, params="ddd786ce171a753161b5d51ccb0e9cdba322f7b889eef52635c44da94a581ede")
        if self.commit in (parameters.APP17, parameters.APP18, parameters.APP19, parameters.APP20,
                            parameters.APP21, parameters.APP22):
            info.update(application_id=parameters.APP22_ID, e4_schema=8, e4_abi=0x45340008,
                        params=parameters.APP22_CONFIG["fingerprint"])
        if self.commit == parameters.D5_FIRMWARE:
            old = parameters.D5_CONFIG
            info.update(build_id=parameters.E4_PREVIOUS, application_id=0x45344107, pl_interface_id=0x45345005,
                        e4_schema=7, e4_abi=0x45340007, pl_hash=old["pl_hash"], params=old["fingerprint"],
                        v_trip=old["values"]["v_trip"])
        return info

    def select(self, mode, revision):
        self.mode, self.selected, self.confirmed = mode, revision, 0

    def command(self, action, mode, revision):
        if action == Action.SELECT:
            self.select(mode, self.frame)
        elif action == Action.CONFIRM:
            assert self.selected == revision
            self.confirmed = revision
        elif action == Action.LAMP:
            self.lamp = True
        elif action == Action.CLEAR:
            self.clear = True
        elif action == Action.ARM_MBDL4:
            self.phase = 4
        elif action == Action.RELAY:
            self.phase = 5
            self.charge = True
        elif action == Action.ENABLE:
            self.phase = 6
        elif action == Action.CONTACT:
            self.contact = True
        elif action == Action.SERVO:
            self.mode, self.selected, self.confirmed = mode, self.frame, self.frame
            self.phase, self.run = (7 if mode == Mode.ALIGNMENT else 9), self.frame
            self.target = self.position
            self.position_id = 0.
        elif action == Action.START:
            self.phase, self.run = 9, self.frame
            self.target = self.position
        elif action in (Action.END, Action.PAUSE):
            self.phase, self.step = 10, 1
            self.hold = action == Action.PAUSE
            self.reopen = action == Action.END and self.reset_ack
            self.select(Mode.IDLE, 0)
        elif action in (Action.STOP, Action.ACK_FAULT):
            if action == Action.ACK_FAULT:
                self.fault = 0
                self.reopen = self.reset_ack = self.lamp = False
                self.config = self.cal_version = 0
            self.reset_pair = (0, 0)
            self.phase, self.step = (11 if self.fault else 0), 0
            self.select(Mode.IDLE, 0)
        elif action == Action.CAUSE_CLEARED:
            self.reset_pair = (0, 0)
            self.reset_ack = True
        elif action != Action.SETPOINT:
            raise AssertionError(action)

    def sendall(self, data):
        seq, verb, *args = data.decode().split()
        self.requests.append((verb, args, monotonic()))
        self.frame += 200
        deny = verb == "command" and ((self.reject_selection and int(args[0]) == Action.SELECT)
                                      or (self.reject_start and int(args[0]) == Action.START)
                                      or (self.reject_setpoint and int(args[0]) == Action.SETPOINT))
        if verb == "command" and not deny:
            self.command(*map(int, args[:3]))
            if self.mode == Mode.POSITION:
                if int(args[0]) == Action.START:
                    self.position_id = 0.
                elif int(args[0]) == Action.SETPOINT:
                    self.target, self.position_id = float(args[3]), float(args[5])
                    self.run = next(self.position_revisions, self.frame)
        elif verb == "qep-feedback":
            assert self.phase == 0 and args == ["enable"] and self.startup_pair is not None
            self.phase, self.reset_pair, self.reset_ack = 1, self.startup_pair, False
            self.lamp = False
            self.qep_epoch += 1
            self.config = self.cal_version = 0
        elif verb == "an706-config":
            assert self.phase == 1 and self.lamp and args[1:3] == ["7", "nominal"]
            self.config = int(args[0])
            self.cal_version = 0
        elif verb == "an706-zero":
            assert self.phase == 1 and self.config and args[1:] == ["isolated", "zero-current"]
            self.cal_version = int(args[0])
        phase = self.phase
        reset_fault, reset_epoch = self.reset_pair
        if verb in ("command", "drive-heartbeat"):
            self.timings.append((self.requests[-1][2], int(seq), phase,
                                 Action(int(args[0])).name if verb == "command" else verb))
        active = phase not in (0, 11)
        armed = 4 <= phase <= 10
        drive = (0, 0, 0, 32, 48, 49, 51, 63, 49, 63, 63, 0)[phase]
        flags = (15 + (32 if self.charge else 0) + (64 if self.contact else 0)
                 + (128 if self.run or (phase == 8 and not self.unaligned_ready) or self.mode in (2, 3) else 0)) if active else 0
        healthy = self.cfg["values"]["e4"]["settle_n"] if active else 0
        if phase == 1:
            healthy = 0 if reset_fault else self.high_frames
            flags = int(healthy >= 100) | (16384 if self.reopen else 0) | (2 if self.cal_version else 0)
        if self.lamp or 3 <= phase <= 10:
            flags |= 8192
        if self.reset_ack:
            flags |= 4608
        if phase == 8 and not self.unaligned_ready:
            self.aligned = True
        if phase == 10 and self.hold:
            flags |= 2048
        if self.fault:
            flags |= 1024
        e = dict(state=phase, step=self.step, v_limit=20, ptp={"phase": 0}, drive_status=drive, target=drive & 7, flags=flags, wait=0,
                 healthy=healthy, cal_version=2 if 3 <= phase <= 10 else 0, settled=0,
                 bus_version=3 if 3 <= phase <= 10 else 0, bus_pending=0, bus_sample=0,
                 heartbeat=4950 if armed else 0, stable=0,
                 first_reason=self.fault, first_sample=117000 if self.fault else 0, first_peak_q24=self.first_peak or 0,
                 first_current_valid=int(self.first_peak is not None),
                 first_i_limit_q24=25165824 if self.fault else 0, first_fault=8 if self.fault else 0,
                 reset_fault=reset_fault, reset_epoch=reset_epoch,
                 first_speed_valid=int(bool(self.fault) and self.first_speed is not None),
                 first_speed_um_s=(self.first_speed or 0) if self.fault else 0, first_v_limit_um_s=30000 if self.fault else 0,
                 exit_sample=self.frame if phase == 10 else 0, pwm_off_sample=0, en_off_sample=0, relay_off_sample=0,
                 align_frames=parameters.alignment_timing(self.commit)["done"] if self.aligned else 0, hold_count=2**32-2 if self.aligned else 0,
                 drop_count=3 if self.aligned else 0, hold_speed_um_s=0, drop_speed_um_s=0,
                 angle_switched=int(self.aligned))
        if phase == 1:
            e["cal_version"] = self.cal_version
        reply = dict(id=int(seq), boot=101, net_boot=202, r5_frame=self.frame, e4=e)
        if verb == "version":
            reply.update(self.version())
        elif verb == "trace-status":
            reply.update(schema=0, active=False, full=False, count=0)
        elif verb == "fault-sample":
            reply.update(error="FAULT_UNAVAILABLE")
        elif verb == "sample":
            vdc = 48.0 if 3 <= phase <= 10 else 0.0
            e["sample_bus_valid"] = bool(vdc)
            mask = 23 if 3 <= phase <= 10 else 7
            live = phase in (7, 9)
            reply.update(sample=dict(sample_id=self.frame*500, tick=self.frame*5000, groups=15, adc_schema=2,
                                     adc_quality=1 << 17, gain_source="nominal", active_enable=mask,
                                     adc_lanes=[dict(raw=15729 if v == 3 and vdc else 0, active_version=v, bias_q16=0,
                                     sample_version=v) for v in (2, 2, 2, 1, 3)], qep_buffer_requested=active,
                                     qep_feedback_qualified=active, qep_receiver_ready=active, qep_count=0, raw_valid=True,
                                     qep_feedback_epoch=self.qep_epoch, status=0, encoder_angle_valid=active, encoder_angle_rad=0,
                                     valid_mask=32 | mask, cal_samples=1024, measurement_fault=(reset_fault or 8) if active else 0,
                                     fault=(reset_fault or 8) if active else 0, current_valid=True, position_valid=active,
                                     speed_valid=active, position_mm=self.position, speed_mm_s=0, host_ready=self.pos_ready,
                                     host_receipt_revision=0, p0_valid=False, commit_accepted=False, commit_result=0,
                                     command_revision=self.run, mode=self.mode if live else 0, reference_permitted=live,
                                     adopted_mode=self.mode if live else 0, adopted_revision=self.run if live else 0,
                                     adopted_position_mm=self.target if self.mode == Mode.POSITION else None,
                                     adopted_id_a=self.position_id if self.mode == Mode.POSITION else 0,
                                     alignment_state=0, ia_a=0, ib_a=0, ic_a=0, current_sum_a=0, id_a=0, iq_a=0,
                                     id_ref_a=0, iq_ref_a=0, ud_raw_v=0, uq_raw_v=0, ud_v=0, uq_v=0,
                                     speed_ref_mm_s=0, position_ref_mm=0, vdc_v=vdc, foc_vdc_valid=bool(vdc), foc_vdc_v=vdc))
            reply["sample"].update(self.position_sample)
            if self.config and phase == 1:
                if not self.cal_version:
                    reply["sample"].update(cal_samples=0, adc_quality=0)
                version = self.cal_version or self.config
                for lane in reply["sample"]["adc_lanes"][:3]:
                    lane.update(active_version=version, sample_version=version)
        elif verb == "an706-zero":
            reply.update(submitted=True, version=self.cal_version, receipt_tick=self.frame * 5000)
        elif verb == "an706-config":
            reply.update(submitted=True, version=self.config, gain_source="nominal", receipt_tick=self.frame * 5000)
        elif verb == "qep-feedback":
            reply.update(submitted=True, receipt_tick=self.frame * 5000)
        elif verb == "diagnostics":
            if hasattr(self, "previous"):
                reply.update(a53_link=dict(session=self.session), a53_previous_link=self.previous)
            words = [0x41374331, 2, 0x8C0, self.frame * 500, self.frame * 5000] + [0] * 75
            reply.update(words=words, diagnostic_epoch=0x41374301, status=64,
                         rt_fault=(reset_fault or 8) if active else 0, rt_tick=self.frame * 5000,
                         rt_sample_id=self.frame * 500, rt_ctrl_enable=active, rt_drive_flags=drive,
                         rt_quality=0, stop_reason=self.fault, pwm_period=10000, pwm_deadtime=100,
                         irq_frames=self.frame, exact_ack_count=self.frame, overruns=0, commits=0, rejects=0)
        elif verb == "drive-heartbeat" and not armed:
            reply = dict(id=int(seq), error="NOT_ARMED")
        elif verb in ("status", "command", "drive-heartbeat"):
            reply.update(armed=armed, stop_pending=False, selected_mode=self.mode, selected_revision=self.selected,
                         selection_confirmed=bool(self.confirmed), confirmed_revision=self.confirmed,
                         clear_confirmed=self.clear, dispatched_revision=self.run, drive_status=drive,
                         position_flags=3 if flags & 128 else 1 if active else 0)
            if verb == "command":
                revision = self.run if int(args[0]) in (Action.START, Action.SETPOINT) else self.selected
                reply.update(decision=4 if deny else 0, accepted_revision=0 if deny else revision, firmware_request_id=int(seq),
                             ipc_request_id=self.frame)
                if int(args[0]) in (Action.STOP, Action.END) and not reply["decision"]:
                    reply["receipt_tick"] = self.frame * 5000
        else:
            raise AssertionError(verb)
        self.reply = json.dumps(reply).encode() + b"\n"

    def recv(self, n):
        return self.reply

    def actions(self):
        return [Action(int(a[0])) for v, a, _ in self.requests if v == "command"]


class E4Studio(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        if Path("C:/Windows/Fonts/msyh.ttc").is_file():
            QFontDatabase.addApplicationFont("C:/Windows/Fonts/msyh.ttc")
        style(cls.app)
        cls.root = ROOT / ".runtime/e4/gui" / uuid.uuid4().hex
        cls.root.mkdir(parents=True)
        print("Isolated Studio results", cls.root, flush=True)

    def setup_ui(self, offline, commit=parameters.ALIGNMENT_FIRMWARE):
        cfg = parameters.load_config(E4_PACKAGE / "motor.json" if offline else
                                     ROOT / "scripts/motor_control_studio/e4_motor.json")
        self.wire = wire = Wire(cfg)
        wire.commit = commit
        settings = QSettings(str(self.root / (self._testMethodName + ".ini")), QSettings.Format.IniFormat)
        settings.setValue("experimentRoot", str(self.root / "experiments"))
        for h in (patch.object(parameters, "E4_CONFIG", cfg),
                  patch("scripts.motor_control_studio.window.QSettings", return_value=settings),
                  patch("socket.create_connection", side_effect=wire.connect)):
            h.start()
            self.addCleanup(h.stop)
        self.w = w = Studio("127.0.0.1", 5002, demo_port=5002)
        self.addCleanup(self.close_ui)
        w.resize(1760, 1040)
        w.show()
        w.connect_button.click()
        until(lambda: w.control and w.latest)
        return w, wire

    def close_ui(self):
        self.w.close()
        until(lambda: self.w.worker is None and not self.w.library.jobs.pending)
        # Closing only hides a window. Release it before another Qt suite
        # installs a style on every widget in this process.
        self.w.deleteLater()
        QApplication.sendPostedEvents(self.w, QEvent.Type.DeferredDelete)

    def capture(self, name):
        self.app.processEvents()
        self.assertTrue(self.w.grab().save(str(self.root / (name + ".png"))))

    def phase(self, state):
        until(lambda: self.w.control.get("e4", {}).get("state") == state and self.w.latest["e4"]["state"] == state)

    def action(self, action):
        w, wire = self.w, self.wire
        btn = w.actions[action]
        try:
            until(lambda: btn.isEnabled() and w.fresh_status() and w.monitor.received and
                  monotonic() - w.monitor.received < .2)
        except AssertionError:
            print("Blocked", action.name, w.notice.text(), w.reason.text(), w.e4.busy,
                  w.an706_panel.applied, w.accepted_selection, vars(w.e4.gate), w.an706_panel.summary.text(), flush=True)
            raise
        self.assertTrue(btn.isVisible(), action)
        before = wire.actions()
        print("Operator", action.name, wire.phase, flush=True)
        btn.click()
        if w.e4.pending:
            self.assertEqual(wire.actions(), before)
            self.assertNotIn(action, (Action.ARM, Action.RELAY, Action.ENABLE))
            self.assertTrue(w.e4.confirm.isEnabled())
            w.e4.confirm.click()
        try:
            until(lambda: w.e4.busy is None and w.e4.permit is None and len(wire.actions()) > len(before))
        except AssertionError:
            print(action, wire.actions(), w.notice.text(), w.reason.text(), w.e4.busy, flush=True)
            raise
        sent = Action.ARM_MBDL4 if action == Action.ARM else action
        self.assertEqual(wire.actions(), before + ([Action.CLEAR, sent] if action == Action.ARM else [sent]))

    def test_default_c_studio(self):
        cc = native_compiler()
        self.assertTrue(cc)
        c = build_fixture(cc, self.root, 3, unified=True, mbdl4=True, e2=True, e4=True,
                          run=E4_PACKAGE)
        settings = QSettings(str(self.root / "c.ini"), QSettings.Format.IniFormat)
        settings.setValue("experimentRoot", str(self.root / "c"))
        with patch("scripts.motor_control_studio.window.QSettings", return_value=settings), Loopback(c) as board:
            board.c.fixture_e4_fault(13)
            board.c.fixture_e2_stream(1)
            self.w = w = Studio("127.0.0.1", board.port, demo_port=board.port)
            w.resize(1760, 1040)
            w.show()
            try:
                w.connect_button.click()
                until(lambda: w.control and w.latest or not w.worker)
                self.assertEqual(w.identity.get("build_id"), "mbdl4-e4-unified-4", w.notice.text())
                self.assertEqual(w.identity["e4_schema"], 10)
                self.assertTrue(w.identity["trip_ready"])
                for report in (w.control, w.latest):
                    for key in ("first_speed_valid", "reset_fault", "reset_epoch"):
                        self.assertEqual(report["e4"][key], 0)
                self.assertFalse(w.actions[Action.ARM].isEnabled())
                self.assertFalse(w.actions[Action.CLEAR].isEnabled())
                self.assertEqual(w.control["e4"]["state"], 0)
                w.library.name.setText("E4 默认包 C 回环")
                w.start_trend_button.click()
                until(lambda: w.trend_file is not None)
                path = w.trend_file.path
                until(lambda: w.quick_prep["开启编码器反馈"].isEnabled() and w.fresh_status() and
                      w.monitor.received and monotonic()-w.monitor.received < .2)
                w.quick_prep["开启编码器反馈"].click()
                self.assertTrue(w.e4.pending)
                self.assertTrue(w.actions[Action.STOP].isEnabled())
                w.e4.confirm.click()
                until(lambda: w.control["e4"]["state"] == 1)
                until(w.actions[Action.CAUSE_CLEARED].isEnabled)
                w.nav[1].click()
                w.device.select(3)
                until(lambda: w.diagnostics.snapshot or not w.worker)
                self.assertTrue(w.diagnostics.snapshot, w.notice.text())
                w.actions[Action.STOP].click()
                until(lambda: w.an706_panel.operation is None or not w.worker)
                self.assertIn("已停止", w.an706_panel.summary.text(), w.notice.text())
                print("C loopback", w.identity["params"], "frame", w.control["r5_frame"],
                      "drive", w.control["drive_status"], w.an706_panel.summary.text(), flush=True)
                self.capture("stop-c")
                w.stop_trend_button.click()
                until(lambda: not w.library.jobs.pending)
                rows = csv_rows(path)
                self.assertEqual(rows[-1]["e4_state"], "0")
                self.assertIn("1", [row["e4_state"] for row in rows])
                self.assertTrue(all(r["e4_first_speed_valid"] == "0" and not r["e4_first_speed_um_s"]
                                    and r["e4_reset_fault"] in ("0", "13") for r in rows))
                print("C export", path, len(rows), "samples", flush=True)
            finally:
                self.close_ui()

    def open_feedback(self, pair):
        # Go through the actual operator step. Direct phase injection skips
        # the new session boundary, including recovery from stale STOP data.
        count = sum(verb == "qep-feedback" for verb, *_ in self.wire.requests)
        self.wire.startup_pair = pair
        w = self.w
        button = w.quick_prep["开启编码器反馈"]
        until(lambda: button.isEnabled() and w.fresh_status() and w.e4.fresh_sample())
        button.click()
        self.assertTrue(w.e4.pending and w.e4.confirm.isEnabled())
        w.e4.confirm.click()
        until(lambda: w.an706_panel.operation is None and w.control["e4"]["state"] == 1
              and w.latest.get("qep_buffer_requested"))
        self.assertEqual(sum(verb == "qep-feedback" for verb, *_ in self.wire.requests), count + 1)

    def lamp_and_config(self, reopening):
        w = self.w
        until(w.e4.lamp.isEnabled)
        w.e4.lamp.click()
        self.assertEqual("24 V" in w.e4.prompt.text(), reopening)
        w.e4.confirm.click()
        apply = w.quick_prep["应用采样参数"]
        until(lambda: apply.isEnabled() and w.an706_panel.apply.isEnabled() and w.e4.fresh_sample()
              and w.latest["e4"]["flags"] & 8192)
        apply.click()
        until(lambda: w.e4.pending and w.e4.confirm.isEnabled())
        w.e4.confirm.click()
        until(lambda: w.an706_panel.applied and not w.an706_panel.operation)
        self.assertEqual(w.an706_panel.applied.version, self.wire.config)
        self.assertEqual(w.an706_panel.applied.cal_version, self.wire.cal_version)
        self.assertEqual(w.latest["cal_samples"], 1024)

    def normal_end(self, phase):
        w, wire = self.setup_ui(False)
        self.open_feedback((13, 38))
        self.action(Action.CAUSE_CLEARED)
        self.lamp_and_config(False)
        # Simulate the three source states at the wire boundary. No PREPARE
        # command or bench review file. The entire exit and re-entry use Qt.
        wire.phase = phase
        self.phase(phase)
        self.action(Action.END)
        self.phase(10)
        self.assertFalse(w.an706_panel.qep.isEnabled())
        wire.phase, wire.step = 0, 0
        self.phase(0)
        until(lambda: w.an706_panel.stop_check and w.an706_panel.stop_check.closed)
        check = w.an706_panel.stop_check
        self.assertTrue(check and check.result == "passed", check and check.record)
        self.assertFalse(w.e4.lamp_checked or w.an706_panel.applied)
        wire.high_frames = 99
        self.open_feedback((0, 0))
        self.assertFalse(w.e4.lamp.isEnabled() or w.an706_panel.apply.isEnabled())
        self.assertFalse(w.actions[Action.CAUSE_CLEARED].isEnabled())
        wire.high_frames = 100
        self.lamp_and_config(True)
        self.assertEqual(wire.actions(), [Action.CAUSE_CLEARED, Action.LAMP, Action.END, Action.LAMP])
        self.assertEqual([v for v, *_ in wire.requests if v.startswith("an706-")], ["an706-config", "an706-zero"] * 2)
        print("END_REOPEN", phase, "STOP=0 END=1 resets=1/0 configs=2", json.dumps(check.record), flush=True)

    def test_precharge_end(self):
        self.normal_end(3)

    def test_ready_end(self):
        self.normal_end(8)

    def test_run_end(self):
        self.normal_end(9)

    def assert_preparation_blocked(self):
        w = self.w
        for button in (w.an706_panel.apply, w.an706_panel.zero,
                       w.quick_prep["应用采样参数"], w.quick_prep["三相零点校准"]):
            self.assertFalse(button.isEnabled(), button.text())
            button.click()
        self.assertIsNone(w.e4.pending)
        self.assertIsNone(w.an706_panel.operation)
        self.assertFalse(any(v in ("an706-config", "an706-zero") for v, *_ in self.wire.requests))

    def assert_startup_stop(self):
        w = self.w
        self.assertIn("STOP", w.reason.text())
        self.assertTrue(w.actions[Action.STOP].isEnabled())
        self.assertFalse(w.actions[Action.CAUSE_CLEARED].isEnabled())
        self.assertFalse(w.e4.lamp.isEnabled() or w.e4.lamp_checked)
        self.assert_preparation_blocked()

    def assert_unreset_high(self):
        w, wire = self.w, self.wire
        until(lambda: w.latest["measurement_fault"] == 8 and
              w.latest["e4"]["healthy"] == w.control["e4"]["healthy"] == 99)
        self.assertFalse(w.e4.gate.blocked or w.e4.lamp.isEnabled() or w.e4.lamp_checked)
        self.assertFalse(w.actions[Action.CAUSE_CLEARED].isEnabled())
        self.assertIsNone(w.e4.current_reset_ticket())
        self.assertIsNone(w.e4.gate.low_epoch)
        self.assert_preparation_blocked()
        wire.high_frames = 100
        until(w.e4.lamp.isEnabled)
        self.assertFalse(w.e4.gate.reopen or w.e4.gate.reset_sent or w.e4.gate.reset_accepted)
        self.assertFalse(w.actions[Action.CAUSE_CLEARED].isEnabled())
        self.assert_preparation_blocked()
        for packet in (w.control, w.latest):
            self.assertEqual(packet["e4"]["healthy"], 100)
            self.assertEqual(packet["e4"]["flags"], 1)
            self.assertEqual(packet["e4"]["drive_status"] & 0x5f, 0)

    def test_default_direct_high_requires_lamp(self):
        w, wire = self.setup_ui(False)
        wire.high_frames = 99
        self.open_feedback((0, 0))
        self.assert_unreset_high()
        for bad in (dict(healthy=99), dict(healthy=None), dict(flags=0), dict(flags=16385),
                    dict(reset_epoch=37), dict(drive_status=1), dict(drive_status=None), dict(first_reason=14)):
            status = dict(w.control, e4=dict(w.control["e4"], **bad))
            latest = dict(w.latest, e4=dict(w.latest["e4"], **bad))
            self.assertFalse(healthy_feedback(status, w.latest), bad)
            self.assertFalse(healthy_feedback(w.control, latest), bad)
        self.assertFalse(wire.actions())
        self.assertTrue(w.latest["qep_feedback_qualified"])
        self.lamp_and_config(False)
        self.assertFalse(w.actions[Action.PREPARE].isEnabled() or w.actions[Action.ARM].isEnabled())
        self.action(Action.STOP)
        self.assertEqual(wire.actions(), [Action.LAMP, Action.STOP])

    def test_default_spontaneous_high_cancels_reset(self):
        w, wire = self.setup_ui(False)
        self.open_feedback((13, 37))
        reset = w.actions[Action.CAUSE_CLEARED]
        until(reset.isEnabled)
        reset.click()
        self.assertTrue(w.e4.pending and w.e4.confirm.isEnabled())
        wire.high_frames = 99
        wire.reset_pair = (0, 0)
        until(lambda: w.latest["measurement_fault"] == 8 and w.control["e4"]["healthy"] == 99)
        self.assertIsNone(w.e4.pending)
        w.e4.confirm.click()
        w.send_action(Action.CAUSE_CLEARED, approved=True, reset_ticket=(13, 37))
        self.assert_unreset_high()
        self.assertFalse(wire.actions())
        self.lamp_and_config(False)
        self.assertEqual(wire.actions(), [Action.LAMP])

    def test_default_recurrent_low_cancels_lamp(self):
        w, wire = self.setup_ui(False)
        self.open_feedback((0, 0))
        until(w.e4.lamp.isEnabled)
        w.e4.lamp.click()
        self.assertTrue(w.e4.pending)
        wire.reset_pair = (13, 38)
        until(lambda: w.latest["measurement_fault"] == 13 and w.control["e4"]["reset_epoch"] == 38)
        w.e4.confirm.click()
        self.assert_startup_stop()
        self.action(Action.STOP)
        self.assertEqual(wire.actions(), [Action.STOP])

    def test_default_ack_fault_new_feedback(self):
        w, wire = self.setup_ui(False)
        self.open_feedback((13, 37))
        self.action(Action.CAUSE_CLEARED)
        until(w.e4.lamp.isEnabled)
        w.e4.lamp.click()
        w.e4.confirm.click()
        until(w.an706_panel.apply.isEnabled)
        wire.fault, wire.phase = 14, 11
        self.phase(11)
        self.assertIn("实测速度超限", w.reason.text())
        self.action(Action.STOP)
        until(lambda: w.an706_panel.operation is None)
        self.action(Action.ACK_FAULT)
        self.phase(0)
        self.assertFalse(w.e4.gate.blocked or w.e4.gate.reopen or w.e4.lamp_checked or w.an706_panel.applied)
        self.assertEqual(w.latest["cal_samples"], 1024)
        self.assertIn("本轮未校准", w.reason.text())
        self.assertIn("开启反馈", w.reason.text())
        self.assertIn("不会复位驱动板", w.reason.text())
        self.assert_preparation_blocked()
        self.assertEqual(sum(verb == "qep-feedback" for verb, *_ in wire.requests), 1)
        wire.high_frames = 99
        self.open_feedback((0, 0))
        self.assert_unreset_high()
        self.lamp_and_config(False)
        self.assertEqual(wire.actions(), [Action.CAUSE_CLEARED, Action.LAMP, Action.STOP,
                                         Action.ACK_FAULT, Action.LAMP])

    def test_default_feedback_lost_before_lamp(self):
        w, wire = self.setup_ui(False)
        wire.high_frames = 99
        self.open_feedback((0, 0))
        wire.reset_pair = (4, 0)
        until(lambda: w.latest["measurement_fault"] == 4)
        self.assert_startup_stop()
        wire.reset_pair, wire.high_frames = (0, 0), 100
        until(lambda: w.latest["measurement_fault"] == 8 and w.control["e4"]["healthy"] == 100)
        self.assert_startup_stop()
        self.assertEqual(wire.actions(), [])

    def check_erru_low(self, code):
        w, wire = self.setup_ui(False)
        self.open_feedback((code, 37))
        self.assert_startup_stop()
        w.actions[Action.CAUSE_CLEARED].click()
        self.assertIsNone(w.e4.pending)
        self.assertEqual(wire.actions(), [])

    def test_default_erru_low_requires_stop(self):
        self.check_erru_low(14)

    def test_default_both_low_requires_stop(self):
        self.check_erru_low(15)

    def test_default_feedback_restart_cancels_apply(self):
        w, wire = self.setup_ui(False)
        self.open_feedback((13, 37))
        self.action(Action.CAUSE_CLEARED)
        until(w.e4.lamp.isEnabled)
        w.e4.lamp.click()
        w.e4.confirm.click()
        apply = w.quick_prep["应用采样参数"]
        until(apply.isEnabled)
        apply.click()
        self.assertTrue(w.e4.pending and w.e4.confirm.isEnabled())
        # Both inputs stay high. A new feedback epoch revokes the lamp check
        # and must cancel the already-open configuration confirmation.
        wire.qep_epoch += 1
        until(lambda: w.latest["qep_feedback_epoch"] == wire.qep_epoch)
        self.assertIsNone(w.e4.pending)
        w.e4.confirm.click()
        self.assert_startup_stop()
        self.assertEqual(wire.actions(), [Action.CAUSE_CLEARED, Action.LAMP])

    def test_app15_readonly_stop(self):
        w, wire = self.setup_ui(False, "2e5613c80e7d9da27fe2144b660ad296213fbffb")
        self.assertTrue(w.identity["read_only"])
        self.assertFalse(parameters.power_ready(w.identity))
        self.assertTrue(w.latest and w.control)
        self.assertFalse(any(item.isEnabled() for item in w.e4.deck.buttons.values()))
        self.assertFalse(any(item.isEnabled() for action, item in w.actions.items() if action != Action.STOP))
        self.action(Action.STOP)
        self.assertEqual(wire.actions(), [Action.STOP])

    def test_app16_readonly_stop(self):
        w, wire = self.setup_ui(False, parameters.D5_FIRMWARE)
        self.assertTrue(w.identity["read_only"])
        self.assertEqual(parameters.config_for(w.identity)["values"]["v_trip"], 30)
        self.assertFalse(parameters.power_ready(w.identity))
        self.assertFalse(any(item.isEnabled() for action, item in w.actions.items() if action != Action.STOP))
        self.action(Action.STOP)
        self.assertEqual(wire.actions(), [Action.STOP])

    def test_old_pair_status_and_stop(self):
        from scripts.motor_control_client import MotorControlClient
        app13 = "7a2fc9172998be95914f71f96283f16cb46d95f5"
        app14 = "fe0577a1317f035ce21c63d96cd11456c574cb80"
        w, wire = self.setup_ui(False, app14)
        self.assertTrue(w.latest and w.control)
        self.assertIn("核对工作区", w.reason.text())
        w.device.update_system()
        self.assertIn("版本不匹配", w.device.system[3].text())
        for commit in (app13, app14, parameters.ALIGNMENT_FIRMWARE):
            pair = dict(w.identity, firmware_commit=commit, a53_commit=commit, r5_commit=commit)
            if commit == parameters.ALIGNMENT_FIRMWARE:
                pair["r5_commit"] = app14
            self.assertFalse(parameters.version_matches(pair) or parameters.power_ready(pair))
            client = MotorControlClient.__new__(MotorControlClient)
            client._e4_identity = pair
            with self.assertRaisesRegex(RequestError, "核对工作区"):
                client.command(Action.PREPARE)
        self.action(Action.STOP)
        self.assertEqual(wire.actions(), [Action.STOP])

    def test_default_denied_and_stop(self):
        w, wire = self.setup_ui(False)
        for mismatch in (dict(pl_hash=0), dict(v_max=31), dict(trip_q24=1), dict(protection_source="bench-v1"),
                         dict(r5_commit=None), dict(r5_commit="b"*40), dict(a53_commit=None),
                         dict(u_q24=51201), dict(e4_abi=0x45340003), dict(params="foreign"), dict(e4_schema=1), dict(application_id=0x45344101),
                         dict(build_id="mbdl4-e4-1"), dict(application_id=0x4158520d),
                         dict(application_id=0x45344102), dict(build_id="mbdl4-e4-1-r1")):
            with self.assertRaises(RequestError):
                candidate(dict(w.identity, **mismatch))
        from scripts.motor_control_client import MotorControlClient
        self.assertTrue(parameters.power_ready(w.identity))
        client = MotorControlClient.__new__(MotorControlClient)
        client._e4_identity = dict(w.identity, trip_q24=1)
        with self.assertRaisesRegex(RequestError, "保护配置不匹配"):
            client.request("command", Action.PREPARE)
        # Only ERRI low is the known startup latch on this inhibited setup.
        self.open_feedback((13, 38))
        panel = w.an706_panel
        self.assertEqual([use.isChecked() for use, *_ in panel.columns], [True, True, True, False, False])
        self.assertFalse(panel.columns[4][1].text())
        until(lambda: w.actions[Action.CAUSE_CLEARED].isEnabled())
        self.assert_preparation_blocked()
        wire.high_frames = 99
        self.action(Action.CAUSE_CLEARED)
        until(lambda: w.latest["e4"]["healthy"] == w.control["e4"]["healthy"] == 99)
        self.assertFalse(w.e4.lamp.isEnabled())
        self.assert_preparation_blocked()
        wire.high_frames = 100
        until(lambda: w.e4.lamp.isEnabled())
        self.assertFalse(w.actions[Action.CAUSE_CLEARED].isEnabled())
        self.assert_preparation_blocked()
        w.e4.lamp.click()
        self.assertTrue(w.e4.confirm.isEnabled())
        w.monitor.received = monotonic() - .36
        w.e4.confirm.click()
        self.assertFalse(w.e4.lamp_checked)
        self.assert_preparation_blocked()
        until(w.e4.lamp.isEnabled)
        w.e4.lamp.click()
        self.assertTrue(w.e4.confirm.isEnabled())
        w.e4.confirm.click()
        until(lambda: panel.apply.isEnabled())
        self.assertTrue(w.e4.lamp_checked)
        # Stale PL settings from a prior round cannot authorize zeroing.
        self.assertEqual((w.latest["active_enable"], w.latest["cal_samples"]), (7, 1024))
        self.assertFalse(panel.zero.isEnabled() or w.quick_prep["三相零点校准"].isEnabled())
        self.assertEqual(wire.actions(), [Action.CAUSE_CLEARED, Action.LAMP])
        self.assertFalse(w.actions[Action.END].isVisible())
        w.library.name.setText("E4 仅反馈")
        w.start_trend_button.click()
        until(lambda: w.trend_file is not None)
        path = w.trend_file.path
        for a in (Action.SELECT, Action.CONFIRM, Action.PREPARE, Action.CLEAR, Action.ARM, Action.ENABLE):
            self.assertFalse(w.actions[a].isEnabled(), a)
            w.actions[a].click()
        self.assertEqual(wire.actions(), [Action.CAUSE_CLEARED, Action.LAMP])
        self.capture("disabled")
        w.nav[1].click()
        w.device.select(3)
        self.action(Action.STOP)
        self.phase(0)
        until(lambda: w.an706_panel.operation is None)
        self.assertIn("已停止", w.an706_panel.summary.text())
        w.stop_trend_button.click()
        until(lambda: not w.library.jobs.pending)
        self.assertTrue(w.identity["trip_ready"])
        self.assertFalse(w.e4.lamp_checked)
        self.assertEqual(csv_rows(path)[-1]["e4_state"], "0")
        print("Disabled export", path, flush=True)

    def test_reset_binds_continuous_fault(self):
        w, wire = self.setup_ui(True)
        button = w.actions[Action.CAUSE_CLEARED]
        w.library.name.setText("E4 驱动复位确认")
        w.start_trend_button.click()
        until(lambda: w.trend_file is not None)
        path = w.trend_file.path
        self.open_feedback((13, 0xffffffff))
        until(lambda: button.isEnabled() and w.e4.current_reset_ticket() == (13, 0xffffffff))
        button.click()
        self.assertTrue(w.e4.confirm.isEnabled())
        self.capture("reset_prompt")
        w.monitor.received = monotonic() - .36
        w.e4.confirm.click()
        self.assertEqual(wire.actions(), [])
        until(lambda: button.isEnabled() and w.e4.current_reset_ticket() == (13, 0xffffffff))
        w.send_action(Action.CAUSE_CLEARED, approved=True, reset_ticket=(13, 38))
        self.assertIsNone(w.e4.busy)
        self.action(Action.CAUSE_CLEARED)
        commands = [args for verb, args, _ in wire.requests if verb == "command"]
        self.assertEqual([list(map(int, args[:4])) for args in commands], [[21, 0, 0xffffffff, 13]])
        self.assertFalse(button.isEnabled())
        w.stop_trend_button.click()
        until(lambda: not w.library.jobs.pending)
        rows = {(int(r["e4_reset_fault"]), int(r["e4_reset_epoch"])) for r in csv_rows(path)}
        self.assertIn((13, 0xffffffff), rows)
        self.assertTrue(any("故障码 13 · 本次故障 #4294967295" in event
                            for event in w.experiments.index[str(path)]["events"]))
        print("Confirmed fault only", commands, path, flush=True)

    def test_broken_epoch_requires_stop(self):
        w, wire = self.setup_ui(False)
        self.open_feedback((13, 37))
        button = w.actions[Action.CAUSE_CLEARED]
        until(button.isEnabled)
        button.click()
        self.assertIn("ERRI 低 · 本次故障 #37", w.e4.prompt.text())
        wire.reset_pair = (13, 38)
        until(lambda: not w.e4.pending)
        w.e4.confirm.click()
        self.assert_startup_stop()
        self.assertEqual(wire.actions(), [])

    def test_first_speed_validity(self):
        w, wire = self.setup_ui(True)
        w.library.name.setText("E4 首故障测速")
        w.start_trend_button.click()
        until(lambda: w.trend_file is not None)
        path = w.trend_file.path
        for fault, speed, title, peak, current in ((22, None, "未知", None, "未知"),
                                                  (13, 0, "0", 0, "0"), (19, 0, "0", 1 << 24, "1")):
            wire.first_peak = peak
            wire.first_speed, wire.fault, wire.phase = speed, fault, 11
            self.phase(11)
            from scripts.motor_control_studio.e4 import first_fault
            # The full latch lives in device details. Only 13/14 duplicate it on the deck.
            detail = first_fault(w.control["e4"])
            self.assertIn(f"速度 / 阈值 {title} /", detail)
            self.assertIn(f"电流峰值 / 阈值 {current} /", detail)
            if fault == 13:
                self.assertIn(detail, w.reason.text())
            t = w.workspace.tuning
            t.filter.setCurrentText("控制与联锁")
            until(lambda: t.table.item(t.rows["e4.first_speed"], 1).text() == title)
            until(lambda: t.table.item(t.rows["e4.first_current"], 1).text() == current)
            if fault == 22:
                self.assertIn("退出判据失效", w.reason.text())
                self.capture("first_invalid")
            else:
                self.capture("first_zero" if peak == 0 else "first_peak")
            self.action(Action.ACK_FAULT)
            self.phase(0)
        w.stop_trend_button.click()
        until(lambda: not w.library.jobs.pending)
        rows = {(r["e4_first_reason"], r["e4_first_speed_valid"], r["e4_first_speed_um_s"])
                for r in csv_rows(path) if r["e4_first_reason"] != "0"}
        self.assertEqual(rows, {("22", "0", ""), ("13", "1", "0"), ("19", "1", "0")})
        samples = [sample["e4"] for _, sample in read_page(path, PageStart())[0]]
        self.assertEqual({(e["first_reason"], e.get("first_speed_um_s")) for e in samples if e["first_reason"]},
                         {(22, None), (13, 0), (19, 0)})
        currents = {(r["e4_first_reason"], r["e4_first_current_valid"], r["e4_first_peak_q24"], r["e4_first_peak_raw_q24"])
                    for r in csv_rows(path) if r["e4_first_reason"] != "0"}
        self.assertEqual(currents, {("22","0","","0"), ("13","1","0","0"), ("19","1","16777216","16777216")})
        self.assertEqual({(e["first_reason"], e.get("first_peak_q24")) for e in samples if e["first_reason"]},
                         {(22, None), (13, 0), (19, 16777216)})
        print("Fault current export", sorted(currents), flush=True)
        events = w.experiments.index[str(path)]["events"]
        for current in ("未知", "0", "1"):
            self.assertTrue(any(f"电流峰值 / 阈值 {current} /" in row for row in events))
        for title in ("未知", "0"):
            self.assertTrue(any(f"速度 / 阈值 {title} /" in row for row in events))
        print("Fault speed export", sorted(rows), path, flush=True)

    def permit_page(self, cleared=False):
        w, wire = self.setup_ui(True)
        wire.phase = 3
        wire.clear = cleared
        self.phase(3)
        w.e4.gate.open(False)
        w.an706_panel.applied = AppliedConfig(23, 1, (0,)*5, wire.qep_epoch, 2, 3)
        button = w.actions[Action.ARM]
        until(lambda: button.isEnabled() and button.isVisible() and w.control["clear_confirmed"] == cleared)
        return w, wire, button

    def test_permit_no_late_arm(self):
        w, wire, button = self.permit_page()
        e = w.e4
        for case in ("reject", "timeout", "disconnect", "fault", "restart", "lost", "stop"):
            with self.subTest(case=case):
                until(lambda: button.isEnabled() and w.fresh_status() and e.fresh_sample())
                s = w.fresh_status()
                with patch.object(w, "send") as send:
                    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
                    self.assertFalse(e.pending)
                    self.assertEqual(button.text(), "正在申请…")
                    receipt = dict(permit_ticket=e.permit_serial, r5_frame=s["r5_frame"], decision=0)
                    if case == "reject":
                        e.permit_packet("reply", (Action.CLEAR, dict(receipt, decision=3)))
                    elif case == "timeout":
                        e.permit_deadline = 0
                    elif case == "disconnect":
                        w.disconnecting = True
                    elif case == "fault":
                        e.permit_packet("status", dict(s, e4=dict(s["e4"], first_reason=13)))
                    elif case == "restart":
                        e.permit_packet("status", dict(s, boot=s["boot"]+1))
                    elif case == "lost":
                        e.permit_packet("sample_gap", {})
                    else:
                        e.before_send("command", (Action.STOP,))
                    e.permit_packet("reply", (Action.CLEAR, receipt))
                    w.disconnecting = False
                    e.permit_packet("status", dict(s, clear_confirmed=True, r5_frame=s["r5_frame"]+1))
                    self.assertIsNone(e.permit)
                    self.assertNotIn("正在申请", e.permit_note)
                    self.assertEqual([c.args[1] for c in send.call_args_list if c.args[0] == "command"], [Action.CLEAR])
                w.refresh_controls()
        self.assertEqual(wire.actions(), [])

    def test_permit_single_click_after_clear(self):
        w, wire, button = self.permit_page(True)
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        self.assertFalse(w.e4.pending or w.e4.confirmation.isVisible())
        self.assertEqual(button.text(), "正在申请…")
        self.phase(4)
        self.assertEqual(wire.actions(), [Action.ARM_MBDL4])

    def test_request_progress(self):
        from unittest.mock import Mock
        from scripts.motor_control_studio.worker import ObservedClient
        sock = Mock()
        traffic = []
        with patch("socket.create_connection", return_value=sock):
            client = ObservedClient("127.0.0.1", timeout=.35)
        client.publish = lambda topic, data: traffic.append(data)
        sock.recv.side_effect = [b'{"id":', b'1}\n', b'{"id":2', TimeoutError("partial"), TimeoutError("empty")]
        client.request("status")
        for _ in range(2):
            with self.assertRaises(TimeoutError):
                client.request("drive-heartbeat")
        sock.sendall.side_effect = TimeoutError("send")
        with self.assertRaises(TimeoutError):
            client.request("sample")
        self.assertEqual([r["rx_bytes"] for r in traffic], [9, 7, 0, 0])
        self.assertEqual([r["first_byte"] is None for r in traffic], [False, False, True, True])
        self.assertEqual([r["received"] is None for r in traffic], [False, True, True, True])
        self.assertLessEqual(traffic[0]["first_byte"], traffic[0]["received"])
        self.assertIsNone(traffic[-1]["sent"])
        self.assertIn("partial", traffic[1]["error"])

    def test_disconnect_history(self):
        from scripts.motor_control_studio.archive import reserve
        from scripts.motor_control_studio.experiments import Capture
        from scripts.motor_control_studio.record_view import overview
        w, wire = self.setup_ui(False)
        w.start_trend_button.click()
        until(lambda: w.experiments.pc and w.experiments.pc.count >= 2)
        pc = w.experiments.pc
        until(lambda: len(w.requests) > 20)
        trace = Capture(w)
        trace.path, trace.record = reserve(w.library.root, "离线回环", "断线", "Trace", dict(time=trace.time))
        w.experiments.trace = trace
        with patch.object(wire, "recv", side_effect=[b'{"id":', TimeoutError("timed out")]):
            until(lambda: w.worker is None and not w.library.jobs.pending)
        self.assertEqual(len(w.last_fault), 20)
        last = w.last_fault[-1]
        self.assertEqual(last["rx_bytes"], 6)
        self.assertEqual(last["rx_reads"], 1)
        self.assertEqual(last["last_byte"], last["first_byte"])
        self.assertIsNotNone(last["first_byte"])
        self.assertIsNone(last["received"])
        self.assertIn("TimeoutError", last["error"])
        self.assertEqual(sum("timed out" in msg for msg in w.events), 1)
        self.assertFalse(w.control or w.identity)
        self.assertIn("输出未知", w.live_state.text())
        w.show_log()
        self.assertIn("last_disconnect", w.log.toPlainText())
        for cap in (pc, trace):
            data = json.loads((cap.path.parent / "experiment.json").read_bytes())
            self.assertEqual(data["last_disconnect"], list(w.last_fault))
            self.assertIn("received", data["link_context"]["last_status"])
            self.assertIn("已收 6 B", overview(data))
            self.assertIn("TCP 会话 1", overview(data))
        wire.previous = dict(session=1, tx_id=last["id"], tx_bytes=2726, tx_written=1460,
                             tx_remaining=1266, tx_acked=0, sndbuf_zero=1)
        w.connect_button.click()
        until(lambda: w.control and w.latest)
        w.send("request", "diagnostics")
        until(lambda: w.link_context.get("diagnostics", {}).get("previous") == wire.previous)
        self.assertEqual(w.link_context["tcp_session"], 2)
        self.assertEqual(w.previous_disconnect["link_context"], data["link_context"])
        self.assertEqual(w.previous_disconnect["last_disconnect"][-1], last)
        w.diagnostics.refresh_advanced()
        raw = json.loads(w.diagnostics.raw_detail.toPlainText())
        self.assertEqual(raw["diagnostics"]["a53_previous_link"], wire.previous)
        self.assertFalse(w.last_fault)
        self.assertEqual(w.requests[0]["id"], 1)
        self.assertFalse(any(r["error"] for r in w.requests))
        # Late CH5 results are ineligible for adoption, but still part of wire history.
        w.on_event("traffic", dict(id=99, verb="an706-bus", finished=monotonic()))
        self.assertEqual(w.requests[-1]["id"], 99)
        self.assertFalse(w.an706_panel.bus_check)
        w.disconnect_button.click()
        until(lambda: w.worker is None)
        self.assertFalse(w.last_fault)
        w.connect_button.click()
        until(lambda: w.control and w.latest)
        with patch.object(wire, "recv", side_effect=TimeoutError("empty")):
            until(lambda: w.worker is None)
        self.assertEqual(w.last_fault[-1]["rx_bytes"], 0)
        self.assertIsNone(w.last_fault[-1]["first_byte"])
        self.assertEqual(data, json.loads((trace.path.parent / "experiment.json").read_bytes()))

    def test_narrow_disconnect(self):
        from time import sleep

        w, wire = self.setup_ui(False)
        w.resize(1280, 900)
        until(lambda: w.width() == 1280)

        def warning():
            self.assertEqual(w.alert_line.text(), "输出未知，请检查独立急停")
            self.assertTrue(w.alert_line.isVisible() and not w.alert_line.visibleRegion().isEmpty())
            self.assertGreaterEqual(w.alert_line.width(), w.alert_line.sizeHint().width())

        def receive(n):
            if wire.requests[-1][0] != verb:
                return wire.reply
            if case == "STOP 未确认":
                return json.dumps(dict(json.loads(wire.reply), decision=4)).encode() + b"\n"
            if case.endswith("timed out"):
                if stop and not partial:
                    partial.append(b'{"id":')
                    return partial[0]
                raise TimeoutError(case)
            if case == "对端已关闭连接":
                return b""
            sleep(.4)  # Actual client total deadline, despite receiving the complete line.
            return wire.reply

        for case, record, stop in (("timed out", True, True),
                                   ("timed out", False, True),
                                   ("STOP 未确认", True, True),
                                   ("timed out", False, False),
                                   ("motor-control response deadline", True, False),
                                   ("对端已关闭连接", True, False)):
            verb = "command" if stop else "drive-heartbeat"
            before, partial = wire.actions(), []
            prior = sum(case in msg for msg in w.events)
            if record:
                w.start_trend_button.click()
                until(lambda: w.experiments.pc and w.experiments.pc.count >= 2)
                path = w.experiments.pc.path.parent / "experiment.json"
            with patch.object(wire, "recv", side_effect=receive):
                if stop:
                    QTest.mouseClick(w.disconnect_button, Qt.MouseButton.LeftButton)
                else:
                    w.worker.submit("command", Action.ARM_MBDL4, Mode.IDLE, 0, {})
                until(lambda: w.worker is None, 10)
            self.assertTrue(w.last_fault)
            last = w.last_fault[-1]
            self.assertEqual(last["verb"], verb)
            if stop:
                self.assertEqual(wire.actions(), before + [Action.STOP])
                self.assertEqual(last["action"], Action.STOP)
                self.assertEqual(last["id"], json.loads(wire.reply)["id"])
                self.assertLessEqual(last["queued"], last["sent"])
                self.assertLessEqual(last["sent"], last["finished"])
            self.assertIn(case, last["error"])
            timeout = case.endswith(("timed out", "deadline"))
            self.assertEqual(w.connection_state.text(), "连接超时" if timeout else "已断开")
            self.assertEqual(sum(case in msg for msg in w.events), prior + 1)
            if partial:
                self.assertEqual(last["rx_bytes"], 6)
                self.assertLessEqual(last["sent"], last["first_byte"])
                self.assertIsNone(last["received"])
            elif case == "STOP 未确认":
                self.assertGreater(last["rx_bytes"], 0)
            elif case.endswith("deadline"):
                self.assertGreater(last["rx_bytes"], 0)
                self.assertGreaterEqual(last["first_byte"] - last["sent"], .35)
            else:
                self.assertEqual(last["rx_bytes"], 0)
                self.assertIsNone(last["first_byte"])
            until(lambda: not w.library.jobs.pending, 15)
            if record:
                saved = json.loads(path.read_bytes())
                self.assertEqual(saved["last_disconnect"][-1], last)
                self.assertEqual(saved["link_context"], w.link_context)
                self.assertIn("last_status", saved["link_context"])
                self.assertEqual(sum(case in msg for msg in saved["events"]), 1)
            w.show_log()
            self.assertIn(case, w.log.toPlainText())
            QTest.qWait(4100)
            warning()
            w.report("记录保存成功")
            w.nav[1].click()
            warning()
            w.nav[0].click()
            wire.phase = 0
            w.connect_button.click()
            warning()
            until(lambda: w.control and w.latest)
            self.assertFalse(w.alert_line.isVisible() and "输出未知" in w.alert_line.text())
            print("1280", verb, record, case, last["id"], last["rx_bytes"], "warning retained, reconnect OK", flush=True)
        before = wire.actions()
        w.start_trend_button.click()
        until(lambda: w.experiments.pc and w.experiments.pc.count >= 2)
        path = w.experiments.pc.path.parent / "experiment.json"
        QTest.mouseClick(w.disconnect_button, Qt.MouseButton.LeftButton)
        until(lambda: w.worker is None and not w.library.jobs.pending, 15)
        self.assertEqual(wire.actions(), before + [Action.STOP])
        self.assertEqual(w.connection_state.text(), "已断开")
        self.assertFalse(w.last_fault or w.alert_line.isVisible())
        self.assertNotIn("last_disconnect", json.loads(path.read_bytes()))

    def test_stale_live_feedback(self):
        w, wire = self.setup_ui(False)
        wire.phase, wire.charge, wire.contact = 8, True, True
        self.phase(8)
        w.e4.deck.buttons[Mode.CURRENT].click()
        t = w.workspace.tuning
        t.filter.setCurrentText("本次实验")
        w.start_trend_button.click()
        until(lambda: w.experiments.pc and w.experiments.pc.count >= 2)
        self.assertTrue(w.tabs.currentIndex() == 0 and not w.pause_draw.isChecked())
        pc = w.experiments.pc
        count = pc.count
        spin = w.refs["id_a"]
        spin.setFocus()
        spin.selectAll()
        self.assertTrue(spin.hasFocus())
        selection = spin.lineEdit().selectedText()
        self.assertTrue(selection)
        row = dict(w.latest, ia_a=.125)
        fault = w.workspace.drive.fault

        def feedback(valid):
            expected = "故障输入正常" if valid else "故障输入 —"
            self.assertEqual(fault.text(), expected)
            self.assertTrue(w.fresh_status())
            cell = t.table.item(t.rows["ia_a"], 1).text()
            self.assertEqual(cell, w.monitor.values["ia_a"].text())
            self.assertEqual(cell == "—", not valid)
            tip = w.monitor.values["ia_a"].toolTip()
            if valid:
                self.assertEqual(float(cell), row["ia_a"])
                self.assertIn(str(row["ia_a"]), tip)
            for old in (.125, .25, .375):
                if not valid or old != row["ia_a"]:
                    self.assertNotIn(str(old), tip)
            self.assertEqual(spin.lineEdit().selectedText(), selection)

        def sample(lag):
            row["tick"] += 500000
            row["sample_id"] += 500
            w.status_time = monotonic()
            w.sample_time = w.status_time - lag
            w.on_event("sample", dict(row))
            w.timer.timeout.emit()
            feedback(not lag)

        sample(0)
        sample(1)
        sample(1)
        row["ia_a"] = .25
        sample(0)
        w.monitor.received = monotonic() - 1
        w.status_time = monotonic()
        w.timer.timeout.emit()
        feedback(False)
        row["ia_a"] = .375
        sample(0)
        self.assertEqual(pc.count, count + 5)
        w.disconnect_button.click()
        until(lambda: w.worker is None and not w.library.jobs.pending, 15)
        value = w.monitor.values["ia_a"]
        self.assertEqual(value.text(), "—")
        self.assertEqual(value.toolTip(), "")
        wire.position_sample["ia_a"] = .5
        w.connect_button.click()
        until(lambda: w.control and w.latest)
        self.assertEqual(float(value.text()), .5)
        self.assertIn("0.5 A", value.toolTip())
        self.assertNotIn("0.375", value.toolTip())

    def test_app21_readonly_stop(self):
        self.check_readonly(parameters.APP21)

    def test_app20_readonly_stop(self):
        self.check_readonly(parameters.APP20)

    def test_app19_readonly_stop(self):
        self.check_readonly(parameters.APP19)

    def test_app18_readonly_stop(self):
        self.check_readonly(parameters.APP18)

    def check_readonly(self, commit):
        w, wire = self.setup_ui(True, commit)
        self.assertTrue(w.identity["read_only"])
        self.assertFalse(parameters.power_ready(w.identity))
        self.action(Action.STOP)
        self.assertEqual(wire.actions(), [Action.STOP])

    def debug_ready(self):
        w, wire = self.setup_ui(True)
        wire.phase, wire.charge, wire.contact = 5, True, True
        self.phase(5)
        w.e4.gate.open(False)
        w.an706_panel.applied = AppliedConfig(23, 1, (0,)*5, wire.qep_epoch, 2, 3)
        w.refresh_controls()
        w.e4.deck.buttons[Mode.VOLTAGE].click()
        w.refs["uq_v"].setValue(-.125)
        return w, wire

    def authorize_debug(self, cancel=False):
        w = self.w
        servo = w.actions[Action.SERVO]
        until(lambda: servo.isEnabled() and w.fresh_status() and w.e4.fresh_sample()
              and monotonic() - min(w.status_time, w.monitor.received) < .15)
        servo.click()
        self.assertTrue(w.e4.pending and w.e4.confirm.isEnabled(), w.reason.text())
        if cancel:
            w.e4.cancel()
            w.update_shared()
        else:
            w.e4.confirm.click()

    def test_rejected_selection(self):
        w, wire = self.debug_ready()
        wire.reject_selection = True
        self.authorize_debug(cancel=True)
        self.assertFalse(wire.actions())
        self.authorize_debug()
        until(lambda: "未采用" in w.stage.text())
        self.assertIn("操作条件未满足", w.stage.text())
        self.assertIsNone(w.accepted_selection)
        wire.reject_selection = False
        n = len(wire.requests)
        until(lambda: any(v == "status" for v, *_ in wire.requests[n:]))
        self.assertEqual(wire.actions(), [Action.SELECT])
        self.authorize_debug()
        w.actions[Action.STOP].click()
        self.phase(0)
        self.assertFalse(set(wire.actions()) & {Action.CONFIRM, Action.ENABLE, Action.START})
        self.assertEqual(wire.actions()[-1], Action.STOP)

    def test_interrupted_voltage(self):
        self.check_debug_interruptions(Mode.VOLTAGE)

    def test_interrupted_fixed_current(self):
        self.check_debug_interruptions(Mode.CURRENT)

    def check_debug_interruptions(self, mode):
        w, wire = self.debug_ready()
        wire.unaligned_ready = True
        page = w.tabs.currentWidget()
        send = w.send
        config = w.an706_panel.applied

        def choose():
            w.e4.deck.buttons[mode].click()
            if mode == Mode.CURRENT:
                w.e4.stepped.setChecked(True)
            w.refresh_controls()

        def interrupt(verb, *args):
            send(verb, *args)
            if verb != "command" or args[0] != Action.ENABLE:
                return
            if case == "page":
                w.tabs.setCurrentWidget(w.experiments)
            elif case == "cancel":
                w.e4.cancel()
            elif case == "expired":
                w.monitor.received = monotonic() - 1
                w.expire_live_feedback()
            elif case == "stop":
                w.actions[Action.STOP].click()

        for case in ("page", "cancel", "expired", "reject", "stop"):
            with self.subTest(mode=mode, case=case):
                choose()
                before = len(wire.actions())
                wire.reject_start = case == "reject"
                with patch.object(w, "send", side_effect=interrupt):
                    self.authorize_debug()
                    if case == "stop":
                        self.phase(0)
                        self.assertEqual(wire.actions()[-1], Action.STOP)
                        self.assertFalse({Action.START, Action.PAUSE}.intersection(wire.actions()[before:]))
                        return
                    until(lambda: wire.phase == 10 and w.e4.busy is None)
                self.assertFalse(w.e4.debug or w.e4.debug_revision)
                wire.phase, wire.step = 8, 0
                self.phase(8)
                w.tabs.setCurrentWidget(page)
                self.assertEqual(config, w.an706_panel.applied)
                w.e4.deck.buttons[Mode.SPEED].click()
                self.assertEqual(w.mode.currentData(), Mode.SPEED)
                expected = [Action.SELECT, Action.CONFIRM, Action.ENABLE]
                if case == "reject":
                    expected.append(Action.START)
                self.assertEqual(wire.actions()[before:], expected + [Action.PAUSE])
                if case == "reject":
                    wire.reject_start = False
                    choose()
                    self.authorize_debug()
                    self.phase(9)
                    self.assertEqual(wire.actions()[-4:], expected)
                    self.assertFalse(w.e4.debug_revision)
                    self.action(Action.PAUSE)
                    wire.phase, wire.step, wire.run = 8, 0, 0
                    self.phase(8)

    def test_debug_pause_ownership(self):
        w, wire = self.debug_ready()
        s = dict(w.control, selected_mode=Mode.VOLTAGE, selection_confirmed=True,
                 selected_revision=31, confirmed_revision=31, drive_status=51)
        s["e4"] = dict(s["e4"], state=6, target=3, drive_status=51)
        w.e4.debug_revision = 31
        with patch.object(w, "send") as send:
            for status in (dict(s, armed=False), dict(s, drive_status=55), dict(s, confirmed_revision=32),
                           dict(s, e4=dict(s["e4"], wait=1))):
                w.on_event("status", status)
                send.assert_not_called()
            for phase in (9, 10, 11):
                w.e4.debug_revision = 31
                w.on_event("status", dict(s, e4=dict(s["e4"], state=phase)))
                w.on_event("status", s)  # late intermediate readback after RUN, END or a fault
                self.assertIsNone(w.e4.debug_revision)
                send.assert_not_called()

    def test_stop_during_enable(self):
        w, wire = self.debug_ready()
        send = w.send

        def interrupt(verb, *args):
            send(verb, *args)
            if verb == "command" and args[0] == Action.ENABLE:
                w.actions[Action.STOP].click()

        with patch.object(w, "send", side_effect=interrupt):
            self.authorize_debug()
            self.phase(0)
        self.assertFalse(w.e4.debug)
        self.assertEqual(wire.actions()[:2], [Action.SELECT, Action.CONFIRM])
        self.assertNotIn(Action.START, wire.actions())
        self.assertEqual(wire.actions()[-1], Action.STOP)

    def test_stop_after_fragment(self):
        w, wire = self.setup_ui(True)
        split = []

        def recv(limit):
            if not split and wire.requests[-1][0] == "diagnostics":
                split.append(len(wire.requests))
                wire.reply = wire.reply[:-1].ljust(6021) + b"\n"
                first, wire.reply = wire.reply[:1460], wire.reply[1460:]
                return first
            if split and len(wire.requests) == split[0]:
                # A normal job is already queued when STOP arrives during the second read.
                w.worker.submit("request", "diagnostics")
                w.worker.submit("command", Action.STOP, Mode.IDLE, 0, {})
            self.assertLessEqual(len(wire.reply), limit)
            return wire.reply

        with patch.object(wire, "recv", side_effect=recv):
            w.send("request", "diagnostics")
            until(lambda: split and len(wire.requests) >= split[0] + 2 and
                  any(r["action"] == Action.STOP for r in w.requests))
        n, = split
        self.assertEqual(wire.requests[n][0], "command")
        self.assertEqual(wire.actions(), [Action.STOP])
        row, = [r for r in w.requests if r["verb"] == "diagnostics" and r["rx_bytes"] == 6022]
        self.assertEqual(row["rx_reads"], 2)
        self.assertIsNone(row["error"])

    def test_short_heartbeat_evidence(self):
        w, _ = self.debug_ready()
        peaks = [dict(state=9, step=2, sample=123500, speed_um_s=-200)]
        w.latest["e4"] = dict(w.control["e4"], speed_peaks=peaks)
        beat = dict(w.control, heartbeat_reply=True, e4=dict(w.control["e4"]))
        beat["e4"].pop("speed_peaks", None)
        w.status_time = w.monitor.received = monotonic()
        w.update_status(beat)
        w.device.refresh()
        self.assertEqual(w.device.last_peaks, peaks)
        self.assertNotIn("speed_peaks", w.control["e4"])
        w.monitor.received = monotonic() - .36
        w.status_time = monotonic()
        w.update_status(beat)
        w.device.refresh()
        self.assertIsNone(w.device.last_peaks)
        self.assertFalse(w.e4.fresh_sample())
        self.assertTrue(w.fresh_status())

    def test_probe_history_and_failure(self):
        from scripts.motor_control_studio.diagnostic_values import alignment_text, first_cause, peak_rows
        from scripts.motor_control_studio.e4 import hint
        e = dict(state=7, flags=0, wait=0, align_frames=30050,
                 speed_peaks=[dict(state=7, step=3, speed_um_s=6500)])
        self.assertIn("保持", hint(dict(e4=e), {}, True, schema=9))
        self.assertIn("候选角校验", hint(dict(e4=e), {}, True, schema=10))
        self.assertIn("降流", next(peak_rows(e))[0])
        e.update(probe=None, angle_switched=1, align_frames=42000, hold_position_mm=3)
        self.assertIn("校验", next(peak_rows(e))[0])
        text = alignment_text(e, {}, history=True)
        self.assertIn("偏置 未知", text)
        self.assertNotIn("x_align", text)
        e.update(first_state=7, first_reason=18, first_detail=25, probe={"error": 5}, angle_switched=0)
        self.assertIn("微动响应不足", first_cause(e))
        self.assertIn("微动响应不足", alignment_text(e, {}, history=True))
        e.pop("probe")
        e.update(angle_switched=1)
        self.assertIn("x_align +3.0000", alignment_text(e, {}, history=True))

    def test_alignment_heartbeat_phase(self):
        w, wire = self.debug_ready()
        s = w.control
        e = dict(s["e4"], state=9, flags=s["e4"]["flags"] | 128, align_frames=parameters.alignment_timing(w.identity["firmware_commit"])["done"],
                 angle_switched=1, alignment_exit_ok=1)
        peaks = [dict(state=7, step=2, sample=123500, speed_um_s=25000)]
        measured = dict(e, hold_position_mm=2.797, drop_position_mm=2.795, speed_peaks=peaks,
                        probe=dict(seen=1, windows=[[12, -88, 123500, 7]], theta=1, bias=2, error=0))
        w.latest.update(e4=measured, qep_feedback_qualified=True)
        brief = {k: v for k, v in e.items() if not k.startswith(("hold_", "drop_"))}

        def show(state, *, expired=False, full=False):
            w.status_time = monotonic()
            w.monitor.received = w.status_time - (.36 if expired else 0)
            w.update_status(dict(s, heartbeat_reply=not full, e4=state))
            w.device.refresh()
            self.assertEqual(w.control["e4"], state)
            return w.device.alignment_evidence.text()

        self.assertIn("本轮可用", show(brief))
        self.assertIn("本次已验证", w.device.alignment_evidence.text())
        self.assertIn("P0 v7", w.device.alignment_evidence.text())
        self.assertIn("−α  未知", w.device.alignment_evidence.text())
        self.assertNotIn("x_align", w.device.alignment_evidence.text())
        stopping = show(dict(brief, state=10, alignment_exit_ok=0))
        self.assertIn("当前不可用", stopping)
        self.assertIn("正常退出 未确认", stopping)
        self.assertIn("+2.7970", stopping)
        self.assertEqual(w.device.last_peaks, peaks)
        self.assertNotIn("本轮可用", show(dict(brief, flags=0)))
        self.assertNotIn("已完成", show(dict(brief, angle_switched=0, align_frames=100)))
        self.assertIsNone(w.device.last_peaks)
        w.latest["e4"] = dict(measured, angle_switched=0, align_frames=e["align_frames"]-1000)
        self.assertNotIn("+2.7970", show(brief))
        self.assertIn("正常退出 成功", w.device.alignment_evidence.text())
        w.latest["e4"] = measured
        self.assertNotIn("+2.7970", show(brief, expired=True))
        self.assertNotIn("P0 v7", w.device.alignment_evidence.text())
        self.assertIsNone(w.device.last_peaks)
        self.assertIn("+3.1250", show(dict(measured, hold_position_mm=3.125), full=True))
        self.assertNotIn("+2.7970", w.device.alignment_evidence.text())
        session = w.identity["tcp_session"]
        w.disconnect_button.click()
        until(lambda: w.worker is None)
        w.connect_button.click()
        until(lambda: w.control and w.latest)
        self.assertNotEqual(session, w.identity["tcp_session"])
        self.assertNotIn("+2.7970", show(brief))
        self.assertIsNone(w.device.last_peaks)
        print("PASS alignment status 9->10, latch edge, expiry, full status and new session")

    def test_short_exit_warning(self):
        from scripts.motor_control_studio.e42_recording import Evidence
        w, _ = self.debug_ready()
        s = w.control
        w.nav[3].click()
        e = dict(s["e4"], state=8, target=1, drive_status=49, exit_sample=122500,
                 break_sample=123500, break_mask=2)
        peak = dict(state=10, step=1, sample=123500, speed_um_s=1600)
        measured = dict(e, speed_peaks=[peak])
        beat = dict(s, heartbeat_reply=True, drive_status=49, e4=e)

        def display(expected, sample, *, expired=False, sid=124000):
            w.latest.update(e4=sample, sample_id=sid, speed_mm_s=-4.25)
            w.status_time = monotonic()
            w.monitor.received = w.status_time - (.36 if expired else 0)
            w.update_shared()
            self.assertIn(expected, w.reason.text())
            self.assertIn(expected, w.position_page.message.text())
            if sid != 123500:
                self.assertNotIn("-4.25 mm/s", w.reason.text())

        generic = "绝对值超过 1 mm/s"
        with patch.object(w.experiments, "log") as log:
            w.status_time = monotonic()
            w.update_status(beat)
            display(generic, e)
            display(generic, measured, expired=True)
            display(generic, dict(measured, exit_sample=121000))
            display(generic, dict(measured, break_sample=123000))
            display(generic, dict(measured, speed_peaks=[dict(peak, sample=124000)]))
            display("实测速度 1.6 mm/s", measured)
            w.update_status(beat)
            display("实测速度 -4.25 mm/s", measured, sid=123500)
            self.assertEqual(sum("退出告警" in c.args[0] for c in log.call_args_list), 1)
            run = dict(e, state=9, target=7, drive_status=63)
            w.update_status(dict(s, drive_status=63, e4=run))
            w.update_shared()
            self.assertNotIn("退出告警", w.reason.text())
            self.assertNotIn("退出告警", w.position_page.message.text())
            second = dict(e, exit_sample=222500, break_sample=223500)
            signed = dict(second, speed_peaks=[dict(peak, sample=223500, speed_um_s=-1800)])
            w.latest.update(e4=signed, sample_id=224000)
            w.status_time = w.monitor.received = monotonic()
            w.update_status(dict(beat, e4=second))
            display("实测速度 -1.8 mm/s", signed, sid=224000)
            warnings = [c.args[0] for c in log.call_args_list if "退出告警" in c.args[0]]
            self.assertEqual(len(warnings), 2)
            self.assertIn("-1.8 mm/s", warnings[-1])
        history = Evidence(w.identity)
        for row in (s["e4"], measured, measured):
            history.mark_motion(dict(w.latest, sample_id=124000, e4=row))
        alerts = [m for m in history.report["markers"] if "退出告警" in m["label"]]
        self.assertEqual([m["sample_id"] for m in alerts], [123500])
        self.assertIn("1.6 mm/s", alerts[0]["label"])
        print("PASS signed exit speed, either order, exact frame, no duplicate, live/position/history")

    def test_exit_warning_and_pwm(self):
        w, wire = self.debug_ready()
        e, strip = w.e4, w.workspace.drive
        s = w.control
        w.latest.update(sample_id=123500, speed_mm_s=1.2, speed_ref_mm_s=-1.4, id_ref_a=.125, iq_ref_a=-.25)

        def publish(status):
            # Inject a fresh status/sample pair during this synchronous UI sequence.
            w.status_time = w.sample_time = w.monitor.received = monotonic()
            w.update_status(status)
            w.update_shared()

        with patch.object(w.experiments, "log") as log:
            for phase, target, bits in ((9, 7, 55), (8, 1, 57)):
                change = dict(s["e4"], state=phase, target=target, drive_status=bits)
                publish(dict(s, drive_status=bits, e4=change))
                self.assertNotIn("已使能", w.global_state.text())
                self.assertNotIn("已下使能", w.global_state.text())
                self.assertFalse(w.mode.isEnabled() or w.actions[Action.SERVO].isEnabled())
            self.assertIn("请求 0 · 回读 输出", strip.pwm.text())
            change.update(drive_status=49, exit_sample=120000, break_sample=123500, break_mask=14)
            for _ in range(3):
                publish(dict(s, drive_status=49, e4=change))
            self.assertTrue(w.mode.isEnabled())
            self.assertTrue(w.reason.property("alert"))
            for value in ("1.2 mm/s", "-1.4 mm/s", "id_ref 0.125 A", "iq_ref -0.25 A"):
                self.assertIn(value, w.reason.text())
            self.assertEqual(sum("退出告警" in c.args[0] for c in log.call_args_list), 1)
            self.assertFalse(wire.actions())
            self.assertIsNone(w.trend_file)
            page = w.position_page
            w.nav[3].click()
            w.e4.deck.buttons[Mode.POSITION].click()
            self.assertIn("退出告警", page.message.text())
            w.actions[Action.SERVO].click()
            self.assertTrue(e.pending)
            self.assertIn("退出告警", w.reason.text())
            with patch.object(w, "send") as send:
                e.confirm.click()
                self.assertEqual(send.call_args.args[1], Action.SERVO)
            refused = dict(s, decision=4, firmware_request_id=9, drive_status=49, e4=change)
            w.on_event("reply", (Action.SERVO, refused, Mode.POSITION, 0, {}))
            self.assertIn("退出告警", w.reason.text())
            page.error = "位置参数无效"
            for bits in (55, 63, 63):
                run = dict(change, state=9, target=7, drive_status=bits)
                publish(dict(s, selected_mode=Mode.POSITION, drive_status=bits, e4=run))
                self.assertEqual("退出告警" in w.reason.text(), bits == 55)
            self.assertEqual(page.message.text(), "位置参数无效")
            from scripts.motor_control_studio.e42_recording import Evidence
            history = Evidence(w.identity)
            for row in (s["e4"], change, run, run):
                history.mark_motion(dict(w.latest, e4=row))
            alerts = [m for m in history.report["markers"] if "退出告警" in m["label"]]
            self.assertEqual([m["sample_id"] for m in alerts], [123500])
            self.assertEqual(sum("退出告警" in c.args[0] for c in log.call_args_list), 1)
            for phase in (10, 9):
                halt = dict(run, state=phase, flags=run["flags"] | (1 << 19), exit_sample=123000)
                publish(dict(s, drive_status=63, e4=halt))
                self.assertIn("退出告警", w.reason.text())
                self.assertIn("退出告警", page.message.text())
            change.update(state=11, first_reason=14, first_sample=123500)
            publish(dict(s, e4=change))
            self.assertNotIn("退出告警", w.reason.text())
            self.assertIn("超限", w.reason.text())
            self.assertIn("超限", page.message.text())

    def test_position_start_hold(self):
        w, wire = self.setup_ui(True)
        wire.phase, wire.charge, wire.contact = 8, True, True
        self.phase(8)
        w.e4.gate.open(False)
        w.an706_panel.applied = AppliedConfig(23, 1, (0,)*5, wire.qep_epoch, 2, 3)
        t = w.workspace.tuning
        t.filter.setCurrentText("控制给定")
        left, update = w.refs["position_mm"], w.actions[Action.SETPOINT]

        def enter(spin, text):
            until(lambda: spin.isEnabled() and spin.isVisible())
            spin.setFocus()
            spin.selectAll()
            QTest.keyClicks(spin, text)
            self.assertEqual(spin.cleanText(), text)
            w.refresh_controls()

        def check_hold():
            self.assertEqual(w.draft_values(Mode.POSITION)["position_mm"], hold)
            self.assertEqual(w.edits.baseline["position_mm"], hold)
            for spin in (left, t.editors["position_ref_mm"]):
                self.assertAlmostEqual(float(spin.cleanText()), hold, places=5)
            self.assertFalse(update.isEnabled())
            self.assertIn("保持", w.stage.text())
            self.assertIn("±110", w.stage.text())
            w.send_action(Action.SETPOINT)
            self.assertIsNone(w.e4.busy)
            self.assertEqual(wire.actions(), before)

        for hold in (111., -111., 110.000001, -119.999, 110., -110., .25, .123456789012345):
            wire.position, wire.pos_ready = hold, False
            w.e4.deck.buttons[Mode.POSITION].click()
            self.action(Action.SERVO)
            self.phase(9)
            until(lambda: not w.edits.awaiting_hold and w.edits.baseline["position_mm"] == hold)
            self.assertFalse(update.isEnabled())
            self.assertFalse(left.isEnabled())
            before = wire.actions()
            wire.pos_ready = True
            until(left.isEnabled)
            enter(w.refs["id_a"], ".02")
            target = hold
            if abs(hold) > 110:
                check_hold()
                w.workspace.restore(w.workspace.snapshot())
                until(lambda: w.fresh_status() and w.e4.fresh_sample())
                check_hold()
                for editor in (left, t.editors["position_ref_mm"]):
                    enter(editor, "1")
                    until(update.isEnabled)
                    QTest.keyClick(editor, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
                    w.refresh_controls()
                    check_hold()
                enter(t.editors["position_ref_mm"], "121")
                self.assertFalse(update.isEnabled())
                w.refs["id_a"].setFocus()
                t.rebuild()
                self.assertEqual(t.editors["position_ref_mm"].cleanText(), "121")
                self.assertFalse(update.isEnabled())
                t.editors["position_ref_mm"].undo.trigger()
                check_hold()
                for editor in (left, t.editors["position_ref_mm"]):
                    enter(editor, "0")
                    until(update.isEnabled)
                    editor.undo.trigger()
                    w.refresh_controls()
                    check_hold()
                target = 110 if hold > 0 else -110
                enter(t.editors["position_ref_mm"] if hold > 0 else left, str(target))
            self.assertEqual(wire.actions(), before)
            self.action(Action.SETPOINT)
            args = next(a for v, a, _ in reversed(wire.requests) if v == "command")
            self.assertEqual((float(args[3]), float(args[5])), (target, .02))
            until(lambda: w.latest["adopted_position_mm"] == target and w.latest["adopted_id_a"] == .02)
            print("Position hold, requested x_ref and id_ref", hold, target, args[5], flush=True)
            self.action(Action.PAUSE)
            self.phase(10)
            wire.phase, wire.step = 8, 0
            self.phase(8)
            self.assertEqual(left.value(), 0)

    def test_position_rejected_update(self):
        from scripts.motor_control_studio.selection import Phase
        w, wire = self.setup_ui(True)
        wire.phase, wire.charge, wire.contact = 8, True, True
        self.phase(8)
        w.e4.gate.open(False)
        w.an706_panel.applied = AppliedConfig(23, 1, (0,)*5, wire.qep_epoch, 2, 3)
        tuning = w.workspace.tuning
        tuning.filter.setCurrentText("控制给定")
        w.e4.deck.buttons[Mode.POSITION].click()
        self.action(Action.SERVO)
        self.phase(9)
        wire.pos_ready = True
        wire.position_revisions = iter(range(45, 55))
        x, current = w.refs["position_mm"], w.refs["id_a"]
        update = w.actions[Action.SETPOINT]
        until(update.isEnabled)

        def enter(spin, text):
            self.assertTrue(spin.isEnabled() and spin.isVisible())
            spin.setFocus()
            spin.selectAll()
            QTest.keyClicks(spin, text)
            self.assertEqual(spin.cleanText(), text)

        def submit(revision, target, amps):
            self.action(Action.SETPOINT)
            args = next(a for v, a, _ in reversed(wire.requests) if v == "command")
            self.assertEqual(w.edits.revision, revision)
            self.assertEqual((float(args[3]), float(args[5])), (target, amps))
            print("Qt SETPOINT", revision, "position_mm", args[3], "id_a", args[5], flush=True)

        def check(target, amps):
            self.assertEqual((x.value(), current.value()), (target, amps))
            self.assertEqual((tuning.editors["position_ref_mm"].value(), tuning.editors["id_ref_a"].value()),
                             (target, amps))

        def baseline():
            return w.edits.baseline["position_mm"], w.edits.baseline["id_a"]

        # NOT_READY is the command reply itself. There is no new revision or
        # later host rejection sample, and the last adopted pair stays at 45.
        enter(current, ".125")
        submit(45, 0, .125)
        until(lambda: w.latest["adopted_revision"] == 45 and "已采用" in w.stage.text())
        enter(x, "1")
        enter(tuning.editors["id_ref_a"], ".375")
        wire.reject_setpoint = True
        submit(None, 1, .375)
        self.assertEqual(wire.run, 45)
        self.assertIn("未采用", w.stage.text())
        self.assertIn("操作条件未满足", w.stage.text())
        check(0, .125)
        self.assertIn("x_ref +1 mm", w.stage.text())
        self.assertIn("id_ref +0.375 Apeak", w.stage.text())
        self.assertEqual(baseline(), (0, .125))

        # A direct rejection can also arrive after the operator resumes typing.
        enter(x, "1")
        enter(current, "0.25")
        before = wire.actions()
        QTest.mouseClick(update, Qt.MouseButton.LeftButton)
        self.assertEqual(w.edits.phase, Phase.SENDING)
        enter(current, "0.25")
        until(lambda: w.edits.phase == Phase.REJECTED)
        QTest.keyClicks(current, "5")
        check(0, .255)
        self.assertEqual(wire.actions(), before + [Action.SETPOINT])
        current.undo.trigger()
        before = wire.actions()
        wire.reject_setpoint = wire.pos_ready = False
        until(lambda: not w.latest["host_ready"] and not update.isEnabled())
        wire.pos_ready = True
        until(update.isEnabled)
        self.assertEqual(w.latest["host_receipt_revision"], 0)
        check(0, .125)
        enter(current, ".2")
        current.undo.trigger()
        check(0, .125)
        self.assertEqual(wire.actions(), before)
        enter(current, "-.25")
        submit(46, 0, -.25)
        until(lambda: w.latest["adopted_revision"] == 46 and "已采用" in w.stage.text())
        self.assertEqual(wire.actions(), before + [Action.SETPOINT])

        enter(current, ".125")
        submit(47, 0, .125)
        until(lambda: w.latest["adopted_revision"] == 47 and "已采用" in w.stage.text())
        # Hold the sampled P0 at 47 while the command reply accepts 48.
        wire.position_sample = {key: w.latest[key] for key in
                                ("adopted_revision", "adopted_position_mm", "adopted_id_a")}
        enter(x, "1")
        enter(tuning.editors["id_ref_a"], ".375")
        submit(48, 1, .375)
        self.assertEqual(baseline(), (0, .125))
        self.assertIn("等待采样", w.stage.text())
        before = wire.actions()
        # A late rejection should restore only the untouched position.
        enter(current, ".2")
        wire.pos_ready = False
        wire.position_sample.update(host_receipt_revision=48, host_status=3)
        until(lambda: "未采用" in w.stage.text() and not update.isEnabled())
        self.assertIn("x_ref +1 mm", w.stage.text())
        self.assertIn("id_ref +0.375 Apeak", w.stage.text())
        check(0, .2)
        wire.pos_ready = True
        until(update.isEnabled)
        check(0, .2)
        enter(tuning.editors["position_ref_mm"], "2")
        enter(current, ".2")
        tick = w.latest["tick"]
        until(lambda: w.latest["tick"] > tick)
        check(2, .2)
        tuning.editors["position_ref_mm"].undo.trigger()
        current.undo.trigger()
        check(0, .125)
        self.assertEqual(wire.actions(), before)

        # Retype the same numeric prefix after submission. On the left start
        # before the worker's reply reaches Qt, on the right after acceptance.
        mirror = tuning.editors["id_ref_a"]
        for revision, editor, text in ((49, current, "0.25"), (50, mirror, "0.25"),
                                       (51, current, "-"), (52, mirror, None)):
            enter(x, "1")
            enter(current, "0.25")
            until(update.isEnabled)
            before = wire.actions()
            QTest.mouseClick(update, Qt.MouseButton.LeftButton)
            if revision != 49:
                until(lambda: w.edits.revision == revision)
            if text:
                enter(editor, text)
            else:
                editor.setFocus()
                editor.selectAll()
            line = editor.lineEdit()
            cursor, selected = line.cursorPosition(), line.selectedText()
            until(lambda: w.edits.revision == revision)
            self.assertEqual(w.edits.attempt, dict(position_mm=1, id_a=.25))
            wire.position_sample.update(host_receipt_revision=revision, host_status=3)
            until(lambda: w.edits.phase == Phase.REJECTED)
            print("Rejected", revision, editor.cleanText(), line.cursorPosition(), w.stage.text(), flush=True)
            self.assertEqual((line.cursorPosition(), line.selectedText()), (cursor, selected))
            self.assertTrue(editor.hasFocus())
            self.assertEqual(x.value(), 0)
            self.assertEqual(baseline(), (0, .125))
            if text == "0.25":
                self.assertEqual(editor.cleanText(), text)
                QTest.keyClicks(editor, "5")
                check(0, .255)
            elif text:
                self.assertEqual(editor.cleanText(), "-")
                self.assertIn("id_a", w.edits.invalid)
            else:
                self.assertTrue(selected)
                self.assertEqual(current.draft_value(), .125)
                x.setFocus()
                check(0, .125)
            self.assertEqual(wire.actions(), before + [Action.SETPOINT])
            current.undo.trigger()
            check(0, .125)

        before = wire.actions()
        enter(current, "-.25")
        submit(53, 0, -.25)
        wire.position_sample.clear()
        until(lambda: baseline() == (0, -.25) and "已采用" in w.stage.text())
        wire.position_sample = {key: w.latest[key] for key in
                                ("adopted_revision", "adopted_position_mm", "adopted_id_a")}
        enter(tuning.editors["position_ref_mm"], "1")
        submit(54, 1, -.25)
        self.assertEqual(baseline(), (0, -.25))
        wire.position_sample.clear()
        until(lambda: baseline() == (1, -.25) and "已采用" in w.stage.text())
        enter(x, "3")
        x.undo.trigger()
        check(1, -.25)
        self.assertEqual(wire.actions(), before + [Action.SETPOINT, Action.SETPOINT])

    def test_hold_and_exit(self):
        w, wire = self.setup_ui(True)
        w.trend_window.setCurrentIndex(w.trend_window.findData(10))
        w.library.category.setCurrentIndex(2)
        w.library.name.setText("E4 离线操作")
        wire.phase = 3
        self.phase(3)
        # The mock enters directly at PRECHARGE, after a fully qualified feedback round.
        w.e4.gate.open(False)
        w.an706_panel.applied = AppliedConfig(23, 1, (0,)*5, wire.qep_epoch, 2, 3)
        self.assertTrue(w.an706_panel.applied.matches(w.latest), w.latest)
        w.refresh_controls()
        w.start_trend_button.click()
        until(lambda: w.trend_file is not None)
        path = w.trend_file.path
        w.e4.deck.buttons[Mode.ALIGNMENT].click()
        for action in (Action.ARM, Action.RELAY, Action.CONTACT, Action.SERVO):
            self.action(action)
        self.phase(7)
        wire.select(Mode.IDLE, 0)
        wire.phase = 8
        self.phase(8)
        w.charts.choose((13, 0))
        t = w.workspace.tuning
        t.filter.setCurrentText("控制与联锁")
        # Rebuilding the table can outlive a status refresh on the offscreen backend.
        until(lambda: w.fresh_status() and t.table.item(t.rows["e4.relay"], 1).text() == "1 / 1")
        self.assertIn("继电器保持，无位置保持", w.reason.text())
        self.assertFalse(w.an706_panel.zero.isEnabled())
        self.assertFalse(w.actions[Action.RELAY].isEnabled())
        w.mode.setCurrentIndex(w.mode.findData(Mode.SPEED))
        w.refs["speed_mm_s"].setValue(5)
        self.capture("ready")
        self.action(Action.SERVO)
        self.phase(9)
        self.capture("run")
        self.action(Action.PAUSE)
        self.phase(10)
        n = len(wire.requests)
        wire.select(Mode.IDLE, 0)
        wire.phase, wire.step = 8, 0
        self.phase(8)
        until(lambda: sum(v == "drive-heartbeat" for v, _, _ in wire.requests[n:]) >= 4)
        self.capture("pause")
        self.assertEqual(w.refs["speed_mm_s"].value(), 0)
        self.assertFalse(w.actions[Action.START].isEnabled())
        w.mode.setCurrentIndex(w.mode.findData(Mode.POSITION))
        self.assertFalse(w.refs["position_mm"].isEnabled())
        self.action(Action.SERVO)
        self.phase(9)
        self.assertFalse(w.actions[Action.SETPOINT].isEnabled())
        wire.pos_ready = True
        until(w.actions[Action.SETPOINT].isEnabled)
        w.refs["position_mm"].setValue(-1)
        self.action(Action.SETPOINT)
        self.action(Action.END)
        self.phase(10)
        n = len(wire.requests)
        until(lambda: any(v == "drive-heartbeat" for v, _, _ in wire.requests[n:]))
        self.capture("ending")
        errors = []
        w.worker.event.connect(lambda topic, data: errors.append(data) if topic == "error" else None)
        wire.phase, wire.step = 0, 0
        self.phase(0)
        until(lambda: w.an706_panel.stop_check and w.an706_panel.stop_check.closed)
        self.assertEqual(w.an706_panel.stop_check.result, "passed")
        self.assertTrue(w.worker)
        self.assertIn("控制器已退出", w.notice.text())
        self.assertEqual(errors, [])
        self.assertTrue(any(req["error"] == "RequestError NOT_ARMED" for req in w.requests))
        n = len(wire.requests)
        until(lambda: any(v == "status" for v, *_ in wire.requests[n:]))
        self.assertFalse(any(v == "drive-heartbeat" for v, *_ in wire.requests[n:]))
        until(lambda: w.trend_file.count >= 10)
        w.stop_trend_button.click()
        until(lambda: not w.library.jobs.pending)
        rows = csv_rows(path)
        states = {row["e4_state"] for row in rows}
        self.assertTrue({"8", "9", "10", "0"} <= states, states)
        self.assertTrue(any(row["e4_drop_delta_um"] == "5" for row in rows))
        self.assertTrue(all(not row["e4_drop_delta_um"] for row in rows if row["e4_angle_switched"] == "0"))
        record = json.loads((path.parent / "experiment.json").read_bytes())
        from scripts.motor_control_studio.e42_recording import summary
        detail = "\n".join(summary(record))
        self.assertFalse(record["e42"]["phase_windows"])
        self.assertIn("END 逻辑核对 · 核对通过", detail)
        self.assertNotIn("CH5 更新", detail)
        self.assertFalse(any(item["kind"] == "diagnostic_error" for item in record["e42"]["events"]))
        self.assertIn("触点确认 · 受理", detail)
        self.assertIn("人工判断预充完成 · 单击请求继电器吸合", detail)
        self.assertIn("请求继电器吸合 · 受理", detail)
        self.assertNotIn("电容侧", detail)
        self.assertEqual(wire.actions().count(Action.RELAY), 1)
        self.assertEqual(wire.actions()[-1], Action.END)
        self.assertEqual(read_page(path, PageStart())[0][-1][1]["e4"]["state"], 0)
        self.assertTrue(any("STOPPING" in row for row in w.experiments.index[str(path)]["events"]))
        with (self.root / "commands.csv").open("x", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(("host_ms", "id", "simulated_phase", "command", "heartbeat_delta_ms"))
            prev, deltas = None, []
            for t, seq, phase, action in wire.timings:
                delta = ""
                if action == "drive-heartbeat":
                    if prev is not None:
                        delta = round(1000*(t-prev), 3)
                        deltas.append(delta)
                    prev = t
                writer.writerow((round(1000*(t-wire.timings[0][0]), 3), seq, phase, action, delta))
        print("Heartbeat intervals ms", len(deltas), min(deltas), max(deltas), flush=True)
        print("Export", path, flush=True)
        print("Commands", [a.name for a in wire.actions()], flush=True)
        print("Capture", len(rows), "states", sorted(states), flush=True)

    def test_fault_and_stop_preemption(self):
        w, wire = self.setup_ui(True)
        w.library.name.setText("E4 首故障与 STOP")
        w.start_trend_button.click()
        until(lambda: w.trend_file is not None)
        path = w.trend_file.path
        wire.phase, wire.fault = 11, 14
        self.phase(11)
        self.assertIn("实测速度超限", w.reason.text())
        self.assertIn("速度 / 阈值 -30 /", w.reason.text())
        w.actions[Action.ACK_FAULT].click()
        self.assertTrue(w.e4.pending)
        self.action(Action.STOP)
        self.assertEqual(wire.actions(), [Action.STOP])
        self.assertIsNone(w.e4.pending)
        until(lambda: w.an706_panel.operation is None)
        w.stop_trend_button.click()
        until(lambda: not w.library.jobs.pending)
        self.assertEqual(csv_rows(path)[-1]["e4_first_reason"], "14")
        self.assertTrue(any("首故障 #117000" in row for row in w.experiments.index[str(path)]["events"]))
        print("Fault export", path, flush=True)
        w.disconnect_button.click()
        until(lambda: w.worker is None)
        n = len(wire.actions())
        w.connect_button.click()
        until(lambda: w.control and w.latest)
        self.assertEqual(len(wire.actions()), n)
        self.assertFalse(w.control["armed"])
        self.assertEqual(w.control["e4"]["first_reason"], 14)
        self.action(Action.ACK_FAULT)
        self.phase(0)
        self.assertEqual(wire.actions()[n:], [Action.ACK_FAULT])


if __name__ == "__main__":
    unittest.main(verbosity=2)
