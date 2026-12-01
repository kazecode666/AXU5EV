"""Recording, low-rate diagnostics, and candidate preparation tabs."""

from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QPlainTextEdit,
    QProgressBar, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from .charts import Charts
from .prepare import Candidate, tcl_path
from .trend_reader import PageStart, read_page
from .telemetry import TICK_HZ, PROFILES, Timeline, export_csv, load_record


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


def capture_summary(data):
    if not data.get("schema"):
        return "尚无捕获记录"
    state = "采集中" if data.get("active") else "已冻结"
    if data.get("full"):
        state += " · 已满"
    if data.get("discontinuous"):
        state += " · 帧身份不连续"
    return (f"捕获 {data.get('capture_id', '—')} ｜{state} ｜{data['count']} / 256 条 ｜"
            f"跳过 {data.get('missed', '—')} ｜重复 {data.get('duplicates', '—')}")


FILE_IO = ThreadPoolExecutor(max_workers=1, thread_name_prefix="StudioCSV")


class Records(QWidget):
    def __init__(self, send, report):
        super().__init__()
        self.send, self.report = send, report
        self.saved_file = None
        self.loaded = None
        self.connected = False
        self.downloading = False
        self.info = {}
        layout = QVBoxLayout(self)
        layout.addWidget(label("固件记录 · 256 条，每至少 2 ms 尝试取最近帧"))
        controls = QHBoxLayout()
        self.start = button("开始记录", lambda: send("request", "trace-start", 15))
        self.refresh = button("读取状态", lambda: send("request", "trace-status"))
        self.freeze = button("冻结记录", lambda: send("request", "trace-stop"))
        self.download = button("下载 NDJSON", self.choose_download, "primary")
        for widget in (self.start, self.refresh, self.freeze, self.download):
            controls.addWidget(widget)
        controls.addStretch()
        layout.addLayout(controls)
        self.state = label("固件记录状态等待读取")
        layout.addWidget(self.state)
        self.progress = QProgressBar()
        self.progress.hide()
        layout.addWidget(self.progress)
        files = QHBoxLayout()
        self.open_file = button("打开记录…", self.choose_record)
        files.addWidget(self.open_file)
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
        files.addWidget(self.export)
        self.charts = Charts()
        files.addWidget(self.charts.channel_button())
        self.png = button("导出波形 PNG", self.choose_png)
        self.png.setEnabled(False)
        files.addWidget(self.png)
        files.addStretch()
        layout.addLayout(files)
        self.file_state = label("本地回看 · 支持固件 Trace NDJSON、PC 趋势 CSV")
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
        self.download.setEnabled(self.connected and not self.downloading and
                                 bool(self.info.get("schema")) and not self.info.get("active"))

    def update_trace(self, info):
        self.info = info
        self.state.setText(capture_summary(info))
        self.update_buttons()

    def choose_download(self):
        path, _ = QFileDialog.getSaveFileName(self, "保存冻结记录", "motor_control_record.ndjson",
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

    def finish_download(self, info):
        self.downloading = False
        self.progress.hide()
        if info is not None:
            self.update_trace(info)
            self.open_record(self.saved_file)
        self.update_buttons()

    def choose_png(self):
        path, _ = QFileDialog.getSaveFileName(self, "导出当前记录视野", "waveform.png", "PNG (*.png)")
        if path:
            self.save_png(Path(path))

    def save_png(self, path):
        image = QImage(self.charts.size() * 2, QImage.Format.Format_RGB32)
        image.fill(Qt.GlobalColor.white)
        painter = QPainter(image)
        painter.scale(2, 2)
        try:
            self.charts.render(painter, QPoint())
        finally:
            painter.end()
        self.report(f"波形已保存：{path}" if image.save(str(path), "PNG") else "保存 PNG 失败")

    def request_page(self, index):
        path = self.csv_path
        start = self.csv_pages[index] if index < len(self.csv_pages) else self.csv_next
        self.load_csv(path, index, start)

    def load_csv(self, path, index, start):
        self.csv_job = FILE_IO.submit(read_page, path, start)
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
        try:
            rows_in_page, following = self.csv_job.result()
        except (OSError, ValueError, csv.Error) as error:
            self.report(f"无法读取趋势 CSV：{error}")
        else:
            self.csv_pages = self.csv_pages[:index] + [start]
            self.csv_path = path
            self.csv_index = index
            self.csv_next = following
            self.loaded = None
            self.export.setEnabled(False)
            self.charts.frequency = TICK_HZ
            self.charts.show_rows(rows_in_page)
            self.charts.restore()
            self.png.setEnabled(bool(rows_in_page))
            self.file_state.setText(f"{self.csv_path.name}　·　PC 趋势　·　时间段 {start.segment}　·　第 {index+1} 页")
        self.prev_page.setVisible(bool(self.csv_pages))
        self.next_page.setVisible(bool(self.csv_pages))
        self.prev_page.setEnabled(bool(self.csv_pages) and self.csv_index > 0)
        self.next_page.setEnabled(self.csv_next is not None)
        self.csv_job = None

    def choose_record(self):
        path, _ = QFileDialog.getOpenFileName(self, "打开实验记录", "", "实验记录 (*.ndjson *.csv)")
        if path:
            self.open_record(Path(path))

    def open_record(self, path):
        self.csv_timer.stop()
        self.open_file.setEnabled(True)
        if self.csv_job:
            self.csv_job.cancel()
            self.csv_job = None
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
        timeline = Timeline(frequency=info["pl_ticks_hz"], gap=0.03)
        for row in rows:
            timeline.append(row)
        self.charts.frequency = info["pl_ticks_hz"]
        self.charts.follow = True
        self.charts.show_rows(timeline.rows)
        self.charts.restore()
        profile = PROFILES.get(info.get("hardware_profile"), "未知候选")
        self.file_state.setText(f"{path.name} ｜ {profile} ｜ {capture_summary(info)}")
        self.export.setEnabled(True)

    def choose_export(self):
        path, _ = QFileDialog.getSaveFileName(self, "导出记录", "motor_control_record.csv", "CSV (*.csv)")
        if path:
            self.export_record(Path(path))

    def export_record(self, path):
        try:
            export_csv(path, *self.loaded)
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


def signed32(value):
    return value - (1 << 32) if value & 0x80000000 else value


def feedback_table(caption, values=None, currents="—"):
    labels = ("原码 / count", "零偏 / count", "OTR", "校准计数", "状态")
    if values is None:
        values = [("—", "—")] * len(labels)
    cells = "".join(f"<tr><td>{name}</td><td>{a}</td><td>{b}</td></tr>"
                    for name, (a, b) in zip(labels, values))
    return (f"{caption}<table cellspacing='1' width='100%'>"
            f"<tr><td></td><td><b>A</b></td><td><b>B</b></td></tr>{cells}</table>"
            f"Ia / Ib / Ic（重构）　{currents} A")


def counter_change(previous, current):
    if previous is None:
        return "等待下一次手动快照"
    ticks = current["rt_tick"] - previous["rt_tick"]
    frames, remainder = divmod(ticks, 5000)
    keys = ("irq_frames", "exact_ack_count", "commits", "overruns", "rejects")
    changes = [current[k] - previous[k] for k in keys]
    id_step = current["rt_sample_id"] - previous["rt_sample_id"]
    # Only compare monotonically increasing endpoints corroborated by frame identity.
    if (frames <= 0 or remainder or id_step != frames * 500 or changes[0] != frames
            or previous["words"][:2] != current["words"][:2]
            or any(delta < 0 or delta > frames for delta in changes)):
        return "端点不可比"
    return " / ".join(map(str, changes))


class Diagnostics(QWidget):
    def __init__(self, send):
        super().__init__()
        layout = QVBoxLayout(self)
        controls = QHBoxLayout()
        self.previous = None
        self.read = button("读取诊断快照", lambda: send("request", "diagnostics"), "primary")
        self.read.setEnabled(False)
        controls.addWidget(self.read)
        self.stamp = label("等待手动读取")
        self.stamp.setWordWrap(False)
        controls.addWidget(self.stamp)
        controls.addStretch()
        layout.addLayout(controls)
        self.summary = table(("分组", "项目", "快照读数"))
        self.summary.horizontalHeader().setMinimumSectionSize(80)
        self.summary.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.summary.verticalHeader().setDefaultSectionSize(25)
        layout.addWidget(self.summary, 1)
        raw = QCheckBox("展开 80 个原始字")
        layout.addWidget(raw)
        self.raw = table(("字索引", "无符号值", "十六进制"))
        self.raw.hide()
        layout.addWidget(self.raw, 1)
        raw.toggled.connect(self.raw.setVisible)

    def update_snapshot(self, data):
        word = data["words"]
        quality = word[2]
        calibrated = ("完成" if quality & 32 else "未完成", "完成" if quality & 64 else "未完成")
        stamp = datetime.now().strftime("%H:%M:%S")
        self.stamp.setText(f"上次手动快照　{stamp}　·　序号 {data['sequence']}")
        stamp_line = f"{stamp}　快照 #{data['sequence']}　·　版本 {word[15]}"
        offsets = f"{signed32(word[11])/65536:.3f} / {signed32(word[12])/65536:.3f}"
        otr = f"{(quality >> 3) & 1} / {(quality >> 4) & 1}"
        counts = f"{word[13]} / {word[14]}"
        valid = (quality & 0x1ff) == 0xe7
        foc_matched = (word[41] & 6) == 2 and word[42:45] == word[3:6]
        angle = signed32(word[52]) + word[51] / 2**32
        electrical = f"{angle:.5f} rad" if foc_matched else "无同帧参考"
        currents = " / ".join(f"{signed32(w)/2**24:.4f}" for w in word[8:11]) if valid else "无效"
        rows(self.summary, [
            ("PS–PL", "诊断序号 / 实时采样 ID / tick", f"{data['sequence']} / {data['rt_sample_id']} / {data['rt_tick']}"),
            ("ADC", "ADC A / B 原码", f"{word[6]} / {word[7]}"),
            ("ADC", "ADC A / B 零偏（码值）", offsets),
            ("ADC", "ADC A / B OTR · 累积计数", f"{otr}　·　{counts}"),
            ("ADC", "ADC Ia / Ib / Ic 重构 (A)", currents),
            ("ADC", "ADC 标定 A / B / 版本", f"{calibrated[0]} / {calibrated[1]} / {word[15]}"),
            ("QEP", "QEP 计数 / Z 计数 / 非法计数", f"{signed32(word[16])} / {signed32(word[17])} / {word[20]}"),
            ("FOC", "FOC 电角度 / 参考版本", f"{electrical} / {word[45] if foc_matched else '—'}"),
            ("PWM", "PWM 采用序号 / 比较值 / 一致性",
             f"{data['pwm_adopted_sequence']} / {data['pwm_compare']} / {'有效' if data['pwm_receipt_coherent'] else '无效'}"),
            ("PWM", "PWM 周期 / 死区寄存器字（只读）", f"{data['pwm_period']} / 0x{data['pwm_deadtime']:08X}"),
            ("R5", "实时故障 / STOP 原因", f"0x{data['rt_fault']:08X} / {data['stop_reason']}"),
            ("驱动 IO", "实时 CTRL_EN / 驱动请求字", f"{data['rt_ctrl_enable']} / 0x{data['rt_drive_flags']:08X}"),
            ("驱动 IO", "RTL 最终输出逻辑（word 78[11:7]）", f"0x{(word[78] >> 7) & 31:02X}"),
            ("R5", "IRQ / 精确 ACK / Overrun", f"{data['irq_frames']} / {data['exact_ack_count']} / {data['overruns']}"),
            ("R5", "较上次 Δ IRQ / ACK / COMMIT / overrun / 拒绝", counter_change(self.previous, data)),
            ("PS–PL", "COMMIT / 拒绝", f"{data['commits']} / {data['rejects']}"),
        ])
        self.previous = data
        rows(self.raw, [(index, value, f"0x{value:08X}") for index, value in enumerate(word)])
        return feedback_table(stamp_line, (
            (word[6], word[7]),
            tuple(f"{signed32(w)/65536:.3f}" for w in word[11:13]),
            ((quality >> 3) & 1, (quality >> 4) & 1),
            (word[13], word[14]),
            calibrated,
        ), currents)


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
        layout.addWidget(label("选择用于准备的本地候选。运行中的硬件模式以 TCP 读回为准。"))
        self.details = QPlainTextEdit()
        self.details.setReadOnly(True)
        layout.addWidget(self.details, 1)
        self.profile.currentIndexChanged.connect(self.refresh)
        self.refresh()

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
