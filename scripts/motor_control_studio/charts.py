"""Linked instrument views shared by the trend monitor and trace reader."""

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtGui import QActionGroup, QFontMetrics
from PySide6.QtWidgets import QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QMenu, QToolButton, QVBoxLayout, QWidget

from .style import AXIS_LINE, AXIS_TEXT, CURSOR, PLOT_BG
from .telemetry import ADC_PANELS, ADC_SERIES, PANELS, SERIES, TICK_HZ, measured

PLOT_PANELS = PANELS + ADC_PANELS
PLOT_SERIES = SERIES + ADC_SERIES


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
    def __init__(self):
        super().__init__()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.grid = QGridLayout()
        self.grid.setSpacing(6)
        outer.addLayout(self.grid, 1)
        self.plots, self.curves = [], {}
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
        self.selection.setAccessibleName("统计通道")
        for index, (title, unit, series) in enumerate(PLOT_PANELS):
            chart = pg.PlotWidget(background=PLOT_BG, axisItems={"left": ValueAxis("left")})
            frame = QFrame(objectName="waveform")
            inset = QVBoxLayout(frame)
            inset.setContentsMargins(6, 4, 6, 4)
            inset.addWidget(chart)
            self.frames.append(frame)
            chart.setMinimumHeight(88)
            for side in ("left", "bottom"):
                axis = chart.getAxis(side)
                axis.setTextPen(AXIS_TEXT)
                axis.setPen(AXIS_LINE)
            chart.setLabel("left", units=unit, color=AXIS_TEXT)
            chart.getAxis("left").enableAutoSIPrefix(False)
            chart.getAxis("bottom").enableAutoSIPrefix(False)
            chart.showGrid(x=True, y=True, alpha=0.14)
            chart.hideButtons()
            for name, key, _, _, color in series:
                pen_style = Qt.PenStyle.DashLine if "参考" in name else Qt.PenStyle.SolidLine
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
        outer.addWidget(self.stats_bar)
        self.stats_bar.hide()
        self.selection.currentIndexChanged.connect(self.update_stats)
        self.cursor = QLabel()
        self.cursor.setWordWrap(True)
        outer.addWidget(self.cursor)
        self.clear_cursor()
        self.set_preset((0, 1))
        self.plots[1].getAxis("left").setStyle(showValues=False)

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

    def set_preset(self, indices):
        self.indices = indices
        for frame in self.frames:
            self.grid.removeWidget(frame)
            frame.hide()
        for pos, index in enumerate(indices):
            frame = self.frames[index]
            row, col = divmod(pos, 2) if len(indices) > 2 else (pos, 0)
            self.grid.addWidget(frame, row, col, 1, 2 if len(indices) <= 2 or index == 4 else 1)
            frame.show()
        names = {line[1] for index in indices for line in PLOT_PANELS[index][2]}
        if self.selection.currentData() not in names:
            self.selection.setCurrentIndex(self.selection.findData(PLOT_PANELS[indices[0]][2][0][1]))
        self.update_titles()
        self.restore()

    def update_titles(self):
        for chart, (title, _, series) in zip(self.plots, PLOT_PANELS):
            legend = "&nbsp;&nbsp;".join(f'<span style="color:{color}">{"┄" if "参考" in name else "━"} {name}</span>'
                               for name, key, _, _, color in series if self.curves[key].isVisible())
            hint = "　当前无有效 dq 数据" if chart is self.plots[1] and self.dq_empty else ""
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
        for title, indices in (("电流监视", (0, 1)), ("三相电流", (0,)), ("dq 电流", (1,)),
                               ("速度与位置", (3, 2)), ("母线电流与电压", (5, 6)),
                               ("五图总览", tuple(range(5))), ("AN706 ADC 原码", (7,)), ("AN706 ADC 名义输入电压", (8,))):
            action = menu.addAction(title)
            presets.addAction(action)
            action.setCheckable(True)
            action.setChecked(indices == self.indices)
            if indices[0] >= len(PANELS):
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
            group = channels.addMenu(title)
            for name, key, *_ in series:
                action = group.addAction(name)
                action.setCheckable(True)
                action.setChecked(True)
                channel_actions[key] = action
                action.toggled.connect(self.curves[key].setVisible)
                action.toggled.connect(self.update_titles)
        pl = menu.addAction("原 PL 时间 (s)")
        pl.setCheckable(True)
        pl.toggled.connect(self.set_timebase)
        stats = menu.addAction("当前视野统计")
        self.stats_action = stats
        stats.setCheckable(True)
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
        title, unit, series = PLOT_PANELS[index]
        parts = []
        for line in series:
            if self.curves[line[1]].isVisible():
                value = measured(sample, line)
                parts.append(f"{line[0]} {value:.5g} {unit}" if value is not None else f"{line[0]} —")
        for marker in self.markers:
            marker.setPos(self.x[nearest])
            marker.show()
        self.cursor.setText(f"{title}　{self.x[nearest]:.6f} s　" + "　".join(parts))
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
        dq_empty = True
        for line in PLOT_SERIES:
            data = np.array([measured(sample, line) for _, sample in self.rows], dtype=float)
            self.curves[line[1]].setData(self.x, data, connect="finite")
            if line in PANELS[1][2] and np.isfinite(data).any():
                dq_empty = False
        if self.dq_empty != dq_empty:
            self.dq_empty = dq_empty
            self.plots[1].getAxis("left").setStyle(showValues=not dq_empty)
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
        data = curve.yData
        values = data[(self.x >= left) & (self.x <= right) & np.isfinite(data)] if data is not None else []
        result = f"{left:.4g} 至 {right:.4g} s　有效 {len(values)}"
        if len(values):
            result += (f"　均值 {values.mean():.7g}　总体 σ {values.std():.6g}　RMS {np.sqrt(np.mean(values**2)):.4g}"
                       f"　峰峰 {np.ptp(values):.4g}　最小 {values.min():.7g}　最大 {values.max():.7g}")
        if len(values) and field.startswith("adc_ch"):
            result += "　RMS 含直流"
        self.stats.setText(result)
