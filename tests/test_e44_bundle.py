"""Record-library selection and ZIP export on real, disconnected Studio widgets."""

import json
from pathlib import Path
from tempfile import mkdtemp
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from test_motor_control_studio import QApplication, QFontDatabase, QSettings, QTest, Qt, Studio, style, until
from scripts.motor_control_studio.archive import META, write_manifest, reserve
from scripts.motor_control_studio.experiments import Capture
from scripts.motor_control_studio.e42_recording import Evidence
from scripts.motor_control_studio.library import recover_trace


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
        self.assertIn("全程记录", self.e.list.currentItem().text())
        self.check(self.trace)
        self.assertIn("单次捕获", self.e.list.currentItem().text())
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

    device = dict(e4_schema=8, boot=8, net_boot=3, firmware_commit="app18", params=9)

    def round_pc(self):
        entry = self.e.index[str(self.other)]
        entry.update(device=self.device, round_id="original")
        write_manifest(self.other.parent, entry)
        self.e.select_path(str(self.other))
        return entry

    def reopen(self):
        self.e.list.clear()
        self.e.index.clear()
        self.w.library.scan(self.w.library.root)
        until(lambda: not self.w.library.jobs.pending)
        self.e.select_path(str(self.other))

    def late_fault(self, retry, new_fault=False):
        w, e = self.w, self.e
        fc = w.fault_capture
        fault = dict(first_reason=17, first_sample=503, first_state=10, step=2, exit_mode=1, state=11, flags=0)
        reply = dict(boot=8, net_boot=3, e4=fault, sample=dict(groups=2, tick=84050, sample_id=503))

        def begin(path, entry):
            cap = Capture(w)
            cap.path, cap.record = path, entry
            cap.evidence = Evidence(self.device)
            w.identity = self.device
            e.begin_pc(cap)
            w.trend_file = SimpleNamespace(path=path, close=path.stat)
            return cap.evidence.report

        def observe(frame, latch, sample=None):
            topic = "sample" if sample else "status"
            packet = dict(boot=8, net_boot=3, e4=latch, r5_frame=frame, **(sample or {}))
            e.observe_packet(topic, packet)
            fc.observe(topic, packet)

        with patch.object(w, "send") as send:
            begin(self.other, self.round_pc())
            observe(1, fault)
            if retry:
                fc.observe("fault-sample", dict(error="offline"))
                self.assertIn("重试", fc.text())
            w.identity = {}
            w.stop_trend()
            until(lambda: not w.library.jobs.pending)
            e.select_path(str(self.other))
            self.assertIn("首次故障详情未保存", self.click(self.target, prompt=False))
            entry = dict(e.index[str(self.pc)], device=self.device, round_id="next")
            entry.pop("e42")
            write_manifest(self.pc.parent, entry)
            report = begin(self.pc, entry)
            observe(2, fault)
            observe(3, fault, reply["sample"])
            self.assertIsNone(report["first_fault"])
            self.assertEqual(report["baseline"]["first_sample"], 503)
            self.assertFalse(report["markers"])
            if retry:
                fc.click()
            fc.observe("fault-sample", dict(reply, boot=9))
            self.assertFalse(fc.saved)
            if retry:
                with patch("scripts.motor_control_studio.fault_capture.write_manifest", side_effect=OSError("模拟写入失败")):
                    fc.observe("fault-sample", reply)
                    until(lambda: not w.library.jobs.pending)
                self.assertIn("重试保存", fc.text())
                self.assertIsNone(fc.saved)
                fc.click()
            else:
                fc.observe("fault-sample", reply)
            until(lambda: not w.library.jobs.pending)
            self.assertEqual(fc.saved.parent, self.other.parent)
            self.assertEqual(send.call_count, 2 if retry else 1)
            self.assertNotIn("fault_sample", report)
            self.assertEqual(e.index[str(self.other)]["e42"]["fault_sample"], fc.packet)
            if new_fault:
                observe(4, dict(state=0, flags=0, first_reason=0, first_sample=0))
                current = dict(fault, first_sample=1503)
                sample = dict(groups=2, tick=94050, sample_id=1503)
                observe(5, current, sample)
                fc.observe("fault-sample", dict(reply, e4=current, sample=sample))
                until(lambda: not w.library.jobs.pending)
                self.assertEqual(fc.saved.parent, self.pc.parent)
                self.assertEqual([m["sample_id"] for m in report["markers"] if m["label"] == "首故障"], [1503])
            w.identity = {}
            w.stop_trend()
            until(lambda: not w.library.jobs.pending)

        for attempt in range(2):
            if attempt:
                self.reopen()
            for path, group, sid in ((self.other, "original", 503), (self.pc, "next", 1503 if new_fault else None)):
                e.select_path(str(path))
                if sid:
                    self.assertIn("首次故障已保存", e.overview.toPlainText())
                target = self.root / f"{group}-{attempt}.zip"
                self.assertIn("已打包 1 份记录", self.click(target))
                with ZipFile(target) as z:
                    manifest, = [n for n in z.namelist() if n.endswith(META)]
                    data = json.loads(z.read(manifest))
                    self.assertEqual(data, json.loads((path.parent / META).read_bytes()))
                    self.assertEqual(data["round_id"], group)
                    report = data["e42"]
                    events = [v["first_sample"] for v in report["events"] if v["kind"] == "first_fault"]
                    self.assertEqual(events, [sid] if sid else [])
                    self.assertEqual(len(z.namelist()), 3 if sid else 2)
                    if sid:
                        sidecar, = [n for n in z.namelist() if f"fault_8_{sid}_" in n]
                        self.assertEqual(report["first_fault"]["first_sample"], sid)
                        self.assertEqual(report["fault_sample"], json.loads(z.read(sidecar)))
                        self.assertEqual(report["fault_sample"]["sample"]["sample_id"], sid)
                    else:
                        self.assertIsNone(report["first_fault"])
                        self.assertNotIn("fault_sample", report)

    def test_late_fault_after_stop_and_new_record(self):
        self.late_fault(False)

    def test_fault_retry_after_stop_and_new_record(self):
        self.late_fault(True)

    def test_new_fault_after_previous_latch_clears(self):
        self.late_fault(False, new_fault=True)

    def test_fault_without_recording_stays_standalone(self):
        w = self.w
        reply = dict(boot=8, net_boot=3, e4=dict(first_reason=17, first_sample=503),
                     sample=dict(groups=2, tick=84050, sample_id=503))
        with patch.object(w, "send"):
            w.identity = self.device
            w.fault_capture.observe("status", reply)
            w.fault_capture.observe("fault-sample", reply)
            w.identity = {}
        until(lambda: not w.library.jobs.pending)
        self.assertEqual(w.fault_capture.saved.parent, w.library.root / "首故障")
        self.assertEqual(json.loads(w.fault_capture.saved.read_bytes()), w.fault_capture.packet)

    def test_untriggered_capture_does_not_block_export(self):
        self.round_pc()
        entry = self.e.index[str(self.trace)]
        entry.update(device=self.device, round_id="original", state="未触发")
        entry.pop("file")
        self.assertIn("已打包 1 份记录", self.click(self.target))
        self.assertIn("未触发", self.e.overview.toPlainText())
        with ZipFile(self.target) as archive:
            self.assertFalse(any(n.endswith(".ndjson") for n in archive.namelist()))

    def test_pending_capture_disconnect_export_and_recovery(self):
        w, e = self.w, self.e
        pc = self.round_pc()
        cap = Capture(w)
        cap.path, cap.record = reserve(w.library.root, "丙", "模拟捕获", "Trace",
                                      dict(time=cap.time, device=self.device, events=[], channel_mask=47,
                                           round_id=pc["round_id"]))
        cap.capture_id = 23
        info = dict(capture_id=23, channel_mask=47, count=256, triggered=True, pl_ticks_hz=50_000_000,
                    unload_trigger=True, trigger_tick=84444, trigger_id=501, boot=8, net_boot=3)
        e.trace = cap
        with patch.object(w, "send") as send:
            e.trace_response(info)
            w.connection_finished()
            self.assertIsNone(e.trace)
            e.select_path(str(self.other))
            for _ in range(2):
                result = self.click(self.target, prompt=False)
                self.assertIn("本轮不完整", result)
                self.assertIn("开始卸流 · 已触发，波形尚未取回", result)
                self.assertFalse(self.target.exists())
                self.reopen()
            send.assert_not_called()
        path, data = recover_trace(w.library.root, self.device, info, "丙", "模拟捕获", cap.time)
        self.assertEqual(path, cap.path)
        self.assertEqual(data["round_id"], pc["round_id"])
        cap.record = data
        e.trace = cap
        w.library.checkpoint(cap, "下载失败 · 待重试")
        self.assertIn("下载失败 · 待重试", self.click(self.target, prompt=False))
        path.write_bytes(self.trace.read_bytes())
        e.trace_summaries[str(path)] = "10 kHz · 25.5 ms"
        e.register(path, cap, info, background=True)
        until(lambda: not w.library.jobs.pending)
        self.reopen()
        self.assertIn("已打包 2 份记录", self.click(self.target))
        with ZipFile(self.target) as z:
            self.assertEqual(sum(n.endswith(".ndjson") for n in z.namelist()), 1)
            self.assertEqual(sum(n.endswith(META) for n in z.namelist()), 2)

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
