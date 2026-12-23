"""Common live / replay scope controls. All measurements use the original series."""

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
                               QFormLayout, QMenu, QToolButton)

from .style import AXIS_TEXT


class ScopeTools:
    def setup_scope(self):
        self.positions = []
        self.second = []
        self.legends = []
        self.hints = []
        self.targets = {}
        self.hint = None
        self.styles = {}
        self.mode_button = QToolButton()
        self.mode_button.setText("游标")
        self.mode_button.setToolTip("单击放置两条同步游标 · 右键调整坐标与线型")
        self.mode_button.setCheckable(True)
        self.mode_button.toggled.connect(self.measure)
        self.scope_range = QComboBox()
        self.scope_range.addItems(["当前视野", "两游标之间"])
        self.scope_range.currentIndexChanged.connect(self.update_stats)
        for i, plot in enumerate(self.plots):
            legend = plot.addLegend(offset=(-8, 4), colCount=5, brush=pg.mkBrush(255, 255, 255, 215),
                                    labelTextColor=AXIS_TEXT, labelTextSize="10pt", horSpacing=9)
            self.legends.append(legend)
            other = pg.InfiniteLine(angle=90, pen=pg.mkPen("#ad5525", style=Qt.PenStyle.DashLine))
            other.hide()
            plot.addItem(other, ignoreBounds=True)
            self.second.append(other)
            plot.setMenuEnabled(False)
            plot.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            plot.customContextMenuRequested.connect(lambda pos, n=i: self.context(n, pos))
            plot.setToolTip("拖动平移或框选，滚轮缩放。右键设置坐标、线型及测量。")
            hint = pg.TextItem(color="#547080", anchor=(.5, .5))
            plot.addItem(hint, ignoreBounds=True)
            self.hints.append(hint)
            plot.getViewBox().sigRangeChanged.connect(lambda *_, n=i: self.center(n))
        for key, curve in self.curves.items():
            curve.visibleChanged.connect(lambda k=key: self.sync_visible(k))
        self.drag_mode("平移")

    def center(self, i):
        view = self.plots[i].getViewBox().viewRange()
        self.hints[i].setPos(sum(view[0])/2, sum(view[1])/2)

    def sync_visible(self, key):
        if hasattr(self, "channels") and key in self.channels:
            self.channels[key].setChecked(self.curves[key].isVisible())
            self.update_stats()

    def measure(self, enabled):
        if enabled:
            self.previous_more = self.more.isChecked()
            self.stats_action.setChecked(True)
            self.more.setChecked(True)
            self.scope_range.setCurrentIndex(1)
            if self.x.size:
                bounds = self.plots[self.indices[0]].viewRange()[0]
                self.clear_cursor()
                for fraction in (.3, .7):
                    self.place(bounds[0] + fraction*(bounds[1]-bounds[0]))
        else:
            self.clear_cursor()
            self.scope_range.setCurrentIndex(0)
            self.more.setChecked(getattr(self, "previous_more", False))

    def place(self, target):
        valid = [i for i, (_, s) in enumerate(self.rows) if s is not None]
        if not valid:
            return
        n = min(valid, key=lambda j: abs(self.x[j]-target))
        if len(self.positions) == 2:
            self.clear_cursor()
        self.locked.emit()
        markers = self.second if self.positions else self.markers
        self.positions.append(n)
        for marker in markers:
            marker.setPos(self.x[n])
            marker.show()
        self.read_cursors()
        self.update_stats()

    def read_cursors(self):
        points = self.positions
        if not points or max(points) >= len(self.rows):
            return
        at = [self.x[j] for j in points]
        text = [f"A  {at[0]:.6f} s"]
        if len(points) == 2:
            dt = at[1]-at[0]
            hz = f"{1/abs(dt):.6g} Hz" if dt else "不可用"
            text += [f"B  {at[1]:.6f} s", f"Δt  {dt:.6g} s", f"1/Δt  {hz}"]
        else:
            text.append("再次单击设置 B")
        readings = []
        key = self.selection.currentData()
        if key in self.curves and self.curves[key].isVisible():
            y = self.curves[key].yData
            if y is not None and len(y) == len(self.x):
                unit = self.units[key]
                channel = self.selection.currentText().split("  /  ")[0]
                vals = [y[i] for i in points]
                for name, val in zip(("A", "B"), vals):
                    readings.append(f"{channel} · {name}  {val:.6g} {unit}" if np.isfinite(val) else f"{channel} · {name}  —")
                if len(vals) == 2:
                    delta = vals[1]-vals[0]
                    readings.append(f"Δy  {delta:+.6g} {unit}" if np.isfinite(delta) else "Δy  —")
        self.cursor.set_groups(text, readings)
        self.cursor.show()

    def drag_mode(self, mode):
        self.drag = mode
        for plot in self.plots:
            view = plot.getViewBox()
            view.setMouseMode(pg.ViewBox.RectMode if mode == "框选放大" else pg.ViewBox.PanMode)
            view.setMouseEnabled(x=mode != "仅纵轴", y=mode != "仅横轴")

    def axes(self, index):
        dialog = QDialog(self)
        dialog.setWindowTitle("手动设置轴限")
        layout = QFormLayout(dialog)
        editors = []
        for label, value in zip(("时间下限 (s)", "时间上限 (s)", "纵轴下限", "纵轴上限"),
                                np.ravel(self.plots[index].viewRange())):
            box = QDoubleSpinBox()
            box.setDecimals(7)
            box.setRange(-1e14, 1e14)
            box.setValue(float(value))
            layout.addRow(label, box)
            editors.append(box)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addRow(buttons)
        if dialog.exec():
            x1, x2, y1, y2 = [b.value() for b in editors]
            if x1 < x2 and y1 < y2:
                self.plots[index].setRange(xRange=(x1, x2), yRange=(y1, y2), padding=0)
                self.manual_view(index, (True, True))

    def configure(self, key, style=None, width=None):
        pen = self.curves[key].opts["pen"]
        if style:
            pen.setStyle(Qt.PenStyle(style))
        if width:
            pen.setWidthF(width)
        self.curves[key].setPen(pen)
        self.styles[key] = [pen.style().value, pen.widthF()]

    def context(self, index, pos):
        menu = QMenu(self)
        for name in ("框选放大", "平移", "仅横轴", "仅纵轴"):
            a = menu.addAction(name, lambda checked=False, m=name: self.drag_mode(m))
            a.setCheckable(True)
            a.setChecked(self.drag == name)
        menu.addAction("手动设置轴限…", lambda: self.axes(index))
        menu.addAction("自动缩放 / 恢复视图", self.restore)
        menu.addAction(self.stats_action)
        menu.addAction(self.timebase)
        menu.addSeparator()
        for title, key, *_ in self.series[index]:
            line = menu.addMenu(title)
            line.addAction(self.channels[key])
            for name, color in (("青", "#007778"), ("蓝", "#2264ad"), ("橙", "#D87C18"), ("紫", "#754591")):
                line.addAction(name, lambda checked=False, k=key, c=color: self.set_color(k, c))
            for name, style in (("实线", 1), ("虚线", 2), ("点线", 3)):
                line.addAction(name, lambda checked=False, k=key, s=style: self.configure(k, style=s))
            for width in (1, 1.7, 2.5, 3.5):
                line.addAction(f"线宽 {width}", lambda checked=False, k=key, v=width: self.configure(k, width=v))
        menu.exec(self.plots[index].mapToGlobal(pos))
        menu.deleteLater()

    def move_signal(self, key, target):
        source = next(i for i, lines in enumerate(self.series) if any(line[1] == key for line in lines))
        if source == target or self.units[key] != self.panel_units[target]:
            return
        entry = next(line for line in self.series[source] if line[1] == key)
        self.series[source] = tuple(line for line in self.series[source] if line[1] != key)
        self.series[target] += (entry,)
        self.plots[source].removeItem(self.curves[key])
        self.plots[target].addItem(self.curves[key])
        self.targets[key] = target

    def route(self, key, target):
        self.move_signal(key, target)
        self.channels[key].setChecked(True)
        self.set_preset(tuple(dict.fromkeys((*self.indices, target))))

    def target_menu(self, menu):
        menu.clear()
        for i in self.indices:
            group = menu.addMenu(f"图 {self.indices.index(i)+1}  /  {self.panel_units[i]}")
            for key, unit in self.units.items():
                if unit == self.panel_units[i]:
                    title = self.selection.itemText(self.selection.findData(key))
                    group.addAction(title, lambda checked=False, k=key, n=i: self.route(k, n))
