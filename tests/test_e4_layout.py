"""Real Studio widgets and menus. Only the transport and settings are isolated."""
import csv
import json
import math
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QApplication, QDoubleSpinBox, QFileDialog, QMenu
from shiboken6 import isValid

import test_e4_studio as fixtures
from test_e46_scope import wheel
from test_motor_control_studio import Mode, until
from scripts.motor_control_studio.charts import PRESETS
from scripts.motor_control_studio.trend_reader import locate_tick

SPEED = (3, 2, 12)
VISIBLE = ({"speed_mm_s", "speed_ref_mm_s", "adopted_speed_mm_s"},
           {"position_mm"}, {"iq_a", "iq_ref_a"})


def item(menu, name):
    match, = (a for a in menu.actions() if a.text() == name)
    return match


class Layout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.E4Studio.setUpClass()
        cls.root = fixtures.E4Studio.root

    def launch(self):
        self.ui = fixtures.E4Studio()
        self.ui._testMethodName = self._testMethodName
        self.addCleanup(self.ui.doCleanups)
        self.w, self.wire = self.ui.setup_ui(False)
        self.c, self.ws = self.w.charts, self.w.workspace
        self.wire.phase = 8
        self.wire.aligned = self.wire.charge = self.wire.contact = True
        self.ui.phase(8)
        until(lambda: len(self.c.rows) >= 3)

    def picture(self, name, widget=None):
        QTest.qWait(80)
        self.assertTrue((widget or self.w).grab().save(str(self.root / (name+".png"))))

    def reopen(self, capture=False):
        m = self.ws.plot_menu
        m.popup(QPoint(60, 100))
        QApplication.processEvents()
        panels = [a.menu() for a in m.actions() if a.text().startswith("图 ")]
        self.assertEqual(len(panels), len(self.c.indices), [a.text() for a in m.actions()])
        self.assertIs(item(m, "当前视野统计"), self.c.stats_action)
        self.assertTrue(item(m, "均分高度").isEnabled())
        if capture:
            self.picture("reopened", m)
        m.hide()
        return panels

    def toggle_context(self, chart):
        # Enter the real nested QMenu event loop, including deferred teardown.
        seen = []
        def toggle():
            menu = QApplication.activePopupWidget()
            if isinstance(menu, QMenu):
                try:
                    action = item(menu, "当前视野统计")
                    seen.append(action)
                    action.trigger()
                finally:
                    menu.close()
        QTimer.singleShot(30, toggle)
        chart.context(3, QPoint())
        self.assertEqual(seen, [chart.stats_action])

    def test_menus(self):
        self.launch()
        w, c, ws = self.w, self.c, self.ws
        w.e4.deck.buttons[Mode.SPEED].click()
        c.choose((3, 12, 1))
        c.add_signal("position_mm")
        self.assertEqual(c.indices, (3, 12, 1, 2))
        stats = c.stats_action
        print("stats parent", type(stats.parent()).__name__, flush=True)
        before = self.wire.actions()
        self.picture("before")
        item(self.reopen()[3], "上移").trigger()
        self.assertEqual(c.indices, (3, 12, 2, 1))
        self.picture("first")
        panels = self.reopen(capture=True)
        item(panels[2], "上移").trigger()
        self.assertEqual(c.indices, (3, 2, 12, 1))
        self.picture("second")
        self.assertIs(stats.parent(), c)
        print("4 -> 3 -> 2", c.indices, flush=True)
        spy = QSignalSpy(stats.toggled)
        for i in range(10):
            self.reopen()
            signal = c.signal_button.menu()
            signal.popup(QPoint(10, 20))
            self.assertIs(item(signal, "当前视野统计"), stats)
            signal.hide()
            stats.trigger()
            self.assertEqual(c.stats_bar.isHidden(), not stats.isChecked())
            self.toggle_context(c)
            QApplication.sendPostedEvents(None, fixtures.QEvent.Type.DeferredDelete)
            self.assertTrue(isValid(stats))
            self.assertEqual(spy.count(), 2*i+2)
        print("reopen 10, toggles", spy.count(), flush=True)
        wheel(c.plots[3])
        span = c.window
        until(lambda: c.follow and len(c.rows) > 4)
        w.pause_draw.click()
        c.place(c.x[-3])
        c.place(c.x[-1])
        points, bounds = list(c.positions), c.synced_x
        c.set_color("position_mm", "#007B74")
        c.pick_channel("id_ref_a", False)
        def axes():
            dialog = QApplication.activeModalWidget()
            fields = dialog.findChildren(QDoubleSpinBox)
            fields[2].setValue(-7)
            fields[3].setValue(9)
            dialog.accept()
        manual = item(self.reopen()[1], "手动设置轴限…")
        QTimer.singleShot(30, axes)
        manual.trigger()
        weights = list(ws.weights)
        item(self.reopen()[1], "上移").trigger()
        self.assertEqual(c.indices, (2, 3, 12, 1))
        self.assertEqual(c.plots[2].viewRange()[1], [-7., 9.])
        self.assertEqual(c.synced_x, bounds)
        self.assertEqual(c.positions, points)
        self.assertEqual(c.window, span)
        self.assertEqual(c.colors["position_mm"], "#007B74")
        self.assertFalse(c.curves["id_ref_a"].isVisible())
        self.assertEqual(ws.weights, weights)
        item(self.reopen()[0], "纵轴自动缩放").trigger()
        self.assertTrue(c.plots[2].getViewBox().autoRangeEnabled()[1])
        for expected in (2, None):
            item(self.reopen()[0], "最大化 / 还原").trigger()
            self.assertEqual(c.solo, expected)
        item(self.reopen()[0], "移除子图").trigger()
        self.assertNotIn(2, c.indices)
        c.add_signal("position_mm")
        self.assertEqual(c.indices, (3, 12, 1, 2))
        self.reopen()
        item(ws.plot_menu, "均分高度").trigger()
        self.assertLessEqual(max(c.heights())-min(c.heights()), 2)
        png = self.root/"export.png"
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(png), "PNG")):
            item(ws.plot_menu, "导出当前视野…").trigger()
        self.assertTrue(png.read_bytes().startswith(b"\x89PNG"))
        self.assertEqual(self.wire.actions(), before)
        self.assertTrue(w.pause_draw.isChecked())
        w.pause_draw.click()
        until(lambda: c.follow and c.last_drawn_time > bounds[1])

    def assert_speed(self, c):
        self.assertEqual(c.indices, SPEED)
        self.assertIn("相对位置 · 本次反馈起点", c.plots[2].plotItem.titleLabel.text)
        for i, keys in zip(SPEED, VISIBLE):
            self.assertEqual({k for _, k, *_ in c.series[i] if c.curves[k].isVisible()}, keys)
            self.assertEqual({k for _, k, *_ in c.series[i] if c.channels[k].isChecked()}, keys)
            self.assertEqual(len(c.legends[i].items), len(keys))
            self.assertEqual(c.plots[i].viewRange()[0], c.plots[3].viewRange()[0])
            for k in keys:
                curve = c.curves[k]
                self.assertIsNotNone(c.legends[i].getLabel(curve))
                self.assertEqual(sum(curve in p.listDataItems() for p in c.plots), 1)
                expected = Qt.PenStyle.DashLine if "ref" in k or "adopted" in k else Qt.PenStyle.SolidLine
                self.assertEqual(curve.opts["pen"].style(), expected)
        self.assertFalse(c.channels["id_a"].isChecked() or c.channels["id_ref_a"].isChecked())

    def test_speed(self):
        self.launch()
        w, c = self.w, self.c
        original = dict(c.curves)
        deck = w.e4.deck
        for entry in ("mode", "button", "menu"):
            c.choose((1, 12))
            for k in ("iq_a", "iq_ref_a"):
                c.pick_channel(k, False)
            self.assertNotIn(12, c.indices)
            if entry == "mode":
                deck.buttons[Mode.SPEED].click()
            elif entry == "button":
                until(deck.wave.isEnabled)
                deck.wave.click()
            else:
                item(c.signal_button.menu(), "速度响应").trigger()
            self.assert_speed(c)
            print(entry, c.indices, "iq restored", flush=True)
        self.picture("speed")
        for k in ("id_a","id_ref_a","position_ref_mm","adopted_position_mm",
                  "v_plan_mm_s","position_loop_speed_ref_mm_s"):
            c.add_signal(k)
            self.assertTrue(c.curves[k].isVisible())
        for _, indices in PRESETS:
            c.presets[indices].trigger()
            self.assertEqual(c.indices, indices)
            self.assertEqual(c.curves, original)
        self.assertFalse(self.wire.actions())

    @unittest.skipUnless(os.environ.get("E4_LOCAL_LAYOUT"), "read-only user layout snapshot")
    def test_local_layout(self):
        self.launch()
        data = json.loads(Path(os.environ["E4_LOCAL_LAYOUT"]).read_bytes())
        self.ws.restore(data)
        for name in ("indices", "visible", "targets", "widths", "colors"):
            self.assertEqual(self.ws.snapshot()[name], data[name])
        self.reopen()
        self.assertFalse(self.wire.actions())

    def test_restore(self):
        self.launch()
        c, ws = self.c, self.ws
        c.choose((3, 12, 1))
        c.pick_channel("iq_ref_a", False)
        c.route("ia_a", 12)
        ws.name.setText("原速度")
        ws.save_as()
        old = ws.snapshot()
        c.choose(SPEED)
        c.pick_channel("iq_a", False)
        item(self.reopen()[1], "上移").trigger()
        ws.name.setText("新顺序")
        ws.save_as()
        new = ws.snapshot()
        self.assertEqual(new["indices"], [2, 3, 12])
        self.wire.position_sample.update(adopted_speed_mm_s=5)
        until(lambda: self.w.latest.get("adopted_speed_mm_s")==5)
        self.assertEqual(c.indices, (2, 3, 12))
        self.assertFalse(c.curves["iq_a"].isVisible())
        self.assertFalse(self.wire.actions())
        self.ui.doCleanups()
        self.launch()
        self.assertEqual(self.c.indices, (2, 3, 12))
        for layout in (old, new, old):
            self.ws.activate(layout["name"])
            current = self.ws.snapshot()
            for key in ("indices", "visible", "targets", "widths", "colors"):
                self.assertEqual(current[key], layout[key])
            self.reopen()
        self.assertFalse(self.wire.actions())

    @unittest.skipUnless(os.environ.get("E4_SIM_TRACE"), "optional synthetic sweep output")
    def test_replay_signals(self):
        self.launch()
        c, w = self.c, self.w
        w.e4.deck.buttons[Mode.SPEED].click()
        w.pause_draw.setChecked(True)
        rows = []
        with Path(os.environ["E4_SIM_TRACE"]).open() as f:
            for r in csv.DictReader(f):
                n = int(r["n"])
                if r["id"] != "1" or n < 42000:
                    continue
                angle = math.radians(float(r["selected_deg"]))
                alpha = float(r["ia"])
                beta = (float(r["ib"])-float(r["ic"]))/math.sqrt(3)
                row = dict(tick=n*5000, sample_id=n*500, groups=15, reference_permitted=True,
                           mode=Mode.SPEED, adopted_mode=Mode.SPEED, adopted_revision=1,
                           speed_valid=True, position_valid=True, current_valid=True,
                           speed_mm_s=float(r["v5ms"]), position_mm=float(r["x_qep"]),
                           speed_ref_mm_s=float(r["ref"]), adopted_speed_mm_s=float(r["target"]),
                           iq_ref_a=float(r["q_cmd"]), iq_a=beta*math.cos(angle)-alpha*math.sin(angle))
                rows.append(((n-42000)*.0001, row))
        c.show_rows(rows, None)
        c.sync_x(0, 3.2)
        c.update_stats()
        self.assertIn(f"有效 {len(rows)} 点", c.stats.text())
        self.assert_speed(c)
        for keys in VISIBLE:
            for key in keys:
                self.assertEqual(c.curves[key].yData.tolist(), [row[key] for _, row in rows], key)
        self.picture("speed-sim", c)
        self.assertFalse(self.wire.actions())

    @unittest.skipUnless(os.environ.get("E4_RECORD_020"), "needs original local 020 archive")
    def test_archive(self):
        self.launch()
        root = Path(os.environ["E4_RECORD_020"])
        w = self.w
        packet = json.loads((root/"fault_131203_821366204_001.json").read_bytes())
        tick = packet["sample"]["tick"]
        path = root/"trend.csv"
        _, rows, _ = locate_tick(path, tick)
        c = w.charts
        c.choose(SPEED)
        item(self.reopen()[1], "上移").trigger()
        w.fault_capture.packet, w.fault_capture.context = packet, rows
        w.fault_capture.review()
        self.assertEqual(c.indices, (2, 3, 12))
        self.assertTrue(w.pause_draw.isChecked())
        self.assertEqual(c.fault_tick, tick)
        self.assertEqual(c.rows, rows)
        for _ in range(10):
            self.reopen()
        w.nav[2].click()
        w.records.open_record(path)
        until(lambda: w.records.csv_job is None and w.records.charts.rows)
        history = w.records.charts
        item(history.signal_button.menu(), "速度响应").trigger()
        self.assert_speed(history)
        for _ in range(10):
            self.toggle_context(history)
        self.assertFalse(self.wire.actions())
