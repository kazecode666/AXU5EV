"""E3 permissions and action confirmations in the shared Studio controls."""

from time import monotonic

from PySide6.QtWidgets import QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QMenu, QVBoxLayout, QWidget

from scripts.motor_control_client import Action
from .e3_records import DECISIONS, INPUTS, REASONS, STAGES, describe_event, verdict
from .e3_session import BADGE, UNKNOWN
from .e3_variables import values
from .panels import button, label
from .style import set_alert


SHORTCUTS = {Action.RELAY: "RELCON", Action.ENABLE: "ENCON", Action.CLEAR: "F_Reset"}
TITLES = {"buffer": "检查共享缓冲", "RELCON": "继电器 RELCON",
          "ENCON": "驱动使能 ENCON", "F_Reset": "清锁存 F_Reset"}


class E3Panel:
    def __init__(self, w):
        self.w = w
        self.enabled = self.busy = self.verified = False
        self.folder = self.pending = None
        self.last = 0
        self.block = self.last_log = ""
        self.row, self.rows = {}, []
        self.history = w.experiments.history
        self.permission = w.stage
        self.controls = QWidget()
        form = QVBoxLayout(self.controls)
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(4)
        self.mode = QComboBox()
        self.mode.setAccessibleName("继电器或驱动使能的结束方式")
        for mode in ("revoke", "stop", "expire"):
            self.mode.addItem("结束方式  /  " + STAGES[mode], mode)
        form.addWidget(self.mode)
        grid = QGridLayout()
        grid.setSpacing(4)
        self.buttons = {}
        self.buttons["buffer"] = button(TITLES["buffer"], lambda: self.select("buffer"))
        grid.addWidget(self.buttons["buffer"], 0, 0)
        for op, key in SHORTCUTS.items():
            item = button(key, lambda _, action=op: self.shortcut(action))
            self.buttons[key] = item
            w.workspace.drive.groups[op].insertWidget(0, item)
            item.hide()
        form.addLayout(grid)
        self.confirmation = QWidget()
        confirm = QVBoxLayout(self.confirmation)
        confirm.setContentsMargins(0, 0, 0, 0)
        self.prompt = label("", "warning")
        confirm.addWidget(self.prompt)
        self.cleared = QCheckBox("已核实实际故障原因消除")
        self.cleared.toggled.connect(self.refresh)
        confirm.addWidget(self.cleared)
        row = QHBoxLayout()
        self.confirm = button("确认一次", self.execute, "primary")
        row.addWidget(self.confirm)
        row.addWidget(button("取消", self.cancel))
        confirm.addLayout(row)
        form.addWidget(self.confirmation)
        self.confirmation.hide()
        layout = w.legacy_commands.layout()
        layout.insertWidget(layout.indexOf(w.stage), self.controls)
        self.controls.hide()

        self.outcome = label("", "detail")
        w.reason.parentWidget().layout().addWidget(self.outcome)
        self.outcome.hide()
        self.receipt = w.prep_result
        self.review = button("回看与填写实测  ›", w.open_e3_history, "link")
        w.prep_block.layout().addWidget(self.review, 3, 0, 1, 2)
        self.review.hide()
        self.record_menu = QMenu(w.record_button)
        self.record_menu.addAction("回看 E3 分项记录与导出", w.open_e3_history)
        self.original_menu = w.record_button.menu()
        self.original_tip = w.record_button.toolTip()

    @property
    def fresh(self):
        return (self.enabled and not self.w.disconnecting and not self.busy
                and self.last > 0 and monotonic() - self.last < .35)

    def show_controls(self, visible):
        self.w.mode_box.setVisible(visible and not self.enabled)
        self.controls.setVisible(visible and self.enabled)
        if not visible:
            self.cancel()

    def switch(self, active):
        w = self.w
        self.enabled = active
        self.last, self.busy, self.verified = 0, False, False
        self.row, self.rows, self.folder = {}, [], None
        self.block = self.last_log = ""
        self.cancel(refresh=False)
        self.mode.setCurrentIndex(0)
        self.show_controls(w.show_mode.isChecked())
        w.show_mode.setText("实验控制" if active else "控制给定")
        w.sections[2].setVisible(not active)
        w.legacy_state.setVisible(not active and w.sections[2].isChecked())
        self.outcome.setVisible(active)
        self.review.setVisible(active)
        w.prepare_button.setVisible(not active)
        w.workspace.folds[2].setText("变量" if active else "参数")
        w.welcome.setVisible(not active)
        w.legacy_commands.setVisible(active)
        w.check_group.setVisible(active)
        w.run_title.hide()
        w.actions[Action.ALIGN_START].hide()
        for op, (btn, result) in w.workspace.quick.items():
            btn.setVisible(not active)
            if op in SHORTCUTS:
                self.buttons[SHORTCUTS[op]].setVisible(active)
            btn.setEnabled(False)
            result.hide()
        w.workspace.quick[Action.CLEAR][0].setText("清锁存" if active else "清除故障")
        for proxy, _ in w.shortcuts:
            proxy.setEnabled(False)
        for item in w.quick_prep.values():
            item.setVisible(not active)
        w.record_button.setMenu(self.record_menu if active else self.original_menu)
        w.record_button.setToolTip("回看 E3 分项记录与导出" if active else self.original_tip)
        w.device.set_e3(active)
        if not active:
            return

        w.profile_badge.setText("接口测试 · PWM 禁止")
        w.profile_badge.setProperty("online", True)
        w.profile_badge.style().unpolish(w.profile_badge)
        w.profile_badge.style().polish(w.profile_badge)
        w.identity_line.setText(BADGE)
        w.identity_line.setToolTip("设备状态 › 高级诊断")
        w.watch.profile(w.identity)
        w.workspace.tuning.rebuild()
        current = w.workspace.layouts.currentText()
        if current in w.workspace.custom:
            w.workspace.restore_pins(w.workspace.custom[current])
        for item in (w.stop_trend_button, w.trace_buttons["结束"], w.download_now,
                     w.trace_state, w.trend_status):
            item.hide()
        for op in (Action.ARM, Action.START, Action.SETPOINT, Action.PAUSE):
            w.actions[op].hide()
        w.readings.show()
        w.actual.setToolTip("结束后核对禁止态，不自动执行下一项")
        w.actual.setText("单次请求")
        w.actual.show()
        w.stage.show()
        w.prep_summary.setText("本次回执")
        w.prep_summary.parentWidget().show()
        self.receipt.clear()
        self.receipt.setToolTip("")
        self.receipt.show()
        set_alert(self.outcome, False)
        self.outcome.setText("正在核对初态")
        w.reason.setText("吸合和使能须两帧有效双高。低速波形无法确认短脉冲，须独立实测。")
        w.reason.show()
        w.charts.relative = True
        w.charts.alignment = "E3 · 禁止对齐"
        w.charts.update_titles()
        w.tabs.setCurrentWidget(w.live)
        w.report("")

    def shortcut(self, action):
        if action in SHORTCUTS and self.allowed():
            self.w.tabs.setCurrentWidget(self.w.live)
            if not self.w.workspace.weights[0]:
                self.w.workspace.fold(0)
            self.w.show_mode.setChecked(True)
            self.select(SHORTCUTS[action])
            self.w.columns.widget(0).ensureWidgetVisible(self.confirm)

    def select(self, key):
        if self.pending or not self.allowed():
            return
        self.pending = key
        mode = self.mode.currentText() if key in ("RELCON", "ENCON") else "随后 STOP"
        self.prompt.setText(f"{TITLES[key]} · {mode}\n确认母线及电机动力已隔离。")
        self.cleared.setChecked(False)
        self.cleared.setVisible(key == "F_Reset")
        self.confirmation.show()
        self.refresh()

    def cancel(self, *, refresh=True):
        self.pending = None
        self.confirmation.hide()
        self.cleared.setChecked(False)
        if refresh and self.enabled:
            self.refresh()

    def execute(self):
        key = self.pending
        if not key or not self.allowed() or (key == "F_Reset" and not self.cleared.isChecked()):
            return
        mode = {"buffer": "buffer", "F_Reset": "clear"}.get(key, self.mode.currentData())
        set_alert(self.outcome, False)
        if self.w.worker.e3.submit(mode, None if key == "buffer" else key, key == "F_Reset"):
            self.busy, self.verified = True, False
            self.outcome.setText(f"{key}  ·  正在核对新帧")
            self.receipt.clear()
        else:
            self.outcome.setText("请求已作废 · 请核对最新初态")
        self.cancel()

    def stop(self):
        self.w.worker.submit("command", Action.STOP)
        self.busy, self.verified = True, False
        self.cancel()
        self.outcome.setText("STOP 已提交 · 等待新帧")
        self.w.report(self.outcome.text())

    def observe(self, data):
        status, self.row, self.last, self.block = data
        w = self.w
        if self.block:
            self.busy = False
        w.control = status
        w.latest = self.row["sample"]
        w.timeline.append(w.latest)
        w.monitor.update_sample(w.latest)
        w.monitor.received = self.last
        w.redraw = True
        self.refresh()

    def result(self, data):
        self.folder, self.rows = data
        mode = self.folder.name.split("_", 1)[1]
        self.busy = False
        if any(r["event"] in ("command", "e3-revoke", "ABORT") for r in self.rows):
            self.last = 0
        last = self.rows[-1]
        self.verified = last["stopped"]
        if mode == "STOP" or self.w.tabs.currentWidget() is not self.w.live:
            self.w.report(mode + " · " + verdict(self.rows).replace("\n", " · "))
        self.outcome.setText(f"{mode}  ·  {verdict(self.rows)}")
        set_alert(self.outcome, bool(last["error"]))
        events = []
        for row in self.rows:
            if "decision" in row:
                name = "STOP" if row["event"] == "command" else row["event"]
                events.append(f"{name}  ·  {DECISIONS[row['decision']]}  #{row['id']}")
                if row["e3_reason"]:
                    events.append("PL 撤销原因  ·  " + REASONS[row["e3_reason"]])
            elif row["event"] == "sample" and row["feedback"] != "BUFFER_OFF":
                events.append(INPUTS.get(row["feedback"], row["feedback"]))
        self.receipt.setText("\n".join(events) or "尚未请求打开共享缓冲")
        self.last_log = "\n\n".join(describe_event(r) for r in self.rows if r["event"] not in ("initial", "version"))
        exp = self.w.experiments
        exp.add_session(self.folder)
        exp.last_session = self.folder
        self.refresh()

    def allowed(self):
        return self.fresh and self.folder is not None and not self.block

    def refresh(self):
        if not self.enabled:
            return
        w = self.w
        fresh = self.fresh
        if self.pending and not self.allowed():
            self.cancel(refresh=False)
        ready = self.allowed() and not self.pending
        for item in (*self.buttons.values(), self.mode):
            item.setEnabled(ready)
        self.confirm.setEnabled(bool(self.pending) and self.allowed() and
                                (self.pending != "F_Reset" or self.cleared.isChecked()))
        message = ("操作中 · 可随时 STOP" if self.busy else
                   UNKNOWN if not fresh and self.last else "等待采样推进" if not fresh else
                   self.block or ("等待人工确认" if self.pending else "禁止态已核对 · 可选择单项"))
        w.actions[Action.ALIGN_START].hide()
        w.run_title.hide()
        self.permission.setText(message)
        set_alert(self.permission, bool(self.block or (self.last and not fresh and not self.busy)))
        w.global_state.setText("核对中" if self.busy else "未知" if not fresh else "初态异常" if self.block else "禁止态")
        w.live_state.setText(message if not fresh or self.block else "")
        w.live_state.setVisible(bool(w.live_state.text()))
        set_alert(w.live_state, bool(self.block or (not fresh and not self.busy)))
        w.alert_line.hide()
        readings = values(self, w.control)
        for (caption, number), title, key in zip(w.live_pair, ("CTRL_EN 请求", "PWM_EN 许可"),
                                                 ("e3.ctrl_en", "e3.pwm_en")):
            caption.setText(title)
            number.setText(readings[key])
            number.setToolTip("控制器逻辑读回，实物另测")
        for op, key in SHORTCUTS.items():
            original, result = w.workspace.quick[op]
            original.hide()
            btn = self.buttons[key]
            btn.setEnabled(ready)
            btn.setToolTip("选择单项，在左栏确认后才发请求")
            result.setText("逻辑 " + readings["e3." + key.lower()])
            result.setToolTip("PL 逻辑电平，驱动响应须独立确认")
            result.show()
        strip = w.workspace.drive
        strip.power.setText("PWM 禁止")
        strip.reset.hide()
        strip.ctrl.hide()
        strip.pwm.setText("PWM_EN " + readings["e3.pwm_en"])
        for pin, key in zip(strip.pins, ("erri", "erru")):
            pin.setText(key.upper() + " " + readings["e3." + key])
        strip.fault.setText("联锁异常" if self.block else "接口测试")
        feedback = readings["e3.erri"]
        if feedback not in ("未知", "反馈无效"):
            feedback = INPUTS.get(self.row["feedback"], "待核对")
        qep = "未知" if not fresh else "有效" if w.latest.get("qep_feedback_qualified") else "未就绪"
        w.workspace.quick[Action.CLEAR][1].setVisible(True)
        for item, (name, value) in zip(w.conditions, (
                ("双核采样", "推进" if fresh else "未知"),
                ("电流反馈", "未知" if not fresh else "有效" if w.latest.get("current_valid") else "未就绪"),
                ("编码器反馈", qep), ("控制与联锁", feedback))):
            item.setText(f"{name}        {value}    ›")
        if not fresh and w.monitor.received is not None:
            w.monitor.clear_values("E3 · 当前数据未知", "未知")
        w.workspace.band.setVisible(w.tabs.currentWidget() is w.live)
        w.arrange_header()
        w.watch.refresh()
        if w.workspace.tuning.isVisible():
            w.workspace.tuning.refresh()
        if w.device.isVisible():
            w.device.refresh()
