"""Select intervals on a replay. Computation reads the file, never a chart or a live input."""

from pathlib import Path

import pyqtgraph as pg
from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import (QComboBox, QDoubleSpinBox, QFormLayout, QGridLayout, QHBoxLayout,
                               QLabel, QMenu, QToolButton, QVBoxLayout, QWidget, QWidgetAction)

from .panels import FILE_IO, button, label
from .performance import PAIRS, analyze, pair_problem, suggested_pair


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
        self.request = None
        self.file_id = None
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
        self.pair.setPlaceholderText("选择信号")
        for key, (_, _, unit, _) in PAIRS.items():
            self.pair.addItem(f"{key.lower()}  /  {unit}", key)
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
            field.valueChanged.connect(self.invalidate_result)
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
        self.saved.setPlaceholderText("查看已保存的分析…")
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
            value.setAlignment(Qt.AlignmentFlag.AlignRight)
            cells.addWidget(QLabel(name, objectName="metricName"), row*2, col, Qt.AlignmentFlag.AlignRight)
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
        self.saved.clear()
        self.saved.hide()
        self.step.hide()
        self.message.clear()
        self.message.setToolTip("拖动绿色区间或输入起止时间，可跨页。仅使用设备有效参考与反馈。")

    def open_page(self, path, segment):
        file_id = self.e.index.get(str(path.absolute()), {}).get("file")
        changed = (path, segment, file_id) != (self.path, self.segment, self.file_id)
        self.path, self.segment, self.file_id = path, segment, file_id
        self.show()
        if self.c.absolute:
            self.c.timebase.setChecked(False)
        if changed:
            self.reset()
            self.history()
            if self.saved.count():
                return
            pair = suggested_pair(self.c.rows)
            with QSignalBlocker(self.pair):
                self.pair.setCurrentIndex(self.pair.findData(pair) if pair else -1)
            self.region.setRegion((0, 0) if not self.c.x.size else (float(self.c.x[0]), float(self.c.x[-1])))
            self.adjust()
            if pair:
                self.select_pair()
            else:
                self.message.setText("当前页缺少有效控制模式或参考，请选取有效区间。")
        self.relocate()

    def relative(self):
        self.region.setVisible(not self.c.absolute)
        self.step.hide()
        self.run.setEnabled(not self.c.absolute and self.request is None)
        self.invalidate_result()
        self.message.setText("分析使用相对时间，请取消原 PL 时间。" if self.c.absolute else "")

    def history(self):
        self.saved.clear()
        entry = self.e.index.get(str(self.path.absolute()), {})
        for n, result in enumerate(entry.get("analyses", []), 1):
            if not isinstance(result, dict):
                continue
            pair = result.get("pair")
            if (result.get("segment") == self.segment and pair in PAIRS
                    and (result.get("reference"), result.get("feedback"), result.get("unit")) == PAIRS[pair][:3]
                    and len(result.get("interval", [])) == 2 and len(result.get("thresholds", [])) == 3
                    and result.get("samples") and "span" in result and "warnings" in result):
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
            with QSignalBlocker(self.pair):
                self.pair.setCurrentIndex(self.pair.findData(data["pair"]))
            for box, val in zip((self.low, self.high, self.band), data["thresholds"]):
                box.setValue(val)
            self.region.setRegion(data["interval"])
            self.adjust()
            self.select_pair()
            self.saved.setCurrentIndex(n)
            self.present(data)

    def select_pair(self):
        self.invalidate_result()
        self.message.clear()
        self.message.setToolTip("")
        pair = self.pair.currentData()
        if not pair:
            return
        issues = {pair_problem(row, pair) for _, row in self.c.rows if row}
        if issues and "" not in issues:
            self.message.setText("当前页 · " + "、".join(sorted(issues)))
        self.c.choose({"速度": (3,), "位置": (2,), "Id": (1, 12), "Iq": (1, 12)}[pair])
        self.relocate()

    def relocate(self):
        if not self.path:
            return
        if self.plot is not None:
            self.plot.removeItem(self.region)
            self.plot.removeItem(self.step)
        pair = self.pair.currentData()
        if not pair:
            self.plot = None
            return
        field = PAIRS[pair][1]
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
        self.invalidate_result()

    def invalidate_result(self):
        if not self.grid.isHidden():
            self.message.clear()
            self.message.setToolTip("")
        self.grid.hide()
        self.step.hide()
        self.saved.setCurrentIndex(-1)
        self.saved.setVisible(bool(self.saved.count()))

    def move(self):
        self.region.setRegion((self.start.value(), self.stop.value()))

    def compute(self):
        if not self.path or self.c.absolute:
            return
        if not self.pair.currentData():
            self.message.setText("请选择记录中的分析信号，核对控制模式和参考许可。")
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
        token = self.request = object()

        def current():
            return (token is self.request and (path, segment) == (self.path, self.segment)
                    and self.e.index.get(key) is entry
                    and self.pair.currentData() == pair and self.region.getRegion() == (lo, hi)
                    and args == [field.value() for field in (self.low, self.high, self.band)])

        def work():
            stat = path.stat()
            if [stat.st_size, stat.st_mtime_ns] != entry["file"]:
                raise ValueError("文件已改变，请重新打开")
            try:
                return analyze(path, pair, lo, hi, segment, *args, zero=zero)
            except ValueError as error:
                return str(error)

        def finish(data):
            if isinstance(data, str):
                failed(data)
                return
            show_result = current()
            self.request = None
            self.run.setEnabled(not self.c.absolute)
            if self.e.index.get(key) is not entry:
                return
            entry.setdefault("analyses", []).append(data)
            if entry.get("raw"):
                self.e.library.save(key, entry)
            else:
                self.e.persist()
            if show_result:
                self.history()
                self.e.w.report(f"分析已完成 · {entry['name']} · {len(entry['analyses'])} 个区间")

        def failed(message):
            show_error = current()
            self.request = None
            self.run.setEnabled(not self.c.absolute)
            if show_error:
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
