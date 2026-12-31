"""Recording, low-rate diagnostics, and candidate preparation tabs."""

from concurrent.futures import ThreadPoolExecutor
import csv
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QPlainTextEdit,
    QProgressBar, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from .charts import Charts
from .style import icon_button
from .prepare import Candidate, tcl_path
from .trend_reader import PageStart, read_page
from .telemetry import TICK_HZ, PROFILES, Timeline, export_csv, export_trend, load_record


def button(text, clicked, name=""):
    item = QPushButton(text)
    item.setObjectName(name)
    item.clicked.connect(clicked)
    return item


def label(text="", name="muted"):
    item = QLabel(text)
    item.setObjectName(name)
    item.setWordWrap(True)
    return item


def armed_window(data):
    if (data.get("active") and data.get("channel_mask") in (31, 47)
            and not data.get("triggered") and not data.get("count")):
        if data.get("unload_trigger"):
            return "已就绪，等待进入卸流"
        return "已就绪，等待新给定生效" if data.get("update_trigger") else "已就绪，等待启动"
    return ""


def window_span(info, rows):
    # The trigger can arrive minutes after arming. Only the stored PL ticks
    # bound a trace, including any gap inside it. Never estimate from count.
    if not rows:
        return "跨度未知"
    ticks = (rows[-1]["tick"] - rows[0]["tick"]) % 2**64
    return f"{1000 * ticks / info['pl_ticks_hz']:.8g} ms"


def complete_frames(rows):
    complete = sum(bool(r.get("pwm_receipt") and r.get("p0_valid") and r["groups"] == 15
                        and r.get("current_valid") and r.get("speed_valid") and r.get("position_valid")
                        and r.get("valid_mask", 0) & 16) for r in rows)
    return f"完整帧 {complete}/{len(rows)}"


def window_profile(info, rows):
    source = "卸流" if info.get("unload_trigger") else "新给定" if info.get("update_trigger") else "启动"
    span = f" · PL tick {rows[0]['tick']}–{rows[-1]['tick']}" if rows else ""
    return f"10 kHz · {source} · {complete_frames(rows)} · {window_span(info, rows)}{span}"


def capture_summary(data):
    if not data.get("schema"):
        return "尚无捕获记录"
    state = "采集中" if data.get("active") else "已结束"
    if data.get("full"):
        state += " · 已满"
    if data.get("discontinuous"):
        state += " · 帧身份不连续"
    if data.get("channel_mask") in (31, 47):
        if armed_window(data):
            state = armed_window(data)
        elif data.get("ended_early"):
            state = "提前结束"
        return (f"#{data.get('capture_id')} · {state} · {data['count']}/256 · 采集漏 {data.get('missed', 0)}"
                f" · 缺控制回读 {data.get('control_missing', '未知')} · 触发采样号 {data.get('trigger_id', '未知')}")
    return (f"记录 #{data.get('capture_id', '—')} ｜{state} ｜{data['count']} / 256 条 ｜"
            f"跳过 {data.get('missed', '—')} ｜重复 {data.get('duplicates', '—')}")


FILE_IO = ThreadPoolExecutor(max_workers=1, thread_name_prefix="StudioCSV")


