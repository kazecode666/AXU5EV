"""Unified E4, real Qt controls and both C endpoints. In-process PL stimuli, localhost only."""
import json
import os
import subprocess
from pathlib import Path
from time import monotonic
import unittest
from unittest.mock import patch
import uuid

from test_motor_control_studio import (Action, QApplication, QFontDatabase, QSettings, ROOT,
                                       Studio, csv_rows, style, until, native_compiler, Loopback, build_fixture)
from scripts.motor_control_client import Mode
from scripts.motor_control_studio.parameters import ALIGNMENT_FIRMWARE, config_for
from PySide6.QtCore import QEvent, QPoint, QRect, Qt
from PySide6.QtGui import QPainter, QPixmap, QColor, QPen, QFont


def capture(w, path, caption, *targets, stage="E4-2"):
    """Render a labelled test capture. Keep the unannotated grab alongside it locally."""
    w.update_shared()
    QApplication.processEvents()
    view = w.grab()
    w.test_images[path.with_suffix(".original.png")] = view
    out = QPixmap(view.width(), view.height()+52)
    out.fill(QColor("#102f45"))
    painter = QPainter(out)
    try:
        painter.drawPixmap(0, 52, view)
        painter.setFont(QFont("Microsoft YaHei", 12))
        painter.setPen(Qt.GlobalColor.white)
        painter.drawText(20, 34, f"{stage}   |   离线 Qt · 双核 C 回环 · 模拟 PL · 无实板     " + caption)
        for i, target in enumerate(targets, 1):
            assert target.isVisible(), target.objectName()
            pos = target.mapTo(w, QPoint(0, 0)) + QPoint(0, 52)
            box = QRect(pos, target.size()).adjusted(-2, -2, 2, 2)
            painter.setPen(QPen(QColor("#e65a17"), 3))
            painter.drawRoundedRect(box, 4, 4)
            dot = QRect(max(box.left()-10, 0), box.top()-12, 22, 22)
            painter.fillRect(dot, QColor("#a33107"))
            painter.setPen(Qt.GlobalColor.white)
            painter.drawText(dot, Qt.AlignmentFlag.AlignCenter, str(i))
    finally:
        painter.end()
    w.test_images[path] = out


class HalfCountStudio(Studio):
    """Inject synthetic CH5 measurements at the Qt boundary only.

    The C fixture's zero is 2048 with a permanently valid enabled lane. Leave
    all C commands, receipts, masks, versions, biases, clocks and phases intact.
    """
    alternating = 0
    recover = False

    def on_event(self, topic, data):
        if topic == "sample" and data["cal_samples"] == 1024:
            lane = data["adc_lanes"][4]
            if data["active_enable"] & 16:
                raw = 101 if self.recover else 100
                if self.recover:
                    data = dict(data, vdc_v=25600 / 2**24)
                    if data.get("foc_vdc_valid"):
                        data["foc_vdc_v"] = data["vdc_v"]
                else:
                    data = dict(data, vdc_v=None, foc_vdc_valid=False, foc_vdc_v=None,
                                e4=dict(data["e4"], sample_bus_valid=False),
                                valid_mask=data["valid_mask"] & ~16,
                                adc_quality=data["adc_quality"] & ~16)
            else:
                self.alternating ^= 1
                raw = lane["raw"] - 2048 + 100 + self.alternating
            data = dict(data, adc_lanes=[*data["adc_lanes"][:4], dict(lane, raw=raw)])
        if topic in ("sample", "status") and not self.recover:
            data = dict(data, e4=dict(data["e4"], flags=data["e4"]["flags"] & ~8))
        super().on_event(topic, data)


