"""Windows operator interface for the existing no-power GEM3 candidates."""

from collections import deque
from datetime import datetime
from time import monotonic
from .fault_capture import FaultCapture
from .telemetry import loop_match
from .parameters import APP22_ID, E4_APP, E4_BUILD, config_for, version_matches, describe
from .ch5 import CH5_MODE
from .e4 import E4Panel, ACTIONS as E4_ACTIONS, CHECKS as E4_CHECKS
from PySide6.QtWidgets import QPlainTextEdit
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtCore import QEvent, QTimer, QSettings, QSignalBlocker, Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QFrame, QGridLayout, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QMainWindow, QScrollArea, QSpinBox, QStackedWidget, QSplitter, QSizePolicy,
    QVBoxLayout, QWidget, QToolButton, QApplication, QMenu, QInputDialog,
)

from scripts.motor_control_client import Action, Mode

from .an706_panel import An706Panel
from .device import Device
from .e3_panel import E3Panel
from .e3_session import BUILD as E3_BUILD
from .gains import GainDialog
from .monitor import FeedbackStrip, Watch, LIVE
from .charts import Charts, DQ, MOTION, ENCODER, PHASES
from .diagnostic_values import fault_summary
from .diagnostics import Diagnostics
from .panels import Preparation, Records, button, feedback_table, label
from .style import UI_SCALES, saved_scale, set_alert, icon_button, shadow
from .telemetry import Timeline, TrendCsv, adc_text
from .worker import Connection, ready_download
from .tuning import DraftSpin
from .workspace import Columns, Workspace
from .position_page import PositionPage
from .experiments import Capture, Experiments
from .selection import (Edits, Phase, MODES, REFERENCES, REFERENCE_LABELS, REF_KEYS, Selection,
                        FIELDS, format_values, reference_fields)
from .telemetry import meaning

DECISIONS = ("已接受", "请求格式有误", "给定超出允许范围", "请先停机", "操作条件未满足",
             "实机模式禁止此操作", "处理中", "PL 拒绝操作")
REAL_DISABLED = {Action.ARM, Action.START, Action.SETPOINT, Action.ALIGN_START,
                 Action.ALIGN_RESET, Action.DRIVER_RESET}
