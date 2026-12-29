"""E4-4B commissioning sequence shared with Flow's localhost-only C fixture."""
import json
from unittest.mock import patch
from zipfile import ZipFile
from math import isclose, isnan
from time import monotonic
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from test_motor_control_studio import Action, Mode, csv_rows, until
from scripts.motor_control_studio.selection import Phase, REF_KEYS, adopted
from scripts.motor_control_studio.charts import VOLTAGE_PHASES
from scripts.motor_control_studio.telemetry import load_record, export_csv


def commission(test, w, board, traffic, replies, samples, capture, *, fault=False):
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
              and monotonic() - w.monitor.received < .12)
        QTest.mousePress(item, Qt.MouseButton.LeftButton)
        w.update_shared()
        QTest.mouseRelease(item, Qt.MouseButton.LeftButton)

    def act(action, expected=None):
        start = len(traffic)
        try:
            touch(w.actions[action])
            if e.pending:
                test.assertNotIn(action, (Action.RELAY, Action.ENABLE, Action.SELECT, Action.SETPOINT))
                touch(e.confirm)
            until(lambda: e.busy is None and any(x["verb"] == "command" for x in traffic[start:]))
            commands = [x for x in traffic[start:] if x["verb"] == "command"]
            test.assertEqual([x["action"] for x in commands],
                             [Action.SELECT, Action.CONFIRM] if action == Action.SELECT else
                             [Action.ARM_MBDL4 if action == Action.ARM else action])
            for cmd in commands:
                test.assertEqual(replies[cmd["id"]]["decision"], 0, (action, replies[cmd["id"]]))
            if action == Action.SELECT:
                first, confirm = commands
                rev = replies[first["id"]]["selected_revision"]
                test.assertGreater(rev, 0)
                test.assertEqual(rev, replies[confirm["id"]]["confirmed_revision"])
                test.assertEqual(confirm["command_args"][2], rev)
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

    def start(mode, values):
        pick(mode)
        enter(values)
        draft = w.draft_values(mode)
        act(Action.SELECT, draft)
        test.assertFalse(w.control["drive_status"] & 8)
        if w.control["e4"]["state"] == 3:
            # A changed, unsubmitted draft must invalidate the old start path.
            enter(dict(ud_v=-.125))
            test.assertFalse(w.actions[Action.CLEAR].isEnabled())
            test.assertFalse(w.actions[Action.ARM].isEnabled())
            test.assertIn("未发送", w.stage.text())
            enter(values)
            act(Action.CLEAR)
            act(Action.ARM)
            state(4)
            act(Action.RELAY)
            state(5)
            act(Action.CONTACT)
        act(Action.ENABLE)
        state(6)
        test.assertEqual(w.control["drive_status"] & 15, 3)
        test.assertIn("驱动已使能，PWM 未输出", w.reason.text())
        if mode == Mode.VOLTAGE:
            until(lambda: "尚未开启" in w.trace_state.text())
            test.assertIn("短窗尚未开启", w.reason.text())
            shot("enable", "驱动已使能 · 仍须手动启动才会输出 PWM")
        if fault:
            touch(w.fast_capture)
            until(lambda: w.records.info.get("active") and "已就绪，等待启动" in w.trace_state.text())
            test.assertNotIn("尚未开启", w.trace_state.toolTip())
            shot("armed", "短窗已就绪 · 等待启动首拍")
            act(Action.START)
            return
        if mode == Mode.POSITION:
            test.assertFalse(w.refs["position_mm"].isEnabled())
        act(Action.ALIGN_START if mode == Mode.ALIGNMENT else Action.START)
        state(7 if mode == Mode.ALIGNMENT else 9)
        check(values, fixed=(mode in (Mode.CURRENT, Mode.VOLTAGE) and not w.control["e4"]["flags"] & 128))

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
    if fault:
        start(Mode.VOLTAGE, dict(ud_v=.125))
        state(11)
        stop = w.control["e4"]
        test.assertEqual((stop["first_reason"], stop["first_phase"]), (13, 2))
        test.assertEqual(stop["first_signed_q24"], -500 * 58182)
        test.assertEqual(stop["first_i_limit_q24"], 25165824)
        test.assertFalse(stop["drive_status"] & 15)
        until(lambda: w.fault_capture.packet and w.records.info.get("ended_early"), 12)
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
        touch(w.fault_capture)
        until(lambda: w.fault_capture.saved)
        saved = json.loads(w.fault_capture.saved.read_bytes())
        row = saved["sample"]
        test.assertEqual(row["sample_id"], stop["first_sample"])
        test.assertEqual(row["adc_lanes"][1]["raw"], 10812 + 500)
        test.assertAlmostEqual(row["ib_a"], stop["first_signed_q24"] / 2**24)
        test.assertIsNone(row["duty_u_q30"])
        touch(w.download_now)
        until(lambda: w.records.loaded and not w.records.downloading, 30)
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
        test.assertIn(span, w.experiments.heading.text())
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
    test.assertIn("先完成初始对齐", e.deck.limits.text())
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
    start(Mode.ALIGNMENT, {})
    w.trend_window.setCurrentIndex(w.trend_window.findData(5))
    until(lambda: w.latest["e4"]["align_frames"] > 12000)
    shot("alignment", "手动初始对齐 · 仅对齐期间暂停超速判停")
    state(8)
    test.assertTrue(w.control["e4"]["flags"] & 128)
    test.assertEqual(w.control["drive_status"] & 15, 1)
    start(Mode.CURRENT, dict(id_a=.08, iq_a=.05))
    test.assertTrue(w.refs["fine_phase_rad"].isHidden())
    ready()
    w.trend_window.setCurrentIndex(w.trend_window.findData(2))
    start(Mode.SPEED, dict(speed_mm_s=5))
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
    update(dict(speed_mm_s=0))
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
    touch(w.fast_capture)
    until(lambda: w.records.info.get("active") and "已就绪，等待新给定生效" in w.trace_state.text())
    shot("update-ready", "短窗已就绪 · 等待新给定实际生效")
    update(dict(iq_a=-.08))
    until(lambda: w.records.info.get("full"), 12)
    shot("capture", "在线更新触发 10 kHz 短窗 · PC 趋势同时采集")
    act(Action.END)
    until(lambda: w.an706_panel.stop_check and w.an706_panel.stop_check.closed)
    test.assertEqual(w.an706_panel.stop_check.result, "passed")
    touch(w.download_now)
    until(lambda: w.records.loaded and not w.records.downloading, 30)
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
    test.assertIn("25.5 ms", w.experiments.heading.text())
    test.assertIn("完整帧 256/256", w.experiments.overview.toPlainText())
    capture(w, root / "history.png", "高速采样回看 · 已保存 256 点", stage="E4-4B")
    (root / "adoption.json").write_text(json.dumps(evidence, indent=2, ensure_ascii=False), encoding="utf8")
    print("PASS 5 modes, 256/256, END, saved and reopened", path, flush=True)
