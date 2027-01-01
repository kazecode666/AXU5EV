"""Linked instrument views shared by the trend monitor and trace reader."""

from html import escape
import re

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QRectF, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QAction, QActionGroup, QFontMetrics, QColor
from PySide6.QtWidgets import QGridLayout, QCheckBox, QComboBox, QFrame, QSplitter, QPushButton, QHBoxLayout, QLabel, QMenu, QSizePolicy, QToolButton, QVBoxLayout, QWidget

from .diagnostic_values import history_text, stop_reason, fault_peak
from .scope import DEFAULT_COLORS, REFERENCES, ScopeTools, signal_pen
from .style import AXIS_LINE, AXIS_TEXT, CURSOR, PLOT_BG, icon_button
from .telemetry import ADC_PANELS, ENCODER_PANELS, E4_PANELS, PANELS, TICK_HZ, display_value, meaning
from .telemetry import first_peak_q24, first_speed_um_s

MOTION, PHASES, DQ, ENCODER = (3, 2), (0,), (1, 12), (9, 10)
VOLTAGE_PHASES = (4, 0, 11)
SPEED_RESPONSE = (3, 2, 12)
PRESETS = (("速度与位置", MOTION), ("三相电流", PHASES), ("dq 电流", DQ), ("编码器", ENCODER),
           ("电压指令与三相电流", VOLTAGE_PHASES),
           ("三相与电流和", (0, 11)), ("dq 电压与母线", (4, 6)), ("速度响应", SPEED_RESPONSE), ("位置响应", (2,)), ("位置与误差", (2, 14)), ("位移与速度", (2, 3)),
           ("速度环分解", (15, 16, 17)), ("积分与起步补偿", (16, 18, 17)))
# Keep the original combined views for legacy records. Move the actual curves
# between plots instead of maintaining two copies of each sample stream.
PLOT_PANELS = PANELS + ADC_PANELS + ENCODER_PANELS + (
    ("三相电流和", "A", ()), ("q 轴电流", "A", ()),
) + E4_PANELS + (
    ("位置误差 · x_ref − x_rel", "mm", (("x_err", "position_error_mm", 1, None, "#007B74"),)),
    ("控制拍速度", "mm/s", (("r", "loop_r", 1, None, "#067b74"), ("v", "loop_v", 1, None, "#2760ad"),
                            ("e", "loop_e", 1, None, "#b75314"))),
    ("控制拍电流", "A", (("P", "loop_p", 1, None, "#356bc4"), ("I 本拍", "loop_i", 1, None, "#007b74"),
                          ("F", "loop_f", 1, None, "#be4c13"), ("u", "loop_u", 1, None, "#905fbd"),
                          ("q", "loop_q", 1, None, "#983452"))),
    ("本段位移", "mm", (("Δx", "loop_dx", 1, None, "#167976"),)),
    ("控制拍状态", "标志", (("饱和", "loop_saturated", 1, None, "#c05825"),
                             ("清 I", "loop_clear_i", 1, None, "#8055a6"),
                             ("dq 对应", "loop_dq_match", 1, None, "#217f71"))),
)


def preset_visible(indices, key):
    if indices == SPEED_RESPONSE:
        return key in ("speed_mm_s", "speed_ref_mm_s", "adopted_speed_mm_s",
                       "position_mm", "iq_a", "iq_ref_a")
    if indices == VOLTAGE_PHASES:
        return key in ("ud_v", "uq_v", "ia_a", "ib_a", "ic_a", "current_sum_a")
    return key != "current_sum_a" or 11 in indices


def event_marker(text, e):
    """Classify the event, not the latch which also persists on later STOP rows."""
    text = history_text(text)
    tip = "事件标在下一次 PC 采样处<br>" + escape(text)
    match = re.search(r"(?:^| · )码 ([0-9]{1,4})(?= · |$)", text)
    code = int(match[1]) if match else 13 if "相电流超限" in text else None
    if not code:
        parts = text.split(" · ")
        warning = next((p for p in parts if any(word in p.replace("清故障", "")
                       for word in ("拒绝", "故障", "中断", "异常", "待查", "未知"))), None)
        label = warning or ("STOP" if "STOP" in parts else parts[0])
        return {"ARM": "运行许可", "CLEAR": "申请许可 · 解除锁定"}.get(label, label), int(bool(warning)), tip

    label = "相电流超限" if code == 13 else stop_reason(code)
    if e.get("first_reason") == code:
        latch = [f"首故障锁存值 · 采样 #{e.get('first_sample', '未知')}"]
        phase, signed = e.get("first_phase"), e.get("first_signed_q24")
        peak = first_peak_q24(e)
        known_phase = phase in (1, 2, 3) and e.get("first_current_valid") != 0
        if code == 13 and known_phase:
            label = "ABC"[phase-1] + " 相电流超限"
        if known_phase and type(signed) is int and abs(signed) == peak:
            latch.append(f"{'ABC'[phase-1]} 相 {signed/2**24:+.6g} Apeak")
        elif peak is not None:
            latch.append(f"单相峰值 {peak/2**24:.6g} Apeak")
        if limit := e.get("first_i_limit_q24"):
            latch.append(f"相电流门限 {limit/2**24:g} Apeak")
        speed = first_speed_um_s(e)
        if speed is not None:
            latch.append(f"速度 {speed/1000:+g} mm/s")
        elif e.get("first_speed_valid") == 0:
            latch.append("故障拍速度无效")
        if limit := e.get("first_v_limit_um_s"):
            latch.append(f"速度门限 ±{limit/1000:g} mm/s")
        tip += "<br>" + " · ".join(latch)
    return label, 2, tip


