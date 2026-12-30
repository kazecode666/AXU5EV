"""Record-library selection and ZIP export on real, disconnected Studio widgets."""

import json
from pathlib import Path
from tempfile import mkdtemp
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from test_motor_control_studio import QApplication, QFontDatabase, QSettings, QTest, Qt, Studio, style, until
from scripts.motor_control_studio.archive import META, write_manifest


def record(folder, trace, tick=None):
    folder.mkdir(parents=True)
    raw = folder / ("trace_002.ndjson" if trace else "trend.csv")
    raw.write_bytes(b'{"tick":84050}\r\n' if trace else b"\xef\xbb\xbftick,ia_a\r\n84050,-0.12\r\n")
    stat = raw.stat()
    data = dict(schema=1, state="已保存", raw=raw.name, source="Trace" if trace else "PC 趋势",
                category=folder.parent.name, name="同名实验", time="2026-12-12 11:12:13",
                file=[stat.st_size, stat.st_mtime_ns], note="", events=[])
    if tick is not None:
        sample = dict(sample_id=500, tick=tick, groups=2)
        packet = dict(boot=8, net_boot=3, latch=dict(first_sample=500), sample=sample)
        data["e42"] = dict(fault_sample=packet, phase_windows=[], diagnostics=[])
        (folder / "fault_8_500_001.json").write_text(json.dumps(packet, indent=2))
        # Identical name prefix and sample number, different PL tick after wrap.
        other = dict(packet, sample=dict(sample, tick=tick + 2**32))
        (folder / "fault_8_500_002.json").write_text(json.dumps(other))
    (folder / "wave.png").write_bytes(b"not part of the record")
    (folder / "trace.ndjson.partial").write_bytes(b"unfinished")
    write_manifest(folder, data)
    return raw


class BundleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        font = Path("C:/Windows/Fonts/msyh.ttc")
        if cls.app.platformName() == "offscreen" and font.is_file():
            QFontDatabase.addApplicationFont(str(font))
        style(cls.app)

    def setUp(self):
        self.root = Path(mkdtemp(prefix="studio-bundle-"))
        self.target = self.root / "选中记录.zip"
        base = self.root / "实验"
        # Same original directory name imported from two separate categories.
        self.pc = record(base / "甲" / "同名", False, 101)
        self.trace = record(base / "乙" / "同名", True, 102)
        self.other = record(base / "丙" / "同名", False)
        stray = (self.pc.parent / "fault_8_500_001.json").read_bytes()
        (self.other.parent / "fault_8_500_001.json").write_bytes(stray)
        (base / "首故障").mkdir()
        (base / "首故障" / "fault_8_500_003.json").write_bytes(stray)
        conf = QSettings(str(self.root / "isolated.ini"), QSettings.Format.IniFormat)
        conf.setValue("experimentRoot", str(base))
        with patch("scripts.motor_control_studio.window.QSettings", return_value=conf):
            self.w = Studio()
        self.addCleanup(self.w.close)
        self.e = self.w.experiments
        self.button = self.w.library.bundle_button
        self.w.resize(1152, 640)
        self.w.show()
        self.w.open_tool(self.w.records)
        until(lambda: self.button.isVisible() and not self.w.library.jobs.pending)
        self.assertEqual(self.e.list.count(), 3)
        self.assertIsNone(self.w.worker)
        self.assertEqual(self.button.text(), "导出本次实验")
        self.assertTrue(self.button.visibleRegion().contains(self.button.rect().center()))

    def check(self, path):
        for i in range(self.e.list.count()):
            item = self.e.list.item(i)
            if item.data(self.e.path_role) == str(path):
                self.e.list.setCurrentItem(item)
                QTest.keyClick(self.e.list, Qt.Key_Space)
                self.assertEqual(item.checkState(), Qt.CheckState.Checked)
                return
        self.fail(f"Missing row {path}")

    def click(self, target, *, prompt=True):
        choice = (str(target) if target else "", "ZIP (*.zip)")
        with patch("scripts.motor_control_studio.library.QFileDialog.getSaveFileName", return_value=choice) as dialog:
            QTest.mouseClick(self.button, Qt.LeftButton)
            self.assertEqual(dialog.call_count, int(prompt))
        until(lambda: not self.w.library.jobs.pending)
        self.assertTrue(self.button.isEnabled())
        return self.w.notice.text()

    def test_mixed_originals_isolated_and_compare_unchanged(self):
        self.w.resize(1280, 720)
        self.app.processEvents()
        self.assertGreaterEqual(self.e.list.viewport().height(), self.e.list.sizeHintForRow(0))
        self.assertTrue(self.button.visibleRegion().contains(self.button.rect().center()))
        self.check(self.pc)
        self.check(self.trace)
        self.e.compare.click()
        self.assertIn("请选择同类记录", self.w.notice.text())
        before = {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in self.w.library.root.glob("*/*/*") if p.is_file()}
        self.assertIn("已打包 2 份记录", self.click(self.target.with_suffix("")))
        with ZipFile(self.target) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(len(archive.namelist()), 6)
            for path in (self.pc, self.trace):
                member, = [name for name in archive.namelist() if name.endswith("/" + path.name)]
                folder, _ = member.split("/")
                self.assertTrue(folder.endswith("_同名"))
                for name in (META, path.name, "fault_8_500_001.json"):
                    self.assertEqual(archive.read(folder + "/" + name), before[path.parent / name][1])
        self.assertEqual(before, {p: (p.stat().st_mtime_ns, p.read_bytes())
                                  for p in self.w.library.root.glob("*/*/*") if p.is_file()})
        self.e.compare.click()
        self.assertIn("请选择同类记录", self.w.notice.text())

    def test_round_with_missing_fault_does_not_claim_complete(self):
        self.check(self.other)
        self.e.index[str(self.other)].update(round_id="single", device=dict(boot=8, net_boot=3, firmware_commit="a"),
                                             e42=dict(first_fault=dict(first_sample=500)))
        self.assertIn("首次故障详情未保存", self.click(self.target, prompt=False))
        self.assertFalse(self.target.exists())

    def test_single_visible_record_without_declared_fault(self):
        self.check(self.trace)
        self.check(self.other)
        self.e.query.setText("丙")
        self.assertIn("已打包 1 份记录", self.click(self.target))
        with ZipFile(self.target) as archive:
            self.assertEqual(sorted(archive.namelist()), ["001_同名/experiment.json", "001_同名/trend.csv"])
            self.assertEqual(archive.read("001_同名/experiment.json"), (self.other.parent / META).read_bytes())
        original = self.target.read_bytes()
        self.assertIn("压缩包已存在", self.click(self.target))
        self.assertEqual(original, self.target.read_bytes())

    def test_no_partial_or_unchecked_fallback(self):
        self.assertIn("请先", self.click(None, prompt=False))
        self.check(self.pc)
        self.assertIn("请先", self.click(None))
        self.check(self.trace)
        self.e.index[str(self.trace)]["state"] = "待下载"
        self.assertIn("已保存", self.click(None, prompt=False))
        self.e.index[str(self.trace)]["state"] = "已保存"
        self.pc.write_bytes(b"changed")
        self.assertIn("原始数据已变化", self.click(self.target))
        self.assertFalse(self.target.exists())
        manifest = self.trace.parent / META
        write_manifest(self.trace.parent, dict(json.loads(manifest.read_bytes()), raw="../trend.csv"))
        self.assertIn("清单与所选记录不符", self.click(self.target))
        self.assertFalse(self.target.exists())
        self.trace.rename(self.trace.with_suffix(".unavailable"))
        self.assertIn("缺少实验清单或原始数据", self.click(self.target))
        self.assertFalse(self.target.exists())

    def test_fast_checkpoint_excludes_wait_time(self):
        cap = SimpleNamespace(record=dict(channel_mask=31), params=None, evidence=None, capture_id=7,
                              events=[], elapsed=lambda: 99.31, path=self.trace)
        with patch.object(self.w.library, "save"):
            for state, label in (("高速记录中", "已就绪"), ("待下载", "待下载")):
                self.w.library.checkpoint(cap, state)
                self.assertEqual(cap.record["sampling"], "高速采样 · 10 kHz · " + label)
            cap.record.clear()
            self.w.library.checkpoint(cap, "记录中")
            self.assertEqual(cap.record["sampling"], "记录中 · 99.31 s")


if __name__ == "__main__":
    unittest.main()
