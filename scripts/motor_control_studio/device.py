"""Commissioning workspaces. All reads and actions belong to the Studio session."""

import json
from time import monotonic

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QPlainTextEdit,
    QScrollArea, QSizePolicy, QSplitter, QStackedWidget, QVBoxLayout, QWidget,
)

from scripts.motor_control_client import Action
from .an706_panel import CAL_BUSY
from .ch5 import CH5_MODE
from .diagnostic_values import stop_reason, alignment_text, PEAK_CAPTION, peak_rows
from .telemetry import adc_value, bus_valid, foc_bus_valid
from .e3_variables import values as e3_values
from .parameters import build_label, config_for, matched, version_matches
from .panels import button, label, rows, table
from .style import set_alert

TASKS = ("设备概览", "采样与校准", "编码器", "驱动与保护", "行程与对齐", "高级诊断")
E3_TASKS = ("设备概览", "采样与电流", "编码器反馈", "控制与联锁", "停机与回执", "高级诊断")


def result(value, yes="有效", no="关闭"):
    return "未知" if value is None else yes if value else no


def row(layout, *items, compact=False):
    line = QHBoxLayout()
    for item in items:
        line.addWidget(item)
    if compact:
        line.addStretch()
    layout.addLayout(line)


class Ruler(QWidget):
    """Auto-ranging comparison with a local mark, never a travel limit."""

    distance = None

    def __init__(self):
        super().__init__()
        self.setFixedHeight(66)
        self.setToolTip("相对标记 · 标尺自动缩放，端点不代表机械限位")

    def paintEvent(self, event):
        p = QPainter(self)
        x, y = self.width() // 2, 28
        span = x - 42
        limit = max(1, round(abs(self.distance or 0) * 1.3, 1))
        p.setPen(QColor("#8aa2b5"))
        p.drawLine(x - span, y, x + span, y)
        for i in range(-10, 11):
            pos = x + int(i * span / 10)
            p.drawLine(pos, y - (11 if i % 5 == 0 else 5), pos, y + 3)
            if i % 5 == 0:
                p.drawText(pos-40, y+7, 80, 20, Qt.AlignmentFlag.AlignCenter, f"{limit*i/10:g}")
        if self.distance is not None:
            end = x + round(span * self.distance / limit)
            p.setPen(QColor("#007b74"))
            p.setBrush(QColor("#007b74"))
            p.drawRect(min(x, end), y-2, abs(end-x), 4)
            p.drawEllipse(end-6, y-6, 12, 12)
        p.end()


