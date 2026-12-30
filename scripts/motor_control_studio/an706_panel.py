"""Operator workflow for AN706. Confirmation uses the existing live sample stream."""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN
from itertools import count
from time import monotonic

from PySide6.QtWidgets import QCheckBox, QGridLayout, QGroupBox, QHBoxLayout, QLineEdit, QMessageBox, QProgressBar, QStackedWidget

from .ch5_form import BusForm
from .ch5 import CH5_MODE, valid_zero_load
from .telemetry import adc_value, bus_valid
from .e42_stop import observe_stop
from .e42_recording import BusCheck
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


def ch5_ps_missing(sample):
    # An unmatched ADC snapshot carries zero placeholders for both QEP fields.
    return bool(sample.get("active_enable", 0) & 16 and not sample.get("groups", 1) & 1)


@dataclass(frozen=True)
class AppliedConfig:
    """One acknowledged E4 configuration, bound to the qualified QEP interval."""
    mask: int
    version: int
    biases: tuple
    epoch: int
    cal_version: int = 0
    bus_version: int = 0
    evidence: dict | None = None
    boots: tuple = ()

    def matches(self, sample, *, retaining=False):
        e = sample.get("e4", {})
        lanes = sample.get("adc_lanes", ())
        flags = e.get("flags", 0)
        quality = sample.get("adc_quality", CAL_BUSY)
        qep_matches = sample.get("qep_feedback_qualified") and self.epoch == sample.get("qep_feedback_epoch")
        if self.boots and (sample.get("boot"), sample.get("net_boot")) != self.boots:
            return False
        if (not self.version or self.mask not in (7, 15, 23, 31) or len(lanes) != 5
                or sample.get("active_enable") != self.mask or sample.get("gain_source") != "nominal"
                or not sample.get("raw_valid") or quality & (CAL_BUSY | CAL_DENIED | CAL_FAILED | CAL_TIMEOUT | (1 << 13))
                or sample.get("qep_buffer_requested") is not True or self.epoch is None
                or not (qep_matches or retaining and ch5_ps_missing(sample))
                or sample.get("measurement_fault") != 8 or e.get("state") not in (1, 3, 4, 5, 6, 7, 8, 9, 10) or not flags & 1
                or flags & 256 or e.get("first_reason") or bool(flags & 2) != bool(self.cal_version) or e.get("cal_version") != self.cal_version):
            return False
        if e.get("bus_pending") or self.bus_version != e.get("bus_version", 0):
            return False
        for i, lane in enumerate(lanes):
            if self.mask & (1 << i) or i == 4 and self.bus_version:
                version = self.cal_version if self.cal_version and i < 3 else self.bus_version if i == 4 else self.version
                if (lane.get("active_version") != version or lane.get("sample_version") != version
                        or lane.get("bias_q16") != self.biases[i]):
                    return False
        # A verified CH5 slot can temporarily have no voltage. Never carry a
        # successful conversion over a new raw code, including after recovery.
        if self.bus_version and self.boots and not bus_value_matches(self, sample):
            return False
        return not self.cal_version or bool(
            sample.get("cal_samples") == 1024 and quality & CAL_DONE
            and not quality & (CAL_DENIED | CAL_FAILED | CAL_TIMEOUT)
            and sample.get("current_valid") and sample.get("valid_mask", 0) & 39 == 39)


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
    config: AppliedConfig | None = None
    stopped_status: bool = False
    timed_out: bool = False
    receipt_frame: int | None = None
    check: BusCheck | None = None
    calibrate: bool = False

    @property
    def acknowledged(self):
        return self.receipt_tick is not None


