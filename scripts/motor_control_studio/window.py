"""Windows operator interface for the existing no-power GEM3 candidates."""

from datetime import datetime
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QFrame, QGridLayout, QGroupBox,
    QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMainWindow, QMessageBox, QScrollArea, QSpinBox, QTabWidget,
    QVBoxLayout, QWidget,
)

from scripts.motor_control_client import Action, Mode

from .gains import GainDialog
from .monitor import FeedbackStrip
from .charts import Charts
from .diagnostic_values import fault_summary
from .diagnostics import Diagnostics, STALE
from .panels import Preparation, Records, button, feedback_table, label
from .style import set_alert
from .telemetry import PROFILES, Timeline, TrendCsv
from .worker import Connection

MODES = {
    Mode.IDLE: "IDLE · 停止", Mode.CURRENT: "CURRENT · 电流测试", Mode.SPEED: "SPEED · 速度闭环",
    Mode.POSITION: "POSITION · 位置闭环", Mode.ALIGNMENT: "ALIGNMENT · 自动对齐",
}
REFERENCES = {
    Mode.IDLE: (), Mode.ALIGNMENT: (), Mode.CURRENT: ("id_a", "iq_a"),
    Mode.SPEED: ("speed_mm_s", "id_a"), Mode.POSITION: ("position_mm", "id_a"),
}
REFERENCE_LABELS = {"position_mm": "位置 (mm)", "speed_mm_s": "速度 (mm/s)",
                    "id_a": "Id (A)", "iq_a": "Iq (A)", "fine_phase_rad": "微调角 (rad)"}
DECISIONS = ("已接受", "请求格式有误", "给定超出允许范围", "请先停机", "操作条件未满足",
             "实机模式禁止此操作", "处理中", "PL 拒绝操作")
REAL_DISABLED = {Action.ARM, Action.START, Action.SETPOINT, Action.ALIGN_START,
                 Action.ALIGN_RESET, Action.DRIVER_RESET}
ACTION_NAMES = {
    Action.STOP: "STOP 停止", Action.SELECT: "选择模式", Action.CONFIRM: "确认选择",
    Action.CLEAR: "清除故障", Action.ARM: "ARM 内部许可", Action.START: "START 启动",
    Action.SETPOINT: "提交给定", Action.ALIGN_START: "开始对齐", Action.ALIGN_RESET: "对齐复位",
    Action.PI_RESET: "PI 复位", Action.DRIVER_RESET: "驱动复位", Action.CALIBRATE: "零偏校准",
    Action.FINE_PHASE: "提交角度微调",
}
TREND_WINDOWS = (10, 20, 60)


