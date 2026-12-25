"""Operator workflow for AN706. Confirmation uses the existing live sample stream."""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN
from itertools import count
from time import monotonic

from PySide6.QtWidgets import QCheckBox, QGridLayout, QGroupBox, QLineEdit, QMessageBox, QProgressBar

from .panels import button, label
from .style import set_alert

LANES = ("A 相电流", "B 相电流", "C 相电流", "母线电流", "母线电压")
MASK32 = (1 << 32) - 1
MASK64 = (1 << 64) - 1
CAL_BUSY, CAL_FAILED, CAL_TIMEOUT, CAL_DENIED, CAL_DONE = (1 << bit for bit in (12, 14, 15, 16, 17))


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
    ticket: int
    deadline: float
    version: int = 0
    mask: int = 0
    biases: tuple = ()
    phase_before: tuple = ()
    receipt_tick: int | None = None
    stopped_status: bool = False
    timed_out: bool = False

    @property
    def acknowledged(self):
        return self.receipt_tick is not None


class An706Panel(QGroupBox):
    def __init__(self, send):
        super().__init__("采样参数草稿")
        self.writable = False
        self.send = send
        self.t11 = False
        self.mbdl4 = self.e4 = self.power_profile = False
        self.e4_allowed = set()
        self.nominal = False
        self.unified = False
        self.operation = None
        self.tickets = count(1)
        self.issued_version = None
        self.load_biases = True
        self.bias_sync_required = False
        self.sample = None
        self.received = 0.0
        self.columns = []
        grid = QGridLayout(self)
        for col, title in enumerate(("参数草稿", "启用", "零偏 (count)", "增益 / count")):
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
                field.setMaximumWidth(212)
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
        grid.setColumnStretch(3, 2)
        grid.setColumnStretch(2, 1)
        self.preview_text = label("填写需要启用的通道。增益使用实测值。")
        grid.addWidget(self.preview_text, 6, 0, 1, 4)
        self.apply = button("应用参数", self.configure, "primary")
        self.zero = button("电流零点校准", self.start_zero)
        self.abort = button("取消标定", self.cancel)
        self.qep = button("开启编码器反馈", self.enable_qep)
        self.clear = button("清除标定", self.clear_calibration)
        for index, widget in enumerate((self.apply, self.zero, self.abort, self.clear)):
            grid.addWidget(widget, 7 + index // 2, (index % 2) * 2, 1, 2)
        self.summary = label("等待反馈")
        self.feedback = label("编码器反馈未开启")
        self.progress = QProgressBar()
        self.progress.setRange(0, 1024)
        self.progress.setFormat("%v / 1024")
        self.progress.hide()
        grid.addWidget(self.summary, 10, 0, 1, 4)
        grid.addWidget(self.progress, 11, 0, 1, 4)
        self.active = label("生效零偏 · 等待反馈")
        grid.addWidget(self.active, 13, 0, 1, 4)
        self.sync_bias = button("同步生效零偏", self.sync_phase_biases)
        grid.addWidget(self.sync_bias, 14, 0, 1, 4)
        self.update_controls()

    def set_nominal(self, enabled, unified=False, t11=False, mbdl4=False, e4=False):
        self.e4 = e4
        self.e4_allowed.clear()
        self.power_profile = False
        if mbdl4:
            from .parameters import E4_BUILD, config_for
            c = config_for(dict(build_id=E4_BUILD) if e4 else {})["values"]
            self.power_profile = e4 and c["trip_ready"]
        self.mbdl4 = mbdl4
        self.t11 = t11
        was_unified, self.unified = self.unified, unified
        was_nominal, self.nominal = self.nominal, enabled
        self.apply.setText("应用名义参数" if enabled else "应用参数")
        if enabled or was_nominal:
            for index, (use, bias, gain) in enumerate(self.columns):
                phase = enabled and index < 3
                use.setChecked(phase or self.power_profile and index == 4)
                bias.setPlaceholderText("count")
                bias.setText(("10851.358", "10846.756", "10862.156")[index] if phase else "")
                if not (phase and was_unified and unified):
                    gain.setText("0.00346790660511364" if phase else "")
                if t11 and index >= 3:
                    gain.setText("0.00346790660511364" if index == 3 else "0.0030517578125")
                    bias.setPlaceholderText("待填实测零偏")
                gain.setReadOnly(mbdl4)
                if mbdl4:
                    scale = c["phase_sign"][index] * c["i_gain"] if phase else c["dc_gain" if index == 3 else "u_gain"]
                    gain.setText(str(scale))
                gain.setCursorPosition(0)

    def confirm_for(self, source, title, text):
        return self.confirm_e4(source, text) if self.e4 else self.confirmation(title, text)

    def confirmation(self, title, text):
        return QMessageBox.question(self, title, text, QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                    QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes

    def preview(self):
        count, invalid = 0, []
        for index, (use, bias, gain) in enumerate(self.columns):
            bias.setEnabled(use.isChecked() and self.operation is None)
            gain.setEnabled(use.isChecked() and self.operation is None and (not self.nominal or self.unified))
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
        message = ("请检查 " + "、".join(invalid) if invalid else
                   f"{count} 路已填写 · 悬停可查看换算值" if count else "填写需要启用的通道。")
        if self.e4 and not self.columns[4][0].isChecked():
            message += " · CH5 只记录原码，母线未标定"
        elif self.unified:
            message += " · 增益为本地草稿，生效极性未回读"
        self.preview_text.setText(message)

    def update_controls(self):
        available = self.sample is not None and monotonic() - self.received < .75
        pending = self.operation is not None
        busy = self.sample is not None and bool(self.sample["adc_quality"] & CAL_BUSY)
        zero_pending = pending and self.operation.verb == "an706-zero"
        abort_waiting = pending and self.operation.verb == "an706-abort" and self.operation.timed_out
        for widget in (self.apply, self.zero, self.qep, self.clear):
            widget.setEnabled(available and not pending and not busy)
        self.apply.setEnabled(available and not pending and not busy and not self.bias_sync_required)
        self.sync_bias.setVisible(self.bias_sync_required)
        self.sync_bias.setEnabled(available and not pending and not busy)
        self.abort.setEnabled(zero_pending or abort_waiting or busy and not pending)
        self.qep.setEnabled(self.writable and self.qep.isEnabled() and (not self.nominal or self.unified)
                            and not self.sample.get("qep_buffer_requested"))
        self.qep.setToolTip("控制输出与反馈输入共用缓冲，需独立确认隔离和现场条件。")
        for index, (use, _, _) in enumerate(self.columns):
            use.setEnabled(not pending and (not self.nominal or (self.t11 and index >= 3)))
        if self.e4:
            self.columns[4][0].setEnabled(not self.power_profile and not pending)
            for item in (self.apply, self.zero, self.clear, self.qep):
                item.setEnabled(item.isEnabled() and item in self.e4_allowed)
        self.preview()

    def next_version(self):
        versions = {lane["active_version"] for lane in self.sample["adc_lanes"]}
        versions.update(lane["sample_version"] for lane in self.sample["adc_lanes"])
        previous = self.issued_version if self.issued_version is not None else max(versions)
        next_version = (previous + 1) & MASK32 or 1
        while next_version in versions:
            next_version = (next_version + 1) & MASK32 or 1
        self.issued_version = next_version
        return next_version

    def new_operation(self, verb, status, version=0, mask=0, biases=(), phase_before=()):
        op = Operation(verb, next(self.tickets), monotonic() + 3.0, version, mask, biases, phase_before)
        self.operation = op
        self.summary.setText(status)
        set_alert(self.summary, False)
        self.progress.setVisible(verb == "an706-zero")
        self.progress.setValue(0)
        self.update_controls()
        return op.ticket

    def begin(self, verb, status, *args, version=0, mask=0, biases=(), phase_before=()):
        if self.sample is None or monotonic() - self.received >= .75:
            self.finish("反馈已过期，请等待新的读数。", True)
            return
        ticket = self.new_operation(verb, status, version, mask, biases, phase_before)
        self.send("an706-operation", ticket, verb, *args)

    def configure(self):
        if self.bias_sync_required:
            return
        pairs, mask = [], 0
        try:
            for index, (use, bias, gain) in enumerate(self.columns):
                if use.isChecked():
                    b, g = fixed_value(bias.text(), 16), fixed_value(gain.text(), 24)
                    if not g or index == 4 and g < 0:
                        raise ValueError(LANES[index])
                    mask |= 1 << index
                    if self.unified and index < 3 and not self.mbdl4 and abs(g) != 58182:
                        raise ValueError(LANES[index])
                    pairs.extend((b, g))
                else:
                    pairs.extend((0, 0))
        except (InvalidOperation, ValueError):
            self.finish("参数无效。请检查零偏、增益范围及极性。", True)
            return
        if not mask:
            self.finish("请至少启用一个通道。", True)
            return
        title, question = ("确认名义参数", "确认动力和直流母线已物理隔离、J16 空置、三相实际为零电流？名义增益和极性待实测。") if self.nominal else (
            "确认实测参数", "确认启用通道的零偏、增益和极性来自独立实测？")
        if self.unified:
            gains = " / ".join(f"{phase} {gain:+d}" for phase, gain in zip(("Ia", "Ib", "Ic"), pairs[1:6:2]))
            question = (f"生效增益及极性未回读。将应用本地草稿的有符号 Q24 增益。\n{gains}\n\n"
                        "确认上述极性符合已确认方向，动力和直流母线已隔离，"
                        "J16 控制输出已断开且三相实际零流？")
        if self.t11 and not self.e4:
            question += f"\n母线草稿 (零偏 Q16, 增益 Q24)  Idc {pairs[6:8]}  Vdc {pairs[8:10]}。"
            question += "CH5 用于实际控制，CH4 仅观测。" if self.mbdl4 else "仅内部预演。"
        if self.e4:
            if mask not in ((23, 31) if self.power_profile else (7, 15, 23, 31)):
                self.finish("请启用 CH1–3。功率配置还须启用已标定的 CH5。", True)
                return
            dc = f"CH4 仅观测，零偏 {pairs[6]} Q16。" if mask & 8 else ""
            bus = (f"CH5 零偏 {pairs[8]} Q16，增益 {pairs[9]} Q24，已核对标定依据？"
                   if mask & 16 else "CH5 仅原码，母线未标定。")
            question = (f"三相名义增益 Q24 · {gains}\n{dc}{bus}\n"
                        "确认极性、动力与母线隔离、三相实际零流及输出禁止？应用后须重校。")
        if self.confirm_for(self.apply, title, question) and self.sample:
            version = self.next_version()
            source = "nominal" if self.nominal else "measured"
            self.begin("an706-config", "正在应用参数…", version, mask, source, *pairs,
                       version=version, mask=mask, biases=tuple(pairs[::2]))

    def start_zero(self):
        if self.sample is None or self.sample["active_enable"] & 7 != 7:
            self.finish("请先应用三相增益并启用三相。", True)
            return
        question = ("确认动力及母线已物理隔离、驱动禁止，且三相实际为零电流？" if self.e4 else
                    "确认外部驱动和动力已物理隔离，且三相实际为零电流？")
        if self.confirm_for(self.zero, "确认无功率零流", question) and self.sample:
            version = self.next_version()
            self.begin("an706-zero", "正在零偏标定…", version, "isolated", "zero-current", version=version,
                       phase_before=self.phase_settings(self.sample))

    def cancel(self):
        if self.abort.isEnabled():
            op = self.operation
            ticket = self.new_operation("an706-abort", "正在发送取消请求…", op.version if op else 0,
                                        phase_before=op.phase_before if op else ())
            self.send("an706-operation", ticket, "an706-abort")

    def clear_calibration(self):
        if self.confirm_for(self.clear, "清除标定", "确认停用全部五路换算？"):
            self.begin("an706-clear", "正在清除标定…")

    def enable_qep(self):
        prompt = ("确认已停机，驱动禁止，现场允许开启接口缓冲？" if self.mbdl4
                  else "确认动力已物理隔离，J16 控制输出已断开？")
        if self.confirm_for(self.qep, "开启编码器反馈", prompt):
            self.begin("qep-feedback", "正在开启编码器反馈…", "enable")

    def start_stop(self):
        op = self.operation
        calibration = op if op and op.verb in {"an706-zero", "an706-abort", "stop"} else None
        if not calibration and self.sample and self.sample["adc_quality"] & CAL_BUSY:
            self.bias_sync_required = True
        return self.new_operation("stop", "正在发送 STOP…", calibration.version if calibration else 0,
                                  phase_before=calibration.phase_before if calibration else ())

    def update_status(self, status):
        op = self.operation
        if op and op.verb == "stop" and op.acknowledged:
            op.stopped_status = (not status["armed"] and not status["stop_pending"]
                                 and not (status.get("drive_status", 0) & 31))

    def receipt(self, ticket, verb, response):
        op = self.operation
        if op is None or (op.ticket, op.verb) != (ticket, verb) or op.acknowledged:
            return
        error = response.get("error")
        if error:
            messages = {
                "AN706_CONFIG_DENIED": "参数未提交。请检查通道参数并确认设备已停止。",
                "AN706_CALIBRATION_DENIED": "标定未开始。请检查停机状态和三相测量配置。",
                "QEP_FEEDBACK_DENIED": "编码器反馈未开启。请等待停机完成后重试。",
                "STOP_DENIED": "控制器未接受 STOP，请重试。",
            }
            if verb == "an706-abort":
                op.timed_out = True
                self.summary.setText("取消请求未获接受。标定结果未确认，可重试取消或按 STOP。")
                set_alert(self.summary, True)
                self.update_controls()
                return
            self.finish(messages.get(error, "控制器拒绝了本次操作，请检查停机状态和反馈。"), True)
            return
        if verb == "an706-config" and self.nominal and (
                response.get("gain_source") != "nominal" or response.get("version") != op.version or
                response.get("submitted") is not True):
            self.finish("名义来源或版本回执不匹配，无法确认生效。", True)
            return
        receipt_tick = response.get("receipt_tick")
        if type(receipt_tick) is not int or not 0 <= receipt_tick <= MASK64:
            return
        op.receipt_tick = receipt_tick
        if not op.timed_out:
            self.summary.setText({
                "stop": "STOP 已接受 · 正在确认停机",
                "an706-config": "参数请求已接受 · 正在确认生效",
                "an706-zero": "标定请求已接受 · 等待有效样本",
                "an706-abort": "取消请求已接受 · 正在确认标定停止",
                "an706-clear": "清除请求已接受 · 正在确认",
                "qep-feedback": "反馈请求已接受 · 正在确认",
            }[verb])

    @staticmethod
    def phase_settings(sample):
        phases = tuple((lane["active_version"], lane["bias_q16"]) for lane in sample["adc_lanes"][:3])
        return sample["active_enable"] & 7, phases

    def copy_biases(self, sample, count):
        for index, (_, edit, _) in enumerate(self.columns[:count]):
            if sample["active_enable"] & (1 << index):
                edit.setText(format(Decimal(sample["adc_lanes"][index]["bias_q16"]) / 65536, "f"))

    def sync_phase_biases(self):
        if self.sync_bias.isEnabled() and monotonic() - self.received < .75:
            self.copy_biases(self.sample, 3)
            self.bias_sync_required = False
            self.finish("已同步生效三相零偏 · 增益草稿已保留")

    def show_active_biases(self, sample):
        enabled = sample["active_enable"]
        biases = tuple(format(Decimal(lane["bias_q16"]) / 65536, "f") for lane in sample["adc_lanes"])
        names = ("A", "B", "C", "Idc", "Vdc")
        self.active.setText("生效零偏 (count)\n" + "　".join(
            f"{name} {bias if enabled & (1 << index) else '—'}"
            for index, (name, bias) in enumerate(zip(names, biases))))
        if self.load_biases:
            self.load_biases = False
            self.copy_biases(sample, 3 if self.t11 else len(self.columns))
            if self.summary.text() == "等待反馈":
                self.summary.setText("已读取生效配置 · 增益为本地草稿")

    def invalidate_sample(self):
        self.sample = None
        self.active.setText("生效零偏 · 反馈不可用")
        self.feedback.setText("编码器反馈状态未知")
        self.update_controls()

    def update_sample(self, sample):
        self.received = monotonic()
        self.sample = sample
        self.show_active_biases(sample)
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
        # P2504 may still expose the preceding slot when GEM3 sends the reply.
        # Two P0 slots after its IRQ watermark are beyond the request boundary.
        if op is None or not op.acknowledged or not 10000 <= (sample["tick"] - op.receipt_tick) & MASK64 < 2**63:
            return
        quality = sample["adc_quality"]
        active = sample["adc_lanes"]
        phases_committed = (op.version != 0 and sample["active_enable"] & 7 == 7 and
                            quality & CAL_DONE and not quality & CAL_BUSY and
                            all(lane["active_version"] == op.version for lane in active[:3]))
        if op.verb == "an706-config":
            if quality & (1 << 13):
                self.finish("参数未生效，控制器拒绝了配置。", True)
            elif (sample["active_enable"] == op.mask and
                  (not self.nominal or sample.get("gain_source") == "nominal") and
                  all(lane["active_version"] == op.version and lane["bias_q16"] == bias
                      and (not self.e4 or lane["sample_version"] == op.version)
                      for i, (lane, bias) in enumerate(zip(active, op.biases))
                      if not self.e4 or op.mask & (1 << i))):
                self.finish("名义参数已生效 · 增益与极性待实测" if self.nominal else
                            "测量参数已生效 · 增益来源由操作者确认")
        elif op.verb == "an706-zero":
            self.progress.setValue(sample["cal_samples"])
            if quality & CAL_DENIED:
                self.finish("标定未开始：控制器拒绝了本次请求。", True)
            elif quality & CAL_BUSY:
                return
            elif quality & CAL_TIMEOUT:
                self.finish("标定超时：有效零流样本不足，请检查采集和接线。", True)
            elif quality & CAL_FAILED:
                self.finish("标定失败：采样中断。", True)
            elif self.e4 and sample.get("e4", {}).get("first_reason"):
                self.finish("校准中止 · 请 STOP 并核对首因", True)
            elif phases_committed and sample["cal_samples"] == 1024:
                if self.e4:
                    e = sample["e4"]
                    if not (e["flags"] & 2 and e["cal_version"] == op.version
                            and sample.get("current_valid") and sample.get("valid_mask", 0) & 39 == 39
                            and all(lane["sample_version"] == op.version for lane in active[:3])):
                        return
                self.copy_biases(sample, 3)
                self.bias_sync_required = False
                self.finish("三相零偏标定完成 · 已核对活动结果")
        elif op.verb == "an706-abort" and not quality & CAL_BUSY:
            # ABORT can clear the sample counter after an already committed result.
            if phases_committed:
                self.copy_biases(sample, 3)
                self.bias_sync_required = False
                self.finish("标定已先完成，保留生效零偏。")
            elif op.phase_before == self.phase_settings(sample):
                self.finish("已确认当前标定停止")
            else:
                self.bias_sync_required = True
                self.finish("标定已停止，结果未知。应用参数前请同步生效零偏。", True)
        elif op.verb == "an706-clear" and sample["active_enable"] == 0:
            self.finish("标定已清除，五路换算已停用")
        elif op.verb == "qep-feedback":
            if self.e4:
                if (sample.get("qep_buffer_requested") and sample.get("measurement_fault") in (8, 13, 14, 15)):
                    self.finish("共享缓冲已开 · 请核对 ERRI / ERRU 和 QEP")
                elif sample.get("e4", {}).get("first_reason"):
                    self.finish("启动反馈异常 · 请 STOP 并核对首因", True)
            elif sample.get("qep_feedback_qualified"):
                self.finish("编码器反馈已开启 · 请检查位移和方向")
        elif op.verb == "stop" and op.stopped_status and sample.get("qep_buffer_requested") is False and not quality & CAL_BUSY:
            if phases_committed:
                self.copy_biases(sample, 3)
                self.bias_sync_required = False
            elif op.phase_before and op.phase_before != self.phase_settings(sample):
                self.bias_sync_required = True
            suffix = " · 请同步生效零偏" if self.bias_sync_required else ""
            self.finish("控制器已停止 · 反馈请求已撤销 · 物理状态待测" + suffix)

    def tick(self):
        op = self.operation
        if op and not op.timed_out and monotonic() >= op.deadline:
            if op.verb in {"an706-zero", "an706-abort", "stop"}:
                op.timed_out = True
                self.summary.setText("等待结果超时，执行状态未知。" +
                                     ("可重试 STOP。" if op.verb == "stop" else "可取消标定或按 STOP。"))
                set_alert(self.summary, True)
            else:
                self.finish("等待结果超时，无法确认生效。请检查连接或按 STOP。", True)
        if self.sample is None or monotonic() - self.received >= .75:
            self.active.setText("生效零偏 · 反馈不可用")
        self.update_controls()

    def finish(self, message, failed=False):
        self.operation = None
        self.progress.hide()
        self.summary.setText(message)
        set_alert(self.summary, failed)
        self.update_controls()

    def reset(self, message):
        self.sample = None
        self.load_biases = True
        self.bias_sync_required = False
        self.finish(message)
        self.active.setText("生效零偏 · 等待反馈")
        self.feedback.setText("编码器反馈状态未知")