def bus_value_matches(cfg, sample):
    """Accept an explicitly invalid frame, never a missing or contradictory value."""
    raw = adc_value(sample, "adc_ch5_raw")
    e = sample.get("e4", {})
    # Live flags may already describe the next IRQ. Only compare the matched PS frame.
    paired = e.get("sample_bus_valid")
    actual_gain = e.get("bus_gain_q24")
    expected_gain = (cfg.evidence or {}).get("gain_q24") if cfg.mask & 16 else 0
    mask = sample.get("valid_mask")
    if (raw is None or type(mask) is not int or "vdc_v" not in sample
            or type(actual_gain) is not int or actual_gain != expected_gain
            or (type(paired) is bool and bool(mask & 16) != paired)):
        return False
    if not mask & 16:
        return sample["vdc_v"] is None and sample.get("foc_vdc_valid") is False
    if not cfg.mask & 16 or not bus_valid(sample):
        return False
    expected = (raw * 65536 - cfg.biases[4]) * actual_gain / 2**40
    # Allow one Q24 LSB plus the controller's float/JSON representation.
    tolerance = 2**-24 + abs(expected) * 2**-22
    if sample.get("foc_vdc_valid") is True:
        foc = sample.get("foc_vdc_v")
        if type(foc) not in (float, int) or not abs(foc - expected) <= tolerance:
            return False
    return expected >= 0 and abs(sample["vdc_v"] - expected) <= tolerance


