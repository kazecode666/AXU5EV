"""Offline PC trend and replay checks using the actual Studio signal menu."""
import unittest
import uuid

import numpy as np
from PySide6.QtCore import QEvent
from PySide6.QtGui import QFontDatabase

from test_e42_recording import QApplication, ROOT, TrendCsv, read_page, PageStart, sample
from scripts.motor_control_studio.charts import Charts, VOLTAGE_PHASES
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


if __name__ == "__main__":
    unittest.main()