class Flow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        if Path("C:/Windows/Fonts/msyh.ttc").is_file():
            QFontDatabase.addApplicationFont("C:/Windows/Fonts/msyh.ttc")
        style(cls.app)

    def fractional_cycles(self, w, base, traffic, confirm, samples):
        """Apply twice without recalibrating. Revoke while invalid, then after recovery."""
        a, e = w.an706_panel, w.e4
        form, original = a.bus, a.applied
        phases = w.latest["adc_lanes"][:4]
        boots = w.identity["boot"], w.identity["net_boot"]

        def check_config(mask, version):
            point = w.latest
            lane = point["adc_lanes"][4]
            self.assertEqual((point["boot"], point["net_boot"]), boots)
            self.assertEqual(point["qep_feedback_epoch"], original.epoch)
            self.assertEqual(point["active_enable"], mask)
            self.assertEqual(point["e4"]["bus_pending"], 0)
            self.assertEqual(point["e4"]["bus_version"], version)
            self.assertEqual((lane["active_version"], lane["sample_version"]), (version, version))
            self.assertEqual(lane["bias_q16"], 6586368 if mask & 16 else 0)
            self.assertEqual(point["adc_lanes"][:4], phases)
            self.assertEqual(point["cal_samples"], 1024)
            self.assertTrue(e.calibrated(w.fresh_status(), e.fresh_sample()), form.result.text())
            self.assertEqual(a.applied.cal_version, original.cal_version)
            self.assertEqual(a.applied.biases[:4], original.biases[:4])
            self.assertEqual(a.applied.mask, mask)
            self.assertEqual(a.applied.bus_version, version)
            self.assertFalse(a.operation or form.draft or form.apply.isEnabled())
            self.assertEqual(form.revoke.isEnabled(), bool(mask & 16))
            self.assertTrue(w.stop_trend_button.isEnabled() and w.actions[Action.STOP].isEnabled())
            self.assertFalse(point["foc_vdc_valid"] or w.actions[Action.PREPARE].isEnabled())

        for version, recover in ((3, False), (5, True)):
            w.recover = False
            if recover:
                form.reviewed.setChecked(True)
                form.compute.click()
                self.assertIsNotNone(form.draft, form.result.text())
            confirm(form.apply)
            until(lambda: w.latest["active_enable"] == base + 16 and not w.latest["e4"]["bus_pending"])
            start, first_tick = monotonic(), w.latest["tick"]
            w.go_task(1)
            # Exceed both the Studio deadline and 3 s on the simulated PL clock.
            until(lambda: monotonic() - start > 3.1 and w.latest["tick"] - first_tick > 3 * 50_000_000, 10)
            samples(2)
            check_config(base + 16, version)
            self.assertEqual(w.latest["adc_lanes"][4]["raw"], 100)
            self.assertIsNone(w.latest["vdc_v"])
            self.assertFalse(w.latest["valid_mask"] & 16)
            for label in (form.readback, form.result):
                self.assertIn("配置已回读 · 当前电压无效", label.text())
            print("CH5 synthetic raw 100", base + 16, version, round(monotonic() - start, 3),
                  "s", form.result.text(), form.readback.text(), flush=True)
            if recover:
                w.recover = True
                samples()
                check_config(base + 16, version)
                self.assertEqual(w.latest["adc_lanes"][4]["raw"], 101)
                self.assertTrue(w.latest["valid_mask"] & 16)
                self.assertEqual(w.latest["vdc_v"], (101 - 100.5) * 51200 / 2**24)
                self.assertIn("已标定", form.readback.text())
                self.assertIn("已应用", form.result.text())
            confirm(form.revoke)
            until(lambda: not a.operation and w.latest["active_enable"] == base)
            w.go_task(1)
            samples(2)
            check_config(base, version + 1)
            self.assertIsNone(w.latest["vdc_v"])
            self.assertFalse(w.latest["valid_mask"] & 16)
            self.assertIn("未标定", form.readback.text())
            print("CH5 revoke", "after 101" if recover else "direct", base, version + 1, flush=True)
        self.assertEqual(sum(x["verb"] == "an706-bus" for x in traffic), 4)
        for verb in ("an706-config", "an706-zero"):
            self.assertEqual(sum(x["verb"] == verb for x in traffic), 1)
        w.actions[Action.STOP].click()
        until(lambda: a.stop_check and a.stop_check.result == "passed")
        path = w.trend_file.path
        w.stop_trend_button.click()
        until(lambda: not w.library.jobs.pending)
        report = json.loads((path.parent/"experiment.json").read_bytes())["e42"]
        slots = [s for s in report["phase_windows"] if s["bus_version"]]
        self.assertEqual([s["bus_version"] for s in slots], [3, 4, 5, 6])
        self.assertEqual([s["mask"] for s in slots], [base + 16, base] * 2)
        self.assertTrue(all(s["ch5_converted"] is False and s["vdc_v"] is None for s in slots))
        receipts = [x for x in report["events"] if x["kind"] == "receipt" and x["operation"] == "an706-bus"]
        requests = [x for x in report["events"] if x["kind"] == "ch5_request"]
        self.assertEqual([x["id"] for x in requests], [x["id"] for x in receipts])
        self.assertEqual(len(receipts), len(slots))
        for ack, slot in zip(receipts, slots):
            self.assertEqual((ack["boot"], ack["net_boot"]), boots)
            self.assertEqual((ack["mask"], ack["version"]), (slot["mask"], slot["bus_version"]))
            self.assertGreaterEqual(slot["first_tick"] - ack["receipt_tick"], 10000)
            self.assertEqual(slot["cal_samples"], 1024)
            self.assertEqual(slot["active_lanes"][:4], phases)
        for index in (0, 1, 3):
            self.assertIsNone(slots[index]["first_conversion"])
        conversion = slots[2]["first_conversion"]
        self.assertGreater(conversion["tick"], slots[2]["first_tick"])
        self.assertEqual((conversion["raw"], conversion["vdc_v"]), (101, 0.00152587890625))
        rows = csv_rows(path)
        valid = [row for row in rows if row["e4_ch5_converted_valid"] == "True"]
        self.assertTrue(valid and all(row["e4_bus_version"] == "5" for row in valid))
        self.assertEqual(int(valid[0]["sample_id"]), conversion["sample_id"])
        self.assertEqual(int(valid[0]["pl_tick [50 MHz ticks]"]), conversion["tick"])
        for version in ("3", "5"):
            invalid = [r for r in rows if r["e4_bus_version"] == version and r["adc_ch5_raw [count]"] == "100"]
            ticks = [int(r["pl_tick [50 MHz ticks]"]) for r in invalid]
            self.assertGreater(ticks[-1] - ticks[0], 3 * 50_000_000)
            self.assertTrue(all(r["e4_ch5_converted_valid"] == "False" and r["vdc_v [V]"] == "" and
                                r["e4_ch5_foc_valid"] == "False" for r in invalid))

    def test_stop_before_lamp(self):
        self.run_unified(stop_before_lamp=True)

    def test_two_recordings(self):
        self.run_unified(stop_before_lamp=False)

    def test_direct_high(self):
        self.run_unified(stop_before_lamp=False, direct=True)

    def test_trend_only_restart(self):
        self.run_unified(stop_before_lamp=False, restart=True)

    def test_independent_bus(self):
        self.run_unified(False, bus=True)

    def test_ch5_relay_only(self):
        self.run_unified(False, direct=True, relay="nominal")

    def test_ch5_measured_gain(self):
        self.run_unified(False, direct=True, relay="measured")

    def test_ch5_lower_gain_and_wrong_readback(self):
        self.run_unified(False, direct=True, relay="wrong_readback")

    def test_bus_with_ch4(self):
        self.run_unified(False, bus=True, ch4=True)

    def test_fractional_zero(self):
        self.run_unified(False, bus=True, fractional=True)

    def test_fractional_zero_with_ch4(self):
        self.run_unified(False, bus=True, fractional=True, ch4=True)

    def test_end_with_c(self):
        self.run_unified(False, bus=True, normal_end=True)

    @unittest.skipUnless(os.environ.get("E4_TEST_PENDING"), "Requires the local, accepted P3 proposal")
    def test_app17_delivery(self):
        for case in ("correct", "reference", "trend", "wrong"):
            self.run_unified(False, bus=True, normal_end=True, power=True, delivery=case)

    @unittest.skipUnless(os.environ.get("E4_TEST_PENDING"), "Requires the local, accepted P3 proposal")
    def test_unrecorded_bus(self):
        self.run_unified(False, bus=True, normal_end=True, power=True, delivery="unrecorded")

    @unittest.skipUnless(os.environ.get("E4_TEST_PENDING"), "Requires the local, accepted P3 proposal")
    def test_ch5_sources(self):
        for delivery in ("unrecorded", "recorded"):
            for source in ("both", "bad_pending", "bad_latest", "pending", "mismatch"):
                with self.subTest(delivery=delivery, source=source):
                    self.run_unified(False, bus=True, normal_end=True, power=True, delivery=delivery, source=source)

    @staticmethod
    def prepare_sources(w, pending, source):
        from test_ch5 import PAIRS, sample
        from scripts.motor_control_studio.ch5 import fit
        from scripts.motor_control_studio.ch5_window import stats
        from scripts.motor_control_studio.ch5_store import save_calibration

        if source == "pending":
            return
        windows = [dict(stats([sample(i*10+j, n+int(j == 3)) for j in range(4)], w.identity,
                              record="模拟-01", supply="模拟"), voltage_v=PAIRS[i][0], chain="")
                   for i, n in enumerate((4196, 12388, 15460))]
        result = fit(PAIRS, False, reviewed=True, windows=windows)
        path = save_calibration(w.library.root, result, w.identity, "")
        if source == "bad_pending":
            pending.write_bytes(b"{")
        elif source == "bad_latest":
            path.with_name("99999999_235959_000000.json").write_bytes(b"{")
        elif source == "mismatch":
            for file, field in ((path, "adc_range"), (pending, "chain")):
                data = json.loads(file.read_bytes())
                data["profile"][field] = "另一套"
                file.write_text(json.dumps(data), encoding="utf8")

    @unittest.skipUnless(os.environ.get("E4_TEST_PENDING"), "Requires the local, accepted P3 proposal")
    def test_servo(self):
        self.run_unified(False, bus=True, normal_end=True, power=True, delivery="servo")

    @unittest.skipUnless(os.environ.get("E4_TEST_PENDING"), "Requires the local, accepted P3 proposal")
    def test_continuous_motion(self):
        self.run_unified(False, bus=True, normal_end=True, power=True, delivery="motion")

    @unittest.skipUnless(os.environ.get("E4_TEST_PENDING"), "Requires the local, accepted P3 proposal")
    def test_five_modes(self):
        self.run_unified(False, bus=True, normal_end=True, power=True, delivery="modes")

    @unittest.skipUnless(os.environ.get("E4_TEST_PENDING"), "Requires the local, accepted P3 proposal")
    def test_voltage_fault_trace(self):
        self.run_unified(False, bus=True, normal_end=True, power=True, delivery="fault")

    def test_power_current_sum(self):
        self.run_unified(False, bus=True, normal_end=True, power=True)

    def test_board_only_restart(self):
        self.run_unified(False, repower=True)

    def check_feedback_record(self, report, rows, direct, number):
        events = report["events"]
        labels = {"healthy_after_reset": "双高", "direct_high": "直接双高", "reopen_high": "重开双高"}
        expected = ["direct_high" if direct else "healthy_after_reset"]
        if number == 2:
            expected = ["reopen_high", "direct_high"] if direct else ["reopen_high"]
            self.assertEqual(report["baseline"]["flags"], 0 if direct else 4608)
        kinds = [x["kind"] for x in events]
        self.assertEqual([kind for kind in kinds if kind in labels], expected)
        notes = [x["text"] for x in events if x["kind"] == "operator_note"]
        self.assertEqual(["连续供电" in note for note in notes], [k == "reopen_high" for k in expected])
        self.assertEqual(report["fault_i_observation"], notes[-1])
        marks = [mark for row in rows for mark in row["e4_events"].split(" · ")]
        self.assertEqual([m for m in marks if "双高" in m], [labels[k] for k in expected])
        reset_count = expected.count("healthy_after_reset")
        self.assertEqual(kinds.count("pl_reset_ack"), reset_count)
        self.assertEqual(marks.count("PL复位"), reset_count)
        receipts = [x for x in events if x["kind"] == "receipt"]
        operations = ["qep-feedback"] + ["CAUSE_CLEARED"] * reset_count + ["LAMP", "an706-config", "an706-zero"]
        if direct and number == 2:
            operations.extend(("ACK_FAULT", "qep-feedback", "LAMP"))
        self.assertEqual([x["operation"] for x in receipts], operations + ["STOP"])
        self.assertTrue(all(not x["error"] and not x["decision"] and not x["armed"] for x in receipts))
        if not direct:
            return
        self.assertTrue(all(int(row["e4_target"]) == 0 and not int(row["e4_drive_status"]) & 0x5f
                            and not int(row["e4_flags"]) & (256 | 512 | 4096)
                            and row["e4_state"] in ("0", "1", "2", "11") for row in rows))
        self.assertEqual({row["measurement_fault"] for row in rows}, {"0", "8"})
        if number == 1:
            self.assertIsNone(report["first_fault"])
            return
        fault = report["first_fault"]
        self.assertEqual((fault["first_reason"], fault["first_fault"], fault["first_speed_um_s"]), (14, 8, -30000))
        self.assertTrue(any(row["e4_first_sample"] == str(fault["first_sample"]) and
                            row["e4_first_reason"] == "14" and row["e4_first_speed_um_s"] == "-30000"
                            for row in rows))
        self.assertLess(kinds.index("first_fault"), kinds.index("direct_high"))

    def check_retake(self, w, board, form, samples, traffic, collect):
        previous = list(form.windows)
        # A clipped endpoint cannot yield a new plateau. The previous 15729
        # counts must never be paired with the newly typed reading.
        with board.lock:
            board.c.fixture_e4_raw(32767)
        samples(3)
        form.inputs[2][0].setText("48.015625")
        self.assertIsNone(form.windows[2])
        form.collect[2].click()
        self.assertIn("第 3 行待采集", form.result.text())
        self.assertFalse(form.inputs[2][1].text() or form.windows[2])
        self.assertEqual(form.windows[:2], previous[:2])
        form.reviewed.click()
        self.assertIn("缺少同窗数据", form.result.text())
        self.assertFalse(form.evaluate()["eligible"] or form.draft or form.apply.isEnabled())
        with board.lock:
            board.c.fixture_e4_raw(15729)
        samples(6)
        form.inputs[2][0].setText("46.8")
        form.collect[2].click()
        form.reviewed.click()
        self.assertIn("超出预充压差粗筛", form.result.text())
        self.assertFalse(form.evaluate()["eligible"] or form.draft or form.apply.isEnabled())
        self.assertFalse(any(item["verb"] == "an706-bus" for item in traffic))
        self.assertFalse(list((w.library.root / "CH5标定").glob("*.json")))
        collect(2)
        self.assertEqual(form.windows[:2], previous[:2])
        self.assertEqual(form.windows[2]["voltage_v"], "48")
        self.assertGreater(form.windows[2]["first_tick"], previous[2]["last_tick"])

    def check_wrong_gain(self, w, board, form, confirm, gain):
        form.reviewed.click()
        self.assertEqual(form.draft["gain_q24"], gain)
        with board.lock:
            board.c.fixture_e4_gain_error(1)
        try:
            confirm(form.apply)
            until(lambda: w.latest["e4"]["state"] == w.control["e4"]["state"] == 11)
            status = w.latest["e4"]
            self.assertEqual((status["first_reason"], status["first_detail"]), (24, 12))
            self.assertFalse(w.an706_panel.applied or form.draft or form.apply.isEnabled())
            self.assertNotIn("已应用", form.result.text())
        finally:
            with board.lock:
                board.c.fixture_e4_gain_error(0)

    def apply_and_zero(self, w, board, samples, traffic, confirm, button, mask=7):
        a, e = w.an706_panel, w.e4
        self.assertEqual(button.text(), "应用增益并校准零偏")
        self.assertTrue(a.zero.isHidden() and w.quick_prep["三相零点校准"].isHidden())
        start = len(traffic)
        confirm(button)
        until(lambda: w.control["e4"]["state"] == 2)
        self.assertFalse(e.pending)
        self.assertEqual(a.operation.verb, "an706-zero")
        self.assertEqual(w.latest["active_enable"], mask)
        self.assertEqual(w.latest["e4"]["bus_gain_q24"], 0)
        self.assertIsNone(w.latest["vdc_v"])
        self.assertFalse(w.latest["foc_vdc_valid"] or a.bus.draft)
        with board.lock:
            board.c.fixture_advance(480, 0)
        samples(2)
        with board.lock:
            board.c.fixture_advance(550, 0)
        until(lambda: not a.operation and e.calibrated(w.fresh_status(), e.fresh_sample()))
        self.assertEqual(w.latest["cal_samples"], 1024)
        self.assertEqual(a.applied.bus_version, 0)
        self.assertNotEqual(a.applied.version, a.applied.cal_version)
        verbs = [x["verb"] for x in traffic[start:]]
        self.assertEqual([v for v in verbs if v.startswith("an706-")], ["an706-config", "an706-zero"])
        self.assertIn("sample", verbs[verbs.index("an706-config")+1:verbs.index("an706-zero")])
        print("PASS single approval, config then 1024-point zero, versions",
              a.applied.version, a.applied.cal_version, "mask", mask, flush=True)

    def relay_cycles(self, w, board, samples, phase_offset, root, traffic, confirm, case):
        a, e = w.an706_panel, w.e4
        before, form, path = a.applied, a.bus, w.trend_file.path
        e.bus_link.click()
        self.assertEqual(form.measurement.currentIndex(), 1)
        self.assertFalse(form.details.isChecked())
        # Independent simulated meter readings and raw ADC stimuli. The expected
        # fit is checked separately from the PL readback and converted voltage.
        readings, gain, bias = {
            "nominal": ((("24.0234375", 9920), ("36.03515625", 13856), ("48.046875", 17792)), 51200, 2048 << 16),
            "measured": ((("24", 7864), ("36", 11796), ("48", 15729)), 51202, 0),
            "wrong_readback": ((("24", 7866), ("36", 11799), ("48", 15732)), 51189, 0),
        }[case]
        self.assertEqual(w.identity["u_q24"], 51200)
        saved_dir = w.library.root / "CH5标定"

        relay_versions = []

        def relay_state(target, flags):
            return all(row and row["e4"]["target"] == target and
                       row["e4"]["drive_status"] & 0x5f == target and
                       row["e4"]["flags"] & (32768 | 32 | 64) == flags
                       for row in (w.fresh_status(), e.fresh_sample()))

        for stop in (False, True):
            until(form.enter_mode.isEnabled)
            if case == "nominal" and not stop:
                capture(w, root/"enter.png", "三相校准完成 · 三行电压留空 · 进入独立标定不会吸合",
                        form.enter_mode, stage="E4-3A")
            form.enter_mode.click()
            until(lambda: relay_state(0, 32768) and form.request_relay.isEnabled())
            self.assertEqual(form.measurement.currentIndex(), 1)
            self.assertEqual(form.request_relay.text(), "请求继电器吸合")
            self.assertIn("P3", form.precharge.text())
            self.assertIn("请勿操作", form.precharge.text())
            self.assertFalse(form.confirm_contact.isEnabled())
            # Adjust the synthetic input with no operator request. Sampling and
            # settling alone must not grant permission or close the relay.
            with board.lock:
                board.c.fixture_e4_raw(readings[0][1])
            phase_offset(12)
            samples(2)
            self.assertTrue(relay_state(0, 32768))
            self.assertFalse(w.actions[Action.PREPARE].isEnabled())
            self.assertEqual(sum(r["action"] == Action.CH5_RELAY for r in traffic), len(relay_versions))
            if not stop:
                w.records.downloading = True
                e.refresh()
                self.assertFalse(form.request_relay.isEnabled())
                self.assertEqual(a.applied, before)
                w.records.downloading = False
                e.refresh()
                if case in ("nominal", "measured"):
                    capture(w, root/"precharge.png", "尚未许可 · 仅模拟操作者确认预充并请求吸合",
                            form.precharge, form.request_relay, stage="E4-3A")
            # One deliberate action sends the current three-phase calibration
            # version. The manual permission does not confirm physical contact.
            until(form.request_relay.isEnabled)
            self.assertGreater(a.applied.cal_version, 0)
            relay_versions.append(a.applied.cal_version)
            form.request_relay.click()
            until(lambda: relay_state(1, 32768 | 32) and form.confirm_contact.isEnabled())
            self.assertIn("人工预充许可", form.precharge.text())
            self.assertFalse(form.request_relay.isEnabled())
            self.assertFalse(w.control["armed"] or w.latest["reference_permitted"])
            if not stop:
                if case in ("nominal", "measured"):
                    capture(w, root/"relay.png", "模拟人工许可 · RELCON 逻辑回读为 1 · 尚未确认触点",
                            form.relay, form.confirm_contact, stage="E4-3A")
                form.inputs[1][0].setText(readings[1][0])
                form.collect[1].click()
                self.assertIsNone(form.windows[1])
            form.confirm_contact.click()
            until(lambda: relay_state(1, 32768 | 32 | 64))
            phase_offset(-19)
            self.assertFalse(w.actions[Action.PREPARE].isEnabled())
            if stop:
                w.actions[Action.STOP].click()
                until(lambda: a.stop_check and a.stop_check.result == "passed" and relay_state(0, 0))
                self.assertEqual(w.latest["e4"]["state"], 0)
                self.assertFalse(a.applied or e.lamp_checked)
            else:
                def collect(i):
                    voltage, raw = readings[i]
                    with board.lock:
                        board.c.fixture_e4_raw(raw)
                    samples(6)
                    form.inputs[i][0].setText(voltage)
                    form.collect[i].click()
                    self.assertIsNotNone(form.windows[i], form.result.text())
                    self.assertEqual(form.windows[i]["mean"], str(raw))
                    self.assertFalse(form.windows[i]["reasons"])
                    self.assertTrue(relay_state(1, 32768 | 32 | 64))

                for i in range(3):
                    collect(i)
                    if i == 1:
                        self.assertIn("待独立复核", form.error.text())
                if case == "measured":
                    self.check_retake(w, board, form, samples, traffic, collect)
                previous = list(form.windows)
                collect(1)
                self.assertEqual(previous[::2], form.windows[::2])
                self.assertGreater(form.windows[1]["first_tick"], previous[2]["last_tick"])
                points = list(form.windows)
                self.assertFalse(form.apply.isEnabled() or form.reviewed.isChecked())
                capture(w, root/"p3.png", "模拟人工确认预充及触点 · 三点采集及单行重采 · ENCON 与 PWM_EN 关闭",
                        form.relay, form.collect[1], form.exit_mode, stage="E4-3A")
                form.exit_mode.click()
                until(lambda: relay_state(0, 0) and form.enter_mode.isEnabled())
                self.assertEqual(w.latest["e4"]["state"], 1)
                self.assertEqual(a.applied, before)
                self.assertTrue(e.calibrated(w.fresh_status(), e.fresh_sample()))
                self.assertEqual(points, form.windows)

                def review_and_apply():
                    old = a.applied
                    form.reviewed.click()
                    self.assertIsNotNone(form.draft, (form.result.text(), form.calculation.text()))
                    draft = form.draft
                    self.assertTrue(draft["measurement"].startswith("P3"))
                    self.assertEqual((draft["gain_q24"], draft["bias_q16"]), (gain, bias))
                    if case == "measured":
                        self.assertAlmostEqual(float(draft["fit_check"]["error_v"]), .003052, places=6)
                        self.assertAlmostEqual(float(draft["check_error_v"]), .002974, places=6)
                    elif case == "nominal":
                        self.assertEqual(float(draft["check_error_v"]), 0)
                    sent = sum(row["verb"] == "an706-bus" for row in traffic)
                    form.apply.click()
                    self.assertTrue(e.pending and e.confirm.isEnabled())
                    samples(2)
                    self.assertEqual(sent, sum(row["verb"] == "an706-bus" for row in traffic))
                    e.confirm.click()
                    until(lambda: not a.operation and a.applied and a.applied.mask == 23)
                    samples(2)
                    lane = w.latest["adc_lanes"][4]
                    version = a.applied.bus_version
                    self.assertEqual((lane["active_version"], lane["sample_version"]), (version, version))
                    self.assertEqual(lane["bias_q16"], draft["bias_q16"])
                    self.assertEqual(lane["raw"], readings[1][1])
                    self.assertEqual(w.latest["e4"]["bus_gain_q24"], gain)
                    self.assertEqual(w.fresh_status()["e4"]["bus_gain_q24"], gain)
                    expected = (lane["raw"] - bias / 65536) * gain / 2**24
                    self.assertAlmostEqual(w.latest["vdc_v"], expected, delta=1e-5)
                    if w.latest["foc_vdc_valid"]:
                        self.assertAlmostEqual(w.latest["foc_vdc_v"], expected, delta=1e-5)
                    self.assertEqual(a.applied.cal_version, old.cal_version)
                    self.assertEqual(a.applied.biases[:4], old.biases[:4])
                    self.assertFalse(w.control["armed"] or w.latest["reference_permitted"])
                    until(lambda: "已保存" in form.persist.text())
                    return draft

                original = review_and_apply()
                first, = saved_dir.glob("*.json")
                self.assertEqual(json.loads(first.read_bytes())["result"], original)
                original_version = a.applied.bus_version
                if case == "measured":
                    with board.lock:
                        board.c.fixture_e4_raw(15729)
                    w.go_task(1)
                    form.details.setChecked(True)
                    samples(4)
                    self.assertAlmostEqual(w.latest["vdc_v"], 15729 * 51202 / 2**24, delta=1e-5)
                    self.assertIn("G24 51202", form.actual.text())
                    w.device.stack.currentWidget().ensureWidgetVisible(form.readback)
                    capture(w, root/"gain.png", "合成三点拟合 G24 51202 · 仅应用 CH5 后的系数与换算回读",
                            form.actual, form.readback, stage="E4-3A")
                    with board.lock:
                        board.c.fixture_e4_raw(11796)
                    samples(3)
                if case != "nominal":
                    confirm(form.revoke)
                    until(lambda: not a.operation and a.applied and a.applied.mask == 7)
                    self.assertEqual(w.latest["e4"]["bus_gain_q24"], 0)
                    self.assertIsNone(w.latest["vdc_v"])
                    self.assertEqual(a.applied.cal_version, before.cal_version)
                    if case == "wrong_readback":
                        self.check_wrong_gain(w, board, form, confirm, gain)
                        break
                    self.assertEqual(review_and_apply(), original)
                    self.assertNotEqual(a.applied.bus_version, original_version)
                    # A truncated *different* chain must be reported and skipped.
                    latest = max(saved_dir.glob("*.json"))
                    damaged = saved_dir / "99991231_235959_999999.json"
                    with damaged.open("x", encoding="utf8") as f:
                        f.write('{"profile":{"chain":"B"}, "result":')
                    original_version = a.applied.bus_version
                phase_offset(0)
                with board.lock:
                    board.c.fixture_e4_bus(0)
                w.go_task(1)
                self.apply_and_zero(w, board, samples, traffic, confirm, a.apply)
                self.assertNotEqual(a.applied.cal_version, before.cal_version)
                e.bus_link.click()
                form.inputs[0][0].clear()
                form.reuse.click()
                until(lambda: "已载入" in form.persist.text())
                self.assertFalse(form.reviewed.isChecked() or form.apply.isEnabled() or form.draft)
                self.assertEqual(form.inputs[0][0].text(), readings[0][0])
                if case == "measured":
                    for text in (latest.name, "已跳过损坏记录", damaged.name):
                        self.assertIn(text, form.persist.text())
                with board.lock:
                    board.c.fixture_e4_raw(readings[1][1])
                samples(4)
                self.assertEqual(review_and_apply(), original)
                self.assertNotEqual(a.applied.bus_version, original_version)
                self.assertEqual(sum(row["verb"] == "an706-bus" for row in traffic), 4 if case == "measured" else 2)
                print("PASS P3 measured, resampled, released, saved, recalibrated, reused and read back", flush=True)

        w.stop_trend_button.click()
        until(lambda: not w.library.jobs.pending)
        rows = csv_rows(path)
        self.assertEqual({int(r["e4_target"]) for r in rows}, {0, 1})
        self.assertEqual({int(r["e4_drive_status"]) & 0x5f for r in rows}, {0, 1})
        self.assertTrue(any(int(r["e4_target"]) == 1 and float(r["current_sum_a [A]"]) < -0.1 for r in rows))
        record = json.loads((path.parent / "experiment.json").read_bytes())
        report = record["e42"]
        if case == "measured":
            from scripts.motor_control_studio.e42_recording import summary
            self.assertEqual([r["cal_version"] for r in report["events"]
                              if r["kind"] == "ch5_manual_request"], relay_versions)
            manual = [r for r in rows if int(r["e4_flags"]) & 32768]
            self.assertEqual({r["e4_ch5_manual_permit"] for r in manual}, {"False", "True"})
            self.assertTrue(all(not r["e4_precharged"] for r in manual))
            self.assertTrue(all((r["e4_ch5_manual_permit"] == "True") == (r["e4_target"] == "1")
                                for r in manual))
            self.assertFalse(any(r["e4_ch5_manual_permit"] for r in rows if not int(r["e4_flags"]) & 32768))
            detail = "\n".join(summary(record))
            self.assertIn("人工确认预充", detail)
            self.assertIn("RELCON 逻辑回读 1", detail)
            self.assertIn("RELCON 逻辑回读 0", detail)
        receipts = [r for r in report["events"]
                    if r["kind"] == "receipt" and r.get("operation") == "CH5_RELAY"]
        self.assertEqual([(r["request"]["revision"], r["decision"]) for r in receipts],
                         [(version, 0) for version in relay_versions])
        print("PASS operator command 26 with current calibration versions", relay_versions, flush=True)
        applied = [x["bus_gain_q24"] for x in report["phase_windows"] if x["mask"] == 23]
        if case == "wrong_readback":
            self.assertTrue(any(row["e4_bus_gain_q24"] == str(gain + 1) and
                                row["e4_first_reason"] == "24" and row["e4_first_detail"] == "12" for row in rows))
            self.assertEqual(applied, [gain])
            self.assertEqual(list(saved_dir.glob("*.json")), [first])
            return
        count = 3 if case == "measured" else 2
        self.assertEqual(applied, [gain] * count)
        self.assertTrue(any(row["e4_bus_gain_q24"] == str(gain) and row["e4_ch5_converted_valid"] == "True"
                            for row in rows))
        self.assertEqual(len([e for e in report["events"] if e["kind"] == "ch5_saved"]), count)
        sequence = [Action.CH5_ENTER, Action.CH5_RELAY, Action.CONTACT]
        self.assertEqual([r["action"] for r in traffic if r["verb"] == "command"],
                         [Action.LAMP, *sequence, Action.CH5_EXIT, *sequence, Action.STOP])

    def check_delivery(self, w, board, traffic, replies, confirm, samples, phase_offset, new_trend, case, source):
        historical = source in ("both", "bad_pending", "bad_latest")
        gain, bias = (51200, 6569984) if historical else (57638, 16013616)
        from scripts.motor_control_studio.telemetry import export_csv, load_record
        a, e = w.an706_panel, w.e4
        before = a.applied
        until(lambda: e.apply_bus.isVisible() and e.apply_bus.isEnabled())
        self.assertEqual(w.identity["firmware_commit"], ALIGNMENT_FIRMWARE)
        if case == "unrecorded":
            capture(w, w.library.root.parent / "ch5.png", "未开记录 · 自动载入同一测量链结果，仍须确认实物", stage="PR118")
        if case == "reference":
            confirm(w.quick_prep["确认行程零点"])
            until(lambda: w.control["e4"]["flags"] & 4 and e.busy is None)
        elif case == "trend":
            previous = w.experiments.pc
            e.apply_bus.click()
            self.assertTrue(e.pending)
            new_trend("CH5 重开记录")
            self.assertIsNot(previous, w.experiments.pc)
            e.cancel()
        until(lambda: e.apply_bus.isVisible() and e.apply_bus.isEnabled())
        self.assertEqual(a.bus.context[-1], a.applied)
        self.assertEqual(a.applied, before)
        e.apply_bus.click()
        self.assertTrue(e.pending and "同一套实物" in e.prompt.text() and str(gain) in e.prompt.text())
        e.cancel()
        samples(2)
        self.assertFalse(any(x["verb"] == "an706-bus" for x in traffic))
        if case == "wrong":
            with board.lock:
                board.c.fixture_e4_gain_error(1)
        confirm(e.apply_bus)
        if case == "wrong":
            until(lambda: w.latest["e4"]["state"] == 11)
            self.assertEqual(w.latest["e4"]["first_detail"], 12)
            self.assertFalse(a.applied or a.bus.draft or list((w.library.root / "CH5标定").glob("*.json")))
            print("PASS app23 rejected G24+1, unsaved", flush=True)
            return
        until(lambda: not a.operation and a.applied and a.applied.mask == 23)
        samples(2)
        self.assertEqual(sum(x["verb"] == "an706-bus" for x in traffic), 1)
        self.assertEqual((before.cal_version, before.biases[:3]), (a.applied.cal_version, a.applied.biases[:3]))
        self.assertEqual((w.latest["e4"]["bus_gain_q24"], a.applied.biases[4]), (gain, bias))
        lane = w.latest["adc_lanes"][4]
        self.assertEqual((lane["active_version"], lane["sample_version"]), (3, 3))
        self.assertAlmostEqual(w.latest["vdc_v"], (lane["raw"] - bias/65536)*gain/2**24, places=6)
        until(lambda: not w.library.jobs.pending and bool(list((w.library.root / "CH5标定").glob("*.json"))))
        from scripts.motor_control_studio.ch5_store import load_calibration
        history = load_calibration(w.library.root, w.identity, "")
        self.assertFalse(history["reviewed"] or history["eligible"])
        self.assertEqual(history["gain_q24"], gain)
        self.assertTrue(all((p["firmware_commit"] == ALIGNMENT_FIRMWARE) == historical for p in history["windows"]))
        if case == "unrecorded":
            self.assertIsNone(w.trend_file)
            self.assertIsNone(w.experiments.pc)
        else:
            self.assertEqual(len(w.experiments.pc.evidence.report["ch5_checks"]), 1)
        if case != "reference":
            confirm(w.quick_prep["确认行程零点"])
            until(lambda: w.control["e4"]["flags"] & 4)
        until(w.actions[Action.PREPARE].isEnabled)
        current = w.identity
        old = "fe0577a1317f035ce21c63d96cd11456c574cb80"
        w.identity = dict(current, firmware_commit=old, a53_commit=old, r5_commit=old)
        e.refresh()
        self.assertFalse(w.actions[Action.PREPARE].isEnabled())
        self.assertIn("核对工作区", w.reason.text())
        w.identity = current
        e.refresh()
        self.assertTrue(w.actions[Action.PREPARE].isEnabled())
        print("PASS app23", case, f"mask=23 version=3 G24={gain} B16={bias} PREPARE ready", flush=True)
        if case not in ("correct", "modes", "fault", "motion", "servo"):
            return
        confirm(w.actions[Action.PREPARE])
        until(lambda: w.control["e4"]["state"] == w.latest["e4"]["state"] == 3)
        if case in ("modes", "fault", "motion", "servo"):
            from e44_controls import commission
            return commission(self, w, board, traffic, replies, samples, capture, fault=case == "fault", continuous=case == "motion",
                              servo=case == "servo")
        self.power_sequence(w, board, traffic, replies, phase_offset, samples, window=True)
        self.assertEqual(w.control["drive_status"] & 15, 1)
        w.actions[Action.END].click()
        until(lambda: a.stop_check and a.stop_check.closed)
        events = w.experiments.pc.evidence.report["events"]
        self.assertEqual(sum(ev["kind"] == "relay_request" for ev in events), 1)
        self.assertEqual([(ev["operation"], ev["decision"]) for ev in events
                          if ev.get("operation") in ("RELAY", "PRECHARGE", "CONTACT", "CH5_RELAY")
                          and ev["kind"] == "receipt"], [("RELAY", 0), ("CONTACT", 0)])
        self.assertFalse(any("supply_mv" in ev or "capacitor_mv" in ev for ev in events))
        self.assertEqual(a.stop_check.result, "passed")
        self.assertFalse(a.applied or a.bus.draft or e.pending)
        until(lambda: w.experiments.saved_capture(w.records.info) and not w.records.downloading, 30)
        w.view_capture.click()
        until(lambda: w.records.loaded)
        info, rows = load_record(w.records.saved_file)
        self.assertEqual((info["channel_mask"], info["missed"], len(rows)), (31, 0, 256))
        self.assertEqual(rows[-1]["tick"] - rows[0]["tick"], 1275000)
        for i, row in enumerate(rows):
            self.assertEqual((row["groups"], row["p0_target"], row["foc_reference_version"]),
                             (15, row["sample_id"], row["p0_version"]))
            self.assertTrue(row["pwm_receipt"] and row["p0_valid"])
            self.assertEqual(row["tick"], rows[0]["tick"] + 5000*i)
            self.assertEqual(row["sample_id"], rows[0]["sample_id"] + 500*i)
        csv = w.records.saved_file.with_suffix(".csv")
        export_csv(csv, info, rows)
        read = csv_rows(csv)
        self.assertEqual((len(read), read[-1]["duty_u"], read[-1]["pwm_en"]), (256, "0.5", "1"))
        self.assertEqual({r["speed_trip_enabled"] for r in read}, {"1"})
        self.assertIn("256/256", w.records.file_state.text())
        print("PASS manual ALIGN -> READY -> END, downloaded, reopened and exported 256/256", flush=True)

    def power_sequence(self, w, board, traffic, replies, phase_offset, samples, window=False):
        """Run the C target through formal power states with an offset in all three phases."""
        e = w.e4

        reminder = "进入预充准备已超过 10 秒，预充是否完成请现场确认"
        warning = "超出本次 48 V 实验参考范围 44～50 V"

        def act(action):
            button = w.actions[action]
            until(lambda: button.isEnabled() and w.fresh_status() and e.fresh_sample())
            self.assertTrue(button.isVisible(), action)
            start = len(traffic)
            button.click()
            if action in (Action.RELAY, Action.ENABLE):
                self.assertFalse(e.pending or e.confirmation.isVisible())
            if e.pending:
                self.assertTrue(e.confirm.isEnabled(), e.prompt.text())
                e.confirm.click()
            until(lambda: e.busy is None and e.permit is None and any(x["verb"] == "command" for x in traffic[start:]))
            commands = [x for x in traffic[start:] if x["verb"] == "command"]
            if action == Action.ARM:
                self.assertEqual([x["action"] for x in commands], [Action.CLEAR, Action.ARM_MBDL4])
                commands = commands[1:]
            if action == Action.SELECT:
                self.assertEqual([x["action"] for x in commands], [Action.SELECT, Action.CONFIRM])
                self.assertEqual(replies[commands[0]["id"]]["selected_revision"],
                                 replies[commands[1]["id"]]["confirmed_revision"])
            else:
                self.assertEqual(len(commands), 1)
            command = commands[0]
            expected = Action.ARM_MBDL4 if action == Action.ARM else action
            self.assertEqual(command["action"], expected)
            reply = replies[command["id"]]
            self.assertEqual(reply["decision"], 0, reply)

        def exercise(stage):
            until(lambda: all(row and row["e4"]["state"] == stage
                              for row in (w.fresh_status(), e.fresh_sample())), 10)
            # Both signs persist across PC observations. Inject opposite-sign
            # single-IRQ pulses inside them without forcing extra PC packets.
            for hold, pulse in ((12, -19), (-19, 12)):
                phase_offset(hold, stage)
                with board.lock:
                    board.c.fixture_e4_phase_delta(pulse)
                    board.c.fixture_advance(1, 0)
                    board.c.fixture_e4_phase_delta(hold)
                    board.c.fixture_advance(1, 0)
                samples(2)
                self.assertEqual(w.latest["e4"]["state"], stage)
                self.assertEqual(w.latest["e4"]["first_reason"], 0)
            print("PASS +125/-198 mA steady and single-IRQ pulses in state", stage, flush=True)

        w.e4.deck.buttons[Mode.ALIGNMENT].click()
        with board.lock:
            if window:
                board.c.fixture_e4_raw(round(36 * 2**24 / 57638 + 16013616 / 65536))
            else:
                board.c.fixture_e4_bus(48000)
        exercise(3)
        self.assertNotIn(reminder, w.reason.text())
        if window:
            self.assertAlmostEqual(w.latest["vdc_v"], 36, places=2)
            with board.lock:
                board.c.fixture_advance(100000, 0)
            until(lambda: reminder in w.reason.text())
            self.assertEqual(w.reason.text().count(reminder), 1)
            self.assertEqual(w.reason.text().splitlines()[1], reminder)
            self.assertIn("申请运行许可", w.reason.text().splitlines()[0])
            self.assertNotIn(warning, w.reason.text())
        act(Action.ARM)
        exercise(4)
        self.assertEqual(w.control["drive_status"] & 15, 0)
        self.assertFalse(w.control["e4"]["target"] or w.control["e4"]["flags"] & 32)
        self.assertFalse(any(r.get("action") in (Action.RELAY, Action.PRECHARGE, Action.CH5_RELAY)
                             for r in traffic))
        self.assertTrue(e.bus_voltage.isVisible())
        self.assertIn(f"{w.latest['vdc_v']:.3f} V · 有效", e.bus_voltage.text())
        self.assertIn("电源侧", w.reason.text())
        self.assertEqual(w.reason.text().count(reminder), int(window))
        if window:
            self.assertIn("请求继电器吸合", w.reason.text().splitlines()[0])
            self.assertEqual(w.reason.text().splitlines()[1], reminder)
            capture(w, w.library.root.parent / "precharge-reminder.png",
                    "等待现场确认 · 10 秒提醒不代表电源已开启或预充完成", stage="E4-4B")
        self.assertNotIn(warning, w.reason.text())
        act(Action.RELAY)
        exercise(5)
        self.assertNotIn(reminder, w.reason.text())
        self.assertEqual(w.control["drive_status"] & 15, 1)
        self.assertTrue(w.control["e4"]["flags"] & 32)
        self.assertFalse(w.actions[Action.ENABLE].isEnabled())
        self.assertEqual(sum(r.get("action") == Action.RELAY for r in traffic), 1)
        act(Action.CONTACT)
        until(w.actions[Action.SERVO].isEnabled)
        self.assertIn(f"实测 Udc {w.latest['vdc_v']:.3f} V", w.reason.text())
        self.assertEqual(warning in w.reason.text(), window)
        print("PASS before SERVO", w.reason.text(), flush=True)
        if window:
            w.records.start.click()
            until(lambda: w.records.info.get("channel_mask") == 31 and w.records.info.get("active"))
            start = w.actions[Action.SERVO]
            received, cfg, sample = w.monitor.received, w.an706_panel.applied, w.latest
            for reason in ("反馈过期", "三相校准", "CH5 无效"):
                if reason == "反馈过期":
                    w.monitor.received = monotonic() - 1
                elif reason == "三相校准":
                    w.an706_panel.applied = None
                else:
                    w.latest = dict(sample, e4=dict(sample["e4"], sample_bus_valid=False))
                e.refresh()
                self.assertFalse(start.isEnabled())
                self.assertIn(reason, w.reason.text())
                self.assertNotIn("开始对齐", w.reason.text())
                w.monitor.received, w.an706_panel.applied, w.latest = received, cfg, sample
                e.refresh()
                self.assertTrue(start.isEnabled())
                self.assertIn("等待启动", w.trace_state.text())
        act(Action.SERVO)
        exercise(7)
        if window:
            self.assertEqual(w.latest["speed_trip_enabled"], 1)
            self.assertIn("超速保护 ±100 mm/s", w.reason.text())
        exercise(8)
        if window:
            self.assertEqual(w.latest["speed_trip_enabled"], 1)
            until(lambda: w.records.info.get("full"))
            return
        w.mode.setCurrentIndex(w.mode.findData(Mode.SPEED))
        w.refs["speed_mm_s"].setValue(5)
        with board.lock:
            board.c.fixture_e4_bus(51000)
        until(lambda: warning in w.reason.text() and w.actions[Action.SERVO].isEnabled())
        act(Action.SERVO)
        exercise(9)
        for volts in (48, 51, 43):
            with board.lock:
                board.c.fixture_e4_bus(volts * 1000)
            until(lambda: abs(w.latest["vdc_v"] - volts) < .01)
            self.assertEqual(w.latest["e4"]["state"], 9)
            self.assertNotIn(warning, w.reason.text())
        print("PASS READY re-enable at 51 V, RUN 48 -> 51 -> 43 V", flush=True)
        act(Action.PAUSE)
        exercise(8)
        self.assertFalse(w.actions[Action.START].isEnabled())

    def run_unified(self, stop_before_lamp, restart=False, bus=False, normal_end=False, repower=False,
                    ch4=False, fractional=False, direct=False, relay=False, power=False, delivery=None, source=None):
        root = ROOT / ".runtime/e4/qt_unified" / uuid.uuid4().hex
        root.mkdir(parents=True)
        print("Output", root, flush=True)
        # Use the actual dual build identity only with its exact firmware sources.
        subprocess.run(["git", "diff", "--exit-code", ALIGNMENT_FIRMWARE, "--", "firmware/a53_ro",
                        "firmware/r5/motor_control", "firmware/r5/ethernet", "generated/experiment/e4_04"], cwd=ROOT, check=True)
        with patch("test_motor_control_ethernet.fixture_commit", return_value=ALIGNMENT_FIRMWARE):
            lib = build_fixture(native_compiler(), root, 3, unified=True, mbdl4=True, e2=True, e4=True,
                                run=Path(os.environ.get("E4_PACKAGE", "D:/Project/AXU5EV/.runtime/e4/d6/package23")))
        if delivery:
            target = root / "records/CH5标定/待下发/P3.json"
            target.parent.mkdir(parents=True)
            target.write_bytes(Path(os.environ["E4_TEST_PENDING"]).read_bytes())
        settings = QSettings(str(root / "isolated.ini"), QSettings.Format.IniFormat)
        settings.setValue("experimentRoot", str(root / "records"))
        with patch("scripts.motor_control_studio.window.QSettings", return_value=settings), Loopback(lib) as board:
            lib.fixture_e2_stream(1)
            lib.fixture_e4_fault(8 if direct else 13)
            replies, traffic = {}, []
            trip_pending = delivery == "fault"
            def advance_poll(packet):
                nonlocal trip_pending
                # About 0.05 s of PL time per PC poll, or 0.1 s for the long invalid window.
                # Explicitly step recovery and busy calibration below.
                row = json.loads(packet)
                if normal_end or repower:
                    replies[row["id"]] = row
                if "sample" in row:
                    e4 = row["e4"]
                    if e4["state"] == 9 and trip_pending:
                        # Keep the short window below 256 points. Only one
                        # simulated PL frame sees this B-channel overcurrent.
                        lib.fixture_advance(50, 0)
                        lib.fixture_e4_trip(2, 500)
                        trip_pending = False
                    if e4["state"] == 0 or (e4["state"] == 1 and
                                            (e4["flags"] & 1 or not e4["flags"] & 512)):
                        lib.fixture_advance(970 if fractional else 470, 0)
                    elif power and 3 <= e4["state"] <= 10:
                        lib.fixture_advance(1200 if e4["state"] == 7 else 470, 0)

            board.reply_hook = advance_poll
            studio = HalfCountStudio if fractional else Studio
            w = studio("127.0.0.1", board.port, demo_port=board.port)
            w.test_images = {}
            w.resize(1710, 1020)
            w.show()
            a, e = w.an706_panel, w.e4

            def refresh():
                d = w.diagnostics
                d.period.setCurrentIndex(0)
                until(lambda: not d.pending)
                old = d.snapshot
                d.read.click()
                until(lambda: d.snapshot is not old and not d.pending)

            def confirm(button):
                samples(2)
                until(lambda: button.isEnabled() and e.fresh_sample() and w.fresh_status())
                button.click()
                self.assertTrue(e.pending and e.confirm.isEnabled())
                e.confirm.click()

            def samples(count=3):
                if delivery == "unrecorded":
                    for _ in range(count):
                        before = w.latest.get("sample_id")
                        until(lambda: w.latest.get("sample_id") != before)
                    return
                before = w.experiments.pc.count
                until(lambda: w.experiments.pc.count >= before + count)

            def phase_offset(counts, stage=1):
                # Change the simulated ADC, including the R5F IRQ's sum and peak.
                current = counts * config_for(w.identity)["values"]["i_q24"] / 2**24
                with board.lock:
                    lib.fixture_e4_phase_delta(counts)
                    lib.fixture_advance(5, 0)
                until(lambda: abs(w.latest["current_sum_a"] - 3 * current) < 1e-6)
                for key in ("ia_a", "ib_a", "ic_a"):
                    self.assertAlmostEqual(w.latest[key], current, places=6)
                self.assertEqual(w.latest["e4"]["state"], stage)
                self.assertEqual(w.latest["e4"]["first_reason"], 0)
                self.assertEqual(w.latest["cal_samples"], 1024)
                if stage == 1:
                    self.assertFalse(w.latest["reference_permitted"])
                self.assertTrue(e.calibrated(w.fresh_status(), e.fresh_sample()))

            reset = w.actions[Action.CAUSE_CLEARED]

            def manual_reset():
                until(lambda: a.operation is None and reset.isEnabled())
                self.assertFalse(a.apply.isEnabled())
                self.assertEqual(w.latest["measurement_fault"], 13)
                self.assertEqual(lib.fixture_e4_resets(), 0)
                reset.click()
                until(lambda: e.pending and e.confirm.isEnabled())
                capture(w, root/"reset.png", "① 本次故障与复位条件     ② 人工确认一次", e.prompt, e.confirm)
                # Check for new feedback after rendering. Never reuse an expired confirmation.
                samples(2)
                if not e.pending:
                    reset.click()
                self.assertTrue(e.pending and e.confirm.isEnabled())
                e.confirm.click()
                until(lambda: lib.fixture_e4_resets() == 1 and w.control["e4"]["flags"] & 4096)
                self.assertFalse(reset.isEnabled() or a.apply.isEnabled())
                print("PASS ERRI low, token bound, one PL write; still waiting for healthy feedback", flush=True)
                with board.lock:
                    lib.fixture_e4_fault(8)
                    lib.fixture_advance(110, 0)

            def direct_high():
                until(lambda: (e.lamp.isEnabled() and w.latest["qep_feedback_qualified"])
                      or w.control["e4"]["state"] == 11)
                self.assertEqual(w.control["e4"]["first_reason"], 0, w.reason.text())
                self.assertEqual(w.latest["measurement_fault"], 8)
                for status in (w.latest["e4"], w.control["e4"]):
                    self.assertEqual((status["state"], status["healthy"], status["flags"]), (1, 100, 1))
                    self.assertEqual((status["first_reason"], status["reset_fault"], status["reset_epoch"]), (0, 0, 0))
                self.assertFalse(e.gate.reopen or e.lamp_checked or reset.isEnabled())
                self.assertFalse(a.applied or a.apply.isEnabled() or a.zero.isEnabled())
                self.assertTrue(e.bus_link.isHidden())
                self.assertEqual(lib.fixture_e4_resets(), 0)
                self.assertEqual(lib.fixture_e4_power_requests(), 0)

            def speed_fault_recovery():
                epoch = w.latest["qep_feedback_epoch"]
                with board.lock:
                    # Simulate -500 encoder counts over 5 ms in the PL fixture.
                    # The actual estimator and R5F protection make the decision.
                    lib.fixture_move(-10, 50)
                ack = w.actions[Action.ACK_FAULT]
                until(lambda: ack.isEnabled() and w.latest["e4"]["state"] == 11)
                fault = w.latest["e4"]
                self.assertEqual((fault["first_reason"], fault["first_fault"]), (14, 8))
                self.assertEqual((fault["first_speed_valid"], fault["first_speed_um_s"],
                                  fault["first_v_limit_um_s"]), (1, -100000, 100000))
                self.assertFalse(e.lamp_checked or a.applied or w.latest["qep_buffer_requested"])
                confirm(ack)
                until(lambda: w.control["e4"]["state"] == w.latest["e4"]["state"] == 0)
                samples()
                self.assertFalse(w.latest["e4"]["flags"] or w.latest["qep_buffer_requested"])
                self.assertFalse(e.lamp_checked or a.applied or a.apply.isEnabled() or a.zero.isEnabled())
                self.assertTrue(e.bus_link.isHidden())
                confirm(w.quick_prep["开启编码器反馈"])
                direct_high()
                self.assertNotEqual(w.latest["qep_feedback_epoch"], epoch)
                self.assertEqual(w.latest["cal_samples"], 1024)  # Old PL value only.
                confirm(e.lamp)
                until(a.apply.isEnabled)
                self.assertFalse(a.zero.isEnabled() or e.calibrated(w.fresh_status(), e.fresh_sample()))
                self.assertTrue(e.bus_link.isHidden())
                print("PASS -100 mm/s, FAULT 14, ACK to STOP, direct high, new lamp, old 1024 denied", flush=True)

            def new_trend(title):
                existing = a.applied
                previous = w.trend_file.path
                w.stop_trend_button.click()
                until(lambda: str(previous.absolute()) in w.experiments.index and not w.library.jobs.pending)
                w.library.name.setText(title)
                w.start_trend_button.click()
                until(lambda: w.trend_file is not None)
                samples()
                self.assertEqual(w.latest["e4"]["state"], 1)
                self.assertEqual(a.applied, existing)
                self.assertTrue(e.lamp_checked)
                self.assertEqual(lib.fixture_e4_resets(), 1)
                self.assertEqual(lib.fixture_e4_power_requests(), 0)
                evidence = w.experiments.pc.evidence.report
                slot, = evidence["phase_windows"]
                self.assertEqual(slot["origin"], "记录前已生效")
                self.assertGreaterEqual(slot["pc"]["ia_a"]["n"], 2)
                until(lambda: any("记录前已生效" in key[2] for key in w.charts.event_lines))
                self.assertFalse(any("配置生效" in key[2] or "校准生效" in key[2] for key in w.charts.event_lines))
                print("PASS FEEDBACK trend restart", title, slot["first_tick"], slot["origin"], flush=True)
                return w.trend_file.path

            try:
                w.connect_button.click()
                until(lambda: w.control and w.latest)
                w.worker.event.connect(lambda topic, data: traffic.append(data) if topic == "traffic" else None)
                if source:
                    self.prepare_sources(w, target, source)
                boots = w.identity["boot"], w.identity["net_boot"]
                self.assertEqual(w.identity["application_id"], 0x45344109)
                self.assertEqual(w.identity["pl_interface_id"], 0x45345006)
                self.assertEqual(w.identity["e4_schema"], 9)
                self.assertTrue(w.identity["trip_ready"])
                self.assertNotIn(Action.PRECHARGE, w.actions)
                w.library.name.setText("电压开环单相保护" if delivery == "fault" else
                                       "连续实验 · 离线回环" if delivery == "motion" else
                                       "五模式连续调试" if delivery == "modes" else
                                       "E4-3A 离线模拟 · 无实板" if direct else "E4-2 离线模拟 · 无实板")
                w.trend_flat_adc.setChecked(delivery != "motion")
                w.trend_window.setCurrentIndex(w.trend_window.findData(10))
                until(lambda: w.quick_prep["开启编码器反馈"].isEnabled() and
                      w.latest.get("qep_buffer_requested") is False and w.control["e4"]["state"] == 0)
                self.assertFalse(w.actions[Action.CAUSE_CLEARED].isEnabled() or a.apply.isEnabled())
                self.assertEqual(w.charts.hints[0].toPlainText(), "等待校准")
                capture(w, root/"start.png", "① 监测与校准     ② 开始趋势     ③ CTRL_EN 请求",
                        w.profile_badge, w.record_button, w.quick_prep["开启编码器反馈"])
                w.nav[1].click()
                w.device.select(0)
                w.device.show_ids.setChecked(True)
                capture(w, root/"system.png", "设备概览 · 系统信息", w.device.system[0])
                w.nav[0].click()
                path = None
                if delivery != "unrecorded":
                    w.start_trend_button.click()
                    until(lambda: w.trend_file is not None)
                    path = w.trend_file.path
                samples()
                refresh()
                confirm(w.quick_prep["开启编码器反馈"])
                if direct:
                    direct_high()
                else:
                    manual_reset()
                until(e.lamp.isEnabled)
                self.assertFalse(a.apply.isEnabled())
                samples()
                capture(w, root/"lamp.png", "① 连续双高后，独立核实实物灯态并确认     ② 异常时立即停止", e.lamp, w.actions[Action.STOP])
                if stop_before_lamp:
                    # STOP after recovery but before the first human lamp check.
                    w.actions[Action.STOP].click()
                    until(lambda: a.operation is None and not w.latest["qep_buffer_requested"])
                    self.assertEqual(a.stop_check.result, "passed")
                    self.assertFalse(e.lamp_checked or a.applied)
                for number in (1, 2):
                    if number == 2:
                        w.nav[0].click()
                        w.library.name.setText("E4-3A 离线模拟 · 第二轮" if direct else "E4-2 离线模拟 · 第二轮")
                        w.start_trend_button.click()
                        until(lambda: w.trend_file is not None)
                        path = w.trend_file.path
                        samples()
                        refresh()
                        self.assertEqual(w.latest["active_enable"], 7)
                        self.assertEqual(w.latest["cal_samples"], 1024)
                        self.assertIn(w.latest["e4"]["flags"], (0, 4608))
                    print("Round", number, path, flush=True)
                    if number == 1 and not stop_before_lamp:
                        confirm(e.lamp)
                    else:
                        confirm(w.quick_prep["开启编码器反馈"])
                        until(lambda: e.lamp.isEnabled() and w.latest["qep_feedback_qualified"])
                        self.assertTrue(w.latest["e4"]["flags"] & 16384 and e.gate.reopen)
                        self.assertEqual(w.latest["e4"]["healthy"], 100)
                        self.assertFalse(e.lamp_checked or reset.isEnabled() or a.apply.isEnabled() or a.zero.isEnabled())
                        self.assertFalse(w.quick_prep["应用采样参数"].isEnabled() or w.quick_prep["三相零点校准"].isEnabled())
                        self.assertIn("同次", w.reason.text())
                        e.lamp.click()
                        self.assertIn("持续供电", e.prompt.text())
                        if number == 1:
                            capture(w, root/"reopen.png", "① 重开须核实供电连续及本次灯灭     ② 不补复位，存疑 STOP",
                                    e.prompt, w.actions[Action.STOP])
                        samples(2)
                        if not e.pending:
                            e.lamp.click()
                        self.assertTrue(e.confirm.isEnabled())
                        e.confirm.click()  # Simulated human confirmation, no physical observations.
                        until(a.apply.isEnabled)
                    self.assertEqual(lib.fixture_e4_resets(), 0 if direct else 1)
                    self.assertFalse(a.zero.isEnabled() or w.quick_prep["三相零点校准"].isEnabled() or a.applied)
                    if w.experiments.pc:
                        self.assertFalse(w.experiments.pc.evidence.report["phase_windows"])
                    if stop_before_lamp:
                        w.actions[Action.STOP].click()
                        until(lambda: a.operation is None and not w.latest["qep_buffer_requested"])
                        w.stop_trend_button.click()
                        until(lambda: not w.library.jobs.pending)
                        self.assertEqual(lib.fixture_e4_resets(), 1)
                        self.assertEqual(lib.fixture_e4_power_requests(), 0)
                        print("PASS STOP before lamp, reopen, operator checks continuity/lamp, reset writes=1", flush=True)
                        break
                    if number == 2:
                        self.assertFalse(e.calibrated(w.fresh_status(), e.fresh_sample()))
                        self.assertIn("PL 回读", a.active.text())
                        labels = " ".join(event for _, _, event in w.charts.event_lines)
                        self.assertNotIn("PL复位", labels)
                        self.assertNotIn("配置生效", labels)
                        self.assertEqual(w.latest["active_enable"], 7)
                        self.assertEqual(w.latest["cal_samples"], 1024)
                        capture(w, root/"retained.png", "① 旧值仅供核对     ② 一次应用增益并校准零偏",
                                w.reason, w.quick_prep["应用采样参数"])
                    print("PASS independent lamp step; no stale calibration/window", flush=True)
                    self.assertFalse(a.columns[4][0].isChecked() or a.columns[4][1].text())
                    base = 15 if ch4 else 7
                    if ch4:
                        a.columns[3][0].setChecked(True)
                        a.columns[3][1].setText("0")
                    if relay == "nominal":
                        until(w.quick_prep["应用采样参数"].isEnabled)
                        capture(w, root/"apply.png", "一次确认 · 增益生效后自动开始三相零偏校准",
                                w.quick_prep["应用采样参数"], stage="E4-3A")
                    self.apply_and_zero(w, board, samples, traffic, confirm, w.quick_prep["应用采样参数"], base)
                    samples()
                    self.assertEqual(w.latest["adc_lanes"][4]["raw"], 3656)
                    self.assertEqual(w.latest["e4"]["state"], 1)
                    self.assertFalse(w.latest["reference_permitted"])
                    self.assertEqual(w.latest["cal_samples"], 1024)
                    self.assertEqual(w.latest["current_sum_a"], 0)
                    self.assertFalse(w.actions[Action.ARM].isEnabled() or w.actions[Action.CLEAR].isEnabled())
                    self.assertFalse(a.zero.isEnabled() or w.quick_prep["三相零点校准"].isEnabled())
                    self.assertTrue(e.calibrated(w.fresh_status(), e.fresh_sample()))
                    self.assertTrue(a.apply.isEnabled())
                    self.assertIn("CH5", w.reason.text())
                    if delivery:
                        if source:
                            self.assertEqual(bool(w.trend_file), delivery == "recorded")
                            self.assertTrue(a.bus.pending_checked)
                            self.assertFalse(any(x["verb"] == "an706-bus" for x in traffic))
                            print("CH5 source", delivery, source, a.bus.persist.text(), flush=True)
                            if source == "mismatch":
                                self.assertFalse(a.bus.draft or e.apply_bus.isEnabled() or any(a.bus.windows))
                                return
                            self.assertIn("P3.json" if source == "pending" else "模拟-01", a.bus.persist.text())
                        return self.check_delivery(w, board, traffic, replies, confirm, samples, phase_offset,
                                                   new_trend, delivery, source)
                    if relay:
                        self.relay_cycles(w, board, samples, phase_offset, root, traffic, confirm, relay)
                        break
                    if bus:
                        self.assertTrue(w.actions[Action.END].isHidden())
                        before = a.applied
                        form = a.bus
                        e.bus_link.click()
                        form.measurement.setCurrentIndex(0)  # Synthetic direct DCIN1+ observations.
                        if not fractional:
                            phase_offset(12)  # +125 mA sum during CH5 window collection.
                        # Read synthetic windows from the real PC trend. The in-process
                        # fixture has a known origin of 2048 and a nominal Q24 slope.
                        for i, mv in enumerate((0, 25000, 46875)):
                            with board.lock:
                                lib.fixture_e4_bus(mv)
                            samples(6)
                            w.charts.show_rows(w.timeline.rows, 10)
                            w.charts.positions[:] = [len(w.charts.rows)-4, len(w.charts.rows)-1]
                            form.inputs[i][0].setText(str(mv/1000))
                            form.take[i].click()
                            self.assertIsNotNone(form.windows[i], form.result.text())
                            self.assertEqual(form.windows[i]["n"], 4)
                            self.assertFalse(form.windows[i]["reasons"], form.summaries[i].text())
                            if i == 1:
                                form.zero.setChecked(True)
                                form.compute.click()
                                self.assertIn("待独立复核", form.result.text())
                                self.assertIsNone(form.draft)
                        with board.lock:
                            lib.fixture_e4_bus(0)
                        samples(3)
                        self.assertTrue(form.zero.isChecked())
                        form.reviewed.setChecked(True)
                        form.compute.click()
                        self.assertIsNotNone(form.draft, (form.result.text(), form.calculation.text()))
                        self.assertEqual(form.draft["gain_q24"], 51200)
                        self.assertEqual(form.draft["bias_q16"], 6586368 if fractional else 2048 << 16)
                        if fractional:
                            self.fractional_cycles(w, base, traffic, confirm, samples)
                            break
                        form.apply.click()
                        self.assertIsNotNone(e.pending)
                        form.inputs[1][0].setText("25.01")
                        self.assertIsNone(e.pending)
                        self.assertIsNone(form.draft)
                        e.confirm.click()
                        self.assertIsNone(form.windows[1])
                        # A hand-typed count can be previewed, never approved.
                        form.inputs[1][1].setText("10240")
                        form.compute.click()
                        self.assertIn("51220", form.calculation.text())
                        self.assertIn("量化复核", form.calculation.text())
                        form.reviewed.click()
                        self.assertIn("缺少同窗数据", form.result.text())
                        self.assertFalse(form.apply.isEnabled())
                        samples(2)
                        self.assertFalse(any(x["verb"] == "an706-bus" for x in traffic))
                        form.inputs[1][0].setText("25")
                        with board.lock:
                            lib.fixture_e4_bus(25000)
                        samples(6)
                        form.collect[1].click()
                        self.assertIsNotNone(form.windows[1], form.result.text())
                        with board.lock:
                            lib.fixture_e4_bus(0)
                        samples(3)
                        # After zero-offset acceptance, the sum remains diagnostic
                        # through CH5 confirmation, precharge, motion and exit.
                        for k, active in enumerate((True, False, True), 1):
                            w.nav[1].click()
                            w.device.select(1)
                            samples(2)
                            if active:
                                form.reviewed.setChecked(True)
                                form.compute.click()
                                self.assertIsNotNone(form.draft, form.result.text())
                            button = form.apply if active else form.revoke
                            until(button.isEnabled)
                            button.click()
                            self.assertIsNotNone(e.pending)
                            phase_offset(-19 if active else 12)  # −198 or +125 mA.
                            samples(2)
                            self.assertTrue(e.pending and e.confirm.isEnabled())
                            if active:
                                self.assertIsNotNone(form.draft)
                            self.assertEqual(sum(x["verb"] == "an706-bus" for x in traffic), k - 1)
                            e.confirm.click()
                            e.confirm.click()  # A second click cannot resend the request.
                            mask = base | (16 if active else 0)
                            until(lambda: a.operation is None and a.applied and a.applied.mask == mask)
                            samples()
                            self.assertIsNone(form.draft)
                            self.assertEqual(sum(x["verb"] == "an706-bus" for x in traffic), k)
                            self.assertEqual(a.applied.biases[:4], before.biases[:4])
                            self.assertEqual(a.applied.cal_version, before.cal_version)
                            self.assertEqual(w.latest["cal_samples"], 1024)
                            self.assertEqual(w.latest["vdc_v"], 0.0 if active else None)
                            self.assertEqual(bool(w.latest["valid_mask"] & 16), active)
                            lane = w.latest["adc_lanes"][4]
                            self.assertEqual(lane["active_version"], a.applied.bus_version)
                            self.assertEqual(lane["sample_version"], a.applied.bus_version)
                            self.assertEqual(lane["bias_q16"], 2048 << 16 if active else 0)
                            self.assertFalse(w.actions[Action.PREPARE].isEnabled())
                            print("PASS CH5", a.applied.mask, a.applied.bus_version, a.applied.biases, flush=True)
                        phase_offset(12 if power else 0)
                        w.nav[1].click()
                        w.device.select(1)
                        from PySide6.QtWidgets import QScrollArea
                        area = form.parentWidget()
                        while area and not isinstance(area, QScrollArea):
                            area = area.parentWidget()
                        if area:
                            area.ensureWidgetVisible(form.apply)
                        samples(2)
                        capture(w, root/"bus.png", "CH5 独立标定 · 模拟零窗与第三点 · 三相资格保留", form.readback, form.apply)
                        w.nav[0].click()
                        confirm(w.quick_prep["确认行程零点"])
                        until(lambda: w.fresh_status() and w.control["e4"]["flags"] & 4)
                        until(w.actions[Action.PREPARE].isEnabled)
                        self.assertTrue(w.actions[Action.END].isHidden())
                        if normal_end:
                            confirm(w.actions[Action.PREPARE])
                            until(lambda: w.control["e4"]["state"] == w.latest["e4"]["state"] == 3)
                            if power:
                                self.power_sequence(w, board, traffic, replies, phase_offset, samples)
                            self.assertTrue(w.actions[Action.STOP].isEnabled())
                            until(w.actions[Action.END].isEnabled)
                            w.actions[Action.END].click()
                            until(lambda: a.stop_check and a.stop_check.closed)
                            check = a.stop_check.record
                            self.assertEqual(check["result"], "passed", check)
                            self.assertEqual(check["operation"], "END")
                            self.assertEqual(check["receipt"], replies[check["request"]["id"]])
                            until(lambda: w.control["e4"]["state"] == w.latest["e4"]["state"] == 0)
                            self.assertFalse(a.applied or e.lamp_checked)
                            self.assertIn("保持连接", w.reason.text())
                            self.assertIn("断开重连", w.reason.text())
                            capture(w, root/"idle.png", "正常结束后的新回读 · 区分供电连续与仅驱动板重新上电", w.reason)
                            confirm(w.quick_prep["开启编码器反馈"])
                            until(lambda: e.lamp.isEnabled() and w.latest["e4"]["healthy"] == 100)
                            self.assertFalse(a.apply.isEnabled() or reset.isEnabled())
                            e.lamp.click()
                            self.assertIn("持续供电", e.prompt.text())
                            capture(w, root/"lamp2.png", "第二轮 · 人工确认供电连续及灯态", e.prompt)
                            if not e.pending:
                                e.lamp.click()
                            e.confirm.click()
                            until(a.apply.isEnabled)
                            self.apply_and_zero(w, board, samples, traffic, confirm, w.quick_prep["应用采样参数"])
                            self.assertEqual(lib.fixture_e4_resets(), 1)
                            self.assertEqual(lib.fixture_e4_power_requests(), 2 if power else 0)
                            actions = [row["action"] for row in traffic if row["verb"] == "command"]
                            self.assertEqual(actions.count(Action.END), 1)
                            self.assertEqual(actions.count(Action.STOP), 0)
                            self.assertEqual(actions.count(Action.CAUSE_CLEARED), 1)
                            self.assertEqual(actions.count(Action.LAMP), 2)
                            self.assertEqual(sum(row["verb"] == "an706-config" for row in traffic), 2)
                            self.assertEqual((w.identity["boot"], w.identity["net_boot"]), boots)
                            selected = [dict(request=row, reply=replies[row["id"]]) for row in traffic
                                        if row["verb"] in ("command", "qep-feedback", "an706-config") or
                                        row["id"] in (check["fresh_status"]["id"], check["fresh_sample"]["id"])]
                            (root/"end.json").write_text(json.dumps(dict(check=check, selected=selected, latest=w.latest),
                                                                   indent=1, ensure_ascii=False), encoding="utf8")
                            print("PASS Qt+C END=1 STOP=0 resets=1/0 lamp=2 configs=2", boots, "healthy", w.latest["e4"]["healthy"])
                            w.stop_trend_button.click()
                            until(lambda: not w.library.jobs.pending)
                            record = json.loads((path.parent/"experiment.json").read_bytes())
                            self.assertEqual(record["e42"]["stop_checks"][0]["result"], "passed")
                            if power:
                                rows = csv_rows(path)
                                # ENCON and shutdown transitions can fit between two PC polls.
                                for stage in (3, 4, 5, 7, 8, 9):
                                    currents = [float(r["current_sum_a [A]"]) for r in rows if r["e4_state"] == str(stage)]
                                    self.assertGreater(max(currents), .1, stage)
                                    self.assertLess(min(currents), -.1, stage)
                                self.assertFalse(any(int(r["e4_first_reason"] or 0) for r in rows))
                            break
                        if ch4:
                            form.reviewed.setChecked(True)
                            form.compute.click()
                            form.apply.click()
                            self.assertIsNotNone(e.pending)
                        else:
                            self.assertIn("已应用", form.result.text())
                        w.actions[Action.STOP].click()
                        until(lambda: a.operation is None and a.stop_check and a.stop_check.result == "passed")
                        w.go_task(1)
                        w.nav[0].click()
                        w.go_task(1)
                        samples(2)
                        print("STOP status", form.result.text(), form.readback.text())
                        self.assertIn("本轮待核", form.result.text())
                        self.assertIn("本轮待核", form.readback.text())
                        self.assertNotIn("待回执", form.result.text())
                        self.assertNotIn("已应用", form.result.text())
                        self.assertFalse(e.pending or form.draft or form.apply.isEnabled() or form.revoke.isEnabled())
                        self.assertEqual(sum(x["verb"] == "an706-bus" for x in traffic), 3)
                        w.stop_trend_button.click()
                        until(lambda: not w.library.jobs.pending)
                        record = json.loads((path.parent/"experiment.json").read_bytes())
                        origins = [m["origin"] for m in record["e42"]["phase_windows"]]
                        self.assertEqual(origins, ["配置生效","校准生效","CH5 更新","CH5 撤销","CH5 更新"])
                        self.assertEqual(record["e42"]["phase_windows"][-1]["ch5"]["gain_q24"],51200)
                        report = record["e42"]
                        self.assertEqual([m["mask"] for m in report["phase_windows"][-3:]], [base+16, base, base+16])
                        previews = [x["preview"] for x in report["events"] if x["kind"] == "ch5_preview"]
                        self.assertTrue(any(not v["eligible"] and v["gain_q24"] == 51220 for v in previews))
                        receipts = [x for x in report["events"] if x.get("operation") == "an706-bus"]
                        self.assertEqual([x["mask"] for x in receipts], [base+16, base, base+16])
                        requests = [x for x in report["events"] if x["kind"] == "ch5_request"]
                        self.assertEqual([x["id"] for x in requests], [x["id"] for x in receipts])
                        self.assertEqual([x["gain_q24"] for x in requests], [51200, 0, 51200])
                        rows = csv_rows(path)
                        for slot, ack in zip(report["phase_windows"][-3:], receipts):
                            self.assertEqual(slot["bus_version"], ack["version"])
                            sign = -1 if slot["mask"] & 16 else 1
                            self.assertTrue(any(r["e4_bus_version"] == str(ack["version"]) and
                                                r["e4_first_reason"] == "0" and
                                                sign * float(r["current_sum_a [A]"]) > 0.1 for r in rows))
                            self.assertGreaterEqual(slot["first_tick"]-ack["receipt_tick"], 10000)
                            if slot["mask"] & 16:
                                self.assertEqual(len(slot["ch5"]["windows"]), 3)
                                self.assertTrue(slot["ch5"]["eligible"])
                        w.nav[2].click()
                        w.records.open_record(path)
                        until(lambda: w.records.raw_path == path and w.records.csv_job is None)
                        marks = [key[2] for key in w.records.charts.event_lines]
                        self.assertEqual(sum("CH5 更新" in text for text in marks), 2)
                        self.assertTrue(any("CH5 撤销" in text for text in marks))
                        self.assertFalse(form.draft or form.apply.isEnabled() or a.applied)
                        # Compare against the submitted window, including the original voltage.
                        original = report["phase_windows"][-1]["ch5"]["windows"][0]
                        history = w.records.charts
                        history.positions[:] = [j for j, (_, x) in enumerate(history.rows) if x and
                                                x["tick"] in (original["first_tick"], original["last_tick"])]
                        self.assertEqual(len(history.positions), 2)
                        w.go_task(1)
                        form.origin.setCurrentIndex(1)
                        form.take[0].click()
                        self.assertEqual(form.windows[0], original, form.result.text())
                        self.assertFalse(form.draft or form.apply.isEnabled())
                        print("PASS CH5 events", origins)
                        break
                    if restart:
                        after_path = new_trend("仅重开趋势 · 校准后")
                        self.assertFalse(a.zero.isEnabled())
                        w.pause_draw.click()
                        drawn = w.charts.last_drawn_time
                        samples()
                        self.assertEqual(w.charts.last_drawn_time, drawn)
                        w.nav[2].click()
                        w.records.open_record(path)
                        until(lambda: w.records.raw_path == path and w.records.csv_job is None)
                        samples()
                        self.assertEqual(w.trend_file.path, after_path)
                        self.assertTrue(w.actions[Action.STOP].isEnabled())
                        w.stop_trend_button.click()
                        until(lambda: str(after_path.absolute()) in w.experiments.index and not w.library.jobs.pending)
                        for p, expected in ((path, ["配置生效", "校准生效"]),
                                            (after_path, ["记录前已生效"])):
                            data = json.loads((p.parent/"experiment.json").read_text(encoding="utf-8-sig"))
                            ev = data["e42"]
                            self.assertFalse(ev["stop_checks"])
                            self.assertEqual([x["origin"] for x in ev["phase_windows"]], expected)
                            self.assertEqual([x["origin"] for x in ev["events"] if x["kind"] == "phase_window"], expected)
                            w.records.open_record(p)
                            until(lambda: w.records.raw_path == p and w.records.csv_job is None)
                            labels = [key[2] for key in w.records.charts.event_lines]
                            rows = csv_rows(p)
                            for mark in ("记录前已生效", "配置生效", "校准生效"):
                                self.assertEqual(sum(mark in row["e4_events"] for row in rows), expected.count(mark))
                                self.assertEqual(sum(mark in label for label in labels), expected.count(mark))
                            print("PASS JSON, CSV, replay", p.parent.name, expected, len(rows), flush=True)
                        self.assertEqual(w.latest["e4"]["state"], 1)
                        self.assertTrue(e.calibrated(w.fresh_status(), e.fresh_sample()))
                        w.actions[Action.STOP].click()
                        until(lambda: a.operation is None and a.stop_check and a.stop_check.result == "passed")
                        break
                    if direct:
                        self.assertTrue(e.bus_link.isVisible() and e.bus_link.isEnabled())
                        e.bus_link.click()
                        self.assertFalse(a.bus.details.isChecked())
                        self.assertTrue(a.bus.inputs[0][0].isVisible())
                    else:
                        w.nav[1].click()
                        w.device.select(1)
                    samples(2)
                    capture(w, root/"cal.png", "① 应用增益并校准零偏     ② 核对活动零偏", a.apply, a.active)
                    refresh()
                    w.nav[0].click()
                    samples(2)
                    w.charts.choose((0, 11))
                    samples(2)
                    capture(w, root/"waves.png", "① 已校准采样     ② 三相和真实零值", w.workspace.tuning.table, w.charts)
                    print("PASS 1024 points, sum=0, FEEDBACK, no reference, power actions denied", flush=True)
                    if direct and number == 2:
                        speed_fault_recovery()
                    w.actions[Action.STOP].click()
                    until(lambda: a.operation is None and w.latest["e4"]["state"] == 0 and not w.latest["qep_buffer_requested"])
                    samples()
                    if repower:
                        self.assertEqual(a.stop_check.result, "passed")
                        self.assertIn("断开重连", w.reason.text())
                        w.stop_trend_button.click()
                        until(lambda: not w.library.jobs.pending)
                        w.disconnect_button.click()
                        until(lambda: w.worker is None)
                        with board.lock:
                            lib.fixture_e4_fault(13)
                        w.connect_button.click()
                        until(lambda: w.control and w.latest)
                        self.assertEqual((w.identity["boot"], w.identity["net_boot"]), boots)
                        w.start_trend_button.click()
                        until(lambda: w.trend_file is not None)
                        confirm(w.quick_prep["开启编码器反馈"])
                        until(reset.isEnabled)
                        self.assertFalse(w.control["e4"]["flags"] & 16384)
                        self.assertEqual(w.latest["measurement_fault"], 13)
                        self.assertEqual(lib.fixture_e4_resets(), 1)
                        print("PASS reconnect same boot pair", boots, "code 13, no automatic pulse")
                        confirm(reset)
                        until(lambda: lib.fixture_e4_resets() == 2 and w.control["e4"]["flags"] & 4096)
                        with board.lock:
                            lib.fixture_e4_fault(8)
                            lib.fixture_advance(110, 0)
                        until(e.lamp.isEnabled)
                        self.assertFalse(e.gate.reopen)
                        self.assertFalse(a.apply.isEnabled())
                        confirm(e.lamp)
                        until(a.apply.isEnabled)
                        self.assertEqual(w.latest["e4"]["healthy"], 100)
                        print("PASS simulated driver-only restart, manual resets 1/1, new double high and lamp", flush=True)
                        w.actions[Action.STOP].click()
                        until(lambda: a.stop_check and a.stop_check.result == "passed")
                        w.stop_trend_button.click()
                        until(lambda: not w.library.jobs.pending)
                        break
                    refresh()
                    samples(2)
                    capture(w, root/"stop.png", "① 立即停止     ② 停止趋势，随后到实验记录回看", w.actions[Action.STOP], w.stop_trend_button)
                    w.stop_trend_button.click()
                    key = str(path.absolute())
                    until(lambda: key in w.experiments.index and not w.library.jobs.pending)
                    w.nav[2].click()
                    w.experiments.note.setText("全流程为离线模拟，现场灯态、引脚及仪表均 NOT_RUN")
                    w.experiments.save()
                    w.experiments.open_entry()
                    until(lambda: w.records.raw_path == path and w.records.export.isEnabled())
                    capture(w, root/"records.png", "① 记录现场备注     ② 导出本次记录", w.experiments.note, w.records.export)
                    w.experiments.notes.setCurrentIndex(1)
                    capture(w, root/"params.png", "本次记录的参数快照", w.experiments.params)
                    w.records.export.click()
                    until(lambda: w.experiments.index[key].get("exports") and not w.library.jobs.pending)
                    data = json.loads((path.parent/"experiment.json").read_text(encoding="utf-8-sig"))
                    ev = data["e42"]
                    print("Events", [x["kind"] for x in ev["events"]], flush=True)
                    self.assertEqual({p["stage"] for p in ev["phase_windows"]}, {"before", "after"})
                    self.assertTrue(ev["stop_checks"][-1]["fresh_sample"]["idle_readback"])
                    self.assertTrue(len(ev["diagnostics"]) >= 3)
                    self.assertTrue(all(s["delta"] and not s["delta"]["overruns"] and not s["delta"]["rejects"]
                                        for s in ev["diagnostics"][1:]))
                    self.assertEqual(ev["phase_windows"][-1]["bias_count"], [10813, 10812, 10814])
                    rows = csv_rows(path)
                    self.assertEqual(rows[-1]["e4_state"], "0")
                    self.assertTrue(all(not int(row["e4_drive_status"]) & 31 for row in rows))
                    self.assertTrue(all(row["vdc_v_valid"] == "0" and not row["vdc_v [V]"]
                                        and row["e4_precharged"] == "False" for row in rows))
                    stops = ev["stop_checks"]
                    self.assertEqual(len(stops), 1)
                    for check in stops:
                        self.assertEqual(check["result"], "passed", check)
                        ack, status, point = (check[k] for k in ("receipt", "fresh_status", "fresh_sample"))
                        self.assertEqual(ack["id"], check["request"]["id"])
                        self.assertFalse(status["stop_pending"])
                        self.assertGreater(min(status["r5_frame"], point["r5_frame"]), ack["r5_frame"])
                        self.assertGreaterEqual(point["tick"] - ack["receipt_tick"], 10000)
                        print("STOP", ack["id"], ack["r5_frame"], "pending", ack["stop_pending"], "->",
                              status["r5_frame"], status["stop_pending"], "sample", point["r5_frame"], check["result"])
                    before, after = ev["phase_windows"]
                    self.assertEqual(before["config_version"], after["config_version"])
                    self.assertEqual(before["versions"], [number * 2 - 1] * 3)
                    self.assertEqual(after["versions"], [number * 2] * 3)
                    self.assertEqual(after["cal_samples"], 1024)
                    # Automatic zero starts on the first confirmed configuration sample.
                    self.assertGreaterEqual(before["pc"]["adc_ch1_raw"]["n"], 1)
                    self.assertGreaterEqual(after["pc"]["adc_ch1_raw"]["n"], 2)
                    self.check_feedback_record(ev, rows, direct, number)
                    marks = " ".join(row["e4_events"] for row in rows)
                    self.assertEqual(marks.count("配置生效"), 1)
                    self.assertEqual(marks.count("校准生效"), 1)
                    self.assertEqual(marks.count("停机核对通过"), len(stops))
                    copy = csv_rows(path.parent/data["exports"][-1])
                    self.assertTrue(copy == rows)
                    self.assertEqual(w.experiments.index[key]["e42"], ev)
                    print("PASS STOP status + sample, reopened/exported", len(rows), "samples", len(rows[0]),
                          "columns, config / zero", before["config_version"], after["cal_version"],
                          "reset writes", lib.fixture_e4_resets(), flush=True)
                if direct and not relay:
                    actions = [row["action"] for row in traffic if row["verb"] == "command"]
                    self.assertEqual(actions, [Action.LAMP, Action.STOP, Action.LAMP,
                                               Action.ACK_FAULT, Action.LAMP, Action.STOP])
                    for verb, count in (("qep-feedback", 3), ("an706-config", 2), ("an706-zero", 2)):
                        self.assertEqual(sum(row["verb"] == verb for row in traffic), count)
                disconnect_at = len(traffic)
                w.disconnect_button.click()
                until(lambda: w.worker is None)
                if direct:
                    # The worker sends a separate STOP on a deliberate disconnect.
                    self.assertEqual([r["action"] for r in traffic[disconnect_at:] if r["verb"] == "command"],
                                     [Action.STOP])
                if relay == "nominal":
                    reconnect_at = len(traffic)
                    w.connect_button.click()
                    w.worker.event.connect(lambda topic, data: traffic.append(data) if topic == "traffic" else None)
                    until(lambda: w.control and w.latest)
                    self.assertEqual((w.identity["boot"], w.identity["net_boot"]), boots)
                    tick = w.latest["tick"]
                    until(lambda: w.latest["tick"] != tick)
                    for row in (w.latest, w.control):
                        status = row["e4"]
                        self.assertFalse(status["target"] or status["drive_status"] & 0x5f)
                        self.assertFalse(status["flags"] & (32768 | 32 | 64))
                    self.assertFalse(a.bus.request_relay.isEnabled() or a.bus.confirm_contact.isEnabled())
                    self.assertFalse(any(r["verb"] == "command" for r in traffic[reconnect_at:]))
                    print("PASS same-boot Studio reconnect: no CH5 permission or command replay", flush=True)
                    w.disconnect_button.click()
                    until(lambda: w.worker is None)
                self.assertEqual(lib.fixture_e4_resets(), 0 if direct else 2 if repower else 1)
                self.assertEqual(lib.fixture_e4_power_requests(), 2 if power else 0)
            except Exception:
                print("Failure context", w.notice.text(), a.summary.text(), w.reason.text(), flush=True)
                w.grab().save(str(root/"failure.png"))
                raise
            finally:
                w.close()
                until(lambda: w.worker is None and not w.library.jobs.pending)
                for target, image in w.test_images.items():
                    self.assertTrue(image.save(str(target)))
                w.test_images.clear()
                w.deleteLater()
                QApplication.sendPostedEvents(w, QEvent.Type.DeferredDelete)


if __name__ == "__main__":
    unittest.main()
