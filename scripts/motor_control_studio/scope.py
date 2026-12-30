"""Common live / replay scope controls. All measurements use the original series."""

import numpy as np
import pyqtgraph as pg
from pyqtgraph.graphicsItems.LegendItem import ItemSample
from PySide6.QtCore import QEvent, QPoint, QRectF, Qt
from PySide6.QtGui import QAction, QActionGroup, QColor, QImage, QPainter, QShortcut
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
                               QFormLayout, QMenu, QToolButton, QFileDialog, QMessageBox)

from .style import AXIS_TEXT, CURVE_COLORS
from .telemetry import REFERENCE_FIELDS


# Line style encodes the role, never the channel. Reuse the same pens in
# replay, custom layouts, comparison and the two position panels.
REFERENCES = frozenset(REFERENCE_FIELDS) | {
    "ud_ref_v", "uq_ref_v", "adopted_position_mm", "adopted_speed_mm_s",
    "position_loop_speed_ref_mm_s", "v_plan_mm_s", "e4_target",
}
PALETTE = ("#00786D", "#C45418", "#8644AD", "#1D5BAA", "#BC2852",
           "#806100", "#1581AA", "#4A761B", "#55324C", "#1B344B",
           "#D115CA", "#4212C2", "#928262", "#D04A88", "#6282E2", "#821212")
DEFAULT_COLORS = dict(zip(CURVE_COLORS, PALETTE))


def signal_pen(key, color, width=1.7):
    style = Qt.PenStyle.DashLine if key in REFERENCES else Qt.PenStyle.SolidLine
    pen = pg.mkPen(color, width=width, style=style)
    pen.setCapStyle(Qt.PenCapStyle.FlatCap)
    return pen


class LegendLine(ItemSample):
    """Long enough to see several dashes even at the widest pen setting."""

    def __init__(self, item):
        super().__init__(item)
        self.setFixedWidth(44)

    def boundingRect(self):
        return QRectF(0, 0, 44, 20)

    def paint(self, painter, *args):
        if self.item.isVisible():
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(self.item.opts["pen"])
            painter.drawLine(0, 10, 44, 10)
        else:
            super().paint(painter, *args)


def distinct(color, used):
    rgb = QColor(color).getRgb()[:3]
    # White plot background. Exclude old layouts with very light custom pens.
    if sum(weight*(v/255)**2.2 for weight, v in zip((.2126, .7152, .0722), rgb)) > .30:
        return False
    return all(sum((a-b)**2 for a, b in zip(rgb, prev)) >= 58**2 for prev in used)


