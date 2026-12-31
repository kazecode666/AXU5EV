"""Narrow offline checks for PR116: controller-owned PTP, live and archive plots."""

import csv
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QImage, QWheelEvent
from PySide6.QtTest import QTest

import test_e4_studio as fixtures
from test_motor_control_studio import Action, QApplication, Mode, csv_rows, until
from scripts.motor_control_studio.scope import LegendLine, REFERENCES
from scripts.motor_control_studio.telemetry import Timeline, TICK_HZ
from scripts.motor_control_studio.trajectory import preview, segment
from scripts.motor_control_studio.trend_reader import PageStart, read_page

LEFT = Qt.MouseButton.LeftButton
NONE = Qt.KeyboardModifier.NoModifier


class MotionWire(fixtures.Wire):
    """Populate schema-8 receipts on the established isolated socket substitute."""

    def __init__(self, cfg):
        super().__init__(cfg)
        self.limit = self.actual_pos_limit = 20
        self.ptp = dict(phase=0, tick=0, cycles=0, leg=0)
        self.reject = False

    def command(self, action, mode, revision):
        args = self.requests[-1][1]
        if action == Action.SERVO:
            self.select(mode, self.frame)
            self.confirmed = self.frame
            super().command(Action.START, mode, revision)
        elif action == Action.LIMIT:
            if not self.reject:
                self.limit = float(args[4])
        elif action == Action.PTP:
            if not self.reject:
                self.run, self.pos_ready = self.frame, False
                self.target = float(args[3])
                self.actual_pos_limit = float(args[9])
                self.ptp.update(phase=1, tick=self.frame*5000, leg=int(args[13]),
                                v_pos=float(args[9]), v_traj=float(args[10]), a_traj=float(args[11]), j_traj=float(args[12]),
                                repeat=int(args[13]), count=int(args[14]), dwell_ms=int(args[15]))
        elif action == Action.CANCEL_PTP:
            self.ptp.update(phase=4)
        else:
            super().command(action, mode, revision)

    def sendall(self, data):
        super().sendall(data)
        packet = json.loads(self.reply)
        _, verb, *args = data.decode().split()
        if verb == "command" and int(args[0]) in (Action.PTP, Action.LIMIT):
            packet.update(decision=4 if self.reject else 0, accepted_revision=0 if self.reject else self.run)
        if "e4" in packet:
            packet["e4"].update(ptp=self.ptp, v_limit=self.limit)
        if verb == "sample":
            packet["sample"].update(v_limit=self.limit, v_pos=self.actual_pos_limit,
                                    ptp_phase=self.ptp["phase"], ptp_tick=self.ptp["tick"],
                                    ptp_leg=self.ptp["leg"], ptp_cycles=self.ptp["cycles"],
                                    v_plan_mm_s=0. if self.pos_ready else 2.,
                                    position_loop_speed_ref_mm_s=0. if self.pos_ready else 1.5,
                                    position_ref_mm=self.target if self.pos_ready else self.position,
                                    speed_mm_s=0. if self.pos_ready or self.phase != 9 else 1.,
                                    speed_ref_mm_s=0. if self.pos_ready else 1.25)
        self.reply = json.dumps(packet).encode() + b"\n"