class Studio(QMainWindow):
    def __init__(self, host="192.168.50.10", port=5002, demo_port=None):
        super().__init__()
        self.setWindowTitle("AXU5EV Motor Control Studio 2.2")
        self.setWindowIcon(QIcon("studioicons:studio.svg"))
        area = self.screen().availableGeometry()
        self.resize(min(1390, area.width() - 24), min(880, area.height() - 56))
        self.setMinimumSize(900, 570)
        self.demo_port = demo_port
        self.worker = None
        self.closing = False
        self.disconnecting = False
        self.identity = {}
        self.control = {}
        self.latest = {}
        self.timeline = Timeline(window=max(TREND_WINDOWS))
        self.trend_file = None
        self.redraw = True
        self.gain_dialog = GainDialog(self)
        self.actions = {}
        self.refs = {}

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(15, 10, 15, 8)
        layout.setSpacing(9)
        layout.addWidget(self.connection_panel(host, port))
        self.tabs = QTabWidget()
        self.tabs.addTab(self.run_panel(), "实时运行")
        self.records = Records(self.send, self.report)
        self.tabs.addTab(self.records, "实验记录")
        self.diagnostics = Diagnostics(self.send)
        self.tabs.addTab(self.diagnostics, "系统诊断")
        self.tabs.addTab(Preparation(), "实验准备")
        layout.addWidget(self.tabs, 1)
        self.notice = label("等待连接。实验目标由固件报告。", "detail")
        layout.addWidget(self.notice)
        self.monitor = FeedbackStrip()
        layout.addWidget(self.monitor)
        self.setCentralWidget(content)
        self.refresh_controls()
        self.timer = QTimer(self, interval=100)
        self.timer.timeout.connect(self.refresh_feedback)
        self.timer.timeout.connect(self.draw_trend)
        self.timer.start()

    def connection_panel(self, host, port):
        panel = QFrame(objectName="connection")
        layout = QGridLayout(panel)
        layout.setContentsMargins(13, 8, 13, 9)
        title = label("Motor Control Studio", "title")
        title.setWordWrap(False)
        brand = QHBoxLayout()
        mark = QLabel()
        mark.setPixmap(self.windowIcon().pixmap(28, 28))
        brand.addWidget(mark)
        brand.addWidget(title)
        layout.addLayout(brand, 0, 0)
        self.live_state = label("运行状态未知", "detail")
        bar = QHBoxLayout()
        bar.addStretch()
        self.host = QLineEdit(host)
        self.host.setMaxLength(253)
        self.host.setMinimumWidth(155)
        self.host.setMaximumWidth(220)
        self.host.setAccessibleName("IP 地址")
        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        self.port.setValue(port)
        self.port.setMaximumWidth(84)
        self.port.setAccessibleName("TCP 端口")
        self.connect_button = button("连接", self.connect_target, "primary")
        self.disconnect_button = button("断开", self.disconnect_target)
        for widget in (QLabel("IP"), self.host, QLabel("端口"), self.port,
                       self.connect_button, self.disconnect_button, self.action_button(Action.STOP)):
            bar.addWidget(widget)
        layout.addLayout(bar, 0, 4)
        self.profile_badge = label("未连接", "badge")
        badges = QHBoxLayout()
        if self.demo_port:
            badges.addWidget(label("离线回环 · 模拟 PL", "demo"))
        badges.addWidget(self.profile_badge)
        badges.addWidget(self.live_state, 1)
        self.identity_line = label("等待读取候选身份")
        self.identity_line.setWordWrap(False)
        badges.addWidget(self.identity_line)
        self.profile_badge.setWordWrap(False)
        layout.addLayout(badges, 1, 0, 1, 5)
        layout.setColumnStretch(4, 1)
        return panel

    def run_panel(self):
        page = QWidget()
        layout = QHBoxLayout(page)
        left = QWidget()
        controls = QVBoxLayout(left)
        controls.setContentsMargins(0, 0, 3, 0)
        controls.setSpacing(7)

        state = QGroupBox("控制状态")
        state_layout = QVBoxLayout(state)
        self.running = label("等待控制状态")
        self.frame_receipt = label("等待读取控制状态")
        state_layout.addWidget(self.running)
        details = QCheckBox("给定传递详情")
        state_layout.addWidget(details)
        state_layout.addWidget(self.frame_receipt)
        self.frame_receipt.hide()
        details.toggled.connect(self.frame_receipt.setVisible)
        controls.addWidget(state)
        commands = QGroupBox("模式与给定")
        command_layout = QVBoxLayout(commands)
        self.mode = QComboBox()
        self.mode.setAccessibleName("拟选择模式")
        for mode, text in MODES.items():
            self.mode.addItem(text, mode)
        command_layout.addWidget(label("拟选择模式"))
        command_layout.addWidget(self.mode)
        self.form = QFormLayout()
        for field, limit in (("position_mm", 110), ("speed_mm_s", 20), ("id_a", .5), ("iq_a", .3)):
            spin = QDoubleSpinBox()
            spin.setAccessibleName(REFERENCE_LABELS[field])
            spin.setDecimals(5)
            spin.setRange(-limit, limit)
            spin.setSingleStep(.01 if limit < 1 else 1)
            self.refs[field] = spin
            self.form.addRow(REFERENCE_LABELS[field], spin)
        command_layout.addLayout(self.form)
        main_actions = (Action.SELECT, Action.CONFIRM, Action.CLEAR, Action.ARM,
                        Action.START, Action.SETPOINT, Action.ALIGN_START)
        command_layout.addLayout(self.action_grid(main_actions))
        self.requested = label("尚未提交请求")
        self.receipt = label("等待控制器响应", "response")
        command_layout.addWidget(self.requested)
        command_layout.addWidget(self.receipt)
        controls.addWidget(commands)

        setup = QGroupBox("标定与复位")
        setup_layout = QVBoxLayout(setup)
        self.legacy_calibration = QWidget()
        legacy_layout = QVBoxLayout(self.legacy_calibration)
        legacy_layout.setContentsMargins(0, 0, 0, 0)
        gains = QHBoxLayout()
        self.gain_a = QLineEdit(placeholderText="实测 A 路")
        self.gain_b = QLineEdit(placeholderText="实测 B 路")
        self.gain_button = button("暂存 Q24", self.send_gains)
        for field in (self.gain_a, self.gain_b, self.gain_button):
            gains.addWidget(field)
        legacy_layout.addLayout(gains)
        hint = label("REAL R03 须 J16 空置、真实零流。校准将请求打开共享缓冲。")
        hint.setToolTip("确认独立参考与 A/B 实测增益。A/count = 有符号 Q24 ÷ 2²⁴。详见 R03 首板步骤。")
        legacy_layout.addWidget(hint)
        self.gain_preview_button = button("A/count ⇄ Q24 换算", self.preview_gains)
        self.gain_status = label("增益暂存待确认 · 固件无已应用增益回读")
        legacy_layout.addWidget(self.gain_status)
        setup_layout.addWidget(self.legacy_calibration)
        self.cal_read = button("读取 ADC 数据", lambda: self.send("request", "diagnostics"))
        cal_tools = QHBoxLayout()
        cal_tools.addWidget(self.cal_read)
        cal_tools.addWidget(self.gain_preview_button)
        setup_layout.addLayout(cal_tools)
        self.cal_snapshot = label(feedback_table("等待手动读取"))
        self.an706_panel = QGroupBox("AN706 标定及 QEP")
        an706_tools = QGridLayout(self.an706_panel)
        for index, (title, callback) in enumerate((
            ("写入五路实测换算", self.configure_an706), ("三相零偏校准", self.zero_an706),
            ("取消校准", lambda: self.send("request", "an706-abort")),
            ("使能 QEP 反馈", self.enable_an706_qep), ("清除换算资格", self.clear_an706),
        )):
            an706_tools.addWidget(button(title, callback), index//2, index%2)
        an706_tools.addWidget(label("当前电角使用固定零位和方向，仅供无功率观察。STOP 关闭共享缓冲。"), 3, 0, 1, 2)
        self.an706_submission = label("等待换算或标定请求")
        an706_tools.addWidget(self.an706_submission, 4, 0, 1, 2)
        setup_layout.addWidget(self.an706_panel)
        self.an706_panel.hide()
        setup_layout.addWidget(self.cal_snapshot)
        setup_layout.addLayout(self.action_grid((Action.CALIBRATE, Action.ALIGN_RESET, Action.PI_RESET,
                                                 Action.DRIVER_RESET)))
        phase = QHBoxLayout()
        self.fine = QDoubleSpinBox()
        self.fine.setDecimals(6)
        self.fine.setRange(-3.141592, 3.141592)
        self.fine.setSingleStep(.01)
        self.fine.setSuffix(" rad")
        phase.addWidget(self.fine)
        phase.addWidget(self.action_button(Action.FINE_PHASE))
        setup_layout.addLayout(phase)
        controls.addWidget(setup)
        controls.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(left)
        scroll.setMinimumWidth(320)
        scroll.setMaximumWidth(360)
        layout.addWidget(scroll)

        trend = QWidget()
        trend_layout = QVBoxLayout(trend)
        trend_layout.setContentsMargins(4, 0, 0, 0)
        trend_bar = QHBoxLayout()
        self.sample_line = label("实时趋势 · 约 10 Hz")
        self.trend_window = QComboBox()
        self.trend_window.setAccessibleName("实时趋势时间窗")
        for seconds in TREND_WINDOWS:
            self.trend_window.addItem(f"{seconds} 秒", seconds)
        self.trend_window.setCurrentIndex(self.trend_window.findData(20))
        self.pause_draw = QCheckBox("暂停绘图")
        self.pause_draw.toggled.connect(self.resume_drawing)
        self.charts = Charts()
        self.trend_window.currentIndexChanged.connect(self.change_trend_window)
        trend_bar.addWidget(QLabel("波形监视", objectName="sectionTitle"), 1)
        trend_bar.addWidget(QLabel("时间窗"))
        trend_bar.addWidget(self.trend_window)
        trend_bar.addWidget(self.pause_draw)
        restore = button("恢复视野", self.charts.restore)
        restore.setIcon(QIcon("studioicons:fit.svg"))
        restore.setToolTip("跟随当前时间窗并自动调整纵轴")
        trend_bar.addWidget(restore)
        stats = QCheckBox("统计")
        trend_bar.addWidget(stats)
        trend_bar.addWidget(self.charts.channel_button())
        stats.toggled.connect(self.charts.stats_action.setChecked)
        self.charts.stats_action.toggled.connect(stats.setChecked)
        trend_layout.addLayout(trend_bar)
        recording_bar = QHBoxLayout()
        self.start_trend_button = button("开始保存趋势", self.choose_trend_file)
        self.stop_trend_button = button("停止保存趋势", self.stop_trend)
        self.trend_status = label("PC 趋势 CSV · 未保存")
        locate = button("反馈标定", lambda: scroll.verticalScrollBar().setValue(setup.y()))
        recording_bar.addWidget(locate)
        recording_bar.addWidget(self.start_trend_button)
        recording_bar.addWidget(self.stop_trend_button)
        recording_bar.addWidget(self.trend_status, 1)
        recording_bar.addWidget(self.sample_line)
        trend_layout.addLayout(recording_bar)
        trend_layout.addWidget(self.charts, 1)
        layout.addWidget(trend, 1)
        self.mode.currentIndexChanged.connect(self.refresh_controls)
        return page

    def action_grid(self, actions):
        layout = QGridLayout()
        for index, action in enumerate(actions):
            row, column = divmod(index, 2)
            layout.addWidget(self.action_button(action), row, column)
        return layout

    def action_button(self, action):
        item = button(ACTION_NAMES[action], lambda: self.send_action(action),
                      "stop" if action == Action.STOP else "")
        self.actions[action] = item
        return item

    def report(self, message):
        self.notice.setText(message)

    def connect_target(self):
        host = self.host.text().strip()
        if not host:
            self.report("请输入设备 IP 地址。")
            return
        if self.worker is not None:
            return
        if self.demo_port and (host != "127.0.0.1" or self.port.value() != self.demo_port):
            self.report("演示仅连接本地回环。")
            return
        self.control, self.latest = {}, {}
        self.timeline = Timeline(window=max(TREND_WINDOWS))
        self.charts.follow = True
        self.charts.show_rows((), self.trend_window.currentData())
        self.requested.setText("尚未提交请求")
        self.receipt.setText("等待控制器响应")
        set_alert(self.receipt, False)
        self.monitor.reset_session()
        self.profile_badge.setText("连接中")
        self.report("正在读取 GEM3 候选身份…")
        self.worker = Connection(host, self.port.value(), self)
        self.worker.event.connect(self.on_event)
        self.worker.finished.connect(self.connection_finished)
        self.worker.start()
        self.refresh_controls()

    def disconnect_target(self):
        if self.worker is not None:
            self.disconnecting = True
            self.worker.submit("disconnect")
            self.refresh_controls()

    def connection_finished(self):
        worker = self.worker
        self.worker = None
        if worker is not None:
            worker.deleteLater()
        self.disconnecting = False
        self.identity, self.control, self.latest = {}, {}, {}
        self.stop_trend()
        self.timeline.interrupt()
        self.redraw = True
        self.monitor.reset_session()
        self.profile_badge.setText("已断开")
        self.live_state.setText("运行状态未知")
        set_alert(self.live_state, False)
        self.cal_snapshot.setText(feedback_table("会话已断开 · 请重新读取 ADC 数据"))
        self.gain_status.setText("增益暂存待确认 · 固件无已应用增益回读")
        self.diagnostics.clear_session()
        self.profile_badge.setProperty("online", False)
        self.profile_badge.style().unpolish(self.profile_badge)
        self.profile_badge.style().polish(self.profile_badge)
        self.identity_line.setText("候选身份待重新读取")
        self.identity_line.setToolTip("")
        for key in ("position_mm", "speed_mm_s"):
            self.monitor.values[key].setToolTip("")
        self.sample_line.setText("实时趋势 · 会话已中断")
        self.frame_receipt.setText("帧回读已中断")
        self.running.setText("控制状态待重新读取")
        self.records.set_connected(False)
        self.refresh_controls()
        if self.closing:
            self.close()

    def closeEvent(self, event):
        if self.worker is not None:
            self.closing = True
            self.disconnect_target()
            event.ignore()
        else:
            self.stop_trend()
            super().closeEvent(event)

    def refresh_controls(self):
        connected = bool(self.identity) and not self.disconnecting
        ready = connected and bool(self.control)
        profile = self.identity.get("hardware_profile")
        real = profile in (2, 3)
        self.an706_panel.setVisible(connected and profile == 3)
        self.an706_panel.setEnabled(ready)
        self.legacy_calibration.setVisible(profile != 3)
        self.gain_preview_button.setVisible(profile != 3)
        self.connect_button.setEnabled(self.worker is None)
        self.disconnect_button.setEnabled(self.worker is not None and not self.disconnecting)
        self.host.setEnabled(self.worker is None)
        self.port.setEnabled(self.worker is None)
        self.diagnostics.read.setEnabled(connected)
        self.cal_read.setEnabled(connected)
        self.start_trend_button.setEnabled(connected and self.trend_file is None)
        self.stop_trend_button.setEnabled(self.trend_file is not None)
        draft = Mode(self.mode.currentData())
        board_mode = self.control.get("selected_mode")
        for field, widget in self.refs.items():
            self.form.setRowVisible(widget, field in REFERENCES[draft])
        for action, item in self.actions.items():
            enabled = ready and not (real and action in REAL_DISABLED)
            item.setEnabled(enabled)
            item.setToolTip("REAL IO 功率动作受限" if real and action in REAL_DISABLED else "")
        self.actions[Action.STOP].setEnabled(connected)
        self.actions[Action.SELECT].setEnabled(ready and draft != Mode.IDLE)
        selected = bool(self.control.get("selected_revision"))
        for action in (Action.CONFIRM, Action.FINE_PHASE):
            self.actions[action].setEnabled(ready and selected)
        self.actions[Action.START].setEnabled(ready and not real and selected and board_mode != Mode.ALIGNMENT)
        self.actions[Action.ALIGN_START].setEnabled(ready and not real and selected and board_mode == Mode.ALIGNMENT)
        self.actions[Action.SETPOINT].setEnabled(ready and not real and selected and board_mode == draft
                                                 and draft in (Mode.POSITION, Mode.CURRENT, Mode.SPEED))
        for widget in (self.gain_a, self.gain_b, self.gain_button):
            widget.setEnabled(ready and profile == 2)
        if profile == 3:
            for action, button_widget in self.actions.items():
                button_widget.setEnabled(action == Action.STOP and connected)

    def configure_an706(self):
        text, ok = QInputDialog.getMultiLineText(
            self, "AN706 实测换算", "首行填写版本、启用掩码（0–31）。随后按 Ia、Ib、Ic、Idc、Vdc 顺序，"
            "每行填写有符号偏置 Q16 和实测增益 Q24。", "")
        if not ok:
            return
        try:
            version, enable, *pairs = (int(word) for word in text.split())
            if (not 0 < version < 2**32 or not 0 <= enable < 32 or len(pairs) != 10
                    or any(not -2**31 <= value < 2**31 for value in pairs)):
                raise ValueError
        except ValueError:
            self.report("请输入版本、启用掩码和五组有符号换算参数。")
            return
        if QMessageBox.question(self, "确认实测来源", "确认启用通道的增益、极性和偏置来自独立实测？",
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes:
            self.send("request", "an706-config", version, enable, "measured", *pairs)

    def zero_an706(self):
        version, ok = QInputDialog.getInt(self, "三相零偏标定", "新标定版本", 1, 1, 2**31-1)
        if ok and QMessageBox.question(self, "确认无功率零流",
                                      "确认外部驱动和动力已物理隔离，三相实际为零电流？",
                                      QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                      QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes:
            self.send("request", "an706-zero", version, "isolated", "zero-current")

    def enable_an706_qep(self):
        if QMessageBox.question(self, "共享反馈缓冲", "确认动力已物理隔离，J16 控制输出已断开？",
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes:
            self.send("request", "qep-feedback", "enable")

    def clear_an706(self):
        if QMessageBox.question(self, "清除换算资格", "清除全部五路的当前换算启用状态？",
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes:
            self.send("request", "an706-clear")

    def send(self, kind, *args):
        if self.worker is not None and self.identity and not self.disconnecting:
            self.worker.submit(kind, *args)

    def send_action(self, action):
        mode = Mode(self.control.get("selected_mode", Mode.IDLE))
        revision = self.control.get("selected_revision", 0)
        values = {}
        if action in (Action.SELECT, Action.SETPOINT):
            mode = Mode(self.mode.currentData())
            values = {key: self.refs[key].value() for key in REFERENCES[mode]}
        elif action == Action.FINE_PHASE:
            values = {"fine_phase_rad": self.fine.value()}
        if action in (Action.START, Action.SETPOINT, Action.ARM, Action.ALIGN_START):
            revision = self.control.get("confirmed_revision", 0)
        detail = " · ".join(f"{REFERENCE_LABELS[key]} {value:g}" for key, value in values.items())
        heading = ACTION_NAMES[action]
        if action in (Action.SELECT, Action.SETPOINT, Action.FINE_PHASE):
            heading += f" · {MODES[mode]}"
        self.requested.setText(f"已请求{heading}" + (f"\n{detail}" if detail else ""))
        if action == Action.STOP:
            self.report("正在提交停机命令。")
        self.send("command", action, mode, revision, values)

    def preview_gains(self):
        self.gain_dialog.show()
        self.gain_dialog.raise_()
        self.gain_dialog.activateWindow()

    def send_gains(self):
        try:
            values = [int(field.text(), 10) for field in (self.gain_a, self.gain_b)]
            if any(not -(2**31) <= value < 2**31 or not value for value in values):
                raise ValueError
        except ValueError:
            self.report("请输入两路非零、有符号 32 位 Q24 整数。")
            return
        self.send("request", "calibration-gains", *values)

    def on_event(self, topic, data):
        if topic == "connected":
            self.identity = data
            self.an706_submission.setText("等待换算或标定请求")
            self.diagnostics.set_identity(data)
            self.profile_badge.setText(PROFILES.get(data["hardware_profile"], "未知候选"))
            self.profile_badge.setProperty("online", True)
            self.profile_badge.style().unpolish(self.profile_badge)
            self.profile_badge.style().polish(self.profile_badge)
            self.identity_line.setText(f"GEM3 TCP · {data['link_mbps']} Mb/s")
            self.identity_line.setToolTip(
                f"协议 {data['protocol']} · schema {data['schema']} · Profile {data['hardware_profile']}\n"
                f"App 0x{data['application_id']:08X} · PL 0x{data['pl_interface_id']:08X}")
            if data["hardware_profile"] == 2:
                for key in ("position_mm", "speed_mm_s"):
                    self.monitor.values[key].setToolTip("R5 数字反馈 · REAL IO 物理反馈未确认")
            self.report("已连接。命令需显式提交。")
            self.records.set_connected(True)
            self.refresh_controls()
        elif topic == "status":
            self.update_status(data)
        elif topic == "reply":
            action, reply = data
            self.diagnostics.set_reply(action, reply)
            index = reply["decision"]
            decision = DECISIONS[index] if 0 <= index < len(DECISIONS) else f"未知响应（{index}）"
            set_alert(self.receipt, index != 0)
            self.receipt.setText(f"{ACTION_NAMES[action]} · {decision}\n"
                                 f"控制器请求 #{reply['firmware_request_id']} · 给定 #{reply['accepted_revision'] or '—'}")
            self.update_status(reply)
            if action == Action.STOP:
                self.report(f"停机命令{decision}。实际运行状态见窗口顶部。")
        elif topic == "sample":
            self.latest = data
            if self.timeline.append(data):
                self.diagnostics.clear_epoch("采样计时重新开始，请重新读取诊断数据")
                self.cal_snapshot.setText(feedback_table("采样计时重新开始，请重新读取诊断数据"))
                # Invalidate the previous epoch even while drawing is paused.
                self.charts.show_rows((), self.trend_window.currentData())
                self.charts.restore()
            self.monitor.update_sample(data)
            self.diagnostics.update_live(self.monitor, data)
            self.save_trend_sample(data)
            self.redraw = True
            self.sample_line.setText(f"采样 #{data['sample_id']}")
            self.sample_line.setToolTip(f"趋势轮询约 10 Hz · PL tick {data['tick']}（50 MHz） · 有效组 0x{data['groups']:X}")
            self.update_frame(data)
        elif topic == "sample_gap":
            self.diagnostics.previous = None
            self.monitor.clear_values("暂无有效采样")
            self.timeline.interrupt()
            self.redraw = True
            self.latest = {}
            self.diagnostics.update_live(self.monitor, self.latest)
            self.live_state.setText("运行状态未知")
            set_alert(self.live_state, False)
            self.sample_line.setText("暂无可用样本")
            self.frame_receipt.setText("暂无有效采样")
        elif topic == "diagnostics":
            self.cal_snapshot.setText(self.diagnostics.update_snapshot(data))
            self.report(f"已读取诊断数据 #{data['sequence']}。" if self.diagnostics.snapshot else STALE)
        elif topic == "trace":
            self.records.update_trace(data)
        elif topic == "progress":
            self.records.update_progress(*data)
        elif topic == "downloaded":
            self.records.finish_download(data)
            self.report(f"已下载 {data['count']} 条实验记录。")
        elif topic == "download_error":
            self.records.finish_download(None)
            self.report(f"记录传输未完成：{data}")
        elif topic == "calibration-gains":
            a, b = data
            self.gain_status.setText(
                f"已暂存 A / B：{a} / {b} Q24（{a/2**24:.6g} / {b/2**24:.6g} A/count）"
                " · 来源未验证 · 已应用值无回读")
            self.report("已暂存 Q24 增益（来源未验证）。正式 R03 校准须使用实测带符号增益，并确认真实零流及物理隔离。")
        elif topic.startswith("an706-"):
            if topic == "an706-config" and data.get("gain_source") == "operator_measured":
                self.an706_submission.setText(f"已提交 v{data['version']} · 操作者声明实测 · 等待 PL 回读")
            elif topic == "an706-zero":
                self.an706_submission.setText(f"已提交零偏校准 v{data['version']} · 等待 PL 回执")
            else:
                self.an706_submission.setText("已提交取消或清除 · 等待 PL 回执")
            self.report("命令已送至 PL。请读取 ADC 数据核对标定回执和活动版本。")
        elif topic == "qep-feedback":
            self.report("共享反馈缓冲使能请求已回读。STOP 撤销使能。")
        elif topic == "error":
            self.report(f"通信或请求失败：{data}")
            if data == "NO_DIAGNOSTICS":
                self.diagnostics.clear_snapshot(STALE)
                self.diagnostics.update_live(self.monitor, self.latest)
                self.cal_snapshot.setText(feedback_table(STALE))

    def refresh_feedback(self):
        if self.monitor.expire():
            self.diagnostics.update_live(self.monitor, self.latest)
            self.live_state.setText("在线状态已过期")
            set_alert(self.live_state, False)
            self.frame_receipt.setText("控制读数已过期")
        self.diagnostics.refresh_age()

    def update_status(self, status):
        self.control = status
        mode = MODES.get(status["selected_mode"], "未知")
        ready = "已确认" if status["selection_confirmed"] else "待确认"
        self.running.setText(
            f"已选 {mode} · {ready}\n给定编号（选择 / 确认 / 下发）"
            f"{status['selected_revision']} / {status['confirmed_revision']} / {status['dispatched_revision']}\n"
            f"运行许可{'已授予' if status['armed'] else '未授予'} · "
            f"故障清除{'已确认' if status['clear_confirmed'] else '未确认'}"
            + (" · 正在停机" if status['stop_pending'] else ""))
        self.refresh_controls()

    def update_frame(self, sample):
        if self.monitor.received is None:
            self.live_state.setText("在线状态已过期")
            set_alert(self.live_state, False)
            self.frame_receipt.setText("控制读数已过期")
            return
        if not sample["groups"] & 1:
            self.live_state.setText("运行状态未知")
            set_alert(self.live_state, False)
            self.frame_receipt.setText("控制状态与反馈采样时刻未对齐")
            return
        profile = self.identity.get("hardware_profile")
        set_alert(self.live_state, bool(sample["fault"] & 4) if profile == 3 else bool(sample["fault"]))
        mode = MODES.get(sample["mode"], "未知模式")
        self.live_state.setText(f"{mode}　·　{fault_summary(sample['fault'], profile)}")
        adopted = f"#{sample['p0_version']} · 采样 #{sample['p0_target']}" if sample["p0_valid"] else "—"
        committed = (f"#{sample['accepted_version']} · 目标采样 #{sample['accepted_target']}" if sample["commit_accepted"]
                     else f"未确认（结果 {sample['commit_result']}）")
        self.frame_receipt.setText(
            f"运行 {MODES.get(sample['mode'], '未知')} · 对齐状态 {sample['alignment_state']} · 故障 0x{sample['fault']:X}\n"
            f"控制模型读取给定 #{sample['command_revision']} · 上位机命令 #{sample['host_receipt_revision']}\n"
            f"PL 接收给定 {committed}\nPL 当前使用 {adopted}")
        self.frame_receipt.setToolTip("PL 接收依据 COMMIT 应答。当前使用依据 P0 生效记录。")

    def resume_drawing(self, paused):
        if not paused:
            self.redraw = True

    def draw_trend(self):
        if self.redraw and not self.pause_draw.isChecked() and self.tabs.currentIndex() == 0:
            self.charts.show_rows(self.timeline.rows, self.trend_window.currentData())
            self.redraw = False

    def change_trend_window(self):
        self.charts.set_window(self.trend_window.currentData())

    def choose_trend_file(self):
        profile = {1: "SELFTEST", 2: "REAL_IO", 3: "AN706"}.get(self.identity.get("hardware_profile"), "GEM3")
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path, _ = QFileDialog.getSaveFileName(self, "保存 PC 实时趋势",
                                              f"motor_control_{profile}_trend_{stamp}.csv", "CSV (*.csv)")
        if path:
            path = Path(path)
            self.begin_trend(path if path.suffix else path.with_suffix(".csv"))

    def begin_trend(self, path):
        if not self.identity or self.disconnecting or self.trend_file is not None:
            return
        try:
            self.trend_file = TrendCsv(path)
        except OSError as error:
            self.report(f"无法开始保存趋势：{error}")
            return
        self.trend_status.setText(f"正在保存 {path.name} ｜ 0 条")
        self.refresh_controls()

    def save_trend_sample(self, sample):
        recording = self.trend_file
        if recording is None:
            return
        try:
            recording.append(sample)
        except OSError as error:
            self.stop_trend()
            self.trend_status.setText(f"写入中止 ｜ {recording.path.name}")
            self.report(f"趋势 CSV 写入失败：{error}")
        else:
            self.trend_status.setText(f"正在保存 {recording.path.name} ｜ {recording.count} 条")

    def stop_trend(self):
        recording = self.trend_file
        if recording is None:
            return
        self.trend_file = None
        try:
            recording.close()
            self.trend_status.setText(f"已保存 {recording.path.name} ｜ {recording.count} 条")
        except OSError as error:
            self.trend_status.setText(f"关闭失败 ｜ {recording.path.name}")
            self.report(f"趋势 CSV 关闭失败：{error}")
        self.refresh_controls()
