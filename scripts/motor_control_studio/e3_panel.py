"""Dedicated E3 controls inside Studio's existing splitter and three-page navigation."""

from time import monotonic

from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QPlainTextEdit, QScrollArea, QVBoxLayout, QWidget)

from scripts.motor_control_client import Action
from .e3_history import History
from .e3_records import DECISIONS, INPUTS, REASONS, STAGES, describe_event, logic, verdict
from .e3_session import BADGE, UNKNOWN
from .panels import button, label
from .parameters import describe
from .style import set_alert


def card(layout, title):
    frame = QFrame(objectName="paper")
    box = QVBoxLayout(frame)
    box.addWidget(QLabel(title, objectName="sectionTitle"))
    layout.addWidget(frame)
    return box


class E3Panel:
    def __init__(self, w):
        self.w = w
        self.enabled = self.busy = False
        self.folder = self.pending = None
        self.history = History(w)
        self.device = QFrame(objectName="paper")
        layout = QVBoxLayout(self.device)
        layout.addWidget(QLabel("E3  ·  双核身份、采样与联锁", objectName="sectionTitle"))
        self.details = QPlainTextEdit(readOnly=True)
        layout.addWidget(self.details)
        w.tabs.addWidget(self.device)
        w.tabs.addWidget(self.history)
        self.left = QWidget()
        left = QVBoxLayout(self.left)
        left.setContentsMargins(0, 0, 0, 0)
        box = card(left, "整口验证   /   单次请求")
        self.permission = label("", "badge")
        box.addWidget(self.permission)
        self.buttons = {}
        self.mode = QComboBox()
        for mode in ("revoke", "stop", "expire"):
            self.mode.addItem(STAGES[mode], mode)
        for key, title in (("buffer", "检查共享缓冲"), ("RELCON", "RELCON   继电器"),
                           ("ENCON", "ENCON   驱动使能"), ("F_Reset", "F_Reset   清锁存")):
            if key == "RELCON":
                box.addWidget(label("继电器 / 使能的结束方式"))
                box.addWidget(self.mode)
            self.buttons[key] = button(title, lambda _, k=key: self.select(k))
            box.addWidget(self.buttons[key])
        self.confirmation = QWidget()
        form = QVBoxLayout(self.confirmation)
        form.setContentsMargins(0, 0, 0, 0)
        self.prompt = label("", "warning")
        form.addWidget(self.prompt)
        self.cleared = QCheckBox("已核实实际故障原因消除")
        self.cleared.toggled.connect(self.refresh)
        form.addWidget(self.cleared)
        row = QHBoxLayout()
        self.confirm = button("确认一次", self.execute, "primary")
        row.addWidget(self.confirm)
        row.addWidget(button("取消", self.cancel))
        form.addLayout(row)
        box.addWidget(self.confirmation)
        self.confirmation.hide()
        box.addWidget(label("吸合与使能须两份有效双高反馈。\n清锁存独立判读，禁止自动使能。"))
        box = card(left, "本次结果   /   控制器")
        self.outcome = label("", "detail")
        self.receipt = label()
        box.addWidget(self.outcome)
        box.addWidget(self.receipt)
        box.addWidget(button("回看与填写实测  →", lambda: w.navigate(2), "link"))
        left.addStretch()

        self.right = QScrollArea()
        self.right.setWidgetResizable(True)
        self.right.setMinimumWidth(300)
        content = QWidget()
        self.right.setWidget(content)
        side = QVBoxLayout(content)
        side.setContentsMargins(0, 0, 0, 0)
        box = card(side, "实时反馈   /   PL 逻辑")
        self.levels = []
        grid = QGridLayout()
        for n, title in enumerate(("CTRL_EN 请求", "RELCON  ·  7 脚", "ENCON  ·  8 脚",
                                   "F_Reset  ·  9 脚", "PWM_EN", "ERRI / ERRU")):
            grid.addWidget(QLabel(title, objectName="metricName"), n, 0)
            item = label("", "badge")
            grid.addWidget(item, n, 1)
            self.levels.append(item)
        box.addLayout(grid)
        self.state = label()
        box.addWidget(self.state)
        box.addWidget(label("低速波形无法确认短脉冲。请独立实测六路 PWM、接口与驱动响应。", "warning"))
        self.captured = label()
        box.addWidget(self.captured)
        box = card(side, "构建参数   /   只读")
        box.addWidget(label("App  0x45334103   ·   PL  0x45335003"))
        params = QPlainTextEdit(readOnly=True)
        params.setPlainText(describe(True))
        params.setMinimumHeight(135)
        box.addWidget(params)
        side.setStretch(1, 1)

    def switch(self, active):
        w = self.w
        self.enabled = active
        self.cancel()
        self.busy, self.last, self.block = False, 0, ""
        self.verified = False
        self.captured.clear()
        self.last_log = ""
        set_alert(self.outcome, False)
        self.outcome.setText("正在核对初态")
        self.receipt.clear()
        self.details.clear()
        self.folder = None
        scroll = w.columns.widget(0)
        previous = scroll.takeWidget()
        previous.hide()
        if active:
            self.legacy = previous
        scroll.setWidget(self.left if active else self.legacy)
        scroll.widget().show()
        w.columns.replaceWidget(2, self.right if active else w.workspace.tuning)
        w.workspace.apply_sizes()
        w.workspace.folds[2].setText("反馈" if active else "调参")
        for btn, result in w.workspace.quick.values():
            btn.setVisible(not active)
            btn.setEnabled(False)
            result.hide()
        for line in w.workspace.band.findChildren(QFrame, "divider"):
            line.setVisible(not active)
        for widget in (w.monitor, w.record_button, w.watch_button, w.prepare_button):
            widget.setVisible(not active)
        if active:
            for proxy, _ in w.shortcuts:
                proxy.setEnabled(False)
            for item in (w.stop_trend_button, w.trace_buttons["结束"], w.download_now,
                         w.trace_state, w.trend_status, w.pages[w.watch]):
                item.hide()
            w.profile_badge.setText(BADGE)
            w.identity_line.setText(w.identity["build_id"])
            w.identity_line.setToolTip("A53_0 · R5F_0 · one-of-three")
            w.tabs.setCurrentWidget(w.live)
            w.report("")
        elif w.tabs.currentWidget() in (self.device, self.history):
            w.tabs.setCurrentWidget(w.live)

    def select(self, key):
        if not self.allowed():
            return
        self.pending = key
        mode = self.mode.currentText() if key in ("RELCON", "ENCON") else "随后 STOP"
        self.prompt.setText(f"{self.buttons[key].text()} · {mode}\n确认母线及电机动力已隔离。")
        self.cleared.setChecked(False)
        self.cleared.setVisible(key == "F_Reset")
        self.confirmation.show()
        self.refresh()

    def cancel(self):
        self.pending = None
        self.confirmation.hide()
        self.cleared.setChecked(False)
        if self.enabled and hasattr(self, "last"):
            self.refresh()

    def execute(self):
        key = self.pending
        if not key or not self.allowed() or (key == "F_Reset" and not self.cleared.isChecked()):
            return
        mode = {"buffer": "buffer", "F_Reset": "clear"}.get(key, self.mode.currentData())
        set_alert(self.outcome, False)
        if self.w.worker.e3.submit(mode, None if key == "buffer" else key, key == "F_Reset"):
            self.busy = True
            self.outcome.setText(f"{key}  ·  正在核对新帧")
            self.receipt.clear()
        else:
            self.outcome.setText("请求已作废 · 请核对最新初态")
        self.cancel()

    def stop(self):
        self.w.worker.submit("command", Action.STOP)
        self.busy = True
        self.cancel()
        self.verified = False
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
        w.redraw = True
        self.refresh()

    def result(self, data):
        self.folder, rows = data
        mode = self.folder.name.split("_", 1)[1]
        self.busy = False
        if any(r["event"] in ("command", "e3-revoke", "ABORT") for r in rows):
            self.last = 0
        last = rows[-1]
        self.verified = last["stopped"]
        if mode == "STOP" or self.w.tabs.currentWidget() is not self.w.live:
            self.w.report(mode + " · " + verdict(rows).replace("\n", " · "))
        self.outcome.setText(f"{mode}  ·  {verdict(rows)}")
        captured = [r for r in rows if "decision" in r]
        if captured:
            target = next((r for r in captured if r.get("action_mask")), captured[0])
            self.captured.setText(f"上次回执快照  ·  {target['event']}  #{target['id']}\n"
                                  f"{logic(target['e3_status'])}\n"
                                  f"PL 撤销原因  ·  {REASONS[captured[-1]['e3_reason']]}")
        else:
            self.captured.clear()
        set_alert(self.outcome, bool(last["error"]))
        events = []
        for row in rows:
            if "decision" in row:
                name = "STOP" if row["event"] == "command" else row["event"]
                events.append(f"{name}  ·  {DECISIONS[row['decision']]}  #{row['id']}")
            elif "feedback" in row and row["feedback"] != "BUFFER_OFF":
                events.append(INPUTS.get(row["feedback"], row["feedback"]))
        self.receipt.setText("\n".join(events) or "尚未请求打开共享缓冲")
        for item in (self.outcome, self.receipt):
            item.setMinimumHeight(0)
            item.setMinimumHeight(item.heightForWidth(244) + 4)
        self.left.layout().activate()
        self.last_log = "\n\n".join(describe_event(r) for r in rows)
        if self.w.tabs.currentWidget() is self.history:
            self.history.list.insertItem(0, self.folder.name)
        self.refresh()

    def allowed(self):
        return (self.enabled and self.folder is not None and not self.busy and not self.w.disconnecting and not self.block
                and monotonic() - self.last < .35)

    def refresh(self):
        if not self.enabled:
            return
        w = self.w
        stale = monotonic() - self.last >= .35
        if self.pending and not self.allowed():
            self.cancel()
            return
        for item in (*self.buttons.values(), self.mode):
            item.setEnabled(self.allowed() and not self.pending)
        self.confirm.setEnabled(bool(self.pending) and self.allowed() and
                                (self.pending != "F_Reset" or self.cleared.isChecked()))
        message = (UNKNOWN if stale and self.last else "等待采样推进" if stale else
                   "操作中 · 可随时 STOP" if self.busy else self.block or "禁止态已核对 · 可选择单项")
        self.permission.setText(message)
        w.profile_badge.setText(BADGE)
        w.global_state.setText("未知" if stale or self.busy else "禁止态" if not self.block else "初态异常")
        w.live_state.setText(message if stale or self.busy or self.block else "")
        w.live_state.setVisible(bool(w.live_state.text()))
        set_alert(w.live_state, bool(stale or self.block))
        w.alert_line.hide()
        w.device_strip.show()
        for item, _ in w.indicators:
            item.hide()
        w.workspace.band.setVisible(w.tabs.currentWidget() is w.live)
        w.arrange_header()
        levels = ["未知"] * 6
        summary = "等待实时状态" if not self.last else "实时状态未知"
        if not stale and not self.busy:
            row, status = self.row, w.control
            bits = row["e3_status"]
            levels = ["开" if bits & 32 else "关", "高" if bits & 1 else "低",
                      "高" if bits & 2 else "低", "低 · 有效" if bits & 4 else "高 · 空闲",
                      "异常" if bits & 24 else "0 · 禁止",
                      INPUTS.get(row["feedback"], "未知") if bits & 32 else "反馈无效"]
            summary = (f"状态 0x{bits:02X}   ·   {REASONS[row['e3_reason']]}\n"
                       f"一致资格 {bits >> 6 & 1}   ·   机会已用 {bits >> 7}\n"
                       f"采样 #{row['sample']['sample_id']}   ·   tick {row['sample']['tick']}")
            info = w.identity
            details = (f"{BADGE}   ·   {info['build_id']}   ·   {info['single_action']}\n"
                       f"A53_0  net_boot {info['net_boot']}   /   R5F_0  boot {info['boot']}   "
                       f"r5_frame {row['r5_frame']}   stop_epoch {row['stop_epoch']}\n"
                       f"App 0x{info['application_id']:08X}   PL 0x{info['pl_interface_id']:08X}   "
                       f"参数已匹配  {info['params']}\n"
                       f"armed={status['armed']}   stop_pending={status['stop_pending']}\n"
                       f"{logic(bits)}   ·   {levels[-1]}\n{summary}\n"
                       "一致资格也包括稳定低锁存，吸合与使能必须双高。F_Reset 低有效。")
        else:
            details = message
        for widget, value in zip(self.levels, levels):
            widget.setText(value)
        self.state.setText(summary)
        if self.device.isVisible():
            bar = self.details.verticalScrollBar()
            pos = bar.value()
            self.details.setPlainText(details + "\n\n上次核对记录  ·  历史数据\n\n" + self.last_log)
            bar.setValue(pos)
