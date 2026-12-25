"""Local experiment index, recording evidence and read-only signal comparisons."""

import csv
from datetime import datetime
import json
from pathlib import Path
from time import monotonic

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QSignalBlocker, Qt, QTimer
from PySide6.QtWidgets import (
    QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QMenu, QToolButton, QWidgetAction,
    QListWidgetItem, QPlainTextEdit, QSplitter, QStackedWidget, QVBoxLayout, QWidget,
)

from .e42_recording import Evidence, summary
from .monitor import LIVE
from .panels import FILE_IO, button, label
from .parameters import config_for, matched
from .selection import Selection
from .style import CURVE_COLORS, PLOT_BG, AXIS_TEXT
from .telemetry import Timeline, display_value, load_record, REFERENCE_FIELDS, meaning
from .performance import segments
from .library import Library
from .e3_history import History
from .analysis_panel import Analysis
from .tuning import PARAMS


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
        device["e4"] = status.get("e4")
        local.update({k: c[k] for k in ("i_trip", "v_trip", "v_margin", "e4")})
        local["host_ms [ms]"] = c["e4"]["heartbeat_n"] / 10
    match = "标识匹配" if matched(w.identity) else "未核对"
    selection = Selection.confirmed(status, w.accepted_selection)
    return {"开始时已确认的给定": selection.snapshot() if selection else "未知 · 无有效确认",
            "设备回读 · null 表示未知": device, "本机构建 · " + match: local}


class Capture:
    """Lifetime of a PC file or a specific controller capture, never an input to control."""

    def __init__(self, w):
        self.time = stamp()
        self.start = monotonic()
        self.params = snapshot(w)
        self.evidence = None
        self.events = []
        self.count = 0
        self.duration = None
        self.capture_id = None
        self.last_tick = None
        self.applied = None

    def observe(self, sample):
        if self.duration is not None or sample["tick"] == self.last_tick:
            return
        self.last_tick = sample["tick"]
        self.count += 1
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
        self.plot.addLegend(brush=pg.mkBrush(255, 255, 255, 180), labelTextColor=AXIS_TEXT)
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
            pen = pg.mkPen(CURVE_COLORS[i % len(CURVE_COLORS)], width=1.8,
                           style=Qt.PenStyle.DashLine if key in REFERENCE_FIELDS else Qt.PenStyle.SolidLine)
            self.plot.plot(x, y, connect="finite", name=escape(name), pen=pen,
                           symbol="o" if len(x) < 50 else None, symbolSize=4, symbolBrush=pen.color())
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


