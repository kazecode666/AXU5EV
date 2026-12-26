"""Manual diagnostic snapshot and live feedback view."""

from datetime import datetime
import json
from time import monotonic

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QGridLayout, QGroupBox, QHBoxLayout, QPlainTextEdit,
    QScrollArea, QLineEdit, QStackedWidget, QVBoxLayout, QWidget,
)

from .diagnostic_values import COUNTERS, OUTPUT_ALERT, counter_deltas, snapshot_fields
from .panels import button, feedback_table, label, rows, table
from .style import set_alert


DRIVE_FIELDS = (
    ("pwm_en", "功率缓冲使能 (PWM_EN)", "读取时记录的 PL 输出。引脚和缓冲状态以现场测量为准。"),
    ("relcon", "继电器控制 (RELCON)", "读取时记录的 PL 输出。继电器触点状态以实测为准。"),
    ("encon", "驱动使能 (ENCON)", "读取时记录的 PL 输出。驱动器状态以现场反馈为准。"),
    ("f_reset", "驱动复位 (F_Reset_n)", "读取时记录的 PL 输出。低电平表示复位请求。"),
    ("ctrl_en", "控制与反馈缓冲 (CTRL_EN)", "同时控制 U2 控制输出和 U3 反馈输入"),
    ("ctrl_request", "R5 缓冲请求", "驱动接口的缓冲使能请求，PL 输出另列。"),
    ("pwm_stop", "PWM 快速禁止", "PL 快速禁止逻辑，解除此位不构成输出许可"),
    ("inhibit_latch", "禁止锁存", "控制接口的禁止锁存逻辑"),
    ("reference_valid", "PL 参考值有效性", "本次诊断记录的 PL 参考值状态。"),
    ("reference", "PL 收到的控制请求", "随 PL 参考值接收的控制标志，受保护逻辑约束。"),
    ("r5_reference", "R5 发出的控制请求", "取自 R5 最近处理的控制周期。"),
)
ENCODER_FIELDS = (
    ("qep_source", "输入状态", "根据输入缓冲状态和实验模式判断，物理输入以现场测量为准。"),
    ("receiver_ready", "数字接收器", "数字输入达到稳定条件，物理接线需实测。"),
    ("qep_count", "累计计数 (QEP)", "诊断读取时的有符号累计计数。机械原点需另行设定。"),
    ("z_seen", "Z 标记", "编码器接收器锁存的已见标志"),
    ("z_count", "Z 锁存计数", "最近一次接收 Z 边沿锁存的有符号计数"),
    ("z_time", "Z 锁存时间 (PL)", "最近一次接收 Z 边沿锁存的时间，按 50 MHz 转秒"),
    ("illegal", "非法跳变", "A、B 两相同时变化的累计次数，以及两次可比读数之差。"),
    ("encoder_angle", "编码器电角", "根据编码器计数换算的电角度，单位为 rad。"),
    ("position", "在线位置", "来自底栏使用的在线样本。位置读数通过有效性检查后显示。"),
    ("speed", "在线速度", "来自底栏使用的在线样本。速度读数通过有效性检查后显示。"),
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
    ("pwm_permission", "内部 PWM 使用许可",
     "独立 PWM 从机读回。总许可与 A/B/C 上、下管许可共同门控。引脚输出以现场测量为准。"),
    ("pwm_adopted", "PWM 比较值生效记录", "读取 PWM 模块的生效编号。读取前后编号一致时显示。"),
    ("pwm_duty", "三相逻辑占空比", "有效比较值 / 半周期，未扣除死区或计入引脚硬禁止"),
    ("foc_angle", "FOC 控制角", "FOC 运算使用的电角度。控制与反馈须来自同一采样时刻。"),
    ("foc_reference", "FOC 参考值编号", "FOC 同帧捕获的参考传输版本。"),
    ("voltage", "计算电压 Ud / Uq", "FOC 同帧有效的 dq 计算值，实际端电压待测"),
)
STALE = "诊断读数不可用，请重新读取"


