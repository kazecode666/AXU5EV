"""Commissioning workspaces. All reads and actions belong to the Studio session."""

from time import monotonic

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QCheckBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QScrollArea, QSizePolicy,
    QSplitter, QStackedWidget, QVBoxLayout, QWidget,
)

from scripts.motor_control_client import Action
from .diagnostic_values import stop_reason
from .parameters import CONFIG, matched
from .panels import button, label

TASKS = ("采样与校准", "编码器反馈", "母线与驱动保护", "行程与对齐", "复位工具", "高级诊断")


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
        left.addWidget(button("系统概览与通信", lambda: w.open_tool(w.connection)))
        left.addWidget(button("变量与收藏", lambda: w.open_tool(w.watch)))
        row(left, button("参数", lambda: w.open_tool(w.params)),
            button("实验准备", lambda: w.open_tool(w.prepare)))
        self.addWidget(nav)
        self.stack = QStackedWidget()
        self.addWidget(self.stack)
        self.stack.setMinimumWidth(365)
        self.stack.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.pages = []
        for index, title in enumerate(TASKS[:-1]):
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            body = QFrame(objectName="paper")
            area = QVBoxLayout(body)
            area.setContentsMargins(20, 16, 20, 14)
            area.setSpacing(14)
            header = QHBoxLayout()
            header.addWidget(QLabel(title, objectName="title"))
            header.addStretch()
            header.addWidget(button("查看波形  ›", lambda _, i=index: w.show_wave(i), "link"))
            area.addLayout(header)
            scroll.setWidget(body)
            self.stack.addWidget(scroll)
            self.pages.append(area)
        self.stack.addWidget(d)
        self.sampling()
        self.encoder()
        self.drive_tools()
        for page in self.pages:
            page.addStretch()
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
        self.copy = button("复制快照", d.copy_snapshot)
        row(right, self.copy, button("完整诊断  ›", lambda: self.select(5)))

        self.addWidget(self.side)
        self.setStretchFactor(1, 1)
        self.setSizes([225, 700, 320])
        saved = w.settings.value("deviceSplit")
        if saved:
            self.restoreState(saved)
        self.splitterMoved.connect(lambda *_: w.settings.setValue("deviceSplit", self.saveState()))
        self.select(max(0, min(5, int(w.settings.value("task", 1)))))

    def select(self, index):
        self.stack.setCurrentIndex(index)
        for i, item in enumerate(self.buttons):
            item.setChecked(index == i)
        self.w.settings.setValue("task", index)
        self.arrange()
        self.refresh()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()

    def arrange(self):
        if not hasattr(self, "side"):
            return
        full = self.stack.currentWidget() is self.diag
        self.peek.setVisible(not full and self.width() >= 1000)
        self.peek.setText("收起诊断快照  ‹" if self.peek.isChecked() else "显示诊断快照  ›")
        self.side.setVisible(not full and self.width() >= 1000 and self.peek.isChecked())
        compact = self.height() < 510
        for item in self.buttons:
            item.setMinimumHeight(44 if compact else 55)
        for area in self.pages:
            area.setSpacing(4 if compact else 13)
        self.ruler.setFixedHeight(56 if compact else 72)
        toolbar = self.diag.controls if full else self.tools
        if toolbar.indexOf(self.diag.read) < 0:
            for i, item in enumerate((self.diag.period, self.diag.freeze, self.diag.read)):
                toolbar.insertWidget(i, item)
                item.show()

    def sampling(self):
        page = self.pages[0]
        self.sample_status = label()
        page.addWidget(self.sample_status)
        self.adc = QWidget()
        grid = QGridLayout(self.adc)
        grid.setContentsMargins(0, 0, 0, 0)
        for i, text in enumerate(("通道", "原码", "活动零偏 / count", "换算值", "状态")):
            grid.addWidget(QLabel(text, objectName="metricName"), 0, i)
        self.cells = []
        for i, name in enumerate(("CH1  ia", "CH2  ib", "CH3  ic", "CH4  idc", "CH5  Udc"), 1):
            cells = [QLabel(text, objectName="diagValue") for text in (name, "—", "—", "—", "—")]
            for j, cell in enumerate(cells):
                grid.addWidget(cell, i, j)
            self.cells.append(cells)
        page.addWidget(self.adc)
        self.bus = QCheckBox("展开 CH4 / CH5 与参数来源")
        self.source = label()
        page.addWidget(self.bus)
        page.addWidget(self.source)
        page.addWidget(self.w.an706_panel)
        page.addWidget(self.w.legacy_setup)
        self.bus.toggled.connect(self.show_bus)
        self.show_bus(False)

    def show_bus(self, show):
        self.source.setVisible(show)
        for cells in self.cells[3:]:
            for item in cells:
                item.setVisible(show)
        form = self.w.an706_panel.layout()
        for i in (4, 5):
            for j in range(4):
                form.itemAtPosition(i, j).widget().setVisible(show)

    def encoder(self):
        page = self.pages[1]
        self.direction = label("", "sectionTitle")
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
        row(page, self.w.an706_panel.qep, self.feedback_result)

    def mark_here(self):
        if self.w.monitor.received and monotonic() - self.w.monitor.received < .75:
            self.mark = self.w.latest.get("position_mm")
            sample = self.w.latest
            if sample.get("qep_count") is not None:
                self.origin = sample.get("qep_feedback_epoch"), sample["qep_count"], monotonic()
            self.refresh()

    def drive_tools(self):
        w = self.w
        actions = w.actions
        page = self.pages[2]
        self.protection = label("", "warning")
        self.inputs = label()
        page.addWidget(self.protection)
        page.addWidget(self.inputs)
        output = QGridLayout()
        output.setVerticalSpacing(14)
        for col, text in enumerate(("信号", "控制请求（快照）", "逻辑读回", "物理实测")):
            output.addWidget(QLabel(text, objectName="metricName"), 0, col)
        self.outputs = []
        for i, name in enumerate(("继电器", "驱动使能", "PWM"), 1):
            cells = [QLabel(text, objectName="diagValue") for text in (name, "—", "—", "未测")]
            for col, item in enumerate(cells):
                output.addWidget(item, i, col)
            self.outputs.append(cells)
        page.addLayout(output)
        self.output_stamp = label()
        page.addWidget(self.output_stamp)
        self.raw_logic = QCheckBox("逻辑读回详情")
        page.addWidget(self.raw_logic)
        page.addWidget(w.drive_line)
        self.raw_logic.toggled.connect(self.refresh)
        row(page, actions[Action.CLEAR], actions[Action.RELAY], actions[Action.ENABLE], compact=True)
        self.drive_reason = label()
        page.addWidget(self.drive_reason)
        travel = self.pages[3]
        travel.addWidget(label("相对位置从本次连续有效反馈起算。确认行程零点会设置机械基准，自动对齐另建电角度基准。"))
        self.travel = label("", "sectionTitle")
        travel.addWidget(self.travel)
        travel.addWidget(label("仅在已核实机械零点、行程余量及独立限位后确认。对齐可能产生电流和运动。", "warning"))
        row(travel, actions[Action.REFERENCE], actions[Action.ALIGN_START], compact=True)
        row(travel, button("返回实时控制选择并确认模式", lambda: w.tabs.setCurrentIndex(0)), compact=True)
        reset = self.pages[4]
        reset.addWidget(label("电流环 PI 复位只请求重置积分状态。对齐复位单独重置对齐流程，需重新核对电角度基准。两者均不代替停止或清除故障。"))
        row(reset, actions[Action.PI_RESET], actions[Action.ALIGN_RESET], compact=True)
        row(reset, button("前往驱动与保护清除故障  ›", lambda: self.select(2), "link"), compact=True)
        self.capabilities = label()
        reset.addWidget(self.capabilities)
        row(reset, actions[Action.DRIVER_RESET], w.fine, actions[Action.FINE_PHASE], compact=True)

    def refresh(self):
        w, d = self.w, self.diag
        sample = w.latest if w.monitor.received is not None else {}
        control = w.fresh_status()
        bits = control.get("drive_status")
        drive = bool(w.identity.get("mbdl4_control"))
        readonly = w.identity.get("read_only")
        requested = sample.get("qep_buffer_requested")
        qualified = sample.get("qep_feedback_qualified")
        active = sample.get("active_enable", 0)
        cal = result(bits & 32 if bits is not None else sample.get("adc_quality", 0) & (1 << 17),
                     "零点已校准", "待校准") if sample else "等待读数"
        enc = result(requested, "反馈有效" if qualified else "等待有效帧", "反馈未开启")
        flags = control.get("position_flags")
        align = result(None if flags is None else flags & 2, "已对齐", "未对齐")
        trip = drive and not CONFIG["values"]["trip_ready"]
        labels = (cal, enc, "保护未配置" if trip else w.indicators[-1][0].text(),
                  align, "仅查看" if readonly else "按需操作",
                  "历史" if d.historical else "已冻结" if d.freeze.isChecked() else "查看详情")
        for item, name, status in zip(self.buttons, TASKS, labels):
            item.setText(f"{name}\n{status}" if w.identity or d.historical else name)
        self.copy.setEnabled(bool(d.snapshot))
        self.age.setText(d.stamp.text())
        details = []
        if d.snapshot:
            keys = (("an706_adc", "frozen_frame"), ("ctrl_request", "receiver_ready", "qep_count", "illegal"),
                    ("r5_reference", "stop_reason"), ("encoder_angle", "foc_angle"), ("inhibit_latch",), ())[self.stack.currentIndex()]
            for k in (*keys, "erri", "erru", "pwm_permission"):
                if not d.fields[k].isHidden():
                    details.append(f"{d.names[k]}   {d.fields[k].text()}")
            for k in ("irq_frames", "exact_ack_count", "overruns"):
                if k in d.counter_cells:
                    total, delta = d.counter_cells[k]
                    details.append(f"{d.names[k]}    {delta.text()}    累计 {total.text()}")
        self.summary.setText("\n\n".join(details) if details else "等待诊断快照")
        self.summary.setMinimumHeight(self.summary.heightForWidth(max(238, self.side.width()-30)))
        self.adc.setVisible(w.is_an706())
        self.bus.setVisible(w.is_an706())
        self.source.setVisible(w.is_an706() and self.bus.isChecked())
        self.source.setText(f"参数来源  {sample.get('gain_source', '未知')} · 增益为本机提交值或草稿，无固件回读。ADC 引脚电压不是母线电压。")
        self.sample_status.setText(f"原码  {result(sample.get('raw_valid'), '有效', '无效')}    ·    {cal}    ·    零流采集 {sample.get('cal_samples', '—')} / 1024"
                                   if w.is_an706() else "—" if not w.identity else "双通道采样与校准")
        for index, (cells, key) in enumerate(zip(self.cells, ("ia_a", "ib_a", "ic_a", "idc_a", "vdc_v"))):
            lanes = sample.get("adc_lanes", ())
            lane = lanes[index] if index < len(lanes) else {}
            converted = w.monitor.values[key].text()
            cells[1].setText(str(lane.get("raw", "—")) if sample.get("raw_valid") else "—")
            cells[2].setText(f"{lane['bias_q16']/65536:.4f}" if "bias_q16" in lane and active & (1<<index) else "—")
            cells[3].setText(converted + (" V" if index == 4 else " A"))
            cells[4].setText("未知" if not sample else "未换算" if not active & (1<<index) else
                             "有效" if converted != "—" else "无效")
        self.update_encoder(sample, requested, qualified, enc, align)
        self.protection.setText("实测电流、速度保护未配置，禁止启动。可继续查看有资格的反馈。" if trip else
                                "控制器保护以当前回读为准 · 物理状态未测")
        fault = sample.get("fault")
        valid = fault is not None and (bool(fault & 8) if w.is_an706() else bool(sample.get("groups", 0) & 1))
        def line(bit):
            return result(fault & bit, "判故障", "未判故障") if valid else "不可判定"
        reason = stop_reason(sample["stop_reason"]) if "stop_reason" in sample else "未知"
        self.inputs.setText(f"ERRI  {line(1)}      ERRU  {line(2)}      {w.indicators[-1][0].text()}\n最近停机原因    {reason}")
        for cells, (flag, mask) in zip(self.outputs, ((16, 1), (32, 2), (2, 8))):
            req = d.snapshot["rt_drive_flags"] & flag if d.snapshot and d.snapshot["status"] & 64 else None
            cells[1].setText(result(req, "请求", "关闭"))
            cells[2].setText(result(bits & mask if bits is not None else None))
        self.output_stamp.setText(d.stamp.text())
        self.raw_logic.setVisible(drive)
        w.drive_line.setVisible(drive and self.raw_logic.isChecked() and bits is not None)
        self.drive_reason.setText("只读配置 · 不允许写入" if readonly else
                                  "需运行许可，并依次核对各步独立回读。逻辑有效不能证明触点、端子或灯态。" if drive else
                                  "仅显示当前工程支持的操作。")
        zero = result(None if flags is None else flags & 1, "已确认", "未确认")
        limits = CONFIG["values"]
        travel = f"软限位 ±{limits['x_soft']} mm　故障边界 ±{limits['x_hard']} mm" if matched(w.identity) else "行程参数尚未核对"
        self.travel.setText(f"机械零点  {zero}      电角度  {align}\n{travel}")
        self.capabilities.setText("当前配置不支持驱动复位和手动相位微调。" if drive or readonly else "仅可使用当前工程允许的工具。")

    def update_encoder(self, sample, requested, qualified, enc, align):
        w, d = self.w, self.diag
        for metric, key in zip(self.metrics, ("position_mm", "speed_mm_s", "qep_count", "encoder_angle_rad")):
            metric.setText(w.monitor.values[key].text())
        position = sample.get("position_mm") if sample.get("position_valid") and qualified and requested else None
        op = w.an706_panel.operation
        if op is not None and op.verb == "stop":
            position = None
            qualified = False
        speed = sample.get("speed_mm_s") if qualified and requested and sample.get("speed_valid") else None
        direction = "未知" if speed is None else "正向" if speed > 0 else "反向" if speed < 0 else "零速"
        self.direction.setVisible(bool(w.identity))
        self.direction.setText(f"实时反馈   /   {enc}       速度方向   {direction}")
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
        illegal = d.fields["illegal"].text()
        scale = f"{CONFIG['values']['nm_count']} nm/count" if matched(w.identity) else "比例待核对"
        self.signal.setVisible(bool(w.identity))
        for cell, value in zip(self.signal_values, (result(requested), receiver, z, align, scale, illegal)):
            cell.setText(value)
        self.signal_stamp.setText(d.stamp.text())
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
