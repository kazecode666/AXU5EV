"""CH5 acquisition, review and local reuse through the Qt form. Simulated data only."""
import os
from pathlib import Path
from time import monotonic
from types import SimpleNamespace
import unittest
from unittest.mock import Mock
import uuid

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QApplication, QCheckBox, QLabel, QPushButton, QVBoxLayout, QWidget

from test_ch5 import device, sample, PAIRS, REVIEW
from test_motor_control_studio import until
from scripts.motor_control_studio.an706_panel import An706Panel, CAL_BUSY
from scripts.motor_control_studio.archive import Jobs
from scripts.motor_control_studio.ch5 import P3
from scripts.motor_control_studio.device import Device
from scripts.motor_control_studio.e4 import hint
from scripts.motor_control_studio.style import style
from scripts.motor_control_studio.telemetry import Timeline


class Ch5Form(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        font = Path("C:/Windows/Fonts/msyh.ttc")
        if cls.app.platformName() == "offscreen" and font.is_file():
            QFontDatabase.addApplicationFont(str(font))
        style(cls.app)
        cls.root = Path(__file__).resolve().parents[1] / ".runtime/e4/review111/gui" / uuid.uuid4().hex
        cls.root.mkdir(parents=True)
        print("CH5 simulated form", cls.root)

    def setUp(self):
        self.panel = a = An706Panel(Mock())
        self.addCleanup(a.close)
        self.form = f = a.bus
        self.view = QWidget()
        self.addCleanup(self.view.close)
        layout = QVBoxLayout(self.view)
        title = QLabel("E4-3A   /   Studio 离线模拟   ·   合成采样与仪表数据，未连接设备")
        title.setObjectName("demo")
        layout.addWidget(title)
        layout.addWidget(f)
        self.path = self.root / self._testMethodName
        self.path.mkdir()
        self.w = w = SimpleNamespace(
            worker=object(), identity=device(), disconnecting=False,
            experiments=SimpleNamespace(pc=SimpleNamespace(time=7, duration=None, evidence=True), ch5_event=Mock()),
            trend_file=SimpleNamespace(path=self.path / "PC-01" / "trend.csv"), start_trend_button=QPushButton(),
            choose_trend_file=Mock(), library=SimpleNamespace(root=self.path, jobs=Jobs(a, self.fail)),
            settings=QSettings(str(self.path / "test.ini"), QSettings.Format.IniFormat),
            timeline=Timeline(), fresh_status=lambda: a.sample,
            e4=SimpleNamespace(active=True, busy=None, pending=None, fresh_sample=lambda: a.sample,
                               calibrated=lambda *_: True, can_apply=lambda *_: True))
        f.studio = w
        a.e4 = True
        a.e4_allowed.update((f.apply, f.revoke))
        a.applied = SimpleNamespace(mask=7)
        self.sequence = 0
        self.feed(0)
        f.show()

    def feed(self, raw, flags=0, closed=False):
        self.sequence += 1
        row = dict(sample(self.sequence, raw), e4_session=7, boot=1, net_boot=2,
                   current_valid=True, reference_permitted=False, current_sum_a=.2, adc_quality=0)
        row["e4"]["flags"] |= flags
        if closed:
            row["e4"].update(target=1, drive_status=161)
        self.w.timeline.append(row)
        self.panel.sample = row
        self.panel.received = monotonic()
        self.panel.update_controls()

    def collect(self, i, **mode):
        u, n = PAIRS[i]
        self.form.inputs[i][0].setText(u)
        for j in range(4):
            self.feed(int(float(n)) + int(j == 3), **mode)
        self.form.collect[i].click()
        self.assertEqual(self.form.inputs[i][1].text(), n, self.form.result.text())

    def screenshot(self, name):
        self.view.show()
        self.app.processEvents()
        self.view.resize(945, self.view.heightForWidth(945))
        self.app.processEvents()
        self.assertTrue(self.view.grab().save(str(self.root / name)))

    def test_capture_retake_and_reuse(self):
        f, w = self.form, self.w
        self.assertFalse(f.details.isChecked())
        self.assertEqual(f.measurement.currentData(), P3)
        f.measurement.setCurrentIndex(0)  # Simulated direct DCIN1+ measurement.
        for i in range(3):
            self.collect(i)
            if i == 1:
                self.assertIn("100.25", f.preview.text())
                self.assertIn("待独立复核", f.error.text())
        self.assertIn("偏差", f.error.text())
        self.assertIsNone(f.draft)
        self.screenshot("ch5-default.png")
        f.details.setChecked(True)
        f.span.setText("200")
        f.chain.setText("模拟板 1 · AN706 ±5 V")
        for name, text in REVIEW.items():
            if name != "reviewed":
                getattr(f, name).setText(text)
        f.reviewed.click()
        self.assertTrue(f.apply.isEnabled(), (f.result.text(), f.calculation.text()))
        self.screenshot("ch5-details.png")
        old = list(f.windows)
        f.inputs[2][0].setText("46.890625")
        self.assertIsNone(f.windows[2])
        self.feed(28000)
        f.collect[2].click()
        self.assertIn("待采集", f.result.text())
        self.assertEqual(old[:2], f.windows[:2])
        self.assertFalse(f.inputs[2][1].text())
        f.reviewed.click()
        self.assertFalse(f.draft or f.apply.isEnabled())
        self.assertIn("请重采", f.result.text())
        self.collect(2)
        self.assertEqual(old[:2], f.windows[:2])
        self.assertNotEqual(old[2], f.windows[2])
        self.assertFalse(f.apply.isEnabled() or f.reviewed.isChecked() or f.draft)
        f.reviewed.click()
        draft = f.draft
        self.assertIsNotNone(draft, f.result.text())
        f.save_verified(draft)
        until(lambda: not w.library.jobs.pending)
        self.assertIn("已保存", f.persist.text())
        archive = self.path / "CH5标定"
        first = next(archive.glob("*.json"))
        broken = archive / "20991231_235959_999999.json"
        broken.write_text("{", encoding="utf8")
        f.reset()
        self.assertEqual(f.chain.text(), draft["chain"])
        f.reuse.click()
        until(lambda: not w.library.jobs.pending)
        self.assertIn("已载入", f.persist.text())
        self.assertIn(first.name, f.persist.text())
        self.assertIn("已跳过损坏记录", f.persist.text())
        self.assertIn(broken.name, f.persist.text())
        self.assertFalse(f.reviewed.isChecked() or f.draft or f.apply.isEnabled())
        f.reviewed.click()
        self.assertEqual(draft, f.draft)
        f.conditions[1][1].setText("100")
        f.reviewed.click()
        self.assertIn("请重采", f.result.text())
        self.assertIsNone(f.draft)
        f.conditions[1][1].setText("200")
        f.chain.setText("另一块板")
        f.reuse.click()
        until(lambda: not w.library.jobs.pending)
        self.assertIn("未找到", f.persist.text())
        f.reviewed.click()
        self.assertIsNone(f.draft)
        self.assertIn("请重采", f.result.text())

    def test_old_count_after_clear_is_not_a_new_calibration(self):
        w, row = self.w, self.panel.sample
        w.an706_panel = self.panel
        w.is_an706 = lambda: True
        w.e4.calibrated = lambda *_: False
        state = row["e4"]
        state.update(state=0, flags=0, cal_version=0)
        row.update(cal_samples=1024)
        w.reason = QLabel(hint(row, row, False))
        view = SimpleNamespace(w=w, adc=QLabel(), bus=QCheckBox(), voltage=QLabel(), source=QLabel(),
                               show_bus=Mock(), sample_status=QLabel(), cells=[])
        Device.refresh_adc(view, row, "待校准")
        for phrase in ("PL 历史 1024 点", "本轮未校准", "CTRL_EN"):
            self.assertIn(phrase, view.sample_status.text())
        self.assertIn("运行参考许可 未授予", self.form.readback.text())
        state["state"] = 2
        row.update(cal_samples=39, adc_quality=CAL_BUSY)
        Device.refresh_adc(view, row, "待校准")
        self.assertIn("本轮 39 / 1024 点", view.sample_status.text())

    def test_recording_and_p3(self):
        f, w = self.form, self.w
        path, w.trend_file = w.trend_file, None
        self.feed(56)
        f.collect[0].click()
        self.assertIn("开启 PC", f.result.text())
        f.start_record.click()
        w.choose_trend_file.assert_called_once()
        w.trend_file = path
        self.feed(56, flags=32768)
        self.feed(56, flags=32768)
        self.assertEqual(f.measurement.currentData(), P3)
        self.assertEqual(f.request_relay.text(), "请求继电器吸合")
        self.assertIn("无已验证方法请勿操作", f.precharge.text())
        self.assertIn("P3 单侧电压或等待时间均不能证明预充完成", f.precharge.text())
        self.feed(56, flags=32768 | 32, closed=True)
        self.assertIn("人工预充许可已生效", f.precharge.text())
        self.assertIn("触点未核实", f.relay.text())
        f.inputs[0][0].setText("12.5")
        f.collect[0].click()
        self.assertIsNone(f.windows[0])
        self.assertIn("确认吸合", f.result.text())
        self.collect(0, flags=32768 | 32 | 64, closed=True)
        self.assertIn("逻辑开", f.relay.text())
        self.assertIn("空载稳定后测 P3", f.precharge.text())
        self.assertEqual(f.windows[0]["measurement"], P3)
        self.assertIsNone(f.live_context())
        w.fresh_status = lambda: {}
        f.refresh_status()
        self.assertIn("状态未知", f.relay.text())
        self.assertNotIn("已生效", f.precharge.text())
        w.fresh_status = lambda: self.panel.sample
        self.feed(56)
        self.assertFalse(f.in_mode)
        self.assertIsNotNone(f.windows[0])
        self.assertIn("RELCON 逻辑关", f.relay.text())
        self.assertIn("无已验证方法请勿操作", f.precharge.text())


if __name__ == "__main__":
    unittest.main()