class Position(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ui = fixtures.E4Studio()
        cls.ui.setUpClass()
        cls.app = cls.ui.app

    def test_mission(self):
        with patch.object(fixtures, "Wire", MotionWire):
            w, wire = self.ui.setup_ui(False)
        self.addCleanup(self.ui.doCleanups)
        wire.phase = 8
        wire.clear = wire.charge = wire.contact = wire.aligned = True
        wire.position = 1.25
        wire.position_sample.update(qep_count=1250)
        self.ui.phase(8)
        w.e4.gate.open(False)
        w.an706_panel.applied = fixtures.AppliedConfig(23, 1, (0,)*5, wire.qep_epoch, 2, 3)
        w.nav[3].click()
        p = w.position_page

        def click(control):
            until(lambda: control.isEnabled() and w.fresh_status() and w.e4.fresh_sample())
            control.click()

        until(p.apply.isEnabled)
        self.assertTrue(p.record.isVisible())
        p.record.click()
        self.assertTrue(w.record_panel.isVisible())
        w.start_trend_button.click()
        until(lambda: w.trend_file and p.record.text() == "结束记录")
        self.assertFalse(w.record_panel.isVisible())
        self.assertIn("已记录", p.record.toolTip())
        p.kind.setCurrentIndex(1)
        x = p.edits["position_mm"]
        x.selectAll()
        QTest.keyClicks(x, "-")
        QTest.qWait(210)
        self.assertEqual(x.text(), "-")
        self.assertIsNone(p.task)
        QTest.keyClicks(x, "7")
        p.edits["b_mm"].setText("24")
        p.edits["cycles"].setText("2")
        p.edits["dwell_ms"].setText("200")
        self.assertIn("首段", p.plan[3])
        c = p.charts
        self.assertEqual(c.indices, (2, 3))
        self.assertTrue(c.planning)
        until(lambda: not p.preview_draw.isActive())
        self.assertTrue(np.isfinite(c.curves["v_plan_mm_s"].yData).all())
        check_styles(self, c)
        w.nav[0].click()
        w.nav[3].click()
        self.assertEqual(x.text(), "-7")
        self.assertFalse(wire.actions())
        w.resize(990, 570)
        QTest.qWait(200)
        stop = w.actions[Action.STOP]
        self.assertGreaterEqual(stop.parentWidget().width(), stop.geometry().right()+1)
        self.assertGreater(c.splitter.height(), 310)
        self.ui.capture("narrow")
        w.resize(1760, 1040)
        QTest.qWait(220)
        self.ui.capture("preview")
        p.limit.request.setText("30.1")
        click(p.limit.apply)
        self.assertFalse(wire.actions())
        self.assertIn("30", p.limit.result.text())
        p.limit.request.setText("25")
        self.assertEqual(w.e4.deck.limit.request.text(), "25")
        wire.reject = True
        click(p.limit.apply)
        until(lambda: "未采用" in p.limit.result.text())
        self.assertIn("20", p.limit.result.text())
        wire.reject = False
        click(p.limit.apply)
        until(lambda: "生效 25" in p.limit.result.text())
        self.assertEqual(wire.actions(), [Action.LIMIT]*2)
        click(p.apply)
        self.assertEqual(wire.actions(), [Action.LIMIT]*2)
        click(p.proxies[Action.SERVO])
        until(p.confirm.isVisible)
        self.assertIs(w.tabs.currentWidget(), p)
        click(p.confirm)
        self.ui.phase(9)
        self.assertFalse(p.move.isEnabled())
        wire.pos_ready = True
        until(p.move.isEnabled)
        self.assertEqual(w.refs["position_mm"].draft_value(), 1.25)
        self.assertEqual(wire.actions()[2:], [Action.SERVO])
        p.edits["v_traj"].setText("22")
        self.assertIsNone(p.task)
        p.move.click()
        self.assertNotIn(Action.PTP, wire.actions())
        p.edits["v_pos"].setText("26")
        p.move.click()
        self.assertNotIn(Action.PTP, wire.actions())
        p.edits["v_pos"].setText("24")
        # Simulate a click after receiving a new hold but before the queued repaint.
        until(lambda: not p.preview_draw.isActive())
        c.show_rows(preview(-10., p.task)[0])
        p.move.click()
        self.assertEqual(c.rows[0][1]["position_ref_mm"], wire.position)
        self.assertIn("预览已更新", p.receipt.text())
        self.assertNotIn(Action.PTP, wire.actions())
        wire.reject = True
        click(p.move)
        until(lambda: wire.actions()[-1] == Action.PTP and p.move.isEnabled() and w.edits.phase.name == "REJECTED")
        self.assertEqual(w.refs["position_mm"].draft_value(), 1.25)
        self.assertEqual(x.text(), "-7")
        self.assertIsNone(p.pending)
        self.assertIsNone(p.accepted)
        wire.ptp.update(phase=5, v_pos=7)
        until(lambda: "给定被拒" in p.values["任务"].text())
        self.assertIn("v_pos 20 mm/s", p.applied.text())
        self.assertNotIn("7 mm/s", p.applied.text())
        wire.reject = False
        click(p.move)
        until(lambda: p.cancel.isEnabled() and p.view.currentIndex() == 1 and len(c.rows) >= 3)
        self.assertEqual(w.refs["position_mm"].draft_value(), -7)
        self.assertIn("v_pos 24 mm/s", p.applied.text())
        self.assertFalse(p.move.isEnabled() or p.limit.apply.isEnabled())
        self.assertEqual(wire.ptp["count"], 2)
        self.assertEqual(wire.ptp["dwell_ms"], 200)
        self.assertTrue(all(t == (row["tick"]-wire.ptp["tick"])/TICK_HZ for t, row in c.rows if row))
        for box in p.options.values():
            box.setChecked(True)
        check_styles(self, c)
        self.assertEqual(len(c.legends[3].items), 4)
        p.edits["v_traj"].setText("7")
        p.view.setCurrentIndex(0)
        until(lambda: "下次任务" in p.title.text())
        self.assertAlmostEqual(p.plan[1], 7)
        self.assertAlmostEqual(p.accepted[1], 22)
        w.nav[0].click()
        w.nav[3].click()
        wire.ptp.update(phase=2, dwell_left_ms=60)
        until(lambda: "60 ms" in p.values["停留剩余"].text())
        QTest.qWait(250)
        self.assertEqual(wire.actions().count(Action.PTP), 2)
        click(p.cancel)
        until(lambda: wire.actions()[-1] == Action.CANCEL_PTP)
        wire.pos_ready = True
        until(p.move.isEnabled)
        p.kind.setCurrentIndex(0)
        x.setText("-6.9")
        self.assertLess(p.plan[1], 7)
        click(p.move)
        until(lambda: wire.actions().count(Action.PTP) == 3 and not p.move.isEnabled())
        self.assertFalse(wire.ptp["count"] or wire.ptp["repeat"] or wire.ptp["dwell_ms"])
        wire.ptp.update(phase=3, cycles=0)
        wire.pos_ready = True
        until(lambda: p.move.isEnabled() and "完成" in p.values["任务"].text())
        self.assertEqual(wire.actions().count(Action.PTP), 3)
        self.assertEqual(p.values["已执行"].text(), "1")
        self.assertIn("已采用", p.summary.text())
        click(p.proxies[Action.PAUSE])
        self.ui.phase(10)
        wire.phase = 8
        self.ui.phase(8)
        self.assertFalse(p.move.isEnabled())
        self.assertIsNone(p.accepted)
        self.assertNotIn("理论时长", p.summary.text())
        p.record.click()
        until(lambda: w.trend_file is None and p.record.text() == "开始记录")

    def test_ramps(self):
        for distance in (0., .0001, -.12, 1.8, -20., 70.):
            m = segment(1., 1.+distance, 25, 200, 1000)
            self.assertEqual(m.sample(0.), (1., 0.))
            self.assertEqual(m.sample(m.duration), (1.+distance, 0.))
            self.assertAlmostEqual(m.sample(m.duration/2)[0], 1.+distance/2)
            self.assertAlmostEqual(m.sample(m.duration/2)[1], np.sign(distance)*m.peak)
            if distance:
                self.assertGreaterEqual(m.ramp, .2)
                self.assertLessEqual(m.peak, 25)
                self.assertLessEqual(m.peak*1.875/m.ramp, 200.000001)
                self.assertLessEqual(m.peak*5.773502691896258/m.ramp**2, 1000.000001)
        args = dict(position_mm=1., b_mm=5., v_traj=20, a_traj=120, j_traj=400, repeat=1, cycles=2, dwell_ms=350)
        rows, _, _, route = preview(1., args)
        self.assertNotIn("首段", route)
        t = segment(1., 5., 20, 120, 400).duration
        self.assertAlmostEqual(rows[-1][0], 4*t + 3*.35)
        self.assertEqual(rows[-1][1]["position_ref_mm"], 1.)
        rows, _, _, route = preview(-1., dict(args, cycles=0))
        self.assertIn("首段", route)
        self.assertAlmostEqual(rows[-1][0], segment(-1., 1., 20, 120, 400).duration + 2*t + 3*.35)


def check_styles(case, c):
    for index in c.indices:
        colors = set()
        for sample, title in c.legends[index].items:
            curve = sample.item
            key = next(k for k, line in c.curves.items() if line is curve)
            case.assertIsInstance(sample, LegendLine)
            case.assertGreaterEqual(sample.boundingRect().width(), 40)
            case.assertIsNone(curve.opts["symbol"])
            pen = curve.opts["pen"]
            case.assertNotIn(pen.color().name(), colors)
            colors.add(pen.color().name())
            case.assertEqual(curve.zValue(), int(key in REFERENCES))
            case.assertEqual(pen.style(), Qt.PenStyle.DashLine if key in REFERENCES else Qt.PenStyle.SolidLine)
            case.assertEqual(title.text, next(line[0] for line in c.series[index] if line[1] == key))


def point(plot, fx, fy):
    rect = plot.getViewBox().sceneBoundingRect()
    return plot.mapFromScene(QPointF(rect.left()+fx*rect.width(), rect.top()+fy*rect.height()))


def wheel(plot, fx=.42, fy=.55):
    target = plot.viewport()
    at = point(plot, fx, fy)
    event = QWheelEvent(QPointF(at), QPointF(target.mapToGlobal(at)), QPoint(), QPoint(0, 120),
                        Qt.MouseButton.NoButton, NONE, Qt.ScrollPhase.NoScrollPhase, False)
    QApplication.sendEvent(target, event)
    QTest.qWait(50)


def drag(plot, start, end):
    target = plot.viewport()
    QTest.mousePress(target, LEFT, NONE, start)
    for i in range(1, 6):
        QTest.mouseMove(target, start+(end-start)*i/5, 15)
    QTest.mouseRelease(target, LEFT, NONE, end)
    QTest.qWait(50)


class Scope(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ui = fixtures.E4Studio()
        cls.ui.setUpClass()
        cls.app = cls.ui.app

    def setUp(self):
        with patch.object(fixtures, "Wire", MotionWire):
            self.w, self.wire = self.ui.setup_ui(False)
        self.addCleanup(self.ui.doCleanups)

    def test_encoder_hold(self):
        w, wire = self.w, self.wire
        w.e4.deck.pick(Mode.POSITION)
        w.nav[3].click()
        p = w.position_page
        wire.mode = Mode.POSITION
        wire.selected = wire.confirmed = wire.run = 5
        wire.phase, wire.aligned, wire.contact, wire.charge = 9, True, True, True
        self.ui.phase(9)
        w.e4.gate.open(False)
        w.an706_panel.applied = fixtures.AppliedConfig(23, 1, (0,)*5, wire.qep_epoch, 2, 3)
        p.kind.setCurrentIndex(1)
        x = p.edits["position_mm"]
        for count, decimal in ((350, "0.35"), (-350, "-0.35"), (700, "0.70"), (7100, "7.10")):
            with self.subTest(count=count):
                wire.target = wire.position = count * .001
                wire.position_sample.update(qep_count=count)
                wire.pos_ready = True
                wire.ptp.update(phase=0, tick=0)
                p.view.setCurrentIndex(0)
                until(lambda: p.move.isEnabled() and p.origin == wire.target)
                x.setFocus()
                x.selectAll()
                QTest.keyClicks(x, decimal)
                until(lambda: not p.preview_draw.isActive())
                self.assertNotEqual(p.origin, float(decimal))
                self.assertEqual(p.charts.rows[0][1]["position_ref_mm"], float(decimal))
                before = len(wire.actions())
                QTest.mouseClick(p.move, LEFT)
                self.assertNotIn("预览已更新", p.receipt.text())
                until(lambda: p.accepted and p.view.currentIndex() == 1)
                self.assertEqual(wire.actions()[before:], [Action.PTP])
                self.assertEqual(wire.target, float(decimal))

    @unittest.skipUnless(os.environ.get("E4_ERT_MOTION"), "Set E4_ERT_MOTION to the generated ERT motion CSV")
    def test_model(self):
        """Display a real generated-model output; feedback is an ideal speed-tracking injection."""
        w, wire = self.w, self.wire
        p = w.position_page
        # Load the CSV before moving the isolated transport into its active
        # state. Synchronous disk I/O must never occupy a live poll interval.
        source = []
        with Path(os.environ["E4_ERT_MOTION"]).open(encoding="utf-8-sig") as stream:
            for i, row in enumerate(csv.DictReader(stream)):
                if row["segment"] != "1":
                    break
                if i % 50:
                    continue
                values = {k: float(val) for k, val in row.items() if k.endswith(("_mm", "_mm_s"))}
                source.append((i*500, round(float(row["elapsed_s"])*TICK_HZ), values))
        task = dict(position_mm=40., b_mm=0., v_traj=26., v_pos=28., a_traj=200., j_traj=1000.,
                    repeat=0, cycles=0, dwell_ms=0)
        w.e4.deck.pick(Mode.POSITION)
        w.nav[3].click()
        p.limit.request.setText("30")
        for key in ("position_mm", "v_traj", "v_pos", "a_traj", "j_traj"):
            p.edits[key].setText(f"{task[key]:g}")
        p.accepted = preview(0., task)
        p.view.setCurrentIndex(1)
        for box in p.options.values():
            box.setChecked(True)
        QTest.qWait(200)
        t0 = wire.frame*5000
        wire.mode = Mode.POSITION
        wire.selected = wire.confirmed = wire.run = 5
        wire.target, wire.position, wire.pos_ready = 40., 39.98, True
        wire.position_sample.update(qep_count=39980)
        wire.limit, wire.actual_pos_limit = 30, 28
        wire.ptp.update(task, phase=3, tick=t0, leg=0, count=0)
        wire.phase, wire.aligned, wire.contact, wire.charge = 9, True, True, True
        self.ui.phase(9)
        w.e4.gate.open(False)
        w.an706_panel.applied = fixtures.AppliedConfig(23, 1, (0,)*5, wire.qep_epoch, 2, 3)
        until(lambda: p.limit.source.effective == 30 and p.move.isEnabled())
        timeline = Timeline()
        for sid, offset, values in source:
            timeline.append(dict(w.latest, sample_id=sid, tick=t0+offset, **values))
        with patch.object(w, "timeline", timeline):
            p.draw()
            p.pause.click()
        c = p.charts
        self.assertAlmostEqual(c.x[0], 0.)
        self.assertAlmostEqual(c.x[-1], 3.565)
        self.assertAlmostEqual(max(c.curves["v_plan_mm_s"].yData), 26.)
        self.assertGreater(max(c.curves["speed_ref_mm_s"].yData), 20.)
        self.assertGreater(max(c.curves["position_loop_speed_ref_mm_s"].yData), 20.)
        self.assertTrue(np.any(c.curves["position_ref_mm"].yData == c.curves["position_mm"].yData))
        self.assertGreater(np.max(np.abs(c.curves["speed_ref_mm_s"].yData-c.curves["v_plan_mm_s"].yData)), 1.)
        check_styles(self, c)
        QTest.qWait(250)
        self.ui.capture("model")
        self.exercise(c, "model-measure", two=True)
        self.assertFalse(wire.actions())

    def test_live(self):
        w = self.w
        c = w.charts
        w.full_plot.click()
        c.choose((2, 3))
        w.start_trend_button.click()
        until(lambda: w.trend_file is not None and len(c.rows) > 5)
        path = w.trend_file.path
        plot = c.plots[2]
        wheel(plot)
        self.assertFalse(w.pause_draw.isChecked())
        span = c.window
        at = c.last_drawn_time
        until(lambda: c.last_drawn_time > at)
        self.assertAlmostEqual(plot.viewRange()[0][1], c.last_drawn_time)
        self.assertAlmostEqual(np.ptp(plot.viewRange()[0]), span)
        w.pause_draw.click()
        self.assertTrue(w.pause_draw.isChecked())
        count = len(c.rows)
        last = c.x[-1]
        tick = c.rows[-1][1]["tick"]
        until(lambda: w.timeline.rows[-1][0] > last+.15)
        frozen_tick = w.timeline.last_tick
        self.assertEqual(len(c.rows), count)
        c.restore()
        self.assertTrue(w.pause_draw.isChecked())
        w.pause_draw.click()
        until(lambda: c.x[-1] > last)
        self.assertFalse(w.pause_draw.isChecked())
        layout = w.workspace.snapshot()
        layout["styles"] = {"position_mm": [Qt.PenStyle.DotLine.value, 2.5],
                            "position_ref_mm": [Qt.PenStyle.SolidLine.value, 1.]}
        layout["colors"]["position_mm"] = layout["colors"]["position_ref_mm"]
        w.workspace.restore(layout)
        check_styles(self, c)
        self.assertAlmostEqual(c.curves["position_mm"].opts["pen"].widthF(), 2.5)
        c.route("position_error_mm", 2)
        check_styles(self, c)
        c.choose((4,))
        for key, unit in c.units.items():
            if unit == "V":
                c.route(key, 4)
        self.assertEqual(len(c.legends[4].items), 13)
        check_styles(self, c)
        c.choose((1,))
        self.assertEqual(len(c.legends[1].items), 4)
        check_styles(self, c)
        colors = c.colors.copy()
        c.channels["iq_ref_a"].setChecked(False)
        c.channels["iq_ref_a"].setChecked(True)
        self.assertEqual(c.colors, colors)
        w.stop_trend_button.click()
        until(lambda: w.trend_file is None)
        until(lambda: path.exists() and len(csv_rows(path)) > 1)
        self.assertTrue(any(tick < int(r["pl_tick [50 MHz ticks]"]) <= frozen_tick
                            for r in csv_rows(path)))
        self.assertFalse(self.wire.actions())

    def exercise(self, c, name, *, two=False):
        chart = c.plots[c.indices[0]]
        v = chart.getViewBox()
        QTest.qWait(200)
        check_styles(self, c)
        colors = c.colors.copy()
        before = np.array(v.viewRange())
        c.drag_buttons["仅横轴"].trigger()
        focus = chart.mapToScene(point(chart, .42, .55))
        anchor = v.mapSceneToView(focus).x()
        wheel(chart)
        self.assertAlmostEqual(v.mapSceneToView(focus).x(), anchor, delta=np.ptp(before[0])/chart.width())
        zoomed = np.array(v.viewRange())
        self.assertGreater(zoomed[0, 0], before[0, 0])
        self.assertLess(zoomed[0, 1], before[0, 1])
        np.testing.assert_allclose(zoomed[1], before[1])
        c.drag_buttons["仅纵轴"].trigger()
        wheel(chart)
        yzoom = np.array(v.viewRange())
        np.testing.assert_allclose(yzoom[0], zoomed[0])
        self.assertLess(yzoom[1, 1], zoomed[1, 1])
        if two:
            np.testing.assert_allclose(c.plots[c.indices[1]].viewRange()[0], yzoom[0])
        c.drag_buttons["平移"].trigger()
        drag(chart, point(chart, .42, .62), point(chart, .52, .66))
        self.assertLess(v.viewRange()[0][0], zoomed[0, 0])
        c.drag_buttons["框选放大"].trigger()
        drag(chart, point(chart, .15, .21), point(chart, .83, .87))
        self.assertLess(np.ptp(v.viewRange()[0]), np.ptp(yzoom[0]))
        c.restore()
        np.testing.assert_allclose(v.viewRange()[0], [c.x.min(), c.x.max()])
        c.drag_buttons["平移"].trigger()
        c.mode_button.click()
        QTest.keyClick(c, Qt.Key.Key_Escape)
        QTest.qWait(100)
        viewport = chart.viewport()
        # On a 400-row trend page the valid loop may occupy only the last
        # few seconds. Pick two distinct real points within that active span.
        key = c.selection.currentData()
        valid = np.flatnonzero(np.isfinite(c.curves[key].yData))
        self.assertGreater(len(valid), 4)

        def sample_point(fraction):
            timestamp = c.x[valid[int(fraction*len(valid))]]
            lo, hi = v.viewRange()[0]
            return point(chart, (timestamp-lo)/(hi-lo), .56)

        at = sample_point(.32)
        QTest.mouseMove(viewport, at)
        QTest.qWait(100)
        cross, horizontal, tip = c.hairs[c.indices[0]]
        self.assertTrue(tip.isVisible())
        self.assertIn(c.panel_units[c.indices[0]], tip.toPlainText())
        self.assertIn(" s", tip.toPlainText())
        self.assertIn(cross.value(), c.x)
        if two:
            self.assertEqual(c.hairs[c.indices[1]][0].value(), cross.value())
        QTest.mouseClick(viewport, LEFT, NONE, at)
        frozen = (cross.value(), horizontal.value(), tip.toPlainText())
        self.assertTrue(c.pinned)
        at = sample_point(.72)
        QTest.mouseMove(viewport, at)
        self.assertEqual((cross.value(), horizontal.value(), tip.toPlainText()), frozen)
        QTest.mouseClick(viewport, LEFT, NONE, at)
        self.assertEqual(len(c.positions), 2)
        self.assertGreater(c.x[c.positions[1]], c.x[c.positions[0]])
        self.assertIn("Δt", c.cursor.text())
        self.assertIn("Δy", c.cursor.text())
        self.assertIn("峰峰", c.stats.text())
        self.assertEqual(c.colors, colors)
        self.ui.capture(name)
        path = self.ui.root/(name+"-export.png")
        bounds = np.array(v.viewRange())
        size = c.size()  # The save notification can resize the chart afterwards.
        if c is self.w.records.charts:
            self.w.records.save_png(path)
        else:
            self.assertTrue(c.snapshot().save(str(path)))
        self.assertEqual(QImage(str(path)).size(), size*2)
        np.testing.assert_array_equal(np.array(v.viewRange()), bounds)
        check_styles(self, c)
        c.mode_button.click()
        c.zoom_buttons[c.indices[0]].click()
        self.assertEqual(c.solo, c.indices[0])
        c.zoom_buttons[c.indices[0]].click()
        self.assertIsNone(c.solo)

    @unittest.skipUnless(os.environ.get("E4_FIELD_RECORDS"), "Set E4_FIELD_RECORDS to the local 003/004 parent folder")
    def test_archives(self):
        root = Path(os.environ["E4_FIELD_RECORDS"])
        path = next(root.glob("20261229_213516_*_003/trend.csv"))
        trace = next(root.glob("20261229_214424_*_004/trace.ndjson"))
        rows = []
        start = PageStart()
        while start:
            page, start = read_page(path, start)
            rows.extend(page)
        self.assertEqual(sum(s is not None for _, s in rows), 5343)
        w = self.w
        w.nav[2].click()
        view = w.records
        c = view.charts
        anchor = next(r["tick"] for _, r in rows if r and r.get("mode") == Mode.ALIGNMENT and r.get("id_ref_a"))
        until(lambda: not w.library.jobs.pending)
        view.locate_tick(path, anchor)
        until(lambda: view.csv_job is None)
        self.assertEqual(view.raw_path, path)
        visible = c.synced_x
        c.choose((1,))
        np.testing.assert_allclose(c.plots[1].viewRange()[0], visible)
        self.assertEqual(len(c.legends[1].items), 4)
        n = np.flatnonzero(np.isfinite(c.curves["id_a"].yData))
        self.assertEqual(len(n), 48)
        self.exercise(c, "003-dq")
        c.clear_cursor()
        c.plots[1].setXRange(c.x[n[0]]-.18, c.x[n[-1]]+.18, padding=0)
        c.manual_view(1, (True, False))
        QTest.qWait(200)
        self.ui.capture("003-dq-zoom")
        view.save_png(self.ui.root/"003-dq-zoom-export.png")
        c.choose((0,))
        self.assertEqual(len(c.legends[0].items), 3)
        c.channels["current_sum_a"].setChecked(True)
        c.set_preset((0,))
        check_styles(self, c)
        c.plots[0].setXRange(c.x[n[0]]-.18, c.x[n[-1]]+.18, padding=0)
        c.manual_view(0, (True, False))
        QTest.qWait(200)
        self.ui.capture("003-abc")
        view.open_record(trace)
        c.choose((1, 0))
        self.assertEqual(len(c.rows), 256)
        self.assertAlmostEqual(c.x[-1]-c.x[0], .0255)
        self.exercise(c, "004-trace", two=True)
        self.assertFalse(self.wire.actions())
