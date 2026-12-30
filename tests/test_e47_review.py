"""PR117 offline acceptance. No connection to the target or writes to field media."""
import csv
import gc
import hashlib
import json
import os
from pathlib import Path
from shutil import copyfile
from statistics import mean
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4
from zipfile import ZipFile

from test_motor_control_studio import QApplication, QFontDatabase, QSettings, QTest, Qt, ROOT, Studio, style, until
from scripts.motor_control_studio.e42_recording import Evidence
from scripts.motor_control_studio.telemetry import load_record
from scripts.motor_control_studio.e4 import Action, E4Panel


class Permit(unittest.TestCase):
    """Deliver replies and status separately, including stale packets and wrap."""

    def setUp(self):
        self.s = dict(boot=1, net_boot=2, armed=False, drive_status=0, clear_confirmed=False, r5_frame=45,
                      e4=dict(state=3, wait=0, flags=15, cal_version=1, bus_version=2))
        self.frame = dict(qep_feedback_epoch=3, qep_feedback_qualified=True)
        w = Mock(disconnecting=False, actions={Action.ARM: Mock()})
        w.fresh_status.return_value = self.s
        e = self.e = E4Panel.__new__(E4Panel)
        e.w, e.permit, e.permit_serial = w, None, 0
        e.gate = Mock(blocked=False)
        e.fresh_sample = lambda: self.frame
        e.calibrated = lambda *args: True
        for name in ("bus_for_power", "power_ready"):
            self.enterContext(patch("scripts.motor_control_studio.e4." + name, return_value=True))

    def reply(self, op, ticket=1, decision=0, frame=45):
        self.e.permit_packet("reply", (op, dict(permit_ticket=ticket, r5_frame=frame, decision=decision)))

    def operations(self):
        return [call.args[1] for call in self.e.w.send.call_args_list]

    def test_request(self):
        e, s = self.e, self.s
        e.request_permit()
        e.request_permit()
        e.permit_packet("status", dict(s, clear_confirmed=True, r5_frame=46))
        self.reply(Action.CLEAR, frame=0xffffffff)
        e.permit_packet("status", dict(s, r5_frame=0))
        self.assertEqual(self.operations(), [Action.CLEAR])
        s.update(r5_frame=0, clear_confirmed=True)
        e.permit_packet("status", s)
        self.reply(Action.ARM_MBDL4, frame=1)
        self.assertIsNotNone(e.permit)
        s.update(armed=True, clear_confirmed=False, r5_frame=2)
        s["e4"]["state"] = 4
        e.permit_packet("status", s)
        self.assertIsNone(e.permit)
        self.assertIn("许可已获得", e.permit_note)
        self.assertEqual(self.operations(), [Action.CLEAR, Action.ARM_MBDL4])

    def test_already_clear(self):
        self.s["clear_confirmed"] = True
        self.e.request_permit()
        self.reply(Action.ARM_MBDL4, decision=4)
        self.assertIn("未通过", self.e.permit_note)
        self.assertEqual(self.operations(), [Action.ARM_MBDL4])


