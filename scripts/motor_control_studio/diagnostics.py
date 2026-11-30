"""Manual diagnostic snapshot and live feedback view."""

from datetime import datetime
import json
from time import monotonic

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QGridLayout, QGroupBox, QHBoxLayout, QPlainTextEdit,
    QScrollArea, QStackedWidget, QVBoxLayout, QWidget,
)

from .diagnostic_values import COUNTERS, counter_deltas, snapshot_fields
from .panels import button, feedback_table, label, rows, table


DRIVE_FIELDS = (
    ("pwm_en", "功率缓冲使能 (PWM_EN)", "冻结 PL 输出，物理管脚和缓冲状态须现场读测"),
    ("relcon", "继电器控制 (RELCON)", "冻结 PL 输出，不能确认继电器已经吸合"),
    ("encon", "驱动使能 (ENCON)", "冻结 PL 输出，物理驱动状态待测"),
    ("f_reset", "驱动复位 (F_Reset_n)", "冻结 PL 输出，低电平表示复位请求"),
    ("ctrl_en", "控制与反馈缓冲 (CTRL_EN)", "同时控制 U2 控制输出和 U3 反馈输入"),
    ("ctrl_request", "R5 缓冲请求", "本次诊断读取的 I/O 控制寄存器，独立于冻结 PL 输出"),
    ("pwm_stop", "PWM 快速禁止", "PL 快速禁止逻辑，解除此位不构成输出许可"),
    ("reference_valid", "参考包有效", "冻结 PL 参考状态"),
    ("reference", "PL 参考请求项", "冻结参考包的请求位，可与最终输出逻辑不同"),
    ("r5_reference", "R5 参考请求项", "最近一次 R5 实时帧的参考标志，独立于 PL 冻结回读"),
)
ENCODER_FIELDS = (
    ("qep_source", "输入状态", "来自冻结 PL 输出及固件候选身份，物理链路需现场验证"),
    ("qep_count", "累计计数 (QEP)", "冻结接收器有符号计数，未定义机械原点"),
    ("z_seen", "Z 标记", "编码器接收器锁存的已见标志"),
    ("z_count", "Z 锁存计数", "最近一次接收 Z 边沿锁存的有符号计数"),
    ("z_time", "Z 锁存时间 (PL)", "最近一次接收 Z 边沿锁存的时间，按 50 MHz 转秒"),
    ("illegal", "非法跳变", "A/B 两位同时变化次数及可比手动快照间增量"),
    ("encoder_angle", "编码器电角", "冻结数字编码器电角，有效位不能证明物理反馈"),
    ("position", "位置 · 在线 sample", "PS 组和位置有效位，时效同底栏"),
    ("speed", "速度 · 在线 sample", "PS 组和速度有效位，时效同底栏"),
)
FAULT_FIELDS = (
    ("fault_summary", "R5 实时帧判定", "故障判定位保留原值，读取自最近实时帧"),
    ("erri", "驱动故障输入 (ERRI)", "低有效。与 ERRU 独立，实际故障原因须外部证据"),
    ("erru", "驱动故障输入 (ERRU)", "低有效。缓冲关闭会进入保护判定"),
    ("stop_reason", "停机原因 (STOP)", "R5 StopReason 回读，可能保留此前的停机原因"),
)
PWM_FIELDS = (
    ("pwm_period", "整载波周期 / 频率", "100 MHz 名义 PWM 时钟，整周期，不含实测时钟误差"),
    ("deadtime", "上管 / 下管开通死区", "分别按 PWM 100 MHz 时钟换算"),
    ("pwm_adopted", "内部 PWM 采用", "独立 PWM 从机回读，检查完成位与读取前后身份"),
    ("pwm_duty", "三相逻辑占空比", "有效比较值 / 半周期，未扣除死区或计入引脚硬禁止"),
    ("foc_angle", "FOC 控制角", "冻结 FOC 输入角，要求采样 ID 和 tick 同帧匹配"),
    ("voltage", "计算电压 Ud / Uq", "FOC 同帧有效的 dq 计算值，实际端电压待测"),
)
STALE = "快照不可用 · 请重新读取"


