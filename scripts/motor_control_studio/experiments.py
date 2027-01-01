"""Local experiment index, recording evidence and read-only signal comparisons."""

import csv
import re
from datetime import datetime
import json
from pathlib import Path
from time import monotonic

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QSignalBlocker, Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox, QHeaderView, QTabWidget, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QMenu, QToolButton, QWidgetAction,
    QListWidgetItem, QPlainTextEdit, QSplitter, QStackedWidget, QVBoxLayout, QWidget,
)

from .diagnostic_values import first_cause, history_text
from .e42_recording import Evidence, summary
from .monitor import LIVE
from .panels import FILE_IO, armed_window, button, label, window_profile, window_span
from .parameters import EXIT_WARNING_FIRMWARE, build_label, config_for, version_matches
from .selection import Selection
from .style import PLOT_BG, AXIS_TEXT
from .scope import LegendLine, PALETTE, signal_pen
from .telemetry import Timeline, adc_text, display_value, load_record, REFERENCE_FIELDS, meaning
from .performance import segments
from .library import Library
from .e3_history import History
from .analysis_panel import Analysis
from .tuning import PARAMS
from . import record_view


def stamp():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]


def snapshot(w):
    status = w.fresh_status()
    sample = w.latest if w.monitor.received else {}
    device = {k: w.identity.get(k) for k in ("application_id", "build_id", "pl_interface_id", "boot", "net_boot")}
    device.update({k: status.get(k) for k in ("selected_mode", "selected_revision", "confirmed_revision",
                                              "dispatched_revision", "armed", "position_flags")})
    device.update({k: sample.get(k) for k in ("tick", "mode", "command_revision", "reference_permitted",
                                              "qep_feedback_epoch", "gain_source", "adc_lanes")})
    for key, (_, unit, line) in LIVE.items():
        if key in REFERENCE_FIELDS:
            device[f"{key} [{unit}]"] = display_value(sample, line)
    c = config_for(w.identity)["values"]
    local = {f"{k} [{unit}]": c[k] for k, (_, unit) in PARAMS.items()}
    if w.e4.active:
        device.update({k: w.identity[k] for k in ("params", "pl_hash", "trip_ready", "trip_q24",
                                                 "protection_source", "protection_record")})
        device.update({k: w.identity.get(k) for k in ("e4_schema", "e4_abi", "a53_commit", "r5_commit",
                                                        "u_q24", "firmware_commit", "i_trip", "v_trip", "v_margin", "v_max")})
        device["build_label"] = build_label(w.identity)
        device.update({k: sample.get(k) for k in ("active_enable", "valid_mask", "cal_samples")})
        device["e4"] = status.get("e4")
        if sample.get("p0_valid") and sample.get("adopted_revision"):
            device["start_adoption"] = record_view.applied_text(sample)
        local.update({k: c[k] for k in ("i_trip", "v_trip", "v_margin", "e4")})
        local["host_ms [ms]"] = c["e4"]["heartbeat_n"] / 10
    match = "标识匹配" if version_matches(w.identity) else "未核对"
    selection = Selection.confirmed(status, w.accepted_selection)
    return {"开始时已确认的给定": selection.snapshot() if selection else "未知 · 无有效确认",
            "设备回读 · null 表示未知": device, "本机构建 · " + match: local}


class Capture:
    """Lifetime of a PC file or a specific controller capture, never an input to control."""

    def __init__(self, w):
        self.mark_start(w)
        self.events = []
        self.count = 0
        self.duration = None
        self.capture_id = None
        self.last_tick = None
        self.applied = None

    def mark_start(self, w):
        # Refresh the same snapshot at the storage callback, before the first
        # recorded sample. Earlier adoptions belong to the initial state.
        self.time = stamp()
        self.start = monotonic()
        self.params = snapshot(w)
        self.evidence = Evidence(w.identity, existing=w.an706_panel.applied) if w.e4.active else None
        if self.evidence:
            self.evidence.begin_loops(w.latest)

    def observe(self, sample):
        if self.duration is not None or sample["tick"] == self.last_tick:
            return
        self.last_tick = sample["tick"]
        self.count += 1
        if "adopted_revision" in sample:
            key = (sample.get("adopted_mode"), sample["adopted_revision"], sample.get("p0_valid"))
            if key[1] and key[2] and self.applied != key:
                self.applied = key
                self.log(f"采样号 {sample['sample_id']} · tick {sample['tick']} · " + record_view.applied_text(sample))
            return
        key = (sample.get("mode"), sample.get("command_revision"), sample.get("reference_permitted"))
        if sample["groups"] & 1 and self.applied != key:
            self.applied = key
            state = "已生效" if key[2] is True else "未许可" if key[2] is False else "许可未知"
            readings = []
            if key[2] is True:
                for field, (name, unit, line) in LIVE.items():
                    if field in REFERENCE_FIELDS:
                        value = display_value(sample, line)
                        if value is not None:
                            readings.append(f"{name} {value:+.8g} {unit}")
            self.log(" · ".join([f"采样回读 · 模式 {key[0]} · 给定 #{key[1]} · {state}", *readings]))

    def log(self, message):
        if self.duration is None:
            self.events.append(f"{stamp()[11:]}  {message}")

    def elapsed(self):
        return self.duration if self.duration is not None else monotonic()-self.start

    def finish(self):
        self.duration = self.elapsed()
        if self.evidence:
            self.evidence.finish()


def read_series(path, key):
    """Use the same validation and gap policy as playback. Split restarted clocks."""
    line = LIVE[key][2]
    series = {}
    for segment, rows in segments(path):
        xs, ys = series.setdefault(segment, ([], []))
        for x, sample in rows:
            value = display_value(sample, line)
            xs.append(x)
            ys.append(np.nan if value is None else value)
    return [(np.array(xs), np.array(ys)) for xs, ys in series.values()]


def compare_files(files, key):
    lines = []
    for i, (name, path) in enumerate(files, 1):
        segments = read_series(path, key)
        for n, (x, y) in enumerate(segments, 1):
            suffix = f" · 段 {n}" if len(segments) > 1 else ""
            lines.append((f"{i}  {name}{suffix}", x, y))
    return lines