ACTION_NAMES = {
    **E4_ACTIONS,
    Action.REFERENCE: "确认行程零点", Action.PAUSE: "暂停驱动并保留反馈",
    Action.STOP: "STOP 停止", Action.SELECT: "提交模式", Action.CONFIRM: "确认模式",
    Action.CLEAR: "清除故障", Action.ARM: "运行许可", Action.START: "启动",
    Action.SETPOINT: "更新给定", Action.ALIGN_START: "开始对齐", Action.ALIGN_RESET: "对齐复位",
    Action.PI_RESET: "PI 复位", Action.DRIVER_RESET: "驱动复位", Action.CALIBRATE: "零偏校准",
    Action.FINE_PHASE: "提交角度微调",
    Action.RELAY: "继电器预演", Action.ENABLE: "使能预演",
}
DRIVE_ACTIONS = {
    Action.ARM: "运行许可", Action.ARM_MBDL4: "运行许可",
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
TREND_WINDOWS = (2, 5, 10, 20, 60)
# Legacy no-power profiles keep their original command ranges.
REF_LIMITS = (("position_mm", "x_soft", 110), ("speed_mm_s", "v_limit", 20),
              ("id_a", "id_limit", .5), ("iq_a", "iq_limit", .3),
              ("ud_v", "u_test_limit", .5), ("uq_v", "u_test_limit", .5),
              ("fine_phase_rad", None, 3.14159))


def studio_settings():
    return QSettings("AXU5EV", "MotorControlStudio3")


def fold_button(title):
    btn = QToolButton()
    btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    btn.setText(title)
    btn.setObjectName("fold")
    btn.setCheckable(True)
    btn.setArrowType(Qt.ArrowType.RightArrow)
    btn.toggled.connect(lambda open_: btn.setArrowType(Qt.ArrowType.DownArrow if open_ else Qt.ArrowType.RightArrow))
    return btn


class RecordPanel(QFrame):
    """Keep the editor in the active Windows IME window, outside menu key handling."""

    def __init__(self, studio):
        super().__init__(studio, objectName="paper")
        self.hide()
        studio.record_button.clicked.connect(self.toggle)

    def toggle(self):
        w = self.parentWidget()
        if self.isVisible() or w.e3.enabled:
            self.hide()
            return
        w.record_options()
        self.adjustSize()
        self.anchor = self.sender() or w.record_button
        corner = self.anchor.mapTo(w, self.anchor.rect().bottomRight())
        self.move(max(0, corner.x() + 1 - self.width()), min(corner.y() + 1, w.height() - self.height()))
        self.show()
        self.raise_()
        w.record_name.setFocus()

    def showEvent(self, event):
        super().showEvent(event)
        self.window().windowHandle().installEventFilter(self)

    def hideEvent(self, event):
        if handle := self.window().windowHandle():
            handle.removeEventFilter(self)
        super().hideEvent(event)

    def eventFilter(self, obj, event):
        # Observe clicks only on Studio's own window. Never consume a click (including STOP).
        if event.type() not in (QEvent.FocusOut, QEvent.MouseButtonPress) or QApplication.activePopupWidget():
            return False
        if event.type() == QEvent.FocusOut:
            if event.reason() != Qt.PopupFocusReason:
                self.hide()
        else:
            button = self.anchor
            point = event.position().toPoint()
            over_button = button.rect().contains(button.mapFrom(self.window(), point))
            if not self.geometry().contains(point) and not over_button:
                self.hide()
        return False

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.hide()
        else:
            super().keyPressEvent(event)


class Studio(QMainWindow):
    def __init__(self, host="192.168.50.10", port=5002, demo_port=None):
        super().__init__()
        self.setWindowTitle("AXU5EV Motor Control Studio")
        self.setWindowIcon(QIcon("studioicons:studio.svg"))
        area = self.screen().availableGeometry()
        self.resize(area.width() - 24, area.height() - 56)
        self.setMinimumSize(990, 570)
        self.demo_port = demo_port
        self.requests = deque(maxlen=240)
        self.events = deque(maxlen=100)
        self.last_fault = ()
        self.previous_disconnect = None
        self.link_context = {}
        self.output_unknown = False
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
        self.edits = Edits()
        self.accepted_selection = None
        self.settings = studio_settings()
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
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(8)
        layout.addWidget(self.connection_panel(host, port))
        self.alert_line = label("", "detail")
        set_alert(self.alert_line, True)
        layout.addWidget(self.alert_line)
        self.columns = self.run_panel()
        self.e4 = E4Panel(self)
        self.live = self.workspace = Workspace(self, self.columns)
        self.device = Device(self)
        self.watch.layout().addWidget(button("收藏到实时控制", self.favorite))
        self.watch.layout().addWidget(button("加入实时波形", lambda: self.favorite(plot=True)))
        self.tabs.addWidget(self.live)
        self.tabs.addWidget(self.device)
        self.experiments = Experiments(self)
        self.tabs.addWidget(self.experiments)
        self.library = self.experiments.library
        variables = self.workspace.tuning.layout()
        variables.insertWidget(2, self.trend_flat_adc)
        variables.insertWidget(3, self.live_adc)
        self.e3 = E3Panel(self)
        self.position_page = PositionPage(self)
        self.tabs.addWidget(self.position_page)
        self.loop_boxes = {Action.SPEED_CONFIG: self.e4.deck.tuning,
                           Action.POSITION_CONFIG: self.position_page.tuning}
        self.records.start.clicked.disconnect()
        self.records.start.clicked.connect(lambda: self.library.begin("Trace"))
        self.records.download.clicked.disconnect()
        self.records.download.clicked.connect(self.library.download)
        self.back_page = self.live
        self.pages = {}
        for title, widget in (("连接与显示设置", self.connection),
                              ("控制器参数", self.params), ("旧版候选与脚本", self.prepare),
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
        self.notice = label("", "detail")
        self.notice.hide()
        self.notice_timeout = QTimer(self, interval=4000, singleShot=True)
        self.notice_timeout.timeout.connect(self.notice.hide)
        self.notice.setWordWrap(False)
        self.notice.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        layout.addWidget(self.notice)
        layout.addWidget(self.experiments.footer)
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
        if widget is self.params and self.e3.enabled:
            self.tabs.setCurrentWidget(self.live)
            if not self.workspace.weights[2]:
                self.workspace.fold(2)
            self.workspace.tuning.query.clear()
            self.workspace.tuning.filter.setCurrentText("控制器参数")
            return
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

    def navigate(self, index):
        if index == 2 and self.tabs.currentIndex() != 2 and (
                self.e3.enabled or (not self.identity and self.experiments.last_session
                                    and self.experiments.selected() is None and not self.experiments.query.text())):
            self.open_e3_history()
            return
        self.tabs.setCurrentIndex(index)

    def open_e3_history(self):
        # Preserve the archive path on a lost reply. The control session stays cleared.
        self.experiments.show_e3(self.e3.folder if self.e3.enabled else self.experiments.last_session)
        self.tabs.setCurrentWidget(self.experiments)

    def page_changed(self, index):
        self.experiments.realtime.setChecked(False)
        self.experiments.refresh_footer()
        self.e3.cancel()
        self.e4.cancel()
        if index < len(self.nav):
            self.back_page = self.tabs.currentWidget()
        for i, item in enumerate(self.nav):
            item.setChecked(i == index)
        if self.connection.isVisible():
            self.show_log()
        self.read_visible_diagnostics(index)
        self.update_shared()

    def show_log(self):
        import json
        if self.e3.enabled:
            self.log.setPlainText("身份、原始位域与报文请在设备状态 › 高级诊断中展开。\n\n"
                                  + "\n".join(reversed(self.events)))
            return
        details = dict(identity=self.identity, status=self.control,
                       last_disconnect=self.last_fault, link_context=self.link_context,
                       previous_disconnect=self.previous_disconnect,
                       recent_requests=list(self.requests)[-40:])
        self.log.setPlainText("\n".join(reversed(self.events)) + "\n\n" +
                              json.dumps(details, indent=2, ensure_ascii=False))

    def connection_panel(self, host, port):
        panel = QFrame(objectName="connection")
        layout = QVBoxLayout(panel)
        shadow(panel)
        layout.setContentsMargins(14, 8, 12, 8)
        layout.setSpacing(3)
        self.top_bar = top = QHBoxLayout()
        top.setSpacing(8)
        layout.addLayout(top)
        self.brand = QLabel("Motor Control Studio", objectName="title")
        self.profile_badge = QLabel(objectName="badge")
        self.global_state = QLabel(objectName="badge")
        top.addWidget(self.brand)
        self.nav = []
        for i, title in enumerate(("实时控制", "设备状态", "实验记录", "位置控制")):
            item = button(title, lambda _, n=i: self.navigate(n), "nav")
            item.setCheckable(True)
            icon_button(item, ("wave", "device", "folder", "wave")[i], title)
            top.insertWidget(2 if i == 3 else top.count(), item)
            self.nav.append(item)
        top.addStretch()
        top.addWidget(self.profile_badge)
        top.addWidget(self.global_state)
        if self.demo_port:
            top.addWidget(QLabel("离线回环", objectName="demo"))
        self.live_state = label("", "detail")
        self.live_state.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Preferred)
        self.live_state.setWordWrap(False)
        self.live_state.setMaximumWidth(180)
        self.live_state.setMargin(3)
        top.addWidget(self.live_state)
        self.connection_dot = QLabel()
        self.connection_dot.setFixedSize(8, 8)
        top.addWidget(self.connection_dot)
        self.connection_state = QLabel(objectName="connectionState")
        self.show_connection("未连接")
        top.addWidget(self.connection_state)
        self.connect_button = button("连接", self.connect_target, "primary")
        self.disconnect_button = button("断开", self.disconnect_target)
        self.settings_button = button("设置", lambda: self.open_tool(self.connection))
        icon_button(self.connect_button, "connect", "连接已设置的设备")
        icon_button(self.disconnect_button, "disconnect", "断开当前连接")
        icon_button(self.settings_button, "settings", "连接设置与通信详情")
        stop = self.action_button(Action.STOP)
        stop.setText("立即停止 STOP")
        for item in (self.connect_button, self.disconnect_button, self.settings_button, stop):
            item.setProperty("header", True)
            item.setFixedSize(134 if item is stop else 76, 36)
            top.addWidget(item)
        self.header_tools = QHBoxLayout()
        layout.addLayout(self.header_tools)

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
        display = QHBoxLayout()
        display.addWidget(QLabel("界面缩放"))
        self.ui_scale = QComboBox()
        self.ui_scale.setAccessibleName("界面缩放")
        for percent in UI_SCALES:
            self.ui_scale.addItem("跟随系统" if percent == 100 else f"{percent}%", percent)
        self.ui_scale.setCurrentIndex(self.ui_scale.findData(saved_scale(self.settings)))
        self.ui_scale.currentIndexChanged.connect(
            lambda: self.settings.setValue("uiScale", self.ui_scale.currentData()))
        display.addWidget(self.ui_scale)
        self.scale_reset = button("恢复默认", lambda: self.ui_scale.setCurrentIndex(0))
        display.addWidget(self.scale_reset)
        display.addWidget(QLabel("相对于系统缩放，下次启动生效", objectName="muted"))
        display.addStretch()
        inner.addLayout(display)
        self.identity_line = label("等待读取候选身份", "sectionTitle")
        inner.addWidget(self.identity_line)
        self.checklist = label("", "warning")
        inner.addWidget(self.checklist)
        tools = QHBoxLayout()
        self.advanced_settings = QCheckBox("通信明细与开发工具")
        inner.addWidget(self.advanced_settings)
        self.prepare_button = button("旧版候选与脚本", lambda: self.open_tool(self.prepare))
        tools.addWidget(self.prepare_button)
        self.gain_preview_button = button("A/count ⇄ Q24 换算", self.preview_gains)
        tools.addWidget(self.gain_preview_button)
        tools.addStretch()
        tools.addWidget(button("刷新通信明细", self.show_log))
        section = QWidget()
        section.setLayout(tools)
        inner.addWidget(section)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        inner.addWidget(self.log, 1)
        for item in (section, self.log, self.identity_line, self.checklist):
            item.hide()
            self.advanced_settings.toggled.connect(item.setVisible)
        self.advanced_settings.toggled.connect(lambda expanded: self.show_log() if expanded else None)
        return panel

    def show_connection(self, text):
        self.connection_state.setText(text)
        color = {"已连接": "#009582", "未连接": "#8999A8", "已断开": "#8999A8",
                 "连接超时": "#D53447"}.get(text, "#D68C26")
        self.connection_dot.setStyleSheet(f"background: {color}; border-radius: 4px;")

    def go_task(self, index):
        self.device.select(index)
        self.tabs.setCurrentWidget(self.device)

    def show_wave(self, task):
        self.charts.choose((DQ, PHASES, ENCODER, (5, 6), MOTION)[task])
        self.tabs.setCurrentWidget(self.live)

    def fresh_status(self):
        if not self.identity or self.disconnecting or not self.status_time or monotonic() - self.status_time >= (.35 if self.e4.active else 2):
            return {}
        return self.control

    def update_shared(self):
        self.nav[3].setVisible(not self.identity or self.identity.get("e4_schema") in (8, 9, 10))
        if self.e3.enabled:
            self.position_page.refresh()
            self.e3.refresh()
            return
        relay_request = "未知"
        d = self.diagnostics
        if (d.snapshot and not d.historical and d.received and monotonic()-d.received < 5
                and not d.freeze.isChecked() and self.fresh_status() and d.snapshot["status"] & 64):
            relay_request = "是*" if d.snapshot["rt_drive_flags"] & 16 else "否*"
        operation = self.an706_panel.operation
        stopping = bool((operation and operation.verb == "stop") or self.fresh_status().get("stop_pending"))
        urgent = stopping or self.an706_panel.summary.property("alert")
        if self.output_unknown:
            self.alert_line.setText("输出未知，请检查独立急停")
        elif self.identity and urgent:
            self.alert_line.setText(self.an706_panel.summary.text() if operation or not stopping else "STOP · 停机待确认")
        self.alert_line.setVisible(self.output_unknown or bool(self.identity and urgent))
        self.history_tag.setVisible(bool(self.timeline.rows and (not self.identity or self.pause_draw.isChecked())))
        self.watch.refresh()
        self.update_cards()
        self.update_run()
        self.position_page.refresh()
        self.experiments.refresh()
        self.workspace.refresh(relay_request)
        self.workspace.band.setVisible(self.tabs.currentWidget() is self.live)
        self.arrange_header()
        if self.device.isVisible():
            self.device.refresh()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange_header()

    def arrange_header(self):
        if not hasattr(self, "workspace"):
            return
        self.brand.setVisible(self.width() >= 1620)
        compact = self.width() < 1160
        if compact != self.nav[0].property("compact"):
            for item in self.nav:
                item.setProperty("compact", compact)
                item.setStyleSheet("QPushButton#nav {padding: 7px 5px}" if compact else "")
        self.top_bar.setSpacing(3 if self.width() < 1120 else 8)
        self.connection_dot.setToolTip(self.connection_state.text())
        self.profile_badge.setVisible(bool(self.identity) and self.width() >= 1240)
        self.global_state.setVisible(bool(self.identity))
        self.live_state.setVisible(bool(self.live_state.text()) and not self.e4.active and not self.output_unknown and self.width() >= 1380)
        self.workspace.arrange_header()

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
        self.show_mode = fold_button("控制给定")
        self.show_mode.setChecked(True)
        self.sections.append(self.show_mode)
        title.addWidget(self.show_mode)
        title.addStretch()
        self.actual = QLabel(objectName="badge")
        title.addWidget(self.actual)
        command_layout.addLayout(title)
        self.readings = QFrame(objectName="instrument")
        pair = QGridLayout(self.readings)
        pair.setContentsMargins(10, 5, 10, 6)
        pair.setVerticalSpacing(1)
        self.live_pair = []
        for col in range(2):
            title = QLabel(objectName="metricName")
            number = QLabel("—", objectName="actualValue" if col else "refValue")
            number.setAlignment(Qt.AlignmentFlag.AlignRight)
            number.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            pair.addWidget(title, 0, col, Qt.AlignmentFlag.AlignRight)
            pair.addWidget(number, 1, col)
            pair.setColumnStretch(col, 1)
            self.live_pair.append((title, number))
        command_layout.addWidget(self.readings)
        self.mode_box = mode_box = QWidget()
        mode_layout = QVBoxLayout(mode_box)
        mode_layout.setContentsMargins(0, 0, 0, 0)
        mode_layout.setSpacing(4)
        self.show_mode.toggled.connect(lambda visible: self.e3.show_controls(visible))
        command_layout.addWidget(mode_box)
        self.mode = QComboBox()
        self.mode.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.mode.setAccessibleName("拟选择模式")
        for mode, text in MODES.items():
            self.mode.addItem("控制模式  /  " + text.split(" · ")[-1], mode)
        self.mode.setToolTip("选择控制模式，点击提交模式后才会发送")
        mode_layout.addWidget(self.mode)
        self.form = QFormLayout()
        self.form.setHorizontalSpacing(10)
        for field, _, limit in REF_LIMITS:
            spin = DraftSpin(self, field)
            spin.setAlignment(Qt.AlignmentFlag.AlignRight)
            spin.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            key = REF_KEYS[field]
            name, unit = FIELDS[field]
            spin.setAccessibleName(name)
            spin.setDecimals(5)
            spin.setRange(-limit, limit)
            spin.setSingleStep(.01 if limit < 1 or field == "iq_a" else 1)
            self.refs[field] = spin
            caption = QLabel(name, objectName="symbol")
            caption.setToolTip(meaning(key, name))
            spin.setSuffix("  " + unit)
            self.form.addRow(caption, spin)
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
        expand = fold_button("供电与运行")
        heading.addWidget(expand)
        self.sections.append(expand)
        heading.addStretch()
        details = fold_button("给定状态")
        heading.addWidget(details)
        checks.addLayout(heading)
        self.sections.append(details)
        self.conditions = []
        for i in range(4):
            item = button("", lambda _, n=i: self.go_task(n if self.e3.enabled else n + 1), "check")
            self.conditions.append(item)
            checks.addWidget(item)
            item.hide()
            expand.toggled.connect(item.setVisible)
        self.check_group = conditions
        self.run_title = QLabel("运行控制", objectName="sectionTitle")
        checks.addWidget(self.run_title)
        self.reason = label("", "detail")
        checks.insertWidget(1, self.reason)
        act_grid = QGridLayout()
        checks.addLayout(act_grid)
        for n, action in enumerate((Action.ARM, Action.START, Action.SETPOINT, Action.PAUSE)):
            item = self.action_button(action)
            if action != Action.PAUSE:
                item.setObjectName("primary")
            if action == Action.SETPOINT:
                # Keep one-click updates beside the editors, above status text
                # that may wrap or change when a new sample arrives.
                mode_layout.insertWidget(2, item)
            elif n < 2:
                act_grid.addWidget(item, 0, n)
            else:
                act_grid.addWidget(item, n-1, 0, 1, 2)

        act_grid.addWidget(self.actions[Action.ALIGN_START], 3, 0, 1, 2)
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
        details.toggled.connect(lambda checked: self.legacy_state.setVisible(checked and not self.e3.enabled))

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

        self.gain_status = label("增益暂存待确认 · 固件无已应用增益回读")
        legacy_layout.addWidget(self.gain_status)
        setup_layout.addWidget(self.legacy_calibration)
        self.cal_read = button("读取 ADC 数据", lambda: self.diagnostics.request_once())
        cal_tools = QHBoxLayout()
        cal_tools.addWidget(self.cal_read)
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
        self.welcome = QFrame(objectName="paper")
        intro = QVBoxLayout(self.welcome)
        intro.addWidget(label("开始监测", "sectionTitle"))
        intro.addWidget(label("右上角连接设备后，按当前设备能力显示可用操作。"))
        intro.addWidget(button("离线打开记录", lambda: self.navigate(2)))
        self.prep_summary = fold_button("反馈与校准")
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
            if original is self.an706_panel.qep:
                proxy = original
            else:
                proxy = button(name, original.click)
                self.shortcuts.append((proxy, original))
            self.quick_prep[name] = proxy
            quick.addWidget(proxy, n//2, n%2)
        self.quick_prep["三相零点校准"].setText("三相零偏校准")
        self.prep_result = label()
        quick.addWidget(self.prep_result, 2, 0, 1, 2)
        prepare.addWidget(block)
        self.prep_summary.toggled.connect(block.setVisible)
        self.prep_block = block
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(left)
        scroll.setMinimumWidth(265)
        scroll.setMaximumWidth(900)
        def set_wide(wide):
            e4 = hasattr(self, "e4") and self.e4.active
            if scroll.property("wide") == wide and scroll.property("e4") == e4:
                return
            scroll.setProperty("wide", wide)
            scroll.setProperty("e4", e4)
            cards = (prep, conditions, commands) if e4 else (prep, commands, conditions)
            for n, box in enumerate((*cards, self.legacy_state, self.welcome)):
                row, col = (n//2, n%2) if wide else (n, 0)
                controls.addWidget(box, row, col, Qt.AlignmentFlag.AlignTop)
            controls.setColumnStretch(0, 1)
            controls.setColumnStretch(1, int(wide))
            controls.setRowStretch(5, 1)
        def set_compact(compact):
            if scroll.property("compact") == compact:
                return
            scroll.setProperty("compact", compact)
            for group in (command_layout, checks, prepare):
                y = 5 if compact else 12
                group.setContentsMargins(9 if compact else 13, y, 9 if compact else 13, y)
                group.setSpacing(2 if compact else 4)
            controls.setSpacing(6 if compact else 9)
            self.form.setVerticalSpacing(2 if compact else 5)
            left.setStyleSheet("""
                QPushButton, QDoubleSpinBox, QComboBox {padding-top:2px; padding-bottom:2px;}
                QLabel#warning, QLabel#badge {padding:2px;}
            """ if compact else "")
        scroll.set_compact = set_compact
        scroll.set_wide = set_wide
        self.update_cards = lambda: set_wide(scroll.property("wide"))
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
        self.trend_window.setToolTip("末项可自定义跨度。实时缓存最多 1000 点，长时回看请打开记录。")
        for seconds in TREND_WINDOWS:
            self.trend_window.addItem(f"{seconds} 秒", seconds)
        self.trend_window.setCurrentIndex(self.trend_window.findData(20))
        self.pause_draw = QToolButton()
        self.pause_draw.setCheckable(True)
        self.pause_draw.setText("暂停画面")
        icon_button(self.pause_draw, "pause", "暂停或继续显示，采集保持运行")
        self.pause_draw.toggled.connect(self.resume_drawing)
        self.charts = Charts()
        self.trend_window.currentIndexChanged.connect(self.change_trend_window)
        self.charts.hint = self.empty_reason
        self.charts.update_hints()
        self.trend_window.addItem("自定义…")
        self.trend_window.activated.connect(self.custom_span)
        self.charts.span_changed.connect(self.show_span)
        self.charts.window = self.trend_window.currentData()
        self.channel_menu = self.charts.channel_button()
        trend_bar.addWidget(self.channel_menu)
        self.plot_config = QToolButton()
        self.plot_config.setText("波形布局")
        self.plot_config.setToolTip("波形布局 · 子图顺序、高度与颜色")
        self.plot_config.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        trend_bar.addWidget(self.plot_config)
        trend_bar.addStretch()
        trend_bar.addWidget(self.trend_window)
        self.charts.mode_button.hide()
        trend_bar.addWidget(self.pause_draw)
        self.session_record = button("开始记录", self.toggle_recording)
        trend_bar.addWidget(self.session_record)
        self.fast_capture = self.capture_menu()
        trend_bar.addWidget(self.fast_capture)
        self.record_button = QToolButton()
        self.record_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.record_button.setText("更多")
        icon_button(self.record_button, "record", "实验名称、波形工具与归档")
        # The same button still hosts the native E3 menu. Draw its arrow only once.
        self.record_button.setStyleSheet("""
            QToolButton { background-image: url(studioicons:down.svg);
                          background-position: right center; background-repeat: no-repeat; }
            QToolButton::menu-indicator { image: none; }
        """)
        self.record_panel = RecordPanel(self)
        options = QVBoxLayout(self.record_panel)
        options.setSpacing(7)
        self.start_trend_button = button("开始记录", self.choose_trend_file, "primary")
        self.start_trend_button.setToolTip("PC 约 10 Hz 轮询，按 PL tick 保存实际时间。直到手动结束或断开，写入实验目录 trend.csv。")
        self.start_trend_button.clicked.connect(self.record_panel.hide)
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
        self.trend_flat_adc.setText("展开 ADC 原码与电压")
        self.live_adc = QLabel()
        self.live_adc.setWordWrap(True)
        self.live_adc.hide()
        self.trend_flat_adc.toggled.connect(self.show_adc)
        options.addWidget(button("查看本次实验", lambda: self.experiments.current_round()))
        options.addWidget(button("导出本次实验", lambda: self.experiments.current_round(export=True)))
        options.addWidget(button("导出当前视野…", self.charts.export_view))
        options.addWidget(button("恢复当前片段", self.charts.restore))
        options.addWidget(self.start_trend_button)
        self.trace_trigger = QComboBox()
        self.trace_trigger.addItem("短窗触发 · 启动 / 新给定生效", 31)
        self.trace_trigger.addItem("短窗触发 · 进入卸流", 47)
        self.trace_trigger.hide()
        options.addWidget(self.trace_trigger)
        self.trace_buttons = {}
        for text, source in (("开始 Trace", self.records.start), ("结束", self.records.freeze),
                             ("读取", self.records.refresh), ("下载", self.records.download)):
            item = button({"开始 Trace": "高速记录（控制器 Trace）", "读取": "读取 Trace 状态",
                           "下载": "下载 Trace", "结束": "结束 Trace"}[text], source.click)
            self.shortcuts.append((item, source))
            self.trace_buttons[text] = item
            if text != "结束":
                options.addWidget(item)
                item.clicked.connect(self.record_panel.hide)
        config = button("管理分类与目录…", lambda: self.open_tool(self.records), "link")
        config.clicked.connect(self.record_panel.hide)
        options.addWidget(config)
        self.full_plot = button("最大化", lambda: self.workspace.maximize())
        icon_button(self.full_plot, "expand", "最大化波形 / 还原三栏")
        icon_button(self.charts.mode_button, "cursor", self.charts.mode_button.toolTip())
        icon_button(self.plot_config, "layout", self.plot_config.toolTip())
        icon_button(self.channel_menu, "wave", self.channel_menu.toolTip())
        for control in (self.channel_menu, self.plot_config, self.trend_window, self.record_button):
            control.setProperty("dropdown", True)
            control.setFixedHeight(36)
        for i in range(self.trend_window.count()):
            self.trend_window.setItemIcon(i, QIcon("studioicons:time.svg"))
        self.trend_window.setToolTip("实时趋势时间窗")
        trend_bar.setSpacing(5)
        trend_bar.addWidget(self.full_plot)
        trend_bar.addWidget(self.record_button)
        trend_layout.addLayout(trend_bar)
        recording_bar = QHBoxLayout()
        self.stop_trend_button = button("结束趋势", self.stop_trend)
        self.trend_status = label("", "diagValue")
        self.trace_state = label("", "diagValue")
        for item in (self.trend_status, self.trace_state):
            item.setWordWrap(False)
            item.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            item.hide()
        self.history_tag = QLabel("历史波形", objectName="demo")
        self.history_tag.setToolTip("数据来自上一次连接，当前输出及运动状态无法确认")
        self.history_tag.hide()
        recording_bar.addWidget(self.history_tag)
        recording_bar.addWidget(self.trend_status, 1)
        recording_bar.addWidget(self.stop_trend_button)
        self.fast_capture.hide()
        self.round_link = button("查看本次实验", lambda: self.experiments.current_round(), "link")
        self.view_capture = button("查看波形", self.view_saved_capture, "link")
        self.view_capture.hide()
        recording_bar.addWidget(self.view_capture)
        self.round_link.hide()
        recording_bar.addWidget(self.round_link)
        recording_bar.addWidget(self.trace_state, 2)
        recording_bar.addWidget(self.trace_buttons["结束"])
        self.download_now = button("重试保存", self.records.download.click)
        self.shortcuts.append((self.download_now, self.records.download))
        recording_bar.addWidget(self.download_now)
        self.fault_capture = FaultCapture(self)
        self.header_tools.addWidget(self.fault_capture)
        self.sample_line.setParent(trend)
        self.sample_line.hide()
        trend_layout.addLayout(recording_bar)
        trend_layout.addWidget(self.charts, 1)
        trend.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        trend.setMinimumWidth(450)
        page.addWidget(trend)
        page.setStretchFactor(1, 1)
        self.mode.currentIndexChanged.connect(self.refresh_controls)
        return page

    def actions_enabled(self):
        return bool(self.fresh_status() and not self.identity.get("read_only") and (
            not self.is_an706() or self.identity.get("mbdl4_control") or self.identity.get("t11_preview")))

    @property
    def draft_status(self):
        return self.edits.phase.value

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
        self.notice.setVisible(bool(message))
        self.notice_timeout.stop()
        if message and self.e4.active:
            self.notice_timeout.start()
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
        self.requests.clear()
        if self.last_fault:
            self.previous_disconnect = dict(last_disconnect=self.last_fault, link_context=self.link_context)
        self.last_fault = ()
        self.link_context = {}
        self.status_time = self.sample_time = self.diag_time = None
        self.control, self.latest = {}, {}
        self.timeline = Timeline(window=max(max(TREND_WINDOWS), self.trend_window.currentData()))
        self.pause_draw.setChecked(False)
        self.charts.follow = True
        self.charts.show_rows((), self.trend_window.currentData())
        self.requested.setText("尚未提交请求")
        self.receipt.setText("等待控制器响应")
        set_alert(self.receipt, False)
        self.monitor.reset_session()
        self.history_tag.hide()
        self.show_connection("连接中")
        self.profile_badge.setText("等待设备")
        if not self.demo_port:
            self.settings.setValue("lastHost", host)
            self.settings.setValue("lastPort", self.port.value())
        self.report("正在读取 GEM3 候选身份…")
        self.worker = Connection(host, self.port.value(), self)
        self.worker.e3.root = self.library.root / "E3"
        self.worker.event.connect(self.on_event)
        self.worker.finished.connect(self.connection_finished)
        self.worker.start()
        self.refresh_controls()

    def disconnect_target(self):
        if self.worker is not None:
            self.disconnecting = True
            self.worker.submit("disconnect")
            self.an706_panel.interrupt_bus("主动断开")
            self.refresh_controls()

    def connection_finished(self):
        for box in self.loop_boxes.values():
            box.interrupt()
        worker = self.worker
        self.worker = None
        if worker is not None:
            worker.deleteLater()
        failed = self.requests and self.requests[-1].get("error")
        manual = self.disconnecting and not (self.e4.active and failed)
        reason = "主动断开" if manual else self.notice.text()
        was_e3 = self.e3.enabled
        verified = was_e3 and self.e3.verified and self.disconnecting and "独立断能" not in self.notice.text()
        if was_e3:
            if "独立断能" in self.notice.text():
                reason = self.notice.text()
            elif self.disconnecting:
                reason = "已断开 · " + self.e3.outcome.text()
            self.e3.switch(False)
        if not manual:
            if self.e4.active:
                self.output_unknown = True
            self.last_fault = tuple(self.requests)[-20:]
            self.link_context["disconnected_at"] = datetime.now().isoformat(timespec="milliseconds")
            for cap in (self.experiments.pc, self.experiments.trace):
                if cap and cap.evidence and cap.duration is None and hasattr(cap, "record"):
                    cap.record.update(last_disconnect=self.last_fault, link_context=self.link_context)
        self.disconnecting = False
        if self.e4.active:
            self.e4.reset()
        if not was_e3 and self.is_an706() and not self.e4.active:
            self.drafts[self.identity["application_id"]] = [
                (use.isChecked(), bias.text(), gain.text()) for use, bias, gain in self.an706_panel.columns]
        self.an706_panel.interrupt_bus("连接中断")
        # The failing request already has its own event and timing.
        self.experiments.log("断开连接 · 输出未知" if failed and not manual else "断开连接 · " + reason)
        for cap in (self.experiments.pc, self.experiments.trace):
            if cap and cap.evidence and cap.duration is None:
                cap.evidence.interrupt_assist()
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
        self.edits.reset()
        self.identity, self.control, self.latest = {}, {}, {}
        self.stop_trend()
        self.timeline.interrupt()
        self.charts.update_hints()
        self.redraw = True
        self.monitor.reset_session()
        timeout = any(word in reason.lower() for word in ("超时", "timed out", "timeout"))
        self.show_connection("连接超时" if timeout else "已断开")
        self.profile_badge.setText("波形为历史" if self.timeline.rows else "设备未知")
        self.workspace.tuning.rebuild()
        self.live_state.setText(("已断开 · 请独立确认退出" if verified else "状态未知，请独立断能")
                                if was_e3 else "输出未知，请检查独立急停")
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
        self.sample_line.setText("实时趋势 · 会话已中断")
        self.frame_receipt.setText("帧回读已中断")
        self.running.setText("控制状态待重新读取")
        self.receipt.setText("待重新连接")
        self.receipt.setToolTip("")
        self.requested.setText("暂无请求")
        self.drive_line.clear()
        self.fault_capture.reset()
        self.records.set_connected(False)
        self.update_shared()
        if self.diagnostics.failure:
            self.diagnostics.refresh_age()
        # The worker already reported the failed request before finished.
        if self.notice.text() != reason:
            self.report(reason)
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
        ready = connected and not self.e3.enabled and bool(self.fresh_status())
        self.status_fresh = ready
        profile = self.identity.get("hardware_profile")
        preview = self.identity.get("application_id") == 0x41585208 and self.identity.get("t11_preview") is True
        drive = self.identity.get("mbdl4_control") is True
        real = profile in (2, 3) and not (preview or drive)
        confirmed = (drive or self.e3.enabled) and connected and version_matches(self.identity)
        cfg = config_for(self.identity)
        if self.params.property("confirmed") != confirmed or self.params.property("source") != cfg["fingerprint"]:
            self.params.setProperty("source", cfg["fingerprint"])
            self.params.setProperty("confirmed", confirmed)
            self.params.setPlainText(describe(confirmed, cfg))
        self.mode.view().setRowHidden(self.mode.findData(Mode.VOLTAGE), not self.e4.active)
        self.mode.view().setRowHidden(self.mode.findData(Mode.CURRENT), drive and not self.e4.active)
        if not self.e4.active and (self.mode.currentData() == Mode.VOLTAGE
                                   or drive and self.mode.currentData() == Mode.CURRENT):
            self.mode.setCurrentIndex(self.mode.findData(Mode.SPEED))
            return
        for field, key, legacy in REF_LIMITS:
            limit = cfg["values"].get(key, legacy) if drive else legacy
            if self.e4.active and field == "speed_mm_s":
                # The applied cap is separate. Changing it must not clip a draft mid-edit.
                limit = cfg["values"].get("v_max", limit)
            if self.e4.active and field == "position_mm":
                # A valid encoder hold may be outside the allowed MOVE range.
                # Show the entire travel. E4 checks x_soft on the actual draft.
                limit = cfg["values"]["x_hard"]
            spin = self.refs[field]
            if (spin.minimum(), spin.maximum()) != (-limit, limit):
                spin.setRange(-limit, limit)
        self.drive_line.setVisible(drive and self.device.raw_logic.isChecked())
        self.actions[Action.REFERENCE].setVisible(drive)
        # In E4 the stage owns these rows. Even a show/hide within a single
        # status callback can resize the grid before the next paint.
        if not self.e4.active:
            self.actions[Action.PAUSE].setVisible(drive)
            self.quick_prep["确认行程零点"].setVisible(drive)
        for action in (() if self.e4.active else (Action.ARM, Action.RELAY, Action.ENABLE)):
            title = (DRIVE_ACTIONS if drive else ACTION_NAMES)[action]
            if self.actions[action].text() != title:
                self.actions[action].setText(title)
        self.an706_panel.setVisible(connected and not self.e3.enabled and profile == 3)
        self.legacy_setup.setVisible(profile in (1, 2))
        self.legacy_calibration.setVisible(profile == 2)
        self.an706_panel.qep.setVisible((profile == 3 or not self.identity) and not self.e3.enabled)
        self.an706_panel.writable = ready and profile == 3 and not self.identity.get("read_only")
        if not self.e4.active:
            self.an706_panel.setEnabled(ready)
            self.an706_panel.update_controls()
        self.start_trend_button.setVisible(self.trend_file is None)
        self.stop_trend_button.setVisible(not self.e4.active and self.trend_file is not None)
        self.session_record.setVisible(not self.e3.enabled)
        self.session_record.setText("结束记录" if self.trend_file else "开始记录")
        self.session_record.setEnabled(connected or bool(self.trend_file))
        self.connect_button.setVisible(self.worker is None)
        self.disconnect_button.setVisible(self.worker is not None)
        self.connect_button.setEnabled(self.worker is None)
        if self.disconnecting:
            self.show_connection("断开中")
        self.disconnect_button.setEnabled(self.worker is not None and not self.disconnecting)
        self.host.setEnabled(self.worker is None)
        self.port.setEnabled(self.worker is None)
        self.diagnostics.read.setEnabled(connected and not self.e3.enabled)
        self.cal_read.setEnabled(connected and not self.e3.enabled)
        self.start_trend_button.setEnabled(connected and not self.e3.enabled and self.trend_file is None)
        self.trend_flat_adc.setVisible(profile == 3)
        self.trend_flat_adc.setEnabled(True)
        self.refresh_trend_stop()
        self.actions[Action.STOP].setEnabled(connected)
        self.actions[Action.STOP].setToolTip("停止并撤销反馈 · 不代表机械静止或断电")
        self.actions[Action.CALIBRATE].setVisible(profile in (1, 2))
        for widget in (self.gain_a, self.gain_b, self.gain_button):
            widget.setEnabled(ready and profile == 2)
        for widget in (self.fine, self.actions[Action.FINE_PHASE], self.actions[Action.DRIVER_RESET]):
            widget.setVisible(connected and not drive and not real)
        self.fine.setEnabled(not drive)
        self.actions[Action.RELAY].setVisible(preview or drive)
        self.actions[Action.ENABLE].setVisible((preview or drive) and not self.e4.active)
        if self.e4.active:
            # E4Panel.refresh evaluates fresh status/sample and permissions on
            # every update. Don't apply legacy permissions between evaluations.
            self.update_run()
            return
        draft = Mode(self.mode.currentData())
        board_mode = self.control.get("selected_mode")
        for action, item in self.actions.items():
            if action != Action.STOP:
                item.setEnabled(ready and not (real and action in REAL_DISABLED))
                item.setToolTip("REAL IO 功率动作受限" if real and action in REAL_DISABLED else "")
        self.checklist.setText(
            "J15  采样板与接地  →  主板     |     J16  共享缓冲  →  控制输出 / 编码器输入\n"
            "分别核对接口板安装、驱动器端控制线、控制电源、动力隔离与独立停机条件。"
            "连接后核对候选、构建与参数，软件无法确认实物状态。\n" +
            ("REAL R03 校准要求 J16 空置、实际零流及实测增益。" if profile == 2 else
             "AN706 · 核对 J15 采样与 J16 控制线隔离。反馈与控制输出共用缓冲。" if profile == 3 else
             "按匹配的工程资料核对接线。"))
        if self.e3.enabled:
            self.checklist.setText("接口测试 · 26 针直通排线整口接入。确认母线与电机动力物理隔离，禁止 PWM、对齐与运动。"
                                   "未确认停机时独立断能。")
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
        for action in (Action.RELAY, Action.ENABLE):
            self.actions[action].setEnabled(ready and preview and self.control.get("armed", False))
        if profile == 3:
            self.actions[Action.CALIBRATE].setEnabled(False)
            self.actions[Action.DRIVER_RESET].setEnabled(False)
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
            self.actions[Action.ARM].setEnabled(ready and config_for(self.identity)["values"]["trip_ready"] and not armed and stage == 32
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
            if not config_for(self.identity)["values"]["trip_ready"]:
                self.drive_line.setText("实测电流、速度保护未配置，禁止启动\n" + self.drive_line.text())
        readonly = self.e3.enabled or bool(self.identity.get("read_only"))
        for widget in (self.mode, *self.refs.values()):
            widget.setEnabled(connected and not readonly)
        if readonly:
            self.an706_panel.setEnabled(False)
            self.records.set_connected(False)
        if (profile == 3 and real) or readonly:
            for action, button_widget in self.actions.items():
                button_widget.setEnabled(action == Action.STOP and connected)

        self.update_run()

    def record_options(self):
        self.show_adc()
        self.record_group.clear()
        self.record_group.addItems(self.library.categories)
        self.record_group.setCurrentIndex(self.library.category.currentIndex())
        self.record_group.setToolTip(str(self.library.root))
        self.record_name.setText(self.library.name.text())
        for name in ("开始 Trace", "读取"):
            self.trace_buttons[name].setVisible(not self.e4.active)
        self.trace_buttons["下载"].setVisible(not self.e4.active and self.records.download.isEnabled())

    def empty_reason(self, index):
        if not self.identity:
            return "未连接"
        if self.e3.enabled:
            if not self.e3.fresh:
                return "接口测试 · 等待有效采样"
            if index in (2, 3, 9, 10) and not self.latest.get("qep_feedback_qualified"):
                return "接口测试 · 共享缓冲关闭，反馈无效" if not self.latest.get("qep_buffer_requested") else "接口测试 · 等待有效编码器反馈"
            if index in (0, 11) and not self.latest.get("current_valid"):
                return "接口测试 · 电流尚未有效，当前固件不支持标定"
            return "接口测试 · 所选通道暂无有效采样"
        if index in (2, 3, 9, 10) and self.is_an706():
            if self.latest.get("qep_buffer_requested") is False:
                return "反馈未开启   ·   查看编码器"
            return "等待有效反馈"
        if index in (0, 11) and self.is_an706() and not self.latest.get("current_valid"):
            return "等待校准"
        return "暂无有效采样"

    def toggle_recording(self):
        if self.trend_file:
            self.stop_trend()
        else:
            self.record_panel.toggle()

    def view_saved_capture(self):
        if path := self.library.verified_trace(self.records.info):
            self.nav[2].click()
            self.experiments.select_path(str(path))
            self.records.open_record(path)
        else:
            self.report("单次捕获文件缺失或已变更，请重试保存。")

    def capture_menu(self):
        control = QToolButton(text="单次捕获")
        menu = QMenu(control)
        control.setMenu(menu)
        control.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)

        def populate():
            menu.clear()
            stage = self.fresh_status().get("e4", {}).get("state")
            for mask, title, phases in ((31, "启动时", (5, 6, 8)), (31, "下次给定生效时", (9,)),
                                        (47, "开始卸流时", (6, 7, 9))):
                if stage in phases:
                    menu.addAction(title, lambda checked=False, m=mask: self.capture_once(m, stage))
        menu.aboutToShow.connect(populate)
        return control

    def capture_once(self, mask, stage):
        if stage != self.fresh_status().get("e4", {}).get("state"):
            self.report("运行状态已变化，请重新选择捕获事件。")
            return
        self.trace_trigger.setCurrentIndex(self.trace_trigger.findData(mask))
        self.library.begin("Trace", require_fast=True)

    def return_live(self):
        self.pause_draw.setChecked(False)
        self.charts.follow = self.redraw = True

    def show_adc(self):
        expanded = self.trend_flat_adc.isChecked() and not self.trend_flat_adc.isHidden()
        self.live_adc.setVisible(expanded)
        if expanded:
            self.live_adc.setText("CH1 到 CH5 · 原码 / V\n" + adc_text(self.latest).replace("  ", "\n"))
        if self.record_panel.isVisible():
            self.record_panel.adjustSize()

    def restore_rejected_position(self, rejected):
        # Restore once at rejection, leaving newer or incomplete edits intact.
        if not rejected:
            return
        for field, sent in rejected.items():
            if field not in self.edits.edited_since_submit:
                self.refs[field].follow_controller(sent, rejected=True)

    def update_run(self):
        if self.e3.enabled:
            self.e3.refresh()
            return
        drive = self.identity.get("mbdl4_control")
        readonly = self.identity.get("read_only")
        state = self.fresh_status()
        self.welcome.setVisible(not self.identity)
        self.check_group.setVisible(bool(self.identity))
        self.legacy_commands.setVisible(bool(self.identity and not readonly and
                                               (not self.is_an706() or drive or self.identity.get("t11_preview"))))
        if not self.e4.active:
            self.actions[Action.ALIGN_START].setVisible(self.mode.currentData() == Mode.ALIGNMENT and not readonly)
        self.sections[2].setVisible(not self.legacy_commands.isHidden())
        self.legacy_state.setVisible(self.sections[2].isChecked() and not self.legacy_commands.isHidden())
        sample = self.latest if self.monitor.received is not None else {}
        bits, flags = state.get("drive_status"), state.get("position_flags")
        running = state.get("armed") and (not drive or bits is not None and bits & 127 == 63)
        actual = sample.get("mode") if sample.get("groups", 0) & 1 else None
        actual_name = "空闲" if actual == Mode.IDLE else MODES.get(actual, "模式未知").split(" · ")[-1]
        if not self.e4.active:
            self.actual.setText("当前  " + actual_name)
            self.actual.setToolTip("最新有效帧中的运行模式")
        self.actual.setVisible(bool(self.identity))
        permission = "未知" if not state else "已授予" if state["armed"] else "未授予"
        if not self.e4.active:
            self.global_state.setText(f"{actual_name} · 许可{permission}")
        mode = self.mode.currentData()
        target = state.get("selected_mode")
        confirmed = state.get("selection_confirmed")
        selected = state.get("selected_revision")
        readback = self.e4.fresh_sample() if self.e4.active else sample
        change = self.edits.follow_controller(state, readback) if self.e4.active else None
        if change:
            key, previous = change
            self.refs[key].follow_controller(previous)
        rejected = self.edits.readback(state, readback, self.e4.active)
        self.restore_rejected_position(rejected)
        if self.edits.awaiting_hold and self.edits.phase == Phase.APPLIED:
            # START holds the current position. Replace the protocol's zero
            # placeholder exactly once so an id-only change cannot request zero.
            hold = readback["adopted_position_mm"]
            spin = self.refs["position_mm"]
            untouched = spin.value() == self.edits.baseline["position_mm"] and "position_mm" not in self.edits.invalid
            self.edits.awaiting_hold = False
            self.edits.baseline["position_mm"] = self.edits.attempt["position_mm"] = hold
            self.edits.applied.add("position_mm")
            if untouched:
                spin.restore()
        phase = self.edits.phase
        chosen = self.confirmed_selection()
        text = ""
        if selected:
            text = "已确认" if confirmed else "待确认"
            if chosen and chosen.values:
                text += "  " + format_values(chosen.values)
        if phase in (Phase.REJECTED, Phase.SENDING, Phase.WAITING, Phase.UNKNOWN):
            text = " · ".join(filter(None, (phase.value, self.edits.detail)))
        elif phase == Phase.APPLIED:
            text = "" if self.edits.applied else "已生效  " + MODES[target].split(" · ")[-1]
        if not self.e4.active:
            self.stage.setText(text)
            set_alert(self.stage, phase == Phase.REJECTED)
            self.stage.setVisible(bool(self.identity and text) and not readonly)
        for spin in self.refs.values():
            spin.decorate()
        if not state:
            self.sent_values.hide()
        self.mode.setVisible(not readonly and not self.e4.active)
        fields = self.reference_fields(mode)
        for field, widget in self.refs.items():
            visible = not readonly and field in fields
            if self.form.isRowVisible(widget) != visible:
                self.form.setRowVisible(widget, visible)
        field = {Mode.SPEED: "speed_mm_s", Mode.POSITION: "position_mm", Mode.CURRENT: "iq_a"}.get(actual)
        if self.e4.active:
            field = None
        self.readings.setVisible(bool(self.identity and field))
        if field:
            for (title, number), key in zip(self.live_pair, (REF_KEYS[field], field)):
                name, unit, _ = LIVE[key]
                active = key == REF_KEYS[field] and field in self.edits.applied
                title.setText(("已生效  " if active else "") + f"{name}  /  {unit}")
                title.setToolTip(meaning(key, name))
                value = self.monitor.values[key].text()
                number.setText(value)
                number.setToolTip(meaning(key, name) + f"  ·  {value} {unit}")
        writable = bool(self.identity) and not readonly and (not self.is_an706() or drive or self.identity.get("t11_preview"))
        if not self.e4.active:
            for action in (Action.SELECT, Action.CONFIRM):
                self.actions[action].setVisible(not self.identity or bool(writable and not (drive and running)))
            for action in (Action.ARM, Action.START, Action.SETPOINT, Action.PAUSE):
                item = self.actions[action]
                item.setVisible((not self.identity and action in (Action.ARM, Action.START)) or bool(writable and (item.isEnabled() or
                                     drive and action in (Action.ARM, Action.START) and not running or
                                     drive and running and action in (Action.SETPOINT, Action.PAUSE))))
        required = bool(drive) and mode in (Mode.SPEED, Mode.POSITION, Mode.ALIGNMENT)
        calibrated = bits is not None and bits & 32
        if self.e4.active:
            calibrated = self.e4.calibrated(self.fresh_status(), self.e4.fresh_sample())
        enc = sample.get("qep_feedback_qualified")
        trip = drive and not config_for(self.identity)["values"]["trip_ready"]
        alarm = sample.get("fault")
        protection = ("阈值未配置" if trip else "未知" if alarm is None else
                      "聚合禁止" if alarm & 4 else "不可判定" if not alarm & 8 else "未触发")
        alignment = ("未知" if flags is None else "待确认零点" if not flags & 1 else
                     "待对齐" if mode in (Mode.POSITION, Mode.SPEED) and flags != 3 else "已满足")
        calibration = "未知" if bits is None else "已完成" if calibrated else "待校准"
        if self.e4.active:
            if calibrated:
                calibration = "三相及 CH5 已回读" if self.an706_panel.applied.mask & 16 else "三相已回读"
            if not trip and alarm == 8:
                protection = "已配置" if version_matches(self.identity) else "配套不匹配"
        checks = (("电流校准", calibration),
                  ("编码器反馈", "有效" if enc else "等待反馈" if sample.get("qep_buffer_requested") else "未开启" if sample else "未知"),
                  ("保护条件", protection), ("行程与对齐", alignment))
        for item, (title, text) in zip(self.conditions, checks):
            if self.e4.active and item is self.conditions[3]:
                continue
            if not self.identity:
                text = "—"
            elif readonly or not drive:
                text = "不适用"
            caption = f"{title}        {text}    ›"
            if item.text() != caption:
                item.setText(caption)
        if not self.identity:
            reason = ""
        elif self.an706_panel.operation and self.an706_panel.operation.verb == "stop":
            reason = self.an706_panel.summary.text()
        elif readonly:
            reason = "只读配置 · 可查看反馈和请求 STOP。"
        elif not writable:
            reason = "此工程仅用于反馈测试，外部输出禁止。"
        elif not state:
            reason = "等待控制器最新状态。"
        elif running:
            reason = ""
        elif trip:
            reason = "实测电流、速度保护未配置，禁止启动。"
        elif not selected or target != mode:
            reason = "请选择并提交控制模式。"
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
        if not self.e4.active:
            self.reason.setText(reason)
            self.reason.setVisible(bool(reason))
        if not self.e4.active:
            self.prep_summary.parentWidget().setVisible(self.is_an706() and not readonly)
        adc_status = ("待采样" if not sample else "已校准" if calibrated else
                      "已启用" if sample.get("active_enable", 0) & 7 == 7 else "待配置")
        if self.e4.active and sample and not self.an706_panel.applied:
            adc_status = "待本轮应用" if sample.get("active_enable") else "待配置"
        enc_status = "未知" if not sample else "有效" if enc else "等待" if sample.get("qep_buffer_requested") else "未开启"
        if not self.e4.active:
            self.prep_summary.setText(f"三相{adc_status}  |  编码器{enc_status}")
        self.prep_result.setText(self.an706_panel.summary.text())
        if not self.e4.active:
            self.prep_result.setVisible(self.workspace.height() >= 600 or bool(self.an706_panel.operation))
        if not self.e4.active and not readonly and drive and not running and self.identity:
            self.actions[Action.START].setToolTip(reason)
            self.actions[Action.ARM].setToolTip(reason)
        if self.workspace.height() < 490 and confirmed:
            self.sent_values.hide()
        self.prep_result.setToolTip(self.an706_panel.active.text())
        angle = "对齐未知" if flags is None else "已对齐" if flags & 2 else "未对齐"
        self.e4.refresh()
        if getattr(self.charts, "alignment", None) != angle:
            self.charts.alignment = angle
            self.charts.update_titles()

    def is_an706(self):
        return self.identity.get("hardware_profile") == 3

    def read_visible_diagnostics(self, _index):
        if self.e3.enabled:
            return
        pinned = any(key.startswith("diag.") for key in self.monitor.keys)
        # Relay request and PWM permission in the global strip come from a
        # diagnostic snapshot, independently of drive_status output bits.
        visible = (self.diagnostics.isVisible() or self.device.side.isVisible() or self.watch.isVisible()
                   or self.identity.get("mbdl4_control") and self.isVisible())
        self.diagnostics.poll((visible and not self.isMinimized()) or pinned)

    def send(self, kind, *args):
        if self.e3.enabled:
            if kind == "command" and args[0] == Action.STOP and self.worker:
                self.e3.stop()
            return
        if self.worker is not None and self.identity and not self.disconnecting:
            if self.e4.active and not self.e4.before_send(kind, args):
                return
            if kind == "command":
                action, mode, revision, values, *_ = args
                if action == Action.CAUSE_CLEARED:
                    detail = f"故障码 {values['position_mm']} · 本次故障 #{revision}"
                elif action == Action.RELAY and self.e4.active:
                    detail = "人工判断预充完成，手动请求吸合"
                    self.experiments.ch5_event("relay_request", label="手动请求吸合", revision=revision)
                elif self.e4.active and action in (Action.CLEAR, Action.ARM_MBDL4, Action.CONTACT, Action.PREPARE):
                    detail = "供电准备"
                elif action == Action.LIMIT:
                    detail = f"申请运行上限 {values['speed_mm_s']:g} mm/s"
                elif action == Action.PTP or action in self.loop_boxes:
                    detail = " · ".join(f"{key}={value}" for key, value in values.items())
                elif action == Action.CH5_RELAY:
                    detail = f"人工确认预充 · 三相校准 #{revision}"
                    self.experiments.ch5_event("ch5_manual_request", cal_version=revision)
                else:
                    detail = f"{MODES.get(mode)} · 请求所用版本 #{revision}"
                    if values:
                        detail += " · " + format_values(values)
                self.experiments.log(f"本机提交 · {self.action_name(action)} · {detail}")
            elif kind == "an706-operation":
                if args[1] == "an706-bus" and not self.an706_panel.bind_bus(args[2:]):
                    return
                self.experiments.log(f"本机提交 · {args[1]} #{args[0]} {args[2:]}", pc_only=args[1] == "an706-bus")
            elif kind == "request" and args[0] == "calibration-gains":
                self.experiments.log(f"本机提交 · Q24 {args[1:]}")
            self.worker.submit(kind, *args)

    def action_name(self, action):
        if action in self.loop_boxes:
            return "速度环调参" if action == Action.SPEED_CONFIG else "位置环调参"
        if self.e4.active and action == Action.ARM_MBDL4:
            return "申请运行许可"
        if self.e4.active and action == Action.CLEAR:
            return "申请运行许可 · 解除控制器锁定"
        if action == Action.LAMP:
            return "人工确认灯灭"
        if action in (Action.CH5_ENTER, Action.CH5_RELAY, Action.CH5_EXIT):
            return self.e4.ch5_buttons[action].text()
        if self.e4.active and action in self.actions:
            return self.actions[action].text()
        if self.identity.get("mbdl4_control") and action in DRIVE_ACTIONS:
            return DRIVE_ACTIONS[action]
        return ACTION_NAMES[action]

    def confirmed_selection(self):
        return Selection.confirmed(self.fresh_status(), self.accepted_selection)

    def reference_fields(self, mode):
        fixed = self.e4.active and not self.control.get("e4", {}).get("flags", 0) & 128
        return reference_fields(mode, fixed)

    def draft_values(self, mode):
        return {key: self.refs[key].draft_value() for key in self.reference_fields(mode)}

    def advance_debug(self, action):
        # One operator grant, bound to the exact selection. Only ENABLE can
        # precede its PL readback, so only that step can wait for a status.
        mode, draft = self.e4.debug
        status = self.fresh_status()
        e = status.get("e4", {})
        choice = self.confirmed_selection()
        if (choice and choice.mode == mode and choice.values == draft and self.e4.direct(mode)
                and not self.e4.gate.blocked and not status.get("stop_pending")):
            if action == Action.START and e["target"] == 3 and e["wait"]:
                return
            # update_status has just refreshed the same E4 permissions.
            if (self.actions[action].isEnabled() and self.e4.fresh_sample()
                    and e["target"] == (1 if action == Action.ENABLE else 3)):
                if action == Action.ENABLE:
                    self.e4.debug_revision = choice.revision
                else:
                    self.e4.debug = None
                self.e4.busy = action
                self.send("command", action, mode, choice.revision, {})
                self.e4.refresh()
                return
        self.e4.debug = None
        reason = "状态或反馈过期" if not status or not self.e4.fresh_sample() else "请核对模式、给定及输出回读"
        self.report("调试使能中止 · " + reason)

    def send_action(self, action, *, approved=False, reset_ticket=None, values=None):
        if self.e3.enabled:
            self.send("command", action)
            return
        if self.e4.active:
            if action in (Action.STOP, Action.PAUSE, Action.END):
                self.e4.debug_revision = None
                self.e4.cancel()
            if action != Action.STOP:
                self.e4.refresh()
            # These legacy controls are now internal steps of the E4 output grant.
            if action in (Action.SELECT, Action.CONFIRM, Action.ENABLE, Action.START, Action.ALIGN_START):
                return
            if action != Action.STOP and not self.actions[action].isEnabled():
                return
        elif action in E4_ACTIONS:
            return
        mode = Mode(self.control.get("selected_mode", Mode.IDLE))
        revision = self.control.get("selected_revision", 0)
        values = values or {}
        if action in (Action.SELECT, Action.SETPOINT):
            mode = Mode(self.mode.currentData())
            values = self.draft_values(mode)
        elif action == Action.FINE_PHASE:
            values = {"fine_phase_rad": self.fine.value()}
        if action in (Action.START, Action.SETPOINT, Action.ARM, Action.ALIGN_START, Action.RELAY, Action.ENABLE):
            revision = self.control.get("confirmed_revision", 0)
        elif action in (Action.PTP, Action.CANCEL_PTP):
            mode, revision = Mode.POSITION, self.control["confirmed_revision"]
        if self.e4.active and action in (Action.LIMIT, Action.ARM, Action.RELAY, Action.CLEAR):
            mode, revision = Mode.IDLE, 0
        detail = " · ".join(f"{REFERENCE_LABELS.get(key, key)} {value:g}" for key, value in values.items())
        if self.e4.active:
            prompt = E4_CHECKS.get(action, DRIVE_CHECKS.get(action))
            if action == Action.SERVO:
                mode = Mode(self.mode.currentData())
                if mode == Mode.ALIGNMENT:
                    prompt = "允许输出 PWM 独立对齐？完成后关闭驱动，继电器保持。"
                elif self.e4.direct(mode):
                    prompt = MODES[mode] + " · 固定试验角，不自动对齐。允许按以下给定输出 PWM？\n" + format_values(self.draft_values(mode))
                else:
                    prompt = MODES[mode] + " · " + prompt
            if action not in (Action.ARM, Action.RELAY, Action.ENABLE) and prompt and not approved:
                self.e4.ask(action, prompt)
                return
            if action == Action.ARM:
                self.e4.request_permit()
                self.e4.refresh()
                return
            if action in E4_ACTIONS:
                mode, revision = Mode.IDLE, 0
            if action == Action.SERVO:
                mode = Mode(self.mode.currentData())
                if self.e4.direct(mode):
                    action, values = Action.SELECT, self.draft_values(mode)
                    self.e4.debug = (mode, values)
                    detail = format_values(values)
            if action == Action.PREPARE:
                revision = self.an706_panel.applied.bus_version
            elif action == Action.CAUSE_CLEARED:
                if (not reset_ticket
                        or reset_ticket != self.e4.current_reset_ticket()):
                    self.report("故障确认已过期，请重新核对。")
                    return
                # Action 21 reuses the revision and first scalar for the original epoch and fault.
                fault, revision = reset_ticket
                values = dict(position_mm=fault)
                detail = f"故障码 {fault} · 本次故障 #{revision}"
            self.e4.busy = action
            self.e4.refresh()
        elif self.identity.get("mbdl4_control") and action in DRIVE_CHECKS:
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
        # The reply also calls Edits.begin. Only submission starts a new edit interval.
        if action in (Action.SETPOINT, Action.PTP):
            self.edits.edited_since_submit.clear()
        if action in (Action.SELECT, Action.SETPOINT):
            self.edits.begin(mode, values)
        elif action == Action.PTP:
            self.edits.begin(mode, {k: values[k] for k in ("position_mm", "id_a")})
        if action == Action.STOP:
            self.results.clear()
            self.accepted_selection = None
            self.edits.reset()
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
        panel = self.an706_panel
        check = panel.bus_check
        if check:
            if monotonic() >= panel.operation.deadline:
                panel.tick()
            elif topic in ("sample_gap", "error", "invalid"):
                panel.interrupt_bus("采样中断" if topic == "sample_gap" else "通信异常")
            elif self.disconnecting or check.owner and (check.owner is not self.experiments.pc or check.owner.duration is not None):
                panel.interrupt_bus("记录或连接已中断")
            elif topic in ("sample", "status") and (data.get("boot"), data.get("net_boot")) != check.boots:
                panel.interrupt_bus("启动对变化")
            elif topic == "sample":
                # Do not label stale data or an unwritable sample as a new readback.
                self.expire_live_feedback()
                if self.sample_time is not None and monotonic() - self.sample_time >= self.monitor.stale_seconds:
                    panel.interrupt_bus("采样已过期")
                if getattr(self.trend_file, "error", None):
                    panel.interrupt_bus("趋势写入失败 · 记录不完整")
        if (topic == "traffic" and data["verb"] == "an706-bus"
                or topic == "an706-operation-reply" and data[1] == "an706-bus"):
            if not panel.bus_check or panel.operation.acknowledged or not panel.bus_check.accept(topic, data):
                return
        if self.e4.active:
            self.e4.on_packet(topic, data)
        if topic == "sample" and data.get("loops"):
            data["loops"]["dq_match"] = int(loop_match(data))
            for box in self.loop_boxes.values():
                box.observe(data)
        self.experiments.observe_packet(topic, data)
        self.fault_capture.observe(topic, data)
        if topic == "traffic":
            if data["verb"] == "sample":
                self.sample_time = data["advanced"]
            elif data["verb"] == "diagnostics":
                self.diag_time = data["received"]
            elif data["verb"] in ("status", "drive-heartbeat", "command") and not data["error"]:
                self.status_time = data["received"]
        elif topic == "e3-state":
            self.e3.observe(data)
        elif topic == "e3-result":
            self.e3.result(data)
        elif topic == "waiting":
            if data == E3_BUILD:
                self.show_connection("等待 R5F")
                self.report("接口测试 · 等待双核身份与有效采样，尚未开放操作")
                return
            self.profile_badge.setText("等待反馈" if data == E4_BUILD else
                                       "等待反馈" if data == "mbdl4-e2-1" else "只读")
            self.identity_line.setText("等待 R5F_0 帧推进")
        elif topic == "invalid":
            self.identity_line.setText("A53 · R5F 数据失效")
        elif topic == "frame":
            self.profile_badge.setText("只读")
        elif topic == "connected":
            self.accepted_selection = None
            self.identity = data
            self.link_context.update({k: data[k] for k in ("boot", "net_boot", "tcp_session") if k in data})
            for box in self.loop_boxes.values():
                box.bind()
            if self.tabs.currentWidget() is self.position_page and data.get("e4_schema") not in (8, 9, 10):
                self.tabs.setCurrentWidget(self.live)
            self.show_connection("已连接")
            self.charts.update_hints()
            if data.get("build_id") == E3_BUILD:
                self.e3.switch(True)
                self.refresh_controls()
                return
            if self.e4.active:
                self.e4.reset()
                self.device.bus.setChecked(False)
            self.workspace.tuning.rebuild()
            app_id = data.get("application_id")
            self.an706_panel.set_nominal(app_id in (0x41585206, 0x41585207, 0x41585208, 0x4158520d, APP22_ID, E4_APP),
                                         unified=app_id in (0x41585207, 0x41585208, 0x4158520d, APP22_ID, E4_APP),
                                         t11=app_id in (0x41585208, 0x4158520d, APP22_ID, E4_APP), mbdl4=app_id in (0x4158520d, APP22_ID, E4_APP), e4=self.e4.active)
            self.an706_panel.reset("等待反馈")
            self.trend_flat_adc.setToolTip("查看 CH1–5 原码和 ADC 端名义电压，录制文件列固定，导出时可选精简或展开")
            self.trace_trigger.hide()
            for control in self.trace_buttons.values():
                control.setHidden(self.e4.active)
            if app_id in self.drafts and not self.e4.active:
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
            self.profile_badge.setText("只读" if data.get("read_only") else
                                       "控制预演" if data.get("t11_preview") else
                                       "采样 · 设计为功率禁止" if data["hardware_profile"] == 2 else
                                       "接口测试" if data["hardware_profile"] == 1 else "监测与校准")
            self.profile_badge.setProperty("online", True)
            self.profile_badge.style().unpolish(self.profile_badge)
            self.profile_badge.style().polish(self.profile_badge)
            self.identity_line.setText(f"GEM3 TCP · {data['link_mbps']} Mb/s")
            self.identity_line.setToolTip(
                f"协议 {data['protocol']} · schema {data['schema']} · Profile {data['hardware_profile']}\n"
                f"App 0x{data['application_id']:08X} · PL 0x{data['pl_interface_id']:08X}")
            if self.is_an706():
                self.identity_line.setText("MBDL4 · 实际驱动输出" if app_id in (0x4158520d, APP22_ID, E4_APP) else
                                           "T11 电机控制预演 · 外部输出已关闭" if app_id == 0x41585208 else
                                           "名义参数 + 编码器 · 无功率" if self.an706_panel.unified else
                                           "名义参数 · 无功率" if self.an706_panel.nominal else "设备已连接")
                if app_id in (0x4158520d, APP22_ID, E4_APP):
                    self.profile_badge.setText("实机控制")
                else:
                    self.identity_line.setToolTip("")
                self.monitor.values["position_mm"].setToolTip("本次开启反馈后的相对位移")
                self.monitor.values["speed_mm_s"].setToolTip("反馈连续时的测量速度")
                self.read_visible_diagnostics(self.tabs.currentIndex())
            if data["hardware_profile"] == 2:
                for key in ("position_mm", "speed_mm_s"):
                    self.monitor.values[key].setToolTip("R5 数字反馈 · REAL IO 物理反馈未确认")
            self.report("A53 只读，仅允许 STOP 和断开。" if data.get("read_only") else "")
            if data.get("read_only"):
                self.identity_line.setText("A53_0 通信 · R5F_0 控制 · 只读")
                self.identity_line.setToolTip(data["build_id"] + "\n" + self.identity_line.toolTip())
            elif self.e4.active:
                app = {8: "app22", 9: "app23", 10: "app24"}.get(data.get("e4_schema"), "E4")
                self.profile_badge.setText(f"{app} · 保护已配置" if version_matches(data) else "E4 · 配套待核对")
                self.identity_line.setText("10 kHz 控制 · 约 1 kHz 发布 · PC 约 10 Hz")
                self.identity_line.setToolTip(data["build_id"] + "\n" + self.identity_line.toolTip())
            elif data.get("transport_core") == "A53_0":
                self.profile_badge.setText("实机控制")
                self.identity_line.setText("A53_0 通信 · R5F_0 控制 · 实际驱动输出")
                self.identity_line.setToolTip(data["build_id"] + "\n" + self.identity_line.toolTip())
            else:
                self.identity_line.setText("R5F_0 · " + self.identity_line.text())
            self.records.set_connected(not data.get("read_only"))
            if data.get("e4_schema") in (8, 9, 10) and not data.get("read_only"):
                self.send("request", "trace-status")
            self.refresh_controls()
        elif topic == "status":
            self.update_status(data)
            if self.e4.debug and self.e4.busy is None:
                self.advance_debug(Action.START)
            if self.is_an706():
                self.an706_panel.update_status(data)
        elif topic == "loop_cancelled":
            self.loop_boxes[data].cancel()
        elif topic == "reply":
            action, reply, mode, revision, sent = data
            apply_selection = (self.e4.debug is not None and action == self.e4.busy == Action.SELECT
                               and self.edits.phase == Phase.SENDING and self.edits.attempt == sent)
            matched = self.e4.active and self.e4.busy == action
            if matched:
                self.e4.busy = None
                if (action == Action.ENABLE and reply["decision"]
                        or action == Action.START and not reply["decision"]):
                    self.e4.debug_revision = None
                if reply["decision"] or action == Action.SELECT and not apply_selection:
                    self.e4.debug = None
            self.diagnostics.set_reply(action, reply)
            index = reply["decision"]
            decision = DECISIONS[index] if 0 <= index < len(DECISIONS) else f"未知响应（{index}）"
            set_alert(self.receipt, index != 0)
            if index and action == Action.PAUSE and reply["armed"]:
                decision += "，驱动仍可能输出，请重试暂停或 STOP"
            if index == 6 and self.identity.get("mbdl4_control") and action in DRIVE_CHECKS:
                decision = "等待 PL 采用上一步，请核对输出后重试"
            if action in self.loop_boxes:
                box = self.loop_boxes[action]
                box.reply(reply, decision)
                box.refresh(self.latest or {})
                detail = box.origin() + f"参数版本 {reply['accepted_revision']} · 请求 #{reply['firmware_request_id']}"
                self.experiments.log(f"{self.action_name(action)} · {decision} · {detail}")
            elif action == Action.CAUSE_CLEARED:
                detail = f"原始码 {sent['position_mm']} · 故障 #{revision}"
                self.experiments.log(f"驱动板复位（F_Reset） · {decision} · {detail}")
            elif self.e4.active and action in self.e4.ch5_buttons and (
                    action != Action.CONTACT or reply["e4"]["flags"] & CH5_MODE):
                detail = f"RELCON 逻辑回读 {reply['drive_status'] & 1}"
                if action == Action.CH5_RELAY:
                    detail = f"三相校准 #{revision} · {detail}"
                self.experiments.log(f"{self.action_name(action)} · {decision} · {detail}")
            elif self.e4.active and action not in (Action.SELECT, Action.CONFIRM, Action.START, Action.ALIGN_START,
                                                    Action.SETPOINT, Action.PTP):
                detail = (f"运行上限回读 {reply['e4'].get('v_limit', '—')} mm/s" if action == Action.LIMIT
                          else f"继电器逻辑回读 {reply['drive_status'] & 1}")
                self.experiments.log(f"{self.action_name(action)} · {decision} · {detail}")
            else:
                detail = f"给定 #{reply['accepted_revision'] or '—'}"
                self.experiments.log(f"{self.action_name(action)} · {decision} · {detail}")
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
            if action in (Action.LIMIT, Action.PTP, Action.CANCEL_PTP):
                self.position_page.reply(action, reply, sent, decision)
            elif not index and action in (Action.START, Action.SETPOINT, Action.PAUSE, Action.STOP, Action.END):
                self.position_page.clear_task()
            if action in (Action.SERVO, Action.HALT, Action.PWM_OFF) and not index:
                self.accepted_selection = None
                self.edits.invalid.clear()
                for key, spin in self.refs.items():
                    self.edits.baseline[key] = 0.
                    spin.setValue(0)
                self.position_page.clear_task()
            if action == Action.HALT:
                mode = self.mode.currentData()  # HALT carries IDLE on the wire, retains the active loop.
            rejected = self.edits.reply(action, reply, mode, sent, decision)
            self.restore_rejected_position(rejected)
            self.workspace.tuning.refresh()
            self.receipt.setText(f"{self.action_name(action)} · {decision}\n"
                                 f"控制器请求 #{reply['firmware_request_id']} · {detail}")
            if "ipc_request_id" in reply:
                self.receipt.setToolTip(f"PC #{reply['id']} · 核间 #{reply['ipc_request_id']}")
            else:
                self.receipt.setToolTip("")
            if action != Action.STOP:
                self.report(self.receipt.text().splitlines()[0])
                if not index:
                    self.notice_timeout.start()
            if action == Action.STOP:
                for box in self.loop_boxes.values():
                    box.cancel()
                self.events.append(f"{datetime.now():%H:%M:%S}  {self.receipt.text()}")
            self.update_status(reply)
            if apply_selection and not index:
                # Complete only this click, only for its exact controller revision.
                # Never retry from a poll, reconnect, restored layout or stale reply.
                # The selection receipt identifies this non-actuating operation.
                # A previous poll can age out while Qt redraws the mode plots.
                # The following output steps require fresh feedback.
                self.expire_live_feedback()
                choice = self.accepted_selection
                if (choice and choice.mode == self.mode.currentData()
                        and choice.values == self.draft_values(choice.mode)
                        and not self.edits.invalid.intersection(choice.values)
                        and not self.disconnecting and not self.e4.gate.blocked and self.e4.busy is None
                        and not reply.get("stop_pending") and reply["e4"]["state"] in (3, 4, 5, 8)):
                    self.e4.busy = Action.CONFIRM
                    self.send("command", Action.CONFIRM, choice.mode, choice.revision, {})
                    self.e4.refresh()
                else:
                    self.e4.debug = None
                    self.edits.phase = Phase.UNKNOWN
                    self.edits.detail = "未确认，请检查条件后重新使能"
                    self.e4.refresh()
            elif matched and self.e4.debug and action in (Action.CONFIRM, Action.ENABLE):
                self.advance_debug(Action.ENABLE if action == Action.CONFIRM else Action.START)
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
            self.fault_capture.append(self.timeline)
            if self.live_adc.isVisible():
                self.show_adc()
            self.experiments.sample(data)
            if restarted:
                if self.e4.active:
                    self.e4.interrupt()
                self.edits.reset()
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
                    self.experiments.log(f"{stop.verb} #{stop.ticket} · {self.an706_panel.summary.text()}",
                                         pc_only=stop.verb == "an706-bus")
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
            if "a53_link" in data:
                self.link_context["diagnostics"] = dict(received=self.diag_time, id=data["id"],
                                                        current=data["a53_link"], previous=data["a53_previous_link"])
            result = self.diagnostics.update_snapshot(data, self.diag_time)
            if result:
                self.cal_snapshot.setText(result)
        elif topic == "diagnostic_error":
            self.diagnostics.complete(str(data))
        elif topic == "trace-cancelled":
            self.library.checkpoint(self.library.pending_trace, "STOP 已取消采集请求")
            self.library.pending_trace = None
            self.experiments.trace_pending = False
            self.send("request", "trace-status")
        elif topic == "trace-started":
            if not self.trend_file:
                self.trend_status.clear()
            self.experiments.trace = self.library.pending_trace or Capture(self)
            self.library.pending_trace = None
            self.experiments.trace.capture_id = data
            if self.experiments.trace.evidence:
                self.experiments.trace.evidence.prior_fault = self.fault_capture.key
            self.library.checkpoint(self.experiments.trace, "高速记录中")
        elif topic == "trace":
            self.experiments.trace_response(data)
            self.records.update_trace(data)
            self.update_shared()
        elif topic == "progress":
            self.records.update_progress(*data)
        elif topic == "downloaded":
            self.records.finish_download(data, self.experiments.background_capture
                                         if self.experiments.trace and self.experiments.auto_attempt else None)
            self.experiments.refresh()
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
            self.experiments.log(f"{verb} #{ticket} · {response.get('error', self.an706_panel.summary.text())}",
                                 pc_only=verb == "an706-bus")
        elif topic == "ch5_deferred":
            if self.e4.busy == Action.CH5_RELAY:
                self.e4.busy = None
            self.report(data)
        elif topic == "error":
            # A complete STOP reply can still report failure after TCP succeeded.
            if self.disconnecting and self.e4.active and self.requests[-1].get("action") == Action.STOP:
                last = self.requests[-1]
                last["error"] = last["error"] or data
            self.e4.busy = self.e4.debug = None
            if self.library.pending_trace:
                self.library.checkpoint(self.library.pending_trace, "启动失败")
                self.library.pending_trace = None
            if self.edits.phase in (Phase.SENDING, Phase.SELECTED):
                self.edits.phase = Phase.UNKNOWN
                self.edits.detail = str(data)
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
            # A stale display during debug ENABLE cancels START. Recheck the
            # applied calibration on the next sample. Gaps/errors already
            # invalidated the session in on_packet.
            recovering = self.e4.active and self.e4.debug_revision is not None
            if recovering:
                self.e4.cancel()
            elif self.e4.active:
                self.e4.interrupt()
            self.an706_panel.invalidate_sample(keep_config=recovering)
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
        if getattr(self.trend_file, "error", None):
            self.recording_failed(self.experiments.pc, str(self.trend_file.error))
        if self.e3.enabled:
            self.e3.refresh()
            return
        if self.status_fresh and not self.fresh_status():
            self.refresh_controls()
            self.running.setText("状态已过期，许可和输出未知")
        self.read_visible_diagnostics(None)
        self.expire_live_feedback()
        if self.is_an706():
            self.an706_panel.tick()
            if self.e4.active and self.experiments.pc and self.experiments.pc.evidence:
                check = self.an706_panel.stop_check
                if check and check.result == "unknown" and check.closed:
                    self.experiments.pc.evidence.interrupt_stop("停机回读不完整或超时")
        self.diagnostics.refresh_age()
        # Only fresh samples refreshed the deck and table. Gaps also request a draw.
        # Keep age/expiry updates when paused, on other tabs or between frames.
        drawing = self.redraw and not self.pause_draw.isChecked() and self.tabs.currentIndex() == 0
        if not (self.e4.active and drawing and self.e4.fresh_sample()):
            self.update_shared()

    def update_status(self, status):
        known = self.accepted_selection
        if known and (known.mode != status.get("selected_mode") or known.revision != status.get("selected_revision")):
            self.accepted_selection = None
            self.sent_values.hide()
        self.control = status
        if self.e4.active:
            self.link_context["last_status"] = dict(
                source="drive-heartbeat" if status.get("heartbeat_reply") else
                       "command" if "decision" in status else "status",
                received=self.status_time, observed_at=datetime.now().isoformat(timespec="milliseconds"),
                response=status)
            self.e4.observe(status)
        if not self.status_time:
            self.status_time = monotonic()
        if self.output_unknown and self.fresh_status():
            self.output_unknown = False
            self.update_shared()
        relay = self.e4.active and status["e4"]["flags"] & CH5_MODE and status["e4"]["target"] == 1
        self.records.drive_armed = bool(self.identity.get("mbdl4_control") and (status["armed"] or relay)
                                        and not (self.identity.get("e4_schema") in (8, 9, 10) and ready_download(status)))
        self.records.update_buttons()
        mode = MODES.get(status["selected_mode"], "未知")
        ready = "已确认" if status["selection_confirmed"] else "待确认"
        self.running.setText(
            f"已选 {mode} · {ready}\n给定编号（选择 / 确认 / 下发）"
            f"{status['selected_revision']} / {status['confirmed_revision']} / {status['dispatched_revision']}\n"
            f"运行许可{'已授予' if status['armed'] else '未授予'} · "
            + ("" if status["armed"] else f"输出锁定{'已解除' if status['clear_confirmed'] else '待解除'}")
            + (" · 正在停机" if status['stop_pending'] else ""))
        self.refresh_controls()
        # An interrupted ENABLE owns only this selection. PAUSE uses its
        # normal fresh-feedback permissions and consumes the revision once.
        if self.e4.debug_revision and not self.e4.debug and self.e4.busy is None:
            choice = self.confirmed_selection()
            e = status["e4"]
            if (choice and choice.revision == self.e4.debug_revision and e["state"] == 6
                    and e["target"] == 3 and status["drive_status"] & 127 == 51
                    and self.actions[Action.PAUSE].isEnabled()):
                self.send_action(Action.PAUSE)

    def update_frame(self, sample):
        if self.monitor.received is None:
            self.live_state.setText("在线状态已过期")
            set_alert(self.live_state, False)
            self.frame_receipt.setText("控制读数已过期")
            return
        profile = self.identity.get("hardware_profile")
        if profile == 3:
            fault = sample.get("fault", 0)
            set_alert(self.live_state, bool(fault & 4))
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
        self.charts.follow = not paused
        self.pause_draw.setText("回到实时" if paused else "暂停画面")
        self.pause_draw.setToolTip("已暂停显示，采集与控制继续。点击跟到最新数据。" if paused else "实时跟随 · 暂停只冻结显示")
        if not paused:
            self.history_tag.setText("历史波形")
            self.charts.fault_packet = None
            self.charts.mode_button.setChecked(False)
            self.charts.clear_cursor()
            self.redraw = True

    def draw_trend(self):
        if self.tabs.currentWidget() is self.position_page:
            self.position_page.draw()
        if self.redraw and not self.pause_draw.isChecked() and self.tabs.currentIndex() == 0:
            self.charts.fault_packet = self.fault_capture.packet
            self.charts.show_rows(self.timeline.rows, self.charts.window)
            self.redraw = False

    def show_span(self, seconds):
        combo = self.trend_window
        with QSignalBlocker(combo):
            index = combo.findData(seconds)
            if index < 0:
                index = len(TREND_WINDOWS)
                combo.setItemText(index, f"{seconds:.7g} 秒…")
                combo.setItemData(index, seconds)
            combo.setCurrentIndex(index)
        self.timeline.window = max(max(TREND_WINDOWS), seconds)

    def custom_span(self, index):
        if index == len(TREND_WINDOWS):
            span, ok = QInputDialog.getDouble(self, "自定义时间窗", "显示跨度（秒）",
                                              self.charts.window, 1e-7, 1e14, 7)
            self.show_span(span if ok else self.charts.window)
            self.charts.set_window(self.trend_window.currentData())

    def change_trend_window(self):
        if self.trend_window.currentIndex() != len(TREND_WINDOWS):
            seconds = self.trend_window.currentData()
            self.timeline.window = max(max(TREND_WINDOWS), seconds)
            self.charts.set_window(seconds)

    def choose_trend_file(self):
        self.library.begin("PC 趋势")

    def begin_trend(self, path, writer=None, cap=None):
        if not self.identity or self.disconnecting or self.trend_file is not None:
            return
        try:
            self.trend_file = writer or TrendCsv(path, flat_adc=self.is_an706() and self.trend_flat_adc.isChecked(), e4=self.e4.active)
        except OSError as error:
            self.report(f"无法开始保存趋势：{error}")
            return
        self.experiments.begin_pc(cap or Capture(self))
        self.trend_status.setToolTip(str(path))
        self.trend_status.setText("已记录 0 分 00 秒")
        self.refresh_controls()

    def save_trend_sample(self, sample):
        recording = self.trend_file
        if recording is None:
            return
        try:
            recording.append(sample)
        except OSError as error:
            self.recording_failed(self.experiments.pc, f"趋势 CSV 写入失败：{error}")

    def recording_failed(self, cap, message):
        if cap is self.experiments.pc and cap is not None:
            self.an706_panel.interrupt_bus("写入失败 · 记录不完整")
            if hasattr(cap, "record"):
                cap.record.update(interrupted=True, incomplete=True)
            self.stop_trend()
            self.trend_status.setText("写入中止 · 记录不完整")
        self.report(f"记录不完整 · {message}")

    def refresh_trend_stop(self):
        waiting = self.an706_panel.bus_check is not None
        self.stop_trend_button.setEnabled(self.trend_file is not None and not waiting)
        if self.trend_file:
            self.session_record.setEnabled(not waiting)
        self.stop_trend_button.setToolTip("CH5 正在核对，请等待结果。STOP 和断开仍可用。" if waiting else "")

    def stop_trend(self):
        if self.an706_panel.bus_check:
            self.report("CH5 正在核对，暂不能结束趋势。STOP 和断开仍可用。")
            return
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
            self.report(f"记录不完整 · 趋势 CSV 关闭失败：{error}")
        self.refresh_controls()
