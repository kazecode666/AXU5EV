"""Offline E4 refresh probe. Real Qt layout, paint events and C loopback only."""
from collections import Counter
import csv
import json
import os
from pathlib import Path
from time import monotonic
import unittest
from unittest.mock import patch
import uuid

from test_motor_control_studio import (Action, QApplication, QFontDatabase, QSettings, ROOT,
                                       Studio, style, until, native_compiler, Loopback, build_fixture)
from PySide6.QtCore import QEvent, QObject, QPoint


class Monitor(QObject):
    """Observe real widget events and axis draw specs without forcing repaint/layout."""

    def __init__(self, w):
        super().__init__(w)
        self.w = w
        self.names = {w.prep_block: "grid", w.prep_summary.parentWidget(): "prep",
                      w.quick_prep["应用采样参数"]: "apply",
                      w.quick_prep["确认行程零点"]: "ref", w.sections[1]: "run",
                      w.actions[Action.START]: "start", w.actions[Action.PAUSE]: "pause",
                      w.actions[Action.ARM]: "arm", w.reason: "hint", w.check_group: "conditions"}
        self.rows = []
        self.draws = []
        self.plot = w.charts.plots[0]
        self.axis = self.plot.getAxis("bottom")
        self.draw = self.axis.generateDrawSpecs
        self.start = monotonic()
        for item in self.names:
            item.installEventFilter(self)
        self.axis.generateDrawSpecs = self.draw_specs
        w.monitor_probe = self

    def close(self):
        self.w.monitor_probe = None
        self.axis.generateDrawSpecs = self.draw
        for item in self.names:
            item.removeEventFilter(self)

    def eventFilter(self, obj, event):
        t = event.type()
        if t in (QEvent.Show, QEvent.Hide, QEvent.Move, QEvent.Resize, QEvent.LayoutRequest,
                 QEvent.Paint) and (t != QEvent.Paint or obj == self.w.check_group):
            self.record(self.names[obj] + "." + t.name)
        return False

    def record(self, event):
        w = self.w
        grid = w.prep_block.layout()
        self.rows.append((round(monotonic()-self.start, 4), w.trend_file.count, event,
                          *(i.mapTo(w, QPoint()).y() for i in (w.quick_prep["应用采样参数"], w.sections[1])),
                          *(grid.cellRect(i, 0).height() for i in range(grid.rowCount())),
                          w.prep_block.height(), w.reason.width(), w.reason.height(),
                          w.reason.minimumHeight(), w.reason.heightForWidth(w.reason.width()),
                          w.reason.text()))

    def draw_specs(self, painter):
        specs = self.draw(painter)
        if specs and specs[2]:
            labels = sorted(float(x[-1]) for x in specs[2])
            gaps = {round(b-a, 6) for a, b in zip(labels, labels[1:])}
            self.draws.append((round(monotonic()-self.start, 4), self.w.trend_file.count,
                               *self.axis.range, self.axis.geometry().width(),
                               self.axis.tickSpacing(*self.axis.range, self.axis.geometry().width())[0][0],
                               min(gaps) if gaps else 0, max(gaps) if gaps else 0, *labels))
        return specs


class StudioProbe(Studio):
    monitor_probe = None

    def on_event(self, topic, data):
        p = self.monitor_probe if topic in ("status", "sample") else None
        if p:
            p.record(topic)
        super().on_event(topic, data)
        if p:
            p.record(topic + ".done")

    def refresh_feedback(self):
        if self.monitor_probe:
            self.monitor_probe.record("timer")
        super().refresh_feedback()
        if self.monitor_probe:
            self.monitor_probe.record("timer.done")


