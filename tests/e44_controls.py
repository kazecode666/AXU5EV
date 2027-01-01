"""E4-4B commissioning sequence shared with Flow's localhost-only C fixture."""
import json
from unittest.mock import patch
from zipfile import ZipFile
from math import isclose, isnan
from time import monotonic
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from test_motor_control_studio import Action, Mode, csv_rows, until
from scripts.motor_control_studio.selection import Phase, REF_KEYS, adopted
from scripts.motor_control_studio.charts import VOLTAGE_PHASES
from scripts.motor_control_studio.telemetry import load_record, export_csv


def commission(test, w, board, traffic, replies, samples, capture, *, fault=False, continuous=False, servo=False):
    """Exercise real input, controls, selection handshake and P0 adoption."""
    e, t = w.e4, w.workspace.tuning
    trend = w.trend_file.path
    root = w.library.root.parent
    evidence = []

    def state(stage):
        until(lambda: all(row and row["e4"]["state"] == stage
                          for row in (w.fresh_status(), e.fresh_sample())), 15)
        w.update_shared()

    def touch(item):
        until(lambda: item.isEnabled() and item.isVisible() and w.fresh_status() and e.fresh_sample()
              and monotonic() - min(w.monitor.received, w.status_time) < .15, 12)
        QTest.mousePress(item, Qt.MouseButton.LeftButton)
        w.update_shared()
        test.assertTrue(item.isDown(), (item.text(), w.reason.text(), item.isEnabled(),
                                         monotonic() - w.monitor.received, monotonic() - w.status_time))
        QTest.mouseRelease(item, Qt.MouseButton.LeftButton)

    def act(action, expected=None):
        start = len(traffic)
        direct = action == Action.SERVO and e.direct(w.mode.currentData())
        try:
            touch(w.actions[action])
            if action == Action.ARM:
                test.assertFalse(e.pending or e.confirmation.isVisible())
                test.assertEqual(w.actions[action].text(), "正在申请…")
            if e.pending:
                test.assertNotIn(action, (Action.RELAY, Action.ENABLE, Action.SELECT, Action.SETPOINT))
                touch(e.confirm)
            until(lambda: e.busy is None and not e.debug and e.permit is None and any(x["verb"] == "command" for x in traffic[start:]))
            commands = [x for x in traffic[start:] if x["verb"] == "command"]
            test.assertEqual([x["action"] for x in commands],
                             [Action.SELECT, Action.CONFIRM, Action.ENABLE, Action.START] if direct else
                             [Action.CLEAR, Action.ARM_MBDL4] if action == Action.ARM else [action])
            for cmd in commands:
                test.assertEqual(replies[cmd["id"]]["decision"], 0, (action, replies[cmd["id"]]))
            if direct:
                first, confirm, enable, run = commands
                rev = replies[first["id"]]["selected_revision"]
                test.assertGreater(rev, 0)
                test.assertEqual(rev, replies[confirm["id"]]["confirmed_revision"])
                for command in (confirm, enable, run):
                    test.assertEqual(command["command_args"][2], rev)
                test.assertTrue(w.actions[Action.CONFIRM].isHidden())
            if expected is not None:
                args = commands[0]["command_args"]
                test.assertEqual(args[1], w.mode.currentData())
                test.assertEqual(args[3:], [expected.get(key, 0) for key in
                                 ("position_mm", "speed_mm_s", "ud_v" if args[1] == 5 else "id_a",
                                  "uq_v" if args[1] == 5 else "iq_a", "fine_phase_rad")])
            print("Operator", action.name, w.mode.currentData(), expected, flush=True)
        except Exception:
            print("Blocked", action.name, w.reason.text(), w.stage.text(), e.busy,
                  w.latest.get("e4"), flush=True)
            raise

    def pick(mode):
        # Operate after the next poll, including when changing the chart
        # layout offscreen on the same CPU that runs the generated model.
        samples(1)
        n = len(traffic)
        touch(e.deck.buttons[mode])
        samples(2)
        test.assertEqual(w.mode.currentData(), mode)
        test.assertFalse(any(w.draft_values(mode).values()))
        until(lambda: w.fresh_status() and e.fresh_sample())
        test.assertFalse(any(x["verb"] == "command" for x in traffic[n:]))

    def enter(values, right=False):
        for k, value in values.items():
            original = w.refs[k]
            if right:
                t.filter.setCurrentText("控制给定")
                until(lambda: REF_KEYS[k] in t.editors)
                spin = t.editors[REF_KEYS[k]]
            else:
                spin = original
            until(lambda: spin.isVisible() and spin.isEnabled())
            spin.setFocus()
            spin.selectAll()
            for char in str(value):
                QTest.keyClicks(spin, char)
                w.update_shared()
                QApplication.processEvents()
                test.assertTrue(spin.hasFocus(), (k, spin.text()))
            test.assertEqual(original.value(), value)
            test.assertEqual(w.draft_values(w.mode.currentData())[k], value)

    def check(values, *, fixed=False):
        mode = w.mode.currentData()
        try:
            until(lambda: w.edits.phase == Phase.APPLIED and e.fresh_sample() and w.fresh_status()
                  and w.latest.get("adopted_revision") == w.control.get("dispatched_revision"), 6)
        except Exception:
            print("No confirmed adoption", w.latest, vars(w.edits), w.stage.text(), flush=True)
            raise
        row = w.latest
        test.assertTrue(row["adopted_revision"])
        test.assertEqual(row["adopted_mode"], mode)
        test.assertEqual(row["stage_readback"] & 15, 15)
        if mode != Mode.ALIGNMENT:
            test.assertEqual(row["fixed_angle"], fixed)
        active = adopted(row, mode)
        for key, expected in values.items():
            test.assertTrue(isclose(active[key], expected, abs_tol=1e-6, rel_tol=1e-6), (key, active))
        evidence.append(dict(mode=Mode(mode).name, input=values, adopted=active,
                             **{key: row.get(key) for key in (
                                 "sample_id", "tick", "adopted_revision", "stage_readback", "fixed_angle",
                                 "ud_v", "uq_v", "id_ref_a", "id_a", "iq_ref_a", "iq_a", "speed_mm_s",
                                 "speed_ref_mm_s", "position_mm", "position_ref_mm", "position_loop_speed_ref_mm_s")}))
        print("P0", evidence[-1], flush=True)
        samples(3)

    def shot(name, caption):
        samples(2)
        if not w.pause_draw.isChecked():
            w.charts.show_rows(w.timeline.rows, w.trend_window.currentData())
        pairs = {
            Mode.VOLTAGE: ("ud_ref_v", "uq_ref_v", "ud_v", "uq_v", "id_a", "iq_a", "vdc_v", "foc_vdc_v"),
            Mode.CURRENT: ("id_ref_a", "iq_ref_a", "id_a", "iq_a", "ud_raw_v", "uq_raw_v", "ud_v", "uq_v"),
            Mode.ALIGNMENT: ("id_ref_a", "id_a", "iq_ref_a", "iq_a", "ia_a", "ib_a", "ic_a", "speed_mm_s"),
            Mode.SPEED: ("adopted_speed_mm_s", "speed_ref_mm_s", "speed_mm_s", "iq_ref_a", "iq_a"),
            Mode.POSITION: ("adopted_position_mm", "position_ref_mm", "position_mm", "position_error_mm",
                            "position_loop_speed_ref_mm_s", "speed_ref_mm_s"),
        }
        if w.latest["e4"]["state"] in (7, 9):
            row = w.timeline.rows[-1][1]
            for key in pairs[w.mode.currentData()]:
                curve = w.charts.curves[key]
                test.assertTrue(curve.isVisible(), key)
                expected = row["position_ref_mm"] - row["position_mm"] if key == "position_error_mm" else row[key]
                test.assertAlmostEqual(curve.yData[-1], expected, msg=(name, key))
        capture(w, root / f"{name}.png", caption, stage="E4-4B")

    def update(values, fixed=False, right=False):
        enter(values, right)
        draft = w.draft_values(w.mode.currentData())
        act(Action.SETPOINT, draft)
        check(draft, fixed=fixed)

    def start(mode, values, mask=None):
        pick(mode)
        fixed = mode == Mode.CURRENT and not w.control["e4"]["flags"] & 128
        if fixed:
            QTest.mouseClick(e.stepped, Qt.MouseButton.LeftButton, pos=QPoint(8, e.stepped.height()//2))
            test.assertTrue(e.stepped.isChecked())
        direct = e.direct(mode)
        if direct:
            enter(values)
        draft = w.draft_values(mode) if direct else {}
        test.assertFalse(w.control["drive_status"] & 8)
        if fault:
            menu = w.fast_capture.menu()
            menu.aboutToShow.emit()
            menu.actions()[0].trigger()
            until(lambda: w.records.info.get("active") and "等待启动" in w.trace_state.text())
            test.assertNotIn("尚未开启", w.trace_state.toolTip())
            shot("armed", "短窗已就绪 · 等待启动首拍")
            act(Action.SERVO, draft)
            return
        def arm_capture():
            menu = w.fast_capture.menu()
            menu.aboutToShow.emit()
            menu.actions()[0].trigger()
            until(lambda: w.records.info.get("active") and w.records.info.get("channel_mask") == mask)

        if mask == 31:
            arm_capture()
        if mode == Mode.POSITION:
            test.assertFalse(w.refs["position_mm"].isEnabled())
        act(Action.SERVO, draft)
        state(7 if mode == Mode.ALIGNMENT else 9)
        if mask == 47:  # Unload trigger is available during alignment.
            arm_capture()
        check(draft, fixed=direct)
        if values and not direct:
            update(values)

    def ready():
        act(Action.PAUSE)
        state(8)
        test.assertEqual(w.control["drive_status"] & 15, 1)
        test.assertFalse(any(spin.value() for spin in w.refs.values()))
        test.assertTrue(e.calibrated(w.fresh_status(), e.fresh_sample()))

    with board.lock:
        board.c.fixture_e4_raw(round(48 * 2**24 / 57638 + 16013616 / 65536))
    samples(3)
    state(3)
    w.trend_window.setCurrentIndex(w.trend_window.findData(2))
    if continuous:
        capture(w, root / "power.png", "供电准备 · 尚未选择控制模式", stage="E4-4B")
    # Preparing power is independent of mode selection and setpoint drafts.
    for action in (Action.ARM, Action.RELAY, Action.CONTACT):
        act(action)
        test.assertFalse(w.control["selection_confirmed"])
    state(5)
    if servo:
        page, strip = w.position_page, w.workspace.drive
        test.assertTrue(strip.quick[Action.ENABLE][0].isHidden())
        test.assertNotIn(Action.PWM_OFF, w.actions)
        test.assertNotIn(Action.PWM_OFF, page.proxies)
        pick(Mode.CURRENT)
        before = len(traffic)
        menu = w.fast_capture.menu()
        menu.aboutToShow.emit()
        menu.actions()[0].trigger()
        until(lambda: w.records.info.get("active") and "等待启动" in w.trace_state.text())
        act(Action.SERVO, {})
        state(7)
        until(lambda: w.records.info.get("full"))
        test.assertFalse(w.records.downloading)
        state(9)
        check({})
        test.assertTrue(w.control["e4"]["flags"] & (1 << 20))
        test.assertIn("app28", w.profile_badge.text())
        w.device.refresh()
        test.assertIn("app28", w.device.system[0].text())
        test.assertIn("闭环接管成功", w.device.alignment_evidence.text())
        test.assertIn("已使能", w.global_state.text())
        test.assertIn("请求 1 · 回读 输出", strip.pwm.text())
        test.assertEqual([x["action"] for x in traffic[before:] if x["verb"] == "command"], [Action.SERVO])
        mark = len(traffic)
        t.filter.setCurrentText("控制给定")
        count = w.experiments.pc.count
        from e4_load import measure
        measure(w, board, traffic, "current")
        spin = w.refs["id_a"]
        edit = spin.lineEdit()
        ctrl = Qt.KeyboardModifier.ControlModifier
        left = Qt.MouseButton.LeftButton
        test.assertEqual(spin.cleanText(), "0.0")
        QTest.mouseDClick(edit, left, pos=edit.cursorRect().center())
        test.assertTrue(edit.hasSelectedText())
        enter(dict(id_a=.125))
        for start_at, end_at in ((2, 4), (4, 2)):
            w.refs["iq_a"].setFocus()
            samples(1)
            # Derive hit positions from the painted editor after focus-out has
            # settled the inline undo icon, rather than a stale cursor rect.
            def point(at):
                y = edit.height() // 2
                xs = [x for x in range(edit.width()) if edit.cursorPositionAt(QPoint(x, y)) == at]
                return QPoint(xs[len(xs)//2], y)
            a, b = point(start_at), point(end_at)
            QTest.mousePress(edit, left, pos=a)
            QTest.mouseMove(edit, b)
            samples(2)
            QTest.mouseRelease(edit, left, pos=b)
            samples(2)
            test.assertEqual(edit.selectedText(), "12")
            test.assertEqual(edit.cursorPosition(), end_at)
            test.assertEqual(spin.cleanText(), "0.125")
            test.assertTrue(spin.hasFocus() and w.actions[Action.STOP].isEnabled())
        capture(w, root / "selection.png", "双向拖选部分数字 · 草稿 0.125 A，采样与记录继续", stage="PR119")
        QTest.keyClicks(spin, "25")
        test.assertEqual(spin.value(), .255)
        QTest.keyClick(spin, Qt.Key.Key_Left, Qt.KeyboardModifier.ShiftModifier)
        test.assertEqual(edit.selectedText(), "5")
        QTest.keyClick(spin, Qt.Key.Key_Delete)
        QTest.keyClick(spin, Qt.Key.Key_Backspace)
        QTest.keyClick(spin, Qt.Key.Key_A, ctrl)
        QTest.keyClick(spin, Qt.Key.Key_Backspace)
        samples(1)
        test.assertFalse(spin.hasAcceptableInput())
        QTest.keyClicks(spin, "-")
        samples(1)
        test.assertEqual(spin.cleanText(), "-")
        QTest.keyClick(spin, Qt.Key.Key_A, ctrl)
        QTest.keyClicks(spin, "0.")
        samples(1)
        test.assertEqual(spin.cleanText(), "0.")
        QTest.keyClicks(spin, "125")
        QTest.keyClick(spin, Qt.Key.Key_A, ctrl)
        QTest.keyClick(spin, Qt.Key.Key_C, ctrl)
        test.assertEqual(QApplication.clipboard().text(), "0.125")
        QTest.keyClicks(spin, "0.5")
        QTest.keyClick(spin, Qt.Key.Key_A, ctrl)
        QTest.keyClick(spin, Qt.Key.Key_V, ctrl)
        samples(2)
        test.assertEqual(t.editors[REF_KEYS["id_a"]].value(), .125)
        w.refs["iq_a"].setFocus()
        test.assertGreater(w.experiments.pc.count, count)
        samples(2)
        test.assertEqual(w.refs["id_a"].cleanText(), "0.125")
        test.assertFalse(any(x["verb"] == "command" for x in traffic[mark:]))
        act(Action.SETPOINT, dict(id_a=.125, iq_a=0))
        check(dict(id_a=.125))
        test.assertEqual(w.refs["id_a"].cleanText(), "0.125")
        capture(w, root / "servo.png", "电流闭环 · 0.125 A 已采用，顶栏分别显示 PWM 请求和回读", stage="PR119")
        update(dict(id_a=0))
        for value in (.125, -.125, .30, 0):
            update(dict(iq_a=value), right=value < 0)
            if value == .30:
                samples(3)
                row = w.latest
                test.assertAlmostEqual(row["iq_ref_a"], value, places=6)
                test.assertEqual(row["loops"]["q"], 0)
                test.assertFalse(row["loops"]["dq_match"])
        with patch.object(w.records, "begin_download", side_effect=lambda path: w.records.finish_download(None)) as failed:
            ready()
            until(lambda: failed.called and w.download_now.isVisible())
            samples(3)
            test.assertEqual(failed.call_count, 1)
            test.assertFalse(w.fast_capture.isEnabled())
        test.assertIn("请求 0 · 回读 未输出", strip.pwm.text())
        test.assertIn("已下使能", w.global_state.text())
        mark = len(traffic)
        touch(w.download_now)
        until(lambda: w.experiments.saved_capture(w.records.info) and not w.records.downloading, 45)
        test.assertEqual(w.records.info["count"], 256)
        until(w.view_capture.isVisible)
        test.assertFalse(any(x["verb"] == "command" for x in traffic[mark:]))
        pick(Mode.SPEED)
        capture(w, root / "ready.png", "已下使能 · 选择速度闭环后仍须手动使能", stage="PR118")
        act(Action.SERVO, {})
        state(9)
        check(dict(speed_mm_s=0))
        measure(w, board, traffic, "speed")
        from scripts.motor_control_studio.charts import SPEED_RESPONSE
        test.assertEqual(w.charts.indices, SPEED_RESPONSE)
        w.charts.pick_channel("iq_ref_a", False)
        samples(3)
        test.assertFalse(w.charts.curves["iq_ref_a"].isVisible())
        w.charts.presets[SPEED_RESPONSE].trigger()
        test.assertTrue(w.charts.curves["iq_ref_a"].isVisible())
        w.charts.pick_channel("iq_ref_a", False)
        touch(e.deck.wave)
        test.assertTrue(w.charts.curves["iq_ref_a"].isVisible())
        limit = e.deck.limit
        mark = len(traffic)
        limit.request.setFocus()
        limit.request.selectAll()
        QTest.keyClicks(limit.request, "20")
        touch(limit.apply)
        until(lambda: w.latest.get("v_limit") == 20 and e.busy is None)
        test.assertEqual(w.latest["adopted_speed_mm_s"], 0)
        update(dict(speed_mm_s=10))
        until(lambda: w.latest.get("speed_ref_mm_s") == 10)
        test.assertEqual(w.latest["v_limit"], 20)
        test.assertEqual([x["action"] for x in traffic[mark:] if x["verb"] == "command"],
                         [Action.LIMIT, Action.SETPOINT])
        test.assertEqual(w.charts.indices, (3, 2, 12))
        for key in ("speed_mm_s", "speed_ref_mm_s", "adopted_speed_mm_s", "position_mm", "iq_a", "iq_ref_a"):
            test.assertTrue(w.charts.curves[key].isVisible(), key)
        for key in ("id_a", "id_ref_a", "position_ref_mm", "adopted_position_mm",
                    "v_plan_mm_s", "position_loop_speed_ref_mm_s"):
            test.assertFalse(w.charts.curves[key].isVisible(), key)
        capture(w, root / "speed.png", "上限 20 · 目标 10 mm/s · 模拟编码器静止，参考与反馈分列", stage="PR119")
        from e4_loop_checks import speed_checks, position_checks, recorded
        loop_results = speed_checks(test, w, traffic, touch, samples, capture, root)
        update(dict(speed_mm_s=0))
        ready()
        w.nav[3].click()
        samples(2)  # Let the new page lay out and receive live feedback.
        for _ in range(2):
            mark = len(traffic)
            touch(page.apply)
            samples(2)
            test.assertFalse(any(x["verb"] == "command" for x in traffic[mark:]))
            touch(page.proxies[Action.SERVO])
            touch(page.confirm)
            state(9)
            check({})
            test.assertAlmostEqual(w.latest["position_mm"], w.latest["position_ref_mm"], places=3)
            if _ == 0:
                position_checks(test, w, touch, samples, capture, root)
                capture(w, root / "position.png", "位置闭环 · 两页共用使能、停止运动与下使能", stage="PR118")
            touch(page.proxies[Action.HALT])
            until(lambda: e.busy is None)
            state(9)
            touch(page.proxies[Action.PAUSE])
            state(8)
            test.assertEqual([x["action"] for x in traffic[mark:] if x["verb"] == "command"],
                             [Action.SERVO, *([Action.POSITION_CONFIG]*2 if _ == 0 else []),
                              Action.HALT, Action.PAUSE])
            test.assertEqual(w.control["drive_status"] & 127, 49)
        w.nav[0].click()
        act(Action.END)
        state(0)
        w.session_record.click()
        until(lambda: not w.library.jobs.pending, 20)
        from scripts.motor_control_studio.trend_reader import PageStart, read_page
        rows, more = [], PageStart()
        while more:
            page, more = read_page(trend, more)
            rows.extend(row for _, row in page if row)
        recorded(test, loop_results, trend, rows, traffic, root)
        from scripts.motor_control_studio import e42_recording, record_view
        entry = json.loads((trend.parent / "experiment.json").read_bytes())
        motion = entry["e42"]["motion"]
        test.assertTrue(motion["flags"] & (1 << 20))
        test.assertEqual(motion["probe"]["seen"], 63)
        test.assertEqual(next(record_view.snapshot_groups(entry))["build_label"], "app28")
        test.assertIn("闭环接管成功", record_view.overview(entry))
        test.assertIn("闭环接管成功", "\n".join(e42_recording.summary(entry)))
        test.assertTrue(any(row.get("id_ref_a") == .125 for row in rows))
        test.assertTrue(any(row.get("adopted_speed_mm_s") == 10 for row in rows))
        test.assertTrue(all(x["rx_bytes"] and x["first_byte"] <= x["received"]
                            for x in traffic if not x.get("error")))
        print("PASS selection, .125 adoption, current, download, speed, position, HALT, PAUSE, restart, END", flush=True)
        return
    if continuous:
        return motion(test, w, board, traffic, samples, capture, start, ready, state, touch, act, check, update)
    if fault:
        start(Mode.VOLTAGE, dict(ud_v=.125))
        state(11)
        stop = w.control["e4"]
        test.assertEqual((stop["first_reason"], stop["first_phase"]), (13, 2))
        test.assertEqual(stop["first_signed_q24"], -500 * 58182)
        test.assertEqual(stop["first_i_limit_q24"], 25165824)
        test.assertFalse(stop["drive_status"] & 15)
        until(lambda: w.fault_capture.packet and w.records.info.get("ended_early"), 12)
        until(lambda: "B 相" in w.reason.text())
        test.assertIn("B 相", w.reason.text())
        test.assertIn("1.5 Apeak", w.reason.text())
        shot("fault", "模拟 B 相过流 · 控制器保护停机，短窗提前结束")
        marker, = [line for line in w.charts.event_lines.values() if "B 相电流超限" in line.label.toPlainText()]
        test.assertTrue(marker.label.isVisible())
        test.assertIn("事件标在下一次 PC 采样处", marker.toolTip())
        test.assertIn("1.5 Apeak", marker.toolTip())
        act(Action.STOP)
        until(lambda: w.an706_panel.stop_check and w.an706_panel.stop_check.closed)
        test.assertEqual(w.an706_panel.stop_check.result, "passed")
        test.assertEqual(w.control["e4"]["first_sample"], stop["first_sample"])
        until(lambda: w.fault_capture.saved, 15)
        test.assertFalse(w.pause_draw.isChecked())
        touch(w.fault_capture)
        test.assertTrue(w.pause_draw.isChecked())
        test.assertTrue(w.fault_capture.context)
        test.assertEqual(w.charts.fault_tick, w.fault_capture.packet["sample"]["tick"])
        saved = json.loads(w.fault_capture.saved.read_bytes())
        row = saved["sample"]
        test.assertEqual(row["sample_id"], stop["first_sample"])
        test.assertEqual(row["adc_lanes"][1]["raw"], 10812 + 500)
        test.assertAlmostEqual(row["ib_a"], stop["first_signed_q24"] / 2**24)
        test.assertIsNone(row["duty_u_q30"])
        until(lambda: w.experiments.saved_capture(w.records.info) and not w.records.downloading, 30)
        path = w.records.saved_file
        info, rows = load_record(path)
        test.assertTrue(info["triggered"] and info["ended_early"] and not info["full"])
        test.assertEqual((info["missed"], info["control_missing"]), (0, 1))
        test.assertEqual(rows[0]["sample_id"], info["trigger_id"])
        test.assertEqual(rows[0]["tick"], info["trigger_tick"])
        test.assertEqual(rows[-1]["sample_id"], row["sample_id"])
        test.assertEqual(rows[-1]["tick"], row["tick"])
        test.assertEqual(rows[-1]["ib_a"], row["ib_a"])
        test.assertTrue(50 <= len(rows) < 256)
        test.assertTrue(all(x["pwm_receipt"] and x["ud_ref_v"] == .125 for x in rows[:-1]))
        test.assertTrue(all(x["tick"] == rows[0]["tick"] + i*5000 for i, x in enumerate(rows)))
        w.stop_trend_button.click()
        until(lambda: not w.library.jobs.pending)
        w.nav[2].click()
        w.records.open_record(path)
        until(lambda: w.records.raw_path == path and w.records.loaded)
        span = f"{(rows[-1]['tick'] - rows[0]['tick']) * 1000 / info['pl_ticks_hz']:g} ms"
        test.assertIn(span.replace(" ms", " 毫秒"), w.experiments.heading.text())
        test.assertIn(span, w.experiments.overview.toPlainText())
        test.assertIn(f"完整帧 {len(rows)-1}/{len(rows)}", w.records.file_state.text())
        graph = w.records.charts
        graph.choose((0,))
        graph.selection.setCurrentIndex(graph.selection.findData("ib_a"))
        test.assertAlmostEqual(graph.curves["ib_a"].yData[-1], row["ib_a"])
        if graph.rows[-2][1] is None:
            test.assertIsNone(graph.curves["ib_a"].opts["symbol"])
            test.assertTrue(isnan(graph.curves["ib_a"].yData[-2]))
            graph.place(graph.x[-1])
            test.assertIn("ib · A", graph.cursor.text())
        test.assertIn(f"ib 有效 {len(rows)} 点", graph.stats.text())
        capture(w, root / "fault-history.png", "提前结束 · 采集漏帧为零，保护拍缺控制回读", stage="E4-4B")
        exp = w.experiments
        for i in range(exp.list.count()):
            item = exp.list.item(i)
            if item.data(exp.path_role) in (str(path), str(trend)):
                item.setCheckState(Qt.CheckState.Checked)
        graph.presets[VOLTAGE_PHASES].trigger()
        test.assertEqual(graph.indices, VOLTAGE_PHASES)
        QTest.qWait(150)
        capture(w, root / "bundle.png", "勾选长趋势与短窗 · 打包所选记录保留原件与故障拍", stage="E4-4B")
        bundle = root / "pair.zip"
        with patch("scripts.motor_control_studio.library.QFileDialog.getSaveFileName",
                   return_value=(str(bundle), "")):
            QTest.mouseClick(w.library.bundle_button, Qt.MouseButton.LeftButton)
        until(lambda: not w.library.jobs.pending, 20)
        test.assertTrue(bundle.is_file(), w.notice.text())
        with ZipFile(bundle) as z:
            test.assertEqual(len(z.namelist()), 5)
            for f in (trend, path, w.fault_capture.saved, trend.parent / "experiment.json", path.parent / "experiment.json"):
                member, = [x for x in z.namelist() if x.endswith(f"_{f.parent.name}/{f.name}")]
                test.assertEqual(z.read(member), f.read_bytes())
        print("PASS first fault, STOP, saved", len(rows), info["trigger_id"], stop["first_sample"], path, flush=True)
        return
    pick(Mode.SPEED)
    test.assertFalse(w.actions[Action.SELECT].isEnabled())
    test.assertIn("先对齐再接管", e.deck.limits.text())
    start(Mode.VOLTAGE, dict(ud_v=.125, uq_v=0))
    test.assertIsNone(w.latest.get("adopted_id_a"))
    test.assertIsNone(w.latest.get("adopted_iq_a"))
    test.assertAlmostEqual(w.latest["ud_v"], .125, places=4)
    test.assertAlmostEqual(w.latest["id_a"], .125 / 1.45, delta=.01)
    update(dict(ud_v=0, uq_v=-.25), fixed=True)
    test.assertAlmostEqual(w.latest["uq_v"], -.25, places=4)
    update(dict(ud_v=-.5, uq_v=.25, fine_phase_rad=-.3), fixed=True)
    shot("voltage", "电压开环 · 独立 d/q 指令与模拟负载响应")
    w.charts.presets[VOLTAGE_PHASES].trigger()
    test.assertEqual(w.charts.indices, VOLTAGE_PHASES)
    samples(2)
    capture(w, root / "polarity.png", "电压指令与三相电流 · 共用时间轴查看三相与 i_sum", stage="E4-4B")
    touch(e.deck.wave)
    update(dict(ud_v=0, uq_v=0, fine_phase_rad=0), fixed=True)
    ready()
    test.assertFalse(w.control["e4"]["flags"] & 128)
    start(Mode.CURRENT, dict(id_a=.14, iq_a=-.08))
    update(dict(id_a=-.23, iq_a=.18), fixed=True, right=True)
    test.assertAlmostEqual(w.latest["id_a"], -.23, delta=.02)
    test.assertAlmostEqual(w.latest["iq_a"], .18, delta=.02)
    shot("current", "电流闭环 · 固定角，右侧编辑后一次更新")
    enter(dict(iq_a=.1))
    test.assertIn("未发送", w.stage.text())
    test.assertAlmostEqual(w.latest["adopted_iq_a"], .18, places=4)
    shot("draft", "草稿尚未发送 · iq_ref 仍采用 0.18 Apeak")
    mark = len(traffic)
    iq = w.refs["iq_a"]
    iq.setFocus()
    iq.selectAll()
    QTest.keyClicks(iq, "-1.20001")
    samples(2)
    test.assertIn("越界", w.stage.text())
    test.assertEqual(t.editors["iq_ref_a"].cleanText(), "-1.20001")
    test.assertFalse(w.actions[Action.SETPOINT].isEnabled())
    test.assertAlmostEqual(w.latest["adopted_iq_a"], .18, places=4)
    shot("invalid", "越界草稿拦截 · 仍采用 iq_ref 0.18 Apeak")
    test.assertFalse(any(x["verb"] == "command" for x in traffic[mark:]))
    update(dict(id_a=0, iq_a=0), fixed=True)
    ready()
    test.assertFalse(w.control["e4"]["flags"] & 128)
    start(Mode.CURRENT, dict(id_a=.05))
    ready()
    start(Mode.ALIGNMENT, {})
    w.trend_window.setCurrentIndex(w.trend_window.findData(5))
    until(lambda: w.latest["e4"]["align_frames"] > 12000)
    test.assertEqual((w.latest["speed_trip_enabled"], w.latest["v_trip"]), (0, 0))
    shot("alignment", "手动初始对齐 · 记录速度，未启用超速判停")
    state(8)
    test.assertTrue(w.control["e4"]["flags"] & 128)
    test.assertEqual(w.control["drive_status"] & 15, 1)
    w.nav[3].click()
    until(lambda: "已对齐" in w.position_page.message.text())
    w.nav[0].click()
    start(Mode.CURRENT, dict(id_a=.08, iq_a=.05))
    test.assertTrue(w.refs["fine_phase_rad"].isHidden())
    ready()
    start(Mode.CURRENT, {})
    check(dict(id_a=0, iq_a=0))
    ready()
    w.trend_window.setCurrentIndex(w.trend_window.findData(2))
    start(Mode.SPEED, dict(speed_mm_s=5))
    test.assertEqual((w.latest["speed_trip_enabled"], w.latest["v_trip"]), (1, 100))
    t.filter.setCurrentText("本次实验")
    t.table.selectRow(t.rows["ia_a"])
    touch(t.wave)
    test.assertIn(0, w.charts.indices)
    touch(e.deck.wave)
    test.assertEqual(w.charts.indices[0], 3)
    touch(w.pause_draw)
    count = w.experiments.pc.count
    samples(3)
    test.assertGreater(w.experiments.pc.count, count)
    test.assertTrue(w.pause_draw.isChecked())
    touch(w.pause_draw)
    until(lambda: w.charts.follow)
    update(dict(speed_mm_s=-12.375))
    shot("speed", "速度闭环 · 比较目标、斜坡参考与静止 QEP 反馈")
    ready()
    start(Mode.SPEED, {})
    check(dict(speed_mm_s=0))
    ready()
    with board.lock:
        board.c.fixture_move(2, 125)
    samples(3)
    test.assertAlmostEqual(w.latest["position_mm"], .25, places=4)
    start(Mode.POSITION, {})
    until(w.refs["position_mm"].isEnabled)
    test.assertAlmostEqual(w.refs["position_mm"].value(), .25, places=4)
    t.filter.setCurrentText("控制给定")
    until(lambda: t.editors.get("position_ref_mm") and t.editors["position_ref_mm"].value() == .25)
    test.assertFalse(any(x["action"] == Action.SETPOINT and x["command_args"][1] == Mode.POSITION
                         for x in traffic if x["verb"] == "command"))
    update(dict(id_a=.02), right=True)
    test.assertAlmostEqual(w.latest["adopted_position_mm"], .25, places=4)
    test.assertAlmostEqual(w.latest["position_ref_mm"], .25, places=4)
    until(w.refs["position_mm"].isEnabled)
    update(dict(position_mm=4.5))
    test.assertLessEqual(abs(w.latest["position_loop_speed_ref_mm_s"]), 20)
    test.assertFalse(w.actions[Action.SETPOINT].isEnabled())
    # The real trajectory generator requires arrival before its next move.
    # Move the simulated encoder independently and allow velocity to settle.
    for _ in range(5):
        with board.lock:
            board.c.fixture_move(2, 425)
        samples(1)
    samples(3)
    test.assertAlmostEqual(w.latest["position_mm"], 4.5, places=4)
    until(w.refs["position_mm"].isEnabled)
    update(dict(position_mm=-3.125))
    shot("position", "位置闭环 · x_ref 相对本轮行程零点，模拟 QEP 到位后发送下一目标")
    ready()
    start(Mode.CURRENT, dict(id_a=0, iq_a=.03))
    menu = w.fast_capture.menu()
    menu.aboutToShow.emit()
    menu.actions()[0].trigger()
    until(lambda: w.records.info.get("active") and "等待下次给定生效" in w.trace_state.text())
    shot("update-ready", "短窗已就绪 · 等待新给定实际生效")
    update(dict(iq_a=-.08))
    until(lambda: w.records.info.get("full"), 12)
    shot("capture", "在线更新触发 10 kHz 短窗 · PC 趋势同时采集")
    act(Action.END)
    until(lambda: w.an706_panel.stop_check and w.an706_panel.stop_check.closed)
    test.assertEqual(w.an706_panel.stop_check.result, "passed")
    until(lambda: w.experiments.saved_capture(w.records.info) and not w.records.downloading, 30)
    path = w.records.saved_file
    info, rows = load_record(path)
    test.assertEqual((len(rows), info["missed"]), (256, 0))
    test.assertTrue(info["triggered"] and info["update_trigger"] and not info["ended_early"])
    test.assertEqual(info["control_missing"], 0)
    test.assertEqual(info["trigger_id"], rows[0]["sample_id"])
    test.assertEqual(info["trigger_tick"], rows[0]["tick"])
    test.assertEqual(info["trigger_revision"], evidence[-1]["adopted_revision"])
    test.assertAlmostEqual(rows[0]["iq_ref_a"], -.08, places=6)
    test.assertTrue(all(row["tick"] == rows[0]["tick"] + i * 5000 for i, row in enumerate(rows)))
    test.assertTrue(all(row["sample_id"] == rows[0]["sample_id"] + i * 500 for i, row in enumerate(rows)))
    csv = path.with_suffix(".csv")
    export_csv(csv, info, rows)
    test.assertEqual(len(csv_rows(csv)), 256)
    w.stop_trend_button.click()
    until(lambda: not w.library.jobs.pending)
    test.assertTrue(csv_rows(trend))
    w.nav[2].click()
    w.records.open_record(path)
    until(lambda: w.records.raw_path == path and w.records.loaded)
    test.assertIn("25.5 毫秒", w.experiments.heading.text())
    test.assertIn("完整帧 256/256", w.experiments.overview.toPlainText())
    capture(w, root / "history.png", "高速采样回看 · 已保存 256 点", stage="E4-4B")
    (root / "adoption.json").write_text(json.dumps(evidence, indent=2, ensure_ascii=False), encoding="utf8")
    print("PASS 5 modes, 256/256, END, saved and reopened", path, flush=True)


def motion(test, w, board, traffic, samples, capture, start, ready, state, touch, act, check, update):
    from scripts.motor_control_studio.telemetry import ADC_FLAT_COLUMNS, export_trend

    root, trend = w.library.root.parent, w.trend_file.path
    captures = []
    pc = w.experiments.pc

    def screenshot(name, title):
        if w.experiments.pc:
            samples(1)
        else:
            QTest.qWait(120)
        capture(w, root / (name + ".png"), title, stage="E4-4B")

    def download(mask):
        state(8)
        test.assertTrue(w.control["armed"])
        mark = len(traffic)
        until(lambda: w.experiments.saved_capture(w.records.info) and not w.records.downloading, 45)
        # A three-frame unload download can finish inside one heartbeat period.
        until(lambda: any(x["verb"] == "drive-heartbeat" for x in traffic[mark:]))
        test.assertTrue(w.control["armed"] and w.control["drive_status"] & 127 == 49)
        path = w.records.saved_file
        info, rows = load_record(path)
        test.assertEqual(info["channel_mask"], mask)
        test.assertTrue(info["triggered"])
        test.assertEqual(rows[0]["tick"], info["trigger_tick"])
        test.assertFalse(info["missed"])
        test.assertEqual(rows[-1]["tick"] - rows[0]["tick"], (len(rows)-1)*5000)
        test.assertIs(w.experiments.pc, pc)
        captures.append(path)
        print("READY saved", info["capture_id"], mask, len(rows), rows[0]["tick"], rows[-1]["tick"], flush=True)
        w.nav[0].click()
        return info

    box = w.trend_flat_adc
    test.assertTrue(box.isVisible() and box.isEnabled() and not box.isChecked())
    QTest.mouseClick(box, Qt.MouseButton.LeftButton, pos=QPoint(8, box.height()//2))
    test.assertTrue(box.isChecked())
    samples(2)
    test.assertTrue(w.live_adc.isVisible())
    test.assertEqual(w.live_adc.text().count("/"), 6)
    screenshot("adc", "连续录制 · 查看 ADC 原码和端电压")
    start(Mode.ALIGNMENT, {}, mask=47)
    from scripts.motor_control_studio.parameters import alignment_timing
    timing = alignment_timing(w.identity["firmware_commit"])
    until(lambda: w.latest["e4"]["align_frames"] >= timing["period"])
    test.assertEqual((w.latest["speed_trip_enabled"], w.latest["v_trip"]), (0, 0))
    screenshot("alignment", "初始对齐 · 等待进入卸流触发")
    state(8)
    first = w.control["e4"]
    test.assertEqual((first["alignment_exit_ok"], first["angle_switched"], first["align_frames"]), (1, 1, timing["done"]))
    test.assertTrue(download(47)["unload_trigger"])
    w.nav[1].click()
    w.device.select(4)
    screenshot("origin", "两个零点与各阶段速度峰值 · 模拟编码器静止")
    w.nav[0].click()
    start(Mode.CURRENT, dict(id_a=.08, iq_a=.05), mask=31)
    until(lambda: w.records.info.get("full"))
    test.assertFalse(w.latest["fixed_angle"])
    update(dict(iq_a=-.04))
    ready()
    test.assertEqual(download(31)["count"], 256)
    test.assertNotEqual(*captures)
    touch(w.e4.deck.buttons[Mode.SPEED])
    until(lambda: w.mode.currentData() == Mode.SPEED)
    limit = w.e4.deck.limit

    def cap(value, edit=None, text=None):
        limit.request.setText(str(value))
        try:
            touch(limit.apply)
        except AssertionError:
            print("Limit unavailable", w.reason.text(), w.stage.text(), w.mode.currentData(),
                  limit.isVisible(), limit.result.text(), w.e4.busy, flush=True)
            raise
        # Before the event loop can deliver the lowered P0, select or type.
        if edit is not None:
            edit.setFocus()
            edit.selectAll()
            if text is not None:
                QTest.keyClicks(edit, text)
            selection = edit.lineEdit().selectedText()
        until(lambda: w.latest.get("v_limit") == value and w.e4.busy is None)
        if edit is not None:
            until(lambda: w.edits.baseline["speed_mm_s"] == -10)
            samples(2)
            test.assertTrue(edit.hasFocus())
            test.assertEqual(edit.lineEdit().selectedText(), selection)
            test.assertEqual(edit.cleanText(), text or "-30.0")
        test.assertEqual(limit.effective, value)

    cap(30)
    start(Mode.SPEED, dict(speed_mm_s=-30))
    tuning = w.workspace.tuning
    tuning.filter.setCurrentText("控制给定")
    left = w.refs["speed_mm_s"]
    right = tuning.editors[REF_KEYS["speed_mm_s"]]
    for edit, amps in ((left, .125), (right, 0)):
        if edit is right:
            update(dict(speed_mm_s=-30))
        until(lambda: w.latest.get("speed_ref_mm_s") == -30)
        touch(w.pause_draw)
        count, mark = pc.count, len(traffic)
        cap(10, edit)
        test.assertTrue(edit.lineEdit().hasSelectedText())
        test.assertEqual(w.latest["adopted_speed_mm_s"], -10)
        test.assertEqual(w.draft_values(Mode.SPEED)["speed_mm_s"], -10)
        test.assertGreater(pc.count, count)
        test.assertTrue(w.pause_draw.isChecked())
        w.refs["id_a"].setFocus()
        test.assertEqual((left.value(), right.value()), (-10, -10))
        touch(w.pause_draw)
        until(lambda: w.latest.get("speed_ref_mm_s") == -10)
        cap(30)
        samples(2)
        update(dict(id_a=amps))
        commands = [x for x in traffic[mark:] if x["verb"] == "command"]
        test.assertEqual([x["action"] for x in commands], [Action.LIMIT, Action.LIMIT, Action.SETPOINT])
        test.assertEqual(commands[-1]["command_args"][4:6], [-10, amps])
        check(dict(speed_mm_s=-10, id_a=amps))

    for draft in ("-7.5", "-"):
        update(dict(speed_mm_s=-30))
        cap(10, right, draft)
        left.setFocus()
        samples(2)
        test.assertEqual((left.cleanText(), right.cleanText()), (draft, draft))
        left.restore()
        cap(30)
    check(dict(speed_mm_s=-10))
    screenshot("limits", "下调后再上调 · 原目标未恢复")
    ready()
    with board.lock:
        board.c.fixture_move(2, 125)
    samples(3)
    page = w.position_page
    mark = len(traffic)
    w.nav[3].click()
    samples(2)
    test.assertFalse(any(x["verb"] == "command" for x in traffic[mark:]))
    layout = w.charts.indices
    touch(page.apply)
    test.assertEqual(w.charts.indices, layout)
    test.assertEqual(w.mode.currentData(), Mode.POSITION)
    test.assertFalse(w.control["selection_confirmed"])
    touch(page.proxies[Action.SERVO])
    touch(page.confirm)
    state(9)
    until(page.move.isEnabled)
    test.assertAlmostEqual(w.latest["adopted_position_mm"], .25)
    test.assertAlmostEqual(w.refs["position_mm"].value(), .25)
    page.kind.setCurrentIndex(1)
    for k, v in dict(position_mm=.25, b_mm=1.25, cycles=1, dwell_ms=300, v_traj=26, v_pos=28).items():
        spin = page.edits[k]
        spin.setFocus()
        spin.selectAll()
        QTest.keyClicks(spin, str(v))
    samples(2)
    test.assertFalse(w.e4.gate.blocked, w.reason.text())
    screenshot("plan", "有限往复 · 从 A 出发，回到 A 计一次")
    touch(page.move)
    until(lambda: w.latest.get("adopted_position_mm") == 1.25 and w.edits.phase == Phase.APPLIED)
    page.edits["v_traj"].setText("15")
    samples(3)
    test.assertEqual(w.control["e4"]["ptp"]["v_traj"], 26)
    test.assertEqual(w.latest["ptp_cycles"], 0)
    test.assertFalse(page.move.isEnabled())
    test.assertEqual(w.refs["position_mm"].value(), 1.25)
    screenshot("position", "位置任务 · 下一次预览参数不改变本段")
    with board.lock:
        board.c.fixture_move(2, 500)
    until(lambda: w.latest.get("adopted_position_mm") == .25 and w.latest["ptp_phase"] == 1)
    with board.lock:
        board.c.fixture_move(-2, 500)
    until(lambda: w.latest.get("ptp_cycles") == 1 and w.latest.get("ptp_phase") == 3)
    test.assertEqual(page.edits["v_traj"].text(), "15")
    test.assertEqual(w.refs["position_mm"].value(), .25)
    test.assertEqual(w.edits.baseline["position_mm"], .25)
    test.assertEqual(sum(x.get("action") == Action.PTP for x in traffic), 1)
    screenshot("arrived", "回到 A · 到位保持")
    # Repeat with real Qt controls and the C loopback. The second draft must
    # follow the held endpoint, independent of the operator's chart tools.
    for tool in ("zoom", "pin"):
        w.nav[0].click()
        update(dict(position_mm=0))
        with board.lock:
            board.c.fixture_move(-2, 125 if tool == "zoom" else 2000)
        w.nav[3].click()
        until(lambda: page.move.isEnabled() and page.origin == 0)
        test.assertIsNone(page.accepted)
        test.assertNotIn("理论时长", page.summary.text())
        mark = len(traffic)
        page.kind.setCurrentIndex(1)
        for k, v in dict(position_mm=0, b_mm=10, cycles=1, dwell_ms=20, v_traj=20).items():
            page.edits[k].setText(str(v))
        page.view.setCurrentIndex(0)
        samples(2)
        touch(page.move)
        until(lambda: w.latest.get("adopted_position_mm") == 10 and page.accepted)
        test.assertIn("已采用", page.summary.text())
        page.kind.setCurrentIndex(0)
        spin = page.edits["position_mm"]
        spin.setFocus()
        spin.selectAll()
        QTest.keyClicks(spin, "4")
        page.view.setCurrentIndex(0)
        samples(2)
        c = page.charts
        test.assertEqual(page.plan[3], "10 → 4 mm")
        test.assertLess(min(c.curves["v_plan_mm_s"].yData), 0)
        view = c.plots[2].getViewBox()
        if tool == "zoom":
            view.setXRange(.04, .18, padding=0)
            c.manual_view(2, (True, False))
            span = view.viewRange()[0]
        else:
            c.restore()
            samples(1)
            pos = view.sceneBoundingRect().center()
            QTest.mouseClick(c.plots[2].viewport(), Qt.MouseButton.LeftButton,
                             pos=c.plots[2].mapFromScene(pos))
            until(lambda: c.pinned)
            at = c.x[c.positions[0]]
        for sign in (1, -1):
            for frames in (2000, 2000, 1000):
                with board.lock:
                    board.c.fixture_move(2*sign, frames)
                samples(2)
            if sign == 1:
                until(lambda: w.latest.get("adopted_position_mm") == 0 and not w.latest["host_ready"])
        until(lambda: page.move.isEnabled() and w.latest.get("ptp_cycles") == 1)
        samples(2)
        test.assertEqual(page.plan[3], "0 → 4 mm")
        test.assertEqual(c.curves["position_ref_mm"].yData[0], 0)
        test.assertEqual(min(c.curves["v_plan_mm_s"].yData), 0)
        test.assertGreater(max(c.curves["v_plan_mm_s"].yData), 0)
        if tool == "zoom":
            test.assertEqual(view.viewRange()[0], span)
        else:
            test.assertTrue(c.pinned)
            test.assertAlmostEqual(c.x[c.positions[0]], at, delta=.005)
        screenshot(tool, "返 A 后 · 单次预览 0 → 4 mm")
        w.nav[0].click()
        w.nav[3].click()
        samples(1)
        test.assertEqual([x["action"] for x in traffic[mark:] if x["verb"] == "command"], [Action.PTP])
        touch(page.move)
        until(lambda: w.latest.get("adopted_position_mm") == 4 and page.accepted and w.latest["v_plan_mm_s"] > 0)
        test.assertEqual(page.accepted[3], "0 → 4 mm")
        test.assertIn(page.accepted[2], page.summary.text())
        test.assertEqual([x["command_args"][3] for x in traffic[mark:] if x["verb"] == "command"], [0, 4])
        print("PASS", tool, page.accepted[3], "v_plan", w.latest["v_plan_mm_s"],
              "revision", w.latest["adopted_revision"], flush=True)
        with board.lock:
            board.c.fixture_move(2, 2000)
        until(page.move.isEnabled)
    screenshot("adopted", "单次 PTP · 已采用 0 → 4 mm")
    cancelled = {}
    for count in (2, 0):
        for leg in (2, 3):
            for dwell in (False, True):
                a = w.latest["adopted_position_mm"]
                page.kind.setCurrentIndex(1)
                for k, value in dict(position_mm=a, b_mm=round(a+.1, 3), cycles=count, dwell_ms=700).items():
                    page.edits[k].setText(str(value))
                samples(1)
                mark = len(traffic)
                touch(page.move)
                until(lambda: w.latest["ptp_phase"] == 1 and w.latest["ptp_leg"] == 2 and page.cancel.isEnabled())
                if leg == 3:
                    with board.lock:
                        board.c.fixture_move(1, 100)
                    until(lambda: w.latest["ptp_leg"] == 3 and w.latest["ptp_phase"] == 1)
                revision = w.latest["adopted_revision"]
                if dwell:
                    with board.lock:
                        board.c.fixture_move(1 if leg == 2 else -1, 100)
                    until(lambda: w.latest["ptp_phase"] == 2)
                touch(page.cancel)
                until(lambda: w.latest["ptp_phase"] == 4)
                if not dwell:
                    test.assertEqual(w.latest["ptp_cycles"], 0)
                    with board.lock:
                        board.c.fixture_move(1 if leg == 2 else -1, 100)
                until(lambda: page.move.isEnabled() and w.latest["host_ready"])
                samples(2)
                test.assertEqual(w.latest["adopted_revision"], revision)
                test.assertEqual(w.latest["ptp_cycles"], leg-2)
                test.assertEqual(page.values["已执行"].text(), str(leg-2))
                test.assertEqual([x["action"] for x in traffic[mark:] if x["verb"] == "command"],
                                 [Action.PTP, Action.CANCEL_PTP])
                cancelled[revision] = leg-2
                if not count and leg == 3 and not dwell:
                    screenshot("cancel", "返程取消后续段 · 到 A 后已执行一次")
    print("PASS cancelled returns in Qt", cancelled, flush=True)
    touch(page.proxies[Action.PAUSE])
    state(8)
    w.nav[0].click()
    act(Action.END)
    until(lambda: w.an706_panel.stop_check and w.an706_panel.stop_check.closed)
    test.assertEqual(w.an706_panel.stop_check.result, "passed")
    test.assertIs(pc, w.experiments.pc)
    w.stop_trend_button.click()
    until(lambda: not w.library.jobs.pending)
    rows = csv_rows(trend)
    test.assertTrue(all(set(ADC_FLAT_COLUMNS) <= row.keys() and None not in row for row in rows))
    test.assertTrue(any(row["e4_v_transition"] == "1" for row in rows))
    test.assertTrue(any(row["ptp_tick"] and float(row["v_plan_mm_s [mm/s]"] or 0) != 0 for row in rows))
    slim = root / "slim.csv"
    export_trend(trend, slim, False)
    test.assertFalse(set(ADC_FLAT_COLUMNS).intersection(csv_rows(slim)[0]))
    w.nav[2].click()
    w.records.open_record(trend)
    until(lambda: w.experiments.opened_path == str(trend.absolute()))
    ex = w.experiments
    ex.choose_round.click()
    entries = w.library.round_entries(ex.index[ex.selected()])
    test.assertEqual(set(entries), {str(p.absolute()) for p in [trend, *captures]})
    test.assertEqual(sum(e.get("state") == "已保存" for e in entries.values()), 3)
    with patch("scripts.motor_control_studio.library.QFileDialog.getSaveFileName",
               return_value=(str(root / "round.zip"), "")):
        touch(w.library.bundle_button)
    until(lambda: not w.library.jobs.pending, 20)
    test.assertTrue((root / "round.zip").is_file(), w.notice.text())
    with ZipFile(root / "round.zip") as z:
        test.assertEqual(len(z.namelist()), 6)
    test.assertGreater(ex.jump.count(), 8)
    saved = json.loads((trend.parent / "experiment.json").read_bytes())["e42"]["markers"]
    endpoints = [m for m in saved if "leg" in m]
    test.assertEqual({m["revision"]: m["cycles"] for m in endpoints if m["revision"] in cancelled}, cancelled)
    test.assertEqual(len(endpoints), len({m["revision"] for m in endpoints}))
    info, short = load_record(captures[-1])
    adopted = next(m for m in saved if m["tick"] == info["trigger_tick"] and "已采用" in m["label"])
    test.assertEqual((adopted["tick"], adopted["sample_id"]), (short[0]["tick"], short[0]["sample_id"]))
    test.assertGreater(adopted["observed"], adopted["tick"])
    test.assertNotEqual(adopted["sample_id"], adopted["observed_sample_id"])
    for marker in (adopted, next(m for m in endpoints if m["cycles"] and m["leg"] == 3)):
        tick = marker["tick"]
        i = next(i for i in range(1, ex.jump.count()) if ex.jump.itemData(i) == tick
                 and marker["label"] in ex.jump.itemText(i))
        test.assertIn(f"#{marker['sample_id']}", ex.jump.itemData(i, Qt.ItemDataRole.ToolTipRole))
        ex.jump.setCurrentIndex(i)
        ex.jump.activated.emit(i)
        until(lambda: not w.records.csv_job and w.records.charts.positions)
        chart = w.records.charts
        nearest = chart.rows[chart.positions[0]][1]["tick"]
        test.assertEqual(abs(nearest-tick), min(abs(int(r["pl_tick [50 MHz ticks]"])-tick) for r in rows))
        test.assertIn("已定位到" + marker["label"], w.notice.text())
        test.assertIn(str(tick), w.records.file_state.toolTip())
        if nearest != tick:
            test.assertIn(f"{abs(nearest-tick) / 50000:.3f} 毫秒", w.notice.text())
        print("PASS jump", marker, "nearest", nearest, flush=True)
    screenshot("round", "一轮趋势与两段短窗 · 按 PL 时间定位")
    print("PASS one trend", len(rows), "rows", ex.jump.count()-1, "markers; two READY saves, hold, PTP, END", flush=True)