class Diagnostics(QWidget):
    def __init__(self, send):
        super().__init__()
        self.previous = None
        self.snapshot = None
        self.identity = {}
        self.last_reply = None
        self.last_feedback_reply = None
        self.received = None
        self.output_alert = False
        self.fields = {}
        self.counter_cells = {}
        layout = QVBoxLayout(self)
        self.names = {k: title for k, title, _ in DRIVE_FIELDS + ENCODER_FIELDS + FAULT_FIELDS + PWM_FIELDS + COUNTERS}
        self.names.update(an706_raw="ADC 原码", an706_adc="采样", frozen_frame="诊断帧", rt_frame="实时帧")
        self.controls = controls = QHBoxLayout()
        self.send = send
        self.pending = self.automatic = False
        self.next_read = 0
        self.failure = ""
        self.historical = False
        self.session = 0
        self.source = {}
        self.baseline = None
        self.read = button("刷新", self.request_once, "primary")
        self.period = QComboBox()
        for title, seconds in (("手动", 0), ("0.5 秒", .5), ("1 秒", 1), ("2 秒", 2)):
            self.period.addItem(title, seconds)
        self.period.setCurrentIndex(2)
        self.period.setToolTip("仅在诊断可见或订阅快照时自动读取")
        self.freeze = button("冻结", self.toggle_hold)
        self.freeze.setCheckable(True)
        self.pin = button("设为基线", self.pin_baseline)
        self.pin.setCheckable(True)
        self.pin.setEnabled(False)
        for item in (self.period, self.freeze, self.read, self.pin):
            controls.addWidget(item)
        self.stamp = label("等待手动读取")
        controls.addWidget(self.stamp, 1)
        self.advanced_toggle = QCheckBox("显示原始数据")
        controls.addWidget(self.advanced_toggle)
        layout.addLayout(controls)

        self.overview = label("连接后读取候选身份", "detail")
        self.overview.setToolTip("PL 逻辑来自上次手动读取。实际引脚和功率状态以现场测量为准。")
        layout.addWidget(self.overview)
        self.search = QLineEdit(placeholderText="搜索中文名、字段名或位域，例如 过流、ERRI、qep_count、rt_drive_flags")
        self.matches = QPlainTextEdit()
        self.matches.setReadOnly(True)
        self.search.textChanged.connect(self.find_fields)
        layout.addWidget(self.search)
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
        self.drive_grid = drive
        self.io_hint = label("PL 输出逻辑 · 物理输出待测")
        drive.addWidget(self.io_hint, len(DRIVE_FIELDS), 0, 1, 2)
        self.fault_grid = self.group(grid, 0, 1, "驱动故障", FAULT_FIELDS)
        self.encoder_grid = self.group(grid, 1, 0, "编码器反馈", ENCODER_FIELDS)
        adc = self.group(grid, 1, 1, "电流采样与校准", ())
        adc.setColumnStretch(2, 1)
        adc.addWidget(label("A 路"), 0, 1)
        adc.addWidget(label("B 路"), 0, 2)
        for row, (key, title) in enumerate((
            ("raw", "ADC 原码 / count"), ("offset", "零偏 / count"), ("otr", "本帧超量程 (OTR)"),
            ("accum", "零偏样本数"), ("cal", "零偏标定状态"),
        ), 1):
            adc.addWidget(label(title), row, 0)
            self.field(adc, f"{key}_a", row, 1)
            self.field(adc, f"{key}_b", row, 2)
        adc.addWidget(label("标定编号"), 6, 0)
        self.field(adc, "cal_version", 6, 1, span=2)
        adc.addWidget(label("相电流 A / B / C"), 7, 0)
        self.field(adc, "currents", 7, 1, span=2,
                   tooltip="A、B 相来自 ADC。C 相按 Ic = −(Ia + Ib) 计算。")
        adc.addWidget(label("增益与零偏见设备状态中的采样与校准。"), 8, 0, 1, 3)
        self.legacy_adc_widgets = [adc.itemAt(index).widget() for index in range(adc.count())]
        self.field(adc, "an706_adc", 0, 0, span=3)
        self.field(adc, "an706_raw", 1, 0, span=3,
                   tooltip="CH1–8 来自本次手动冻结快照。在线趋势只有 CH1–5。")
        self.fields["an706_adc"].hide()
        self.fields["an706_raw"].hide()
        realtime = self.group(grid, 2, 0, "实时控制与通信", (
            ("rt_frame", "R5 最近处理的采样", "采样编号与采样时刻。时刻以 PL 上电时钟为基准。"),
            ("frozen_frame", "PL 诊断读数对应的采样", "本次诊断数据的采样编号和时刻。可与在线反馈来自不同采样。"),
        ))
        self.realtime_group = realtime.parentWidget()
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
        self.pwm_grid = self.group(grid, 2, 1, "PWM 与电压输出", PWM_FIELDS)
        grid.setRowStretch(3, 1)
        scroll.setWidget(content)
        self.stack.addWidget(scroll)

        advanced = QWidget()
        detail = QVBoxLayout(advanced)
        copies = QHBoxLayout()
        self.copy_raw = button("复制诊断数据", self.copy_snapshot)
        self.copy_reply = button("复制命令响应", self.copy_receipt)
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
        self.raw_detail.setAccessibleName("设备身份、诊断数据和命令响应")
        contents.addWidget(self.raw_detail, 2)
        detail.addLayout(contents, 1)
        self.stack.addWidget(advanced)
        self.stack.addWidget(self.matches)
        self.advanced_toggle.toggled.connect(self.find_fields)
        self.set_identity({})

    def find_fields(self):
        query = self.search.text().strip().lower()
        if not query or self.advanced_toggle.isChecked():
            self.stack.setCurrentIndex(int(self.advanced_toggle.isChecked()))
            return
        self.stack.setCurrentWidget(self.matches)
        fields = {k: field.text() for k, field in self.fields.items() if not field.isHidden()}
        fields.update({k: v for k, v in (self.snapshot or {}).items() if k != "words"})
        results = []
        for k, v in fields.items():
            name = f"{self.names.get(k, '')}  {k}    {v}"
            if query in name.lower():
                results.append(name)
        self.matches.setPlainText("\n\n".join(results) or "没有匹配的读数")

    def toggle_hold(self):
        self.freeze.setText("继续" if self.freeze.isChecked() else "冻结")
        self.next_read = 0
        self.refresh_age()

    def pin_baseline(self):
        self.baseline = self.snapshot if self.pin.isChecked() else None
        self.pin.setText("取消基线" if self.baseline else "设为基线")
        self.pin.setToolTip(f"对照基线 · {self.clock_time}" if self.baseline else "")

    def poll(self, subscribed):
        if (subscribed and self.period.currentData() and not self.freeze.isChecked()
                and monotonic() >= self.next_read):
            self.request_once(automatic=True)

    def request_once(self, *, automatic=False):
        if self.pending or not self.identity or not self.read.isEnabled():
            return
        self.pending = True
        self.automatic = automatic
        self.requested_at = monotonic()
        self.send("request", "diagnostics")

    def complete(self, error=""):
        delay = monotonic() - self.requested_at if self.pending else 0
        self.pending = False
        self.next_read = monotonic() + max(self.period.currentData(), 2 if error or delay > .2 else 0)
        self.failure = error
        self.refresh_age()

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
        display = self.source if self.snapshot is not None else identity
        an706 = display.get("hardware_profile") == 3
        for widget in self.legacy_adc_widgets:
            widget.setVisible(display.get("hardware_profile") in (1, 2))
        self.fields["an706_adc"].setVisible(an706)
        self.fields["an706_raw"].setVisible(an706)
        for row, (key, _, _) in enumerate(DRIVE_FIELDS):
            show = key in {"inhibit_latch", "ctrl_request", "pwm_stop", "r5_reference"} if an706 else key != "inhibit_latch"
            self.fields[key].setVisible(show)
            self.drive_grid.itemAtPosition(row, 0).widget().setVisible(show)
        for row, (key, heading, _) in enumerate(DRIVE_FIELDS):
            term = self.drive_grid.itemAtPosition(row, 0).widget()
            term.setText({"ctrl_request": "共享缓冲请求", "r5_reference": "控制器请求"}.get(key, heading)
                         if an706 else heading)
        self.fault_grid.itemAtPosition(0, 0).widget().setText("控制器保护判定" if an706 else FAULT_FIELDS[0][1])
        for row, (key, heading, _) in enumerate(ENCODER_FIELDS):
            if key in {"receiver_ready", "position"}:
                term = self.encoder_grid.itemAtPosition(row, 0).widget()
                if key == "receiver_ready":
                    self.fields[key].setVisible(an706)
                    term.setVisible(an706)
                else:
                    term.setText("相对位移" if an706 else "在线位置")
            elif key == "z_time":
                self.encoder_grid.itemAtPosition(row, 0).widget().setText("Z 锁存时间" if an706 else heading)
        for row, (key, _, _) in enumerate(PWM_FIELDS):
            if key == "foc_reference":
                self.pwm_grid.itemAtPosition(row, 0).widget().setText("FOC 电流参考" if an706 else "FOC 参考值编号")
        self.refresh_overview()
        self.refresh_advanced()

    def set_reply(self, action, reply):
        self.last_reply = {"action": action.name, "reply": reply, "time": datetime.now().isoformat(timespec="seconds")}
        self.copy_reply.setEnabled(True)
        self.refresh_advanced()

    def set_feedback_reply(self, request, response):
        self.last_feedback_reply = {"request": request, "response": response, "time": datetime.now().isoformat(timespec="seconds")}
        self.copy_reply.setEnabled(True)
        self.refresh_advanced()

    def clear_session(self):
        self.advanced_toggle.setChecked(False)
        self.set_identity({})
        self.clear_epoch("会话已断开 · 等待重新读取")
        self.refresh_overview()

    def clear_epoch(self, reason):
        self.last_reply = None
        self.last_feedback_reply = None
        self.copy_reply.setEnabled(False)
        self.fields["position"].setText("—")
        self.fields["speed"].setText("—")
        self.previous = self.baseline = None
        self.pin.setEnabled(False)
        self.pin.setChecked(False)
        self.pin.setText("设为基线")
        self.historical = self.snapshot is not None
        self.session += 1
        self.pending = False
        self.next_read = 0
        self.stamp.setText(reason)
        self.refresh_age()
        self.refresh_advanced()

    def update_snapshot(self, data, received=None):
        discard = self.pending and self.automatic and self.freeze.isChecked()
        self.complete()
        if discard:
            return None
        words = data.get("words", [])
        profile = self.identity.get("hardware_profile")
        expected = [0x41374331, 2] if profile == 3 else [0x4D435431, 3]
        if len(words) != 80 or words[:2] != expected or (profile == 3 and data.get("diagnostic_epoch") != 0x41374301):
            self.complete(STALE)
            return None
        endpoint = self.baseline or self.previous
        try:
            delta, note = counter_deltas(endpoint, data)
            values = snapshot_fields(data, profile, endpoint, delta)
            totals = [data[key] for key in self.counter_cells]
        except (KeyError, IndexError, TypeError, ValueError):
            self.complete(STALE)
            return None
        self.source = self.identity
        self.snapshot = data
        self.historical = False
        self.captured_session = self.session
        self.pin.setEnabled(True)
        self.set_identity(self.identity)
        if profile == 3 and self.identity.get("external_outputs"):
            values["output_warning"] = "具备驱动输出能力 · 物理状态未测"
        note = note.replace("上次手动读取", "固定基线" if self.baseline else "上帧")

        for key, value in values.items():
            if key in self.fields:
                reading = self.fields[key]
                reading.setText(value)
                if key in ("an706_adc", "an706_raw"):
                    # Let the outer scroll area carry all rows even at 125% DPI.
                    reading.setMinimumHeight((value.count("\n") + 1) * reading.fontMetrics().lineSpacing() + 4)
        self.io_hint.setText(values["output_warning"])
        self.output_alert = values["output_alert"]
        if self.identity.get("read_only") or self.identity.get("transport_core") == "A53_0":
            if endpoint is None:
                note = "首次读取 · overrun 含启动累计，运行增量待下次读取"
            elif delta is not None:
                note += f" · 区间新增 overrun +{data['overruns'] - endpoint['overruns']}"
        self.fields["counter_note"].setText(note)
        for index, (key, (total, change)) in enumerate(self.counter_cells.items()):
            total.setText(str(totals[index]))
            change.setText(f"+{delta[index]}" if delta is not None else "—")
        self.snapshot = self.previous = data
        self.received = received or monotonic()
        self.clock_time = datetime.fromtimestamp(datetime.now().timestamp() - (monotonic() - self.received)).strftime("%H:%M:%S")
        self.refresh_age()
        self.refresh_overview()
        rows(self.raw, [(index, value, f"0x{value:08X}") for index, value in enumerate(words)])
        self.copy_raw.setEnabled(True)
        self.refresh_advanced()
        if profile == 3:
            return values["an706_adc"]
        pairs = tuple(tuple(values[f"{key}_{channel}"] for channel in ("a", "b"))
                      for key in ("raw", "offset", "otr", "accum", "cal"))
        return feedback_table(f"{self.clock_time}　读数 #{data['sequence']} · 标定 #{words[15]}",
                              pairs, values["currents"])

    def refresh_age(self):
        if self.snapshot is not None:
            age = int(monotonic() - self.received)
            tag = "历史诊断" if age >= 5 or self.historical else "快照"
            if self.freeze.isChecked():
                tag += " · 已冻结"
            self.stamp.setText(f"{tag} · 会话 {self.captured_session + 1} · {self.clock_time} 读取 · {age} s 前")
        if self.failure:
            self.stamp.setText((self.stamp.text() + " · " if self.snapshot else "") + "读取失败 " + self.failure)

    def refresh_overview(self):
        if self.historical:
            self.overview.setText("历史快照 · 当前输出不能依据此帧判断")
            return
        if self.identity.get("hardware_profile") == 3:
            app = self.identity.get("application_id")
            interface = self.identity.get("pl_interface_id")
            ids = f" · 应用 0x{app:08X} / 接口 0x{interface:08X}" if app is not None and interface is not None else ""
            capability = ("只读" if self.identity.get("read_only") else
                          "具备驱动输出能力" if self.identity.get("external_outputs") else "外部输出禁止")
            self.overview.setText(f"AN706 · {capability} · 物理状态未测" + ids)
            set_alert(self.overview, False)
            return
        set_alert(self.overview, self.output_alert)
        if self.output_alert:
            self.overview.setText(f"上次 PL 读回 · {OUTPUT_ALERT}")
            return
        state = {"禁止": "有效", "未置位": "未触发"}.get(self.fields["pwm_stop"].text())
        if state:
            message = f"上次 PL 读回 · PWM 快速禁止{state} · 物理输出待测"
        elif self.snapshot is not None:
            message = "上次诊断无 PL 输出逻辑回读"
        else:
            message = "待读取驱动输出状态"
        self.overview.setText(message)

    def update_live(self, monitor, sample):
        for field, key, unit in (("position", "position_mm", "mm"), ("speed", "speed_mm_s", "mm/s")):
            reading = monitor.values[key].text()
            value = f"{reading} {unit}" if reading != "—" else "无有效在线反馈"
            if monitor.received is not None and self.identity.get("hardware_profile") != 3:
                value += f" · #{sample['sample_id']}"
            if self.identity.get("hardware_profile") == 2 and reading != "—":
                value += " · 物理反馈未确认"
            self.fields[field].setText(value)

    def refresh_advanced(self):
        self.find_fields()
        metadata = {key: value for key, value in (self.snapshot or {}).items() if key != "words"}
        self.raw_detail.setPlainText(self.as_json({
            "identity": self.identity, "snapshot_identity": self.source, "diagnostics": metadata, "last_command_receipt": self.last_reply,
            "last_feedback_receipt": self.last_feedback_reply,
        }))

    @staticmethod
    def as_json(data):
        return json.dumps(data, ensure_ascii=False, indent=2)

    def copy_snapshot(self):
        QApplication.clipboard().setText(self.as_json(self.snapshot))

    def copy_receipt(self):
        replies = {"command": self.last_reply, "feedback": self.last_feedback_reply}
        QApplication.clipboard().setText(self.as_json(replies if self.last_feedback_reply else self.last_reply))
