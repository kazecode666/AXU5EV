"""PR 108 §10. Real widgets, isolated settings, simulated transport only."""
import os
from pathlib import Path
import unittest
from unittest.mock import patch
import uuid

from test_e4_studio import (Action, QApplication, Mode, QFontDatabase, QSettings, ROOT, Studio,
                            Wire, parameters, style, until)
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from scripts.motor_control_studio.charts import PLOT_PANELS
from scripts.motor_control_studio.style import configure_scale
from scripts.motor_control_studio.telemetry import TrendCsv, display_value


class Interface(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = ROOT / ".runtime/e4/app3" / uuid.uuid4().hex
        cls.root.mkdir(parents=True)
        print("Output", cls.root)
        settings = QSettings(str(cls.root / "scale.ini"), QSettings.Format.IniFormat)
        settings.setValue("uiScale", int(os.environ.get("STUDIO_TEST_SCALE", "100")))
        configure_scale(settings)
        cls.app = QApplication.instance() or QApplication([])
        if Path("C:/Windows/Fonts/msyh.ttc").is_file():
            QFontDatabase.addApplicationFont("C:/Windows/Fonts/msyh.ttc")
        style(cls.app)
        print("Studio scale", settings.value("uiScale"), "DPR", cls.app.devicePixelRatio())

    def setUp(self):
        self.images = {}
        self.addCleanup(self.save)
        self.settings = QSettings(str(self.root / (self._testMethodName + ".ini")), QSettings.Format.IniFormat)
        self.settings.setValue("experimentRoot", str(self.root / self._testMethodName))
        self.wire = Wire(parameters.load_config(ROOT / "scripts/motor_control_studio/e4_motor.json"))
        for mock in (patch("socket.create_connection", side_effect=self.wire.connect),
                     patch("scripts.motor_control_studio.window.QSettings", return_value=self.settings),
                     patch("scripts.motor_control_studio.panels.Candidate.load", side_effect=AssertionError)):
            mock.start()
            self.addCleanup(mock.stop)

    def window(self, loop=False):
        w = self.w = Studio("127.0.0.1", 5002, demo_port=5002) if loop else Studio()
        self.addCleanup(self.close_window)
        w.resize(1710, 1020)
        w.show()
        self.assertEqual(w.windowTitle(), "AXU5EV Motor Control Studio")
        return w

    def close_window(self):
        self.w.close()
        until(lambda: self.w.worker is None and not self.w.library.jobs.pending)

    def save(self):
        for name, image in self.images.items():
            self.assertTrue(image.save(str(self.root / (name + ".png"))))

    def visible(self, item):
        w = self.w
        self.assertTrue(item.isVisible(), item.text())
        self.assertTrue(w.rect().contains(item.mapTo(w, item.rect().bottomRight())), item.text())
        self.assertIs(w.childAt(item.mapTo(w, item.rect().center())), item)

    def check(self, name=None):
        w = self.w
        w.update_shared()
        for _ in range(3):
            self.app.processEvents()
        stop = w.actions[Action.STOP]
        self.visible(stop)
        if w.identity:
            self.assertTrue(stop.isEnabled())
        if name:
            self.images[name] = w.grab()
            print(name, w.size().toTuple(), "STOP", stop.mapTo(w, stop.rect().topLeft()).toTuple())

    def test_offline(self):
        w = self.window()
        for i in range(3):
            w.nav[i].click()
            self.check(f"offline{i}")
            self.assertFalse(w.identity or w.worker or self.wire.requests)
        self.assertTrue(w.legacy_setup.isHidden())
        self.assertEqual(w.experiments.values.text(), "")
        self.assertTrue(all("—" in p.text() for p in w.workspace.drive.pins))
        self.assertEqual(w.device.saved_task(), 0)
        w.settings.remove("deviceTask")
        w.settings.setValue("task", 1)
        self.assertEqual(w.device.saved_task(), 2)

    def test_controls(self):
        w = self.window(loop=True)
        w.connect_button.click()
        until(lambda: w.fresh_status() and w.e4.fresh_sample())
        a = w.workspace.drive
        self.assertIs(a.ctrl, w.quick_prep["开启编码器反馈"])
        self.assertFalse(w.actions[Action.RELAY].isEnabled() or w.actions[Action.ENABLE].isEnabled())
        self.assertFalse(w.mode.isVisible())
        t = w.workspace.tuning
        t.filter.setCurrentText("控制器参数")
        self.assertTrue(t.rows and not t.editors and t.table.isColumnHidden(2))
        self.assertEqual(t.source.text(), "本地参数 · 版本匹配")
        self.check("controller")
        t.query.setText("Udc")
        self.assertTrue({"udc", "vdc_v"}.issubset(t.rows))
        t.query.clear()
        t.filter.setCurrentText("只看可编辑量")
        self.assertFalse(t.rows or t.editors)
        t.filter.setCurrentIndex(0)
        w.workspace.fold(0)
        self.check()
        w.workspace.fold(0)
        w.workspace.maximize()
        self.check()
        w.workspace.maximize()
        w.nav[1].click()
        for i, button in enumerate(w.device.buttons):
            button.click()
            self.check("task" + str(i))
            self.assertEqual(w.device.stack.currentIndex(), i)
        self.assertEqual([s.text() for s in w.device.system[:4]],
                         ["mbdl4-e4-2", "0x45344103", "0x45345001", "版本匹配"])
        self.assertIn("禁止驱动", w.device.system[4].text())
        self.assertIn("e4_schema   2", w.device.ids.text())
        w.device.select(1)
        w.device.bus.setChecked(True)
        self.check("gains")
        for i, expected in ((0, "3.467907 mA/count"), (4, "3.051758 mV/count")):
            view = w.an706_panel.gain_views[i].currentWidget()
            self.assertEqual(view.text(), expected)
            self.assertIn(w.an706_panel.columns[i][2].text(), view.toolTip())
            self.assertIn("Q24", view.toolTip())
        w.device.bus.setChecked(False)
        w.nav[2].click()
        self.check()
        w.nav[0].click()
        self.wire.startup_pair = (13, 37)
        until(lambda: a.ctrl.isEnabled() and w.fresh_status() and w.e4.fresh_sample())
        a.ctrl.click()
        w.e4.confirm.click()
        until(lambda: a.reset.isEnabled() and w.fresh_status() and w.e4.fresh_sample())
        w.nav[1].click()
        w.device.select(2)
        self.check("encoder")
        w.nav[0].click()
        until(lambda: w.e4.fresh_sample() and a.reset.isEnabled())
        received = w.monitor.received
        w.monitor.received -= 1
        a.refresh("未知")
        self.assertTrue(all("—" in p.text() for p in a.pins))
        w.monitor.received = received
        until(lambda: w.e4.fresh_sample() and w.fresh_status() and a.reset.isEnabled())
        a.reset.click()
        self.check("reset")
        self.assertEqual([p.text() for p in a.pins], ["ERRI 低", "ERRU 高"])
        self.assertEqual(a.quick[Action.CAUSE_CLEARED][1].text(), "待确认")
        w.resize(990, 570)
        self.check("narrow")
        self.assertEqual(w.size().toTuple(), (990, 570))
        self.visible(w.e4.confirm)
        self.visible(a.reset)
        self.assertTrue(w.e4.pending)
        QTest.mouseClick(w.actions[Action.STOP], Qt.MouseButton.LeftButton)
        until(lambda: Action.STOP in self.wire.actions() and w.control["e4"]["state"] == 0)
        self.assertFalse(w.e4.pending)
        self.assertEqual(self.wire.actions(), [Action.STOP])
        w.nav[1].click()
        w.device.select(1)
        self.check("small_adc")
        w.disconnect_button.click()
        until(lambda: w.worker is None)
        w.connect_button.click()
        until(lambda: w.fresh_status() and w.e4.fresh_sample())
        self.check("reconnect")
        self.assertFalse(w.e4.pending or w.accepted_selection or w.latest["qep_buffer_requested"])
        self.assertEqual(sum(v == "qep-feedback" for v, *_ in self.wire.requests), 1)
        self.assertNotIn(Action.CAUSE_CLEARED, self.wire.actions())

    def test_archived_waveforms(self):
        w = self.window()
        w.nav[2].click()
        e = w.experiments
        base = ROOT / "verification/experiment"
        trend = base / "e4/studio/cycle/trend.csv"
        trace = base / "an706_board_feedback/20261208/raw/corrected/AN706_MBDL4_PowerOn_Raw_Fixed_Trace.ndjson"
        for path, title in ((trend, "PC 趋势"), (trace, "控制器高速采集")):
            original = path.read_bytes()
            w.records.open_record(path)
            until(lambda: w.records.csv_job is None)
            self.assertEqual(e.selected(), str(path), w.notice.text())
            e.refresh_footer()
            self.assertIs(e.stack.currentWidget(), w.records)
            self.assertIn(title, e.heading.text())
            self.assertTrue(w.records.charts.rows)
            self.assertFalse(w.monitor.isVisible())
            self.assertEqual(original, path.read_bytes())
            print("Unchanged", path.name, len(original), e.heading.text())
            e.list.currentItem().setCheckState(Qt.CheckState.Checked)
        e.start_compare()
        self.assertIn("同类记录", w.notice.text())
        self.assertIs(e.stack.currentWidget(), w.records)

    def test_history_and_validity(self):
        w = self.window()
        c = w.charts
        c.choose((2, 14))
        self.assertEqual(c.indices, (2, 14))
        line = PLOT_PANELS[14][2][0]
        row = dict(groups=1, position_valid=True, reference_permitted=True, mode=Mode.POSITION,
                   position_ref_mm=2., position_mm=2.)
        self.assertEqual(display_value(row, line), 0)
        self.assertEqual(display_value(dict(row, position_mm=1.), line), 1.)
        for field in ("reference_permitted", "position_valid", "groups", "mode"):
            self.assertIsNone(display_value(dict(row, **{field: False}), line))
        w.nav[2].click()
        e, r = w.experiments, w.records
        for name, amp in (("first", 0), ("second", 2)):
            path = self.root / (name + ".csv")
            writer = TrendCsv(path)
            for i in range(8):
                writer.append(dict(tick=i*5000000, sample_id=i*500000, groups=2, current_valid=True,
                                   ia_a=amp, ib_a=-amp, ic_a=0, speed_valid=False, position_valid=False))
            writer.close()
            r.open_record(path)
            until(lambda: r.csv_job is None)
        r.charts.place(.2)
        e.refresh_footer()
        self.assertIn("历史游标", e.values.text())
        self.assertFalse(w.monitor.isVisible())
        self.assertIn("second", e.heading.text())
        e.list.setCurrentRow(1)
        e.refresh_footer()
        self.assertIs(e.stack.currentWidget(), e.blank)
        self.assertFalse(e.values.text())
        self.assertIn("电机  未知", e.overview.toPlainText())
        e.open_entry()
        e.list.setCurrentRow(0)
        self.assertIsNone(r.csv_job)
        self.assertIn("second", e.heading.text())
        e.list.setCurrentRow(1)
        e.open_entry()
        until(lambda: r.csv_job is None)
        e.refresh_footer()
        self.assertIn("first", e.heading.text())
        self.assertIn("最小 0", e.values.text())
        e.realtime.click()
        self.assertTrue(w.monitor.isVisible())
        e.realtime.click()
        w.resize(990, 570)
        self.check("small_history")
        e.query.setText("no-match")
        self.assertFalse(e.values.text())
        self.assertIs(e.stack.currentWidget(), e.blank)


if __name__ == "__main__":
    unittest.main()
