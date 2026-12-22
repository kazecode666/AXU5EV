"""Windows operator interface for the existing no-power GEM3 candidates."""

from collections import deque
from datetime import datetime
from time import monotonic
from .parameters import CONFIG, matched, describe
from PySide6.QtWidgets import QPlainTextEdit
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtCore import QTimer, QSettings, Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QFrame, QGridLayout, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QMainWindow, QScrollArea, QSpinBox, QStackedWidget, QSplitter, QSizePolicy,
    QVBoxLayout, QWidget, QToolButton, QMenu, QWidgetAction,
)

from scripts.motor_control_client import Action, Mode

from .an706_panel import An706Panel
from .device import Device
from .gains import GainDialog
from .monitor import FeedbackStrip, Watch
from .charts import Charts, DQ, MOTION, ENCODER, PHASES
from .diagnostic_values import fault_summary, pwm_permission
from .diagnostics import Diagnostics
from .panels import Preparation, Records, button, feedback_table, label
from .style import set_alert
from .telemetry import PROFILES, Timeline, TrendCsv
from .worker import Connection
from .tuning import DraftSpin
from .workspace import Columns, Workspace
from .experiments import Capture, Experiments
from .selection import MODES, REFERENCES, REFERENCE_LABELS, Selection, format_values

WAITING_FOR_REPLY = "给定已提交 · 等待回执"
DECISIONS = ("已接受", "请求格式有误", "给定超出允许范围", "请先停机", "操作条件未满足",
             "实机模式禁止此操作", "处理中", "PL 拒绝操作")
REAL_DISABLED = {Action.ARM, Action.START, Action.SETPOINT, Action.ALIGN_START,
                 Action.ALIGN_RESET, Action.DRIVER_RESET}
ACTION_NAMES = {
    Action.REFERENCE: "确认行程零点", Action.PAUSE: "暂停驱动并保留反馈",
    Action.STOP: "STOP 停止", Action.SELECT: "提交模式", Action.CONFIRM: "确认模式",
    Action.CLEAR: "清除故障", Action.ARM: "ARM 内部许可", Action.START: "启动",
    Action.SETPOINT: "更新给定", Action.ALIGN_START: "开始对齐", Action.ALIGN_RESET: "对齐复位",
    Action.PI_RESET: "PI 复位", Action.DRIVER_RESET: "驱动复位", Action.CALIBRATE: "零偏校准",
    Action.FINE_PHASE: "提交角度微调",
    Action.RELAY: "继电器预演", Action.ENABLE: "使能预演",
}
DRIVE_ACTIONS = {
    Action.ARM: "申请运行许可", Action.ARM_MBDL4: "申请运行许可",
    Action.RELAY: "请求继电器吸合", Action.ENABLE: "请求驱动使能",
}
DRIVE_CHECKS = {
    Action.REFERENCE: "确认电机停在已核实的机械行程零点，正负行程余量和独立限位均已检查？",
    Action.ARM: "确认本次试验已审核，已检查三相方向、CH5 标定、编码器、独立急停、行程和限流？",
    Action.RELAY: "确认现场允许输出 RELCON？",
    Action.ENABLE: "确认现场已检查继电器实际吸合及母线状态，允许输出 ENCON？",
    Action.START: "确认给定及电角度正确，允许实际 PWM 输出和电机运动？",
    Action.ALIGN_START: "确认对齐参数及运动范围，允许实际通电对齐？",
    Action.DRIVER_RESET: "确认已停机且故障原因已排除，允许发出 F_Reset 低脉冲？",
}
TREND_WINDOWS = (10, 20, 60)
# Legacy no-power profiles keep their original command ranges.
REF_LIMITS = (("position_mm", "x_soft", 110), ("speed_mm_s", "v_limit", 20),
              ("id_a", "id_limit", .5), ("iq_a", "iq_limit", .3))


def fold_button(title):
    btn = QToolButton()
    btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    btn.setText(title)
    btn.setObjectName("fold")
    btn.setCheckable(True)
    btn.setArrowType(Qt.ArrowType.RightArrow)
    btn.toggled.connect(lambda open_: btn.setArrowType(Qt.ArrowType.DownArrow if open_ else Qt.ArrowType.RightArrow))
    return btn