class Comparison(QWidget):
    def __init__(self, report, jobs):
        super().__init__()
        self.report = report
        self.jobs = jobs
        self.lines = []
        self.key = None
        box = QVBoxLayout(self)
        self.heading = label("", "sectionTitle")
        box.addWidget(self.heading)
        self.plot = pg.PlotWidget(background=PLOT_BG)
        self.plot.addLegend(sampleType=LegendLine, brush=pg.mkBrush(255, 255, 255, 180), labelTextColor=AXIS_TEXT)
        self.plot.setLabel("bottom", "各记录段首帧起算", units="s", color=AXIS_TEXT)
        self.plot.showGrid(x=True, y=True, alpha=.18)
        for axis in ("left", "bottom"):
            self.plot.getAxis(axis).setTextPen(AXIS_TEXT)
            self.plot.getAxis(axis).enableAutoSIPrefix(False)
        box.addWidget(self.plot, 1)
        self.stats = QPlainTextEdit(readOnly=True)
        self.stats.setMaximumHeight(145)
        box.addWidget(self.stats)
        self.marker = pg.InfiniteLine(angle=90, pen=pg.mkPen(AXIS_TEXT, style=Qt.PenStyle.DotLine))
        self.plot.scene().sigMouseClicked.connect(self.inspect)
        self.plot.getViewBox().sigXRangeChanged.connect(self.summarize)
        box.addWidget(button("导出对比 CSV", self.choose_export))

    def draw(self, key, lines):
        from html import escape
        self.plot.clear()
        self.key, self.lines = key, lines
        title, unit, _ = LIVE[key]
        self.heading.setText(f"历史叠加   /   {title}  ·  {unit}    各自原始零点，未平移幅值")
        self.plot.setLabel("left", title, units=unit, color=AXIS_TEXT)
        for i, (name, x, y) in enumerate(lines):
            pen = signal_pen(key, PALETTE[i % len(PALETTE)], width=1.8)
            self.plot.plot(x, y, connect="finite", name=escape(name), pen=pen)
        self.plot.addItem(self.marker, ignoreBounds=True)
        self.marker.hide()
        self.plot.autoRange()
        self.summarize()

    def inspect(self, event):
        view = self.plot.getViewBox()
        if view.sceneBoundingRect().contains(event.scenePos()):
            self.marker.setValue(view.mapSceneToView(event.scenePos()).x())
            self.marker.show()
            self.summarize()

    def summarize(self):
        if not self.lines:
            return
        lo, hi = self.plot.getViewBox().viewRange()[0]
        at = self.marker.value() if self.marker.isVisible() else None
        info = ["视野统计  ·  " + ("单击图内查看最近样本" if at is None else f"游标 {at:.6g} s · 最近样本")]
        for name, x, y in self.lines:
            part = y[np.searchsorted(x, lo):np.searchsorted(x, hi, side="right")]
            values = part[np.isfinite(part)]
            summary = (f"{values.size} 点   最小 {values.min():.6g}   最大 {values.max():.6g}   "
                       f"均值 {values.mean():.6g}   σ {values.std():.6g}" if values.size else "无有效样本")
            if at is not None and len(x) and x[0] <= at <= x[-1]:
                j = int(np.argmin(np.abs(x-at)))
                summary += f"    {x[j]:.6g} s · " + (f"{y[j]:.6g}" if np.isfinite(y[j]) else "无效")
            info.append(f"{name}   {summary}")
        self.stats.setPlainText("\n".join(info))

    def choose_export(self):
        path, _ = QFileDialog.getSaveFileName(self, "导出历史叠加", "compare.csv", "CSV (*.csv)")
        if path:
            key, lines = self.key, self.lines
            self.jobs.submit(lambda: self.write(Path(path), key, lines),
                             lambda _: self.report(f"已导出 {path}"), executor=FILE_IO)

    @staticmethod
    def write(path, key, lines):
        with path.open("x", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(("experiment", "elapsed_s", f"{key} [{LIVE[key][1]}]"))
            for name, x, y in lines:
                writer.writerows((name, a, b if np.isfinite(b) else "") for a, b in zip(x, y))

    def export(self, path):
        self.write(path, self.key, self.lines)


def event_tick(marker):
    return marker.get("tick") if marker.get("exact") else None


def marker_location(marker, frames):
    """Return the seek tick and a label that keeps observation and event evidence separate."""
    tick = event_tick(marker)
    observed = marker.get("observed", marker.get("tick"))
    sample = marker.get("sample_id")
    if "observed_sample_id" not in marker and observed != tick:
        # Legacy markers sometimes paired an earlier tick with the poll ID.
        sample = None
    if tick is not None:
        sample = frames.get(tick, sample)
        number = "未知" if sample is None else f"#{sample}"
        return tick, f"PL {tick} · 采样 {number}"
    number = marker.get("observed_sample_id")
    event = f"事件采样 #{sample} · " if sample is not None else ""
    read = "" if number is None else f" · 采样 #{number}"
    return observed, f"{event}PC 观测 {observed}{read}"


class Experiments(QSplitter):
    """Index metadata locally, without changing any CSV or Trace file."""

    def __init__(self, w):
        super().__init__()
        self.w = w
        self.pc = self.trace = self.last_round = self.auto_attempt = None
        self.trace_pending = False
        self.next_poll = 0
        self.path_role = Qt.ItemDataRole.UserRole
        self.exact_role = Qt.ItemDataRole.UserRole + 1
        self.index = json.loads(w.settings.value("experiments", "{}"))
        self.setChildrenCollapsible(False)
        sidebar = QFrame(objectName="paper")
        sidebar.setMinimumWidth(306)
        self.sidebar = sidebar
        self.sessions = set()
        self.last_session = None
        self.opened_path = self.grouped_child = None
        self.trace_summaries = {}
        self.selection_epoch = 0
        self.addWidget(sidebar)
        left = QVBoxLayout(sidebar)
        title = QHBoxLayout()
        self.title_label = QLabel("实验记录", objectName="sectionTitle")
        title.addWidget(self.title_label)
        self.new_record = QCheckBox("新实验")
        title.addWidget(self.new_record)
        self.new_record.toggled.connect(self.adapt)
        title.addStretch()
        self.library = Library(self)
        w.records.open_file.setText("导入文件…")
        title.addWidget(w.records.open_file)
        title.addWidget(button("打开目录", self.library.reveal))
        left.addLayout(title)
        left.addWidget(self.library)
        self.query = QLineEdit(placeholderText="搜索分类、名称、时间或备注")
        self.query.textChanged.connect(self.filter)
        filters = QHBoxLayout()
        filters.addWidget(self.query, 1)
        self.files = QCheckBox("分文件")
        self.files.toggled.connect(lambda: self.filter(self.query.text()))
        filters.addWidget(self.files)
        self.choose_round = button("查看本轮", self.library.select_round)
        filters.addWidget(self.choose_round)
        filters.addWidget(self.library.bundle_button)
        left.addLayout(filters)
        self.list = QListWidget()
        self.list.setAlternatingRowColors(True)
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self.context_menu)
        self.list.setWordWrap(True)
        self.list.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.list.setSpacing(2)
        self.list.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.list.currentItemChanged.connect(self.show_entry)
        self.list.itemSelectionChanged.connect(self.show_entry)
        self.list.itemDoubleClicked.connect(self.open_entry)
        left.addWidget(self.list, 2)
        self.wave_info = QWidget()
        info = QVBoxLayout(self.wave_info)
        info.setContentsMargins(0, 0, 0, 0)
        self.name = QLineEdit(placeholderText="实验名称")
        self.note = QLineEdit(placeholderText="备注")
        info.addWidget(self.name)
        info.addWidget(self.note)
        row = QHBoxLayout()
        self.edit_info = QCheckBox("编辑")
        self.edit_info.toggled.connect(self.adapt)
        row.addWidget(self.edit_info)
        self.save_info = button("保存信息", self.save)
        row.addWidget(self.save_info)
        row.addWidget(button("打开记录", self.open_entry, "primary"))
        info.addLayout(row)
        self.jump = QComboBox()
        self.jump.activated.connect(self.jump_to)
        info.addWidget(self.jump)
        self.details = QPlainTextEdit(readOnly=True)
        self.details.setPlaceholderText("打开历史文件，或在实时控制页开始记录。")
        from .panels import table
        self.params = table(["实验参数", "数值", "单位"])
        self.params.setShowGrid(False)
        self.params.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.timeline = QPlainTextEdit(readOnly=True)
        self.overview = QPlainTextEdit(readOnly=True)
        self.analysis_info = QPlainTextEdit(readOnly=True)
        self.notes = notes = QTabWidget()
        notes.setStyleSheet("QTabBar::tab {padding: 7px 5px;}")
        for view, text in ((self.overview, "实验概要"), (self.params, "实验参数"), (self.timeline, "事件记录"),
                           (self.analysis_info, "数据分析"), (self.details, "技术详情")):
            notes.addTab(view, text)
        info.addWidget(notes, 2)
        left.addWidget(self.wave_info, 2)
        right = QFrame(objectName="paper")
        body = QVBoxLayout(right)
        self.heading = label("双击记录打开波形，勾选同类记录进行对比。", "sectionTitle")
        self.heading.setTextFormat(Qt.TextFormat.PlainText)
        body.addWidget(self.heading)
        options = QToolButton()
        options.setText("对比")
        options.setToolTip("按通道叠加勾选的实验")
        options.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(options)
        options.setMenu(menu)
        title.addWidget(options)
        choices = QWidget()
        bar = QVBoxLayout(choices)
        self.channel = QComboBox()
        self.channel.setToolTip("选择通道后点击叠加。原始时基与幅值保存在各自文件中。")
        for key, (name, unit, _) in LIVE.items():
            self.channel.addItem(f"{name}  /  {unit}", key)
            self.channel.setItemData(self.channel.count()-1, meaning(key, name), Qt.ItemDataRole.ToolTipRole)
        self.channel.setCurrentIndex(self.channel.findData("speed_mm_s"))
        bar.addWidget(self.channel)
        self.compare = button("叠加勾选实验", self.start_compare)
        bar.addWidget(self.compare)
        self.compare.clicked.connect(menu.close)
        action = QWidgetAction(menu)
        action.setDefaultWidget(choices)
        menu.addAction(action)
        back = button("返回单次回看", self.show_entry, "link")
        back.hide()
        body.addWidget(back, alignment=Qt.AlignmentFlag.AlignLeft)
        self.stack = QStackedWidget()
        self.analysis = Analysis(self)
        w.records.jobs = self.library.jobs
        w.records.layout().addWidget(self.analysis)
        w.records.exported.connect(self.exported)
        self.stack.addWidget(w.records)
        self.overlay = Comparison(w.report, self.library.jobs)
        self.stack.addWidget(self.overlay)
        self.history = History(w)
        self.stack.addWidget(self.history)
        self.blank = label("选择记录查看摘要，双击打开。")
        self.blank.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.stack.addWidget(self.blank)
        self.stack.setCurrentWidget(self.blank)
        self.stack.currentChanged.connect(lambda n: back.setVisible(n == 1))
        self.footer = QFrame(objectName="paper")
        bottom = QHBoxLayout(self.footer)
        self.values = label("", "sectionTitle")
        self.values.setTextFormat(Qt.TextFormat.PlainText)
        self.realtime = QCheckBox("展开实时监视")
        self.realtime.toggled.connect(self.refresh_footer)
        bottom.addWidget(self.values, 1)
        bottom.addWidget(self.realtime)
        self.footer.hide()
        w.records.page_ready.connect(self.page_ready)
        self.footer_timer = QTimer(self, interval=150)
        self.footer_timer.timeout.connect(self.refresh_footer)
        body.addWidget(self.stack, 1)
        self.addWidget(right)
        self.setSizes([438, 1050])
        self.setStretchFactor(1, 1)
        self.timer = QTimer(self, interval=40)
        self.timer.timeout.connect(self.finish_compare)
        w.records.opened.connect(self.loaded)
        for path in self.index:
            self.insert(path)
        self.filter("")
        self.list.setCurrentRow(next((i for i in range(self.list.count()) if not self.list.item(i).isHidden()), -1))
        self.splitterMoved.connect(self.adapt)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.adapt()

    def adapt(self):
        short = self.height() < 530
        self.title_label.setVisible(not short)
        self.new_record.setVisible(short)
        self.library.setVisible(not short or self.new_record.isChecked())
        self.edit_info.setVisible(short)
        for item in (self.name, self.note, self.save_info):
            item.setVisible(not short or self.edit_info.isChecked())
        for i, title in enumerate(("实验概要", "实验参数", "事件记录", "数据分析", "技术详情")):
            brief = ("概要", "参数", "事件", "分析", "详情")[i]
            self.notes.setTabText(i, brief if self.sidebar.width() < 394 else title)
            self.notes.setTabToolTip(i, title)

    def show_e3(self, selected=None):
        root = self.w.worker.e3.root if self.w.e3.enabled and self.w.worker else self.library.root / "E3"
        for path in sorted(root.glob("*/session.ndjson")):
            self.add_session(path.parent)
        self.query.clear()
        for i in range(self.list.count()):
            item = self.list.item(i)
            if item.data(self.path_role) == str(selected):
                self.list.setCurrentItem(item)
                self.show_entry()
                break

    def add_session(self, folder):
        if not folder or str(folder) in self.sessions:
            return
        self.sessions.add(str(folder))
        stamp, _, project = folder.name.partition("_")
        item = QListWidgetItem(f"接口测试   /   {project}\n{stamp.replace('T', ' ')}   UTC")
        item.setData(self.path_role, str(folder))
        item.setToolTip(str(folder))
        self.list.insertItem(0, item)
        if self.query.text():
            self.filter(self.query.text())

    def context_menu(self, pos):
        item = self.list.itemAt(pos)
        if item is None:
            return
        self.list.setCurrentItem(item)
        menu = QMenu(self)
        if self.selected() in self.index:
            for text, field in (("重命名", self.name), ("备注", self.note)):
                menu.addAction(text, lambda checked=False, edit=field: (self.edit_info.setChecked(True), edit.setFocus(), edit.selectAll()))
        menu.addAction("打开所在目录", self.library.reveal)
        menu.popup(self.list.viewport().mapToGlobal(pos))

    def insert(self, path):
        item = QListWidgetItem()
        item.setData(Qt.ItemDataRole.UserRole, path)
        item.setCheckState(Qt.CheckState.Unchecked)
        self.list.insertItem(0, item)
        self.title(item, self.index[path])
        return item

    def remove_item(self, key):
        for i in range(self.list.count()):
            if self.list.item(i).data(self.path_role) == key:
                self.list.takeItem(i)
                break

    @staticmethod
    def duration(seconds):
        minutes, sec = divmod(round(seconds), 60)
        return f"{minutes} 分 {sec:02d} 秒"

    @staticmethod
    def action_title(data):
        info = data.get("capture") or {}
        ref = data.get("trigger_reference", "")
        if data.get("source") == "PC 趋势":
            span = re.search(r"PC 计时 (\d+(?:\.\d+)?) s", data.get("sampling", ""))
            name = "整次实验" if Experiments.group(data) else "全程记录"
            return name + (" · " + Experiments.duration(float(span[1])) if span else "")
        if not info.get("triggered"):
            return "单次捕获"
        name = ("对齐卸流" if "对齐" in ref else "开始卸流") if info.get("unload_trigger") else (
            "电流阶跃" if "电流" in ref else "给定生效") if info.get("update_trigger") else "启动"
        span = re.search(r"(\d+(?:\.\d+)?) ms", data.get("sampling", ""))
        if name == "电流阶跃":
            axes = re.findall(r"(id|iq)_ref ([+-]?\d+(?:\.\d+)?) Apeak", ref)
            if axes:
                values = [f"{axis} {float(value):g} A" for axis, value in axes if float(value)]
                name += " · 给定 " + ("，".join(values) or "归零")
        return name + (f" · {span[1]} 毫秒" if span else "")

    @staticmethod
    def group(data):
        device = data.get("device", {})
        key = tuple(device.get(k) for k in ("boot", "net_boot", "firmware_commit"))
        return (data["round_id"], *key) if data.get("round_id") and all(key) else None

    def current_round(self, *, export=False):
        self.w.record_panel.hide()
        self.w.nav[2].click()
        if not self.last_round:
            self.w.report("还没有本次实验。已保存的单次捕获可在列表中打开。")
            return
        if self.pc:
            self.w.report("正在记录 · 结束记录后可查看或导出整次实验")
            return
        key = str(self.last_round.path.absolute())
        if key not in self.index:
            self.w.report("正在归档，请等待保存完成。")
            return
        self.select_path(key)
        if export:
            self.library.export_round()
        else:
            self.library.select_round()
            self.open_entry()

    def select_path(self, path):
        self.query.clear()
        for i in range(self.list.count()):
            item = self.list.item(i)
            if item.data(self.path_role) == path:
                if item.isHidden():
                    self.files.setChecked(True)
                self.list.setCurrentItem(item)
                break

    def title(self, item, data):
        title = self.action_title(data)
        item.setText(f"{data.get('category', '本机')}   /   {data['name']}\n{data['time'][:19]}   ·   {title}")
        item.setToolTip(item.data(Qt.ItemDataRole.UserRole) + "\n" + data["note"])

    def filter(self, query):
        combined = not query and not self.files.isChecked()
        rounds = {self.group(d) for d in self.index.values() if d.get("source") == "PC 趋势"}
        for i in range(self.list.count()):
            item = self.list.item(i)
            entry = self.index.get(item.data(self.path_role), {})
            child = combined and entry.get("source") == "Trace" and self.group(entry) and self.group(entry) in rounds
            item.setHidden(bool(child) or query.casefold() not in (item.text()+item.toolTip()).casefold())

        # Hiding a QListWidget row does not change its current/selected state.
        if self.list.currentItem() and self.list.currentItem().isHidden():
            with QSignalBlocker(self.list):
                self.list.setCurrentRow(-1)
            self.show_entry()

    def selected(self):
        item = self.list.currentItem()
        if not item or item.isHidden() or not item.isSelected():
            return None
        return item.data(self.path_role)

    def show_entry(self):
        self.w.an706_panel.bus.history_changed()
        self.selection_epoch += 1
        key = self.selected()
        self.grouped_child = None
        r = self.w.records
        if r.csv_job and str(r.pending_page[0].absolute()) != key:
            # A late first-page callback would otherwise select the old row again.
            r.cancel_page()
        interface = key in self.sessions
        self.history.load(Path(key) if interface else None)
        self.wave_info.setVisible(bool(key and not interface))
        self.values.clear()
        if interface:
            self.heading.setText("接口测试  ·  " + Path(key).name)
            self.stack.setCurrentWidget(self.history)
            return
        data = self.index.get(key)
        if key != self.opened_path or not key:
            self.stack.setCurrentWidget(self.blank)
            self.heading.setText("实验记录" if not data else data["name"] + "  ·  " + self.action_title(data))
        else:
            self.stack.setCurrentWidget(self.w.records)
            self.show_heading()
        if not data:
            return
        self.list.scrollToItem(self.list.currentItem())
        self.name.setText(data["name"])
        self.note.setText(data["note"])
        self.show_overview(key, data)
        self.notes.setCurrentIndex(0)
        from .panels import rows
        rows(self.params, list(record_view.parameters(data)) or [("无参数快照", "—", "")])
        for i in range(self.params.rowCount()):
            for j in range(3):
                cell = self.params.item(i, j)
                cell.setToolTip(cell.text())
            self.params.item(i, 1).setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.jump.clear()
        self.jump.addItem("按动作查看…")
        if data.get("source") == "PC 趋势":
            self.jump.addItem(self.action_title(data), ("open", key))
            self.add_markers(data)
        self.jump.setVisible(self.jump.count() > 1)
        entries = list(data["events"])
        report = data.get("e42") or {}
        entries.extend(f"{row.get('time', '')}   {row['origin']}" for row in report.get("events", ()) if "origin" in row)
        self.timeline.setPlainText(history_text("\n\n".join(entries)) or "无关联事件")
        saved = data.get("analyses") or []
        self.analysis_info.setPlainText("\n".join(f"{a.get('pair', '未知')}  ·  {a.get('samples', '—')} 点"
                                                   for a in saved if isinstance(a, dict)) or "打开波形，选择有效参考与反馈区间。点率不足时无法判断带宽。")
        self.details.setPlainText("\n".join([key, *summary(data), json.dumps(data, ensure_ascii=False, indent=2)]))

    def add_markers(self, data):
        report = data.get("e42") or {}
        markers = list(report.get("markers", ()))
        boots = report.get("boot_ids") or data.get("device", {})
        frames = {}

        def same_boot(packet):
            return all(boots.get(k) and packet.get(k) == boots[k] for k in ("boot", "net_boot"))

        events = []
        for path, entry in self.library.round_entries(data).items():
            info = entry.get("capture") or {}
            if info.get("triggered") and same_boot(info):
                if entry.get("file"):
                    events.append((info["trigger_tick"], self.action_title(entry), ("open", path), None, None))
                frames[info["trigger_tick"]] = info["trigger_id"]
                markers.append(dict(label=f"单次捕获 #{entry['capture_id']} 触发", tick=info["trigger_tick"], exact=True))
        packet = report.get("fault_sample") or {}
        fault = packet.get("sample", {})
        if fault.get("tick") is not None and same_boot(packet):
            frames[fault["tick"]] = fault["sample_id"]
            markers = [m for m in markers if m["label"] != "首故障"]
            markers.append(dict(label="首故障拍", tick=fault["tick"], exact=True))
        items = []
        for m in markers:
            label = history_text(m["label"])
            tick, when = marker_location(m, frames)
            exact = event_tick(m) is not None
            items.append((tick, label, tick, exact, when))
            if "启动已采用" in label:
                mode = label.split("启动")[0]
                title = "初始对齐" if mode == "对齐" else mode + "闭环" if mode != "电压" else "电压开环"
                events.append((tick, title, tick, exact, when))
            if label.startswith("首故障"):
                fault = report.get("first_fault") or {}
                text = "退出超时" if fault.get("first_reason") == 17 and fault.get("first_state") == 10 else "查看故障前后"
                events.append((tick, text, tick, exact, when))
        for group in (events, items):
            for _, title, target, exact, when in sorted(group, key=lambda item: item[0]):
                self.jump.addItem(title, target)
                self.jump.setItemData(self.jump.count() - 1, exact, self.exact_role)
                self.jump.setItemData(self.jump.count() - 1, when, Qt.ItemDataRole.ToolTipRole)

    def jump_to(self, index):
        tick = self.jump.itemData(index)
        key = self.selected()
        if isinstance(tick, (tuple, list)):
            child = tick[1]
            self.grouped_child = child if key != child and not self.files.isChecked() else None
            if not self.grouped_child:
                self.select_path(child)
            self.w.records.open_record(Path(child))
            if self.grouped_child:
                self.w.report(self.action_title(self.index[child]) + " · 历史波形")
        elif tick is not None and key in self.index:
            self.grouped_child = None
            self.w.records.locate_tick(Path(key), tick, self.jump.itemText(index),
                                       exact=self.jump.itemData(index, self.exact_role))

    def show_overview(self, key, data):
        # Historical entries used PC stopwatch time, including the entire
        # wait before the trigger. Keep the original metadata read-only.
        if data.get("source") == "Trace":
            sampling = self.trace_summaries.get(key) or (data.get("sampling") or "").split(" · PC 计时")[0]
            data = dict(data, sampling=sampling)
        rows = self.w.records.charts.rows if key == self.opened_path else ()
        prefix = self.action_title(data) + "\n" if self.group(data) else ""
        report = data.get("e42") or {}
        if data.get("source") == "PC 趋势" and (fault := report.get("first_fault")):
            prefix += first_cause(fault) + "\n"
            if fault.get("first_reason") == 17 and fault.get("wait") is not None:
                prefix += f"等待 {fault['wait']/10000:g} 秒"
                if report.get("firmware_commit") not in EXIT_WARNING_FIRMWARE:
                    prefix += f" · 连续满足 {fault.get('settled', '未知')} 拍"
                prefix += "\n"
            packet = report.get("fault_sample") or {}
            tick = packet.get("sample", {}).get("tick")
            saved = packet.get("sample", {}).get("sample_id") == fault.get("first_sample") and tick is not None
            prefix += ("首次故障已保存 · 竖线标记锁存时刻。"
                       if saved else "缺少故障同拍时刻，保留原事件信息。") + "\n\n"
        self.overview.setToolTip(data.get("sampling", ""))
        if data.get("source") == "Trace":
            data = dict(data, sampling=data["sampling"].split(" · PL tick")[0])
        source = "整次实验" if self.group(data) and data["source"] == "PC 趋势" else history_text(data["source"])
        overview = record_view.overview(dict(data, source=source), rows)
        self.overview.setPlainText(prefix + overview)

    def page_ready(self, path, segment):
        self.w.an706_panel.bus.history_changed()
        self.opened_path = str(path.absolute())
        chart = self.w.records.charts
        data = self.index.get(self.opened_path, {})
        fault = (data.get("e42") or {}).get("fault_sample") or {}
        boots = data.get("device", {})
        chart.fault_packet = (fault if data.get("source") == "PC 趋势" and
                              all(fault.get(k) and fault[k] == boots.get(k) for k in ("boot", "net_boot")) else None)
        chart.show_events()
        loaded = self.w.records.loaded
        if loaded and loaded[0].get("channel_mask") in (31, 47):
            self.span = "10 kHz · " + window_span(*loaded)
        else:
            self.span = record_view.time_span(self.w.records.charts.rows, "当前页")
        # A CSV job can finish after selection has changed.
        if self.opened_path in (self.selected(), self.grouped_child):
            self.stack.setCurrentWidget(self.w.records)
            self.show_heading()
            self.show_overview(self.opened_path, self.index[self.opened_path])
            self.refresh_footer()

    def show_heading(self):
        data = self.index[self.opened_path]
        chart = self.w.records.charts
        source = self.action_title(data)
        if data["source"] == "PC 趋势":
            left, right = chart.plots[chart.indices[0]].viewRange()[0]
            span = f"当前 {left:.8g}～{right:.8g} s"
        else:
            span = self.span if "毫秒" not in source else "10 kHz"
        name = data["name"] if data["name"] != Path(self.opened_path).stem else ""
        self.heading.setText("  ·  ".join(filter(None, ("历史回看", name, source, span))))

    def refresh_footer(self):
        active = self.w.tabs.currentWidget() is self
        self.footer.setVisible(active)
        self.w.monitor.setVisible(not active or self.realtime.isChecked())
        if not active:
            self.footer_timer.stop()
            return
        if not self.footer_timer.isActive():
            self.footer_timer.start()
        text = ""
        if self.stack.currentWidget() is self.w.records and self.opened_path in (self.selected(), self.grouped_child) and self.opened_path:
            self.show_heading()
            c = self.w.records.charts
            if c.positions and not c.cursor.isHidden():
                text = "历史游标  ·  " + c.cursor.text().replace("\n", "    ")
            elif not c.stats_bar.isHidden():
                text = "历史区间  ·  " + c.selection.currentText() + "    " + c.stats.text().replace("\n", "    ")
            adc = self.w.records.flat_adc
            if adc.isVisible() and adc.isChecked() and c.rows:
                sample = c.rows[c.positions[-1] if c.positions else -1][1]
                text += "\nCH1–5 原码 / V    " + adc_text(sample)
        self.values.setText(text)
        self.realtime.setText("实时监视" if self.realtime.isChecked() else "展开实时监视")

    def save(self):
        path = self.selected()
        if path in self.index and self.name.text().strip():
            data = self.index[path]
            data.update(name=self.name.text().strip(), note=self.note.text().strip())
            self.title(self.list.currentItem(), data)
            self.show_entry()
            if data.get("raw"):
                self.library.save(path, data)
            else:
                self.persist()

    def persist(self):
        legacy = {k: v for k, v in self.index.items() if not v.get("raw")}
        self.w.settings.setValue("experiments", json.dumps(legacy, ensure_ascii=False))
        self.w.settings.sync()
        if self.w.settings.status() != self.w.settings.Status.NoError:
            self.w.report("实验索引未能写入本机设置，请检查权限和可用空间。")

    def register(self, path, cap=None, info=None, stat=None, *, background=False):
        path = path.absolute()
        try:
            stat = stat or path.stat()
        except OSError as error:
            self.w.report(str(error))
            return
        key = str(path)
        identity = [stat.st_size, stat.st_mtime_ns]
        if not cap and self.index.get(key, {}).get("file") == identity:
            if key != self.grouped_child:
                self.select_path(key)
            return
        source = "Trace" if info else "PC 趋势"
        sampling = (f"#{info['capture_id']} · {info['count']} 帧 · PL {info['pl_ticks_hz']} Hz"
                    if info else "PC 轮询 · PL 时基 50 MHz")
        if info and info.get("channel_mask") in (31, 47):
            sampling = self.trace_summaries[key]
        if cap:
            if not info or (info.get("channel_mask") not in (31, 47) and cap.duration != 0):
                sampling += f" · PC 计时 {cap.elapsed():.2f} s"
            if not info:
                sampling += f" · {cap.count} 新帧"
        managed = cap and hasattr(cap, "record") and cap.path.absolute() == path
        self.index[key] = cap.record if managed else dict(
            name=path.stem, note="", file=identity, source=source,
            time=cap.time if cap else datetime.fromtimestamp(stat.st_mtime).isoformat(" "),
            sampling=sampling, events=cap.events if cap else [], snapshot=cap.params if cap else None)
        if cap and cap.evidence:
            self.index[key]["e42"] = cap.evidence.report
        if managed:
            state = "记录不完整" if cap.record.get("incomplete") else "已保存"
            cap.record.update(file=identity, state=state, sampling=sampling, events=cap.events)
            # The raw writer has finished. Wait for the manifest too before
            # offering another trigger or reporting a successful archive.
            def complete(ok):
                if ok:
                    cap.record["state"] = state
                if info:
                    self.refresh()
                elif not self.pc and self.last_round is cap:
                    label = "采集中断 · 已保存" if ok and cap.record.get("interrupted") else cap.record["state"]
                    self.w.trend_status.setText(f"{label} · {self.duration(cap.elapsed())}")
                if ok:
                    self.w.report(self.action_title(cap.record) + " · " + state)

            self.library.save(key, cap.record, complete=complete)
            cap.record["state"] = "正在归档"
        else:
            self.persist()
        self.remove_item(key)
        item = self.insert(key)
        if not background:
            self.query.clear()
            self.list.setCurrentItem(item)
        self.filter(self.query.text())

    def exported(self, source, saved):
        data = self.index.get(str(source.absolute()))
        if data and data.get("raw") and saved.parent == source.parent:
            data.setdefault("exports", []).append(saved.name)
            self.library.save(source, data)

    def background_capture(self, path, info, rows):
        self.index_capture(path, info, rows, background=True)

    def index_capture(self, path, info, rows, *, background=False):
        cap = None
        key = str(path.absolute())
        if info and info.get("channel_mask") in (31, 47):
            self.trace_summaries[key] = (
                window_profile(info, rows)
                + f" · 采集漏 {info.get('missed', 0)} · 缺控制回读 {info.get('control_missing', '未知')}"
                + (" · 提前结束" if info.get("ended_early") else ""))
        else:
            self.trace_summaries.pop(key, None)
        if (info and self.trace and self.w.records.completing_download
                and self.trace.capture_id == info["capture_id"]):
            cap = self.trace
            if hasattr(cap, "record"):
                cap.record.update(trigger_tick=info.get("trigger_tick"), capture=dict(info))
                if info.get("triggered"):
                    row = next((x for x in rows
                                if x.get("sample_id") == info.get("trigger_id") and x["tick"] == info.get("trigger_tick")
                                and x.get("adopted_revision") == info.get("trigger_revision") and x.get("p0_valid")), None)
                    cap.record["trigger_reference"] = record_view.applied_text(row) if row else "未知 · 缺同拍采用回读"
        self.register(path, cap, info, background=background)

    def loaded(self, path, info):
        self.index_capture(path, info, self.w.records.loaded[1] if info else ())
        self.w.records.raw_path = path
        entry = self.index.get(str(path.absolute()), {})
        self.w.records.archive_folder = path.parent if entry.get("raw") else None
        self.opened_path = None
        self.values.clear()

    def open_entry(self):
        path = self.selected()
        if path in self.index:
            self.w.records.open_record(Path(path))

    def start_compare(self):
        files, sources = [], set()
        for i in range(self.list.count()):
            item = self.list.item(i)
            if item.checkState() == Qt.CheckState.Checked and not item.isHidden():
                path = item.data(Qt.ItemDataRole.UserRole)
                sources.add(self.index[path]["source"])
                files.append((self.index[path]["name"], Path(path)))
        if len(sources) > 1:
            self.w.report("请选择同类记录，全程记录和单次捕获须分别比较。")
            return
        if len(files) < 2:
            self.w.report("请勾选至少两次实验。")
            return
        self.channel.setEnabled(False)
        self.compare.setEnabled(False)
        self.pending_key = self.channel.currentData()
        self.compare_epoch = self.selection_epoch
        self.job = FILE_IO.submit(compare_files, files, self.pending_key)
        self.timer.start()

    def finish_compare(self):
        if not self.job.done():
            return
        self.timer.stop()
        self.channel.setEnabled(True)
        self.compare.setEnabled(True)
        try:
            lines = self.job.result()
        except (ValueError, TypeError, csv.Error, OSError, KeyError) as error:
            self.w.report(f"对比读取失败 · {error}")
        else:
            if self.compare_epoch != self.selection_epoch:
                return
            if any(not np.isfinite(y).any() for _, _, y in lines):
                self.w.report("所选通道存在无有效样本的记录段。")
                return
            self.heading.setText("历史对比  ·  各记录独立时基")
            self.stack.setCurrentWidget(self.overlay)
            self.refresh_footer()
            self.overlay.draw(self.pending_key, lines)

    def begin_pc(self, cap):
        self.pc = self.last_round = cap
        if cap.evidence:
            cap.evidence.prior_fault = self.w.fault_capture.key
        if self.w.e4.active:
            # Preserve the rolling waveform but only label the current recording.
            self.w.charts.event_session = cap.time
            self.w.charts.show_events()

    def observe_packet(self, topic, data):
        bus = (topic == "traffic" and data["verb"] == "an706-bus"
               or topic == "an706-operation-reply" and data[1] == "an706-bus")
        for cap in (self.trace, self.pc):
            if bus and cap is not self.pc:
                continue
            if not cap or not cap.evidence or cap.duration is not None:
                continue
            applied = None
            if topic == "sample":
                applied = self.w.an706_panel.verified_for(data)
                if cap is self.pc:
                    data["e4_session"] = cap.time
            # High-rate Trace keeps a sidecar of PC observations. Do not
            # inject its event labels into the independent trend stream.
            packet = dict(data) if topic == "sample" and cap is self.trace else data
            cap.evidence.observe(topic, packet, applied)

    def ch5_event(self, kind, **fields):
        for cap in (self.pc, self.trace):
            if cap and cap.evidence and cap.duration is None:
                cap.evidence.event(kind, **fields)

    def confirm_lamp(self, message):
        self.w.events.append(f"{stamp()[11:]}  {message}")
        for cap in (self.pc, self.trace):
            if cap and cap.evidence and cap.duration is None:
                cap.evidence.lamp(message)
        self.log(message)

    def log(self, message, *, pc_only=False):
        for cap in ((self.pc,) if pc_only else (self.pc, self.trace)):
            if cap:
                cap.log(message)
                if cap.duration is None and hasattr(cap, "record"):
                    self.library.checkpoint(cap, cap.record["state"])

    def sample(self, sample):
        for cap in (self.pc, self.trace):
            if cap:
                cap.observe(sample)

    def awaiting_download(self):
        r = self.w.records
        if not r.info.get("count") or r.info.get("active"):
            return False
        if self.trace and hasattr(self.trace, "record") and self.trace.capture_id == r.info.get("capture_id"):
            return self.trace.record.get("state") != "已保存"
        return self.w.identity.get("e4_schema") in (8, 9, 10) and not self.saved_capture(r.info)

    def saved_capture(self, info):
        identity = self.w.identity
        return next((path for path, entry in self.index.items()
                     if entry.get("source") == "Trace" and entry.get("state") == "已保存"
                     and entry.get("capture_id") == info.get("capture_id")
                     and entry.get("trigger_tick") == info.get("trigger_tick") and entry.get("file")
                     and all(entry.get("device", {}).get(k) == identity.get(k)
                             for k in ("boot", "net_boot", "firmware_commit"))), None)

    def trace_response(self, info):
        self.trace_pending = False
        self.next_poll = monotonic() + (.2 if info.get("channel_mask") in (31, 47) else 1)
        if self.trace and self.trace.capture_id != info.get("capture_id"):
            self.trace = None
            self.auto_attempt = None
        if self.trace and self.trace.capture_id == info.get("capture_id") and not info.get("active"):
            if self.trace.duration is None:
                self.trace.finish()
                if hasattr(self.trace, "record"):
                    self.trace.record.update(trigger_tick=info.get("trigger_tick"), capture=dict(info))
                self.library.checkpoint(self.trace, "待下载" if info.get("count") else "未触发")
                # Keep the manifest in the same index used on restart, even
                # before a download can create the raw file.
                if info.get("count") and hasattr(self.trace, "record"):
                    path = str(self.trace.path.absolute())
                    self.index[path] = self.trace.record
                    self.remove_item(path)
                    self.insert(path)
                    self.filter(self.query.text())

    def refresh(self):
        r = self.w.records
        if self.pc:
            status = "正在回看，实验仍在记录" if self.w.pause_draw.isChecked() else "已记录"
            self.w.trend_status.setText(status + " " + self.duration(self.pc.elapsed()))
        if r.info.get("active") and r.connected and not self.trace_pending and monotonic() >= self.next_poll:
            self.trace_pending = True
            self.w.send("request", "trace-status")
        fast = self.library.fast_window()
        e4 = self.w.e4.active
        data = r.info
        saved = bool(self.trace and getattr(self.trace, "record", {}).get("state") == "已保存")
        prior = None
        if not self.trace and data.get("count") and self.w.identity.get("e4_schema") in (8, 9, 10):
            prior = self.saved_capture(data)
            saved = bool(prior)
        waiting = self.awaiting_download()
        self.w.round_link.setVisible(bool(self.last_round and not self.pc and
                                          getattr(self.last_round, "record", {}).get("state") == "已保存"))
        self.w.fast_capture.setVisible(e4)
        ready = bool(fast and not self.w.identity.get("read_only") and r.start.isEnabled() and not waiting and not self.library.busy and not self.library.pending_trace)
        if self.w.fast_capture.isEnabled() != ready:
            self.w.fast_capture.setEnabled(ready)
        self.w.view_capture.setVisible(bool(e4 and saved and data.get("count") and not data.get("active")))
        self.w.trace_trigger.setEnabled(not data.get("active") and not self.library.pending_trace)
        reason = ("等待高速采样回执" if self.library.pending_trace else
                  (armed_window(data) or "采集中") if data.get("active") else
                  "上一段尚未保存" if waiting else "等待供电准备" if not fast else
                  "选择一次触发事件，不改变电机给定")
        help_text = (f"10 kHz × 256 点，最长 25.5 毫秒。{reason}。"
                     "回待运行或停机后自动保存，不中断全程记录。")
        self.w.fast_capture.setToolTip(help_text)
        self.w.trace_buttons["开始 Trace"].setText("高速采样（控制器） · 10 kHz" if fast else "控制器抽样 · 约 500 Hz")
        r.start.setText("10 kHz 短窗" if fast else "开始记录")
        text = reason if e4 else "控制器 · 等待读取"
        if data.get("schema"):
            count = data["count"]
            state = "已保存" if saved else "待下载" if count else "无数据"
            if data.get("active"):
                state = armed_window(data) or "采集中"
            elif waiting and r.drive_armed:
                state = "待下载 · 先回待运行或停机"
            tail = f" · 采集漏 {data['missed']} 拍" if data.get("missed") else ""
            if data.get("control_missing"):
                tail += f" · 缺控制回读 {data['control_missing']}"
            if data.get("ended_early"):
                tail += " · 提前结束"
            text = f"{state} · {count}/256{tail}"
            if fast and not data.get("active") and not waiting:
                text = ("上一窗已保存 · " if saved and count else "") + reason
        if self.library.pending_trace:
            text = reason
        self.w.trace_state.setVisible(e4 or bool(data.get("schema")))
        self.w.records.progress.setVisible(r.downloading and self.w.records.isVisible())
        self.w.trace_buttons["结束"].setVisible(bool(r.info.get("active")) and not e4)
        if e4:
            key = (data.get("capture_id"), data.get("trigger_tick"))
            if (waiting and self.trace and self.trace.capture_id == key[0] and self.auto_attempt != key
                    and r.download.isEnabled() and self.w.fresh_status() and not self.library.busy):
                self.auto_attempt = key
                self.library.download()
            saving = self.trace and getattr(self.trace, "record", {}).get("state") == "正在归档"
            retry = waiting and not saving and not r.downloading and r.download.isEnabled()
            self.w.download_now.setVisible(bool(retry))
            if data.get("active"):
                text = ("采集中" if data.get("triggered") else "等待开始卸流" if data.get("unload_trigger")
                        else "等待下次给定生效" if data.get("update_trigger") else "等待启动")
            elif data.get("count"):
                span = (data["count"] - 1) / 10
                duration = f"{span:g} 毫秒" if not data.get("missed") else f"缺 {data['missed']} 拍"
                text = (f"已保存 · {duration}" if saved else "正在保存…" if r.downloading or saving else
                        "保存未完成，请重试" if retry else f"已捕获 {duration}，待运行或停机后自动保存")
            else:
                text = "等待捕获回执" if self.library.pending_trace else ""
        else:
            self.w.download_now.setVisible(bool(waiting and not r.info.get("active")))
        self.w.download_now.setToolTip("待运行或停机后重试" if r.drive_armed else "下载到实验目录")
        self.w.trend_status.setVisible(bool(self.w.trend_status.text()))
        self.w.trace_state.setText(text)
        if r.downloading and r.progress.maximum():
            done = r.progress.value()
            self.w.trace_state.setText(f"正在保存 · {max(0, done)} / {r.progress.maximum()} 帧")
        destination = self.trace.path if self.trace and hasattr(self.trace, "path") else prior or self.library.root
        self.w.trace_state.setToolTip(f"{text} · {destination}\n{r.state.text()}\n{help_text}")