class Records(QWidget):
    opened = Signal(object, object)
    page_ready = Signal(object, int)
    exported = Signal(object, object)

    def __init__(self, send, report):
        super().__init__()
        self.send, self.report = send, report
        self.saved_file = self.archive_folder = self.raw_path = None
        self.completing_download = False
        self.loaded = None
        self.drive_armed = False
        self.connected = False
        self.downloading = False
        self.info = {}
        layout = QVBoxLayout(self)
        self.controls = QWidget()
        controls = QHBoxLayout(self.controls)
        controls.setContentsMargins(0, 0, 0, 0)
        self.start = button("开始记录", lambda: send("request", "trace-start", 15))
        self.refresh = button("读取状态", lambda: send("request", "trace-status"))
        self.freeze = button("结束记录", lambda: send("request", "trace-stop"))
        self.download = button("下载 NDJSON", self.choose_download, "primary")
        for widget in (self.start, self.refresh, self.freeze, self.download):
            controls.addWidget(widget)
        controls.addStretch()
        layout.addWidget(self.controls)
        self.controls.hide()
        self.state = label("固件记录状态等待读取")
        layout.addWidget(self.state)
        self.state.hide()
        self.progress = QProgressBar()
        self.progress.hide()
        layout.addWidget(self.progress)
        files = QHBoxLayout()
        self.open_file = button("导入文件…", self.choose_record)
        files.addWidget(self.open_file)
        self.png_timer = QTimer(self, interval=50)
        self.png_timer.timeout.connect(self.finish_png)
        self.csv_job = None
        self.csv_timer = QTimer(self, interval=35)
        self.csv_timer.timeout.connect(self.finish_page)
        self.csv_pages = []
        self.csv_next = None
        self.prev_page = button("上一段", lambda: self.request_page(self.csv_index - 1))
        self.next_page = button("下一段", lambda: self.request_page(self.csv_index + 1))
        for item in (self.prev_page, self.next_page):
            files.addWidget(item)
            item.hide()
        self.export = button("导出 CSV", self.choose_export)
        self.export.setEnabled(False)
        self.flat_adc = QCheckBox("展开 ADC 列")
        self.flat_adc.setToolTip("按游标查看 CH1–5 原码和 ADC 端名义电压，导出 CSV 时展开 10 列")
        self.flat_adc.hide()
        self.charts = Charts()
        self.charts.hint = lambda _: "暂无有效采样"
        files.addWidget(self.charts.channel_button())
        icon_button(self.charts.mode_button, "cursor", self.charts.mode_button.toolTip())
        files.addWidget(self.charts.mode_button)
        self.png = button("导出 PNG", self.choose_png)
        self.png.setEnabled(False)
        files.addStretch()
        files.addWidget(self.flat_adc)
        files.addWidget(self.export)
        files.addWidget(self.png)
        self.file_bar = files
        layout.addLayout(files)
        self.file_state = label()
        self.open_file.setToolTip("打开全程记录 CSV 或单次捕获 NDJSON")
        layout.addWidget(self.file_state)
        layout.addWidget(self.charts, 1)
        self.set_connected(False)

    def set_connected(self, connected):
        self.connected = connected
        if not connected:
            self.info = {}
            self.downloading = False
            self.progress.hide()
            self.state.setText("固件记录状态等待读取")
        self.update_buttons()

    def update_buttons(self):
        self.start.setEnabled(self.connected and not self.downloading and not self.info.get("active"))
        self.refresh.setEnabled(self.connected)
        self.freeze.setEnabled(self.connected and not self.downloading)
        self.download.setEnabled(self.connected and not self.drive_armed and not self.downloading and
                                 bool(self.info.get("schema")) and not self.info.get("active"))

    def update_trace(self, info):
        self.info = info
        self.state.setText(capture_summary(info))
        self.update_buttons()

    def choose_download(self):
        path, _ = QFileDialog.getSaveFileName(self, "保存实验记录", "motor_control_record.ndjson",
                                              "NDJSON (*.ndjson)")
        if path:
            self.begin_download(Path(path))

    def begin_download(self, path):
        self.saved_file = path
        self.downloading = True
        self.progress.setRange(0, 0)
        self.progress.show()
        self.update_buttons()
        self.send("download", path)

    def update_progress(self, done, total):
        self.progress.setRange(0, max(total, 1))
        self.progress.setValue(done)

    def finish_download(self, info, callback=None):
        self.downloading = False
        self.progress.hide()
        if info is not None:
            self.update_trace(info)
            self.completing_download = True
            try:
                if callback:
                    callback(self.saved_file, *load_record(self.saved_file))
                else:
                    self.open_record(self.saved_file)
            finally:
                self.completing_download = False
        self.update_buttons()

    def choose_png(self):
        if self.archive_folder:
            from .archive import unused_file
            self.save_png(unused_file(self.archive_folder, "waveform", ".png"), background=True)
            return
        path, _ = QFileDialog.getSaveFileName(self, "导出当前记录视野", "waveform.png", "PNG (*.png)")
        if path:
            self.save_png(Path(path), background=True)

    def save_png(self, path, *, background=False):
        image = self.charts.snapshot()
        if background:
            self.png.setEnabled(False)
            self.png_path = path
            self.png_raw = self.raw_path
            self.png_job = FILE_IO.submit(image.save, str(path), "PNG")
            self.png_timer.start()
        else:
            self.report(f"波形已保存：{path}" if image.save(str(path), "PNG") else "保存 PNG 失败")

    def finish_png(self):
        if not self.png_job.done():
            return
        self.png_timer.stop()
        self.png.setEnabled(True)
        if self.png_job.result():
            self.exported.emit(self.png_raw, self.png_path)
            self.report(f"波形已保存 · {self.png_path}")
        else:
            self.report("保存 PNG 失败")

    def request_page(self, index):
        path = self.csv_path
        start = self.csv_pages[index] if index < len(self.csv_pages) else self.csv_next
        self.load_csv(path, index, start)

    def locate_tick(self, path, tick, title="故障", *, exact=True):
        self.cancel_page()
        self.event_title, self.event_exact = title, exact
        self.load_csv(path, 0, PageStart(), tick)

    def load_csv(self, path, index, start, tick=None):
        from .trend_reader import locate_tick
        self.seek_tick = tick
        self.csv_job = FILE_IO.submit(read_page, path, start) if tick is None else FILE_IO.submit(locate_tick, path, tick)
        self.pending_page = path, index, start
        self.open_file.setEnabled(False)
        self.prev_page.setEnabled(False)
        self.next_page.setEnabled(False)
        self.csv_timer.start()

    def finish_page(self):
        if not self.csv_job.done():
            return
        self.csv_timer.stop()
        self.open_file.setEnabled(True)
        path, index, start = self.pending_page
        # Selecting the opened recording can synchronously change the list
        # selection. The completed read is no longer a pending page to cancel.
        job, self.csv_job = self.csv_job, None
        try:
            if self.seek_tick is None:
                rows_in_page, following = job.result()
            else:
                self.csv_pages, rows_in_page, following = job.result()
                index, start = len(self.csv_pages) - 1, self.csv_pages[-1]
        except (OSError, ValueError, csv.Error) as error:
            self.report(f"无法读取趋势 CSV：{error}")
        else:
            self.csv_pages = self.csv_pages[:index] + [start]
            self.csv_path = path
            self.csv_index = index
            self.csv_next = following
            if not index or self.seek_tick is not None:
                self.opened.emit(path, None)
            self.loaded = None
            self.export.setEnabled(True)
            self.flat_adc.setVisible(any(sample and sample.get("adc_schema") == 2 for _, sample in rows_in_page))
            self.charts.frequency = TICK_HZ
            self.charts.show_rows(rows_in_page)
            if self.seek_tick is None:
                self.charts.restore()
            self.file_state.setToolTip(f"{path.name} · 时间段 {start.segment} · 第 {index+1} 页")
            self.file_state.setText(f"整次实验 · 第 {index+1} 页")
            if self.seek_tick is not None:
                idx = min((i for i, (_, row) in enumerate(rows_in_page) if row),
                          key=lambda i: abs(rows_in_page[i][1]["tick"] - self.seek_tick))
                # show_rows retains A/B only for the same underlying data.
                if not self.charts.scope_range.currentIndex() or len(self.charts.positions) != 2:
                    self.charts.clear_cursor()
                    self.charts.scope_range.setCurrentIndex(0)
                    self.charts.place(self.charts.x[idx])
                self.charts.focus_tick(self.seek_tick)
                actual = rows_in_page[idx][1]["tick"]
                if self.event_exact:
                    delta = actual - self.seek_tick
                    offset = ("晚" if delta > 0 else "早") + f" {abs(delta) * 1000 / TICK_HZ:.3f} 毫秒"
                    status = f"已定位到{self.event_title} · " + ("正好采到事件时刻" if not delta else "最近实测点比事件" + offset)
                else:
                    status = f"已定位到首次观测到该状态的位置 · {self.event_title}"
                source = "事件" if self.event_exact else "首次观测"
                self.file_state.setToolTip(self.file_state.toolTip() + f" · {source} tick {self.seek_tick} · 实测 tick {actual}")
                self.file_state.setText(status)
                self.report(status)
            self.page_ready.emit(path, start.segment)
            self.png.setEnabled(bool(rows_in_page))
        paged = len(self.csv_pages) > 1 or self.csv_next is not None
        self.prev_page.setVisible(paged)
        self.next_page.setVisible(paged)
        self.prev_page.setEnabled(bool(self.csv_pages) and self.csv_index > 0)
        self.next_page.setEnabled(self.csv_next is not None)

    def choose_record(self):
        path, _ = QFileDialog.getOpenFileName(self, "打开实验记录", "", "实验记录 (*.ndjson *.csv)")
        if path:
            self.open_record(Path(path))

    def cancel_page(self):
        self.csv_timer.stop()
        self.open_file.setEnabled(True)
        if self.csv_job:
            self.csv_job.cancel()
            self.csv_job = None
            self.prev_page.setEnabled(bool(self.csv_pages) and self.csv_index > 0)
            self.next_page.setEnabled(self.csv_next is not None)

    def open_record(self, path):
        self.cancel_page()
        if path.suffix.lower() == ".csv":
            self.load_csv(path, 0, PageStart())
            return
        try:
            info, rows = load_record(path)
        except (ValueError, OSError) as error:
            self.report(f"无法打开记录：{error}")
            return
        self.csv_pages.clear()
        self.csv_next = None
        self.prev_page.hide()
        self.next_page.hide()
        self.png.setEnabled(bool(rows))
        self.loaded = info, rows
        self.opened.emit(path, info)
        alignment = info.get("channel_mask") in (31, 47)
        timeline = Timeline(frequency=info["pl_ticks_hz"], gap=0.00015 if alignment else 0.03)
        for row in rows:
            timeline.append(row)
        self.charts.frequency = info["pl_ticks_hz"]
        self.charts.follow = True
        self.charts.show_rows(timeline.rows)
        self.charts.restore()
        self.page_ready.emit(path, 1)
        profile = PROFILES.get(info.get("hardware_profile"), "未知候选")
        if alignment:
            profile = "高速采样 · " + window_profile(info, rows)
        self.file_state.setToolTip(f"{path.name} ｜ {profile} ｜ {capture_summary(info)}")
        if alignment:
            self.file_state.setText(f"10 kHz · {complete_frames(rows)} · 采集漏 {info.get('missed', 0)}"
                                    f" · 缺控制回读 {info.get('control_missing', '未知')}"
                                    + (" · 提前结束" if info.get("ended_early") else ""))
        else:
            self.file_state.setText(f"单次捕获 · {profile} · {len(rows)} 点")
        self.export.setEnabled(True)
        self.flat_adc.setVisible(info.get("hardware_profile") == 3)

    def choose_export(self):
        from .archive import unused_file
        if self.archive_folder:
            path = unused_file(self.archive_folder, "export", ".csv")
        else:
            name, _ = QFileDialog.getSaveFileName(self, "导出记录", "motor_control_record.csv", "CSV (*.csv)")
            if not name:
                return
            path = Path(name)
        loaded, source, flat = self.loaded, self.raw_path, self.flat_adc.isChecked()

        def work():
            if loaded:
                export_csv(path, *loaded, flat_adc=flat and loaded[0].get("hardware_profile") == 3)
            else:
                export_trend(source, path, flat)
            return path

        def done(saved):
            self.exported.emit(source, saved)
            self.report(f"已导出 · {saved}")

        self.jobs.submit(work, done, executor=FILE_IO)

    def export_record(self, path):
        try:
            export_csv(path, *self.loaded, flat_adc=self.flat_adc.isChecked() and self.loaded[0].get("hardware_profile") == 3)
            self.report(f"CSV 已保存：{path}")
        except (ValueError, OSError) as error:
            self.report(f"CSV 导出失败：{error}")