class Studio(QMainWindow):
    def __init__(self, host="192.168.50.10", port=5002, demo_port=None):
        super().__init__()
        self.setWindowTitle("AXU5EV Motor Control Studio 3")
        self.setWindowIcon(QIcon("studioicons:studio.svg"))
        area = self.screen().availableGeometry()
        self.resize(area.width() - 24, area.height() - 56)
        self.setMinimumSize(990, 570)
        self.demo_port = demo_port
        self.requests = deque(maxlen=240)
        self.events = deque(maxlen=100)
        self.last_fault = ()
        self.status_time = self.sample_time = self.diag_time = None
        self.timer_due = monotonic() + .1
        self.timer_lag = 0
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

        self.drafts = {}
        self.results = {}
        self.sections = []
        self.shortcuts = []
        self.draft_status = "给定草稿 · 未提交"
        self.draft_revision = None
        self.accepted_selection = None
        self.settings = QSettings("AXU5EV", "MotorControlStudio3")
        self.tabs = QStackedWidget()
        self.monitor = FeedbackStrip()
        self.diagnostics = Diagnostics(self.send)
        self.watch = Watch(self.monitor, self.diagnostics, self.settings)
        self.records = Records(self.send, self.report)
        self.params = QPlainTextEdit()
        self.params.setReadOnly(True)
        self.prepare = Preparation()
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(10, 6, 10, 5)
        layout.setSpacing(5)
        layout.addWidget(self.connection_panel(host, port))
        self.columns = self.run_panel()
        self.device = Device(self)
        self.live = self.workspace = Workspace(self, self.columns)
        self.watch.layout().addWidget(button("收藏到实时控制", self.favorite))
        self.watch.layout().addWidget(button("加入实时波形", lambda: self.favorite(plot=True)))
        self.tabs.addWidget(self.live)
        self.tabs.addWidget(self.device)
        self.experiments = Experiments(self)
        self.tabs.addWidget(self.experiments)
        self.library = self.experiments.library
        self.records.start.clicked.disconnect()
        self.records.start.clicked.connect(lambda: self.library.begin("Trace"))
        self.records.download.clicked.disconnect()
        self.records.download.clicked.connect(self.library.download)
        self.back_page = self.live
        self.pages = {}
        for title, widget in (("连接详情", self.connection),
                              ("控制参数", self.params), ("实验准备", self.prepare),
                              ("变量监视", self.watch)):
            self.add_tool(title, widget)
        self.tabs.currentChanged.connect(self.page_changed)
        self.nav[0].setChecked(True)
        self.body = QSplitter()
        self.body.setChildrenCollapsible(False)
        self.tabs.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.tabs.setMinimumWidth(680)
        self.body.addWidget(self.tabs)
        self.body.addWidget(self.pages[self.watch])
        self.body.setStretchFactor(0, 3)
        self.body.setStretchFactor(1, 2)
        self.pages[self.watch].hide()
        layout.addWidget(self.body, 1)
        self.notice = label("等待连接。实验目标由固件报告。", "detail")
        self.notice.setWordWrap(False)
        self.notice.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        layout.addWidget(self.notice)
        layout.addWidget(self.monitor)
        self.setCentralWidget(content)
        self.refresh_controls()
        self.update_shared()
        self.timer = QTimer(self, interval=100)
        self.timer.timeout.connect(self.refresh_feedback)
        self.timer.timeout.connect(self.draw_trend)
        self.timer.start()

    def add_tool(self, title, widget):
        frame = QFrame(objectName="paper")
        inner = QVBoxLayout(frame)
        bar = QHBoxLayout()
        bar.addWidget(label(title, "sectionTitle"))
        bar.addStretch()
        if widget is self.watch:
            bar.addWidget(button("关闭", frame.hide))
        else:
            bar.addWidget(button("返回工作区", lambda: self.tabs.setCurrentWidget(self.back_page)))
        inner.addLayout(bar)
        inner.addWidget(widget, 1)
        self.pages[widget] = frame
        if widget is not self.watch:
            self.tabs.addWidget(frame)

    def favorite(self, *, plot=False):
        row = self.watch.table.currentRow()
        if row < 0 or self.watch.table.isRowHidden(row):
            self.report("请先选择一个变量。")
            return
        key = self.watch.table.item(row, 2).text()
        tuning = self.workspace.tuning
        tuning.favorites.add(key)
        tuning.add(key)
        self.pages[self.watch].hide()
        self.tabs.setCurrentIndex(0)
        if not self.workspace.weights[2]:
            self.workspace.fold(2)
        if plot:
            tuning.plot()

    def open_tool(self, widget):
        if widget is self.records:
            self.pages[self.watch].hide()
            self.tabs.setCurrentIndex(2)
            return
        if widget is self.watch:
            drawer = self.pages[self.watch]
            drawer.setVisible(drawer.isHidden())
            if drawer.isVisible():
                width = min(655, max(305, self.width() - 980))
                self.body.setSizes([self.width()-width, width])
            self.watch.refresh()
        else:
            self.tabs.setCurrentWidget(self.pages[widget])

    def page_changed(self, index):
        if index < 3:
            self.back_page = self.tabs.currentWidget()
        for i, item in enumerate(self.nav):
            item.setChecked(i == index)
        if self.connection.isVisible():
            self.show_log()
        self.read_visible_diagnostics(index)
        self.update_shared()

    def show_log(self):
        import json
        details = dict(identity=self.identity, status=self.control,
                       last_disconnect=self.last_fault, recent_requests=list(self.requests)[-40:])
        self.log.setPlainText("\n".join(reversed(self.events)) + "\n\n" +
                              json.dumps(details, indent=2, ensure_ascii=False))

    def connection_panel(self, host, port):
        panel = QFrame(objectName="connection")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(12, 4, 12, 4)
        layout.setSpacing(3)
        top = QHBoxLayout()
        layout.addLayout(top)
        mark = QLabel()
        mark.setPixmap(self.windowIcon().pixmap(29, 29))
        top.addWidget(mark)
        top.addWidget(QLabel("Motor Control Studio", objectName="title"))
        top.addSpacing(12)
        self.nav = []
        for i, title in enumerate(("实时控制", "设备状态", "实验记录")):
            item = button(title, lambda _, n=i: self.tabs.setCurrentIndex(n), "nav")
            item.setCheckable(True)
            top.addWidget(item)
            self.nav.append(item)
        top.addStretch()
        if self.demo_port:
            top.addWidget(QLabel("离线回环 · 模拟 PL", objectName="demo"))
        self.live_state = label("等待设备连接", "detail")
        self.live_state.setMinimumWidth(177)
        self.live_state.setMaximumWidth(255)
        top.addWidget(self.live_state)
        self.connection_state = QLabel("未连接", objectName="badge")
        top.addWidget(self.connection_state)
        self.connect_button = button("连接", self.connect_target, "primary")
        self.disconnect_button = button("断开", self.disconnect_target)
        top.addWidget(self.connect_button)
        top.addWidget(self.disconnect_button)
        top.addWidget(button("连接设置", lambda: self.open_tool(self.connection)))
        stop = self.action_button(Action.STOP)
        stop.setMinimumSize(120, 38)
        stop.setToolTip("停止并撤销反馈 · 不代表机械静止或断电")
        top.addWidget(stop)
        strip = QHBoxLayout()
        layout.addLayout(strip)
        self.profile_badge = QLabel("设备未知", objectName="badge")
        strip.addWidget(QLabel("轴 01", objectName="sectionTitle"))
        strip.addWidget(self.profile_badge)
        self.global_state = QLabel("模式未知 · 许可未知", objectName="badge")
        strip.addWidget(self.global_state)
        self.indicators = []
        for title, task in (("编码器", 1), ("继电器请求", 2), ("驱动使能", 2), ("PWM许可", 2), ("驱动保护", 2)):
            item = button(title + "  未知", lambda _, t=task: self.go_task(t), "link")
            strip.addWidget(item)
            self.indicators.append((item, title))
        strip.addStretch()
        strip.addWidget(button("变量监视", lambda: self.open_tool(self.watch), "link"))


        self.connection = QWidget()
        inner = QVBoxLayout(self.connection)
        bar = QHBoxLayout()
        self.host = QLineEdit(host)
        self.host.setMaxLength(253)
        self.host.setAccessibleName("IP 地址")
        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        self.port.setValue(port)
        self.port.setAccessibleName("TCP 端口")
        if not self.demo_port and host == "192.168.50.10":
            self.host.setText(self.settings.value("lastHost", host))
            self.port.setValue(int(self.settings.value("lastPort", port)))
        for widget in (QLabel("IP"), self.host, QLabel("端口"), self.port):
            bar.addWidget(widget)
        inner.addLayout(bar)
        self.identity_line = label("等待读取候选身份", "sectionTitle")
        inner.addWidget(self.identity_line)
        self.checklist = label("", "warning")
        inner.addWidget(self.checklist)
        tools = QHBoxLayout()
        tools.addWidget(button("实验准备", lambda: self.open_tool(self.prepare)))
        tools.addWidget(button("控制参数", lambda: self.open_tool(self.params)))
        tools.addStretch()
        tools.addWidget(button("刷新本次事件与通信明细", self.show_log))
        inner.addLayout(tools)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        inner.addWidget(self.log)
        return panel

    def go_task(self, index):
        self.device.select(index)
        self.tabs.setCurrentWidget(self.device)

    def show_wave(self, task):
        self.charts.set_preset((PHASES, ENCODER, (5, 6), MOTION, DQ)[task])
        self.tabs.setCurrentWidget(self.live)

    def fresh_status(self):
        if not self.identity or self.disconnecting or not self.status_time or monotonic() - self.status_time >= 2:
            return {}
        return self.control

    def update_shared(self):
        sample = self.latest if self.monitor.received else {}
        bits = self.fresh_status().get("drive_status")
        feedback = sample.get("qep_buffer_requested")
        fault = sample.get("fault")
        states = ["未知"] * 5
        if feedback is not None:
            states[0] = ("有效" if sample.get("qep_feedback_qualified") else "等待") if feedback else "未开启"
        if bits is not None:
            states[2] = "逻辑开" if bits & 2 else "逻辑关"
        d = self.diagnostics
        if (d.snapshot and not d.historical and d.received and monotonic()-d.received < 5
                and not d.freeze.isChecked() and self.fresh_status()):
            snap = d.snapshot
            if snap["status"] & 64:
                states[1] = "是*" if snap["rt_drive_flags"] & 16 else "否*"
            permission = pwm_permission(snap.get("pwm_use_permission"), snap.get("pwm_period", 0))
            if permission != "未知":
                states[3] = permission.split("（")[0] + "*"
        for i in (1, 3):
            self.indicators[i][0].setToolTip("* 诊断快照，非实测 · " + d.stamp.text())
        if fault is not None:
            states[4] = ("禁止" if fault & 4 else "未禁止" if fault & 8 else "不可判定") if self.is_an706() else ("故障" if fault else "正常")
        for (item, title), state in zip(self.indicators, states):
            item.setText(title + "  " + state)
        self.watch.refresh()
        self.update_run()
        self.experiments.refresh()
        self.workspace.refresh()
        if self.device.isVisible():
            self.device.refresh()

    def run_panel(self):
        page = Columns()
        page.setChildrenCollapsible(False)
        left = QWidget()
        controls = QGridLayout(left)
        controls.setContentsMargins(0, 0, 2, 0)
        controls.setSpacing(6)
        commands = QFrame(objectName="paper")
        command_layout = QVBoxLayout(commands)
        command_layout.setSpacing(4)
        title = QHBoxLayout()
        self.show_mode = fold_button("实验控制")
        self.show_mode.setChecked(True)
        self.sections.append(self.show_mode)
        title.addWidget(self.show_mode)
        title.addStretch()
        self.actual = QLabel("未连接", objectName="badge")
        title.addWidget(self.actual)
        command_layout.addLayout(title)
        self.link = button("核对地址与端口  ›", lambda: self.open_tool(self.connection), "link")
        command_layout.addWidget(self.link)
        self.applied = label("", "diagValue")
        command_layout.addWidget(self.applied)
        mode_box = QWidget()
        mode_layout = QVBoxLayout(mode_box)
        mode_layout.setContentsMargins(0, 0, 0, 0)
        mode_layout.setSpacing(4)
        self.show_mode.toggled.connect(mode_box.setVisible)
        command_layout.addWidget(mode_box)
        self.mode = QComboBox()
        self.mode.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.mode.setAccessibleName("拟选择模式")
        for mode, text in MODES.items():
            self.mode.addItem("拟用  /  " + text.split(" · ")[-1], mode)
        self.mode.setToolTip("拟选模式 · 修改草稿不会提交")
        mode_layout.addWidget(self.mode)
        self.form = QFormLayout()
        for field, _, limit in REF_LIMITS:
            spin = DraftSpin()
            spin.setAlignment(Qt.AlignmentFlag.AlignRight)
            spin.setAccessibleName(REFERENCE_LABELS[field])
            spin.setDecimals(5)
            spin.setRange(-limit, limit)
            spin.setSingleStep(.01 if limit < 1 else 1)
            self.refs[field] = spin
            self.form.addRow(REFERENCE_LABELS[field], spin)
        mode_layout.addLayout(self.form)
        for action in (Action.CLEAR, Action.ALIGN_START, Action.REFERENCE, Action.RELAY, Action.ENABLE,
                       Action.ALIGN_RESET, Action.PI_RESET, Action.DRIVER_RESET, Action.FINE_PHASE):
            self.action_button(action)
        mode_layout.addLayout(self.action_grid((Action.SELECT, Action.CONFIRM)))
        self.stage = label()
        command_layout.addWidget(self.stage)
        self.sent_values = label("", "detail")
        self.sent_values.setParent(commands)
        self.sent_values.hide()
        self.legacy_commands = commands

        conditions = QFrame(objectName="paper")
        checks = QVBoxLayout(conditions)
        checks.setSpacing(3)
        heading = QHBoxLayout()
        expand = fold_button("条件详情")
        heading.addWidget(expand)
        self.sections.append(expand)
        heading.addStretch()
        details = fold_button("给定详情")
        heading.addWidget(details)
        checks.addLayout(heading)
        self.sections.append(details)
        self.conditions = []
        for i in range(4):
            item = button("", lambda _, n=i: self.go_task(n), "check")
            self.conditions.append(item)
            checks.addWidget(item)
            item.hide()
            expand.toggled.connect(item.setVisible)
        self.reason = label("", "warning")
        checks.addWidget(self.reason)
        act_grid = QGridLayout()
        checks.addLayout(act_grid)
        for n, action in enumerate((Action.ARM, Action.START, Action.SETPOINT, Action.PAUSE)):
            item = self.action_button(action)
            if action != Action.PAUSE:
                item.setObjectName("primary")
            if n < 2:
                act_grid.addWidget(item, 0, n)
            else:
                act_grid.addWidget(item, n-1, 0, 1, 2)

        self.legacy_state = QFrame(objectName="paper")
        state_layout = QVBoxLayout(self.legacy_state)
        self.running = label("等待控制状态")
        self.frame_receipt = label("等待读取控制状态")
        self.requested = label("尚未提交请求")
        self.receipt = label("等待控制器响应", "response")
        self.drive_line = label("", "detail")
        for widget in (self.sent_values, self.requested, self.receipt, self.running, self.frame_receipt):
            state_layout.addWidget(widget)
        self.legacy_state.hide()
        details.toggled.connect(self.legacy_state.setVisible)

        setup = QGroupBox("双通道校准")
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
        self.cal_read = button("读取 ADC 数据", lambda: self.diagnostics.request_once())
        cal_tools = QHBoxLayout()
        cal_tools.addWidget(self.cal_read)
        cal_tools.addWidget(self.gain_preview_button)
        setup_layout.addLayout(cal_tools)
        self.cal_snapshot = label(feedback_table("等待手动读取"))
        setup_layout.addWidget(self.cal_snapshot)
        setup_layout.addWidget(self.action_button(Action.CALIBRATE))
        self.fine = QDoubleSpinBox()
        self.fine.setDecimals(6)
        self.fine.setRange(-3.141592, 3.141592)
        self.fine.setSingleStep(.01)
        self.fine.setSuffix(" rad")
        self.legacy_setup = setup
        self.an706_panel = An706Panel(self.send)
        prep = QFrame(objectName="paper")
        prepare = QVBoxLayout(prep)
        prepare.setSpacing(3)
        self.prep_summary = fold_button("实验准备")
        self.prep_summary.setChecked(True)
        self.sections.append(self.prep_summary)
        prepare.addWidget(self.prep_summary)
        block = QWidget()
        quick = QGridLayout(block)
        quick.setContentsMargins(0, 0, 0, 0)
        quick.setSpacing(3)
        self.quick_prep = {}
        for n, (name, original) in enumerate((
                ("开启编码器反馈", self.an706_panel.qep), ("应用采样参数", self.an706_panel.apply),
                ("三相零点校准", self.an706_panel.zero), ("确认行程零点", self.actions[Action.REFERENCE]))):
            proxy = button(name, original.click)
            self.shortcuts.append((proxy, original))
            self.quick_prep[name] = proxy
            quick.addWidget(proxy, n//2, n%2)
        self.prep_result = label()
        quick.addWidget(self.prep_result, 2, 0, 1, 2)
        prepare.addWidget(block)
        self.prep_summary.toggled.connect(block.setVisible)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(left)
        scroll.setMinimumWidth(274)
        scroll.setMaximumWidth(900)
        def set_wide(wide):
            if scroll.property("wide") == wide:
                return
            scroll.setProperty("wide", wide)
            for n, box in enumerate((commands, conditions, prep, self.legacy_state)):
                row, col = (n//2, n%2) if wide else (n, 0)
                controls.addWidget(box, row, col, Qt.AlignmentFlag.AlignTop)
            controls.setColumnStretch(0, 1)
            controls.setColumnStretch(1, int(wide))
            controls.setRowStretch(4, 1)
        def set_compact(compact):
            if scroll.property("compact") == compact:
                return
            scroll.setProperty("compact", compact)
            for group in (command_layout, checks, prepare):
                y = 4 if compact else 9
                group.setContentsMargins(8, y, 8, y)
                group.setSpacing(2 if compact else 4)
            controls.setSpacing(3 if compact else 6)
            self.form.setVerticalSpacing(2 if compact else 5)
            left.setStyleSheet("""
                QPushButton, QDoubleSpinBox, QComboBox {padding-top:2px; padding-bottom:2px;}
                QLabel#warning, QLabel#badge {padding:2px;}
            """ if compact else "")
        scroll.set_compact = set_compact
        scroll.set_wide = set_wide
        set_wide(False)
        page.addWidget(scroll)
        trend = QWidget()
        trend_layout = QVBoxLayout(trend)
        trend_layout.setContentsMargins(4, 0, 0, 0)
        trend_bar = QHBoxLayout()
        self.sample_line = label("实时趋势 · 约 10 Hz")
        self.sample_line.setWordWrap(False)
        self.trend_window = QComboBox()
        self.trend_window.setAccessibleName("实时趋势时间窗")
        for seconds in TREND_WINDOWS:
            self.trend_window.addItem(f"{seconds} 秒", seconds)
        self.trend_window.setCurrentIndex(self.trend_window.findData(20))
        self.pause_draw = QCheckBox("暂停绘图")
        self.pause_draw.toggled.connect(self.resume_drawing)
        self.charts = Charts()
        self.trend_window.currentIndexChanged.connect(self.change_trend_window)
        self.charts.hint = self.empty_reason
        self.charts.update_hints()
        self.charts.locked.connect(lambda: self.pause_draw.setChecked(True))
        self.channel_menu = self.charts.channel_button()
        trend_bar.addWidget(self.channel_menu)
        self.plot_config = QToolButton()
        self.plot_config.setText("布局")
        self.plot_config.setToolTip("子图顺序、高度与颜色")
        self.plot_config.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        trend_bar.addWidget(self.plot_config)
        trend_bar.addStretch()
        trend_bar.addWidget(self.trend_window)
        trend_bar.addWidget(self.charts.mode_button)
        trend_bar.addWidget(self.pause_draw)
        self.fit = restore = button("自动缩放", self.return_live)
        restore.setIcon(QIcon("studioicons:fit.svg"))
        restore.setToolTip("继续绘图，跟随当前时间窗并自动调整纵轴")
        trend_bar.addWidget(restore)
        self.record_button = QToolButton()
        self.record_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.record_button.setText("记录")
        self.record_button.setToolTip("长时趋势、控制器高速记录与实验目录")
        menu = QMenu(self.record_button)
        self.record_button.setMenu(menu)
        sub = QWidget()
        options = QVBoxLayout(sub)
        options.setSpacing(7)
        self.start_trend_button = button("长时趋势（PC）", self.choose_trend_file, "primary")
        self.start_trend_button.clicked.connect(menu.close)
        self.trend_flat_adc = QCheckBox("展开 ADC 列")
        self.trend_flat_adc.setToolTip("追加 CH1–5 原码与名义输入电压列")
        options.addWidget(QLabel("保存到实验分类", objectName="sectionTitle"))
        self.record_group = QComboBox()
        self.record_group.activated.connect(lambda n: self.library.category.setCurrentIndex(n))
        options.addWidget(self.record_group)
        self.record_name = QLineEdit(placeholderText="实验名称 · 可留空")
        self.record_name.setMaxLength(50)
        self.record_name.textEdited.connect(lambda name: self.library.name.setText(name))
        options.addWidget(self.record_name)
        options.addWidget(self.trend_flat_adc)
        options.addWidget(self.start_trend_button)
        self.trace_buttons = {}
        for text, source in (("开始 Trace", self.records.start), ("结束", self.records.freeze),
                             ("读取", self.records.refresh), ("下载", self.records.download)):
            item = button({"开始 Trace": "高速记录（控制器 Trace）", "读取": "读取 Trace 状态",
                           "下载": "下载 Trace", "结束": "结束 Trace"}[text], source.click)
            self.shortcuts.append((item, source))
            self.trace_buttons[text] = item
            if text != "结束":
                options.addWidget(item)
                item.clicked.connect(menu.close)
        config = button("管理分类与目录…", lambda: self.open_tool(self.records), "link")
        config.clicked.connect(menu.close)
        options.addWidget(config)
        block = QWidgetAction(menu)
        block.setDefaultWidget(sub)
        menu.addAction(block)
        menu.aboutToShow.connect(self.record_options)
        trend_bar.addWidget(self.record_button)
        self.full_plot = button("最大化", lambda: self.workspace.maximize())
        self.full_plot.setToolTip("最大化波形 / 还原三栏")
        trend_bar.addWidget(self.full_plot)
        trend_layout.addLayout(trend_bar)
        recording_bar = QHBoxLayout()
        self.stop_trend_button = button("结束趋势", self.stop_trend)
        self.trend_status = label("", "diagValue")
        self.trace_state = label("", "diagValue")
        for item in (self.trend_status, self.trace_state):
            item.setWordWrap(False)
            item.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            item.hide()
        recording_bar.addWidget(self.trend_status, 1)
        recording_bar.addWidget(self.stop_trend_button)
        recording_bar.addWidget(self.trace_state, 1)
        recording_bar.addWidget(self.trace_buttons["结束"])
        self.download_now = button("下载", self.records.download.click)
        self.shortcuts.append((self.download_now, self.records.download))
        recording_bar.addWidget(self.download_now)
        self.sample_line.setParent(trend)
        self.sample_line.hide()
        trend_layout.addLayout(recording_bar)
        trend_layout.addWidget(self.charts, 1)
        trend.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        trend.setMinimumWidth(450)
        page.addWidget(trend)
        page.setStretchFactor(1, 1)
        for spin in self.refs.values():
            spin.valueChanged.connect(self.edit_draft)
        self.mode.currentIndexChanged.connect(self.edit_draft)
        self.mode.currentIndexChanged.connect(self.refresh_controls)
        return page

    def actions_enabled(self):
        return bool(self.fresh_status() and not self.identity.get("read_only") and (
            not self.is_an706() or self.identity.get("mbdl4_control") or self.identity.get("t11_preview")))

    def edit_draft(self):
        self.draft_revision = None
        self.draft_status = "给定草稿 · 未提交"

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
        if self.connection.isVisible():
            self.log.appendPlainText(f"{datetime.now():%H:%M:%S}  {message}")
        self.notice.setToolTip(message)
        self.events.append(f"{datetime.now():%H:%M:%S}  {message}")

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
        self.status_time = self.sample_time = self.diag_time = None
        self.control, self.latest = {}, {}
        self.timeline = Timeline(window=max(TREND_WINDOWS))
        self.pause_draw.setChecked(False)
        self.charts.follow = True
        self.charts.show_rows((), self.trend_window.currentData())
        self.requested.setText("尚未提交请求")
        self.receipt.setText("等待控制器响应")
        set_alert(self.receipt, False)
        self.monitor.reset_session()
        self.connection_state.setText("连接中")
        self.profile_badge.setText("等待设备")
        if not self.demo_port:
            self.settings.setValue("lastHost", host)
            self.settings.setValue("lastPort", self.port.value())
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
        reason = "主动断开" if self.disconnecting else self.notice.text()
        if not self.disconnecting:
            self.last_fault = tuple(self.requests)[-20:]
        self.disconnecting = False
        if self.is_an706():
            self.drafts[self.identity["application_id"]] = [
                (use.isChecked(), bias.text(), gain.text()) for use, bias, gain in self.an706_panel.columns]
        self.experiments.log("断开连接 · " + reason)
        if self.experiments.pc and hasattr(self.experiments.pc, "record"):
            self.experiments.pc.record["interrupted"] = True
        if self.experiments.trace and self.experiments.trace.duration is None:
            self.library.checkpoint(self.experiments.trace, "连接中断 · 采集状态未知")
        self.library.checkpoint(self.library.pending_trace, "连接中断 · 未确认")
        self.library.pending_trace = None
        self.experiments.trace = None
        self.experiments.trace_pending = False
        self.an706_panel.reset("连接已断开，待处理结果无法确认。")
        self.device.origin = self.device.mark = None
        self.sent_values.hide()
        self.results.clear()
        self.accepted_selection = None
        self.edit_draft()
        self.identity, self.control, self.latest = {}, {}, {}
        self.stop_trend()
        self.timeline.interrupt()
        self.charts.update_hints()
        self.redraw = True
        self.monitor.reset_session()
        timeout = any(word in reason.lower() for word in ("超时", "timed out", "timeout"))
        self.connection_state.setText("连接超时" if timeout else "已断开")
        self.profile_badge.setText("波形为历史" if self.timeline.rows else "设备未知")
        self.workspace.tuning.rebuild()
        self.live_state.setText("输出未知 · 无法确认停止，请检查独立急停")
        set_alert(self.live_state, True)
        self.cal_snapshot.setText(feedback_table("会话已断开 · 请重新读取 ADC 数据"))
        self.gain_status.setText("增益暂存待确认 · 固件无已应用增益回读")
        if self.diagnostics.pending:
            self.diagnostics.complete("通信断开")
        self.diagnostics.clear_session()
        self.profile_badge.setProperty("online", False)
        self.profile_badge.style().unpolish(self.profile_badge)
        self.profile_badge.style().polish(self.profile_badge)
        if "数据失效" not in self.identity_line.text():
            self.identity_line.setText("候选身份待重新读取")
        self.identity_line.setToolTip("")
        for key in ("position_mm", "speed_mm_s"):
            self.monitor.values[key].setToolTip("")
        self.sample_line.setText("实时趋势 · 会话已中断")
        self.frame_receipt.setText("帧回读已中断")
        self.running.setText("控制状态待重新读取")
        self.receipt.setText("待重新连接")
        self.receipt.setToolTip("")
        self.requested.setText("暂无请求")
        self.drive_line.clear()
        self.records.set_connected(False)
        self.update_shared()
        if self.diagnostics.failure:
            self.diagnostics.refresh_age()
        self.report("输出未知 · 无法确认停止 · " + reason)
        self.refresh_controls()
        if self.closing:
            self.close()

    def closeEvent(self, event):
        if self.worker is not None:
            self.closing = True
            self.disconnect_target()
            event.ignore()
        else:
            self.closing = True
            self.stop_trend()
            if self.library.jobs.pending:
                QTimer.singleShot(80, self.close)
                event.ignore()
                return
            self.timer.stop()
            if self.workspace.ready:
                self.workspace.persist()
            super().closeEvent(event)

    def refresh_controls(self):
        connected = bool(self.identity) and not self.disconnecting
        ready = connected and bool(self.fresh_status())
        self.status_fresh = ready
        profile = self.identity.get("hardware_profile")
        preview = self.identity.get("application_id") == 0x41585208 and self.identity.get("t11_preview") is True
        drive = self.identity.get("mbdl4_control") is True
        real = profile in (2, 3) and not (preview or drive)
        confirmed = drive and connected and matched(self.identity)
        if self.params.property("confirmed") != confirmed:
            self.params.setProperty("confirmed", confirmed)
            self.params.setPlainText(describe(confirmed))
        self.mode.view().setRowHidden(self.mode.findData(Mode.CURRENT), drive)
        if drive and self.mode.currentData() == Mode.CURRENT:
            self.mode.setCurrentIndex(self.mode.findData(Mode.SPEED))
            return
        for field, key, legacy in REF_LIMITS:
            limit = CONFIG["values"][key] if drive else legacy
            self.refs[field].setRange(-limit, limit)
        self.drive_line.setVisible(drive and self.device.raw_logic.isChecked())
        for action in (Action.REFERENCE, Action.PAUSE):
            self.actions[action].setVisible(drive)
        for action in (Action.ARM, Action.RELAY, Action.ENABLE):
            self.actions[action].setText((DRIVE_ACTIONS if drive else ACTION_NAMES)[action])
        self.an706_panel.setVisible(connected and profile == 3)
        self.quick_prep["确认行程零点"].setVisible(drive)
        self.quick_prep["开启编码器反馈"].setVisible(self.an706_panel.unified)
        self.an706_panel.setEnabled(ready)
        self.legacy_setup.setVisible(profile in (1, 2))
        self.legacy_calibration.setVisible(profile == 2)
        self.an706_panel.qep.setVisible(profile == 3)
        self.an706_panel.writable = ready and profile == 3 and not self.identity.get("read_only")
        self.an706_panel.update_controls()
        self.link.setVisible(not connected)
        self.start_trend_button.setVisible(self.trend_file is None)
        self.stop_trend_button.setVisible(self.trend_file is not None)
        self.connect_button.setVisible(self.worker is None)
        self.disconnect_button.setVisible(self.worker is not None)
        self.connect_button.setEnabled(self.worker is None)
        if self.disconnecting:
            self.connection_state.setText("断开中")
        self.disconnect_button.setEnabled(self.worker is not None and not self.disconnecting)
        self.host.setEnabled(self.worker is None)
        self.port.setEnabled(self.worker is None)
        self.diagnostics.read.setEnabled(connected)
        self.cal_read.setEnabled(connected)
        self.start_trend_button.setEnabled(connected and self.trend_file is None)
        self.trend_flat_adc.setVisible(profile == 3)
        self.trend_flat_adc.setEnabled(self.trend_file is None)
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
        self.actions[Action.CALIBRATE].setVisible(profile in (1, 2))
        self.checklist.setText(
            "J15  采样板与接地  →  主板     |     J16  共享缓冲  →  控制输出 / 编码器输入\n"
            "分别核对接口板安装、驱动器端控制线、控制电源、动力隔离与独立停机条件。"
            "连接后核对候选、构建与参数，软件无法确认实物状态。\n" +
            ("REAL R03 校准要求 J16 空置、实际零流及实测增益。" if profile == 2 else
             "AN706 · 核对 J15 采样与 J16 控制线隔离。反馈与控制输出共用缓冲。" if profile == 3 else
             "按实验准备中匹配的工程资料核对接线。"))
        self.actions[Action.SELECT].setEnabled(ready and draft != Mode.IDLE)
        selected = bool(self.control.get("selected_revision"))
        for action in (Action.CONFIRM, Action.FINE_PHASE):
            self.actions[action].setEnabled(ready and selected)
        if drive:
            self.actions[Action.CONFIRM].setEnabled(ready and selected and draft == board_mode and not self.control.get("armed"))
            self.actions[Action.SELECT].setEnabled(ready and draft != Mode.IDLE and not self.control.get("armed"))
        self.actions[Action.START].setEnabled(ready and not real and selected and board_mode != Mode.ALIGNMENT)
        self.actions[Action.ALIGN_START].setEnabled(ready and not real and selected and board_mode == Mode.ALIGNMENT)
        self.actions[Action.SETPOINT].setEnabled(ready and not real and selected and board_mode == draft
                                                 and draft in (Mode.POSITION, Mode.CURRENT, Mode.SPEED))
        for widget in (self.gain_a, self.gain_b, self.gain_button):
            widget.setEnabled(ready and profile == 2)
        for action in (Action.RELAY, Action.ENABLE):
            self.actions[action].setVisible(preview or drive)
            self.actions[action].setEnabled(ready and preview and self.control.get("armed", False))
        if profile == 3:
            self.actions[Action.CALIBRATE].setEnabled(False)
            self.actions[Action.DRIVER_RESET].setEnabled(False)
        for widget in (self.fine, self.actions[Action.FINE_PHASE], self.actions[Action.DRIVER_RESET]):
            widget.setVisible(connected and not drive and not real)
        self.fine.setEnabled(not drive)
        if drive:
            self.fine.setValue(0)
            self.actions[Action.FINE_PHASE].setEnabled(False)
            self.actions[Action.FINE_PHASE].setToolTip("首轮实机控制仅使用自动对齐角，微调固定为零")
            bits = self.control.get("drive_status")
            armed = self.control.get("armed", False)
            stage = bits & 127 if isinstance(bits, int) else -1
            setpoint = self.actions[Action.SETPOINT]
            setpoint.setEnabled(setpoint.isEnabled() and armed and stage == 63)
            flags = self.control.get("position_flags", 0)
            self.actions[Action.REFERENCE].setEnabled(ready and not armed and flags == 0)
            self.actions[Action.PAUSE].setEnabled(ready and armed and stage == 63 and flags == 3)
            self.actions[Action.DRIVER_RESET].setToolTip("驱动复位脉宽待确认，暂不可用")
            self.actions[Action.ARM].setEnabled(ready and CONFIG["values"]["trip_ready"] and not armed and stage == 32
                                               and flags == (1 if board_mode == Mode.ALIGNMENT else 3)
                                               and self.control.get("clear_confirmed", False)
                                               and self.control.get("selection_confirmed", False))
            for action, expected in ((Action.RELAY, 48), (Action.ENABLE, 49),
                                     (Action.START, 51), (Action.ALIGN_START, 51)):
                enabled = ready and armed and stage == expected
                if expected == 51:
                    enabled = enabled and self.actions[action].isEnabled()
                self.actions[action].setEnabled(enabled)
            self.drive_line.setText("等待读取 PL 输出" if stage < 0 else
                f"行程零点{'已确认' if flags & 1 else '待确认'} · 对齐{'完成' if flags == 3 else '未完成'}\n"
                f"PL 输出 · RELCON {bits & 1} · ENCON {(bits >> 1) & 1} · PWM_EN {(bits >> 3) & 1}\n"
                f"零偏{'完成' if bits & 32 else '待校准'} · F_Reset {'低' if bits & 64 else '高'} · "
                f"复位回执位 {bits >> 7} · 不代表触点已吸合")
            if not CONFIG["values"]["trip_ready"]:
                self.drive_line.setText("实测电流、速度保护未配置，禁止启动\n" + self.drive_line.text())
        readonly = bool(self.identity.get("read_only"))
        for widget in (self.mode, *self.refs.values()):
            widget.setEnabled(not readonly)
        if readonly:
            self.an706_panel.setEnabled(False)
            self.records.set_connected(False)
        if (profile == 3 and real) or readonly:
            for action, button_widget in self.actions.items():
                button_widget.setEnabled(action == Action.STOP and connected)

        self.update_run()

    def record_options(self):
        self.record_group.clear()
        self.record_group.addItems(self.library.categories)
        self.record_group.setCurrentIndex(self.library.category.currentIndex())
        self.record_group.setToolTip(str(self.library.root))
        self.record_name.setText(self.library.name.text())
        self.trace_buttons["下载"].setVisible(self.records.download.isEnabled())

    def empty_reason(self, index):
        if not self.identity:
            return "尚未连接   ·   请在顶栏连接设备"
        if index in (2, 3, 9, 10) and self.is_an706():
            if self.latest.get("qep_buffer_requested") is False:
                return "反馈未开启   ·   查看编码器反馈"
            return "等待有效反馈"
        if index in (0, 11) and self.is_an706() and not self.latest.get("current_valid"):
            return "电流待校准   ·   查看采样与校准"
        return "等待有效采样"

    def return_live(self):
        self.pause_draw.setChecked(False)
        self.charts.restore()

    def update_run(self):
        drive = self.identity.get("mbdl4_control")
        readonly = self.identity.get("read_only")
        state = self.fresh_status()
        sample = self.latest if self.monitor.received is not None else {}
        bits, flags = state.get("drive_status"), state.get("position_flags")
        running = state.get("armed") and (not drive or bits is not None and bits & 127 == 63)
        actual = sample.get("mode") if sample.get("groups", 0) & 1 else None
        actual_name = "空闲" if actual == Mode.IDLE else MODES.get(actual, "模式未知").split(" · ")[-1]
        self.actual.setText("当前  " + actual_name if self.identity else "未连接")
        self.actual.setToolTip("最新有效帧中的运行模式")
        permission = "未知" if not state else "已授予" if state["armed"] else "未授予"
        self.global_state.setText(f"{actual_name} · 许可{permission}")
        mode = self.mode.currentData()
        target = state.get("selected_mode")
        confirmed = state.get("selection_confirmed")
        selected = state.get("selected_revision")
        progress = "未提交"
        if selected:
            progress = "已确认" if confirmed else "待确认"
            dispatched = state.get("dispatched_revision")
            if dispatched and confirmed:
                progress = ("已生效" if dispatched == sample.get("command_revision") and actual == target
                            and sample.get("reference_permitted") else "等待回读")
        self.stage.setText(f"设备选择  {MODES.get(target, '未知').split(' · ')[-1]} · {progress}")
        chosen = self.confirmed_selection()
        if chosen and chosen.values and progress == "已确认":
            self.stage.setText("已确认  " + format_values(chosen.values))
        if "未提交" in self.draft_status and mode in (Mode.SPEED, Mode.POSITION, Mode.CURRENT):
            self.stage.setText(self.stage.text() + "   /   草稿未提交")
        self.stage.setVisible(bool(self.identity) and not readonly)
        if not state:
            self.sent_values.hide()
        self.mode.setVisible(bool(self.identity) and not readonly)
        for field, widget in self.refs.items():
            self.form.setRowVisible(widget, bool(self.identity) and not readonly and field in REFERENCES[mode])
        key = {Mode.SPEED: "speed_ref_mm_s", Mode.POSITION: "position_ref_mm", Mode.CURRENT: "iq_ref_a"}.get(actual)
        value = self.monitor.values[key].text() if key and sample.get("reference_permitted") else "—"
        unit = {Mode.SPEED: "mm/s", Mode.POSITION: "mm", Mode.CURRENT: "A"}.get(actual, "")
        self.applied.setText(f"设备参考    {value} {unit}" if value != "—" else "设备参考    —   未知")
        self.applied.setVisible(bool(self.identity) and self.workspace.height() >= 490)
        writable = bool(self.identity) and not readonly and (not self.is_an706() or drive or self.identity.get("t11_preview"))
        for action in (Action.SELECT, Action.CONFIRM):
            self.actions[action].setVisible(bool(writable and not (drive and running)))
        for action in (Action.ARM, Action.START, Action.SETPOINT, Action.PAUSE):
            item = self.actions[action]
            item.setVisible(bool(writable and (item.isEnabled() or
                                 drive and action in (Action.ARM, Action.START) and not running or
                                 drive and running and action in (Action.SETPOINT, Action.PAUSE))))
        required = bool(drive) and mode in (Mode.SPEED, Mode.POSITION, Mode.ALIGNMENT)
        calibrated = bits is not None and bits & 32
        enc = sample.get("qep_feedback_qualified")
        trip = drive and not CONFIG["values"]["trip_ready"]
        alarm = sample.get("fault")
        protection = ("阈值未配置" if trip else "未知" if alarm is None else
                      "聚合禁止" if alarm & 4 else "不可判定" if not alarm & 8 else "未禁止")
        alignment = ("未知" if flags is None else "待确认零点" if not flags & 1 else
                     "待对齐" if mode in (Mode.POSITION, Mode.SPEED) and flags != 3 else "已满足")
        checks = (("电流校准", "未知" if bits is None else "已完成" if calibrated else "待校准"),
                  ("编码器反馈", "有效" if enc else "等待反馈" if sample.get("qep_buffer_requested") else "未开启" if sample else "未知"),
                  ("保护条件", protection), ("行程与对齐", alignment))
        for item, (title, text) in zip(self.conditions, checks):
            if not self.identity:
                text = "未连接"
            elif readonly or not drive:
                text = "不适用"
            item.setText(f"{title}        {text}    ›")
        if not self.identity:
            reason = "先连接并核对设备身份。"
        elif self.an706_panel.operation and self.an706_panel.operation.verb == "stop":
            reason = self.an706_panel.summary.text()
        elif readonly:
            reason = "只读配置 · 可查看反馈和请求 STOP。"
        elif not writable:
            reason = "此工程仅用于反馈测试，外部输出禁止。"
        elif not state:
            reason = "等待控制器最新状态。"
        elif running:
            reason = "正在运行 · 修改后请更新给定。"
        elif trip:
            reason = "实测电流、速度保护未配置，禁止启动。"
        elif not selected or target != mode:
            reason = "请选择并提交拟用模式。"
        elif not confirmed:
            reason = "请核对设备选择与给定，再确认模式。"
        elif required and not calibrated:
            reason = "请核对电流零点校准。"
        elif required and not enc:
            reason = "请核对编码器反馈。"
        elif required and alignment != "已满足":
            reason = "行程与对齐 · " + alignment
        elif self.actions[Action.ARM].isEnabled():
            reason = "可申请运行许可。启动须另行确认。"
        elif self.actions[Action.RELAY].isEnabled() or self.actions[Action.ENABLE].isEnabled():
            reason = "请核对驱动与保护后使用上方独立操作。"
        elif self.actions[Action.ALIGN_START].isEnabled():
            reason = "请核对行程与对齐，独立确认开始对齐。"
        elif self.actions[Action.START].isEnabled():
            reason = "请核对给定和现场条件，再独立启动。"
        else:
            reason = "请检查驱动保护、清故障回执和运行许可。"
        self.reason.setText(reason)
        self.prep_summary.parentWidget().setVisible(self.is_an706() and not readonly)
        adc_status = ("待采样" if not sample else "已校准" if calibrated else
                      "已启用" if sample.get("active_enable", 0) & 7 == 7 else "待配置")
        enc_status = "未知" if not sample else "有效" if enc else "等待" if sample.get("qep_buffer_requested") else "未开启"
        self.prep_summary.setText(f"三相{adc_status}  |  编码器{enc_status}")
        self.prep_result.setText(self.an706_panel.summary.text())
        if not readonly and drive and not running and self.identity:
            self.actions[Action.START].setToolTip(reason)
            self.actions[Action.ARM].setToolTip(reason)
        if self.workspace.height() < 490 and confirmed:
            self.sent_values.hide()
        self.prep_result.setToolTip(self.an706_panel.active.text())
        if (self.draft_revision and progress == "已生效" and
                state.get("dispatched_revision") == self.draft_revision):
            self.draft_status = f"给定 #{self.draft_revision} · 已生效"
        elif "已生效" in self.draft_status:
            self.draft_status = f"给定 #{self.draft_revision} · 当前生效未知"
        angle = "对齐未知" if flags is None else "已对齐" if flags & 2 else "未对齐"
        if getattr(self.charts, "alignment", None) != angle:
            self.charts.alignment = angle
            self.charts.update_titles()

    def is_an706(self):
        return self.identity.get("hardware_profile") == 3

    def read_visible_diagnostics(self, _index):
        pinned = any(key.startswith("diag.") for key in self.monitor.keys)
        # Relay request and PWM permission in the global strip come from a
        # diagnostic snapshot, independently of drive_status output bits.
        visible = (self.diagnostics.isVisible() or self.device.side.isVisible() or self.watch.isVisible()
                   or self.identity.get("mbdl4_control") and self.isVisible())
        self.diagnostics.poll((visible and not self.isMinimized()) or pinned)

    def send(self, kind, *args):
        if self.worker is not None and self.identity and not self.disconnecting:
            if kind == "command":
                action, mode, revision, values, *_ = args
                detail = " · " + format_values(values) if values else ""
                self.experiments.log(f"本机提交 · {self.action_name(action)} · {MODES.get(mode)} · 请求所用版本 #{revision}{detail}")
            elif kind == "an706-operation":
                self.experiments.log(f"本机提交 · {args[1]} #{args[0]} {args[2:]}")
            elif kind == "request" and args[0] == "calibration-gains":
                self.experiments.log(f"本机提交 · Q24 {args[1:]}")
            self.worker.submit(kind, *args)

    def action_name(self, action):
        if self.identity.get("mbdl4_control") and action in DRIVE_ACTIONS:
            return DRIVE_ACTIONS[action]
        return ACTION_NAMES[action]

    def confirmed_selection(self):
        return Selection.confirmed(self.fresh_status(), self.accepted_selection)

    def draft_values(self, mode):
        return {key: self.refs[key].value() for key in REFERENCES[mode]}

    def send_action(self, action):
        mode = Mode(self.control.get("selected_mode", Mode.IDLE))
        revision = self.control.get("selected_revision", 0)
        values = {}
        if action in (Action.SELECT, Action.SETPOINT):
            mode = Mode(self.mode.currentData())
            values = self.draft_values(mode)
        elif action == Action.FINE_PHASE:
            values = {"fine_phase_rad": self.fine.value()}
        if action in (Action.START, Action.SETPOINT, Action.ARM, Action.ALIGN_START, Action.RELAY, Action.ENABLE):
            revision = self.control.get("confirmed_revision", 0)
        detail = " · ".join(f"{REFERENCE_LABELS[key]} {value:g}" for key, value in values.items())
        if self.identity.get("mbdl4_control") and action in DRIVE_CHECKS:
            worker = self.worker
            prompt = DRIVE_CHECKS[action]
            starting = action in (Action.START, Action.ALIGN_START)
            if starting:
                selection = self.confirmed_selection()
                if not selection:
                    self.report("未取得当前已确认版本，请重新核对模式与给定。")
                    return
                draft_mode = Mode(self.mode.currentData())
                prompt = selection.prompt(draft_mode, self.draft_values(draft_mode)) + "\n\n" + prompt
            if not self.an706_panel.confirmation("MBDL4 实机控制", prompt):
                return
            if (worker is not self.worker or not self.actions[action].isEnabled()
                    or not self.fresh_status() or mode != self.control.get("selected_mode")
                    or (starting and self.confirmed_selection() != selection)
                    or (action != Action.REFERENCE and revision != self.control.get("confirmed_revision"))):
                self.report("设备状态已变化，请重新核对操作条件。")
                return
            if action == Action.ARM:
                action = Action.ARM_MBDL4
        if action in (Action.SELECT, Action.SETPOINT):
            self.draft_status = WAITING_FOR_REPLY
            self.draft_revision = None
        if action == Action.STOP:
            self.results.clear()
            self.accepted_selection = None
            self.edit_draft()
        heading = self.action_name(action)
        if action in (Action.SELECT, Action.SETPOINT, Action.FINE_PHASE):
            heading += f" · {MODES[mode]}"
        self.requested.setText(f"已请求{heading}" + (f"\n{detail}" if detail else ""))
        if action == Action.STOP:
            self.report("已请求 STOP · 等待控制器回执。")
            self.experiments.trace_pending = False
            if self.is_an706():
                ticket = self.an706_panel.start_stop()
                self.monitor.values["encoder_angle_rad"].setText("—")
                self.monitor.clear_values("等待停止后的反馈")
                self.send("command", action, mode, revision, values, ticket)
                return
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
        if topic == "traffic":
            data.update(visible=self.isVisible() and not self.isMinimized(),
                        timer_lag=self.timer_lag, ui_lag=round(monotonic() - data["finished"], 4))
            self.requests.append(data)
            if data["verb"] == "sample":
                self.sample_time = data["advanced"]
            elif data["verb"] == "diagnostics":
                self.diag_time = data["received"]
            elif data["verb"] in ("status", "drive-heartbeat", "command") and not data["error"]:
                self.status_time = data["received"]
        elif topic == "waiting":
            self.profile_badge.setText("E2 · 等待反馈" if data == "mbdl4-e2-1" else "E1 · 只读")
            self.identity_line.setText("等待 R5F_0 帧推进")
        elif topic == "invalid":
            self.identity_line.setText("A53 · R5F 数据失效")
        elif topic == "frame":
            self.profile_badge.setText("E1 · 只读")
        elif topic == "connected":
            self.accepted_selection = None
            self.identity = data
            self.connection_state.setText("已连接")
            self.workspace.tuning.rebuild()
            app_id = data.get("application_id")
            self.an706_panel.set_nominal(app_id in (0x41585206, 0x41585207, 0x41585208, 0x4158520d),
                                         unified=app_id in (0x41585207, 0x41585208, 0x4158520d),
                                         t11=app_id in (0x41585208, 0x4158520d), mbdl4=app_id == 0x4158520d)
            self.an706_panel.reset("等待反馈")
            if app_id in self.drafts:
                self.an706_panel.load_biases = False
                for (use, bias, gain), values in zip(self.an706_panel.columns, self.drafts[app_id]):
                    use.setChecked(values[0])
                    bias.setText(values[1])
                    gain.setText(values[2])
                    gain.setCursorPosition(0)
                self.an706_panel.summary.setText("已保留零偏 · 增益为本地草稿，请核对活动配置")
            self.diagnostics.set_identity(data)
            self.watch.profile(data)
            # A named layout explicitly opts into its own display pins.
            current = self.workspace.layouts.currentText()
            if current in self.workspace.custom:
                self.workspace.restore_pins(self.workspace.custom[current])
            if self.tabs.currentWidget() is self.pages[self.connection]:
                self.show_log()
            self.charts.relative = self.is_an706()
            self.charts.update_titles()
            self.profile_badge.setText(PROFILES.get(data["hardware_profile"], "未知候选"))
            self.profile_badge.setProperty("online", True)
            self.profile_badge.style().unpolish(self.profile_badge)
            self.profile_badge.style().polish(self.profile_badge)
            self.identity_line.setText(f"GEM3 TCP · {data['link_mbps']} Mb/s")
            self.identity_line.setToolTip(
                f"协议 {data['protocol']} · schema {data['schema']} · Profile {data['hardware_profile']}\n"
                f"App 0x{data['application_id']:08X} · PL 0x{data['pl_interface_id']:08X}")
            if self.is_an706():
                self.identity_line.setText("MBDL4 · 实际驱动输出" if app_id == 0x4158520d else
                                           "T11 电机控制预演 · 外部输出已关闭" if app_id == 0x41585208 else
                                           "名义参数 + 编码器 · 无功率" if self.an706_panel.unified else
                                           "名义参数 · 无功率" if self.an706_panel.nominal else "设备已连接")
                if app_id == 0x4158520d:
                    self.profile_badge.setText("MBDL4 · 实机控制")
                else:
                    self.identity_line.setToolTip("")
                self.monitor.values["position_mm"].setToolTip("本次开启反馈后的相对位移")
                self.monitor.values["speed_mm_s"].setToolTip("反馈连续时的测量速度")
                self.read_visible_diagnostics(self.tabs.currentIndex())
            if data["hardware_profile"] == 2:
                for key in ("position_mm", "speed_mm_s"):
                    self.monitor.values[key].setToolTip("R5 数字反馈 · REAL IO 物理反馈未确认")
            self.report("A53 只读，仅允许 STOP 和断开。" if data.get("read_only") else "已连接。命令需显式提交。")
            if data.get("read_only"):
                self.identity_line.setText("A53_0 通信 · R5F_0 控制 · 只读")
                self.identity_line.setToolTip(data["build_id"] + "\n" + self.identity_line.toolTip())
            elif data.get("transport_core") == "A53_0":
                self.profile_badge.setText("MBDL4 · E2")
                self.identity_line.setText("A53_0 通信 · R5F_0 控制 · 实际驱动输出")
                self.identity_line.setToolTip(data["build_id"] + "\n" + self.identity_line.toolTip())
            else:
                self.identity_line.setText("R5F_0 · " + self.identity_line.text())
            self.records.set_connected(not data.get("read_only"))
            self.refresh_controls()
        elif topic == "status":
            self.update_status(data)
            if self.is_an706():
                self.an706_panel.update_status(data)
        elif topic == "reply":
            action, reply, mode, revision, sent = data
            self.diagnostics.set_reply(action, reply)
            index = reply["decision"]
            decision = DECISIONS[index] if 0 <= index < len(DECISIONS) else f"未知响应（{index}）"
            set_alert(self.receipt, index != 0)
            if index and action == Action.PAUSE and reply["armed"]:
                decision += "，驱动仍可能输出，请重试暂停或 STOP"
            if index == 6 and self.identity.get("mbdl4_control") and action in DRIVE_CHECKS:
                decision = "等待 PL 采用上一步，请核对输出后重试"
            self.experiments.log(f"{self.action_name(action)} · {decision} · 给定 #{reply['accepted_revision']}")
            self.results[action] = (monotonic(), decision)
            if action in (Action.SELECT, Action.FINE_PHASE) and not index:
                known = Selection.from_reply(action, reply, mode, revision, sent, self.accepted_selection)
                self.accepted_selection = known
                if known and known.values:
                    self.sent_values.setText(f"本机提交 #{known.revision}  {format_values(known.values)}")
                self.sent_values.setVisible(bool(known and known.values))
            elif action in (Action.STOP, Action.PAUSE, Action.START, Action.ALIGN_START, Action.REFERENCE) and not index:
                if action in (Action.STOP, Action.REFERENCE):
                    self.accepted_selection = None
                self.sent_values.hide()
            # SELECT stages a choice. START dispatches a separate revision
            # even when the values have not changed since that choice.
            if (action in (Action.START, Action.ALIGN_START) and not index and self.draft_revision
                    and self.draft_revision == reply.get("confirmed_revision")):
                self.draft_revision = reply["accepted_revision"]
                self.draft_status = f"给定 #{self.draft_revision} · 已下发 · 等待回读"
            if action == Action.PAUSE and not index:
                self.edit_draft()
            if action in (Action.SELECT, Action.SETPOINT):
                if mode == self.mode.currentData() and sent == self.draft_values(mode):
                    self.draft_revision = reply["accepted_revision"] if index == 0 else None
                    self.draft_status = ("拒绝 · " + decision if index else
                                         f"给定 #{self.draft_revision} · " +
                                         ("待确认" if action == Action.SELECT else "已提交 · 等待回读"))
            elif action == Action.CONFIRM and self.draft_revision:
                self.draft_status = ("确认失败 · " + decision if index else
                                     f"给定 #{self.draft_revision} · 已确认 · 等待回读")
            self.receipt.setText(f"{self.action_name(action)} · {decision}\n"
                                 f"控制器请求 #{reply['firmware_request_id']} · 给定 #{reply['accepted_revision'] or '—'}")
            if "ipc_request_id" in reply:
                self.receipt.setToolTip(f"PC #{reply['id']} · 核间 #{reply['ipc_request_id']}")
            else:
                self.receipt.setToolTip("")
            if action != Action.STOP:
                self.report(self.receipt.text().splitlines()[0])
            if action == Action.STOP:
                self.events.append(f"{datetime.now():%H:%M:%S}  {self.receipt.text()}")
            self.update_status(reply)
            if action == Action.STOP:
                self.report("STOP 已接受，等待停机确认。" if self.is_an706() and index == 0 else f"停机命令{decision}。")
        elif topic == "sample":
            self.expire_live_feedback()
            self.save_trend_sample(data)
            previous_tick = self.timeline.last_tick
            restarted = self.timeline.append(data)
            if self.timeline.last_tick == previous_tick:
                # Logging received packets is independent of eligibility for live display.
                return
            self.latest = data
            self.experiments.sample(data)
            if restarted:
                self.edit_draft()
                self.sent_values.hide()
                self.accepted_selection = None
                self.results.clear()
                self.control = {}
                self.status_time = None
                self.device.origin = self.device.mark = None
                self.refresh_controls()
                if self.is_an706():
                    self.an706_panel.reset("设备采样已重启，待处理结果无法确认。")
                self.diagnostics.clear_epoch("采样计时重新开始，请重新读取诊断数据")
                self.cal_snapshot.setText(feedback_table("采样计时重新开始，请重新读取诊断数据"))
                # Invalidate the previous epoch even while drawing is paused.
                self.charts.show_rows((), self.trend_window.currentData())
                self.charts.restore()
            if self.sample_time is not None and monotonic() - self.sample_time >= self.monitor.stale_seconds:
                self.monitor.clear_values("积压帧已过期", "过期")
                self.invalidate_live_feedback("实时反馈已过期", "在线状态已过期", "控制读数已过期")
                return
            stop = self.an706_panel.operation if self.is_an706() else None
            stopping = stop is not None and stop.verb == "stop"
            self.monitor.update_sample(dict(data, qep_feedback_qualified=False, position_valid=False, speed_valid=False,
                                            encoder_angle_valid=False) if stopping else data)
            if self.sample_time is not None:
                self.monitor.received = self.sample_time
            self.diagnostics.update_live(self.monitor, data)
            self.redraw = True
            if self.is_an706():
                self.an706_panel.update_sample(data)
                if self.sample_time:
                    self.an706_panel.received = self.sample_time
                if stop and self.an706_panel.operation is None:
                    self.experiments.log(f"{stop.verb} #{stop.ticket} · {self.an706_panel.summary.text()}")
                if stopping and self.an706_panel.operation is None:
                    self.report(self.an706_panel.summary.text())
                self.sample_line.setText("实时反馈")
                self.sample_line.setToolTip("PC 轮询约 10 Hz · CH1–5 连续记录；CH6–8 见手动诊断")
            else:
                self.sample_line.setText(f"采样 #{data['sample_id']}")
                self.sample_line.setToolTip(f"趋势轮询约 10 Hz · PL tick {data['tick']}（50 MHz） · 有效组 0x{data['groups']:X}")
            self.update_frame(data)
            # Update all visible live values before Qt paints this frame. The
            # timer also refreshes ages and expiry when no new frames arrive.
            self.update_shared()
        elif topic == "sample_gap":
            self.diagnostics.previous = None
            self.monitor.clear_values("暂无有效采样")
            self.invalidate_live_feedback("暂无可用样本", "运行状态未知", "暂无有效采样")
        elif topic == "diagnostics":
            result = self.diagnostics.update_snapshot(data, self.diag_time)
            if result:
                self.cal_snapshot.setText(result)
        elif topic == "diagnostic_error":
            self.diagnostics.complete(str(data))
        elif topic == "trace-started":
            if not self.trend_file:
                self.trend_status.clear()
            self.experiments.trace = self.library.pending_trace or Capture(self)
            self.library.pending_trace = None
            self.experiments.trace.capture_id = data
            self.library.checkpoint(self.experiments.trace, "高速记录中")
        elif topic == "trace":
            self.experiments.trace_response(data)
            self.records.update_trace(data)
            self.update_shared()
        elif topic == "progress":
            self.records.update_progress(*data)
        elif topic == "downloaded":
            self.records.finish_download(data)
            self.report(f"已下载 {data['count']} 条实验记录。")
        elif topic == "download_error":
            self.library.checkpoint(self.experiments.trace, "下载失败 · 待重试")
            self.records.finish_download(None)
            self.report(f"记录传输未完成：{data}")
        elif topic == "calibration-gains":
            a, b = data
            self.experiments.log(f"Q24 {a} / {b} 已暂存 · 无应用值回读")
            self.gain_status.setText(
                f"已暂存 A / B：{a} / {b} Q24（{a/2**24:.6g} / {b/2**24:.6g} A/count）"
                " · 来源未验证 · 已应用值无回读")
            self.report("已暂存 Q24 增益（来源未验证）。正式 R03 校准须使用实测带符号增益，并确认真实零流及物理隔离。")
        elif topic == "an706-operation-reply":
            ticket, verb, response = data
            self.events.append(f"{datetime.now():%H:%M:%S}  {verb} #{ticket}  {response.get('error', '已收到回执')}")
            if verb != "stop":
                self.diagnostics.set_feedback_reply(verb, response)
            self.an706_panel.receipt(ticket, verb, response)
            self.experiments.log(f"{verb} #{ticket} · {response.get('error', self.an706_panel.summary.text())}")
        elif topic == "error":
            if self.library.pending_trace:
                self.library.checkpoint(self.library.pending_trace, "启动失败")
                self.library.pending_trace = None
            if self.draft_status == WAITING_FOR_REPLY:
                self.draft_revision = None
                self.draft_status = f"提交结果未知 · {data}"
            self.experiments.trace_pending = False
            self.experiments.next_poll = monotonic() + 1
            self.experiments.log(f"请求失败 · {data}")
            self.report(f"通信或请求失败：{data}")
            if data == "NO_DIAGNOSTICS":
                self.diagnostics.complete(str(data))

    def invalidate_live_feedback(self, sample_status, live_status, receipt_status):
        self.timeline.interrupt()
        self.latest = {}
        self.device.origin = self.device.mark = None
        self.redraw = True
        if self.is_an706():
            self.an706_panel.invalidate_sample()
        self.diagnostics.update_live(self.monitor, self.latest)
        self.sample_line.setText(sample_status)
        self.sample_line.setToolTip("")
        self.live_state.setText(live_status)
        self.frame_receipt.setText(receipt_status)
        set_alert(self.live_state, False)

    def expire_live_feedback(self):
        if self.monitor.expire():
            self.invalidate_live_feedback("实时反馈已过期", "在线状态已过期", "控制读数已过期")

    def refresh_feedback(self):
        now = monotonic()
        self.timer_lag = round(max(0, now - self.timer_due), 4)
        self.timer_due = now + .1
        if self.status_fresh and not self.fresh_status():
            self.refresh_controls()
            self.running.setText("状态已过期，许可和输出未知")
        self.read_visible_diagnostics(None)
        self.expire_live_feedback()
        if self.is_an706():
            self.an706_panel.tick()
        self.diagnostics.refresh_age()
        self.update_shared()

    def update_status(self, status):
        known = self.accepted_selection
        if known and (known.mode != status.get("selected_mode") or known.revision != status.get("selected_revision")):
            self.accepted_selection = None
            self.sent_values.hide()
        self.control = status
        if not self.status_time:
            self.status_time = monotonic()
        self.records.drive_armed = bool(self.identity.get("mbdl4_control") and status["armed"])
        self.records.update_buttons()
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
        profile = self.identity.get("hardware_profile")
        if profile == 3:
            fault = sample.get("fault", 0)
            set_alert(self.live_state, bool(fault & 4) and bool(sample.get("qep_buffer_requested")))
            if not sample.get("qep_buffer_requested"):
                message = "编码器反馈未开启"
            elif not fault & 8:
                message = "驱动器状态不可判定"
            elif fault & 4:
                message = "驱动器保护 · 仍可查看测量值"
            elif not sample.get("qep_feedback_qualified"):
                message = "编码器反馈正在建立"
            else:
                message = "反馈已开启"
            self.live_state.setText(message)
        if not sample["groups"] & 1:
            if profile != 3:
                self.live_state.setText("运行状态未知")
                set_alert(self.live_state, False)
            self.frame_receipt.setText("控制状态与反馈采样时刻未对齐")
            return
        if profile != 3:
            set_alert(self.live_state, bool(sample["fault"]))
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
        self.pause_draw.setText("绘图已暂停" if paused else "暂停绘图")
        if not paused:
            self.charts.mode_button.setChecked(False)
            self.charts.clear_cursor()
            self.redraw = True

    def draw_trend(self):
        if self.redraw and not self.pause_draw.isChecked() and self.tabs.currentIndex() == 0:
            self.charts.show_rows(self.timeline.rows, self.trend_window.currentData())
            self.redraw = False

    def change_trend_window(self):
        self.charts.set_window(self.trend_window.currentData())

    def choose_trend_file(self):
        self.library.begin("PC 趋势")

    def begin_trend(self, path, writer=None, cap=None):
        if not self.identity or self.disconnecting or self.trend_file is not None:
            return
        try:
            self.trend_file = writer or TrendCsv(path, flat_adc=self.is_an706() and self.trend_flat_adc.isChecked())
        except OSError as error:
            self.report(f"无法开始保存趋势：{error}")
            return
        self.experiments.pc = cap or Capture(self)
        self.trend_status.setToolTip(str(path))
        self.trend_status.setText("PC 记录中 · 0.0 s · 0 新帧")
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

    def stop_trend(self):
        recording = self.trend_file
        if recording is None:
            return
        self.trend_file = None
        cap, self.experiments.pc = self.experiments.pc, None
        cap.finish()
        if hasattr(cap, "record"):
            self.trend_status.setText("正在归档…")
            self.library.finish_pc(recording, cap)
            self.refresh_controls()
            return
        try:
            recording.close()
            self.trend_status.setText(f"已保存 · {cap.elapsed():.1f} s · {cap.count} 新帧")
            self.experiments.register(recording.path, cap)
        except OSError as error:
            self.trend_status.setText(f"关闭失败 ｜ {recording.path.name}")
            self.report(f"趋势 CSV 关闭失败：{error}")
        self.refresh_controls()