def event_slot(line, x, box, occupied):
    """Place the text in scene pixels. The event itself stays at its PC tick."""
    viewport = box.sceneBoundingRect()
    width, height = line.label.boundingRect().width(), line.label.boundingRect().height()
    starts = [max(viewport.left(), min(x - width/2, viewport.right() - width))]
    lanes = max(1, min(4, int(box.height() / (height + 4))))
    # A short panel can have just one row beneath the title. A fault
    # at the right edge must then sit beside the legend, not under it.
    if line.event_priority >= 2:
        legend = occupied[0]
        starts.extend((legend.left() - width - 5, legend.right() + 5))
    for start in starts:
        if start < viewport.left() or start + width > viewport.right():
            continue
        for lane in range(lanes):
            pos = (lane + .5) / lanes
            if lane == 0:
                pos = min(pos, (height/2 + 4) / max(box.height(), 1))
            top = viewport.top() + box.height() * (1 - pos) - height/2
            rect = QRectF(start, top, width, height).adjusted(-3, -2, 3, 2)
            if not any(rect.intersects(other) for other in occupied):
                occupied.append(rect)
                return (x - start) / max(width, 1), pos
    return None


class ValueAxis(pg.AxisItem):
    """Keep major tick labels legible when stacked plots have little height."""

    def tickValues(self, minVal, maxVal, size):
        levels = super().tickValues(minVal, maxVal, size)
        if not levels or size <= 0 or minVal == maxVal:
            return levels
        spacing, ticks = levels[0]
        label_height = QFontMetrics(self.style["tickFont"] or self.font()).height() + 2
        units_per_pixel = abs(maxVal - minVal) / size
        if size < 5 * label_height and size >= 2 * label_height:
            # Choose two interior, well-separated labels; Qt clips labels at the ends.
            margin = label_height * units_per_pixel / 2
            for interval, values in levels:
                inside = [v for v in values if minVal + margin <= v <= maxVal - margin]
                if len(inside) >= 2 and inside[-1] - inside[0] >= 2 * margin:
                    return [(interval, [inside[0], inside[-1]])]
            return [(spacing / 10, [minVal + margin * 1.25, maxVal - margin * 1.25])]
        step = max(1, int(np.ceil(label_height * units_per_pixel / spacing)))
        if step > 1:
            return [(spacing * step, ticks[::step])]
        return levels


class Readings(QLabel):
    """Wrap measurements only between fields, never inside a value or unit."""

    def __init__(self):
        super().__init__(objectName="readings")
        self.groups = ()
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setTextFormat(Qt.TextFormat.PlainText)

    def set_groups(self, *groups):
        if groups != self.groups:
            self.groups = groups
            self.reflow()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self.reflow()

    def reflow(self):
        metrics = self.fontMetrics()
        lines = []
        for group in self.groups:
            if not group:
                continue
            # Keep related fields together if the group fits on a fresh line.
            joined = "   ".join(group)
            parts = [joined] if metrics.horizontalAdvance(joined) <= self.width() else group
            for part in parts:
                if lines and metrics.horizontalAdvance(lines[-1] + "   " + part) <= self.width():
                    lines[-1] += "   " + part
                else:
                    lines.append(part)
        self.setText("\n".join(lines))


