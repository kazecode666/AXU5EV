"""E4 position work area. The board owns motion, arrival and dwell timing."""

from PySide6.QtCore import Qt, QSignalBlocker, QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

from scripts.motor_control_client import Action, Mode
from .charts import Charts
from .loop_tuning import LoopTuning, POSITION
from .e4 import position_ready
from .motion_limit import MotionLimit, number
from .panels import button, label
from .style import set_alert
from .telemetry import PANELS, TICK_HZ, display_value
from .trajectory import preview, same_position


FIELDS = (
    ("position_mm", "目标位置", "mm", 0, -110, 110),
    ("b_mm", "终点 B", "mm", 10, -110, 110),
    ("v_traj", "规划峰速 V", "mm/s", 10, 1, 30),
    ("v_pos", "位置环限速", "mm/s", 20, 1, 30),
    ("a_traj", "加速度 A", "mm/s²", 100, 1, 200),
    ("j_traj", "加加速度 J", "mm/s³", 500, 1, 1000),
    ("cycles", "往复次数", "0 连续", 1, 0, 10000),
    ("dwell_ms", "端点停留", "ms", 500, 0, 60000),
)
EXTRA = {"adopted_position_mm": "目标线", "speed_ref_mm_s": "v_ref",
         "position_loop_speed_ref_mm_s": "v_ref_pos"}
PHASES = ("无任务", "运动中", "端点停留", "完成 · 保持", "已取消后续段", "给定被拒")
LEGS = ("单程", "首段去 A", "A → B", "B → A")
PLANNED_SPEED = next(line for line in PANELS[3][2] if line[1] == "v_plan_mm_s")


def mm(x):
    return "—" if x is None else f"{x:+.3f} mm"