class An706Panel(QGroupBox):
    def __init__(self, send):
        super().__init__("采样参数草稿")
        self.writable = False
        self.send = send
        self.t11 = False
        self.mbdl4 = self.e4 = False
        self.e4_allowed = set()
        self.nominal = False
        self.unified = False
        self.operation = None
        self.applied = self.stop_check = None
        self.tickets = count(1)
        self.issued_version = None
        self.load_biases = True
        self.bias_sync_required = False
        self.sample = None
        self.received = 0.0
        self.columns = []
        self.gain_views = []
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
            view = QStackedWidget()
            view.setMaximumWidth(225)
            view.addWidget(gain)
            view.addWidget(label("", "diagValue"))
            self.gain_views.append(view)
            grid.addWidget(view, row, 3)
            self.columns.append((use, bias, gain))
        grid.setColumnStretch(3, 2)
        grid.setColumnStretch(2, 1)
        self.preview_text = label("填写需要启用的通道。增益使用实测值。")
        grid.addWidget(self.preview_text, 6, 0, 1, 4)
        self.apply = button("应用参数", self.configure, "primary")
        self.zero = button("三相零偏校准", self.start_zero)
        self.abort = button("取消标定", self.cancel)
        self.qep = button("开启编码器反馈", self.enable_qep)
        self.clear = button("清除标定", self.clear_calibration)
        actions = QHBoxLayout()
        actions.addWidget(self.apply)
        actions.addWidget(self.zero)
        grid.addLayout(actions, 7, 0, 1, 4)
        grid.addWidget(self.abort, 8, 0, 1, 2)
        grid.addWidget(self.clear, 8, 2, 1, 2)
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
        self.bus = BusForm(self)
        for use, bias, gain in self.columns[:4]:
            use.toggled.connect(self.bus.invalidate)
            bias.textChanged.connect(self.bus.invalidate)
            gain.textChanged.connect(self.bus.invalidate)
        self.bus.hide()
        self.update_controls()

    def set_nominal(self, enabled, unified=False, t11=False, mbdl4=False, e4=False):
        self.e4 = e4
        self.e4_allowed.clear()
        self.bus.setVisible(e4)
        self.bus.reset()
        if mbdl4:
            from .parameters import E4_BUILD, config_for
            c = config_for(dict(build_id=E4_BUILD) if e4 else {})["values"]
        self.mbdl4 = mbdl4
        self.t11 = t11
        was_unified, self.unified = self.unified, unified
        was_nominal, self.nominal = self.nominal, enabled
        self.apply.setText("应用增益并校准零偏" if e4 else "应用采样参数" if enabled else "应用参数")
        self.zero.setVisible(not e4)
        if enabled or was_nominal:
            for index, (use, bias, gain) in enumerate(self.columns):
                phase = enabled and index < 3
                use.setChecked(phase)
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
                view = self.gain_views[index]
                if mbdl4:
                    unit = "mV" if index == 4 else "mA"
                    view.widget(1).setText(f"{scale*1000:.6f} {unit}/count")
                    view.widget(1).setToolTip(f"{gain.text()} {'V' if index == 4 else 'A'}/count · 本地名义值"
                                             f" · Q24 {fixed_value(gain.text(), 24)}")
                view.setCurrentIndex(int(bool(mbdl4)))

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
        if self.e4:
            message += " · CH5 单独标定"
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
            self.columns[4][0].setEnabled(False)
            self.columns[3][0].setEnabled(not pending)
            self.bus.refresh_permissions(available and not pending)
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
        if self.e4:
            interrupted = self.interrupt_bus("STOP 抢占" if verb == "stop" else "操作被替换")
            if verb != "an706-bus" and not interrupted:
                self.bus.unconfirm("本轮待核")
            if verb == "an706-config":
                op.config = AppliedConfig(mask, version, biases, self.sample.get("qep_feedback_epoch"))
            elif verb == "an706-zero":
                op.config = self.applied
                op.calibrate = bool(self.operation and self.operation.calibrate)
            elif verb == "an706-bus":
                old = self.applied
                op.config = AppliedConfig(mask, old.version, biases, old.epoch, old.cal_version,
                                          version, self.bus.draft if mask & 16 else None,
                                          (self.sample["boot"], self.sample["net_boot"]))
            self.applied = None
        self.operation = op
        if verb == "an706-bus":
            # Keep the calculation visible, but consume this approval before dispatch.
            self.bus.withdraw()
            self.bus.reviewed.setChecked(False)
            self.bus.result.setText("待回执及本轮新采样 · 暂未确认生效")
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
            if mask not in (7, 15):
                self.finish("请启用 CH1–3，CH5 在三相校准后单独应用。", True)
                return
            dc = f"CH4 仅观测，零偏 {pairs[6]} Q16。" if mask & 8 else ""
            question = (f"三相名义增益 Q24 · {gains}\n{dc}CH5 单独标定。\n"
                        "确认极性正确、动力与母线已隔离、输出禁止且三相实际零流？\n"
                        "增益生效后自动采集 1024 点校准零偏。")
        if self.confirm_for(self.apply, title, question) and self.sample:
            version = self.next_version()
            source = "nominal" if self.nominal else "measured"
            self.begin("an706-config", "正在应用参数…", version, mask, source, *pairs,
                       version=version, mask=mask, biases=tuple(pairs[::2]))

    def submit_bus(self, enable):
        old, draft = self.applied, self.bus.draft
        source = self.bus.apply if enable else self.bus.revoke
        if not (source.isEnabled() and old and old.cal_version and old.matches(self.sample or {})):
            return
        if not self.bus.recheck(enable):
            return
        bias, gain = (draft["bias_q16"], draft["gain_q24"]) if enable else (0, 0)
        mask = (old.mask & 15) | (16 if enable else 0)
        question = (f"确认仍为同一套实物、测量链和量程？\n{draft['source']} · {draft['measurement']}\n"
                    f"增益 {float(draft['g']):.10g} V/count · 零偏 {float(draft['b']):.7g} count"
                    if enable else "撤销本轮母线换算？")
        if not self.confirm_for(source, "CH5", f"{question}\n仅改 CH5 · Q16 {bias} · Q24 {gain} · 掩码 {mask}"):
            return
        if not self.bus.recheck(enable) or self.applied != old:
            return
        version = self.next_version()
        self.begin("an706-bus", "CH5 已请求 · 等待新采样", version, mask, bias, gain,
                   version=version, mask=mask, biases=(*old.biases[:4], bias))

    @property
    def bus_check(self):
        return self.operation.check if self.operation else None

    def bind_bus(self, args):
        w, op = self.bus.studio, self.operation
        cap = w.experiments.pc
        boots = w.identity.get("boot"), w.identity.get("net_boot")
        if op.config.boots != boots or cap and (
                not w.trend_file or not cap.evidence or cap.duration is not None or getattr(w.trend_file, "error", None)
                or cap.evidence.boots != dict(boot=boots[0], net_boot=boots[1])):
            self.finish("CH5 记录或会话已变化 · 未提交", True)
            return False
        op.check = BusCheck(cap, op, args)
        w.refresh_trend_stop()
        return True

    def interrupt_bus(self, reason):
        if self.operation and self.operation.verb == "an706-bus":
            self.finish(f"已中断 · 结果未确认 · {reason}", True, outcome="interrupted")
            return True
        return False

    def invalidate_config(self):
        if self.e4 and not self.interrupt_bus("反馈或配置失效") and (self.applied or self.bus.draft):
            self.bus.unconfirm("本轮待核")
        self.applied = None
        if self.operation:
            self.operation.config = None

    def verified_for(self, sample):
        """Evaluate the same frame for the recorder (before CSV) and the UI."""
        op = self.operation
        if not op:
            return self.applied if self.applied and self.applied.matches(sample) else None
        cfg = op.config
        if (not cfg or op.timed_out or not op.acknowledged
                or not 10000 <= (sample["tick"] - op.receipt_tick) & MASK64 < 2**63):
            return None
        if op.verb == "an706-bus":
            frame, state = sample.get("r5_frame"), sample.get("e4", {})
            if (op.receipt_frame is None or type(frame) is not int or not 0 <= frame <= MASK32
                    or not 0 < (frame - op.receipt_frame) & MASK32 < 2**31
                    or not valid_zero_load(sample) or state.get("state") != 1 or state.get("bus_pending") != 0
                    or (op.mask & 16 and state.get("sample_bus_valid") is not bool(state.get("flags", 0) & 8))
                    or state.get("flags", 0) & CH5_MODE or not state.get("flags", 0) & 8192
                    or state.get("target") != 0 or state.get("drive_status", 255) & 95):
                return None
        if op.verb == "an706-zero":
            biases = tuple(lane.get("bias_q16") for lane in sample["adc_lanes"][:3]) + cfg.biases[3:]
            cfg = AppliedConfig(cfg.mask, cfg.version, biases, cfg.epoch, op.version)
        return cfg if cfg.matches(sample) else None

    def can_zero(self, sample):
        return bool(self.applied and not self.applied.cal_version and self.applied.matches(sample))

    def start_zero(self):
        if self.e4:
            if not self.operation or not self.operation.calibrate or not self.can_zero(self.sample or {}):
                return
        else:
            if self.sample is None or self.sample["active_enable"] & 7 != 7:
                self.finish("请先应用三相增益并启用三相。", True)
                return
            if not self.confirmation("确认无功率零流", "确认外部驱动和动力已物理隔离，且三相实际为零电流？") or not self.sample:
                return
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
        if self.e4:
            if self.stop_check and self.stop_check.result == "passed":
                prompt += ("\n仅在 24 V 连续时保持连接重开，重新核灯。"
                           "\n若仅驱动板已重新上电，先取消并断开重连。")
            prompt += ("\n连续双高后核灯，无需 F_Reset。"
                       "\n仅首次稳定码 13 且已排除原因时可人工复位一次。供电存疑或同次复发请 STOP。")
        if self.confirm_for(self.qep, "开启编码器反馈", prompt):
            self.begin("qep-feedback", "正在开启编码器反馈…", "enable")

    def start_stop(self):
        op = self.operation
        calibration = op if op and op.verb in {"an706-zero", "an706-abort", "stop"} else None
        if not calibration and self.sample and self.sample["adc_quality"] & CAL_BUSY:
            self.bias_sync_required = True
        return self.new_operation("stop", "正在发送 STOP…", calibration.version if calibration else 0,
                                  phase_before=calibration.phase_before if calibration else ())

    def observe_stop(self, identity, topic, data):
        self.stop_check = observe_stop(self.stop_check, identity, topic, data)
        check, op = self.stop_check, self.operation
        if not check or not op or op.verb != "stop" or not op.acknowledged:
            return
        if check.result in ("conflict", "unknown"):
            self.summary.setText(f"STOP 核对{check.text} · 请独立核对断能并留证")
            set_alert(self.summary, True)
            op.timed_out = True
        elif check.result == "passed":
            op.stopped_status = True
            # The first eligible sample can precede the fresh status.
            if topic == "status" and self.sample:
                self.finish_stop(op, self.sample)

    def update_status(self, status):
        if self.e4:
            return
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
            self.finish(messages.get(error, "控制器拒绝了本次操作，请检查停机状态和反馈。"), True, outcome="rejected")
            return
        if verb == "an706-bus":
            op.receipt_frame = response.get("r5_frame")
            if (not op.config or (response.get("boot"), response.get("net_boot")) != op.config.boots
                    or type(op.receipt_frame) is not int or not 0 <= op.receipt_frame <= MASK32
                    or response.get("version") != op.version or response.get("mask") != op.mask
                    or response.get("submitted") is not True):
                self.finish("CH5 回执不符 · 请核查", True)
                return
        if verb == "an706-config" and self.nominal and (
                response.get("gain_source") != "nominal" or response.get("version") != op.version or
                response.get("submitted") is not True):
            self.finish("名义来源或版本回执不匹配，无法确认生效。", True)
            return
        if self.e4 and verb == "an706-zero" and (
                response.get("submitted") is not True or response.get("version") != op.version):
            self.finish("校准版本回执不匹配，请重新应用参数。", True)
            return
        receipt_tick = response.get("receipt_tick")
        if type(receipt_tick) is not int or not 0 <= receipt_tick <= MASK64:
            return
        op.receipt_tick = receipt_tick
        if op.check:
            op.check.accepted(response)
        if not op.timed_out:
            self.summary.setText({
                "stop": "STOP 已接受 · 正在确认停机",
                "an706-bus": "CH5 已受理 · 核对版本、B16、G24 和三相偏置",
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
        title = "生效零偏"
        if self.e4:
            title = f"本轮配置 #{self.applied.version} · 零偏" if self.applied else "PL 回读零偏 · 本轮待确认"
        self.active.setText(title + " (count)\n" + "　".join(
            f"{name} {bias if enabled & (1 << index) else '—'}"
            for index, (name, bias) in enumerate(zip(names, biases))))
        if self.load_biases:
            self.load_biases = False
            self.copy_biases(sample, 3 if self.t11 else len(self.columns))
            if self.summary.text() == "等待反馈":
                self.summary.setText("PL 保留值仅供核对 · 本轮须重新应用" if self.e4 else "已读取生效配置 · 增益为本地草稿")

    def invalidate_sample(self, *, keep_config=False):
        if not keep_config:
            self.invalidate_config()
        self.sample = None
        self.active.setText("生效零偏 · 反馈不可用")
        self.feedback.setText("编码器反馈状态未知")
        self.update_controls()

    def update_sample(self, sample):
        self.received = monotonic()
        self.sample = sample
        if self.applied and not self.applied.matches(sample, retaining=True):
            self.invalidate_config()
            self.summary.setText("本轮配置回读失效 · 请核实后重新应用")
        if self.applied and self.applied.mask & 16:
            previous = self.bus.voltage_state
            text = self.bus.update_voltage(self.applied.bus_version, bus_valid(sample))
            if previous != self.bus.voltage_state:
                self.summary.setText(text)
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
        # The P2509 snapshot may still expose the preceding slot when GEM3 sends the reply.
        # Two P0 slots after its IRQ watermark are beyond the request boundary.
        if op is None or not op.acknowledged or not 10000 <= (sample["tick"] - op.receipt_tick) & MASK64 < 2**63:
            return
        quality = sample["adc_quality"]
        active = sample["adc_lanes"]
        phases_committed = (op.version != 0 and sample["active_enable"] & 7 == 7 and
                            quality & CAL_DONE and not quality & CAL_BUSY and
                            all(lane["active_version"] == op.version for lane in active[:3]))
        if op.verb == "an706-bus":
            self.applied = self.verified_for(sample)
            if quality & (1 << 13):
                self.finish("CH5 未生效 · 配置拒绝", True, outcome="rejected")
            elif self.applied:
                self.show_active_biases(sample)
                if op.mask & 16:
                    self.finish(self.bus.update_voltage(op.version, bus_valid(sample), initial=True))
                    self.bus.save_verified(self.applied.evidence)
                else:
                    self.finish(f"CH5 #{op.version} 已撤销 · 三相校准保持")
        elif op.verb == "an706-config":
            if quality & (1 << 13):
                self.finish("参数未生效，控制器拒绝了配置。", True)
                return
            if self.e4:
                # A reapplication can clear the previous calibration one poll
                # before status reports it. Wait for both views to agree.
                if op.calibrate and self.bus.studio.fresh_status().get("e4", {}).get("cal_version"):
                    return
                self.applied = self.verified_for(sample)
                if not self.applied:
                    return
                self.show_active_biases(sample)
                if op.calibrate:
                    self.start_zero()
                    return
            elif (sample["active_enable"] != op.mask or self.nominal and sample.get("gain_source") != "nominal"
                  or any(lane["active_version"] != op.version or lane["bias_q16"] != bias
                         for lane, bias in zip(active, op.biases))):
                return
            if self.e4:
                self.bus.unconfirm("未标定")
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
                    self.applied = self.verified_for(sample)
                    if not self.applied:
                        return
                    self.show_active_biases(sample)
                self.copy_biases(sample, 3)
                self.bias_sync_required = False
                if self.e4:
                    self.bus.unconfirm("未标定")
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
            if self.e4:
                self.bus.unconfirm("未标定")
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
            self.finish_stop(op, sample)

    def finish_stop(self, op, sample):
        if (op.version and sample["active_enable"] & 7 == 7 and sample["adc_quality"] & CAL_DONE
                and all(lane["active_version"] == op.version for lane in sample["adc_lanes"][:3])):
            self.copy_biases(sample, 3)
            self.bias_sync_required = False
        elif op.phase_before and op.phase_before != self.phase_settings(sample):
            self.bias_sync_required = True
        suffix = " · 请同步生效零偏" if self.bias_sync_required else ""
        self.finish("控制器已停止 · 反馈请求已撤销 · 物理状态待测" + suffix)

    def tick(self):
        op = self.operation
        if op and not op.timed_out and monotonic() >= op.deadline:
            if self.e4 and op.verb == "stop" and self.stop_check:
                self.stop_check.interrupt("等待新状态或采样超时")
            if op.verb in {"an706-zero", "an706-abort", "stop"}:
                op.timed_out = True
                self.summary.setText("等待结果超时，执行状态未知。" +
                                     ("可重试 STOP。" if op.verb == "stop" else "可取消标定或按 STOP。"))
                set_alert(self.summary, True)
            else:
                self.finish("等待结果超时，无法确认生效。请检查连接或按 STOP。", True, outcome="timeout")
        if self.sample is None or monotonic() - self.received >= .75:
            self.active.setText("生效零偏 · 反馈不可用")
        self.update_controls()

    def finish(self, message, failed=False, *, outcome="unconfirmed"):
        check = self.bus_check
        if check:
            check.finish(outcome if failed else "verified", message, self.sample)
        if self.operation and self.operation.verb == "an706-bus":
            if failed:
                self.bus.unconfirm(message)
            else:
                self.bus.result.setText(message)
        self.operation = None
        if check:
            self.bus.studio.refresh_trend_stop()
        self.progress.hide()
        self.summary.setText(message)
        set_alert(self.summary, failed)
        self.update_controls()

    def reset(self, message):
        self.bus.reset()
        self.stop_check = None
        self.invalidate_config()
        self.sample = None
        self.load_biases = True
        self.bias_sync_required = False
        self.finish(message)
        self.active.setText("生效零偏 · 等待反馈")
        self.feedback.setText("编码器反馈状态未知")
