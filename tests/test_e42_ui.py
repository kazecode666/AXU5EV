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
        cls.root = ROOT / ".runtime/e4/qt_unified" / uuid.uuid4().hex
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

    def test_review_list(self):
        from PySide6.QtWidgets import QPushButton
        from scripts.motor_control_studio.tuning import DEFAULTS, E4_NAMES, MONITORING
        w = self.window(loop=True)
        def connect():
            w.connect_button.click()
            until(lambda: w.fresh_status() and w.e4.fresh_sample())
            return w.workspace.tuning
        t = connect()
        def tool(tip):
            btn = next(b for b in t.findChildren(QPushButton) if b.toolTip() == tip)
            self.assertTrue(btn.isEnabled())
            btn.click()
        raw = "adc_ch1_raw"
        self.assertEqual(list(t.rows), list(MONITORING))
        t.query.setText(raw)
        t.table.selectRow(t.rows[raw])
        tool("添加选中变量")
        self.assertEqual(t.selected(), raw)
        self.assertNotIn(raw, t.favorites)
        tool("上移")
        moved = list(t.rows)
        self.assertEqual(moved[-2], raw)
        tool("切换收藏")
        self.assertIn(raw, t.favorites)
        tool("切换收藏")
        self.assertEqual(moved, list(t.rows))
        t.table.selectRow(t.rows["ib_a"])
        tool("从监视表移除")
        expected = [k for k in moved if k != "ib_a"]
        self.assertEqual(expected, list(t.rows))
        w.workspace.name.setText("统一 E4 监视")
        w.workspace.save_as()
        w.disconnect_button.click()
        until(lambda: w.worker is None)
        t = connect()
        self.assertEqual(expected, list(t.rows))
        w.close()
        until(lambda: w.worker is None)
        w = self.window(loop=True)
        t = connect()
        w.workspace.activate("统一 E4 监视")
        self.assertEqual(expected, list(t.rows))
        t.table.selectRow(t.rows[raw])
        self.check("list")
        tool("从监视表移除")
        self.assertNotIn(raw,t.rows)
        t.query.setText(raw)
        self.assertIn(raw,t.rows)
        old = w.workspace.snapshot()
        old.pop("experiment")
        old.update(keys=[*DEFAULTS, *MONITORING, *E4_NAMES, raw, "adc_ch5_raw", "e4.ch5"],
                   favorites=["adc_ch5_raw", raw], manual=True, group_name="本次实验")
        w.workspace.restore(old)
        self.assertEqual(set(t.rows), set(MONITORING) | {raw})
        self.assertEqual(len(t.experiment), len(set(t.experiment)))
        self.assertFalse(t.editors)
        for deleted in ("ib_a", "vdc_v"):
            old.update(keys=[k for k in [*DEFAULTS, *MONITORING, *E4_NAMES, "adc_ch5_raw"] if k != deleted],
                       favorites=["adc_ch5_raw", "e4.raw"], manual=False)
            w.workspace.restore(old)
            expected = [k for k in MONITORING if k != deleted]
            self.assertEqual(list(t.rows), expected)
            w.workspace.name.setText("旧版仅删" + deleted)
            w.workspace.save_as()
            w.disconnect_button.click()
            until(lambda: w.worker is None)
            t = connect()
            self.assertEqual(list(t.rows), expected)
            w.close()
            until(lambda: w.worker is None)
            w = self.window(loop=True)
            t = connect()
            self.assertEqual(list(t.rows), expected)
            w.workspace.activate("旧版仅删" + deleted)
            self.assertEqual(list(t.rows), expected)
            t.query.setText(deleted)
            t.table.selectRow(t.rows[deleted])
            tool("添加选中变量")
            self.assertEqual(list(t.rows), expected + [deleted])
            print("PASS legacy deleted", deleted, "upgrade/reconnect/restart/named/re-add")
        w.workspace.restore(dict(old, favorites=["e4.ch5"]))
        self.assertEqual(t.experiment.count("vdc_v"), 1)
        w.workspace.restore(dict(old, keys=["e4.ch5", "ia_a", "vdc_v"], favorites=[], manual=True))
        self.assertEqual(t.experiment, ["ia_a", "vdc_v"])
        w.workspace.restore(dict(old, experiment=[]))
        self.assertEqual(t.experiment, [])
        w.workspace.restore(dict(old, keys=DEFAULTS))
        self.assertEqual(t.experiment, list(MONITORING))
        print("PASS legacy manual=False deletion upgrade, reconnect, restart, named restore and re-add")
        print("PASS +/- star ordering reconnect restart named layout and old aliases",expected)

    def test_review_navigation(self):
        w = self.window(loop=True)
        w.connect_button.click()
        until(lambda: w.fresh_status() and w.e4.fresh_sample())
        before = self.wire.actions()
        for active in (True,False):
            w.e3.switch(active)
            if not active:
                w.refresh_controls()
            for i, item in enumerate(w.conditions):
                w.nav[0].click()
                self.app.processEvents()
                if not w.sections[1].isChecked():
                    w.sections[1].click()
                self.assertTrue(item.isVisible(), item.text())
                item.click()
                n = i if active else i+1
                d = w.device
                self.assertTrue(d.buttons[n].isChecked())
                self.assertIs(d.stack.currentWidget(), d.views[d.e3_sections[n]] if active else d.stack.widget(n))
                print("PASS", "E3" if active else "E4", i, n, d.buttons[n].text().splitlines()[0])
        self.assertEqual(before, self.wire.actions())

    def test_review_diagnostic(self):
        from time import monotonic
        w = self.window()
        d = w.diagnostics
        w.go_task(5)
        def legacy(expected):
            self.assertTrue(d.legacy_adc_widgets)
            self.assertTrue(all(x.isHidden() != expected for x in d.legacy_adc_widgets))
        legacy(False)
        self.check("offline_diag")
        d.set_identity({"hardware_profile":3})
        legacy(False)
        self.assertFalse(d.fields["an706_adc"].isHidden())
        d.clear_session()
        legacy(False)
        d.set_identity({"hardware_profile":2})
        legacy(True)
        d.snapshot, d.source = {}, d.identity
        d.received, d.captured_session, d.clock_time = monotonic(), d.session, "12:00"
        d.clear_session()
        legacy(True)
        self.assertIn("历史", d.stamp.text())
        d.set_identity({"hardware_profile":3})
        legacy(True)
        d.snapshot = None
        d.set_identity({"hardware_profile":3})
        legacy(False)
        self.assertFalse(self.wire.actions())

    def test_review_counter(self):
        w = self.window(loop=True)
        w.connect_button.click()
        until(lambda: w.fresh_status() and w.e4.fresh_sample())
        t = w.workspace.tuning
        t.filter.setCurrentText("控制与联锁")
        def counter():
            t.refresh()
            return t.table.item(t.rows["e4.healthy"], 1).text()
        self.assertEqual(counter(), "未知")
        self.wire.startup_pair = (13, 9)
        w.workspace.drive.ctrl.click()
        w.e4.confirm.click()
        until(w.workspace.drive.reset.isEnabled)
        self.assertEqual(counter(), "0 / 100 帧")
        self.wire.high_frames = 99
        w.workspace.drive.reset.click()
        w.e4.confirm.click()
        until(lambda: counter() == "99 / 100 帧" and w.latest["measurement_fault"] == 8)
        self.assertFalse(w.e4.lamp.isEnabled())
        self.check("healthy99")
        self.wire.high_frames = 100
        until(lambda: counter() == "100 / 100 帧" and w.e4.lamp.isEnabled())
        self.assertNotIn("e4.healthy", t.editors)
        self.check("healthy")
        stamp = w.status_time
        w.status_time -= 2
        self.assertEqual(counter(), "未知")
        w.status_time = stamp
        with patch.dict(w.identity, params="mismatch"):
            self.assertEqual(counter(), "未知")
        w.actions[Action.STOP].click()
        self.assertEqual(counter(), "未知")
        until(lambda: w.control["e4"]["state"] == 0)
        self.assertEqual(counter(), "未知")
        print("PASS fresh 0/99/100, stale, mismatch and STOP")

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
                         ["mbdl4-e4-unified-3", "0x45344107", "0x45345005", "版本匹配"])
        self.assertIn("保护已配置", w.device.system[4].text())
        self.assertNotIn("现场审核", w.device.system[4].text())
        self.assertIn("e4_schema   7", w.device.ids.text())
        w.device.select(0)
        w.device.show_ids.setChecked(True)
        for key in ("a53_commit", "r5_commit", "u_q24", "e4_abi"):
            self.assertIn(f"{key}   {w.identity[key]}", w.device.ids.text())
        self.check("pair")
        w.device.show_ids.setChecked(False)
        w.device.select(1)
        w.device.bus.setChecked(True)
        self.check("gains")
        for i, expected in ((0, "-3.467907 mA/count"), (4, "3.051758 mV/count")):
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
        self.assertTrue(w.e4.pending)
        # A resize under build load may take longer than the live sample
        # lifetime. Never keep or submit a stale ticket to check geometry.
        cancel = w.e4.cancel
        expired = []
        def observe_cancel():
            if w.e4.pending:
                expired.append((not w.fresh_status(), not w.e4.fresh_sample()))
            cancel()
        with patch.object(w.e4, "cancel", observe_cancel):
            w.resize(990, 570)
            self.check()
        if expired:
            print("Resize cancelled ticket (stale status, stale sample)", expired)
            self.assertTrue(any(expired[0]))
            self.assertFalse(self.wire.actions())
            until(lambda: w.e4.fresh_sample() and w.fresh_status() and a.reset.isEnabled())
            a.reset.click()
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

    def test_edit_setpoints(self):
        w = self.window(loop=True)
        w.connect_button.click()
        until(lambda: w.fresh_status() and w.e4.fresh_sample())
        t = w.workspace.tuning
        self.assertTrue(all(btn.isVisible() for btn in w.e4.deck.buttons.values()))
        w.e4.deck.buttons[Mode.CURRENT].click()
        t.filter.setCurrentText("控制给定")
        left, right = w.refs["iq_a"], t.editors["iq_ref_a"]
        def enter(spin, value):
            until(lambda: spin.isVisible() and spin.isEnabled())
            spin.setFocus()
            spin.selectAll()
            for char in value:
                QTest.keyClicks(spin, char)
                w.refresh_controls()
                w.update_shared()
                self.assertTrue(spin.hasFocus())
            self.assertEqual(spin.cleanText(), value)
        enter(left, "-0.12345")
        self.assertEqual(right.value(), -.12345)
        enter(right, "1.2")
        self.assertEqual(left.value(), 1.2)
        enter(left, "-")
        self.assertIn("不完整", w.stage.text())
        w.stage.setFocus()
        self.assertIn("iq_a", w.edits.invalid)
        enter(left, "-1.20001")
        self.assertIn("越界", w.stage.text())
        self.assertEqual(right.cleanText(), "-1.20001")
        right.setFocus()
        self.assertEqual(left.cleanText(), "-1.20001")
        enter(right, "-1.2")
        self.assertEqual(left.value(), -1.2)
        self.assertTrue(left.hasAcceptableInput() and right.hasAcceptableInput())
        self.assertFalse(w.edits.invalid)
        for key in ("id_ref_a", "iq_ref_a", "ud_ref_v", "uq_ref_v"):
            name = t.table.item(t.rows[key], 0).text()
            self.assertGreaterEqual(t.table.columnWidth(0), t.table.fontMetrics().horizontalAdvance(name) + 8, name)
        self.check("current_edit")
        self.assertEqual(w.pause_draw.text(), "暂停显示")
        w.pause_draw.click()
        w.resize(990, 570)
        until(lambda: w.e4.fresh_sample() and w.fresh_status())
        self.visible(w.pause_draw)
        self.assertTrue(w.pause_draw.isChecked())
        self.assertEqual(w.pause_draw.text(), "恢复跟随")
        w.pause_draw.click()
        self.assertEqual(w.pause_draw.text(), "暂停显示")
        enter(left, "0")
        self.assertEqual(right.value(), 0)
        enter(left, "-1.2")
        self.check("current_narrow")
        self.assertEqual(w.width(), 990)
        self.assertEqual(w.draft_values(Mode.CURRENT)["iq_a"], -1.2)
        w.nav[1].click()
        w.nav[0].click()
        w.workspace.restore(w.workspace.snapshot())
        w.e4.deck.buttons[Mode.VOLTAGE].click()
        self.assertFalse(any(w.draft_values(Mode.VOLTAGE).values()))
        enter(w.refs["ud_v"], "-0.5")
        enter(w.refs["uq_v"], "0.5")
        self.assertEqual(w.draft_values(Mode.VOLTAGE), dict(ud_v=-.5, uq_v=.5, fine_phase_rad=0))
        self.assertFalse(self.wire.actions())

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