class Diagnostics(QWidget):
    def __init__(self, send):
        super().__init__()
        self.previous = None
        self.snapshot = None
        self.identity = {}
        self.last_reply = None
        self.received = None
        self.fields = {}
        self.counter_cells = {}
        layout = QVBoxLayout(self)
        controls = QHBoxLayout()
        self.read = button("读取诊断快照", lambda: send("request", "diagnostics"), "primary")
        controls.addWidget(self.read)
        self.stamp = label("等待手动读取")
        controls.addWidget(self.stamp, 1)
        self.advanced_toggle = QCheckBox("高级诊断 / 原始数据")
        controls.addWidget(self.advanced_toggle)
        layout.addLayout(controls)

        self.overview = label("连接后读取候选身份", "detail")
        layout.addWidget(self.overview)
        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        grid = QGridLayout(content)
        grid.setContentsMargins(0, 0, 6, 0)
        for col in (0, 1):
            grid.setColumnStretch(col, 1)
        drive = self.group(grid, 0, 0, "驱动与输出状态", DRIVE_FIELDS)
        self.io_hint = label("PL 输出逻辑 · 物理输出待测")
        drive.addWidget(self.io_hint, len(DRIVE_FIELDS), 0, 1, 2)
        self.group(grid, 0, 1, "驱动故障", FAULT_FIELDS)
        self.group(grid, 1, 0, "编码器反馈", ENCODER_FIELDS)
        adc = self.group(grid, 1, 1, "电流采样与校准", ())
        adc.setColumnStretch(2, 1)
        adc.addWidget(label("A 路"), 0, 1)
        adc.addWidget(label("B 路"), 0, 2)
        for row, (key, title) in enumerate((
            ("raw", "ADC 原码 / count"), ("offset", "零偏 / count"), ("otr", "本帧超量程 (OTR)"),
            ("accum", "校准累积 / 样本"), ("cal", "校准状态"),
        ), 1):
            adc.addWidget(label(title), row, 0)
            self.field(adc, f"{key}_a", row, 1)
            self.field(adc, f"{key}_b", row, 2)
        adc.addWidget(label("校准版本"), 6, 0)
        self.field(adc, "cal_version", 6, 1, span=2)
        adc.addWidget(label("Ia / Ib / Ic 重构"), 7, 0)
        self.field(adc, "currents", 7, 1, span=2)
        adc.addWidget(label("查看增益暂存与换算，请转到实时运行 · 反馈标定。"), 8, 0, 1, 3)
        realtime = self.group(grid, 2, 0, "实时控制与通信", (
            ("rt_frame", "R5 最近实时帧", "R5 诊断读取的最近帧 ID 及 50 MHz PL 时间"),
            ("frozen_frame", "PL 冻结帧", "同一次手动读取中冻结的帧 ID 及 50 MHz PL 时间"),
        ))
        for col, title in ((1, "累计"), (2, "增量")):
            realtime.addWidget(label(title), 2, col)
        for row, (key, title, tooltip) in enumerate(COUNTERS, 3):
            term = label(title)
            term.setToolTip(tooltip)
            realtime.addWidget(term, row, 0)
            total, delta = label("—"), label("—")
            realtime.addWidget(total, row, 1)
            realtime.addWidget(delta, row, 2)
            self.counter_cells[key] = total, delta
        realtime.addWidget(label("计数对比"), 8, 0)
        self.field(realtime, "counter_note", 8, 1, span=2)
        self.group(grid, 2, 1, "PWM 与电压输出", PWM_FIELDS)
        grid.setRowStretch(3, 1)
        scroll.setWidget(content)
        self.stack.addWidget(scroll)

        advanced = QWidget()
        detail = QVBoxLayout(advanced)
        copies = QHBoxLayout()
        self.copy_raw = button("复制快照及 80 字", self.copy_snapshot)
        self.copy_reply = button("复制最近命令回执", self.copy_receipt)
        self.copy_raw.setEnabled(False)
        self.copy_reply.setEnabled(False)
        copies.addWidget(self.copy_raw)
        copies.addWidget(self.copy_reply)
        copies.addStretch()
        detail.addLayout(copies)
        contents = QHBoxLayout()
        self.raw = table(("字索引", "无符号值", "十六进制"))
        contents.addWidget(self.raw, 1)
        self.raw_detail = QPlainTextEdit()
        self.raw_detail.setReadOnly(True)
        self.raw_detail.setAccessibleName("快照元数据、身份和命令回执")
        contents.addWidget(self.raw_detail, 2)
        detail.addLayout(contents, 1)
        self.stack.addWidget(advanced)
        self.advanced_toggle.toggled.connect(lambda shown: self.stack.setCurrentIndex(int(shown)))

    def group(self, grid, row, col, title, terms):
        frame = QGroupBox(title)
        inner = QGridLayout(frame)
        inner.setAlignment(Qt.AlignmentFlag.AlignTop)
        inner.setVerticalSpacing(4)
        inner.setColumnStretch(1, 1)
        grid.addWidget(frame, row, col, Qt.AlignmentFlag.AlignTop)
        for index, (key, heading, note) in enumerate(terms):
            term = label(heading)
            term.setWordWrap(False)
            term.setToolTip(note)
            inner.addWidget(term, index, 0)
            self.field(inner, key, index, 1, tooltip=note)
        return inner

    def field(self, group, key, row, column, *, span=1, tooltip=""):
        reading = label("—", "diagValue")
        reading.setToolTip(tooltip)
        reading.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        group.addWidget(reading, row, column, 1, span)
        self.fields[key] = reading

    def set_identity(self, identity):
        self.identity = identity
        self.refresh_overview()
        self.refresh_advanced()

    def set_reply(self, action, reply):
        self.last_reply = {"action": action.name, "reply": reply}
        self.copy_reply.setEnabled(True)
        self.refresh_advanced()

    def clear_session(self):
        self.identity = {}
        self.clear_epoch("会话已断开 · 等待重新读取")
        self.overview.setText("会话已断开")

    def clear_epoch(self, reason):
        self.last_reply = None
        self.copy_reply.setEnabled(False)
        self.fields["position"].setText("—")
        self.fields["speed"].setText("—")
        self.clear_snapshot(reason)

    def clear_snapshot(self, reason):
        self.previous = self.snapshot = self.received = None
        self.stamp.setText(reason)
        for key, reading in self.fields.items():
            if key not in ("position", "speed"):
                reading.setText("—")
        for pair in self.counter_cells.values():
            for reading in pair:
                reading.setText("—")
        self.io_hint.setText("PL 输出逻辑 · 物理输出待测")
        self.raw.setRowCount(0)
        self.copy_raw.setEnabled(False)
        self.refresh_overview()
        self.refresh_advanced()

    def update_snapshot(self, data):
        words = data["words"]
        if len(words) != 80 or words[:2] != [0x4D435431, 3]:
            self.clear_snapshot(STALE)
            return feedback_table(STALE)
        delta, note = counter_deltas(self.previous, data)
        values = snapshot_fields(data, self.identity.get("hardware_profile"), self.previous, delta)
        for key, value in values.items():
            if key in self.fields:
                self.fields[key].setText(value)
        self.io_hint.setText(values["output_warning"])
        self.fields["counter_note"].setText(note)
        for index, (key, (total, change)) in enumerate(self.counter_cells.items()):
            total.setText(str(data[key]))
            change.setText(f"+{delta[index]}" if delta is not None else "—")
        self.snapshot = self.previous = data
        self.received = monotonic()
        self.clock_time = datetime.now().strftime("%H:%M:%S")
        self.refresh_age()
        self.refresh_overview()
        rows(self.raw, [(index, value, f"0x{value:08X}") for index, value in enumerate(words)])
        self.copy_raw.setEnabled(True)
        self.refresh_advanced()
        pairs = tuple(tuple(values[f"{key}_{channel}"] for channel in ("a", "b"))
                      for key in ("raw", "offset", "otr", "accum", "cal"))
        return feedback_table(f"{self.clock_time}　快照 #{data['sequence']}　·　版本 {words[15]}",
                              pairs, values["currents"])

    def refresh_age(self):
        if self.snapshot is not None:
            age = int(monotonic() - self.received)
            self.stamp.setText(f"冻结快照 #{self.snapshot['sequence']} · {self.clock_time} · 已过 {age} 秒")

    def refresh_overview(self):
        profile = self.identity.get("hardware_profile")
        prefix = "REAL IO 功率硬禁　｜　" if profile == 2 else ""
        state = {"禁止": "已置位", "未置位": "未置位"}.get(self.fields["pwm_stop"].text())
        output = f"冻结快照 · PWM 快速禁止{state}" if state else "等待手动读取输出逻辑"
        self.overview.setText(prefix + output)

    def update_live(self, monitor, sample):
        for field, key, unit in (("position", "position_mm", "mm"), ("speed", "speed_mm_s", "mm/s")):
            reading = monitor.values[key].text()
            value = f"{reading} {unit}" if reading != "—" else "无有效在线反馈"
            if monitor.received is not None:
                value += f" · #{sample['sample_id']}"
            if self.identity.get("hardware_profile") == 2 and reading != "—":
                value += " · 物理反馈未确认"
            self.fields[field].setText(value)

    def refresh_advanced(self):
        metadata = {key: value for key, value in (self.snapshot or {}).items() if key != "words"}
        self.raw_detail.setPlainText(self.as_json({
            "identity": self.identity, "diagnostics": metadata, "last_command_receipt": self.last_reply,
        }))

    @staticmethod
    def as_json(data):
        return json.dumps(data, ensure_ascii=False, indent=2)

    def copy_snapshot(self):
        QApplication.clipboard().setText(self.as_json(self.snapshot))

    def copy_receipt(self):
        QApplication.clipboard().setText(self.as_json(self.last_reply))
