"""Click Studio against C firmware via an in-process replacement for the socket."""

import ctypes
import json
import os
from pathlib import Path
import sys
from threading import Event
from time import monotonic
import unittest
from unittest.mock import patch
import uuid

from test_motor_control_studio import (Action, QApplication, QSettings, ROOT, Studio,
                                       build_fixture, csv_rows, native_compiler, style, until)
from PySide6.QtGui import QFontDatabase
from scripts.e3_encon import ticket
from scripts.motor_control_studio.worker import candidate, RequestError


class Wire:
    def __init__(self, lib):
        self.c = lib
        self.log = []
        self.hold, self.release = Event(), Event()
        self.connections = 0
        self.fault = 8
        self.active = None
        self.hook = None

    def connect(self, address, **kwargs):
        assert address == ("127.0.0.1", 5002)
        self.connections += 1
        self.c.EthSessionReset()
        return self

    def settimeout(self, timeout):
        pass

    def close(self):
        self.c.fixture_e2_disconnect()

    def sendall(self, data):
        _, verb, *args = data.decode().split()
        if hasattr(self.c, "fixture_fault"):
            self.c.fixture_fault(self.fault)
        if not self.active and verb == "status" and self.log and self.log[-1][0] == "sample":
            self.c.fixture_advance(980, 0)  # simulate Studio's 100 ms idle poll
        if self.active and verb == "status" and monotonic() - self.active >= .12:
            self.c.fixture_advance(1050, 0)
        self.active = monotonic() if verb in ("e3-encon", "e3-relcon") else None
        if not hasattr(self.c, "fixture_fault") and verb == "sample":
            self.c.fixture_advance(980, 0)
        self.c.fixture_e2_poll()
        buf = ctypes.create_string_buffer(4096)
        line = data.strip()
        n = self.c.motor_control_reply(buf, len(buf), line, len(line))
        self.row = json.loads(buf.raw[:n])
        self.log.append((verb, args, self.row))
        if self.hook:
            self.hook(verb, self.row)

    def recv(self, count):
        return json.dumps(self.row).encode() + b"\n"


def click(widget):
    assert widget.isEnabled() and widget.isVisible(), widget.text()
    widget.click()