class Refresh(unittest.TestCase):
    def test_steady_feedback(self):
        app = QApplication.instance() or QApplication([])
        if Path("C:/Windows/Fonts/msyh.ttc").is_file():
            QFontDatabase.addApplicationFont("C:/Windows/Fonts/msyh.ttc")
        style(app)
        root = ROOT / ".runtime/e4/refresh" / uuid.uuid4().hex
        root.mkdir(parents=True)
        print("Output", root, flush=True)
        lib = build_fixture(native_compiler(), root, 3, unified=True, mbdl4=True, e2=True, e4=True,
                            run=Path(os.environ.get("E4_PACKAGE", "D:/Project/AXU5EV/.runtime/e4/d6/package27b")))
        settings = QSettings(str(root / "isolated.ini"), QSettings.Format.IniFormat)
        settings.setValue("experimentRoot", str(root / "records"))
        with patch("scripts.motor_control_studio.window.QSettings", return_value=settings), Loopback(lib) as board:
            lib.fixture_e2_stream(1)
            lib.fixture_e4_fault(13)

            def advance(packet):
                reply = json.loads(packet)
                if "sample" in reply and reply["e4"]["state"] in (0, 1):
                    lib.fixture_advance(960, 0)

            board.reply_hook = advance
            w = StudioProbe("127.0.0.1", board.port, demo_port=board.port)
            w.resize(1707, 939)
            w.show()
            w.workspace.reset_standard()
            e, a = w.e4, w.an706_panel

            def confirm(widget):
                until(lambda: widget.isEnabled() and e.fresh_sample() and w.fresh_status())
                widget.click()
                self.assertTrue(e.pending and e.confirm.isEnabled())
                until(lambda: e.prompt.isVisible() and e.prompt.height() >= e.prompt.heightForWidth(e.prompt.width()))
                self.assertTrue(w.actions[Action.STOP].isEnabled())
                e.confirm.click()

            try:
                w.connect_button.click()
                until(lambda: w.control and w.latest)
                w.start_trend_button.click()
                until(lambda: w.trend_file and w.trend_file.count > 3)
                confirm(w.quick_prep["开启编码器反馈"])
                confirm(w.actions[Action.CAUSE_CLEARED])
                until(lambda: lib.fixture_e4_resets() == 1 and w.control["e4"]["flags"] & 4096)
                with board.lock:
                    lib.fixture_e4_fault(8)
                    lib.fixture_advance(110, 0)
                confirm(e.lamp)
                until(lambda: w.quick_prep["应用采样参数"].isEnabled())
                self.assertEqual(w.control["e4"]["state"], 1)
                self.assertEqual(w.latest["cal_samples"], 0)
                self.assertEqual(w.latest["measurement_fault"], 8)
                self.assertTrue(e.lamp_checked and e.lamp.isHidden() and e.bus_link.isHidden())
                self.assertEqual(w.charts.indices, (0,))
                self.assertEqual(w.trend_window.currentData(), 20)
                # Start at a three-digit time as in an already-running PC trend.
                # Shift only the display timeline. The C samples and CSV are untouched.
                w.timeline.elapsed_ticks += 240 * w.timeline.frequency
                until(lambda: w.charts.last_drawn_time > 242)
                print("Phase", w.control["e4"]["state"], w.latest["cal_samples"], w.reason.text(),
                      w.workspace.layouts.currentText(), w.columns.sizes(), w.charts.indices, w.trend_window.currentData(),
                      w.devicePixelRatioF(), flush=True)
                p = Monitor(w)
                try:
                    until(lambda: p.draws and p.draws[-1][0] - p.draws[0][0] >= 20
                          and p.draws[-1][3] - p.draws[0][3] >= 20, 50)
                finally:
                    p.close()
                for name, rows in (("events", p.rows), ("draws", p.draws)):
                    with (root / (name+".csv")).open("x", encoding="utf-8", newline="") as file:
                        csv.writer(file).writerows(rows)
                counts = Counter(x[2] for x in p.rows)
                print("Events", counts)
                print("Geometry", Counter(x[3:-1] for x in p.rows).most_common(3))
                print("Draws", Counter(x[4:8] for x in p.draws), p.draws[0], p.draws[-1], flush=True)
                for key in ("sample", "status", "timer"):
                    self.assertGreater(counts[key], 20)
                self.assertEqual(1, len({r[3:5] for r in p.rows}))
                self.assertFalse(any(key.endswith((".Show", ".Hide")) for key in counts))
                self.assertEqual(1, len({r[-1] for r in p.rows}))
                self.assertTrue(all(r[-4] >= r[-2] for r in p.rows))
                self.assertEqual(1, len({r[4:8] for r in p.draws}))
                self.assertTrue(all(r[5] == r[6] == r[7] > 0 and r[3] - r[2] == 20 for r in p.draws))
                self.assertGreater(p.draws[-1][1] - p.draws[0][1], 150)
                self.assertTrue(w.actions[Action.STOP].isEnabled())
                self.exercise_view(w, p)
                confirm(w.quick_prep["应用采样参数"])
                until(lambda: w.control["e4"]["state"] == 2)
                self.assertEqual(w.latest["active_enable"], 7)
                self.assertTrue(w.quick_prep["三相零点校准"].isHidden() and e.bus_link.isHidden())
                with board.lock:
                    lib.fixture_advance(1030, 0)
                until(lambda: not a.operation and e.bus_link.isVisible())
                self.assertEqual(w.latest["cal_samples"], 1024)
                self.assertTrue(w.quick_prep["应用采样参数"].isHidden())
                self.assertTrue(w.quick_prep["确认行程零点"].isVisible())
                e.bus_link.click()
                until(lambda: w.device.isVisible() and a.bus.enter_mode.isEnabled())
                w.nav[0].click()
                self.assertTrue(w.actions[Action.STOP].isVisible() and w.actions[Action.STOP].isEnabled())
                w.actions[Action.STOP].click()
                until(lambda: a.stop_check and a.stop_check.result == "passed")
                receipts = Counter(event["operation"] for event in w.experiments.pc.evidence.report["events"]
                                   if event["kind"] == "receipt")
                for key in ("qep-feedback", "CAUSE_CLEARED", "LAMP", "an706-config", "an706-zero", "STOP"):
                    self.assertEqual(receipts[key], 1, receipts)
                self.assertEqual(lib.fixture_e4_resets(), 1)
                self.assertEqual(lib.fixture_e4_power_requests(), 0)
                # Exercise expiry with no new events between the stale status
                # and the refresh. STOP stays available until disconnect.
                w.status_time -= 1
                w.refresh_feedback()
                self.assertFalse(w.fresh_status())
                # Stale status leaves the local draft editable, never the send actions.
                self.assertTrue(w.mode.isEnabled())
                self.assertFalse(any(b.isEnabled() for op, b in w.actions.items() if op != Action.STOP))
                self.assertTrue(w.actions[Action.STOP].isEnabled())
                self.assertIn("未知", w.running.text())
                w.disconnect_button.click()
                self.assertFalse(any(button.isEnabled() for button in w.actions.values()))
                until(lambda: w.worker is None)
                self.assertTrue(w.history_tag.isVisible())
                self.assertEqual(w.monitor.values["ia_a"].text(), "—")
                self.assertFalse(w.latest or w.fresh_status())
                self.assertIn("未知", w.live_state.text())
                print("Single receipts", receipts, w.history_tag.text(), w.live_state.text(), flush=True)
            finally:
                w.close()
                until(lambda: w.worker is None and not w.library.jobs.pending)

    def exercise_view(self, w, probe):
        w.prep_summary.click()
        before = w.trend_file.count
        until(lambda: w.trend_file.count >= before + 3)
        self.assertFalse(w.prep_block.isVisible())
        w.prep_summary.click()
        self.assertTrue(w.quick_prep["应用采样参数"].isVisible())
        w.sections[1].click()
        self.assertTrue(all(item.isVisible() for item in w.conditions))
        w.sections[1].click()
        w.columns.setSizes([360, 980, 331])
        w.workspace.dragged()
        until(lambda: probe.axis.geometry().width() < probe.draws[0][4])
        self.assertGreaterEqual(w.reason.height(), w.reason.heightForWidth(w.reason.width()))
        c = w.charts
        w.trend_window.setCurrentIndex(w.trend_window.findData(10))
        self.assertEqual(c.synced_x[1] - c.synced_x[0], 10)
        self.assertNotEqual(probe.draws[0][5], probe.axis.tickSpacing(*probe.axis.range, probe.axis.width())[0][0])
        c.set_preset((0, 11))
        c.mode_button.click()
        self.assertFalse(w.pause_draw.isChecked())
        w.pause_draw.click()
        self.assertTrue(w.pause_draw.isChecked())
        self.assertEqual(len(c.positions), 2)
        paused, before = c.last_drawn_time, w.trend_file.count
        until(lambda: w.trend_file.count >= before + 3)
        self.assertEqual(c.last_drawn_time, paused)
        c.plots[0].setXRange(paused - 4, paused - 1, padding=0)
        c.plots[0].getViewBox().sigRangeChangedManually.emit([True, False])
        self.assertFalse(c.follow)
        self.assertEqual(c.plots[0].viewRange()[0], c.plots[11].viewRange()[0])
        w.pause_draw.click()
        until(lambda: c.follow and c.last_drawn_time > paused)
        self.assertAlmostEqual(c.synced_x[1] - c.synced_x[0], 3)
        self.assertTrue(w.actions[Action.STOP].isEnabled())


if __name__ == "__main__":
    unittest.main()
