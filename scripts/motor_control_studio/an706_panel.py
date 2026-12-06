"""Operator workflow for AN706. Confirmation uses the existing live sample stream."""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN
from time import monotonic

from PySide6.QtWidgets import QCheckBox, QGridLayout, QGroupBox, QLineEdit, QMessageBox, QProgressBar

from .panels import button, label
from .style import set_alert

LANES = ("A 相电流", "B 相电流", "C 相电流", "母线电流", "母线电压")
REQUESTS = {"an706-config", "an706-zero", "an706-abort", "an706-clear", "qep-feedback"}
MASK32 = (1 << 32) - 1
MASK64 = (1 << 64) - 1


def fixed_value(text, bits):
    value = Decimal(text)
    if not value.is_finite() or abs(value) > 32768:
        raise ValueError
    scaled = int((value * (1 << bits)).to_integral_value(rounding=ROUND_HALF_EVEN))
    if not -2**31 <= scaled < 2**31:
        raise ValueError
    return scaled


@dataclass
class Operation:
    verb: str
    tick: int
    deadline: float
    version: int = 0
    mask: int = 0
    biases: tuple = ()
    acknowledged: bool = False


class An706Panel(QGroupBox):
    def __init__(self, send):
        super().__init__("反馈与标定")
        self.send = send
        self.operation = None
        self.sample = None
        self.received = 0.0
        self.columns = []
        grid = QGridLayout(self)
        for col, title in enumerate(("通道", "启用", "零偏 (count)", "增益 / count")):
            heading = label(title)
            heading.setWordWrap(False)
            grid.addWidget(heading, 0, col)
        for row, name in enumerate(LANES, 1):
            use, bias, gain = QCheckBox(), QLineEdit(), QLineEdit()
            use.setAccessibleName(f"启用{name}")
            bias.setAccessibleName(f"{name}零偏")
            gain.setAccessibleName(f"{name}增益")
            bias.setPlaceholderText("count")
            gain.setPlaceholderText("V/count" if row == 5 else "A/count")
            for field in (bias, gain):
                field.setMaximumWidth(112)
                field.setMinimumWidth(60)
                field.setMaxLength(24)
                field.textChanged.connect(self.preview)
            use.toggled.connect(self.preview)
            channel = label(f"{name} ({'V' if row == 5 else 'A'})")
            channel.setWordWrap(False)
            grid.addWidget(channel, row, 0)
            grid.addWidget(use, row, 1)
            grid.addWidget(bias, row, 2)
            grid.addWidget(gain, row, 3)
            self.columns.append((use, bias, gain))
        self.preview_text = label("填写需要启用的通道。增益使用实测值。")
        grid.addWidget(self.preview_text, 6, 0, 1, 4)
        self.apply = button("应用参数", self.configure, "primary")
        self.zero = button("三相零偏标定", self.start_zero)
        self.abort = button("取消标定", self.cancel)
        self.qep = button("开启编码器反馈", self.enable_qep)
        self.clear = button("清除标定", self.clear_calibration)
        for index, widget in enumerate((self.apply, self.zero, self.abort, self.qep, self.clear)):
            grid.addWidget(widget, 7 + index // 2, (index % 2) * 2, 1, 2)
        self.summary = label("等待反馈")
        self.feedback = label("编码器反馈未开启")
        self.progress = QProgressBar()
        self.progress.setRange(0, 1024)
        self.progress.setFormat("%p%")
        self.progress.hide()
        grid.addWidget(self.summary, 10, 0, 1, 4)
        grid.addWidget(self.progress, 11, 0, 1, 4)
        grid.addWidget(self.feedback, 12, 0, 1, 4)
        self.update_controls()

    def confirmation(self, title, text):
        return QMessageBox.question(self, title, text, QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                    QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes

    def preview(self):
        count, invalid = 0, []
        for index, (use, bias, gain) in enumerate(self.columns):
            bias.setEnabled(use.isChecked() and self.operation is None)
            gain.setEnabled(use.isChecked() and self.operation is None)
            if not use.isChecked():
                continue
            try:
                bias_value = fixed_value(bias.text(), 16)
                gain_value = fixed_value(gain.text(), 24)
                if not gain_value or index == 4 and gain_value < 0:
                    raise ValueError
                gain.setToolTip(f"换算后 {gain_value / 2**24:.10g} {'V' if index == 4 else 'A'}/count")
                bias.setToolTip(f"换算后 {bias_value / 2**16:.10g} count")
                count += 1
            except (InvalidOperation, ValueError):
                gain.setToolTip("增益超出范围、量化为零，或母线电压增益为负。")
                invalid.append(LANES[index])
        self.preview_text.setText("请检查 " + "、".join(invalid) if invalid else
                                  f"{count} 路已填写 · 悬停可查看换算值" if count else "填写需要启用的通道。")

    def update_controls(self):
        available = self.sample is not None and monotonic() - self.received < .75
        pending = self.operation is not None
        for widget in (self.apply, self.zero, self.qep, self.clear):
            widget.setEnabled(available and not pending)
        self.abort.setEnabled(pending and self.operation.verb == "an706-zero")
        for use, _, _ in self.columns:
            use.setEnabled(not pending)
        self.preview()

    def next_version(self):
        versions = {lane["active_version"] for lane in self.sample["adc_lanes"]}
        versions.update(lane["sample_version"] for lane in self.sample["adc_lanes"])
        next_version = (max(versions) + 1) & MASK32 or 1
        while next_version in versions:
            next_version = (next_version + 1) & MASK32 or 1
        return next_version

    def begin(self, verb, status, *args, version=0, mask=0, biases=()):
        if self.sample is None or monotonic() - self.received >= .75:
            self.finish("反馈已过期，请等待新的读数。", True)
            return
        self.operation = Operation(verb, self.sample["tick"], monotonic() + 3.0, version, mask, biases)
        self.summary.setText(status)
        set_alert(self.summary, False)
        self.progress.setVisible(verb == "an706-zero")
        self.progress.setValue(0)
        self.update_controls()
        self.send("request", verb, *args)

    def configure(self):
        pairs, mask = [], 0
        try:
            for index, (use, bias, gain) in enumerate(self.columns):
                if use.isChecked():
                    b, g = fixed_value(bias.text(), 16), fixed_value(gain.text(), 24)
                    if not g or index == 4 and g < 0:
                        raise ValueError(LANES[index])
                    mask |= 1 << index
                    pairs.extend((b, g))
                else:
                    pairs.extend((0, 0))
        except (InvalidOperation, ValueError):
            self.finish("参数无效。请检查零偏、增益范围及极性。", True)
            return
        if not mask:
            self.finish("请至少启用一个通道。", True)
            return
        if self.confirmation("确认实测参数", "确认启用通道的零偏、增益和极性来自独立实测？") and self.sample:
            version = self.next_version()
            self.begin("an706-config", "正在应用测量参数…", version, mask, "measured", *pairs,
                       version=version, mask=mask, biases=tuple(pairs[::2]))

    def start_zero(self):
        if self.sample is None or self.sample["active_enable"] & 7 != 7:
            self.finish("请先应用三相实测增益并启用三相。", True)
            return
        if self.confirmation("确认无功率零流", "确认外部驱动和动力已物理隔离，且三相实际为零电流？") and self.sample:
            version = self.next_version()
            self.begin("an706-zero", "正在零偏标定…", version, "isolated", "zero-current", version=version)

    def cancel(self):
        if self.operation and self.operation.verb == "an706-zero":
            previous = self.operation
            tick = self.sample["tick"] if self.sample else previous.tick
            self.operation = Operation("an706-abort", tick, monotonic() + 3.0, previous.version)
            self.summary.setText("正在取消标定…")
            self.progress.hide()
            self.update_controls()
            self.send("request", "an706-abort")

    def clear_calibration(self):
        if self.confirmation("清除标定", "确认停用全部五路换算？"):
            self.begin("an706-clear", "正在清除标定…")

    def enable_qep(self):
        if self.confirmation("开启编码器反馈", "确认动力已物理隔离，J16 控制输出已断开？"):
            self.begin("qep-feedback", "正在开启编码器反馈…", "enable")

    def receipt(self, verb, error=None):
        if self.operation is None or self.operation.verb != verb:
            return
        if error:
            messages = {
                "AN706_CONFIG_DENIED": "参数未提交。请检查通道参数并确认设备已停止。",
                "AN706_CALIBRATION_DENIED": "标定未开始。请检查停机状态和三相测量配置。",
                "QEP_FEEDBACK_DENIED": "编码器反馈未开启。请等待停机完成后重试。",
            }
            self.finish(messages.get(error, "控制器拒绝了本次操作，请检查停机状态和反馈。"), True)
        else:
            self.operation.acknowledged = True

    def update_sample(self, sample):
        if self.sample is None or self.sample["tick"] != sample["tick"]:
            self.received = monotonic()
        self.sample = sample
        if not sample.get("qep_buffer_requested"):
            self.feedback.setText("编码器反馈未开启")
        elif not sample.get("qep_feedback_qualified"):
            self.feedback.setText("编码器反馈正在建立或不可用")
        elif not sample.get("speed_valid"):
            self.feedback.setText("已开启编码器反馈 · 正在建立测速窗口")
        else:
            self.feedback.setText("位置为本次反馈相对位移 · 接线与方向以实测为准")
        self.update_controls()
        op = self.operation
        if op is None or not op.acknowledged or not 10000 <= (sample["tick"] - op.tick) & MASK64 < 2**63:
            return
        quality = sample["adc_quality"]
        active = sample["adc_lanes"]
        phases_done = all(lane["active_version"] == op.version for lane in active[:3])
        if op.verb == "an706-config":
            if quality & (1 << 13):
                self.finish("参数未生效，控制器拒绝了配置。", True)
            elif sample["active_enable"] == op.mask and all(lane["active_version"] == op.version and
                                                            lane["bias_q16"] == bias
                                                            for lane, bias in zip(active, op.biases)):
                self.finish("测量参数已生效 · 增益来源由操作者确认")
        elif op.verb == "an706-zero":
            self.progress.setValue(sample["cal_samples"])
            if quality & (1 << 15):
                self.finish("标定超时：有效零流样本不足，请检查采集和接线。", True)
            elif quality & ((1 << 14) | (1 << 16)):
                self.finish("标定失败：请求未被接受或采样中断。", True)
            elif quality & (1 << 17) and phases_done and sample["cal_samples"] == 1024:
                self.finish("三相零偏标定完成 · 已核对活动结果")
        elif op.verb == "an706-abort" and not quality & (1 << 12):
            self.finish("标定已先完成，取消未撤销已生效结果。" if phases_done and quality & (1 << 17) else "标定已停止")
        elif op.verb == "an706-clear" and sample["active_enable"] == 0:
            self.finish("标定已清除，五路换算已停用")
        elif op.verb == "qep-feedback" and sample.get("qep_feedback_qualified"):
            self.finish("编码器反馈已开启 · 请检查位移和方向")

    def tick(self):
        if self.operation is not None and monotonic() >= self.operation.deadline:
            self.finish("等待结果超时，无法确认生效。请检查连接或按 STOP。", True)
        self.update_controls()

    def finish(self, message, failed=False):
        self.operation = None
        self.progress.hide()
        self.summary.setText(message)
        set_alert(self.summary, failed)
        self.update_controls()

    def reset(self, message):
        self.sample = None
        self.finish(message)
        self.feedback.setText("编码器反馈状态未知")