@unittest.skipUnless(os.environ.get("E4_FIELD_RECORDS"), "provide the local PR117 field archive")
class Replay(unittest.TestCase):
    def test_app18_exit(self):
        from scripts.motor_control_studio.e42_recording import summary
        from scripts.motor_control_studio.parameters import APP18

        root = Path(os.environ["E4_FIELD_RECORDS"])
        trend, trace = sorted(root.glob("*E4-5至E4-7_三闭环连续运行实验_00[89]"))
        data, window = (json.loads((d / "experiment.json").read_bytes()) for d in (trend, trace))
        self.assertEqual(data["round_id"], window["round_id"])
        record = data["e42"]
        self.assertEqual(record["boot_ids"], window["e42"]["boot_ids"])
        for bundle in (record, window["e42"]):
            self.assertEqual(bundle["a53_commit"], APP18)
            self.assertEqual(bundle["r5_commit"], APP18)
        fault = record["first_fault"]
        packet = json.loads(next(trend.glob("fault_*.json")).read_bytes())
        self.assertEqual(packet, record["fault_sample"])
        info, rows = load_record(trace / window["raw"])
        self.assertEqual((info["missed"], len(rows)), (0, 102))
        sid = rows[-1]["sample_id"]
        self.assertEqual(packet["sample"]["sample_id"], sid)
        self.assertEqual([fault[k] for k in ("first_sample", "pwm_off_sample", "break_sample")], [sid]*3)
        self.assertEqual([fault[k] for k in ("first_reason", "first_stage", "first_target", "step", "break_mask")],
                         [22, 3, 1, 4, 1])
        self.assertTrue(fault["first_current_valid"])
        self.assertEqual(fault["first_peak_q24"], round(-rows[-1]["ib_a"] * 2**24))
        self.assertEqual((rows[-1]["speed_mm_s"], rows[-1]["speed_ref_mm_s"]), (0, 0))
        self.assertIsNone(rows[-1]["id_ref_a"])
        self.assertIsNone(rows[-1]["iq_ref_a"])
        text = "\n".join(summary(data))
        for part in ("码 22", f"上次中断 单相绝对值 #{sid}", "当时 PL 3 / 请求 1"):
            self.assertIn(part, text)

    def test_field(self):
        base = Path(os.environ["E4_FIELD_RECORDS"])
        folders = sorted(base.glob("*E4-4B_对齐退出复测与连续闭环实验_00[567]"))
        self.assertEqual(len(folders), 3)

        def hashes():
            return {p: hashlib.sha256(p.read_bytes()).hexdigest() for d in folders for p in d.iterdir() if p.is_file()}

        before = hashes()
        meta = [json.loads((d / "experiment.json").read_bytes()) for d in folders]
        pc, unload, step = [d / item["raw"] for d, item in zip(folders, meta)]
        with pc.open(encoding="utf-8-sig") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), 12383)
        after = [r for r in rows if r["e4_state"] == "11"]
        self.assertEqual(len(after), 2495)
        self.assertTrue(all(r["ia_a [A]"] and r["ib_a [A]"] and r["ic_a [A]"]
                            and not any(r[k] for k in ("id_a [A]", "iq_a [A]", "ud_v [V]", "uq_v [V]")) for r in after))
        adc = [k for k in rows[0] if k.startswith("adc_ch")]
        self.assertEqual(len(adc), 10)
        self.assertTrue(all(all(r[k] for k in adc) for r in rows))
        hz = 50_000_000
        tick = meta[0]["e42"]["fault_sample"]["sample"]["tick"]
        key = "pl_tick [50 MHz ticks]"
        self.assertAlmostEqual((int(rows[-1][key]) - tick) / hz, 286, delta=1)
        back = [r for r in rows if 58490170000 <= int(r[key]) < tick]
        samples = [r for r in back if r["e4_state"] == "9"]
        self.assertEqual((len(samples), len(back)-len(samples)), (87, 8))
        en = [r for r in rows if r["e4_state"] == "6"]
        peak = [max(abs(float(r[k])) for k in ("ia_a [A]", "ib_a [A]", "ic_a [A]")) for r in samples]
        self.assertEqual(sum(v > .1 for v in peak), 11)
        self.assertAlmostEqual(max(peak), .13488, places=5)
        print("zero / over 100 mA / max", len(samples), sum(v > .1 for v in peak), max(peak),
              "sum EN / PWM", *(mean(float(r["current_sum_a [A]"]) for r in group) for group in (en, samples)))
        info, fast = load_record(step)
        self.assertEqual(len(fast), 256)
        self.assertEqual((tick - info["trigger_tick"]) / hz, 22.5745)
        self.assertAlmostEqual(mean(r["id_a"] for r in fast[50:]), .12539, places=5)
        self.assertAlmostEqual(mean(r["iq_a"] for r in fast[50:]), -.00007, places=5)
        _, slow = load_record(unload)
        self.assertEqual((len(slow), sum(r["id_a"] is not None for r in slow)), (202, 101))
        print("unload sum", *(mean(sum(r[k] for k in ("ia_a", "ib_a", "ic_a")) for r in part)
                               for part in (slow[:101], slow[-100:])))
        out = ROOT / ".runtime" / "pr117" / uuid4().hex
        out.mkdir(parents=True)
        print("Replay", out, flush=True)
        settings = QSettings(str(out / "replay.ini"), QSettings.Format.IniFormat)
        settings.setValue("experimentRoot", str(out / "isolated"))
        app = QApplication.instance() or QApplication([])
        QFontDatabase.addApplicationFont("C:/Windows/Fonts/msyh.ttc")
        style(app)
        with patch("scripts.motor_control_studio.window.QSettings", return_value=settings), \
                patch("socket.create_connection", side_effect=AssertionError("offline only")), \
                patch("scripts.motor_control_studio.library.write_manifest", side_effect=AssertionError("read only")):
            w = Studio()
            try:
                w.resize(1780, 1060)
                w.show()
                w.nav[2].click()
                for d in folders:
                    w.library.scan(d)
                until(lambda: not w.library.jobs.pending, 20)
                e, r = w.experiments, w.records
                self.assertEqual(sum(not e.list.item(i).isHidden() for i in range(e.list.count())), 1)

                def jump(title, path=pc):
                    e.files.setChecked(False)
                    e.select_path(str(path))
                    labels = [e.jump.itemText(i) for i in range(e.jump.count())]
                    index = next(i for i, label in enumerate(labels) if label.startswith(title))
                    e.jump.setCurrentIndex(index)
                    e.jump.activated.emit(index)
                    until(lambda: not r.csv_job, 25)
                    self.assertFalse(any(x in r.file_state.text() + e.heading.text()
                                         for x in ("tick", "PC 趋势", "Trace", "采样号", ".csv", ".ndjson", "短窗")))

                c = r.charts
                c.choose((0,))
                c.selection.setCurrentIndex(c.selection.findData("ia_a"))

                def check_stats(title, interval=None):
                    visible = c.plots[c.indices[0]].viewRange()[0]
                    for n in c.indices:
                        self.assertEqual(c.plots[n].viewRange()[0], visible)
                    left, right = interval if interval is not None else visible
                    values = [sample["ia_a"] for x, sample in c.rows
                              if left <= x <= right and sample and sample.get("ia_a") is not None]
                    for part in (f"{left:.8g} 至 {right:.8g} s", f"ia 有效 {len(values)} 点",
                                 f"最小 {min(values):.7g}", f"最大 {max(values):.7g}", f"均值 {mean(values):.7g}"):
                        self.assertIn(part, c.stats.text())
                    print(title, left, right, " ".join(c.stats.text().splitlines()), flush=True)

                for title in ("整次实验", "初始对齐", "电流闭环", "退出超时"):
                    jump(title)
                    self.assertEqual(r.raw_path, pc)
                self.assertEqual(r.charts.fault_tick, tick)
                self.assertIn("已定位到退出超时", r.file_state.text())
                self.assertIn("早 41.900 毫秒", r.file_state.text())
                self.assertEqual(w.notice.text(), r.file_state.text())
                check_stats("fault")
                print("fault time", r.file_state.text(), flush=True)
                QTest.qWait(100)
                self.assertIn("码 17", e.overview.toPlainText())
                self.assertTrue(any(k[-1] == "latch" for k in r.charts.event_lines))
                self.assertTrue(w.grab().save(str(out / "fault.png")))
                jump("电流闭环")
                check_stats("current")
                left, right = c.plots[0].viewRange()[0]
                c.plots[0].setXRange(left+2, right-1, padding=0)
                c.manual_view(0, (True, False))
                check_stats("zoom")
                c.clear_cursor()
                c.place(left+3)
                c.place(left+4)
                c.scope_range.setCurrentIndex(1)
                interval = sorted(c.x[c.positions])
                jump("电流闭环")
                self.assertEqual(c.scope_range.currentIndex(), 1)
                check_stats("AB", interval)
                c.scope_range.setCurrentIndex(0)
                for title, path in (("对齐卸流", unload), ("电流阶跃", step)):
                    jump(title)
                    self.assertEqual(r.raw_path, path)
                    self.assertEqual(e.selected(), str(pc))
                    self.assertFalse(e.files.isChecked())
                    self.assertTrue(e.jump.isVisible())
                    self.assertIsNone(r.charts.fault_tick)
                    self.assertIn(title, e.heading.text())
                    self.assertIn("20.1 毫秒" if path == unload else "25.5 毫秒", e.heading.text())
                    print("history", e.heading.text(), r.file_state.text(), flush=True)
                    QTest.qWait(100)
                self.assertTrue(w.grab().save(str(out / "step.png")))
                jump("退出超时")
                target = out / "round.zip"
                with patch("scripts.motor_control_studio.library.QFileDialog.getSaveFileName", return_value=(str(target), "")):
                    w.library.export_round()
                    until(lambda: not w.library.jobs.pending, 20)
                with ZipFile(target) as archive:
                    self.assertEqual(sum(n.endswith("experiment.json") for n in archive.namelist()), 3)
                    self.assertEqual(sum(n.endswith(".ndjson") for n in archive.namelist()), 2)
                    self.assertTrue(any(n.endswith("trend.csv") for n in archive.namelist()))
                QTest.qWait(200)
                self.assertTrue(w.grab().save(str(out / "export.png")))

                observed = "已定位到首次观测到该状态的位置"
                jump("待运行")
                self.assertIn(observed, r.file_state.text())
                self.assertEqual(w.notice.text(), r.file_state.text())
                ready = next(m for m in meta[0]["e42"]["markers"] if m["label"] == "READY")
                self.assertIn(f"首次观测 tick {ready['observed']}", r.file_state.toolTip())
                self.assertIn("待运行", e.timeline.toPlainText())
                self.assertNotIn("READY", e.timeline.toPlainText())
                self.assertIn("READY", e.details.toPlainText())
                print("ready", r.file_state.text(), r.file_state.toolTip(), flush=True)
                self.assertTrue(w.grab().save(str(out / "observed.png")))

                # Import just the raw files, without manifests or a shared round.
                trend, capture = out / "独立记录.csv", out / "独立捕获.ndjson"
                for original, path, source, title in ((pc, trend, "PC 趋势", "全程记录"),
                                                       (step, capture, "Trace", "单次捕获")):
                    copyfile(original, path)
                    r.open_record(path)
                    until(lambda: not r.csv_job, 25)
                    entry = e.index[str(path)]
                    self.assertIsNone(e.group(entry))
                    self.assertEqual(entry["source"], source)
                    for text in (e.list.currentItem().text(), e.heading.text(), e.overview.toPlainText()):
                        self.assertIn(title, text)
                        self.assertNotIn(source, text)
                    print("import", e.list.currentItem().text(), flush=True)
                for i in range(e.list.count()):
                    e.list.item(i).setCheckState(Qt.CheckState.Unchecked)
                w.library.export_round()
                self.assertIn("请先", w.notice.text())
                self.assertIn("全程记录和单次捕获", w.notice.text())
                for path in (trend, capture):
                    e.select_path(str(path))
                    e.list.currentItem().setCheckState(Qt.CheckState.Checked)
                e.start_compare()
                self.assertIn("请选择同类记录", w.notice.text())
                self.assertIn("全程记录和单次捕获", w.notice.text())
                self.assertTrue(w.grab().save(str(out / "imports.png")))

                # Collect the temporary Qt objects on the GUI thread before
                # StudioCSV starts another long page scan (PySide on Windows).
                gc.collect()
                # Same seek point, different provenance. Exercise both shortcut and event rows.
                at = int(rows[110][key])
                e.index[str(trend)]["e42"] = dict(Evidence({}).report, markers=[
                    dict(label="电流启动已采用 #1", tick=at, observed=at, exact=True),
                    dict(label="位置启动已采用 #2", tick=at, observed=at, exact=False),
                    dict(label="位置到位", observed=at, exact=True),
                ])
                for title, message in (("电流闭环", "正好采到事件时刻"), ("电流启动", "正好采到事件时刻"),
                                       ("位置闭环", observed), ("位置启动", observed), ("位置到位", observed)):
                    jump(title, trend)
                    self.assertIn(message, r.file_state.text())
                    self.assertEqual(w.notice.text(), r.file_state.text())
                    print("seek", r.file_state.text(), flush=True)
            finally:
                w.close()
                QTest.qWait(100)
                self.assertEqual(before, hashes())