class Charts(ScopeTools, QWidget):
    span_changed = Signal(float)
    preset_changed = Signal(tuple)

    def __init__(self):
        super().__init__()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.splitter = QSplitter(Qt.Orientation.Vertical)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(6)
        outer.addWidget(self.splitter, 1)
        self.planning = self.position_view = False
        self.solo = None
        self.full_sizes = []
        self.previous_stat = None
        self.colors = {}
        self.zoom_buttons = []
        self.plots, self.curves = [], {}
        self.series = [lines for _, _, lines in PLOT_PANELS]
        self.markers = []
        self.event_lines = {}
        self.event_session = None
        self.fault_packet = None
        self.fault_info = Readings()
        self.fault_info.setStyleSheet("color: #a63021")
        self.fault_info.hide()
        outer.insertWidget(0, self.fault_info)
        self.frames = []
        self.rows = ()
        self.x = np.array([])
        self.last_drawn_time = 0.0
        self.window = None
        self.absolute = False
        self.follow = True
        self.frequency = TICK_HZ
        self.selection = QComboBox()
        self.dq_empty = True
        self.selection.setFixedWidth(134)
        self.selection.setMinimumContentsLength(6)
        self.selection.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.selection.setAccessibleName("统计通道")
        for index, (title, unit, series) in enumerate(PLOT_PANELS):
            chart = pg.PlotWidget(background=PLOT_BG, axisItems={"left": ValueAxis("left")})
            frame = QFrame(objectName="waveform")
            inset = QVBoxLayout(frame)
            inset.setContentsMargins(6, 4, 6, 4)
            inset.addWidget(chart)
            self.frames.append(frame)
            self.splitter.addWidget(frame)
            zoom = QPushButton("", frame, objectName="plotZoom")
            icon_button(zoom, "expand", "最大化此图 / 还原")
            zoom.setFixedSize(30, 24)
            zoom.move(10, 6)
            zoom.setToolTip("最大化此图 / 还原")
            zoom.clicked.connect(lambda _, i=index: self.maximize(i))
            self.zoom_buttons.append(zoom)
            chart.setMinimumHeight(54)
            for side in ("left", "bottom"):
                axis = chart.getAxis(side)
                # Reuse unchanged grid and tick labels across curve repaints.
                axis.setCacheMode(axis.CacheMode.DeviceCoordinateCache)
                axis.setTextPen(AXIS_TEXT)
                axis.setPen(AXIS_LINE)
            chart.setLabel("left", units=unit, color=AXIS_TEXT)
            chart.getAxis("left").setWidth(76)
            chart.getAxis("left").enableAutoSIPrefix(False)
            chart.getAxis("bottom").enableAutoSIPrefix(False)
            # Keep the width/span-dependent major labels and minor grid.
            # Automatic minor labels flicker as edge labels scroll out of view.
            chart.getAxis("bottom").setStyle(maxTextLevel=0)
            chart.showGrid(x=True, y=True, alpha=0.16)
            chart.hideButtons()
            for name, key, _, _, color in series:
                self.colors[key] = DEFAULT_COLORS.get(color, color)
                self.curves[key] = chart.plot(pen=signal_pen(key, self.colors[key]), connect="finite", antialias=True)
                self.curves[key].setZValue(1 if key in REFERENCES else 0)
                self.selection.addItem(f"{name}  /  {unit}", key)
                self.selection.setItemData(self.selection.count()-1, meaning(key, name), Qt.ItemDataRole.ToolTipRole)
            chart.getViewBox().sigRangeChangedManually.connect(lambda axes, i=index: self.manual_view(i, axes))
            chart.scene().sigMouseClicked.connect(lambda event, i=index: self.inspect_point(i, event))
            marker = pg.InfiniteLine(angle=90, pen=pg.mkPen(CURSOR, style=Qt.PenStyle.DotLine))
            chart.addItem(marker, ignoreBounds=True)
            marker.hide()
            self.markers.append(marker)
            self.plots.append(chart)
        self.panel_units = [unit for _, unit, _ in PLOT_PANELS]
        self.units = {line[1]: unit for _, unit, lines in PLOT_PANELS for line in lines}
        self.curves["current_sum_a"].hide()
        self.setup_scope()
        # ViewBox resize fires before pyqtgraph re-anchors its legend.
        for i, plot in enumerate(self.plots):
            plot.getViewBox().geometryChanged.connect(lambda n=i: self.place_events(n))
            self.legends[i].geometryChanged.connect(lambda n=i: self.place_events(n))
        self.stats_bar = QWidget()
        bar = QHBoxLayout(self.stats_bar)
        bar.setContentsMargins(0, 0, 0, 0)
        self.stats = Readings()
        self.stats.setToolTip("RMS 含直流分量。观察噪声与波动时看总体 σ 和峰峰值。")
        bar.addWidget(self.scope_range)
        bar.addWidget(self.selection)
        bar.addWidget(self.stats, 1)
        self.more = QCheckBox("详细统计")
        self.more.toggled.connect(self.update_stats)
        bar.addWidget(self.more)
        outer.addWidget(self.stats_bar)
        self.selection.currentIndexChanged.connect(self.update_stats)
        self.selection.currentTextChanged.connect(self.fit_selection)
        self.cursor = Readings()
        outer.addWidget(self.cursor)
        self.clear_cursor()
        self.set_preset(PHASES)
        for i in (1, 12):
            self.plots[i].getAxis("left").setStyle(showValues=False)

    def fit_selection(self, text):
        self.selection.setFixedWidth(max(134, self.selection.fontMetrics().horizontalAdvance(text) + 68))

    def manual_view(self, source, axes):
        left, right = self.plots[source].getViewBox().viewRange()[0]
        # pyqtgraph can report both axes even on a vertical drag.
        if axes[0] and (left, right) != self.synced_x:
            if self.window is not None or (self.position_view and not self.planning):
                self.window = right - left
                self.span_changed.emit(self.window)
                if self.follow:
                    right = self.last_drawn_time
                    left = right - self.window
            else:
                self.follow = False
            self.sync_x(left, right)
        self.update_stats()

    def sync_x(self, left, right):
        self.synced_x = left, right
        for i in self.indices:
            self.plots[i].setXRange(left, right, padding=0)

    def heights(self):
        if self.solo is not None:
            return self.full_sizes
        return self.splitter.sizes()[:len(self.indices)]

    def resize_plots(self, heights):
        values = list(heights) if len(heights) == len(self.indices) and all(heights) else [1]*len(self.indices)
        room = max(1, self.splitter.height() - self.splitter.handleWidth()*(len(values)-1))
        self.splitter.setSizes([max(1, round(room*v/sum(values))) for v in values] +
                               [0]*(len(self.frames)-len(values)))

    def maximize(self, index):
        if self.solo is None:
            self.full_sizes = self.heights()
            self.solo = index
            self.previous_stat = self.selection.currentData()
        else:
            self.solo = None
        self.select_stat(self.previous_stat)
        for i in self.indices:
            self.frames[i].setVisible(self.solo in (None, i))
            self.zoom_buttons[i].setToolTip("还原" if self.solo == i else "最大化此图")
        if self.solo is None:
            self.resize_plots(self.full_sizes)
        self.show_events()
        self.place_events()

    def set_color(self, key, color, *, resolve=True):
        if not QColor(color).isValid():
            return
        self.colors[key] = color
        pen = self.curves[key].opts["pen"]
        pen.setColor(QColor(color))
        self.curves[key].setPen(pen)
        if resolve:
            self.resolve_colors()
            self.update_titles()

    def add_signal(self, key):
        index = next(i for i, lines in enumerate(self.series) if any(x[1] == key for x in lines))
        if index not in self.indices:
            for line in self.series[index]:
                self.channels[line[1]].setChecked(line[1] == key)
            self.set_preset((*self.indices, index))
        self.channels[key].setChecked(True)
        legend = self.legends[index]
        if legend.getLabel(self.curves[key]) is None:
            title = next(line[0] for line in self.series[index] if line[1] == key)
            legend.addItem(self.curves[key], title)
            legend.getLabel(self.curves[key]).setToolTip(meaning(key, title))
            self.fit_legend(index)

    def choose(self, indices):
        self.targets.clear()
        self.set_preset(indices, apply_defaults=True)

    def set_preset(self, indices, *, apply_defaults=False):
        indices = tuple(indices)
        if self.solo is not None:
            self.maximize(self.solo)
        self.indices = indices
        desired = {line[1]: i for i, (_, _, lines) in enumerate(PLOT_PANELS) for line in lines}
        if 11 in indices:
            desired["current_sum_a"] = 11
        if 12 in indices:
            desired.update(iq_a=12, iq_ref_a=12)
        routes = self.targets.copy()
        for key, default in desired.items():
            self.move_signal(key, routes.get(key, default))
            # Only explicit preset selection resets visibility. Panel 12 gets
            # its q curves from panel 1 and has no static channels of its own.
            if apply_defaults and (default in indices or
                                   indices == SPEED_RESPONSE and key in ("id_a", "id_ref_a")):
                visible = preset_visible(indices, key)
                with QSignalBlocker(self.channels[key]):
                    self.channels[key].setChecked(visible)
                self.curves[key].setVisible(visible)
        self.targets = routes
        self.resolve_colors()
        indices = tuple(i for i in indices if self.series[i]) or (next(i for i, x in enumerate(self.series) if x),)
        self.indices = indices
        for i, legend in enumerate(self.legends):
            legend.clear()
            if i in indices:
                for title, key, *_ in self.series[i]:
                    if (not self.position_view and preset_visible(indices, key)) or self.curves[key].isVisible():
                        legend.addItem(self.curves[key], title)
                        legend.getLabel(self.curves[key]).setToolTip(meaning(key, title))
                self.fit_legend(i)
        for frame in self.frames:
            frame.hide()
        for pos, index in enumerate(indices):
            frame = self.frames[index]
            self.splitter.insertWidget(pos, frame)
            frame.show()
            self.zoom_buttons[index].raise_()
        self.resize_plots([])
        # Newly routed curves receive their current data in show_rows below.
        with QSignalBlocker(self.selection):
            self.select_stat(self.selection.currentData())
        self.update_titles()
        self.show_rows(self.rows, self.window)
        if not self.follow:
            for i in indices:
                self.plots[i].setXRange(*self.synced_x, padding=0)
            self.update_stats()
        if indices in getattr(self, "presets", {}):
            self.presets[indices].setChecked(True)
        self.preset_changed.emit(indices)

    def select_stat(self, preferred):
        panels = self.indices if self.solo is None else (self.solo,)
        keys = [line[1] for i in panels for line in self.series[i]]
        if not keys:  # Moving the last signal can temporarily empty the original panel.
            return
        for n in range(self.selection.count()):
            key = self.selection.itemData(n)
            self.selection.view().setRowHidden(n, key not in keys or self.position_view and not self.curves[key].isVisible())
        visible = [key for key in keys if self.curves[key].isVisible()]
        # Keep a valid field even with all curves off. Its reading will be a dash.
        field = preferred if preferred in visible else (visible or keys)[0]
        self.selection.setCurrentIndex(self.selection.findData(field))
        self.fit_selection(self.selection.currentText())

    def update_titles(self):
        custom = self.targets or any(self.curves[key].isVisible() != preset_visible(self.indices, key)
                                     for i in self.indices for _, key, *_ in self.series[i])
        if hasattr(self, "signal_button"):
            matched = self.presets.get(self.indices)
            title = matched.text() if matched and not custom else "自定义"
            self.signal_button.setText("信号" if self.signal_button.property("compact") else "信号 · " + title)
        for i in self.indices:
            chart = self.plots[i]
            title = PLOT_PANELS[i][0]
            if self.planning:
                title = "规划" + title + " · 预览"
            if i == 1 and 12 in self.indices:
                title = "d 轴电流"
            if i == 2 and (self.indices == SPEED_RESPONSE or getattr(self, "relative", False)):
                title = "相对位置 · 本次反馈起点"
            if i == 4 and self.indices == VOLTAGE_PHASES and not custom:
                title = "限幅后电压指令（非端电压）"
            if i == 10:
                title += " · " + getattr(self, "alignment", "对齐未知")
            if any(self.targets.get(line[1]) == i for line in self.series[i]):
                title = "自定义"
            chart.setTitle(title, size="11pt", color=AXIS_TEXT)
            chart.setLabel("bottom", "PL 时间" if self.absolute else "相对时间", units="s", color=AXIS_TEXT)

    def channel_button(self):
        button = QToolButton()
        self.signal_button = button
        button.setToolTip("选择组合与通道，右侧箭头可切换时间基准")
        button.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        button.clicked.connect(lambda: self.picker.setVisible(self.picker.isHidden()))
        menu = QMenu(button)
        menu.addSection("常用组合")
        menu.addAction("PWM 占空比 · 当前采样无此字段").setEnabled(False)
        presets = QActionGroup(menu)
        adc_presets, channel_actions = {}, {}
        self.channels = channel_actions
        self.presets = {}
        for title, indices in (*PRESETS, ("电流监视", (0, 1)), ("母线电流与电压", (5, 6)),
                               ("控制状态与电流", (13, 0)), ("五图总览", tuple(range(5))), ("AN706 ADC 原码", (7,)), ("AN706 ADC 名义输入电压", (8,))):
            action = menu.addAction(title)
            presets.addAction(action)
            self.presets[indices] = action
            action.setCheckable(True)
            action.setChecked(indices == self.indices)
            if indices in ((7,), (8,)):
                adc_presets[indices] = action
                action.triggered.connect(lambda _, selected=indices: adc_view(selected))
            else:
                action.triggered.connect(lambda _, selected=indices: self.choose(selected))

        def adc_view(indices, solo=None):
            adc_presets[indices].setChecked(True)
            for _, key, *_ in PLOT_PANELS[indices[0]][2]:
                channel_actions[key].setChecked(solo is None or key == solo)
            self.set_preset(indices)
            if solo is not None:
                self.selection.setCurrentIndex(self.selection.findData(solo))

        menu.addSeparator()
        solo_menu = menu.addMenu("AN706 单通道观测")
        for indices, name in (((7,), "原码"), ((8,), "名义输入电压")):
            units_menu = solo_menu.addMenu(name)
            for name, key, *_ in PLOT_PANELS[indices[0]][2]:
                action = units_menu.addAction(name)
                action.triggered.connect(lambda _, selected=indices, field=key: adc_view(selected, field))
        channels = menu.addMenu("自选通道")
        target = menu.addMenu("添加至目标子图")
        target.aboutToShow.connect(lambda: self.target_menu(target))
        for title, _, series in PLOT_PANELS:
            if not series:
                continue
            group = channels.addMenu(title)
            for name, key, *_ in series:
                # Stored visibility can be true for a channel outside the current layout.
                item = group.addAction(name)
                item.setToolTip(meaning(key, name))
                item.setCheckable(True)
                item.triggered.connect(lambda checked, k=key: self.pick_channel(k, checked))
                group.aboutToShow.connect(lambda a=item, k=key: a.setChecked(
                    self.curves[k].isVisible() and any(k == line[1] for i in self.indices for line in self.series[i])))
                action = QAction(name, self)
                action.setCheckable(True)
                action.setChecked(self.curves[key].isVisible())
                action.triggered.connect(lambda checked, k=key: self.toggle_channel(k, checked))
                channel_actions[key] = action
                action.toggled.connect(self.curves[key].setVisible)
                action.toggled.connect(self.update_titles)
                action.toggled.connect(self.update_stats)
        pl = menu.addAction("原 PL 时间 (s)")
        self.timebase = pl
        pl.setCheckable(True)
        pl.toggled.connect(self.set_timebase)
        # Shared with the rebuilt layout and context menus.
        stats = QAction("当前视野统计", self)
        menu.addAction(stats)
        self.stats_action = stats
        stats.setCheckable(True)
        stats.setChecked(True)
        stats.toggled.connect(self.stats_bar.setVisible)
        stats.toggled.connect(self.update_stats)
        menu.addAction("恢复视野", self.restore)
        button.setMenu(menu)
        self.picker = QFrame(objectName="paper")
        self.layout().insertWidget(0, self.picker)
        self.picker.hide()
        grid = QGridLayout(self.picker)
        grid.setHorizontalSpacing(7)
        choices = QComboBox()
        choices.addItem("切换常用组合…")
        for indices, action in self.presets.items():
            choices.addItem(action.text(), indices)
        choices.activated.connect(lambda n: self.choose(choices.itemData(n)) if n else None)
        grid.addWidget(QLabel("信号选择", objectName="sectionTitle"), 0, 0)
        grid.addWidget(choices, 0, 1)
        close = QPushButton("完成")
        close.clicked.connect(self.picker.hide)
        grid.addWidget(close, 0, 3)
        fields, targets = QComboBox(), QComboBox()
        fields.setMinimumContentsLength(8)
        fields.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        for n in range(self.selection.count()):
            fields.addItem(self.selection.itemText(n), self.selection.itemData(n))
            role = Qt.ItemDataRole.ToolTipRole
            fields.setItemData(n, self.selection.itemData(n, role), role)
        def destinations():
            targets.clear()
            targets.addItem("自动分图")
            for pos, idx in enumerate(self.indices):
                if self.panel_units[idx] == self.units[fields.currentData()]:
                    targets.addItem(f"图 {pos+1}  /  {PLOT_PANELS[idx][0]}", idx)
        fields.currentIndexChanged.connect(destinations)
        self.preset_changed.connect(destinations)
        def select_current(seq):
            choices.setCurrentIndex(next((n for n, key in enumerate(self.presets, 1) if key == seq), 0))
        self.preset_changed.connect(select_current)
        select_current(self.indices)
        destinations()
        add = QPushButton("加入波形", objectName="primary")
        add.clicked.connect(lambda: self.add_signal(fields.currentData()) if not targets.currentIndex()
                            else self.route(fields.currentData(), targets.currentData()))
        grid.addWidget(QLabel("自选通道"), 1, 0)
        grid.addWidget(fields, 1, 1)
        grid.addWidget(targets, 1, 2)
        grid.addWidget(add, 1, 3)
        self.toggles = QGridLayout()
        self.toggles.setSpacing(12)
        grid.addLayout(self.toggles, 2, 0, 1, 4)
        self.preset_changed.connect(self.rebuild_toggles)
        self.rebuild_toggles()
        self.update_titles()
        return button

    def rebuild_toggles(self):
        while self.toggles.count():
            old = self.toggles.takeAt(0).widget()
            if old:
                old.deleteLater()
        for i in self.indices:
            for title, key, *_ in self.series[i]:
                item = QCheckBox(title)
                item.setToolTip(meaning(key, title))
                item.setChecked(self.channels[key].isChecked())
                item.clicked.connect(self.channels[key].trigger)
                self.channels[key].toggled.connect(item.setChecked)
                pos = self.toggles.count()
                self.toggles.addWidget(item, pos // 4, pos % 4)

    def pick_channel(self, key, checked):
        self.channels[key].setChecked(checked)
        self.toggle_channel(key, checked)

    def toggle_channel(self, key, checked):
        if checked:
            self.add_signal(key)
        remaining = tuple(i for i in self.indices if any(self.curves[x[1]].isVisible() for x in self.series[i]))
        if remaining and remaining != self.indices:
            self.set_preset(remaining)
        self.update_titles()

    def set_timebase(self, absolute):
        if not self.follow:
            # Use exact sample coordinates at inclusive edges, one offset elsewhere.
            times = {x: row["tick"] / self.frequency if absolute else t
                     for x, (t, row) in zip(self.x, self.rows) if row}
            if times:
                old, new = next(iter(times.items()))
                self.sync_x(*(times.get(x, new + (x - old)) for x in self.synced_x))
        self.absolute = absolute
        self.update_titles()
        points = self.positions.copy()
        self.clear_cursor()
        self.show_rows(self.rows, self.window)
        for i in points:
            self.place(self.x[i])

    def clear_cursor(self):
        self.pinned = False
        self.hide_tip()
        self.positions.clear()
        if self.scope_range.currentIndex() == 1:
            self.stats.set_groups(("—",))
        self.cursor.set_groups()
        self.cursor.hide()
        for marker in self.markers + self.second:
            marker.hide()

    def inspect_point(self, index, event):
        # pyqtgraph emits sigMouseClicked even after an ItemSample handled the click.
        legend = self.legends[index]
        if event.isAccepted() or (legend.isVisible() and legend.sceneBoundingRect().contains(event.scenePos())):
            return
        view = self.plots[index].getViewBox()
        if event.button() != Qt.MouseButton.LeftButton or not view.sceneBoundingRect().contains(event.scenePos()) or not self.rows:
            return
        target = view.mapSceneToView(event.scenePos()).x()
        if target < self.x.min() or target > self.x.max():
            self.clear_cursor()
            return
        self.probe(index, event.scenePos(), pin=True)

    @property
    def fault_tick(self):
        return (self.fault_packet or {}).get("sample", {}).get("tick")

    def show_fault(self, at):
        """Keep latch evidence outside the y axes and out of the measured series."""
        packet = self.fault_packet
        if not packet or not self.rows or (at is not None and not self.x[0] <= at <= self.x[-1]):
            self.fault_info.hide()
            return
        latch = packet.get("latch", {})
        speed = first_speed_um_s(latch)
        limit = latch.get("first_v_limit_um_s")
        value = "未知" if speed is None else f"{speed/1000:+g} mm/s"
        threshold = "未知" if limit is None else f"±{limit/1000:g} mm/s" if limit else "未启用"
        time = "时间未知" if at is None else f"t {at:.6f} s"
        sid = latch.get("first_sample")
        measured = (v for _, r in self.rows if (v := display_value(r, PANELS[3][2][0])) is not None)
        pc = max(measured, key=abs, default=None)
        trend = "未知" if pc is None else f"{pc:+g} mm/s"
        stage = fault_peak(latch, packet.get("sample", {}))
        self.fault_info.set_groups(
            (f"首故障 #{sid if sid is not None else '未知'}", time, f"锁存 {value}", f"阈值 {threshold}"),
            (f"PC 趋势峰值（本段） {trend}", f"控制器阶段峰值 {stage}"))
        self.fault_info.show()

    def show_events(self):
        # Associate a receipt with the next PC sample only. Keep the full
        # event set in the hover text when several occur between samples.
        index = self.indices[0] if self.solo is None else self.solo
        events = {(index, float(self.x[i]), row["e4_events"]): event_marker(row["e4_events"], row.get("e4", {}))
                  for i, (_, row) in enumerate(self.rows)
                  if row and row.get("e4_events")
                  and (self.event_session is None or row.get("e4_session") == self.event_session)}
        at = None
        if self.fault_tick is not None:
            # Position the latch on the controller timebase. Do not synthesize
            # a measurement at that time or assign it to the nearest PC row.
            anchor = next(((i, row) for i, (_, row) in enumerate(self.rows) if row), None)
            if anchor:
                i, row = anchor
                at = self.x[i] + (self.fault_tick - row["tick"]) / self.frequency
                if self.x[0] <= at <= self.x[-1]:
                    speed = first_speed_um_s(self.fault_packet.get("latch", {}))
                    caption = "首故障 · 速度未知" if speed is None else f"首故障 {speed/1000:+g} mm/s"
                    events[index, float(at), "latch"] = (caption, 3, f"控制器锁存 tick {self.fault_tick}")
        self.show_fault(at)
        for key, line in tuple(self.event_lines.items()):
            target = (index, *key[1:])
            keep = target in events and line.toolTip() == events[target][2]
            if keep and target == key:
                continue
            self.plots[key[0]].removeItem(self.event_lines.pop(key))
            if keep:
                # Switching chart groups moves the same event to the new
                # top plot. Keep the label instead of typesetting it again.
                self.plots[index].addItem(line, ignoreBounds=True)
                self.event_lines[target] = line
            else:
                # The label is connected to the scene's paint signal.
                line.deleteLater()
        for key in sorted(events.keys() - self.event_lines.keys()):
            caption, priority, tooltip = events[key]
            color = "#B03427" if priority else "#256981"
            # InfLineLabel expects a format string. Historical CSV is data.
            caption = caption.replace("{", "{{").replace("}", "}}")
            item = pg.InfiniteLine(pos=key[1], angle=90, pen=pg.mkPen(color, style=Qt.PenStyle.DashLine),
                                   label=caption, labelOpts=dict(color=color, fill=(255, 255, 255, 225)))
            item.event_priority = priority
            item.setToolTip(tooltip)
            item.label.setToolTip(tooltip)
            self.plots[index].addItem(item, ignoreBounds=True)
            self.event_lines[key] = item

    def place_events(self, resized=None):
        # Reserve space in screen pixels. Keep every event line and its full
        # tooltip when the text would overlap, and reveal it again on zoom.
        if not self.event_lines:
            return
        index = next(iter(self.event_lines))[0]
        if resized is not None and resized != index:
            return
        box = self.plots[index].getViewBox()
        left, right = box.viewRange()[0]
        scale = box.width() / max(right - left, 1e-12)
        occupied = [self.legends[index].sceneBoundingRect()]
        lines = sorted(self.event_lines.values(), key=lambda line: (-line.event_priority, line.value()))
        for line in lines:
            label = line.label
            x = box.sceneBoundingRect().left() + (line.value() - left) * scale
            slot = event_slot(line, x, box, occupied) if left <= line.value() <= right else None
            if slot:
                anchor, pos = slot
                label.anchors = [(anchor, .5)] * 2
                label.show()
                label.setPosition(pos)
            else:
                label.hide()

    def show_rows(self, rows, window=None):
        anchors = [self.rows[i] for i in self.positions]
        rows = tuple(rows)
        # The live deque normally appends one immutable point. Reuse only
        # an identical suffix. Gaps, rerouting and page changes rebuild it.
        keep = len(rows) - 1
        reuse = not self.planning and keep > 0 and rows[:-1] == self.rows[-keep:]
        self.rows = rows
        self.window = window
        self.x = np.array([time for time, _ in self.rows], dtype=float)
        if self.absolute and self.rows:
            # Gap markers share the timestamp of the preceding sample.
            tick = 0
            for index, (_, sample) in enumerate(self.rows):
                if sample:
                    tick = sample["tick"]
                self.x[index] = tick / self.frequency
        self.last_drawn_time = float(self.x[-1]) if self.x.size else 0.
        if anchors:
            # A rolling deque shifts indices. Keep cursors on the original samples.
            try:
                self.positions = [self.rows.index(row) for row in anchors]
            except ValueError:
                self.clear_cursor()
        self.show_events()
        dq_empty = self.dq_empty
        if 1 in self.indices or 12 in self.indices:
            dq_empty = not any(sample and sample.get("groups", 0) & 12 and
                               any(display_value(sample, line) is not None for line in PANELS[1][2])
                               for _, sample in self.rows)
        for line in (line for i in self.indices for line in self.series[i]):
            curve = self.curves[line[1]]
            if reuse:
                data = np.empty(len(rows))
                data[:-1] = curve.yData[-keep:]
                data[-1] = display_value(rows[-1][1], line)
            else:
                data = np.array([sample.get(line[1]) if self.planning else display_value(sample, line)
                                 for _, sample in self.rows], dtype=float)
            # Keep lone valid samples in the source and cursor/statistics.
            # No symbols or interpolation across gaps, even in short windows.
            curve.setData(self.x, data, connect="finite", symbol=None)
        self.update_hints()
        if self.dq_empty != dq_empty:
            self.dq_empty = dq_empty
            for i in (1, 12):
                self.plots[i].getAxis("left").setStyle(showValues=not dq_empty)
            self.update_titles()
        if self.follow:
            # Hidden panels receive fresh data and ranges on set_preset.
            # Scrolling every hidden axis on every poll can starve the UI.
            self.apply_range(visible_only=True)
        self.update_stats()
        if self.pinned and self.positions:
            i, key, title = self.pinned_signal
            if i in self.indices and self.curves[key].isVisible() and any(k == key for _, k, *_ in self.series[i]):
                self.show_probe(i, key, title, self.positions[-1])
            else:
                self.hide_tip()
        elif self.hover_at:
            self.probe(*self.hover_at)
        if not self.rows or (not self.cursor.isHidden() and not self.x.min() <= self.markers[0].value() <= self.x.max()):
            self.clear_cursor()

    def focus_tick(self, tick):
        anchor = next(((i, row) for i, (_, row) in enumerate(self.rows) if row), None)
        if anchor and tick is not None:
            i, row = anchor
            t = self.x[i] + (tick - row["tick"]) / self.frequency
            self.follow = False
            source = self.indices[0]
            self.plots[source].setXRange(t-5, t+2, padding=0)
            self.manual_view(source, (True, False))

    def update_hints(self):
        for i in self.indices:
            has_data = any(self.curves[k].isVisible() and self.curves[k].yData is not None and
                           np.isfinite(self.curves[k].yData).any() for _, k, *_ in self.series[i])
            hint = self.hints[i]
            hint.setVisible(not has_data)
            if not has_data:
                hint.setText(self.hint(i) if self.hint else "暂无有效采样")
                self.center(i)

    def restore(self):
        if self.window is None:
            self.follow = True
        for i in self.indices:
            self.plots[i].enableAutoRange(axis=pg.ViewBox.YAxis)
        self.apply_range(visible_only=True)
        self.clear_cursor()
        self.update_stats()

    def apply_range(self, *, visible_only=False):
        if self.window is not None:
            right = self.last_drawn_time if self.rows else self.window
            left = right - self.window
        elif self.x.size:
            left, right = float(self.x.min()), float(self.x.max())
            if left == right:
                left, right = left - 0.001, right + 0.001
            elif len(self.rows) > 1 and self.rows[-2][1] is None:
                right += (right - left) * 0.015
        else:
            left, right = 0., 1.
        self.synced_x = left, right
        for plot in ([self.plots[i] for i in self.indices] if visible_only else self.plots):
            plot.setXRange(left, right, padding=0)

    def set_window(self, seconds):
        self.window = seconds
        self.apply_range(visible_only=True)
        self.update_stats()

    def update_stats(self):
        self.place_events()
        self.read_cursors()
        if self.stats_bar.isHidden():
            return
        left, right = self.plots[self.indices[0]].getViewBox().viewRange()[0]
        if self.window is None and self.follow and self.x.size:
            left, right = self.x.min(), self.x.max()
        if self.scope_range.currentIndex():
            if len(self.positions) != 2:
                self.stats.set_groups(("—",))
                return
            left, right = sorted(self.x[self.positions])
        field = self.selection.currentData()
        curve = self.curves[field]
        data = curve.yData if curve.isVisible() else None
        values = data[(self.x >= left) & (self.x <= right) & np.isfinite(data)] if data is not None else []
        if not len(values):
            self.stats.set_groups(("—",))
            return
        channel = self.selection.currentText().split("  /  ")[0]
        fields = [f"{left:.8g} 至 {right:.8g} s", f"{channel} 有效 {len(values)} 点",
                  f"最小 {values.min():.7g}", f"最大 {values.max():.7g}", f"均值 {values.mean():.7g}"]
        if self.more.isChecked():
            fields.extend((f"峰峰 {np.ptp(values):.4g}", f"总体 σ {values.std():.6g}",
                           f"RMS {np.sqrt(np.mean(values**2)):.4g}", f"中位数 {np.median(values):.6g}"))
            if field.startswith("adc_ch"):
                fields.append("RMS 含直流")
        if len(values) == 1:
            fields.append("单个样本，无法评估波动")
        self.stats.set_groups(fields[:2], fields[2:5], fields[5:])