class Experiments(QSplitter):
    """Index metadata locally, without changing any CSV or Trace file."""

    def __init__(self, w):
        super().__init__()
        self.w = w
        self.pc = self.trace = None
        self.trace_pending = False
        self.next_poll = 0
        self.path_role = Qt.ItemDataRole.UserRole
        self.index = json.loads(w.settings.value("experiments", "{}"))
        self.setChildrenCollapsible(False)
        sidebar = QFrame(objectName="paper")
        sidebar.setMinimumWidth(266)
        sidebar.setMaximumWidth(565)
        self.addWidget(sidebar)
        left = QVBoxLayout(sidebar)
        title = QHBoxLayout()
        title.addWidget(QLabel("实验记录", objectName="sectionTitle"))
        title.addStretch()
        self.library = Library(self)
        self.e3_mode = button("E3 回看", self.switch_records)
        self.e3_mode.setCheckable(True)
        title.addWidget(self.e3_mode)
        title.addWidget(button("打开目录", self.library.reveal))
        left.addLayout(title)
        left.addWidget(self.library)
        self.query = QLineEdit(placeholderText="搜索分类、名称、时间或备注")
        self.query.textChanged.connect(self.filter)
        left.addWidget(self.query)
        self.list = QListWidget()
        self.list.setAlternatingRowColors(True)
        self.list.setSpacing(2)
        self.list.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.list.currentItemChanged.connect(self.show_entry)
        self.list.itemSelectionChanged.connect(self.sync_history)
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
        row.addWidget(button("保存信息", self.save))
        row.addWidget(button("回看选中", self.open_entry, "primary"))
        info.addLayout(row)
        self.details = QPlainTextEdit(readOnly=True)
        self.details.setPlaceholderText("打开历史文件，或在实时控制页记录趋势、下载 Trace。")
        from .panels import table
        from PySide6.QtWidgets import QTabWidget
        self.params = table(["参数 / 来源", "数值"])
        self.params.setShowGrid(False)
        self.timeline = QPlainTextEdit(readOnly=True)
        notes = QTabWidget()
        notes.addTab(self.params, "参数")
        notes.addTab(self.timeline, "时间线")
        notes.addTab(self.details, "详情")
        info.addWidget(notes, 2)
        left.addWidget(self.wave_info, 2)
        self.refresh_sessions = button("刷新 E3 目录", lambda: self.show_e3(True))
        self.refresh_sessions.hide()
        left.addWidget(self.refresh_sessions)
        right = QFrame(objectName="paper")
        body = QVBoxLayout(right)
        options = QToolButton()
        options.setText("对比")
        options.setToolTip("按通道叠加勾选的实验")
        options.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(options)
        options.setMenu(menu)
        w.records.file_bar.addWidget(options)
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
        back = button("返回单次回看", lambda: self.stack.setCurrentIndex(0), "link")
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
        self.stack.currentChanged.connect(lambda n: back.setVisible(n == 1))
        body.addWidget(self.stack, 1)
        self.addWidget(right)
        self.setSizes([345, 1050])
        self.setStretchFactor(1, 1)
        self.timer = QTimer(self, interval=40)
        self.timer.timeout.connect(self.finish_compare)
        w.records.opened.connect(self.loaded)
        for path in self.index:
            self.insert(path)
        self.list.setCurrentRow(0)

    def switch_records(self, checked):
        self.show_e3(checked, self.w.e3.folder)

    def show_e3(self, active, selected=None):
        """Use one searchable list and the existing viewer stack for both archives."""
        self.e3_mode.setChecked(active)
        self.wave_info.setVisible(not active)
        self.library.setVisible(not active)
        self.refresh_sessions.setVisible(active)
        self.stack.setCurrentWidget(self.history if active else self.w.records)
        self.query.setPlaceholderText("搜索 E3 项目、时间" if active else "搜索分类、名称、时间或备注")
        # The old rows can still belong to the other archive.
        with QSignalBlocker(self.query):
            self.query.clear()
        self.list.blockSignals(True)
        self.list.clear()
        if active:
            root = (self.w.worker.e3.root if self.w.e3.enabled and self.w.worker
                    else self.w.library.root / "E3")
            selected = selected or self.history.folder
            for path in sorted(root.glob("*/session.ndjson")):
                self.add_session(path.parent)
        else:
            for path in self.index:
                self.insert(path)
        self.list.blockSignals(False)
        row = 0
        if active and selected:
            for i in range(self.list.count()):
                if self.list.item(i).data(self.path_role) == str(selected):
                    row = i
                    break
        self.list.setCurrentRow(row)
        if not active or not self.list.count():
            self.history.load(None)

    def add_session(self, folder):
        name = folder.name
        stamp, _, project = name.partition("_")
        item = QListWidgetItem(f"E3   /   {project}\n{stamp.replace('T', ' ')}   UTC")
        item.setData(self.path_role, str(folder))
        item.setToolTip(str(folder))
        self.list.insertItem(0, item)
        if self.query.text():
            self.filter(self.query.text())

    def insert(self, path):
        item = QListWidgetItem()
        item.setData(Qt.ItemDataRole.UserRole, path)
        item.setCheckState(Qt.CheckState.Unchecked)
        self.list.insertItem(0, item)
        self.title(item, self.index[path])
        return item

    def title(self, item, data):
        item.setText(f"{data.get('category', '本机')}   /   {data['name']}\n{data['time'][:19]}   ·   {data['source']}")
        item.setToolTip(item.data(Qt.ItemDataRole.UserRole) + "\n" + data["note"])

    def filter(self, query):
        for i in range(self.list.count()):
            item = self.list.item(i)
            item.setHidden(query.casefold() not in (item.text()+item.toolTip()).casefold())

        # Hiding a QListWidget row does not change its current/selected state.
        if self.e3_mode.isChecked() and not self.selected():
            with QSignalBlocker(self.list):
                self.list.setCurrentRow(-1)
            self.history.load(None)

    def selected(self):
        item = self.list.currentItem()
        if not item or item.isHidden() or (self.e3_mode.isChecked() and not item.isSelected()):
            return None
        return item.data(self.path_role)

    def sync_history(self):
        if self.e3_mode.isChecked():
            path = self.selected()
            self.history.load(Path(path) if path else None)

    def show_entry(self):
        if self.e3_mode.isChecked():
            self.sync_history()
            return
        data = self.index.get(self.selected())
        if data:
            self.name.setText(data["name"])
            self.note.setText(data["note"])
            from .panels import rows
            def flatten(group):
                for name, val in group.items():
                    if isinstance(val, dict):
                        yield (name, "")
                        yield from flatten(val)
                    elif not isinstance(val, list):
                        yield (name, "未知" if val is None else val)
            rows(self.params, list(flatten(data["snapshot"] or {"参数": None})))
            self.timeline.setPlainText("\n\n".join(data["events"]) or "无关联事件")
            self.details.setPlainText("\n".join([data["sampling"], self.selected(), *summary(data), "", "变更与回执",
                *(data["events"] or ["无关联事件"]), "", "开始时参数快照",
                json.dumps(data["snapshot"], ensure_ascii=False, indent=2) if data["snapshot"] else "未知"]))

    def save(self):
        path = self.selected()
        if path and self.name.text().strip():
            data = self.index[path]
            data.update(name=self.name.text().strip(), note=self.note.text().strip())
            self.title(self.list.currentItem(), data)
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

    def register(self, path, cap=None, info=None, stat=None):
        path = path.absolute()
        try:
            stat = stat or path.stat()
        except OSError as error:
            self.w.report(str(error))
            return
        key = str(path)
        identity = [stat.st_size, stat.st_mtime_ns]
        if not cap and self.index.get(key, {}).get("file") == identity:
            self.query.clear()
            for i in range(self.list.count()):
                item = self.list.item(i)
                if item.data(Qt.ItemDataRole.UserRole) == key:
                    self.list.setCurrentItem(item)
                    break
            return
        source = "Trace" if info else "PC 趋势"
        sampling = (f"#{info['capture_id']} · {info['count']} 帧 · PL {info['pl_ticks_hz']} Hz"
                    if info else "PC 轮询 · PL 50 MHz")
        if cap:
            sampling += f" · PC 计时 {cap.elapsed():.2f} s"
            if not info:
                sampling += f" · {cap.count} 新帧"
        self.index[key] = dict(name=path.stem, note="", file=identity, source=source,
                               time=cap.time if cap else datetime.fromtimestamp(stat.st_mtime).isoformat(" "),
                               sampling=sampling, events=cap.events if cap else [],
                               snapshot=cap.params if cap else None)
        if cap and cap.evidence:
            self.index[key]["e42"] = cap.evidence.report
        if cap and hasattr(cap, "record") and cap.path.absolute() == path:
            cap.record.update(file=identity, state="已保存", sampling=sampling, events=cap.events)
            self.index[key] = cap.record
            self.library.save(key, cap.record)
        else:
            self.persist()
        self.query.clear()
        for i in range(self.list.count()):
            if self.list.item(i).data(Qt.ItemDataRole.UserRole) == key:
                self.list.takeItem(i)
                break
        if not self.e3_mode.isChecked():
            self.list.setCurrentItem(self.insert(key))

    def exported(self, source, saved):
        data = self.index.get(str(source.absolute()))
        if data and data.get("raw") and saved.parent == source.parent:
            data.setdefault("exports", []).append(saved.name)
            self.library.save(source, data)

    def loaded(self, path, info):
        cap = None
        if (info and self.trace and self.w.records.completing_download
                and self.trace.capture_id == info["capture_id"]):
            cap = self.trace
        self.register(path, cap, info)
        self.w.records.raw_path = path
        entry = self.index.get(str(path.absolute()), {})
        self.w.records.archive_folder = path.parent if entry.get("raw") else None
        if not self.e3_mode.isChecked():
            self.stack.setCurrentIndex(0)

    def open_entry(self):
        if self.e3_mode.isChecked():
            return
        path = self.selected()
        if path:
            self.w.records.open_record(Path(path))

    def start_compare(self):
        if self.e3_mode.isChecked():
            return
        files = []
        for i in range(self.list.count()):
            item = self.list.item(i)
            if item.checkState() == Qt.CheckState.Checked and not item.isHidden():
                path = item.data(Qt.ItemDataRole.UserRole)
                files.append((self.index[path]["name"], Path(path)))
        if len(files) < 2:
            self.w.report("请勾选至少两次实验。")
            return
        self.channel.setEnabled(False)
        self.compare.setEnabled(False)
        self.pending_key = self.channel.currentData()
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
            if not self.e3_mode.isChecked():
                self.stack.setCurrentIndex(1)
            self.overlay.draw(self.pending_key, lines)

    def begin_pc(self, cap):
        self.pc = cap
        if self.w.e4.active:
            cap.evidence = Evidence(self.w.identity, existing=self.w.an706_panel.applied)
            # Preserve the rolling waveform but only label the current recording.
            self.w.charts.event_session = cap.time
            self.w.charts.show_events()

    def observe_packet(self, topic, data):
        if self.pc and self.pc.evidence:
            applied = None
            if topic == "sample":
                data["e4_session"] = self.pc.time
                applied = self.w.an706_panel.verified_for(data)
            self.pc.evidence.observe(topic, data, applied)

    def confirm_lamp(self, message):
        self.w.events.append(f"{stamp()[11:]}  {message}")
        if self.pc and self.pc.evidence:
            self.pc.evidence.lamp(message)
        self.log(message)

    def log(self, message):
        for cap in (self.pc, self.trace):
            if cap:
                cap.log(message)
                if cap.duration is None and hasattr(cap, "record"):
                    self.library.checkpoint(cap, cap.record["state"])

    def sample(self, sample):
        for cap in (self.pc, self.trace):
            if cap:
                cap.observe(sample)

    def trace_response(self, info):
        self.trace_pending = False
        self.next_poll = monotonic() + 1
        if self.trace and self.trace.capture_id == info.get("capture_id") and not info.get("active"):
            if self.trace.duration is None:
                self.trace.finish()
                self.library.checkpoint(self.trace, "待下载")

    def refresh(self):
        r = self.w.records
        if self.pc:
            self.w.trend_status.setText(f"PC 记录中 · {self.pc.elapsed():.1f} s · {self.pc.count} 新帧")
        if r.info.get("active") and r.connected and not self.trace_pending and monotonic() >= self.next_poll:
            self.trace_pending = True
            self.w.send("request", "trace-status")
        if r.info.get("schema"):
            state = "下载中" if r.downloading else "采集中" if r.info.get("active") else "已满" if r.info.get("full") else "已结束"
            elapsed = (f"PC {self.trace.elapsed():.1f} s" if self.trace and
                       self.trace.capture_id == r.info["capture_id"] else "时长未知")
            if self.trace and hasattr(self.trace, "record") and not r.downloading and not r.info.get("active"):
                state = self.trace.record["state"]
            text = f"Trace {state} · {elapsed} · {r.info['count']} 帧"
        else:
            text = "控制器 · 等待读取"
        pending = r.info.get("schema") and (r.info.get("active") or r.downloading or self.trace)
        self.w.trace_state.setVisible(bool(pending))
        self.w.records.progress.setVisible(r.downloading and self.w.records.isVisible())
        self.w.trace_buttons["结束"].setVisible(bool(r.info.get("active")))
        saved = self.trace and getattr(self.trace, "record", {}).get("state") == "已保存"
        self.w.download_now.setVisible(bool(pending and not saved and not r.info.get("active")))
        self.w.trend_status.setVisible(bool(self.w.trend_status.text()))
        self.w.trace_state.setText(text)
        if r.downloading and r.progress.maximum():
            done = r.progress.value()
            self.w.trace_state.setText(f"Trace 下载中 · {max(0, done)} / {r.progress.maximum()} 帧")
        self.w.trace_state.setToolTip(r.state.text())
