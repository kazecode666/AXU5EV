"""Offline PC trend and replay checks using the actual Studio signal menu."""
import unittest
import uuid

import numpy as np
from PySide6.QtCore import QEvent
from PySide6.QtGui import QFontDatabase, QHelpEvent
from PySide6.QtWidgets import QToolTip

from test_e42_recording import QApplication, ROOT, TrendCsv, read_page, PageStart, sample
from scripts.motor_control_studio.charts import Charts, VOLTAGE_PHASES, event_marker
from scripts.motor_control_studio.style import style


class Waveforms(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        QFontDatabase.addApplicationFont("C:/Windows/Fonts/msyh.ttc")
        style(cls.app)

    def setUp(self):
        self.charts = c = Charts()
        c.channel_button()
        c.resize(960, 720)
        c.show()
        self.app.processEvents()

    def tearDown(self):
        self.charts.close()
        self.charts.deleteLater()
        QApplication.sendPostedEvents(self.charts, QEvent.Type.DeferredDelete)

    def test_voltage_and_phases(self):
        c = self.charts
        path = ROOT / ".runtime/e4/waveforms" / uuid.uuid4().hex / "trend.csv"
        path.parent.mkdir(parents=True)
        writer = TrendCsv(path, e4=True)
        rows = []
        try:
            for n in range(60):
                row = dict(sample(n + 1), groups=15 if n < 59 else 2,
                           ud_v=.2, uq_v=-.1, ud_raw_v=.3, uq_raw_v=-.15)
                rows.append((n * .0001, row))
                writer.append(row)
        finally:
            writer.close()
        replay, _ = read_page(path, PageStart())
        for data, window in ((rows, 2), (replay, None)):
            c.show_rows(data, window)
            entry = next(a for a in c.signal_button.menu().actions() if a.text() == "电压指令与三相电流")
            entry.trigger()
            self.assertEqual(c.indices, VOLTAGE_PHASES)
            self.assertIn(entry.text(), c.signal_button.text())
            self.assertIn("限幅后电压指令", c.plots[4].plotItem.titleLabel.text)
            for i, expected in zip(c.indices, ({"ud_v", "uq_v"}, {"ia_a", "ib_a", "ic_a"}, {"current_sum_a"})):
                self.assertEqual({key for _, key, *_ in c.series[i] if c.curves[key].isVisible()}, expected)
                self.assertEqual({key for _, key, *_ in c.series[i] if c.legends[i].getLabel(c.curves[key])}, expected)
                np.testing.assert_allclose(c.plots[i].viewRange()[0], c.plots[4].viewRange()[0])
            np.testing.assert_allclose(c.curves["ud_v"].yData[:59], .2)
            self.assertTrue(np.isnan(c.curves["ud_v"].yData[-1]))
            np.testing.assert_allclose(c.curves["ib_a"].yData, -.12)
            c.selection.setCurrentIndex(c.selection.findData("ib_a"))
            self.assertIn("ib 有效 60 点", c.stats.text())
            c.selection.setCurrentIndex(c.selection.findData("ud_v"))
            self.assertIn("ud 有效 59 点", c.stats.text())
            c.pick_channel("ud_raw_v", True)
            self.assertIn("自定义", c.signal_button.text())
            self.assertIsNotNone(c.legends[4].getLabel(c.curves["ud_raw_v"]))
            c.choose((4, 1, 6))
            self.assertTrue(c.curves["uq_raw_v"].isVisible())

    def test_trip_marker(self):
        c = self.charts
        c.choose(VOLTAGE_PHASES)
        rows = [(n * .0001, dict(sample(n + 1), groups=15, ud_v=.125, uq_v=0)) for n in range(60)]
        for n in range(45, 59):
            rows[n][1]["e4_events"] = "更新给定"
        message = "启动 · 阶段 运行中 · 码 13 · 实测相电流超限 · 三相代数和 -1709.68 mA · 单相电流峰值 1.73396 A"
        latch = dict(first_current_valid=1, first_reason=13, first_phase=2, first_sample=28700,
                     first_signed_q24=-29091000, first_peak_q24=29091000, first_i_limit_q24=25165824)
        rows[-1][1].update(e4_events=message, e4=latch)
        c.show_rows(rows)
        event = c.event_lines[4, rows[-1][0], message]
        self.assertEqual(event.label.toPlainText(), "B 相电流超限")
        self.assertEqual(event.value(), rows[-1][0])
        self.assertEqual(event.label.toolTip(), event.toolTip())
        for text in ("事件标在下一次 PC 采样处", message, "首故障锁存值", "#28700", "B 相 -1.73396", "门限 1.5"):
            self.assertIn(text, event.toolTip())
        for size in ((960, 720), (760, 535), (990, 390), (1100, 920)):
            c.resize(*size)
            for _ in range(3):
                self.app.processEvents()
            self.assertTrue(event.label.isVisible(), size)
            occupied = [c.legends[4].sceneBoundingRect()]
            for line in c.event_lines.values():
                if line.label.isVisible():
                    rect = line.label.sceneBoundingRect()
                    self.assertFalse(any(rect.intersects(x) for x in occupied), (size, rect, occupied))
                    occupied.append(rect)
        chart = c.plots[4]
        center = chart.mapFromScene(event.label.sceneBoundingRect().center())
        hover = QHelpEvent(QEvent.Type.ToolTip, center, chart.viewport().mapToGlobal(center))
        self.app.sendEvent(chart.viewport(), hover)
        self.assertEqual(QToolTip.text(), event.toolTip())
        QToolTip.hideText()
        # Switching layouts preserves the marker and moves it to the new
        # first plot without rebuilding the label or leaking the old scene.
        for layout in ((1, 12, 4), (3, 12, 1), VOLTAGE_PHASES):
            c.choose(layout)
            self.app.processEvents()
            self.assertIs(c.event_lines[layout[0], rows[-1][0], message], event)
            self.assertIs(event.scene(), c.plots[layout[0]].scene())
            self.assertEqual(len(c.event_lines), 15)
        # Reopening a different record with the very same text and relative
        # timestamp must not inherit this record's phase or current sign.
        rows[-1] = rows[-1][0], dict(rows[-1][1], e4=dict(latch, first_phase=0, first_signed_q24=0))
        c.show_rows(rows)
        old = c.event_lines[4, rows[-1][0], message]
        self.assertEqual(old.label.toPlainText(), "相电流超限")
        self.assertNotIn("B 相", old.toolTip())
        self.assertIn("单相峰值 1.73396", old.toolTip())
        self.assertEqual(len(c.x), len(rows))
        np.testing.assert_allclose(c.curves["ib_a"].yData, -.12)

    def test_marker_compatibility(self):
        e = dict(first_reason=13, first_current_valid=1, first_peak_q24=25379397, first_i_limit_q24=25165824)
        old = "对齐 · 阶段 对齐中 · 码 13 · 实测相电流超限 · 三相代数和 +182.15 mA · 单相电流峰值 1.51273 A"
        label, _, tip = event_marker(old, e)
        self.assertEqual(label, "相电流超限")
        self.assertIn(old, tip)
        self.assertIn("门限 1.5", tip)
        self.assertEqual(event_marker(old, dict(e, first_phase=1))[0], "A 相电流超限")
        self.assertEqual(event_marker(old, dict(e, first_phase=3, first_current_valid=0))[0], "相电流超限")
        self.assertEqual(event_marker("STOP 停机待确认 · STOP · STOP 停机核对通过", e)[0], "STOP")
        self.assertEqual(event_marker("控制器清故障", e)[1], 0)
        self.assertEqual(event_marker("启动 · 采样中断", {})[0], "采样中断")
        self.assertNotIn("首故障锁存值", event_marker("更新给定", e)[2])
        speed = dict(first_reason=14, first_speed_valid=1, first_speed_um_s=-30200, first_v_limit_um_s=30000)
        label, _, tip = event_marker("启动 · 阶段 运行中 · 码 14 · 实测速度超限", speed)
        self.assertIn("速度超限", label)
        self.assertIn("-30.2 mm/s", tip)
        self.assertIn("±30 mm/s", tip)
        self.assertNotIn("-30.2", event_marker("码 14", dict(speed, first_speed_valid=0))[2])


if __name__ == "__main__":
    unittest.main()