class PositionPage(QWidget):
    def __init__(self, w):
        super().__init__()
        self.w = w
        base = QHBoxLayout(self)
        base.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFixedWidth(312)
        panel = QFrame(objectName="paper")
        scroll.setWidget(panel)
        base.addWidget(scroll)
        left = QVBoxLayout(panel)
        left.setSpacing(7)
        left.addWidget(QLabel("位置闭环", objectName="sectionTitle"))
        keys = QGridLayout()
        self.apply = button("选择位置闭环", self.choose)
        keys.addWidget(self.apply, 0, 0)
        self.proxies = {}
        for i, (action, title) in enumerate(((Action.SERVO, "伺服使能"), (Action.HALT, "停止运动"),
                                             (Action.PAUSE, "伺服下使能")), 1):
            item = button(title, lambda _, a=action: w.actions[a].click())
            self.proxies[action] = item
            keys.addWidget(item, *divmod(i, 2))
        self.proxies[Action.PAUSE].setToolTip("退出当前闭环，PWM 与使能关闭，继电器保留，无位置保持")
        left.addLayout(keys)
        self.current = label("", "diagValue")
        left.addWidget(self.current)
        self.title = QLabel(objectName="sectionTitle")
        left.addWidget(self.title)
        self.kind = QComboBox()
        self.kind.addItems(["单次 PTP", "往复  A → B → A"])
        left.addWidget(self.kind)
        table = QGridLayout()
        table.setVerticalSpacing(4)
        self.edits = {}
        self.fields = {}
        for row, (key, name, unit, value, low, high) in enumerate(FIELDS):
            edit = QLineEdit(str(value), alignment=Qt.AlignmentFlag.AlignRight)
            edit.setToolTip(f"{name}  {low:g} ～ {high:g}  {unit}")
            edit.setAccessibleName(name)
            edit.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            edit.setMinimumWidth(68)
            self.edits[key] = edit
            edit.textChanged.connect(self.changed)
            self.fields[key] = QLabel(name), edit, QLabel(unit, objectName="detail")
            for col, widget in enumerate(self.fields[key]):
                table.addWidget(widget, row, col)
        table.setColumnStretch(1, 1)
        left.addLayout(table)
        self.kind.currentIndexChanged.connect(self.changed)
        self.edits["position_mm"].textEdited.connect(self.edit_target)
        self.user_target = False
        w.refs["position_mm"].valueChanged.connect(self.mirror)
        self.message = label("", "detail")
        left.addWidget(self.message)
        self.move = w.actions[Action.PTP] = button("执行单次 PTP", self.submit, "primary")
        self.cancel = w.actions[Action.CANCEL_PTP] = button("取消后续段", lambda: w.send_action(Action.CANCEL_PTP))
        self.cancel.setToolTip("本段继续至到位，取消以后各段。立即停止请按全局 STOP。")
        left.addWidget(self.move)
        left.addWidget(self.cancel)
        self.receipt = label("", "response")
        left.addWidget(self.receipt)
        self.limit = MotionLimit(w, w.e4.deck.limit)
        left.addWidget(self.limit)
        self.tuning = LoopTuning(w, POSITION)
        left.addWidget(self.tuning)
        left.addWidget(label("绝对目标相对本轮行程零点，范围 ±110 mm。独立超速保护 100 mm/s。", "detail"))
        self.end = button("结束本轮 · 释放继电器", w.actions[Action.END].click)
        left.addWidget(self.end)
        left.addStretch()
        charts = QScrollArea()
        charts.setWidgetResizable(True)
        body = QWidget()
        charts.setWidget(body)
        self.area = QVBoxLayout(body)
        self.area.setContentsMargins(0, 0, 0, 0)
        self.area.setSpacing(6)
        base.addWidget(charts, 1)
        self.confirmation = QFrame(objectName="paper")
        confirm = QHBoxLayout(self.confirmation)
        self.prompt = label()
        confirm.addWidget(self.prompt, 1)
        self.confirm = button("确认启动 · 输出 PWM", w.e4.confirm.click, "primary")
        confirm.addWidget(self.confirm)
        confirm.addWidget(button("取消", self.cancel_start))
        self.area.addWidget(self.confirmation)
        self.confirmation.hide()
        bar = QHBoxLayout()
        self.view = QComboBox()
        self.view.addItems(["规划预览", "运行实测"])
        self.view.currentIndexChanged.connect(self.change_view)
        bar.addWidget(self.view)
        self.options = {}
        for key, name in EXTRA.items():
            box = self.options[key] = QCheckBox(name)
            box.toggled.connect(self.traces)
            bar.addWidget(box)
        bar.addStretch()
        self.pause = button("暂停画面", self.pause_draw)
        self.pause.setCheckable(True)
        self.pause.setToolTip("只暂停显示，采集、落盘与运动继续")
        self.record = button("开始记录", w.toggle_recording)
        self.capture = w.capture_menu()
        bar.addWidget(self.pause)
        bar.addWidget(self.record)
        bar.addWidget(self.capture)
        self.bar = bar
        self.area.addLayout(bar)
        self.description = label("", "diagValue")
        self.area.addWidget(self.description)
        self.summary = label("", "detail")
        self.area.addWidget(self.summary)
        self.applied = label("", "response")
        self.area.addWidget(self.applied)
        self.applied.hide()
        self.feedback = QFrame(objectName="paper")
        meter = QGridLayout(self.feedback)
        meter.setContentsMargins(12, 6, 12, 8)
        self.values = {}
        for i, key in enumerate(("任务", "当前目标", "跟随误差", "规划方向", "已执行", "到位", "停留剩余")):
            meter.addWidget(QLabel(key, objectName="metricName"), 0, i)
            self.values[key] = QLabel("—", objectName="diagValue")
            meter.addWidget(self.values[key], 1, i)
        self.area.addWidget(self.feedback)
        c = self.charts = Charts()
        c.channel_button()
        c.splitter.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
        c.splitter.setMinimumHeight(338)
        c.timebase.setEnabled(False)
        c.position_view = True
        c.locked.connect(lambda: self.pause.setChecked(True) if self.view.currentIndex() else None)
        self.pause.toggled.connect(self.pause_label)
        c.locked.connect(w.fault_capture.freeze_view)
        c.mode_button.hide()
        self.area.insertWidget(self.area.indexOf(self.feedback), c, 1)
        # Validate every edit immediately, draw just the last preview in
        # the event batch so typing cannot starve incoming feedback.
        self.preview_draw = QTimer(self, singleShot=True)
        self.preview_draw.timeout.connect(self.plot_preview)
        self.reset()
        self.change_view()

    def reset(self):
        self.last_drawn = self.origin = self.pending = self.pending_revision = None
        self.plot_tick = None
        self.plan = self.accepted = None
        self.error = ""
        self.receipt.clear()
        self.view.setCurrentIndex(0)
        self.changed()

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()
        self.draw()

    def cancel_start(self):
        self.w.e4.cancel()
        self.refresh()

    def choose(self):
        w = self.w
        if w.e4.active and w.mode.isEnabled():
            w.e4.deck.pick(Mode.POSITION)
            w.e4.refresh()
            # Local selection only. SERVO is a separate explicit request.

    def edit_target(self):
        self.user_target = True

    def mirror(self, value):
        # Use the live draft while ready. START's zero placeholder must never
        # replace a locally prepared route or become a move of its own.
        w = self.w
        if ((w.tabs.currentWidget() is w.live or not self.user_target)
                and w.mode.currentData() == Mode.POSITION and w.fresh_status().get("e4", {}).get("state") == 9
                and not w.edits.awaiting_hold and not self.kind.currentIndex()
                and not self.edits["position_mm"].hasFocus()):
            self.edits["position_mm"].setText(str(value))

    def request(self):
        repeat = self.kind.currentIndex()
        result = {"repeat": repeat}
        for key, name, _, _, low, high in FIELDS:
            if not repeat and key in ("b_mm", "cycles", "dwell_ms"):
                result[key] = 0
                continue
            value = number(self.edits[key], low, high)
            if key in ("cycles", "dwell_ms"):
                if not value.is_integer():
                    raise ValueError(f"{name} 请填整数")
                value = int(value)
            if key in ("position_mm", "b_mm") and round(value, 5) != value:
                raise ValueError(f"{name} 最多保留五位小数")
            result[key] = value
        if repeat and result["position_mm"] == result["b_mm"]:
            raise ValueError("往复的 A 与 B 不能相同")
        if result["v_traj"] > result["v_pos"]:
            raise ValueError("规划峰速不能超过位置环限速")
        return result

    def changed(self):
        repeat = self.kind.currentIndex()
        for key in ("b_mm", "cycles", "dwell_ms"):
            for field in self.fields[key]:
                field.setVisible(bool(repeat))
        self.fields["position_mm"][0].setText("起点 A" if repeat else "目标位置")
        self.move.setText("执行往复" if repeat else "执行单次 PTP")
        try:
            self.task = self.request()
            self.error = ""
        except ValueError as err:
            self.task = None
            self.error = str(err)
        self.plan = None
        if self.isVisible() and self.w.e4.active:
            self.w.e4.refresh()
        self.refresh()

    def valid_task(self, sample):
        return bool(self.task and self.task["v_pos"] <= sample.get("v_limit", 0))

    def submit(self):
        w = self.w
        shown = self.origin
        w.e4.refresh()
        self.refresh()
        sample = w.e4.fresh_sample()
        if not w.e4.active or not self.move.isEnabled() or not self.valid_task(sample):
            return
        if (not position_ready(w.fresh_status(), sample)
                or not same_position(self.origin, sample.get("adopted_position_mm"))):
            return
        if not self.view.currentIndex() and self.charts.rows:
            shown = self.charts.rows[0][1]["position_ref_mm"]
        if not same_position(self.origin, shown):
            if not self.view.currentIndex():
                self.plot_preview()
            self.receipt.setText("预览已更新 · 请核对起点与方向")
            return
        task = dict(self.task, id_a=w.refs["id_a"].draft_value())
        spin = w.refs["position_mm"]
        spin.position_typed = True
        w.edits.invalid.discard("position_mm")
        spin.setValue(task["position_mm"])
        self.pending, self.pending_revision = self.plan, None
        self.accepted = None
        self.receipt.setText("等待控制器回执")
        w.send_action(Action.PTP, values=task)

    def reply(self, action, reply, sent, decision):
        if action == Action.LIMIT:
            master = self.limit.source
            master.error = "未采用 · " + decision if reply["decision"] else ""
            if master.error:
                master.requested = None
            return
        failed = bool(reply["decision"])
        if action == Action.PTP:
            if failed:
                self.clear_task()
            else:
                self.pending_revision = reply["accepted_revision"]
        title = "取消后续段" if action == Action.CANCEL_PTP else "位置任务"
        self.receipt.setText(title + " · " + decision)
        set_alert(self.receipt, failed)

    def clear_task(self):
        self.pending = self.pending_revision = self.accepted = None
        self.receipt.clear()

    def refresh(self):
        w = self.w
        active = w.identity.get("e4_schema") in (8, 9)
        status = w.fresh_status() if active else {}
        sample = w.e4.fresh_sample() if active else {}
        e = status.get("e4", {})
        task = e.get("ptp", {})
        phase = task.get("phase", 0)
        moving = phase in (1, 2)
        # A short first leg can settle before the first poll after submission.
        arrival = sample.get("e4", {}).get("ptp", {}).get("arrival_revision")
        if self.pending_revision and (arrival == self.pending_revision or
                                      sample.get("ptp_tick") and sample.get("adopted_revision") == self.pending_revision):
            self.accepted = self.pending
            self.pending = self.pending_revision = None
            self.view.setCurrentIndex(1)
        if phase == 5 and (not self.pending or self.pending_revision and
                           sample.get("host_receipt_revision") == self.pending_revision):
            self.clear_task()
            self.receipt.setText("控制器拒绝位置给定 · 请核对当前目标")
            set_alert(self.receipt, True)
        elif status and (self.accepted or self.pending) and (e.get("state") != 9 or self.accepted and not phase):
            self.clear_task()
        if not self.isVisible():
            return
        mode = w.mode.currentData() == Mode.POSITION
        self.record.setEnabled(active and not w.e3.enabled)
        recording = w.trend_file is not None
        self.record.setText("结束记录" if recording else "开始记录")
        self.capture.setEnabled(w.fast_capture.isEnabled())
        self.record.setToolTip("\n".join(filter(None, (w.trend_status.text(), w.trace_state.text()))))
        if recording:
            self.record.setEnabled(w.stop_trend_button.isEnabled())
        self.limit.refresh(status, sample)
        self.tuning.refresh(sample)
        self.apply.setEnabled(active and w.mode.isEnabled() and e.get("state") in (5, 8) and bool(e.get("flags", 0) & 64))
        self.end.setEnabled(active and w.actions[Action.END].isEnabled())
        for action, proxy in self.proxies.items():
            if action == Action.SERVO:
                proxy.setVisible(e.get("state") in (5, 8))
            proxy.setEnabled(active and mode and w.actions[action].isEnabled())
        self.confirmation.setVisible(bool(active and w.e4.pending and w.e4.pending[0] in (Action.START, Action.SERVO)))
        if not self.confirmation.isHidden():
            self.prompt.setText(w.e4.prompt.text())
            self.confirm.setEnabled(w.e4.confirm.isEnabled())
        self.cancel.setVisible(moving and bool(task.get("repeat")))
        if not active:
            self.move.setEnabled(False)
            self.cancel.setEnabled(False)
        position, ref, target = (display_value(sample, line) for line in PANELS[2][2])
        current = "当前位置  " + mm(position)
        if mode and active:
            current += " · id_ref " + ("待修正" if "id_a" in w.edits.invalid else f"{w.refs['id_a'].draft_value():g} A")
        self.current.setText(current)
        self.apply.setToolTip(w.reason.text() if active else "先连接 E4，完成供电准备及初始对齐")
        self.title.setText("下次任务 · 仅预览" if moving else "运动设置")
        self.receipt.setVisible(bool(self.receipt.text()))
        self.applied.setVisible(sample.get("mode") == Mode.POSITION and sample.get("reference_permitted") is True)
        if not self.applied.isHidden():
            # Same-point id updates and rejected moves retain the Host limit.
            # Never present ptp.v_pos (the request) as the adopted value.
            actual = sample.get("v_pos")
            text = "生效位置环限速 v_pos " + ("待回读" if actual is None else f"{actual:g} mm/s")
            if phase in (1, 2, 3, 4) and task.get("tick") and task.get("v_traj"):
                text += (f" · 任务 V {task['v_traj']:g} mm/s · A {task['a_traj']:g} mm/s²"
                         f" · J {task['j_traj']:g} mm/s³")
            self.applied.setText(text)
        limiting = self.task and self.task["v_pos"] > sample.get("v_limit", 30)
        error = self.error or ("位置环限速超过生效上限，请调整" if limiting else "")
        hint = ("离线预览 · 连接 E4 后可运行" if not active else "等待读取状态" if not status
                else "本段参数已锁定，结束后再执行" if moving
                else "位置环就绪 · 执行后按目标运动" if self.move.isEnabled()
                else "本段到位后再提交新任务" if mode and e.get("state") == 9 and not sample.get("host_ready")
                else "请核对给定与运行许可" if mode and e.get("state") == 9
                else "正在初始对齐" if e.get("state") == 7
                else w.reason.text() if e.get("state") in (6, 10)
                else "已对齐 · 伺服使能后保持当前位置" if e.get("flags", 0) & 128 and mode
                else "已对齐 · 可选择位置闭环" if e.get("flags", 0) & 128
                else "伺服使能后先对齐，再保持当前位置" if self.apply.isEnabled() or mode
                else "请先完成供电准备，再选择位置闭环")
        # Surface the same interruption/fault warning as the live control page,
        # even while a local preview contains an unfinished edit.
        alert = active and w.reason.property("alert")
        if active and status and e.get("state") in range(3, 10) and not sample.get("qep_feedback_qualified"):
            error = "反馈过期或未就绪 · 禁止启动，请核查。"
        self.message.setText(w.reason.text() if alert else error or hint)
        set_alert(self.message, bool(alert or error))
        ready = sample.get("host_ready") if sample.get("mode") == Mode.POSITION else None
        speed = display_value(sample, PLANNED_SPEED)
        direction = "正向" if speed and speed > 0 else "反向" if speed else "零速" if speed == 0 else "—"
        if moving:
            direction = LEGS[task["leg"]] + " · " + direction
        completed = task.get("cycles", 0) if task.get("repeat") else int(phase == 3)
        values = (PHASES[phase] if task else "—", mm(target),
                  mm(ref-position if ref is not None and position is not None else None), direction,
                  str(completed) if task else "—",
                  "是" if ready else "否" if ready is False else "—",
                  f'{task["dwell_left_ms"]} ms' if phase == 2 else "—")
        for item, value in zip(self.values.values(), values):
            item.setText(value)
        start = target if target is not None else position
        # A new adopted endpoint changes the draft even with a fixed viewport.
        if self.task and (self.plan is None or start is not None and not same_position(start, self.origin)):
            self.origin = start
            self.plan = preview(start or 0., self.task)
            self.offline = start is None
            if not self.view.currentIndex():
                self.preview_draw.start(0)
        elif not self.task and not self.view.currentIndex() and self.charts.rows:
            self.preview_draw.start(0)
        live = self.view.currentIndex()
        if live:
            caption = ("断开前历史" if not active and self.charts.rows else "未连接" if not active
                       else "已暂停显示 · 底栏仍为当前读数" if self.pause.isChecked()
                       else "运行实测" if sample else "等待有效采样")
            self.description.setText("故障回看 · 实验相对时间，底栏为当前读数" if self.charts.fault_tick is not None
                                     else caption + (" · 所示段实际采用为 0 s" if self.plot_tick else " · 趋势时间"))
        elif self.plan:
            self.description.setText(("预览 · 假定起点 0 mm · " if self.offline else "预览 · ") + self.plan[3])
        else:
            self.description.setText("请核对运动设置")
        plan = (self.pending or self.accepted) if live else self.plan
        if plan:
            prefix = ("待采用 · " if self.pending else "已采用 · ") if live else ""
            self.summary.setText(f"{prefix}理论时长 {plan[2]} · 可达峰速 {plan[1]:.3f} mm/s · 未计到位等待"
                                 " · 速度参考另受 100 mm/s² 斜坡限制")
        else:
            self.summary.setText("v_plan 规划速度 · v_ref_pos 位置环输出 · v_ref 最终参考 · v 实测速度")

    def traces(self):
        c = self.charts
        live = self.view.currentIndex()
        keys = {"position_ref_mm", "v_plan_mm_s"}
        if live:
            keys.update(("position_mm", "speed_mm_s"))
        for key, box in self.options.items():
            box.setVisible(bool(live) or key == "adopted_position_mm")
            if box.isChecked() and not box.isHidden():
                keys.add(key)
        for index in (2, 3):
            for _, key, *_ in PANELS[index][2]:
                with QSignalBlocker(c.channels[key]):
                    c.curves[key].setVisible(key in keys)
        c.set_preset((2, 3))

    def change_view(self):
        self.preview_draw.stop()
        self.charts.fault_tick = None
        self.pause.setChecked(False)
        live = self.view.currentIndex()
        self.pause.setVisible(bool(live))
        self.charts.mode_button.setChecked(False)
        self.charts.planning = not live
        self.charts.show_rows([])
        self.traces()
        self.last_drawn = None
        if live:
            self.draw()
        else:
            self.plan = None
        self.refresh()

    def plot_preview(self):
        self.preview_draw.stop()
        c = self.charts
        # Keep time cursors, not indices or stale values from a different route.
        times = c.x[c.positions]
        pinned = c.pinned
        c.show_rows(self.plan[0] if self.plan else [])
        if c.rows and len(times):
            c.clear_cursor()
            for t in times:
                c.place(t)
            if pinned:
                c.pinned = True
                c.show_probe(*c.pinned_signal, c.positions[-1])

    def pause_label(self):
        self.pause.setText("回到实时" if self.pause.isChecked() else "暂停画面")
        self.refresh()

    def pause_draw(self, paused):
        if not paused:
            self.w.fault_capture.freeze_view()
            self.charts.fault_tick = None
            self.charts.mode_button.setChecked(False)
            self.charts.clear_cursor()
            self.charts.follow = True
            self.last_drawn = None
            self.draw()

    def draw(self):
        if not self.view.currentIndex() or self.pause.isChecked():
            return
        line = self.w.timeline
        if line.last_tick == self.last_drawn:
            return
        self.last_drawn = line.last_tick
        # No estimated start and no differentiated PC samples. Keep genuine gaps.
        # Use the actual last plotted row, including while viewing a disconnected history.
        last = next((s for _, s in reversed(line.rows) if s), {})
        adopted = last.get("ptp_tick")
        if not adopted and last.get("adopted_mode") == Mode.POSITION:
            adopted = last.get("adopted_tick")
        self.plot_tick = adopted
        if adopted:
            rows = []
            for _, sample in line.rows:
                if not sample:
                    if rows:
                        rows.append((rows[-1][0], None))
                elif sample["tick"] >= adopted:
                    rows.append(((sample["tick"]-adopted)/TICK_HZ, sample))
        else:
            rows = line.rows
        self.charts.show_rows(rows)