class ScopeTools:
    def setup_scope(self):
        self.positions = []
        self.pinned = False
        self.hover_at = None
        self.hairs = []
        self.tools()
        self.second = []
        self.legends = []
        self.hints = []
        self.targets = {}
        self.hint = None
        self.styles = {}
        self.mode_button = QToolButton(self)
        self.mode_button.setText("游标")
        self.mode_button.setToolTip("悬停查看，单击固定读数 · 两次单击设置 A、B 游标")
        self.mode_button.setCheckable(True)
        self.mode_button.toggled.connect(self.measure)
        self.scope_range = QComboBox()
        self.scope_range.addItems(["当前视野", "两游标之间"])
        self.scope_range.currentIndexChanged.connect(self.update_stats)
        for i, plot in enumerate(self.plots):
            legend = plot.addLegend(offset=(-8, 4), colCount=5, brush=pg.mkBrush(255, 255, 255, 215),
                                    labelTextColor=AXIS_TEXT, labelTextSize="10pt", horSpacing=4, sampleType=LegendLine)
            self.legends.append(legend)
            view = plot.getViewBox()
            view.sigResized.connect(lambda _, n=i: self.fit_legend(n))
            v, h = [pg.InfiniteLine(angle=a, pen=pg.mkPen("#6F889C")) for a in (90, 0)]
            tip = pg.TextItem(color="#173F4C", fill=pg.mkBrush(246, 253, 252, 242), border="#4B8E88")
            for item in (v, h, tip):
                plot.addItem(item, ignoreBounds=True)
                item.setZValue(10 if item is tip else 3)
                item.hide()
            self.hairs.append((v, h, tip))
            plot.viewport().installEventFilter(self)
            plot.scene().sigMouseMoved.connect(lambda pos, n=i: self.probe(n, pos))
            other = pg.InfiniteLine(angle=90, pen=pg.mkPen("#ad5525", style=Qt.PenStyle.DashLine))
            other.hide()
            plot.addItem(other, ignoreBounds=True)
            self.second.append(other)
            plot.setMenuEnabled(False)
            plot.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            plot.customContextMenuRequested.connect(lambda pos, n=i: self.context(n, pos))
            hint = pg.TextItem(color="#547080", anchor=(.5, .5))
            plot.addItem(hint, ignoreBounds=True)
            self.hints.append(hint)
            plot.getViewBox().sigRangeChanged.connect(lambda *_, n=i: self.center(n))
        for key, curve in self.curves.items():
            curve.visibleChanged.connect(lambda k=key: self.sync_visible(k))
        self.drag_mode("平移")

    def tools(self):
        self.drag_buttons = {}
        group = QActionGroup(self)
        for mode in ("平移", "框选放大", "仅横轴", "仅纵轴"):
            item = QAction(mode, self, checkable=True)
            item.triggered.connect(lambda _, name=mode: self.drag_mode(name))
            self.drag_buttons[mode] = item
            group.addAction(item)
        self.escape = QShortcut(Qt.Key.Key_Escape, self)
        self.escape.activated.connect(self.clear_cursor)

    def snapshot(self):
        image = QImage(self.size() * 2, QImage.Format.Format_RGB32)
        image.fill(Qt.GlobalColor.white)
        painter = QPainter(image)
        painter.scale(2, 2)
        try:
            self.render(painter, QPoint())
        finally:
            painter.end()
        return image

    def export_view(self):
        path, _ = QFileDialog.getSaveFileName(self, "导出当前波形视野", "waveform.png", "PNG (*.png)")
        if path and not self.snapshot().save(path, "PNG"):
            QMessageBox.warning(self, "导出波形", "文件未保存，请核对路径和可写权限。")

    def fit_legend(self, index):
        legend = self.legends[index]
        if not legend.items:
            return
        # Adapt to the actual plot width instead of clipping the last channels.
        width = self.plots[index].getViewBox().width() - 24
        per_item = max(label.width() for _, label in legend.items) + 58
        legend.setColumnCount(max(1, min(len(legend.items), int(width / per_item))))

    def resolve_colors(self):
        # Reserve even hidden channels, so a legend click cannot change any pen.
        for lines in self.series:
            used = []
            for _, key, *_ in lines:
                color = self.colors[key]
                if not distinct(color, used):
                    color = next((c for c in PALETTE if distinct(c, used)), color)
                    self.set_color(key, color, resolve=False)
                used.append(QColor(color).getRgb()[:3])

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Type.Wheel, QEvent.Type.MouseButtonDblClick):
            for i in self.indices:
                plot = self.plots[i]
                if watched is not plot.viewport():
                    continue
                view = plot.getViewBox()
                point = plot.mapToScene(event.position().toPoint())
                if not view.sceneBoundingRect().contains(point):
                    break
                if event.type() == QEvent.Type.MouseButtonDblClick:
                    self.restore()
                    return True
                if self.drag != "仅纵轴" and event.angleDelta().y():
                    center = view.mapSceneToView(point).x()
                    left, right = view.viewRange()[0]
                    scale = .82 ** (event.angleDelta().y() / 120.)
                    plot.setXRange(center + (left-center)*scale, center + (right-center)*scale, padding=0)
                    self.manual_view(i, (True, False))
                    return True
        if event.type() == QEvent.Type.Leave and not self.pinned:
            self.hide_tip()
        return super().eventFilter(watched, event)

    def hide_tip(self):
        self.hover_at = None
        for v, h, tip in self.hairs:
            v.hide()
            h.hide()
            tip.hide()

    def probe(self, index, pos, *, pin=False):
        if self.pinned and not pin:
            return
        view = self.plots[index].getViewBox()
        if (not self.rows or not view.sceneBoundingRect().contains(pos)
                or self.legends[index].sceneBoundingRect().contains(pos)):
            if not self.pinned:
                self.hide_tip()
            return
        point = view.mapSceneToView(pos)
        nearest = []
        for title, key, *_ in self.series[index]:
            curve = self.curves[key]
            data = curve.yData
            if not curve.isVisible() or data is None:
                continue
            valid = np.flatnonzero(np.isfinite(data))
            if len(valid):
                n = valid[np.argmin(np.abs(self.x[valid] - point.x()))]
                nearest.append((abs(self.x[n] - point.x()), abs(data[n] - point.y()), key, title, n, data[n]))
        if not nearest:
            self.hide_tip()
            return
        self.hover_at = index, pos
        _, _, key, title, n, _ = min(nearest)
        if pin:
            if not self.positions:
                self.selection.setCurrentIndex(self.selection.findData(key))
            self.place(self.x[n])
            self.pinned = True
            self.pinned_signal = index, key, title
        self.show_probe(index, key, title, n)

    def show_probe(self, index, key, title, n):
        view = self.plots[index].getViewBox()
        at, value = self.x[n], self.curves[key].yData[n]
        for i in self.indices:
            vertical, horizontal, tip = self.hairs[i]
            vertical.setValue(at)
            vertical.show()
            horizontal.setVisible(i == index)
            tip.setVisible(True)
            if i != index:
                bounds = self.plots[i].getViewBox().viewRect()
                values = []
                for name, k, *_ in self.series[i]:
                    curve = self.curves[k]
                    y = curve.yData
                    if curve.isVisible() and y is not None and n < len(y) and np.isfinite(y[n]):
                        values.append(f"{name} {y[n]:.6g} {self.units[k]}")
                tip.setVisible(bool(values))
                tip.setAnchor((1 if at > bounds.center().x() else 0, .5))
                tip.setText("\n".join(values))
                tip.setPos(at, bounds.center().y())
            if i == index:
                horizontal.setValue(value)
                center = view.viewRect().center()
                tip.setAnchor((1 if at > center.x() else 0, 1 if value < center.y() else 0))
                tip.setText(f"{title}  {value:.7g} {self.units[key]}\nt  {at:.7f} s")
                tip.setPos(at, value)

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
        self.drag_buttons[mode].setChecked(True)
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
        # Older layouts stored arbitrary line styles. Keep their widths only.
        pen = signal_pen(key, self.colors[key], width or self.curves[key].opts["pen"].widthF())
        self.curves[key].setPen(pen)
        self.styles[key] = [pen.style().value, pen.widthF()]

    def context(self, index, pos):
        menu = QMenu(self)
        menu.addActions(list(self.drag_buttons.values()))
        menu.addAction("手动设置轴限…", lambda: self.axes(index))
        menu.addAction("恢复当前片段", self.restore)
        menu.addAction("纵轴自动缩放", lambda: self.plots[index].enableAutoRange(axis=pg.ViewBox.YAxis))
        menu.addAction("清除游标  Esc", self.clear_cursor)
        menu.addAction("导出当前视野…", self.export_view)
        menu.addAction(self.stats_action)
        if not self.position_view:
            menu.addAction(self.timebase)
        menu.addSeparator()
        for title, key, *_ in self.series[index]:
            if self.position_view and not self.curves[key].isVisible():
                continue
            line = menu.addMenu(title)
            if not self.position_view:
                line.addAction(self.channels[key])
            for name, color in (("青", "#007778"), ("蓝", "#2264ad"), ("橙", "#D87C18"), ("紫", "#754591")):
                line.addAction(name, lambda checked=False, k=key, c=color: self.set_color(k, c))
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
