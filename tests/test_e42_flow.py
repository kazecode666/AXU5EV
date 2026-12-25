"""App3, real Qt controls and both C endpoints. In-process PL stimuli, localhost only."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch
import uuid

from test_motor_control_studio import (Action, QApplication, QFontDatabase, QSettings, ROOT,
                                       Studio, csv_rows, style, until, native_compiler, Loopback, build_fixture)
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QPainter, QPixmap, QColor, QPen, QFont


def capture(w, path, caption, *targets):
    """Render a labelled test capture. Keep the unannotated grab alongside it locally."""
    QApplication.processEvents()
    view = w.grab()
    w.test_images[path.with_suffix(".original.png")] = view
    out = QPixmap(view.width(), view.height()+52)
    out.fill(QColor("#102f45"))
    painter = QPainter(out)
    try:
        painter.drawPixmap(0, 52, view)
        painter.setFont(QFont("Microsoft YaHei", 12))
        painter.setPen(Qt.GlobalColor.white)
        painter.drawText(20, 34, "E4-2   |   离线 Qt · 双核 C 回环 · 模拟 PL · 无实板     " + caption)
        for i, target in enumerate(targets, 1):
            assert target.isVisible(), target.objectName()
            pos = target.mapTo(w, QPoint(0, 0)) + QPoint(0, 52)
            box = QRect(pos, target.size()).adjusted(-2, -2, 2, 2)
            painter.setPen(QPen(QColor("#e65a17"), 3))
            painter.drawRoundedRect(box, 4, 4)
            dot = QRect(max(box.left()-10, 0), box.top()-12, 22, 22)
            painter.fillRect(dot, QColor("#a33107"))
            painter.setPen(Qt.GlobalColor.white)
            painter.drawText(dot, Qt.AlignmentFlag.AlignCenter, str(i))
    finally:
        painter.end()
    w.test_images[path] = out


class Flow(unittest.TestCase):
    def test_app3(self):
        app = QApplication.instance() or QApplication([])
        if Path("C:/Windows/Fonts/msyh.ttc").is_file():
            QFontDatabase.addApplicationFont("C:/Windows/Fonts/msyh.ttc")
        style(app)
        root = ROOT / ".runtime/e4/app3" / uuid.uuid4().hex
        root.mkdir(parents=True)
        print("Output", root, flush=True)
        lib = build_fixture(native_compiler(), root, 3, unified=True, mbdl4=True, e2=True, e4=True,
                            run=ROOT / ".runtime/e4/ert175/formal")
        settings = QSettings(str(root / "isolated.ini"), QSettings.Format.IniFormat)
        settings.setValue("experimentRoot", str(root / "records"))
        with patch("scripts.motor_control_studio.window.QSettings", return_value=settings), Loopback(lib) as board:
            lib.fixture_e2_stream(1)
            lib.fixture_e4_fault(13)
            def advance_poll(packet):
                # Space the synthetic trends by roughly 0.05 s of PL time per PC poll.
                # Explicitly step recovery and busy calibration below.
                row = json.loads(packet)
                if "sample" in row:
                    e4 = row["e4"]
                    if e4["state"] == 0 or (e4["state"] == 1 and
                                            (e4["flags"] & 1 or not e4["flags"] & 512)):
                        lib.fixture_advance(470, 0)

            board.reply_hook = advance_poll
            w = Studio("127.0.0.1", board.port, demo_port=board.port)
            w.test_images = {}
            w.resize(1710, 1020)
            w.show()
            a, e = w.an706_panel, w.e4

            def refresh():
                d = w.diagnostics
                d.period.setCurrentIndex(0)
                until(lambda: not d.pending)
                old = d.snapshot
                d.read.click()
                until(lambda: d.snapshot is not old and not d.pending)

            def confirm(button):
                samples(2)
                until(lambda: button.isEnabled() and e.fresh_sample() and w.fresh_status())
                button.click()
                self.assertTrue(e.pending and e.confirm.isEnabled())
                e.confirm.click()

            def samples(count=3):
                before = w.experiments.pc.count
                until(lambda: w.experiments.pc.count >= before + count)

            try:
                w.connect_button.click()
                until(lambda: w.control and w.latest)
                self.assertEqual(w.identity["application_id"], 0x45344103)
                self.assertFalse(w.identity["trip_ready"])
                w.library.name.setText("E4-2 离线模拟 · 无实板")
                w.trend_flat_adc.setChecked(True)
                w.trend_window.setCurrentIndex(w.trend_window.findData(10))
                until(lambda: w.quick_prep["开启编码器反馈"].isEnabled() and
                      w.latest.get("qep_buffer_requested") is False and w.control["e4"]["state"] == 0)
                self.assertFalse(w.actions[Action.CAUSE_CLEARED].isEnabled() or a.apply.isEnabled())
                capture(w, root/"start.png", "① 核对禁驱动版本     ② 开始趋势     ③ 开启反馈",
                        w.profile_badge, w.record_button, w.quick_prep["开启编码器反馈"])
                w.start_trend_button.click()
                until(lambda: w.trend_file is not None)
                path = w.trend_file.path
                samples()
                refresh()
                confirm(w.quick_prep["开启编码器反馈"])
                until(lambda: a.operation is None and w.actions[Action.CAUSE_CLEARED].isEnabled())
                self.assertFalse(a.apply.isEnabled())
                self.assertEqual(w.latest["measurement_fault"], 13)
                self.assertEqual(lib.fixture_e4_resets(), 0)
                reset = w.actions[Action.CAUSE_CLEARED]
                reset.click()
                until(lambda: e.pending and e.confirm.isEnabled())
                capture(w, root/"reset.png", "① 本次故障与复位条件     ② 人工确认一次", e.prompt, e.confirm)
                # Check for new feedback after rendering. Never reuse an expired confirmation.
                samples(2)
                if not e.pending:
                    reset.click()
                self.assertTrue(e.pending and e.confirm.isEnabled())
                e.confirm.click()
                until(lambda: lib.fixture_e4_resets() == 1 and w.control["e4"]["flags"] & 4096)
                self.assertFalse(reset.isEnabled() or a.apply.isEnabled())
                print("PASS ERRI low, token bound, one PL write; still waiting for healthy feedback", flush=True)
                with board.lock:
                    lib.fixture_e4_fault(8)
                    lib.fixture_advance(110, 0)
                until(e.lamp.isEnabled)
                self.assertFalse(a.apply.isEnabled())
                samples()
                capture(w, root/"lamp.png", "① 连续双高后，独立核实实物灯态并确认     ② 异常时立即停止", e.lamp, w.actions[Action.STOP])
                confirm(e.lamp)  # Simulate the human step. No physical indication is observed.
                until(a.apply.isEnabled)
                self.assertFalse(a.columns[4][0].isChecked() or a.columns[4][1].text())
                confirm(w.quick_prep["应用采样参数"])
                until(lambda: a.operation is None and w.latest["active_enable"] == 7)
                samples()
                self.assertIsNone(w.latest["vdc_v"])
                self.assertEqual(w.latest["adc_lanes"][4]["raw"], 3656)
                self.assertFalse(w.latest["foc_vdc_valid"])
                print("PASS double high, separate lamp step (simulated), mask=7 raw=3656 bus=null", flush=True)
                confirm(w.quick_prep["三相零点校准"])
                until(lambda: w.control["e4"]["state"] == 2)
                with board.lock:
                    lib.fixture_advance(480, 0)
                samples(2)
                with board.lock:
                    lib.fixture_advance(550, 0)
                until(lambda: a.operation is None and w.latest["e4"]["flags"] & 2)
                samples()
                self.assertEqual(w.latest["e4"]["state"], 1)
                self.assertFalse(w.latest["reference_permitted"])
                self.assertEqual(w.latest["cal_samples"], 1024)
                self.assertEqual(w.latest["current_sum_a"], 0)
                self.assertFalse(w.actions[Action.ARM].isEnabled() or w.actions[Action.CLEAR].isEnabled())
                w.nav[1].click()
                w.device.select(0)
                samples(2)
                capture(w, root/"cal.png", "① 仅应用三相参数     ② 三相零点校准     ③ 核对活动零偏", a.apply, a.zero, a.active)
                refresh()
                w.nav[0].click()
                samples(2)
                print("PASS 1024 points, sum=0, FEEDBACK, no reference, power actions denied", flush=True)
                w.actions[Action.STOP].click()
                until(lambda: a.operation is None and w.latest["e4"]["state"] == 0 and not w.latest["qep_buffer_requested"])
                samples()
                refresh()
                samples(2)
                capture(w, root/"stop.png", "① 立即停止     ② 停止趋势，随后到实验记录回看", w.actions[Action.STOP], w.stop_trend_button)
                w.stop_trend_button.click()
                key = str(path.absolute())
                until(lambda: key in w.experiments.index and not w.library.jobs.pending)
                w.nav[2].click()
                w.experiments.note.setText("全流程为离线模拟，现场灯态、引脚及仪表均 NOT_RUN")
                w.experiments.save()
                w.experiments.open_entry()
                until(lambda: w.records.raw_path == path and w.records.export.isEnabled())
                capture(w, root/"records.png", "① 记录现场备注     ② 导出本次记录", w.experiments.note, w.records.export)
                w.records.export.click()
                until(lambda: w.experiments.index[key].get("exports") and not w.library.jobs.pending)
                data = json.loads((path.parent/"experiment.json").read_text(encoding="utf-8-sig"))
                ev = data["e42"]
                print("Events", [x["kind"] for x in ev["events"]], flush=True)
                self.assertEqual({p["stage"] for p in ev["phase_windows"]}, {"before", "after"})
                self.assertTrue(ev["stop_checks"][-1]["fresh_sample"]["idle_readback"])
                self.assertTrue(len(ev["diagnostics"]) >= 3)
                self.assertTrue(all(s["delta"] and not s["delta"]["overruns"] and not s["delta"]["rejects"]
                                    for s in ev["diagnostics"][1:]))
                self.assertEqual(ev["phase_windows"][-1]["bias_count"], [10813, 10812, 10814])
                self.assertTrue({"pl_reset_ack", "healthy_after_reset", "operator_note", "post_stop"}
                                <= {event["kind"] for event in ev["events"]})
                rows = csv_rows(path)
                self.assertEqual(rows[-1]["e4_state"], "0")
                self.assertTrue(all(not int(row["e4_drive_status"]) & 31 for row in rows))
                self.assertTrue(all(row["vdc_v_valid"] == "0" and not row["vdc_v [V]"]
                                    and row["e4_precharged"] == "False" for row in rows))
                self.assertIn("PL复位", " ".join(row["e4_events"] for row in rows))
                self.assertTrue((path.parent/data["exports"][-1]).is_file())
                print("PASS STOP readback, diagnostics, saved/reopened/exported", len(rows), "samples", flush=True)
                w.disconnect_button.click()
                until(lambda: w.worker is None)
                self.assertEqual(lib.fixture_e4_resets(), 1)
                self.assertEqual(lib.fixture_e4_power_requests(), 0)
            except Exception:
                print("Failure context", w.notice.text(), a.summary.text(), w.reason.text(), flush=True)
                w.grab().save(str(root/"failure.png"))
                raise
            finally:
                w.close()
                until(lambda: w.worker is None and not w.library.jobs.pending)
                for target, image in w.test_images.items():
                    self.assertTrue(image.save(str(target)))


if __name__ == "__main__":
    unittest.main()
