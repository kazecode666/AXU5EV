"""Linked instrument views shared by the trend monitor and trace reader."""

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QActionGroup, QFontMetrics, QColor
from PySide6.QtWidgets import QCheckBox, QComboBox, QFrame, QSplitter, QPushButton, QHBoxLayout, QLabel, QMenu, QToolButton, QVBoxLayout, QWidget

from .style import AXIS_LINE, AXIS_TEXT, CURSOR, PLOT_BG
from .telemetry import ADC_PANELS, ENCODER_PANELS, PANELS, TICK_HZ, display_value

MOTION, PHASES, DQ, ENCODER = (3, 2), (0, 11), (1, 12), (9, 10)
PRESETS = (("速度与位置", MOTION), ("三相电流", PHASES), ("dq 电流", DQ), ("编码器", ENCODER))
# Keep the original combined views for legacy records. Move the actual curves
# between plots instead of maintaining two copies of each sample stream.
PLOT_PANELS = PANELS + ADC_PANELS + ENCODER_PANELS + (
    ("三相和", "A", ()), ("q 轴电流", "A", ()),
)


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


class Charts(QWidget):
    locked = Signal()
    preset_changed = Signal(tuple)

    def __init__(self):
        super().__init__()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.splitter = QSplitter(Qt.Orientation.Vertical)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(6)
        outer.addWidget(self.splitter, 1)
        self.solo = None
        self.full_sizes = []
        self.previous_stat = None
        self.colors = {}
        self.zoom_buttons = []
        self.plots, self.curves = [], {}
        self.series = [lines for _, _, lines in PLOT_PANELS]
        self.markers = []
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
        self.selection.setMaximumWidth(205)
        self.selection.setAccessibleName("统计通道")
        for index, (title, unit, series) in enumerate(PLOT_PANELS):
            chart = pg.PlotWidget(background=PLOT_BG, axisItems={"left": ValueAxis("left")})
            frame = QFrame(objectName="waveform")
            inset = QVBoxLayout(frame)
            inset.setContentsMargins(6, 4, 6, 4)
            inset.addWidget(chart)
            self.frames.append(frame)
            self.splitter.addWidget(frame)
            zoom = QPushButton("放大", frame, objectName="plotZoom")
            zoom.setFixedSize(30, 24)
            zoom.move(10, 6)
            zoom.setToolTip("最大化此图 / 还原")
            zoom.clicked.connect(lambda _, i=index: self.maximize(i))
            self.zoom_buttons.append(zoom)
            chart.setMinimumHeight(54)
            for side in ("left", "bottom"):
                axis = chart.getAxis(side)
                axis.setTextPen(AXIS_TEXT)
                axis.setPen(AXIS_LINE)
            chart.setLabel("left", units=unit, color=AXIS_TEXT)
            chart.getAxis("left").setWidth(76)
            chart.getAxis("left").enableAutoSIPrefix(False)
            chart.getAxis("bottom").enableAutoSIPrefix(False)
            chart.showGrid(x=True, y=True, alpha=0.14)
            chart.hideButtons()
            for name, key, _, _, color in series:
                pen_style = Qt.PenStyle.DashLine if "参考" in name else Qt.PenStyle.SolidLine
                if "参考" in name:
                    color = "#D87C18"
                self.colors[key] = color
                self.curves[key] = chart.plot(pen=pg.mkPen(color, width=1.7, style=pen_style), connect="finite")
                self.selection.addItem(f"{title.split('（')[0]} · {name} ({unit})", key)
            chart.getViewBox().sigRangeChangedManually.connect(lambda axes, i=index: self.manual_view(i, axes))
            chart.scene().sigMouseClicked.connect(lambda event, i=index: self.inspect_point(i, event))
            marker = pg.InfiniteLine(angle=90, pen=pg.mkPen(CURSOR, style=Qt.PenStyle.DotLine))
            chart.addItem(marker, ignoreBounds=True)
            marker.hide()
            self.markers.append(marker)
            self.plots.append(chart)
        self.stats_bar = QWidget()
        bar = QHBoxLayout(self.stats_bar)
        bar.setContentsMargins(0, 0, 0, 0)
        self.stats = QLabel()
        self.stats.setWordWrap(True)
        self.stats.setToolTip("RMS 含直流分量。观察噪声与波动时看总体 σ 和峰峰值。")
        bar.addWidget(self.selection)
        bar.addWidget(self.stats, 1)
        self.more = QCheckBox("详细统计")
        self.more.toggled.connect(self.update_stats)
        bar.addWidget(self.more)
        outer.addWidget(self.stats_bar)
        self.selection.currentIndexChanged.connect(self.update_stats)
        self.cursor = QLabel()
        self.cursor.setWordWrap(True)
        outer.addWidget(self.cursor)
        self.clear_cursor()
        self.set_preset(PHASES)
        for i in (1, 12):
            self.plots[i].getAxis("left").setStyle(showValues=False)

    def manual_view(self, source, axes):
        left, right = self.plots[source].getViewBox().viewRange()[0]
        # Axis drags in pyqtgraph may report both mouse-enabled axes.
        if not axes[0] or (left, right) == self.synced_x:
            return
        self.follow = False
        self.synced_x = left, right
        for index in self.indices:
            if index != source:
                self.plots[index].setXRange(left, right, padding=0)
        self.update_stats()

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
            if self.previous_stat not in (line[1] for line in self.series[index]):
                self.selection.setCurrentIndex(self.selection.findData(self.series[index][0][1]))
        else:
            self.solo = None
            self.selection.setCurrentIndex(self.selection.findData(self.previous_stat))
        for i in self.indices:
            self.frames[i].setVisible(self.solo in (None, i))
            self.zoom_buttons[i].setText("还原" if self.solo == i else "放大")
        if self.solo is None:
            self.resize_plots(self.full_sizes)

    def set_color(self, key, color):
        if not QColor(color).isValid():
            return
        self.colors[key] = color
        pen = self.curves[key].opts["pen"]
        pen.setColor(QColor(color))
        self.curves[key].setPen(pen)
        self.update_titles()

    def add_signal(self, key):
        index = next(i for i, lines in enumerate(self.series) if any(x[1] == key for x in lines))
        if index not in self.indices:
            for line in self.series[index]:
                self.channels[line[1]].setChecked(line[1] == key)
            self.set_preset((*self.indices, index))
        self.channels[key].setChecked(True)

    def set_preset(self, indices):
        indices = tuple(indices)
        if self.solo is not None:
            self.maximize(self.solo)
        self.indices = indices
        for source, target, moved in ((0, 11, (3,)), (1, 12, (1, 3))):
            split = target in indices
            if bool(self.series[target]) != split:
                lines = PANELS[source][2]
                self.series[source] = tuple(line for i, line in enumerate(lines) if i not in moved or not split)
                self.series[target] = tuple(lines[i] for i in moved) if split else ()
                a, b = (source, target) if split else (target, source)
                for i in moved:
                    curve = self.curves[lines[i][1]]
                    self.plots[a].removeItem(curve)
                    self.plots[b].addItem(curve)
        for frame in self.frames:
            frame.hide()
        for pos, index in enumerate(indices):
            frame = self.frames[index]
            self.splitter.insertWidget(pos, frame)
            frame.show()
            self.zoom_buttons[index].raise_()
        self.resize_plots([])
        names = {line[1] for index in indices for line in self.series[index]}
        for n in range(self.selection.count()):
            self.selection.view().setRowHidden(n, self.selection.itemData(n) not in names)
        self.selection.blockSignals(True)
        if self.selection.currentData() not in names:
            self.selection.setCurrentIndex(self.selection.findData(self.series[indices[0]][0][1]))
        self.selection.blockSignals(False)
        self.follow = True
        self.update_titles()
        self.show_rows(self.rows, self.window)
        self.restore()
        if indices in getattr(self, "presets", {}):
            self.presets[indices].setChecked(True)
        self.preset_changed.emit(indices)

    def update_titles(self):
        for i, chart in enumerate(self.plots):
            title = PLOT_PANELS[i][0]
            if i == 1 and 12 in self.indices:
                title = "d 轴电流"
            if i == 2 and getattr(self, "relative", False):
                title = "相对位置 · 本次反馈起点"
            if i == 10:
                title += " · " + getattr(self, "alignment", "对齐未知")
            legend = "&nbsp;&nbsp;".join(
                f'<span style="color:{self.colors[key]}">{"┄" if "参考" in name else "━"} {name}</span>'
                for name, key, _, _, color in self.series[i] if self.curves[key].isVisible())
            hint = "　当前无有效 dq 数据" if i in (1, 12) and self.dq_empty else ""
            chart.setTitle(f'{title}&nbsp;&nbsp;&nbsp;{legend}{hint}', size="10pt", color=AXIS_TEXT)
            chart.setLabel("bottom", "PL 时间" if self.absolute else "相对时间", units="s", color=AXIS_TEXT)

    def channel_button(self):
        button = QToolButton()
        button.setText("通道与预设")
        button.setToolTip("选择波形、通道及相对 / PL 时间；单击曲线区域读取游标")
        button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(button)
        presets = QActionGroup(menu)
        adc_presets, channel_actions = {}, {}
        self.channels = channel_actions
        self.presets = {}
        for title, indices in (*PRESETS, ("电流监视", (0, 1)), ("母线电流与电压", (5, 6)),
                               ("五图总览", tuple(range(5))), ("AN706 ADC 原码", (7,)), ("AN706 ADC 名义输入电压", (8,))):
            action = menu.addAction(title)
            presets.addAction(action)
            self.presets[indices] = action
            action.setCheckable(True)
            action.setChecked(indices == self.indices)
            if indices in ((7,), (8,)):
                adc_presets[indices] = action
                action.triggered.connect(lambda _, selected=indices: adc_view(selected))
            else:
                action.triggered.connect(lambda _, selected=indices: self.set_preset(selected))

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
        channels = menu.addMenu("显示通道")
        for title, _, series in PLOT_PANELS:
            if not series:
                continue
            group = channels.addMenu(title)
            for name, key, *_ in series:
                action = group.addAction(name)
                action.setCheckable(True)
                action.setChecked(True)
                channel_actions[key] = action
                action.toggled.connect(self.curves[key].setVisible)
                action.toggled.connect(self.update_titles)
                action.toggled.connect(self.update_stats)
        pl = menu.addAction("原 PL 时间 (s)")
        self.timebase = pl
        pl.setCheckable(True)
        pl.toggled.connect(self.set_timebase)
        stats = menu.addAction("当前视野统计")
        self.stats_action = stats
        stats.setCheckable(True)
        stats.setChecked(True)
        stats.toggled.connect(self.stats_bar.setVisible)
        stats.toggled.connect(self.update_stats)
        menu.addAction("恢复视野", self.restore)
        button.setMenu(menu)
        return button

    def set_timebase(self, absolute):
        self.absolute = absolute
        self.follow = True
        self.update_titles()
        self.clear_cursor()
        self.show_rows(self.rows, self.window)

    def clear_cursor(self):
        self.cursor.clear()
        self.cursor.hide()
        for marker in self.markers:
            marker.hide()

    def inspect_point(self, index, event):
        view = self.plots[index].getViewBox()
        if event.button() != Qt.MouseButton.LeftButton or not view.sceneBoundingRect().contains(event.scenePos()) or not self.rows:
            return
        target = view.mapSceneToView(event.scenePos()).x()
        if target < self.x.min() or target > self.x.max():
            self.clear_cursor()
            return
        nearest = int(np.abs(self.x - target).argmin())
        sample = self.rows[nearest][1]
        parts = []
        for i in self.indices:
            if self.solo not in (None, i):
                continue
            title, unit, _ = PLOT_PANELS[i]
            for line in self.series[i]:
                if self.curves[line[1]].isVisible():
                    value = display_value(sample, line)
                    name = (title if line[0] in ("实际", "参考") else "") + line[0]
                    parts.append(f"{name} {value:.5g} {unit}" if value is not None else f"{name} —")
        self.locked.emit()
        for marker in self.markers:
            marker.setPos(self.x[nearest])
            marker.show()
        self.cursor.setText(f"游标　{self.x[nearest]:.6f} s　" + "　".join(parts))
        self.cursor.show()

    def show_rows(self, rows, window=None):
        self.rows = tuple(rows)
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
        dq_empty = not any(sample and sample.get("groups", 0) & 12 and
                           any(display_value(sample, line) is not None for line in PANELS[1][2])
                           for _, sample in self.rows)
        for line in (line for i in self.indices for line in self.series[i]):
            data = np.array([display_value(sample, line) for _, sample in self.rows], dtype=float)
            self.curves[line[1]].setData(self.x, data, connect="finite")
        if self.dq_empty != dq_empty:
            self.dq_empty = dq_empty
            for i in (1, 12):
                self.plots[i].getAxis("left").setStyle(showValues=not dq_empty)
            self.update_titles()
        if self.follow:
            self.apply_range()
        self.update_stats()
        if not self.rows or (not self.cursor.isHidden() and not self.x.min() <= self.markers[0].value() <= self.x.max()):
            self.clear_cursor()

    def restore(self):
        self.follow = True
        for plot in self.plots:
            plot.enableAutoRange(axis=pg.ViewBox.YAxis)
        self.apply_range()
        self.clear_cursor()
        self.update_stats()

    def apply_range(self):
        if self.window is not None:
            right = max(self.window, self.last_drawn_time)
            left = right - self.window
        elif self.x.size:
            left, right = float(self.x.min()), float(self.x.max())
            if left == right:
                left, right = left - 0.001, right + 0.001
        else:
            left, right = 0., 1.
        self.synced_x = left, right
        for plot in self.plots:
            plot.setXRange(left, right, padding=0)

    def set_window(self, seconds):
        self.window = seconds
        self.restore()

    def update_stats(self):
        if self.stats_bar.isHidden():
            return
        left, right = self.plots[self.indices[0]].getViewBox().viewRange()[0]
        field = self.selection.currentData()
        curve = self.curves[field]
        data = curve.yData if curve.isVisible() else None
        values = data[(self.x >= left) & (self.x <= right) & np.isfinite(data)] if data is not None else []
        result = f"{left:.4g} 至 {right:.4g} s　有效 {len(values)}"
        if len(values):
            result += f"　最小 {values.min():.7g}　最大 {values.max():.7g}　均值 {values.mean():.7g}"
            if self.more.isChecked():
                result += f"　峰峰 {np.ptp(values):.4g}　总体 σ {values.std():.6g}　RMS {np.sqrt(np.mean(values**2)):.4g}"
        if len(values) and self.more.isChecked() and field.startswith("adc_ch"):
            result += "　RMS 含直流"
        self.stats.setText(result)