class E3Studio(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(os.environ.get("E3_STUDIO_DIR", ROOT / ".runtime/studio" / uuid.uuid4().hex))
        cls.root.mkdir(parents=True, exist_ok=True)
        cls.app = QApplication.instance() or QApplication([])
        font = Path("C:/Windows/Fonts/msyh.ttc")
        if font.is_file():
            QFontDatabase.addApplicationFont(str(font))
        style(cls.app)
        if not native_compiler():
            raise unittest.SkipTest("native GCC required")
        cls.lib = build_fixture(native_compiler(), cls.root, 3, unified=True, mbdl4=True, e2=True, e3=3)

        cls.lib.fixture_e2_stream(1)
        cls.lib.fixture_boot()
        cls.lib.fixture_e2_boot()

    def setUp(self):
        self.dest = self.root / uuid.uuid4().hex
        self.dest.mkdir()
        local = QSettings(str(self.dest / "test.ini"), QSettings.Format.IniFormat)
        local.setValue("experimentRoot", str(self.dest))
        self.wire = Wire(self.lib)
        self.log = self.wire.log
        for hook in (patch("scripts.motor_control_studio.window.QSettings", return_value=local),
                     patch("socket.create_connection", self.wire.connect)):
            hook.start()
            self.addCleanup(hook.stop)
        self.w = Studio("127.0.0.1", 5002, demo_port=5002)
        self.panel = self.w.e3
        self.w.resize(1920, 1080)
        self.w.show()
        QApplication.processEvents()
        self.addCleanup(self.shutdown)
        self.assertIsNone(self.w.worker)

    def shutdown(self):
        self.wire.release.set()
        self.w.close()
        until(lambda: not self.w.worker and not self.w.library.jobs.pending)

    def connect(self):
        click(self.w.connect_button)
        until(lambda: self.panel.folder is not None or not self.w.worker)
        self.assertTrue(self.panel.enabled, self.w.notice.text())

    def snapshot(self, name):
        tick = self.w.latest["tick"]
        until(lambda: self.w.latest.get("tick") != tick)
        QApplication.processEvents()
        self.assertTrue(self.w.grab().save(str(self.root / (name + ".png"))))

    def start(self, key, mode=0):
        p = self.panel
        until(lambda: p.allowed() and monotonic() - p.last < .15 and self.w.worker.e3.ready)
        self.old = p.folder
        p.mode.setCurrentIndex(mode)
        click(p.buttons[key])
        if key == "F_Reset":
            self.assertFalse(p.confirm.isEnabled())
            p.cleared.click()
        self.assertEqual(p.pending, key, p.permission.text())
        click(p.confirm)
        self.assertTrue(p.busy, (self.w.notice.text(), p.outcome.text(), p.permission.text(),
                                 monotonic() - p.last, self.w.worker.e3.ready))

    def finish(self):
        until(lambda: self.panel.folder != self.old or not self.w.worker)
        self.assertTrue(self.w.worker, self.w.notice.text())
        until(self.panel.allowed)
        rows = [json.loads(line) for line in (self.panel.folder / "session.ndjson").read_text(
            encoding="utf8").splitlines()]
        self.assertTrue(rows[-1]["stopped"], rows[-1])
        return rows

    def test_operations(self):
        self.connect()
        w, p = self.w, self.panel
        self.assertIn("PWM 禁止", w.profile_badge.text())
        self.assertIs(w.columns.widget(2), w.workspace.tuning)
        self.assertEqual(w.workspace.tuning.filter.currentText(), "控制与联锁")
        self.assertTrue(all(not btn.isEnabled() for op, btn in w.actions.items() if op != Action.STOP))
        for field in ("application_id", "params", "single_action", "external_outputs",
                      "mbdl4_control", "pl_interface_id", "control_core", "read_only"):
            with self.assertRaises(RequestError):
                candidate(dict(w.identity, **{field: None}))
        with self.assertRaises(RequestError):
            candidate(dict(w.identity, build_id="mbdl4-e3-encon-1"))
        click(p.buttons["ENCON"])
        click(w.nav[1])
        self.assertFalse(p.pending)
        click(w.nav[0])
        w.workspace.activate("标准布局")
        w.send_action(Action.ARM)
        w.send("request", "diagnostics")
        until(lambda: len(w.timeline.rows) >= 22)
        self.assertTrue(all(v in ("version", "sample", "status") for v, *_ in self.log))
        w.trend_window.setCurrentIndex(0)
        self.snapshot("e3-main")
        click(w.nav[1])
        self.assertIs(w.tabs.currentWidget(), w.device)
        w.device.select(0)
        self.snapshot("e3-device")
        click(w.nav[0])
        for key, mode, verb, cancel, fault in (("buffer", 0, None, "command", 8),
                                               ("RELCON", 0, "e3-relcon", "e3-revoke", 8),
                                               ("ENCON", 1, "e3-encon", "command", 8),
                                               ("ENCON", 2, "e3-encon", "command", 8),
                                               ("F_Reset", 0, "e3-f-reset", "command", 13)):
            self.wire.fault = fault
            self.start(key, mode)
            rows = self.finish()
            self.assertFalse(rows[-1]["error"], p.receipt.text() + str(rows[-1]))
            self.assertFalse(p.cleared.isChecked())
            events = [r["event"] for r in rows[2:-1]]
            self.assertEqual(events, ["status", "sample", "e3-open", "sample", "sample"] +
                             ([verb, "status" if mode == 2 else "sample"] if verb else []) +
                             [cancel, "status", "sample"])
        self.start("ENCON")
        rows = self.finish()
        self.assertIn("ERRI", rows[-1]["error"])
        self.assertTrue(any(r.get("e3_status", 0) & 64 for r in rows))
        self.assertNotIn("e3-encon", [r["event"] for r in rows])
        until(lambda: not p.busy and "STOP" in p.receipt.text())
        self.snapshot("e3-rejected")
        click(w.nav[2])
        self.snapshot("e3-history")
        history = p.history
        self.assertIs(w.tabs.currentWidget(), w.experiments)
        self.assertIn("ERRI", history.summary.toPlainText())
        history.table.cellWidget(2, 0).setCurrentText("联锁拒绝")
        history.table.item(3, 0).setText("离线模拟 · 未听测")
        click(history.save_button)
        history.export(self.dest)
        until(lambda: not w.library.jobs.pending)
        folder = self.dest / p.folder.name
        record = csv_rows(folder / "record.csv")[0]
        self.assertEqual(record["接口实测"], "NOT_RUN")
        self.assertEqual(record["驱动响应"], "NOT_RUN")
        self.assertEqual(record["综合分类"], "联锁拒绝")
        self.assertEqual((folder / "session.ndjson").read_bytes(), (p.folder / "session.ndjson").read_bytes())
        # Reopen the original 226d401 record format (no SAME_FRAME event).
        exp = w.experiments
        exp.list.setCurrentRow(1)
        exp.list.setCurrentRow(0)
        self.assertEqual(history.table.cellWidget(2, 0).currentText(), "联锁拒绝")
        self.assertEqual(history.table.item(3, 0).text(), "离线模拟 · 未听测")
        self.assertIn("ERRI", history.summary.toPlainText())
        for i, (verb, args, reply) in enumerate(self.log):
            if verb.startswith("e3-") and verb != "e3-revoke":
                self.assertEqual(self.log[i-1][0], "sample")
                self.assertEqual(args[:6], list(map(str, ticket(self.log[i-1][2]))))
                self.assertEqual(args[6:], ["CAUSE_CLEARED"] if verb == "e3-f-reset" else [])
            if verb == "command":
                self.assertEqual(args, ["4"] + ["0"] * 7)
        self.assertEqual(self.wire.connections, 1)

    def test_shared_workspace(self):
        w, p = self.w, self.panel
        t = w.workspace.tuning
        e2 = build_fixture(native_compiler(), self.root, 3, unified=True, mbdl4=True, e2=True)
        e2.fixture_e2_stream(1)
        e2.fixture_boot()
        e2.fixture_e2_boot()

        def connect_e2():
            self.wire.c = e2
            click(w.connect_button)
            until(lambda: w.latest or not w.worker)
            self.assertEqual(w.identity.get("build_id"), "mbdl4-e2-1", w.notice.text())
            self.assertTrue(t.editors)
            self.assertFalse(w.actions[Action.ARM].isEnabled())
            self.assertFalse(p.controls.isVisible())
            self.assertFalse(p.pending)
            self.assertIs(w.columns.widget(2), t)
            self.assertNotIn("e3.ctrl_en", t.rows)

        def disconnect():
            click(w.disconnect_button)
            until(lambda: not w.worker)

        connect_e2()
        w.workspace.activate("标准布局")
        w.trend_window.setCurrentIndex(0)
        until(lambda: len(w.timeline.rows) >= 22)
        self.snapshot("e2-main")
        click(w.nav[1])
        click(w.device.buttons[0])
        self.snapshot("e2-device")
        click(w.nav[0])
        t.favorites.add("ia_a")
        before = w.workspace.snapshot()
        disconnect()
        self.wire.c = self.lib
        i = len(self.log)
        self.connect()
        self.assertIn("ia_a", t.favorites)
        self.assertFalse(t.editors)
        self.assertEqual(t.filter.currentText(), "控制与联锁")
        self.assertEqual(t.table.item(t.rows["e3.erri"], 1).text(), "反馈无效")
        self.assertEqual(t.table.item(t.rows["e3.erru"], 1).text(), "反馈无效")
        self.assertTrue(all(t.table.item(r, 2).text() == "只读" for r in t.rows.values()))
        self.assertFalse(t.wave.isEnabled())
        self.assertNotIn("查看采样与校准", w.empty_reason(0))
        self.assertFalse(w.an706_panel.isVisible())
        self.assertTrue(w.monitor.isVisible())
        self.assertEqual(w.monitor.values["ia_a"].text(), "1.0000")
        p.last -= 1
        p.refresh()
        self.assertFalse(p.allowed())
        self.assertEqual(t.table.item(t.rows["e3.erri"], 1).text(), "未知")
        until(p.allowed)
        t.query.setText("Udc")
        self.assertEqual(set(t.rows), {"vdc_v", "udc"})
        self.assertEqual(t.table.item(t.rows["udc"], 3).text(), "V")
        t.query.setText("ia")
        self.assertEqual(list(t.rows), ["ia_a"])
        t.query.clear()
        t.filter.setCurrentText("控制与联锁")
        t.table.selectRow(t.rows["e3.relcon"])
        t.star()
        self.assertIn("e3.relcon", t.favorites)
        t.sort(0)
        self.assertTrue(t.order_manual)
        t.table.selectRow(t.rows["vdc_v"])
        click(t.wave)
        self.assertTrue(w.charts.channels["vdc_v"].isChecked())
        self.assertGreater(len(w.charts.indices), 1)
        click(w.pause_draw)
        self.assertTrue(w.pause_draw.isChecked())
        click(w.pause_draw)
        until(p.allowed)
        click(p.buttons["F_Reset"])
        p.cleared.click()
        w.workspace.restore(before)
        self.assertFalse(p.pending)
        self.assertFalse(p.cleared.isChecked())
        self.assertFalse(t.editors)
        self.assertEqual(w.charts.indices, tuple(before["indices"]))
        for side in (0, 2):
            click(w.workspace.folds[side])
            self.assertFalse(w.columns.widget(side).isVisible())
            click(w.workspace.folds[side])
        until(lambda: p.allowed() and w.workspace.quick[Action.ENABLE][0].isEnabled())
        click(w.workspace.quick[Action.ENABLE][0])
        self.assertEqual(p.pending, "ENCON")
        w.workspace.activate("波形优先")
        self.assertFalse(p.pending)
        w.workspace.activate("标准布局")
        click(w.nav[1])
        for b in w.device.buttons:
            click(b)
            self.assertTrue(w.actions[Action.STOP].isEnabled())
        self.assertFalse(w.device.raw.isVisible())
        w.device.expand_raw.click()
        self.assertIn("0x45334103", w.device.raw.toPlainText())
        self.assertIn(w.identity["params"], w.device.raw.toPlainText())
        click(w.nav[2])
        self.assertTrue(w.actions[Action.STOP].isEnabled())
        self.assertTrue(w.actions[Action.STOP].isVisible())
        self.assertIs(w.tabs.currentWidget(), w.experiments)
        click(w.experiments.e3_mode)
        self.assertIs(w.experiments.stack.currentWidget(), w.records)
        click(w.experiments.e3_mode)
        self.assertIs(w.experiments.stack.currentWidget(), p.history)
        click(w.nav[0])
        w.send_action(Action.ARM)
        w.send_action(Action.ENABLE)
        w.send("request", "trace-status")
        w.send("an706-operation", 1, "calibrate")
        w.resize(1366, 768)
        until(lambda: w.width() == 1366 and p.fresh)
        self.assertTrue(w.actions[Action.STOP].isVisible())
        self.assertTrue(all(v in ("version", "sample", "status") for v, *_ in self.log[i:]))
        click(p.buttons["ENCON"])
        disconnect()
        i = len(self.log)
        connect_e2()
        self.assertFalse(any(v.startswith("e3-") or v == "command" for v, *_ in self.log[i:]))
        self.assertTrue(w.records.start.isEnabled())
        self.assertTrue(w.quick_prep["三相零点校准"].isVisible())
        self.assertIn("ia_a", t.favorites)

    def test_lost_reply(self):
        self.connect()

        def lost(verb, row):
            if verb == "e3-encon":
                raise TimeoutError("离线模拟 · 回执丢失")

        self.wire.hook = lost
        self.start("ENCON")
        until(lambda: not self.w.worker)
        self.assertIn("独立断能", self.w.notice.text())
        self.assertEqual(sum(v == "e3-encon" for v, *_ in self.log), 1)
        click(self.w.nav[2])
        self.w.open_e3_history()
        self.assertIn("状态未知", self.panel.history.summary.toPlainText())
        self.assertIn("回执丢失", self.panel.history.raw.toPlainText())
        self.assertEqual(self.wire.connections, 1)

    def test_abnormal_and_unconfirmed(self):
        def unsafe(verb, row):
            if verb == "status":
                row["stop_pending"] = True
        self.wire.hook = unsafe
        self.connect()
        w, p = self.w, self.panel
        self.assertIn("stop_pending", p.block)
        self.assertFalse(p.buttons["buffer"].isEnabled())
        click(w.actions[Action.STOP])
        until(lambda: not w.worker)
        self.assertIn("独立断能", w.notice.text())
        self.assertEqual(sum(v == "command" for v, *_ in self.log), 1)
        self.assertFalse(any(v.startswith("e3-") for v, *_ in self.log))

    def test_stop(self):
        self.connect()
        w, wire = self.w, self.wire

        def hold(verb, row):
            if verb == "e3-open":
                wire.hold.set()
                wire.release.wait(.28)

        wire.hook = hold
        self.start("RELCON")
        until(wire.hold.is_set)
        click(w.nav[1])
        self.assertFalse(w.worker.e3.submit("stop", "ENCON", False))
        click(w.actions[Action.STOP])
        wire.release.set()
        rows = self.finish()
        self.assertIn("STOP 优先", rows[-1]["error"])
        index = next(i for i, r in enumerate(self.log) if r[0] == "e3-open")
        self.assertEqual(self.log[index+1][0], "command")
        click(w.disconnect_button)
        until(lambda: not w.worker)
        i = len(self.log)
        self.connect()
        until(lambda: len(self.log) > i+7)
        self.assertFalse(any(v.startswith("e3-") for v, *_ in self.log[i:]))
        self.assertEqual(wire.connections, 2)


if __name__ == "__main__":
    unittest.main()