def table(headers):
    widget = QTableWidget(0, len(headers))
    widget.setHorizontalHeaderLabels(headers)
    widget.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    widget.verticalHeader().hide()
    widget.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    widget.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    widget.setAlternatingRowColors(True)
    return widget


def rows(widget, data):
    widget.setRowCount(len(data))
    for row, values in enumerate(data):
        for column, value in enumerate(values):
            widget.setItem(row, column, QTableWidgetItem(str(value)))


def feedback_table(caption, values=None, currents="—"):
    labels = ("原码 / count", "零偏 / count", "OTR", "零偏样本数", "状态")
    if values is None:
        values = [("—", "—")] * len(labels)
    cells = "".join(f"<tr><td>{name}</td><td>{a}</td><td>{b}</td></tr>"
                    for name, (a, b) in zip(labels, values))
    return (f"{caption}<table cellspacing='1' width='100%'>"
            f"<tr><td></td><td><b>A</b></td><td><b>B</b></td></tr>{cells}</table>"
            f"相电流 A / B / C　{currents}")


class Preparation(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        controls = QHBoxLayout()
        self.profile = QComboBox()
        for index, name in ((1, "SELFTEST"), (2, "REAL")):
            self.profile.addItem(PROFILES[index], name)
        controls.addWidget(self.profile)
        controls.addWidget(button("核对候选文件", self.refresh))
        self.save = button("生成 XSDB 脚本", self.choose_script, "primary")
        controls.addWidget(self.save)
        controls.addStretch()
        layout.addLayout(controls)
        layout.addWidget(label("此页准备 SELFTEST 和 AN9238 REAL IO。AN706 请按中文首板指南使用独立启动脚本。"
                               "运行中的候选以 TCP 读回为准。"))
        self.details = QPlainTextEdit()
        self.details.setReadOnly(True)
        layout.addWidget(self.details, 1)
        self.profile.currentIndexChanged.connect(self.refresh)
        self.save.setEnabled(False)

    def refresh(self):
        try:
            self.candidate = Candidate.load(self.profile.currentData())
            self.details.setPlainText(candidate_text(self.candidate))
        except (OSError, ValueError, KeyError, IndexError) as error:
            self.candidate = None
            self.details.setPlainText(f"候选文件无法核对：{error}\n请先完成对应候选的离线构建。")
        self.save.setEnabled(self.candidate is not None)

    def choose_script(self):
        path, _ = QFileDialog.getSaveFileName(self, "保存 XSDB 辅助脚本", "prepare_motor_control.tcl",
                                              "Tcl 脚本 (*.tcl)")
        if path:
            try:
                self.candidate.save_xsdb(Path(path))
                self.details.setPlainText(candidate_text(self.candidate) + f"\n\nXSDB Console\nsource {tcl_path(Path(path))}")
            except OSError as error:
                self.details.appendPlainText(f"\n写入脚本失败：{error}")


def candidate_text(candidate):
    return (
        "获现场授权后，在 Vitis 中打开以下工作区并运行启动项。\n"
        "等 R5 停在入口后，在同一 XSDB Console 执行生成的脚本。\n"
        "核对 PL 配置与目标选择，随后手动继续 R5_0。最后连接 Studio TCP。\n\n"
        f"Vitis 工作区    {candidate.workspace}\n"
        f"Vitis 启动项    {candidate.launch}\n"
        f"启动配置       {candidate.config}\n"
        f"R5 ELF        {candidate.elf}\n"
        f"A53 FSBL      {candidate.fsbl}\n"
        f"PL bit        {candidate.bit}\n"
        f"LTX           {candidate.ltx}\n"
        f"XSA           {candidate.xsa}\n"
        f"PS 初始化      {candidate.psu_init}\n\n"
        "加载和实机执行状态：NOT_RUN"
    )
