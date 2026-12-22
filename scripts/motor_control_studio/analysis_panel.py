"""Select intervals on a replay. Computation reads the file, never a chart or a live input."""

from pathlib import Path

import pyqtgraph as pg
from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import (QComboBox, QDoubleSpinBox, QFormLayout, QGridLayout, QHBoxLayout,
                               QLabel, QMenu, QToolButton, QVBoxLayout, QWidget, QWidgetAction)

from .panels import FILE_IO, button, label
from .performance import PAIRS, analyze


def number(value, suffix, limit=1e10):
    box = QDoubleSpinBox()
    box.setDecimals(6 if suffix == " s" else 1)
    box.setRange(0, limit)
    box.setValue(value)
    box.setSuffix(suffix)
    return box


class Analysis(QWidget):
    def __init__(self, experiments):
        super().__init__()
        self.e = experiments
        self.r = experiments.w.records
        self.c = self.r.charts
        self.path = None
        self.segment = 1
        self.plot = None
        self.region = pg.LinearRegionItem(brush=(0, 127, 120, 21), pen="#007b74", swapMode="sort")
        self.region.setZValue(-2)
        self.region.sigRegionChanged.connect(self.adjust)
        self.step = pg.InfiniteLine(angle=90, pen=pg.mkPen("#8e5e22", style=Qt.PenStyle.DotLine),
                                    label="阶跃", labelOpts={"position": .85, "color": "#924c19"})
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 0)
        bar = QHBoxLayout()
        self.pair = QComboBox()
        for key, (_, _, unit, _) in PAIRS.items():
            self.pair.addItem(f"{key}  /  {unit}", key)
        self.pair.currentIndexChanged.connect(self.select_pair)
        self.start, self.stop = number(0, " s"), number(1, " s")
        for field in (self.start, self.stop):
            field.editingFinished.connect(self.move)
            field.setToolTip("相对段首帧的时间，允许跨页")
        self.run = button("控制性能分析", self.compute, "primary")
        self.options = QToolButton()
        self.options.setText("阈值")
        self.options.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self.options)
        form = QWidget()
        thresholds = QFormLayout(form)
        self.low, self.high, self.band = [number(x, " %", 100) for x in (10, 90, 2)]
        for name, field in zip(("上升起点", "上升终点", "调节带 ±"), (self.low, self.high, self.band)):
            thresholds.addRow(name, field)
        act = QWidgetAction(menu)
        act.setDefaultWidget(form)
        menu.addAction(act)
        self.options.setMenu(menu)
        for widget in (self.pair, self.start, QLabel("至"), self.stop, self.options, self.run):
            bar.addWidget(widget)
        layout.addLayout(bar)
        bar.addStretch()
        self.saved = QComboBox()
        self.saved.activated.connect(self.review)
        self.saved.setMinimumContentsLength(10)
        self.saved.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        layout.addWidget(self.saved)
        self.grid = QWidget()
        cells = QGridLayout(self.grid)
        cells.setContentsMargins(0, 0, 0, 0)
        cells.setVerticalSpacing(0)
        self.grid.setMinimumHeight(94)
        self.values = {}
        for n, (key, name) in enumerate((("Tr", "上升时间 Tr"), ("Tp", "峰值时间 Tp"), ("Mp", "超调量 Mp"),
                                        ("Ts", "调节时间 Ts"), ("steady_error", "稳态误差"),
                                        ("RMSE", "RMSE"), ("maximum", "最大绝对误差"), ("IAE", "IAE"), ("ISE", "ISE"))):
            row, col = divmod(n, 5)
            value = QLabel("—", objectName="analysisValue")
            self.values[key] = value
            cells.addWidget(QLabel(name, objectName="metricName"), row*2, col)
            cells.addWidget(value, row*2+1, col)
        layout.addWidget(self.grid)
        self.message = label()
        layout.addWidget(self.message)
        self.hide()
        self.c.preset_changed.connect(self.relocate)
        self.c.timebase.toggled.connect(self.relative)
        self.r.page_ready.connect(self.open_page)

    def reset(self):
        self.grid.hide()
        self.saved.hide()
        self.step.hide()
        self.message.setText("拖动绿色区间或输入起止时间，可跨页。仅使用已保存的设备有效参考与反馈。")

    def open_page(self, path, segment):
        changed = self.path != path or self.segment != segment
        self.path, self.segment = path, segment
        self.show()
        if self.c.absolute:
            self.c.timebase.setChecked(False)
        if changed:
            self.reset()
        if changed and len(self.c.x):
            if any(row and row.get("mode") == 2 for _, row in self.c.rows):
                self.pair.setCurrentIndex(0)
                self.select_pair()
            self.region.setRegion((float(self.c.x[0]), float(self.c.x[-1])))
            self.adjust()
            self.history()
        self.relocate()

    def relative(self):
        self.region.setVisible(not self.c.absolute)
        self.step.hide()
        self.run.setEnabled(not self.c.absolute)
        if self.c.absolute:
            self.message.setText("分析使用相对时间，请取消原 PL 时间。")

    def history(self):
        self.saved.clear()
        entry = self.e.index.get(str(self.path.absolute()), {})
        for n, result in enumerate(entry.get("analyses", []), 1):
            if result["segment"] == self.segment:
                lo, hi = result["interval"]
                self.saved.addItem(f"已保存分析 {n}    /    {result['pair']}    {lo:g} – {hi:g} s", result)
        if self.saved.count():
            self.saved.show()
            self.review(self.saved.count()-1)

    def review(self, n):
        self.saved.setCurrentIndex(n)
        data = self.saved.itemData(n)
        if data:
            if self.c.absolute:
                self.c.timebase.setChecked(False)
            self.pair.setCurrentIndex(self.pair.findData(data["pair"]))
            for box, val in zip((self.low, self.high, self.band), data["thresholds"]):
                box.setValue(val)
            self.region.setRegion(data["interval"])
            self.adjust()
            self.select_pair()
            self.present(data)

    def select_pair(self):
        self.grid.hide()
        self.step.hide()
        self.c.choose({"速度": (3,), "位置": (2,), "Id": (1, 12), "Iq": (1, 12)}[self.pair.currentData()])
        self.relocate()

    def relocate(self):
        if not self.path:
            return
        if self.plot is not None:
            self.plot.removeItem(self.region)
            self.plot.removeItem(self.step)
        field = PAIRS[self.pair.currentData()][1]
        idx = next((i for i in self.c.indices if any(s[1] == field for s in self.c.series[i])), None)
        self.plot = None if idx is None else self.c.plots[idx]
        if self.plot is not None:
            self.plot.addItem(self.region, ignoreBounds=True)
            self.plot.addItem(self.step, ignoreBounds=True)
            self.region.setVisible(not self.c.absolute)

    def adjust(self):
        for editor, value in zip((self.start, self.stop), self.region.getRegion()):
            with QSignalBlocker(editor):
                editor.setValue(value)
        self.grid.hide()
        self.step.hide()

    def move(self):
        self.region.setRegion((self.start.value(), self.stop.value()))

    def compute(self):
        if not self.path or self.c.absolute:
            return
        if self.start.value() >= self.stop.value():
            self.message.setText("终点时间必须大于起点时间。")
            return
        self.select_pair()
        self.move()
        path, segment = self.path, self.segment
        key = str(path.absolute())
        entry = self.e.index[key]
        device = (entry.get("snapshot") or {}).get("设备回读 · null 表示未知", {})
        zero = device.get("qep_feedback_epoch") if (device.get("position_flags") or 0) & 1 else None
        pair = self.pair.currentData()
        args = [field.value() for field in (self.low, self.high, self.band)]
        lo, hi = self.region.getRegion()
        self.message.setText("正在读取完整区间…")
        self.run.setEnabled(False)

        def work():
            stat = path.stat()
            if [stat.st_size, stat.st_mtime_ns] != entry["file"]:
                raise ValueError("文件已改变，请重新打开")
            return analyze(path, pair, lo, hi, segment, *args, zero=zero)

        def finish(data):
            self.run.setEnabled(not self.c.absolute)
            entry.setdefault("analyses", []).append(data)
            if entry.get("raw"):
                self.e.library.save(key, entry)
            else:
                self.e.persist()
            if (path, segment) == (self.path, self.segment):
                self.history()
                self.e.w.report(f"分析已完成 · {entry['name']} · {len(entry['analyses'])} 个区间")

        def failed(message):
            self.run.setEnabled(not self.c.absolute)
            self.message.setText(message)
            self.e.w.report(message)

        self.e.library.jobs.submit(work, finish, failed, FILE_IO)

    def present(self, data):
        self.grid.show()
        self.c.stats_action.setChecked(False)
        unit = data["unit"]
        for key, field in self.values.items():
            suffix = {"Mp": "%", "Tr": "s", "Tp": "s", "Ts": "s", "IAE": unit+"·s", "ISE": f"({unit})²·s"}.get(key, unit)
            field.setText(f"{data[key]:.5g} {suffix}" if key in data else "—")
        if "step" in data and not self.c.absolute:
            self.step.setPos(data["step"])
            self.step.show()
        low, high, band = data["thresholds"]
        lines = [f"有效 {data['samples']} 点   ·   时长 {data['span']:.5g} s   ·   中位间隔 {data.get('period', 0):.5g} s"
                 f"   ·   断点 {data.get('gaps', 0)}   ·   Tr {low:g}%–{high:g}%   ·   Ts ±{band:g}%"]
        if "initial" in data:
            lines.append(f"阶跃 {data['step']:.6g} s   ·   阶跃前均值 {data['initial']:.5g}   ·   参考平台中位数 {data['target']:.5g} {unit}")
        if "final" in data:
            lines.append(f"末段 20%（至少 4 点）均值 {data['final']:.5g} {unit}   ·   误差带按稳态与初值之差计算")
        self.message.setToolTip("\n".join(lines))
        self.message.setText("\n".join([lines[0], "    ".join(lines[1:]), *data["warnings"]]).strip())