class Device(QSplitter):
    def __init__(self, window):
        super().__init__()
        self.w = w = window
        self.diag = d = w.diagnostics
        self.e3 = False
        self.setChildrenCollapsible(False)
        self.mark = self.origin = None
        self.buttons = []
        nav = QFrame(objectName="paper")
        nav.setMinimumWidth(190)
        nav.setMaximumWidth(280)
        left = QVBoxLayout(nav)
        left.addWidget(QLabel("设备状态", objectName="sectionTitle"))
        for i, title in enumerate(TASKS):
            item = button(title, lambda _, n=i: self.select(n), "task")
            item.setCheckable(True)
            item.setMinimumHeight(52)
            self.buttons.append(item)
            left.addWidget(item)
        self.peek = button("显示诊断快照  ›", self.arrange, "link")
        self.peek.setCheckable(True)
        left.addWidget(self.peek)
        left.addStretch()
        self.addWidget(nav)
        self.stack = QStackedWidget()
        self.addWidget(self.stack)
        self.stack.setMinimumWidth(365)
        self.stack.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.headings = []
        self.views = {}
        self.pages = [self.page(title, index) for index, title in enumerate(TASKS[:-1])]
        self.stack.addWidget(d)
        self.system_page()
        self.sampling()
        self.encoder()
        self.drive_tools()
        for page in self.pages:
            page.addStretch()
        self.e3_pages()
        self.side = QFrame(objectName="paper")
        self.side.setMinimumWidth(280)
        self.side.setMaximumWidth(360)
        right = QVBoxLayout(self.side)
        right.addWidget(QLabel("诊断快照", objectName="sectionTitle"))
        self.tools = QHBoxLayout()
        right.addLayout(self.tools)
        self.age = label()
        right.addWidget(self.age)
        self.summary = label("", "diagValue")
        self.summary.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.summary.setAlignment(Qt.AlignmentFlag.AlignTop)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.summary)
        right.addWidget(scroll, 1)
        self.copy = button("复制快照", self.copy_snapshot)
        row(right, self.copy, button("完整诊断  ›", lambda: self.select(5)))

        self.addWidget(self.side)
        self.setStretchFactor(1, 1)
        self.setSizes([225, 700, 320])
        saved = w.settings.value("deviceSplit")
        if saved:
            self.restoreState(saved)
        self.splitterMoved.connect(lambda *_: w.settings.setValue("deviceSplit", self.saveState()))
        self.select(self.saved_task())

    def saved_task(self):
        settings = self.w.settings
        if settings.contains("deviceTask"):
            name = settings.value("deviceTask")
            return TASKS.index(name) if name in TASKS else 0
        # Older task indices had no overview and index 4 was the reset tools.
        return (1, 2, 3, 4, 5, 5)[max(0, min(5, int(settings.value("task"))))] if settings.contains("task") else 0

    def system_page(self):
        area = self.pages[0]
        self.connection = label("", "sectionTitle")
        area.addWidget(self.connection)
        self.health = label()
        area.addWidget(self.health)
        area.addWidget(QLabel("系统信息", objectName="sectionTitle"))
        grid = QGridLayout()
        self.system = []
        for i, name in enumerate(("固件构建", "App", "PL", "本地参数", "保护配置", "通信与控制", "采样时基")):
            grid.addWidget(QLabel(name, objectName="metricName"), i, 0)
            value = label("—", "diagValue")
            value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            grid.addWidget(value, i, 1)
            self.system.append(value)
        grid.setHorizontalSpacing(32)
        grid.setVerticalSpacing(12)
        grid.setColumnStretch(1, 1)
        area.addLayout(grid)
        self.show_ids = QCheckBox("显示启动代号、协议、固件版本和参数指纹")
        self.ids = label()
        self.ids.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.ids.hide()
        self.show_ids.toggled.connect(self.ids.setVisible)
        area.addWidget(self.show_ids)
        area.addWidget(self.ids)
        area.addWidget(button("查看参数来源与指纹", lambda: self.w.open_tool(self.w.params), "link"),
                       alignment=Qt.AlignmentFlag.AlignLeft)

    def update_system(self):
        w = self.w
        info = w.identity
        self.connection.setText("  ·  ".join(filter(None, (w.connection_state.text(),
                                w.profile_badge.text() if info else "", f"{w.host.text()}  /  {w.port.value()}" if info else ""))))
        self.health.setText(w.global_state.text() + "   ·   " + w.workspace.drive.fault.text()
                            if info else "连接后可核对设备身份、故障输入和版本。")
        revision = "版本匹配" if version_matches(info) else "版本不匹配，请核对工作区" if "params" in info else "未核对"
        power = ("禁止驱动 · trip_ready = false" if info.get("trip_ready") is False else
                 "配套未核实" if w.e4.active and not version_matches(info) else
                 "保护已配置 · trip_ready = true" if info.get("trip_ready") else
                 "只读" if info.get("read_only") else "—")
        build = info.get("build_id", "—")
        if w.e4.active:
            build = f"{build_label(info)} · {build}"
        fields = (build, *[f"0x{info[k]:08X}" if k in info else "—"
                  for k in ("application_id", "pl_interface_id")], revision, power,
                  "  /  ".join(str(info.get(k, "—")) for k in ("transport_core", "control_core")),
                  "控制 10 kHz · 发布约 1 kHz · PC 趋势约 10 Hz" if w.e4.active else "—")
        keys = ("boot", "net_boot", "protocol", "schema", "e4_schema", "params", "pl_hash", "protection_source",
                "a53_commit", "r5_commit", "e4_abi", "u_q24", "trip_q24")
        self.ids.setText("\n".join(f"{k}   {info[k]}" for k in keys if k in info) or "—")
        for label_, text in zip(self.system, fields):
            label_.setText(text)

    def page(self, title, wave=None):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QFrame(objectName="paper")
        area = QVBoxLayout(body)
        area.setContentsMargins(20, 16, 20, 14)
        area.setSpacing(14)
        header = QHBoxLayout()
        heading = QLabel(title, objectName="title")
        self.headings.append(heading)
        header.addWidget(heading)
        header.addStretch()
        if wave is not None:
            header.addWidget(button("查看波形  ›", lambda: self.w.show_wave(wave), "link"))
        area.addLayout(header)
        scroll.setWidget(body)
        self.stack.addWidget(scroll)
        self.views[area] = scroll
        return area

    def select(self, index):
        # E3 shares ADC, encoder and drive pages but has no alignment or motion tools.
        if self.e3:
            self.stack.setCurrentWidget(self.views[self.e3_sections[index]])
        else:
            self.stack.setCurrentIndex(index)
        for i, item in enumerate(self.buttons):
            item.setChecked(index == i)
        if not self.e3:
            self.w.settings.setValue("deviceTask", TASKS[index])
        self.arrange()
        self.refresh()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()

    def arrange(self):
        if not hasattr(self, "side"):
            return
        full = self.stack.currentWidget() is self.diag or (self.e3 and self.buttons[5].isChecked())
        self.peek.setVisible(not full and self.width() >= 1000)
        self.peek.setText("收起诊断快照  ‹" if self.peek.isChecked() else "显示诊断快照  ›")
        self.side.setVisible(not full and self.width() >= 1000 and self.peek.isChecked())
        compact = self.height() < 510
        for item in self.buttons:
            item.setMinimumHeight(38 if compact else 55)
        for area in (self.e3_sections if self.e3 else self.pages):
            area.setSpacing(4 if compact else 13)
        self.ruler.setFixedHeight(56 if compact else 72)
        if self.e3:
            return
        toolbar = self.diag.controls if full else self.tools
        if toolbar.indexOf(self.diag.read) < 0:
            for i, item in enumerate((self.diag.period, self.diag.freeze, self.diag.read)):
                toolbar.insertWidget(i, item)
                item.show()

    def sampling(self):
        page = self.pages[1]
        self.sample_status = label()
        page.addWidget(self.sample_status)
        self.adc = QWidget()
        self.adc.setMaximumWidth(1000)
        self.w.an706_panel.setMaximumWidth(1000)
        grid = QGridLayout(self.adc)
        grid.setHorizontalSpacing(22)
        grid.setContentsMargins(0, 0, 0, 0)
        for i, text in enumerate(("通道", "原码 / count", "当前零偏 / count", "换算值", "状态")):
            heading = QLabel(text, objectName="metricName")
            if i in (1, 2, 3):
                heading.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            grid.addWidget(heading, 0, i)
        self.cells = []
        for i, name in enumerate(("CH1  ia", "CH2  ib", "CH3  ic", "CH4  idc · 选用", "CH5  Udc"), 1):
            cells = [QLabel(text, objectName="diagValue") for text in (name, "—", "—", "—", "—")]
            for j, cell in enumerate(cells):
                if j in (1, 2, 3):
                    cell.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                grid.addWidget(cell, i, j)
            self.cells.append(cells)
        page.addWidget(self.adc)
        self.voltage = label()
        page.addWidget(self.voltage)
        self.bus = QCheckBox("采样详情与可选通道设置")
        self.source = label()
        page.addWidget(self.bus)
        page.addWidget(self.source)
        page.addWidget(self.w.an706_panel)
        # Preview and read-only history are also available without a controller.
        self.w.an706_panel.bus.studio = self.w
        page.addWidget(self.w.an706_panel.bus)
        page.addWidget(self.w.legacy_setup)
        self.bus.toggled.connect(self.show_bus)
        self.show_bus(False)

    def show_bus(self, show):
        self.source.setVisible(show)
        form = self.w.an706_panel.layout()
        for i in (4, 5):
            for j in range(4):
                form.itemAtPosition(i, j).widget().setVisible(show and not (self.w.an706_panel.e4 and i == 5))

    def encoder(self):
        page = self.pages[2]
        self.direction = label("", "sectionTitle")
        self.direction.setWordWrap(False)
        status = QHBoxLayout()
        status.addWidget(self.direction)
        self.monitor_button = button("调整监视栏", lambda: self.w.open_tool(self.w.watch))
        status.addWidget(self.monitor_button)
        status.addStretch()
        page.addLayout(status)
        self.feedback = self.w.an706_panel.feedback
        page.addWidget(self.feedback)
        self.metrics = []
        line = QHBoxLayout()
        for title in ("x_rel / mm", "v / mm/s", "QEP / count", "θe / rad"):
            card = QFrame(objectName="instrument")
            block = QVBoxLayout(card)
            block.setContentsMargins(15, 10, 15, 10)
            block.addWidget(QLabel(title, objectName="metricName"), alignment=Qt.AlignmentFlag.AlignRight)
            value = QLabel("—", objectName="metric")
            value.setMinimumWidth(106)
            value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            block.addWidget(value)
            self.metrics.append(value)
            line.addWidget(card, 1)
        page.addLayout(line)
        self.delta = label("", "sectionTitle")
        self.delta.setWordWrap(False)
        self.ruler = Ruler()
        self.mark_button = button("标记当前位置", self.mark_here)
        comparison = QFrame(objectName="comparison")
        compare = QVBoxLayout(comparison)
        compare.setContentsMargins(15, 10, 15, 10)
        row(compare, self.delta, self.mark_button, compact=True)
        compare.addWidget(self.ruler)
        compare.addWidget(label("相对位移 / mm　·　标尺自动缩放，标记仅作本机对照，不改变机械零点。"))
        page.addWidget(comparison)
        self.observation = label("", "warning")
        page.addWidget(self.observation)

        self.signal = QWidget()
        diagnostics = QGridLayout(self.signal)
        diagnostics.setContentsMargins(0, 8, 0, 8)
        diagnostics.setHorizontalSpacing(20)
        diagnostics.setVerticalSpacing(10)
        self.signal_values = []
        for i, title in enumerate(("共享缓冲请求", "接收器", "Z 标记", "电角度基准", "计数比例", "非法跳变（快照）")):
            r, col = divmod(i, 3)
            diagnostics.addWidget(QLabel(title, objectName="metricName"), 2*r, col)
            value = QLabel("—", objectName="diagValue")
            diagnostics.addWidget(value, 2*r+1, col)
            diagnostics.setColumnStretch(col, 1)
            self.signal_values.append(value)
        self.signal_stamp = label()
        diagnostics.addWidget(self.signal_stamp, 4, 0, 1, 3)
        page.addWidget(self.signal)
        self.feedback_result = label()
        self.w.an706_panel.qep.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.encoder_actions = QWidget()
        layout = QHBoxLayout(self.encoder_actions)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.feedback_result)
        page.addWidget(self.encoder_actions)

    def mark_here(self):
        if self.e3 and not self.w.e3.fresh:
            return
        if self.w.monitor.received and monotonic() - self.w.monitor.received < .75:
            self.mark = self.w.latest.get("position_mm")
            sample = self.w.latest
            if sample.get("qep_count") is not None:
                self.origin = sample.get("qep_feedback_epoch"), sample["qep_count"], monotonic()
            self.refresh()

    def drive_tools(self):
        w = self.w
        actions = w.actions
        page = self.pages[3]
        self.protection = label("", "warning")
        self.inputs = label()
        page.addWidget(self.protection)
        page.addWidget(self.inputs)
        output = QGridLayout()
        output.setVerticalSpacing(14)
        self.request_heading = QLabel("控制请求（快照）", objectName="metricName")
        for col, text in enumerate(("信号", "", "逻辑读回", "物理实测")):
            output.addWidget(self.request_heading if col == 1 else QLabel(text, objectName="metricName"), 0, col)
        self.outputs = []
        for i, name in enumerate(("继电器", "驱动使能", "PWM"), 1):
            cells = [QLabel(text, objectName="diagValue") for text in (name, "—", "—", "未测")]
            for col, item in enumerate(cells):
                output.addWidget(item, i, col)
            self.outputs.append(cells)
        self.reset_cells = [QLabel(t, objectName="diagValue") for t in ("F_Reset", "—", "—", "未测")]
        for col, cell in enumerate(self.reset_cells):
            output.addWidget(cell, 4, col)
            cell.hide()
        page.addLayout(output)
        self.output_stamp = label()
        page.addWidget(self.output_stamp)
        self.raw_logic = QCheckBox("逻辑读回详情")
        page.addWidget(self.raw_logic)
        page.addWidget(w.drive_line)
        self.raw_logic.toggled.connect(self.refresh)
        self.drive_actions = label("硬件请求见窗口左上方，触点和端子状态须独立核实。")
        page.addWidget(self.drive_actions)
        self.drive_reason = label()
        page.addWidget(self.drive_reason)
        travel = self.pages[4]
        travel.addWidget(label("相对位置从本次连续有效反馈的起点算起。确认行程零点用于核实机械基准，初始对齐另建电角度基准。"))
        self.travel = label("", "sectionTitle")
        travel.addWidget(self.travel)
        self.alignment_evidence = label("", "diagValue")
        self.alignment_evidence.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        travel.addWidget(self.alignment_evidence)
        travel.addWidget(label("仅在已核实机械零点、行程余量及独立限位后确认。对齐可能产生电流和运动。", "warning"))
        row(travel, actions[Action.REFERENCE], compact=True)
        row(travel, button("返回实时控制选择模式", lambda: w.tabs.setCurrentIndex(0)), compact=True)
        self.capabilities = label()
        travel.addWidget(self.capabilities)
        self.peak_info = label(PEAK_CAPTION, "sectionTitle")
        self.peak_table = table(("阶段", "峰值 v (mm/s)", "采样号", "超速保护"))
        self.peak_table.verticalHeader().setDefaultSectionSize(24)
        self.peak_table.setMinimumHeight(240)
        travel.addWidget(self.peak_info)
        travel.addWidget(self.peak_table)
        self.last_peaks = None
        row(travel, actions[Action.ALIGN_RESET], w.fine, actions[Action.FINE_PHASE], compact=True)
        row(page, actions[Action.DRIVER_RESET], compact=True)
        self.advanced_control = QCheckBox("控制器高级操作")
        self.diag.layout().addWidget(self.advanced_control)
        self.pi = actions[Action.PI_RESET]
        self.pi.setToolTip("只重置电流环积分状态，不清除锁存或复位对齐。")
        self.diag.layout().addWidget(self.pi, alignment=Qt.AlignmentFlag.AlignLeft)
        self.pi.hide()
        self.advanced_control.toggled.connect(self.pi.setVisible)

    def refresh(self):
        w, d = self.w, self.diag
        if self.e3:
            self.refresh_e3()
            return
        sample = w.e4.fresh_sample() if w.e4.active else w.latest if w.monitor.received is not None else {}
        control = w.fresh_status()
        bits = control.get("drive_status")
        drive = bool(w.identity.get("mbdl4_control"))
        readonly = w.identity.get("read_only")
        requested = sample.get("qep_buffer_requested")
        qualified = sample.get("qep_feedback_qualified")
        cal = result(bits & 32 if bits is not None else sample.get("adc_quality", 0) & (1 << 17),
                     "零点已校准", "待校准") if sample else "等待读数"
        if w.e4.active:
            cal = result(w.e4.calibrated(control, sample), "三相已校准", "待校准") if sample and control else "等待读数"
        enc = result(requested, "反馈有效" if qualified else "等待有效帧", "反馈未开启")
        flags = control.get("position_flags")
        align = result(None if flags is None else flags & 2, "已对齐", "未对齐")
        trip = drive and not config_for(w.identity)["values"]["trip_ready"]
        self.update_system()
        writable = bool(w.identity and not readonly and (drive or w.identity.get("t11_preview") or w.identity.get("hardware_profile") == 1))
        self.advanced_control.setVisible(writable)
        if not writable:
            self.advanced_control.setChecked(False)
        w.actions[Action.ALIGN_RESET].setVisible(writable)
        labels = (w.connection_state.text(), cal, enc, w.workspace.drive.fault.text(), align,
                  "历史" if d.historical else "已冻结" if d.freeze.isChecked() else "查看详情")
        for item, name, status in zip(self.buttons, TASKS, labels):
            item.setText(f"{name}\n{status}" if (w.identity or d.historical) and self.height() >= 510 else name)
        self.copy.setEnabled(bool(d.snapshot))
        self.age.setText(d.stamp.text())
        details = []
        if d.snapshot:
            keys = (("inhibit_latch",), ("an706_adc", "frozen_frame"), ("ctrl_request", "receiver_ready", "qep_count", "illegal"),
                    ("r5_reference", "stop_reason"), ("encoder_angle", "foc_angle"), ())[self.stack.currentIndex()]
            for k in (*keys, "erri", "erru", "pwm_permission"):
                if not d.fields[k].isHidden():
                    details.append(f"{d.names[k]}   {d.fields[k].text()}")
            for k in ("irq_frames", "exact_ack_count", "overruns"):
                if k in d.counter_cells:
                    total, delta = d.counter_cells[k]
                    details.append(f"{d.names[k]}    {delta.text()}    累计 {total.text()}")
        self.summary.setText("\n\n".join(details) if details else "等待诊断快照")
        self.summary.setMinimumHeight(self.summary.heightForWidth(max(238, self.side.width()-30)))
        self.refresh_adc(sample, cal)
        self.update_encoder(sample, requested, qualified, enc, align)
        self.protection.setText("实测电流、速度保护未配置，禁止启动。可继续查看有资格的反馈。" if trip else
                                "控制器保护以当前回读为准 · 物理状态未测")
        fault = sample.get("measurement_fault" if w.e4.active else "fault")
        valid = fault is not None and (bool(requested and fault in (8, 13, 14, 15)) if w.is_an706() else bool(sample.get("groups", 0) & 1))
        def line(bit):
            return result(fault & bit, "低", "高") if valid else "无效"
        reason = stop_reason(sample["stop_reason"]) if "stop_reason" in sample else "未知"
        self.inputs.setText(f"ERRI  {line(1)}      ERRU  {line(2)}      {w.workspace.drive.fault.text()}\n最近停机原因    {reason}")
        for cells, (flag, mask) in zip(self.outputs, ((16, 1), (32, 2), (2, 8))):
            req = d.snapshot["rt_drive_flags"] & flag if d.snapshot and d.snapshot["status"] & 64 else None
            cells[1].setText(result(req, "请求", "关闭"))
            cells[2].setText(result(bits & mask if bits is not None else None))
        self.output_stamp.setText(d.stamp.text())
        for cell in self.reset_cells:
            cell.setVisible(w.e4.active)
        if w.e4.active:
            from .e4 import RESET_PL, RESET_SPENT, first_fault
            e = control.get("e4", {})
            self.inputs.setText(self.inputs.text() + "\n" + (first_fault(e) if e else "首故障未知"))
            f = e.get("flags", 0)
            self.reset_cells[1].setText("历史确认" if e.get("state") == 0 and f & RESET_PL else
                                        "PL 已确认" if f & RESET_PL else "未确认" if f & RESET_SPENT else
                                        "未发出" if e else "未知")
            self.reset_cells[2].setText(result(None if bits is None else bits & 64, "低 · 有效", "高"))
            for i, cells in enumerate(self.outputs):
                cells[1].setText(result(e["target"] & (1 << i) if e else None, "请求", "关闭"))
            self.output_stamp.setText(f"R5F 帧 {control.get('r5_frame', '未知')} · 触点及外部输出待现场确认")
        self.request_heading.setText("控制器请求" if w.e4.active else "控制请求（快照）")
        self.raw_logic.setVisible(drive)
        w.drive_line.setVisible(drive and self.raw_logic.isChecked() and bits is not None)
        self.drive_reason.setText("只读配置 · 不允许写入" if readonly else "" if trip else
                                  "需运行许可，并依次核对各步独立回读。" if drive else
                                  "仅显示当前工程支持的操作。")
        zero = result(None if flags is None else flags & 1, "已确认", "未确认")
        limits = config_for(w.identity)["values"]
        travel = f"软限位 ±{limits['x_soft']} mm　故障边界 ±{limits['x_hard']} mm" if matched(w.identity) else "行程参数尚未核对"
        evidence = control.get("e4", {})
        # The session's fresh sample can supply measurements, never control state.
        if control.get("heartbeat_reply") and "speed_peaks" not in evidence:
            measured = sample.get("e4", {})
            if (all(measured.get(k) == evidence.get(k) for k in ("cal_version", "angle_switched"))
                    and measured.get("align_frames", 0) <= evidence.get("align_frames", 0)):
                fields = ("probe", "speed_peaks", "hold_count", "drop_count", "hold_position_mm",
                          "drop_position_mm", "hold_speed_um_s", "drop_speed_um_s")
                evidence = {k: measured[k] for k in fields if k in measured} | evidence
        if w.identity.get("e4_schema") == 10:
            evidence = {"probe": None, **evidence}
        peaks = evidence.get("speed_peaks")
        self.peak_info.setVisible(bool(peaks))
        self.peak_table.setVisible(bool(peaks))
        if peaks != self.last_peaks:
            self.last_peaks = peaks
            rows(self.peak_table, list(peak_rows(evidence)))
            self.peak_table.setMinimumHeight(min(440, 44 + 25 * self.peak_table.rowCount()))
        self.alignment_evidence.setVisible(w.e4.active)
        if w.e4.active:
            self.alignment_evidence.setText(alignment_text(
                dict(evidence, firmware_commit=w.identity.get("firmware_commit")), sample))
        self.travel.setText(f"行程零点  {zero}      初始对齐  {align}\n{travel}")
        self.capabilities.setText("驱动 F_Reset 与软件清锁存独立，见实时控制。微调不可用。" if w.e4.active else
                                  "当前配置不支持驱动复位和手动相位微调。" if drive or readonly else "仅可使用当前工程允许的工具。")

    def refresh_adc(self, sample, cal):
        w = self.w
        active = sample.get("active_enable", 0)
        self.adc.setVisible(w.is_an706())
        self.bus.setVisible(w.is_an706())
        self.voltage.setVisible(w.e4.active and bool(sample))
        form = w.an706_panel.bus
        form.setVisible(w.e4.active or not w.identity)
        if not w.identity:
            form.readback.setText("设备未连接 · 仅离线预览")
        if w.e4.active:
            self.show_bus(self.bus.isChecked())
            lane = (sample.get("adc_lanes") or [{}]*5)[4]
            valid = bus_valid(sample)
            value = ("未知" if not sample else "未标定" if not active & 16 else "当前无效" if not valid
                     else f"{sample['vdc_v']:.5f} V · 有效")
            cfg = w.an706_panel.applied
            if active & 16:
                if cfg and cfg.bus_version and cfg.matches(sample):
                    value = "已标定 · " + value if valid else "配置已回读 · 当前电压无效"
                else:
                    value = "本轮待核 · " + value
            form.readback.setText(value + " · FOC " + result(foc_bus_valid(sample), "有资格", "无资格") +
                                  " · PWM 参考 " + result(sample.get("reference_permitted"), "已允许", "未允许"))
            form.actual.setText(f"设备回读 · 活动 / 采样 #{lane.get('active_version','—')} / "
                                f"{lane.get('sample_version','—')} · B16 {lane.get('bias_q16','—')} · "
                                f"G24 {(sample.get('e4') or {}).get('bus_gain_q24','—')} · "
                                f"采样号 {sample.get('sample_id','—')} · 掩码 {sample.get('active_enable','—')}")
        self.source.setVisible(w.is_an706() and self.bus.isChecked())
        gain_source = "CH5 生效增益见设备回读，其余为本机参数" if w.e4.active else "增益为本机提交值或草稿，无固件回读"
        self.source.setText(f"参数来源  {sample.get('gain_source', '未知')} · {gain_source}。ADC 引脚电压不是母线电压。")
        self.sample_status.setText(f"原码  {result(sample.get('raw_valid'), '有效', '无效')}    ·    {cal}    ·    零流采集 {sample.get('cal_samples', '—')} / 1024"
                                   if w.is_an706() else "—" if not w.identity else "双通道采样与校准")
        if w.e4.active and sample:
            control = w.fresh_status()
            status = control.get("e4", {})
            count = sample.get("cal_samples")
            if status.get("state") == 2 and sample.get("adc_quality", 0) & CAL_BUSY:
                self.sample_status.setText(f"三相零偏校准中 · 本轮 {count} / 1024 点")
            elif not w.e4.calibrated(control, sample):
                if not status or status["flags"] & 2:
                    message = f"本轮待核 · PL 回读 {count} 点" if count else "本轮待核"
                else:
                    message = f"本轮未校准 · PL 历史 {count} 点" if count else "本轮未校准"
                self.sample_status.setText(f"{message} · 掩码 {active}\n{w.reason.text()}")
            raw = adc_value(sample, "adc_ch5_input_v")
            voltage = f"{raw:.6f} V" if raw is not None else "无效"
            foc = result(foc_bus_valid(sample), "合格", "无资格")
            charge = result(status["flags"] & 32 if status else None, "已人工确认", "未确认")
            if status.get("flags", 0) & CH5_MODE:
                charge = result(status["flags"] & 32, "人工许可已生效", "人工许可未生效")
            self.voltage.setText(f"CH5 ADC 端名义电压 {voltage}   ·   FOC 电压{foc}   ·   预充{charge}   ·   PL 时间 {sample['tick']/50_000_000:.6f} s")
            versions = "   ".join(f"{lane.get('active_version', '—')}/{lane.get('sample_version', '—')}"
                                  for lane in sample["adc_lanes"])
            self.source.setText(f"采样 tick {sample['tick']} · 掩码 {active} · 活动/采样版本 {versions}\n"
                                f"增益来源 {sample.get('gain_source', '未知')} · 精确增益与 Q16 零偏见悬停")
        for index, (cells, key) in enumerate(zip(self.cells, ("ia_a", "ib_a", "ic_a", "idc_a", "vdc_v"))):
            lanes = sample.get("adc_lanes", ())
            lane = lanes[index] if index < len(lanes) else {}
            converted = w.monitor.values[key].text() if sample or not self.e3 else "—"
            if w.e4.active:
                if not (active & (1 << index) and sample.get("raw_valid") and
                        lane.get("active_version") == lane.get("sample_version") != 0):
                    converted = "—"
                if index == 4 and not bus_valid(sample):
                    converted = "—"
            cells[1].setText(str(lane.get("raw", "—")) if sample.get("raw_valid") else "—")
            cells[2].setText(f"{lane['bias_q16']/65536:.4f}" if "bias_q16" in lane and active & (1<<index) else "—")
            cells[3].setText(converted if converted == "—" else converted + (" V" if index == 4 else " A"))
            cells[4].setText("未知" if not sample else "未换算" if not active & (1<<index) else
                             "有效" if converted != "—" else "无效")
            if w.e4.active and sample:
                if index == 4 and not active & 16:
                    cells[4].setText("未标定")
                elif active & (1 << index):
                    cells[4].setText("旧值待核" if not w.an706_panel.applied else cells[4].text())
            cells[2].setToolTip(f"Q16  {lane.get('bias_q16', '—')}")

    def update_encoder(self, sample, requested, qualified, enc, align):
        w, d = self.w, self.diag
        for metric, key in zip(self.metrics, ("position_mm", "speed_mm_s", "qep_count", "encoder_angle_rad")):
            metric.setText(w.monitor.values[key].text() if sample or not self.e3 else "—")
        position = sample.get("position_mm") if sample.get("position_valid") and qualified and requested else None
        op = w.an706_panel.operation
        if op is not None and op.verb == "stop":
            position = None
            qualified = False
        speed = sample.get("speed_mm_s") if qualified and requested and sample.get("speed_valid") else None
        direction = "未知" if speed is None else "正向" if speed > 0 else "反向" if speed < 0 else "零速"
        self.direction.setVisible(bool(w.identity))
        self.direction.setText(f"{enc}    ·    速度方向 {direction}")
        self.mark_button.setEnabled(position is not None)
        epoch = sample.get("qep_feedback_epoch")
        count = sample.get("qep_count") if qualified and requested else None
        if count is None:
            self.origin = self.mark = None
        elif not self.origin or self.origin[0] != epoch:
            self.origin = epoch, count, monotonic()
            self.mark = None
        distance = position - self.mark if position is not None and self.mark is not None else None
        self.ruler.distance = distance
        self.ruler.update()
        self.delta.setText("位移对照    ·    尚未标记" if distance is None else f"相对标记    {distance:+.4f} mm")
        receiver = result(sample.get("qep_receiver_ready"), "数字就绪", "未就绪")
        z = result(sample.get("z_seen") if qualified else None, "已见", "未见")
        illegal = "无快照" if self.e3 else d.fields["illegal"].text()
        scale = f"{config_for(w.identity)['values']['nm_count']} nm/count" if matched(w.identity) else "比例待核对"
        self.signal.setVisible(bool(w.identity))
        for cell, value in zip(self.signal_values, (result(requested), receiver, z, align, scale, illegal)):
            cell.setText(value)
        self.signal_stamp.setText("" if self.e3 else d.stamp.text())
        if self.e3:
            self.observation.setText("共享缓冲关闭时编码器反馈无效。只在单项操作期间采集，方向和比例须独立核实。")
            self.observation.show()
            return
        if self.origin:
            delta = count - self.origin[1]
            direction = "正向" if delta > 0 else "反向" if delta < 0 else "无净变化"
            note = f"观察 {monotonic()-self.origin[2]:.1f} s    计数差 {delta:+d} · {direction}    "
            note += "若已移动却计数不变，请核对信号和缓冲。" if not delta else "请独立核对方向、比例与零点。"
        else:
            note = "开启反馈会同时请求控制输出和反馈输入共享缓冲，须核对当前隔离条件。"
        self.observation.setText(note)
        self.observation.setVisible(bool(w.identity))
        last = d.last_feedback_reply
        receipt = f"最近反馈回执  {last['time'][11:]}  {last['request']}" if last else "本次暂无反馈回执"
        if w.identity.get("read_only"):
            receipt = "只读配置 · 不可主动开启共享缓冲"
        self.feedback_result.setToolTip(receipt)
        self.feedback_result.setText(w.an706_panel.summary.text())
        self.feedback_result.setVisible(bool(w.identity and w.an706_panel.summary.text()))

    def e3_pages(self):
        w = self.w
        page = self.page(E3_TASKS[0])
        self.overview = []
        cards = QGridLayout()
        for i, title in enumerate(("双核连接", "实时采样", "逻辑输出", "PWM_EN")):
            card = QFrame(objectName="instrument")
            box = QVBoxLayout(card)
            box.addWidget(QLabel(title, objectName="metricName"))
            value = label("", "sectionTitle")
            self.overview.append(value)
            box.addWidget(value)
            cards.addWidget(card, *divmod(i, 2))
        page.addLayout(cards)
        self.safety = label("", "detail")
        page.addWidget(self.safety)
        page.addWidget(QLabel("控制与联锁", objectName="sectionTitle"))
        self.interlock = label("", "diagValue")
        page.addWidget(self.interlock)
        page.addWidget(QLabel("STOP 与撤销", objectName="sectionTitle"))
        self.stopped = label("", "detail")
        page.addWidget(self.stopped)
        page.addWidget(label("待现场核实  ·  共享缓冲切换、六路 PWM 禁止、接口电平与驱动响应。"
                             "短脉冲须用外部仪器核对，控制器回执仅供比对。", "warning"))
        row(page, button("控制与联锁  ›", lambda: self.select(3), "link"),
            button("回看与填写实测  ›", w.open_e3_history, "link"), compact=True)
        page.addStretch()

        events = self.page(E3_TASKS[4])
        self.last_result = label("", "sectionTitle")
        events.addWidget(self.last_result)
        self.receipts = QPlainTextEdit(readOnly=True)
        events.addWidget(self.receipts, 1)
        events.addWidget(button("打开实验记录  ›", w.open_e3_history, "link"))

        advanced = self.page(E3_TASKS[5])
        advanced.addWidget(label("展开时保留当前快照，便于复制。更新快照只读取本机缓存。"))
        self.expand_raw = QCheckBox("显示原始数据")
        self.raw = QPlainTextEdit(readOnly=True)
        self.raw.hide()
        self.expand_raw.toggled.connect(self.show_raw)
        self.raw_refresh = button("更新快照", self.capture)
        self.raw_copy = button("复制快照", self.copy_snapshot)
        row(advanced, self.expand_raw, self.raw_refresh, self.raw_copy, compact=True)
        advanced.addWidget(self.raw, 1)
        self.show_raw(False)
        self.e3_sections = (page, *self.pages[1:4], events, advanced)

    def set_e3(self, active):
        self.e3 = active
        for widget in (self.encoder_actions, self.feedback,
                       self.drive_actions, self.diag.period, self.diag.freeze, self.diag.read):
            widget.setVisible(not active)
        self.request_heading.setText("上次软件请求" if active else "控制请求（快照）")
        for cell in self.reset_cells:
            cell.setVisible(active)
        for cells in (*self.outputs, self.reset_cells):
            cells[3].setText("另行核实" if active else "未测")
        self.headings[1].setText(E3_TASKS[1] if active else TASKS[1])
        self.headings[3].setText(E3_TASKS[3] if active else TASKS[3])
        self.expand_raw.setChecked(False)
        self.raw.clear()
        self.receipts.clear()
        self.select(0 if active else self.saved_task())

    def show_raw(self, expanded):
        self.raw.setVisible(expanded)
        self.raw_refresh.setEnabled(expanded)
        self.raw_copy.setEnabled(expanded)
        if expanded:
            self.capture()

    def capture(self):
        w, panel = self.w, self.w.e3
        ids = w.identity
        snapshot = dict(version=ids, fresh=panel.fresh, status=w.control,
                        sample=panel.row if panel.last else None, last_session=panel.rows,
                        recent_requests=list(w.requests)[-40:])
        self.raw.setPlainText(
            f"App 0x{ids['application_id']:08X}   PL 0x{ids['pl_interface_id']:08X}\n" +
            json.dumps(snapshot, ensure_ascii=False, indent=2))

    def copy_snapshot(self):
        if not self.e3:
            self.diag.copy_snapshot()
            return
        text = self.raw.toPlainText() if self.buttons[5].isChecked() else self.summary.text()
        QApplication.clipboard().setText(text)

    def refresh_e3(self):
        w, panel = self.w, self.w.e3
        fresh = panel.fresh
        sample = w.latest if fresh else {}
        v = e3_values(panel, w.control)
        ready = fresh and not panel.block
        condition = ("操作中" if panel.busy else "未知" if not fresh else
                     "初态异常" if panel.block else "三项空闲")
        live = ("采样推进" if fresh else "等待新帧" if panel.busy or not panel.last else "未知")
        requested = sample.get("qep_buffer_requested")
        qualified = sample.get("qep_feedback_qualified")
        if w.e4.active:
            cal = result(control["e4"]["flags"] & 2, "三相已校准", "待校准") if sample and control else "等待读数"
        enc = result(requested, "反馈有效" if qualified else "等待有效帧", "反馈未开启")
        receipts = [r for r in panel.rows if "decision" in r]
        stop = next((r for r in reversed(receipts) if r["event"] in ("command", "e3-revoke")), None)
        if stop:
            kind = "STOP" if stop["event"] == "command" else "撤销"
            stopped = kind + (" 已确认禁止态" if panel.verified else " 未确认")
        else:
            stopped = "尚无停机回执"
        statuses = (live, "只读", enc, condition, stopped, "查看详情")
        for item, title, status in zip(self.buttons, E3_TASKS, statuses):
            item.setText(f"{title}\n{status}")
        progress = f"{live}  ·  第 {sample['sample_id']} 帧" if "sample_id" in sample else live
        for item, text in zip(self.overview, ("已连接 · 参数匹配", progress, condition, v["e3.pwm_en"])):
            item.setText(text)
        if ready:
            self.safety.setText("控制器禁止态已核对")
        elif fresh:
            self.safety.setText(panel.block)
        elif panel.busy:
            self.safety.setText("单次操作中，可随时 STOP")
        else:
            self.safety.setText("状态未知，请独立断能" if panel.last else "等待初态核对")
        set_alert(self.safety, bool(panel.block or (not fresh and panel.last and not panel.busy)))
        inputs = f"ERRI  {v['e3.erri']}       ERRU  {v['e3.erru']}"
        self.interlock.setText(f"共享缓冲请求  {v['e3.ctrl_en']}       正式控制授权  {v['e3.armed']}\n"
                               f"{inputs}\n继电器  {v['e3.relcon']}       驱动使能  {v['e3.encon']}       "
                               f"F_Reset  {v['e3.f_reset']}")
        self.stopped.setText(f"STOP 待确认  {v['e3.stop_pending']}       上次核对  {stopped}\n"
                             f"PL 撤销原因  {v['e3.reason']}")
        self.summary.setText(self.interlock.text().replace("       ", "\n") + "\n\n" +
                             self.stopped.text().replace("       ", "\n"))
        self.summary.setMinimumHeight(self.summary.heightForWidth(max(238, self.side.width()-30)))
        self.copy.setEnabled(True)
        self.age.setText(live)

        if self.buttons[1].isChecked():
            self.refresh_adc(sample, "仅查看")
            self.source.setText("CH5 为实测 Udc。构建参数中的标称母线电压不能代替实测值。")
            self.sample_status.setText("采样通道只读，未校准或无有效数据时换算值显示为 —。")
        elif self.buttons[2].isChecked():
            self.update_encoder(sample, requested, qualified, enc, "未对齐" if fresh else "未知")
        elif self.buttons[3].isChecked():
            self.protection.setText("吸合与使能需连续两份有效双高反馈。稳定低锁存也可能取得一致资格。")
            self.inputs.setText(f"{inputs}\n共享缓冲请求  {v['e3.ctrl_en']}       一致资格  {v['e3.qualified']}")
            for cells, key, verb in zip((*self.outputs, self.reset_cells),
                                        ("relcon", "encon", "pwm_en", "f_reset"),
                                        ("e3-relcon", "e3-encon", None, "e3-f-reset")):
                sent = any(r["event"] == verb or r.get("verb") == verb for r in panel.rows) if verb else False
                cells[1].setText("已请求" if sent else "未请求" if verb else "禁止请求")
                cells[2].setText(v["e3." + key])
            self.raw_logic.hide()
            self.output_stamp.setText(f"{live}  ·  F_Reset 低有效。上次请求与当前 PL 逻辑分列。")
            self.drive_reason.setText("实际电平、驱动响应请在实验记录中独立填写。")
        elif self.buttons[4].isChecked():
            self.last_result.setText("上次记录   ·   " + stopped)
            log = panel.last_log or "等待首笔操作回执"
            if self.receipts.toPlainText() != log:
                self.receipts.setPlainText(log)
