"""Presentation and operator gates for the E4 R5F state machine.

Mode selection includes a matched confirmation. Power transitions, protection
and the communication timeout belong to R5F and PL.
"""
from time import monotonic

from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QVBoxLayout, QWidget

from scripts.motor_control_client import Action, Mode
from .an706_panel import CAL_BUSY, ch5_ps_missing
from .ch5 import CH5_MODE
from .diagnostic_values import DISPLAY_STATES, first_cause, exit_text, exit_warning
from .e4_setpoints import Setpoints
from .selection import MODES
from .panels import button, label
from .parameters import EXIT_WARNING_FIRMWARE, E4_BUILD, E4_PREVIOUS, config_for, power_ready, alignment_timing
from .style import set_alert
from .telemetry import first_peak_text, first_speed_um_s, first_sum_text, bus_valid


HEALTHY, CALIBRATED = 1, 2
RESET_LOW, RESET_SPENT, RESET_PL = 256, 512, 4096
LATCHED, LAMP, REOPEN = 1024, 8192, 16384
PRECHARGE_REMINDER = 1 << 16
STATES = ("STOP", "FEEDBACK", "CALIBRATION", "PRECHARGE", "ARMED", "RELAY_ON",
          "DRIVE_ENABLED", "ALIGNMENT", "READY", "RUN", "STOPPING", "FAULT")
STEPS = ("等待采用", "受控减速", "卸流", "确认 PWM 禁止", "撤驱动并核对输出", "释放继电器")
ACTIONS = {Action.PREPARE: "准备预充", Action.CONTACT: "确认实际触点已吸合", Action.END: "正常停止",
           Action.SERVO: "伺服使能", Action.HALT: "停止运动",
           Action.CAUSE_CLEARED: "驱动板复位（F_Reset）", Action.ACK_FAULT: "清除首次故障锁存"}
CHECKS = {
    Action.PREPARE: "进入正式预充等待？继电器、驱动和 PWM 仍关。",
    Action.ACK_FAULT: "已核对首故障记录并排除原因？此操作只清软件锁存。",
    Action.CAUSE_CLEARED: "故障原因已排除、动力已隔离？\n允许发送一次驱动板复位（F_Reset）脉冲？\n之后须复查双高反馈。",
    Action.CONTACT: "已独立确认触点实际吸合和母线正常？PL 回读和指示灯均不足以确认。",
    Action.SERVO: "允许输出 PWM？需要时先对齐，再以零给定或当前位置保持接管。",
    Action.REFERENCE: "确认编码器方向、连续性、机械零点、双向余量和独立限位已核实？",
}


def name(values, n):
    return values[n] if type(n) is int and 0 <= n < len(values) else "未知"


def first_speed_text(e):
    speed = first_speed_um_s(e)
    return "未知" if speed is None else f"{speed/1000:g}"


def first_fault(e):
    if not e.get("first_reason"):
        return "无首故障记录"
    limit = e.get("first_v_limit_um_s")
    protection = ("未知" if limit is None else
                  "本阶段未启用超速判停" if not limit
                  else f"±{limit/1000:g} mm/s")
    phase, signed = e.get("first_phase"), e.get("first_signed_q24")
    current = (f"{'ABC'[phase-1]} 相 {signed/2**24:+.4f} Apeak · "
               if phase in (1, 2, 3) and signed is not None and e.get("first_current_valid") else "")
    detail = exit_text(e)
    if detail:
        detail += "\n"
    return (f"{first_cause(e)}\n{detail}首故障 #{e['first_sample']} · "
            f"{current}单相电流峰值 / 阈值 {first_peak_text(e)} / {e['first_i_limit_q24']/2**24:g} Apeak\n"
            f"速度 / 阈值 {first_speed_text(e)} / {protection}\ni_sum {first_sum_text(e)} · 仅供观察")


def status_event(s):
    e = s["e4"]
    return (f"R5F #{s['r5_frame']} · {name(STATES, e['state'])} · 步骤 {e['step']} · "
            f"请求 {e['target']} / PL {s['drive_status'] & 7} · PWM_EN {s['drive_status'] >> 3 & 1} · "
            f"退出/PWM关/EN关/继电器关 采样号 {e['exit_sample']}/{e['pwm_off_sample']}/"
            f"{e['en_off_sample']}/{e['relay_off_sample']} · {first_fault(e)}")


def position_ready(s, sample):
    return (sample.get("host_ready") is True and sample.get("mode") == Mode.POSITION
            and sample.get("reference_permitted") is True and sample.get("groups", 0) & 1
            and s.get("dispatched_revision") and sample.get("command_revision") == s["dispatched_revision"])


def feedback_only(s, sample):
    """Both live views must show inhibited FEEDBACK, including the PL outputs."""
    def inhibited(row):
        bits = row.get("drive_status")
        return type(bits) is int and 0 <= bits < 256 and not bits & 0x5f

    return (s.get("armed") is False and s.get("stop_pending") is False
            and inhibited(s) and sample.get("qep_buffer_requested") is True
            and all(e.get("state") == 1 and e.get("target") == 0 and e.get("first_reason") == 0
                    and inhibited(e) and type(e.get("flags")) is int and not e["flags"] & LATCHED
                    for e in (s.get("e4", {}), sample.get("e4", {}))))


def reset_ticket(s, sample):
    """Only the same continuous low fault in both fresh reports can be confirmed."""
    status, feedback = s.get("e4", {}), sample.get("e4", {})
    fault, epoch = status.get("reset_fault"), status.get("reset_epoch")
    blocked = HEALTHY | CALIBRATED | RESET_LOW | RESET_SPENT | RESET_PL | REOPEN | LAMP
    if (type(fault) is int and fault == 13
            and type(epoch) is int and 0 < epoch < 2**32
            and feedback_only(s, sample) and status.get("healthy") == feedback.get("healthy") == 0
            and not (status["flags"] | feedback["flags"]) & blocked
            and not sample.get("adc_quality", CAL_BUSY) & CAL_BUSY
            and sample.get("measurement_fault") == feedback.get("reset_fault") == fault
            and feedback.get("reset_epoch") == epoch):
        return fault, epoch
    return None


def healthy_feedback(s, sample):
    """Require a healthy R5F report and a current, independent feedback sample."""
    status, feedback = s.get("e4", {}), sample.get("e4", {})
    limit = config_for({"build_id": E4_BUILD})["values"]["e4"]["settle_n"]
    return (feedback_only(s, sample) and sample.get("measurement_fault") == 8
            and all(e["flags"] & HEALTHY and not e["flags"] & RESET_LOW and e.get("healthy") == limit
                    and e.get("reset_fault") == e.get("reset_epoch") == 0 for e in (status, feedback))
            and (status["flags"] ^ feedback["flags"]) & (RESET_SPENT | RESET_PL | REOPEN) == 0
            and (status["flags"] & (RESET_SPENT | RESET_PL)) in (0, RESET_SPENT | RESET_PL))


def bus_for_power(sample):
    """A valid ADC conversion alone cannot authorize the next power action."""
    e = sample.get("e4", {})
    return bool(bus_valid(sample) and e.get("sample_bus_valid") is True and e.get("flags", 0) & 8)


def permissions(s, sample, mode, same_selection, trip):
    """Project fresh controller state into a conservative set of available actions."""
    if not s or s.get("stop_pending"):
        return set()
    e, bits = s["e4"], s["drive_status"]
    phase, flags = e["state"], e["flags"]
    standby = phase == 8 and (bits & 31) == 17
    off = not (bits & 31 or s["armed"])
    if phase == 11:
        idle = off and not bits & 64 and sample.get("qep_buffer_requested") is False
        return {Action.ACK_FAULT} if idle else set()
    if phase == 0 or flags & CH5_MODE:
        return set()
    if phase == 10 and flags & (1 << 19):
        return {Action.PAUSE, Action.END}
    if phase == 10 and not flags & 2048:
        return set()
    allowed = {Action.END} if phase in range(3, 11) or s["armed"] else set()
    if not sample or phase == 10 or e["wait"] or flags & 256:
        return allowed
    if reset_ticket(s, sample):
        allowed.add(Action.CAUSE_CLEARED)
    task = e.get("ptp", {}).get("phase") in (1, 2)
    if phase in (1, 3, 4, 5, 8) or phase == 9 and (mode == Mode.SPEED or
            mode == Mode.POSITION and not task and position_ready(s, sample)):
        allowed.add(Action.LIMIT)
    if phase == 1 and off:
        allowed.update((Action.PI_RESET, Action.ALIGN_RESET))
    if not flags & 1 or not sample.get("qep_feedback_qualified"):
        return allowed
    if phase == 1 and off and flags & 2 and not flags & 4:
        allowed.add(Action.REFERENCE)
    if phase == 1 and off and trip and flags & 14 == 14 and not e.get("bus_pending") and bus_for_power(sample):
        allowed.add(Action.PREPARE)
    aligned = bool(flags & 128)
    alignment = mode == Mode.ALIGNMENT and not aligned
    run = mode in (Mode.CURRENT, Mode.VOLTAGE) or (aligned and mode in (Mode.SPEED, Mode.POSITION))
    initial = phase == 3 and off
    choosing = initial or standby or phase == 4 and bits & 31 == 16 or phase == 5 and bits & 31 == 17
    if flags & 6 == 6 and choosing and (alignment or run):
        allowed.add(Action.SELECT)
    if not trip or flags & 6 != 6:
        return allowed
    confirmed = same_selection and s["selection_confirmed"]
    if initial and flags & 8:
        allowed.add(Action.ARM if s["clear_confirmed"] else Action.CLEAR)
    if not s["armed"]:
        return allowed
    if phase == 4 and flags & 8 and bits & 31 == 16:
        allowed.add(Action.RELAY)
    if not flags & 32:
        return allowed
    if phase == 5 and bits & 31 == 17 and not flags & 64:
        allowed.add(Action.CONTACT)
    if (flags & 64 and phase in (5, 8) and e["target"] == 1 and bits & 127 == 49
            and (alignment or mode in (Mode.VOLTAGE, Mode.CURRENT, Mode.SPEED, Mode.POSITION))):
        allowed.add(Action.SERVO)
    if flags & 64 and confirmed and (alignment or run):
        if (phase == 5 or standby) and bits & 127 == 49:
            allowed.add(Action.ENABLE)
        if phase == 6 and bits & 127 == 51:
            if mode == Mode.ALIGNMENT and not flags & 128:
                allowed.add(Action.ALIGN_START)
            if run:
                allowed.add(Action.START)
    if phase == 6 and bits & 31 == 19:
        allowed.add(Action.PAUSE)
    if phase == 7 and bits & 31 == 31:
        allowed.add(Action.PAUSE)
    if phase == 9 and bits & 31 == 31:
        allowed.add(Action.PAUSE)
        if s["selected_mode"] in (Mode.POSITION, Mode.SPEED):
            allowed.add(Action.HALT)
        if mode == s["selected_mode"] and run and s["selection_confirmed"]:
            if mode != Mode.POSITION:
                allowed.add(Action.SETPOINT)
            elif task:
                allowed.add(Action.CANCEL_PTP)
            elif position_ready(s, sample):
                allowed.update((Action.SETPOINT, Action.PTP))
    return allowed


def hint(s, sample, trip, lamp_checked=False, gate=None, applied=None, schema=None, firmware=None):
    e = s.get("e4")
    if not e:
        return "等待读取控制状态 · 输出未知"
    phase, flags = e["state"], e["flags"]
    if not 0 <= phase < len(STATES):
        return "控制状态未知 · 请立即 STOP，独立核对断能"
    if phase == 11:
        output = "输出仍有请求 · 请立即 STOP" if s["drive_status"] & 15 else "PWM、驱动和继电器逻辑已关"
        return first_fault(e) + f"\n{output}。请独立核实断能。"
    if phase == 10:
        dest = "待运行" if flags & 2048 else "停止"
        return f"有序退出至 {dest} · {name(STEPS, e['step'])}\n已等待 {e['wait']} 拍"
    if phase == 1:
        if not sample:
            return "反馈过期 · 请 STOP 并核对连接。"
        fault = sample.get("measurement_fault")
        if fault in (14, 15):
            return "ERRU 异常 · 请 STOP、保留首因并排查。"
        if gate and gate.blocked:
            return "故障复发或反馈不一致 · 请 STOP 留证核查。"
        if flags & CH5_MODE:
            if e["target"]:
                return ("独立标定 · 确认触点后测 P3，完成后释放并退出。" if not flags & 64 else
                        "独立标定 · 测 P3，完成后释放并退出。")
            return "独立标定 · 现场确认预充完成后手动申请吸合，无已验证方法请勿操作。"
        if flags & RESET_SPENT and not flags & RESET_PL:
            return "PL 复位请求未确认 · 请 STOP 并排查，禁止重试。"
        if not healthy_feedback(s, sample):
            if flags & RESET_PL:
                return "PL 已响应复位请求 · 等待连续双高。\n未恢复或反馈丢失请 STOP，禁止重试。"
            if gate and gate.reset_sent:
                return "正在核对驱动板复位，请勿重试。"
            if reset_ticket(s, sample):
                return "核实上电锁存及隔离后，单次驱动板复位。不要清控制器故障。"
            if fault == 8 and sample.get("qep_buffer_requested"):
                return "等待本轮连续双高及状态核对。\n双高无需复位，持续异常请 STOP。"
            return "等待有效稳定反馈 · 持续异常请 STOP 并排查。"
        if not lamp_checked:
            if gate and not gate.can_confirm(s, sample):
                return "启动记录与反馈不符 · 请 STOP 留证核查。"
            if gate and gate.reopen:
                return "核实同次 24 V 持续供电及本次灯灭。\n存疑请 STOP 核查，禁止补发脉冲。"
            if not flags & RESET_SPENT:
                return "已连续双高，无需复位。\n请核实 Fault_I 灭，异常请 STOP。"
            return "反馈已连续双高 · 请现场核实 Fault_I 灭。\n灯态异常请 STOP，禁止继续。"
        if not sample.get("qep_feedback_qualified"):
            return "等待 QEP 就绪 · 未就绪禁止配置与校准。"
        if not applied:
            if e.get("bus_pending"):
                return "CH5 等待新帧及版本回读。"
            return "本轮未校准 · 请应用增益并校准零偏。PL 保留值仅供核对。"
        if not applied.cal_version:
            return "增益已生效 · 等待零偏校准。"
        if not applied.mask & 16:
            return "三相已校准 · 仅应用 CH5 或打开 CH5 标定。"
        if not bus_valid(sample):
            return "CH5 当前无效 · 请核查测量。"
        if not bus_for_power(sample):
            return "CH5 配置保留 · 等待同帧电压回读。"
        if not flags & 4:
            return "请核实方向与余量，确认行程零点。"
        return ("CH5 已回读 · 人工准备预充。" if trip else
                "CH5 已回读 · 配套或保护配置不匹配，禁止预充，请核对工作区。")
    if phase == 2:
        return f"三相校准中 · {sample.get('cal_samples', '—')} / 1024 点，等待完成回读。"
    if phase == 0:
        if not trip:
            return "已停止 · 配套或保护配置不匹配，请核对工作区。"
        return "已停止 · 本轮未校准。核实隔离后点击「反馈使能（CTRL_EN）」。开启反馈不会复位驱动板。"
    if not trip:
        return "配套或保护配置不匹配 · 请 STOP 并核对工作区。"
    if e["wait"]:
        return f"等待 PL 采用阶段 {e['target']} · {e['wait']} 拍"
    if phase == 8:
        if e["target"] != 1 or s["drive_status"] & 127 != 49:
            return "等待待机输出回读，请核对 PWM。"
        return "已下使能 · 继电器保持，无位置保持。可换模式，仍须核实运动和母线状态。"
    if phase in (3, 4):
        if not bus_for_power(sample):
            return "CH5 无效或反馈过期 · 禁止吸合。"
        if phase == 4:
            return "运行许可已获得 · 继电器未吸合。结合电源侧实测判断预充，无法确认时勿请求吸合。"
        return "请核对供电条件，点击「申请运行许可」。继电器仍需手动请求。"
    if phase == 6:
        return "切换中 · 请核对 PWM 请求与回读。"
    if phase == 5:
        return "已人工确认吸合 · 等待使能" if flags & 64 else "继电器触点待现场确认"
    if phase == 7:
        n = e["align_frames"]
        t = alignment_timing(firmware)
        if schema == 10 or "probe" in e:
            stage = ("辨识中 · 首窗" if n < t["period"] else "辨识中 · 配对" if n < t["latch"] else
                     "候选角校验" if n < t["done"] else "接管确认")
        else:
            stage = "升流" if n < 10000 else "保持" if n < 40000 else "降流" if n < 42000 else "切角"
        enabled = sample.get("speed_trip_enabled")
        speed = ("本阶段未启用超速判停" if enabled == 0 else
                 "超速保护 ±100 mm/s" if enabled else "超速保护状态未知")
        if not sample.get("speed_valid"):
            speed += " · 测速无效" if "speed_valid" in sample else " · 测速未知"
        return f"初始对齐 · {stage} · {n} / {t['done']} 拍 · {speed}"
    if phase == 9:
        if s["selected_mode"] == Mode.POSITION and not position_ready(s, sample):
            if sample.get("host_receipt_revision") and sample.get("host_status") == 2:
                return "正在定位，等待到位后再发送下一目标。"
            return "位置模式等待就绪，暂不能发送目标。"
        return "更新给定后查看采用值。伺服下使能保留继电器，无位置保持。"
    return ("禁止态 · 继电器释放后母线仍可能带电。", "核对反馈、采样参数和实际零流。",
            "核对三相零偏及机械基准。", "核对供电条件，申请运行许可。",
            "已准备 · 等待继电器请求", "")[phase]


class FeedbackGate:
    """Local observations only. Neither boot IDs nor two high inputs prove 24 V continuity."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.reset_sent = self.reset_accepted = self.recovered = False
        self.reopen = self.lamp = self.blocked = self.stopping = False
        self.epoch = self.low_epoch = None
        self.high_seen = False

    def stop(self):
        candidate = self.recovered and not self.blocked
        if not self.stopping:
            self.reset()
            self.stopping = True
            self.reopen = candidate

    def open(self, verified_stop):
        candidate = self.stopping and self.reopen and verified_stop
        self.reset()
        self.reopen = candidate

    def invalidate(self):
        self.reset()
        self.blocked = True

    def observe(self, row, sample=False):
        e = row.get("e4", {})
        phase = e.get("state")
        flags = e.get("flags", 0)
        if phase == 11:
            self.invalidate()
        if self.stopping or self.blocked:
            return
        if phase == 0:
            if self.reset_sent or self.recovered or self.lamp:
                self.invalidate()
            return
        if phase not in (1, 2):
            self.lamp = False
            return
        if self.recovered and (not flags & HEALTHY or flags & RESET_LOW
                               or bool(flags & RESET_PL) != self.reset_accepted):
            self.invalidate()
            return
        high = bool(e.get("healthy") or flags & HEALTHY or
                    sample and row.get("qep_buffer_requested") and row.get("measurement_fault") == 8)
        if not self.reset_sent:
            # High before a manual reset retires the low ticket. A new low
            # epoch is a recurrence even when PC polling missed the high.
            low = e.get("reset_epoch") if e.get("reset_fault") == 13 else None
            if (low and (self.reopen or self.high_seen or high or self.low_epoch not in (None, low))
                    or self.low_epoch and not low and not high):
                self.invalidate()
                return
            self.low_epoch = low or None
            if high:
                self.high_seen = True
        if not sample:
            return
        fault = row.get("measurement_fault")
        # P2504 may still describe the slot before the P300 IRQ. Retire
        # the low ticket now, but wait for matching data before any action.
        if (not self.reset_sent and not self.recovered and e.get("healthy") == 1
                and e.get("reset_fault") == e.get("reset_epoch") == 0 and not flags & HEALTHY
                and fault in (0, 4, 13)):
            return
        if (self.epoch is not None and not ch5_ps_missing(row)
                and (row.get("qep_feedback_epoch") != self.epoch or not row.get("qep_feedback_qualified"))):
            self.invalidate()
        elif not row.get("qep_buffer_requested") or fault not in (8, 13):
            if self.recovered or self.high_seen or self.low_epoch or fault in (14, 15):
                self.invalidate()
        elif fault == 13 and (self.recovered or self.high_seen or self.reopen):
            self.invalidate()

    def can_confirm(self, status, sample):
        if self.stopping or self.blocked or not healthy_feedback(status, sample):
            return False
        flags = status["e4"]["flags"]
        reset = flags & (RESET_SPENT | RESET_PL)
        if self.reset_sent:
            return self.reset_accepted and not flags & REOPEN and reset == RESET_SPENT | RESET_PL
        return bool(flags & REOPEN) == self.reopen and not reset


class E4Panel:
    def __init__(self, w):
        self.w = w
        self.permit = None
        self.permit_note = ""
        self.permit_serial = 0
        self.pending = self.busy = self.last = self.approval = None
        self.debug = self.debug_revision = None
        self.warning = ""
        self.gate = FeedbackGate()
        self.deck = Setpoints(w)
        self.stepped = QCheckBox("固定角电流调试")
        self.stepped.setToolTip("按当前草稿和固定试验角启动，跳过自动对齐。")
        self.stepped.hide()
        self.stepped.clicked.connect(self.refresh)
        w.actions[Action.SELECT].parentWidget().layout().addWidget(self.stepped)
        w.an706_panel.confirm_e4 = self.confirm_feedback
        form = w.an706_panel.bus
        self.ch5_buttons = {Action.CH5_ENTER: form.enter_mode, Action.CH5_RELAY: form.request_relay,
                            Action.CONTACT: form.confirm_contact, Action.CH5_EXIT: form.exit_mode}
        for action, control in self.ch5_buttons.items():
            control.clicked.connect(lambda checked=False, a=action: self.send_ch5(a))
        layout = w.reason.parentWidget().layout()
        self.new = {action: w.action_button(action) for action in ACTIONS}
        layout.insertWidget(2, self.new[Action.SERVO])
        layout.addWidget(self.new[Action.HALT])
        layout.addWidget(self.new[Action.END])
        layout.addWidget(self.new[Action.ACK_FAULT])
        grid = w.prep_block.layout()
        layout.insertWidget(2, self.new[Action.PREPARE])
        self.bus_link = button("CH5 标定  ›", self.open_bus)
        grid.addWidget(self.bus_link, 2, 0)
        self.apply_bus = button("仅应用 CH5", w.an706_panel.bus.apply.click, "primary")
        grid.addWidget(self.apply_bus, 2, 1)
        self.apply_bus.hide()
        self.bus_link.hide()
        layout.insertWidget(3, self.new[Action.CONTACT])
        self.bus_voltage = label("", "detail")
        layout.insertWidget(1, self.bus_voltage)
        self.bus_voltage.hide()
        self.lamp = button("确认灯灭", self.ask_lamp, "primary")
        grid.addWidget(self.lamp, 0, 0, 1, 2)
        calibration = QHBoxLayout()
        grid.addLayout(calibration, 1, 0, 1, 2)
        calibration.addWidget(w.quick_prep["应用采样参数"])
        calibration.addWidget(w.quick_prep["三相零点校准"])
        grid.addWidget(w.quick_prep["确认行程零点"], 5, 0, 1, 2)
        self.lamp.hide()
        self.confirmation = QWidget()
        form = QVBoxLayout(self.confirmation)
        form.setContentsMargins(0, 0, 0, 0)
        self.prompt = label("", "warning")
        form.addWidget(self.prompt)
        box = QHBoxLayout()
        self.confirm = button("确认一次", self.execute, "primary")
        box.addWidget(self.confirm)
        box.addWidget(button("取消", self.cancel))
        form.addLayout(box)
        layout.insertWidget(0, self.confirmation)
        self.confirmation.hide()

    @property
    def active(self):
        return self.w.identity.get("build_id") in (E4_BUILD, E4_PREVIOUS)

    def open_bus(self):
        self.w.go_task(1)
        self.w.an706_panel.bus.focus_capture()

    def send_ch5(self, action):
        self.refresh()
        if self.ch5_buttons[action].isEnabled():
            revision = self.w.an706_panel.applied.cal_version if action == Action.CH5_RELAY else 0
            self.busy = action
            self.ch5_buttons[action].setEnabled(False)
            self.w.send("command", action, Mode.IDLE, revision, {})

    def direct(self, mode):
        return mode == Mode.VOLTAGE or mode == Mode.CURRENT and self.stepped.isChecked()

    def cancel(self):
        self.debug = None
        self.pending = None
        self.confirmation.hide()

    def reset(self):
        self.cancel()
        self.last = self.busy = self.permit = self.debug_revision = None
        self.warning = ""
        self.permit_note = ""
        self.stepped.setChecked(False)
        self.deck.limit.reset()
        if hasattr(self.w, "position_page"):
            self.w.position_page.reset()
        self.gate = FeedbackGate()
        self.w.accepted_selection = None
        self.w.edits.reset()
        self.w.edits.invalid.clear()
        for key, spin in self.w.refs.items():
            self.w.edits.baseline[key] = 0
            spin.setValue(0)
        self.w.mode.setCurrentIndex(self.w.mode.findData(Mode.IDLE))

    @property
    def lamp_checked(self):
        return self.gate.lamp

    def permit_key(self, status, sample):
        e = status["e4"]
        return (self.w.worker, status.get("boot"), status.get("net_boot"), sample.get("qep_feedback_epoch"),
                e.get("cal_version"), e.get("bus_version"), self.w.an706_panel.applied)

    def request_permit(self):
        if self.permit:
            return
        status = self.w.fresh_status()
        self.permit_serial += 1
        self.permit = self.permit_key(status, self.fresh_sample())
        self.permit_note = "正在申请…"
        self.permit_deadline = monotonic() + 3
        self.permit_send(Action.ARM_MBDL4 if status["clear_confirmed"] else Action.CLEAR)

    def permit_send(self, action):
        self.permit_action, self.receipt_frame = action, None
        self.w.send("command", action, Mode.IDLE, 0, {}, self.permit_serial)
        self.w.actions[Action.ARM].setEnabled(False)

    def end_permit(self, note="许可状态待核实"):
        if self.permit:
            self.permit = None
            self.permit_note = note
            self.w.experiments.log(note)

    def permit_packet(self, topic, data):
        if not self.permit:
            return
        w = self.w
        if monotonic() >= self.permit_deadline or w.disconnecting or topic in ("error", "invalid", "sample_gap"):
            return self.end_permit()
        if topic == "reply":
            op, r = data[:2]
            if op == self.permit_action and r.get("permit_ticket") == self.permit_serial:
                if r["decision"]:
                    return self.end_permit(f"申请未通过 · {op.name} 被拒绝（{r['decision']}）")
                self.receipt_frame = r["r5_frame"]
            return
        if topic not in ("status", "sample"):
            return
        e = data["e4"]
        if (e["state"] not in (3, 4) or e.get("first_reason") or data.get("stop_pending")
                or self.gate.blocked or (data.get("boot"), data.get("net_boot")) != self.permit[1:3]):
            return self.end_permit("本轮条件变化，申请已终止")
        if topic == "sample":
            if data.get("qep_feedback_epoch") != self.permit[3] or not bus_for_power(data):
                self.end_permit("反馈或母线已失效，申请已终止")
            return
        sample = self.fresh_sample()
        if not sample or self.permit_key(data, sample) != self.permit:
            return self.end_permit()
        if self.receipt_frame is None or not 0 < (data["r5_frame"] - self.receipt_frame) % 2**32 < 2**31:
            return
        if self.permit_action == Action.ARM_MBDL4:
            if data["armed"] and e["state"] == 4 and not e["wait"] and not data["drive_status"] & 15:
                self.end_permit("运行许可已获得 · 继电器未吸合")
            return
        available = permissions(data, sample, Mode.IDLE, False, power_ready(w.identity))
        if not self.calibrated(data, sample) or not bus_for_power(sample) or not available & {Action.ARM, Action.CLEAR}:
            return self.end_permit("申请条件失效，已终止")
        if Action.ARM in available:
            self.permit_send(Action.ARM_MBDL4)

    def before_send(self, kind, args):
        panel = self.w.an706_panel
        if kind == "command":
            if args[0] == Action.PREPARE:
                self.permit_note = ""
            if args[0] in (Action.STOP, Action.END):
                self.end_permit("申请已中止")
            if args[0] == Action.STOP:
                self.gate.stop()
                panel.invalidate_config()
                panel.stop_check = None
            elif args[0] == Action.CAUSE_CLEARED:
                self.gate.reset_sent = True
                self.gate.low_epoch = None
        elif kind == "an706-operation":
            ticket, verb = args[:2]
            if verb == "qep-feedback":
                panel.bus.reset()
                self.gate.open(bool(panel.stop_check and panel.stop_check.result == "passed"))
                panel.stop_check = None
                # Live guidance now follows the current round in hint().
                self.w.notice.hide()
            if verb in ("an706-config", "an706-zero", "an706-bus"):
                op = panel.operation
                sample, s = self.fresh_sample(), self.w.fresh_status()
                button = panel.apply
                if verb == "an706-bus" and op:
                    button = panel.bus.apply if op.mask & 16 else panel.bus.revoke
                approved = op and op.calibrate if verb == "an706-zero" else self.approval and self.approval[0] is button
                if (not op or (op.ticket, op.verb) != (ticket, verb) or not op.config or not approved
                        or not self.can_apply(s, sample) or op.config.epoch != sample.get("qep_feedback_epoch")
                        or verb == "an706-zero" and (op.config.cal_version or not op.config.matches(sample)
                                                    or s["e4"].get("cal_version") != 0
                                                    or s["e4"]["flags"] & CALIBRATED)):
                    if op and op.ticket == ticket:
                        panel.finish("确认已失效 · 请核对本轮反馈与配置。", True)
                    return False
                if verb == "an706-config":
                    op.calibrate = True
        return True

    def calibrated(self, status, sample):
        if not status.get("e4", {}).get("flags", 0) & CALIBRATED:
            return False
        cfg = self.w.an706_panel.applied
        e = status["e4"]
        return bool(cfg and cfg.cal_version and cfg.matches(sample) and not e.get("bus_pending")
                    and e.get("cal_version") == cfg.cal_version and e.get("bus_version") == cfg.bus_version)

    def can_apply(self, status, sample):
        return bool(self.gate.can_confirm(status, sample) and sample.get("qep_feedback_qualified")
                    and not (status["e4"]["flags"] | sample["e4"]["flags"]) & CH5_MODE
                    and not sample["adc_quality"] & CAL_BUSY and not status["e4"].get("bus_pending")
                    and status["e4"]["flags"] & sample["e4"]["flags"] & LAMP and self.lamp_checked)

    def interrupt(self):
        self.debug_revision = None
        self.end_permit()
        self.gate.invalidate()
        self.w.an706_panel.invalidate_config()
        self.cancel()

    def on_packet(self, topic, data):
        self.permit_packet(topic, data)
        panel = self.w.an706_panel
        stop = panel.operation
        was_pending = panel.stop_check and panel.stop_check.result == "pending"
        panel.observe_stop(self.w.identity, topic, data)
        check = panel.stop_check
        if check and check.action == Action.END:
            if check.result in ("conflict", "unknown"):
                self.interrupt()
            elif topic == "reply" and data[0] == Action.END and check.record["receipt"]:
                # Keep only recovery history. Neither a command receipt nor
                # the first off frame authorizes another feedback session.
                self.gate.stop()
            elif topic in ("sample", "status") and check.result == "passed" and self.gate.stopping:
                if data.get("e4", {}).get("state") != 0 or data["e4"].get("first_reason") != 0:
                    self.interrupt()
                elif was_pending:
                    self.w.report("控制器已退出 · 母线可能仍带电，实物待核实。")
        if stop and stop.verb == "stop" and panel.operation is None:
            self.w.report(panel.summary.text())
            self.w.experiments.log(f"stop #{stop.ticket} · {panel.summary.text()}")
        if topic in ("sample_gap", "error"):
            self.interrupt()
            return
        if topic == "reply":
            action, row = data[:2]
            if (action == Action.ACK_FAULT and row.get("decision") == 0
                    and row.get("e4", {}).get("state") == 0):
                self.gate.reset()
                if check and check.result == "passed":
                    panel.stop_check = None
            if action == Action.LAMP and not self.gate.stopping and not self.gate.blocked:
                self.gate.lamp = row.get("decision") == 0 and bool(row.get("e4", {}).get("flags", 0) & LAMP)
                if self.gate.lamp:
                    note = "人工核实同次 24 V 连续供电 · " if self.gate.reopen else ""
                    self.w.experiments.confirm_lamp(note + f"人工确认 Fault_I 已灭 · R5F #{row['r5_frame']}")
            if action == Action.CAUSE_CLEARED and self.gate.reset_sent:
                if row.get("decision") == 0:
                    self.gate.reset_accepted = True
                else:
                    self.interrupt()
        elif topic in ("sample", "status"):
            row = data
        else:
            return
        self.gate.observe(row, topic == "sample")
        if self.pending and self.pending[0] == Action.CAUSE_CLEARED and (self.gate.high_seen or self.gate.blocked):
            self.cancel()
        e = row.get("e4", {})
        if e.get("state") in (0, 7, 9, 10, 11) or self.gate.blocked or row.get("stop_pending"):
            self.debug = self.debug_revision = None
        if (e.get("state") in (0, 11) or self.gate.blocked
                or e.get("state") in (1, 2) and not e.get("flags", 0) & HEALTHY):
            panel.invalidate_config()
        elif panel.applied and topic != "sample" and (
                e.get("cal_version") != panel.applied.cal_version
                or bool(e.get("flags", 0) & CALIBRATED) != bool(panel.applied.cal_version)):
            panel.invalidate_config()
            panel.summary.setText("本轮配置与控制状态不符 · 请重新核对")

    def confirm_feedback(self, action, text):
        # Keep the global STOP clickable during calibration and QEP confirmations.
        if self.approval == (action, text):
            return True
        if action is not None:
            self.ask(action, text)
        return False

    def ask_lamp(self):
        if self.gate.reopen:
            self.ask(self.lamp, "已独立核实自上轮反馈起 24 V 持续供电，期间未重上电，且本次 Fault_I 熄灭？\n存疑请 STOP 留证核查，禁止补发脉冲。")
            return
        self.ask(self.lamp, "已在现场单独核实 Fault_I 熄灭且反馈连续双高？\n仅登记人工核实，不触发下一步。")

    def ask(self, action, text):
        w = self.w
        on_position = action in (Action.START, Action.SERVO) and w.tabs.currentWidget() is w.position_page
        if not on_position:
            w.tabs.setCurrentWidget(w.live)
            if not w.workspace.weights[0]:
                w.workspace.fold(0)
        ticket = None
        if action == Action.CAUSE_CLEARED:
            ticket = self.current_reset_ticket()
            if not ticket:
                return
            fault, epoch = ticket
            pins = {13: "ERRI 低", 14: "ERRU 低", 15: "ERRI、ERRU 均低"}[fault]
            text = ("确认本次为 24 V 新上电，Fault_I 亮为已知锁存，已排除持续故障，"
                    "动力隔离且输出禁止？\n驱动板复位（F_Reset）仅发送一次脉冲。同次供电复发请 STOP。")
            text = f"{pins} · 本次故障 #{epoch}\n{text}"
        self.pending = action, self.token(), ticket
        self.prompt.setText(text)
        self.confirmation.show()
        self.refresh()
        w.workspace.drive.refresh("未知")
        if not on_position:
            w.columns.widget(0).ensureWidgetVisible(self.confirm)

    def fresh_sample(self):
        w = self.w
        return w.latest if w.monitor.received and monotonic() - w.monitor.received < .35 else {}

    def current_reset_ticket(self):
        if self.gate.blocked or self.gate.stopping or self.gate.reset_sent or self.gate.high_seen or self.gate.reopen:
            return None
        return reset_ticket(self.w.fresh_status(), self.fresh_sample())

    def token(self):
        w = self.w
        s = w.fresh_status()
        return (w.worker, s.get("e4", {}).get("state"), s.get("selected_revision"),
                s.get("confirmed_revision"), w.mode.currentData(), w.draft_values(w.mode.currentData()),
                w.latest.get("measurement_fault"), w.latest.get("qep_feedback_epoch"),
                self.gate.reopen, self.lamp_checked, self.stepped.isChecked(), w.an706_panel.applied, w.an706_panel.bus.draft)

    def execute(self):
        if not self.pending:
            return
        action, token, ticket = self.pending
        self.cancel()
        self.refresh()
        source = self.w.actions[action] if isinstance(action, Action) else action
        if token != self.token() or not source.isEnabled():
            self.w.report("确认已过期，请复查当前状态。")
            return
        if action is self.lamp:
            self.busy = Action.LAMP
            self.w.send("command", Action.LAMP, Mode.IDLE, 0, {})
            self.refresh()
        elif isinstance(action, Action):
            self.w.send_action(action, approved=True, reset_ticket=ticket)
        else:
            self.approval = action, self.prompt.text()
            try:
                action.click()
            finally:
                self.approval = None

    def observe(self, s):
        e = s["e4"]
        key = (e["state"], e["step"], e["target"], s["drive_status"], e["first_reason"],
               e["reset_fault"], e["reset_epoch"], e["flags"] & (RESET_PL | RESET_SPENT | HEALTHY),
               e["exit_sample"], e.get("break_mask", 0))
        if key == self.last:
            return
        self.w.experiments.log(status_event(s))
        previous, self.last = self.last, key
        if (not previous or key[-2:] != previous[-2:]) and self.w.identity.get("firmware_commit") in EXIT_WARNING_FIRMWARE:
            self.warning = exit_warning(e, self.fresh_sample())
            if self.warning:
                self.w.experiments.log(self.warning)
        # Retire only the live banner on a confirmed new PWM edge. HALT
        # returns to RUN with PWM still on and owns its own exit warning.
        elif (previous and previous[3] & 127 != 63 and e["state"] in (7, 9)
              and e["target"] == 7 and s["drive_status"] & 127 == 63):
            self.warning = ""
        if e["state"] == 11 and (not previous or previous[0] != 11):
            self.w.report("已故障停机，正在获取首次故障详情，请核查输出。")
        if e["state"] == 1 and e["reset_epoch"] and (not previous or previous[6] != e["reset_epoch"]):
            self.w.experiments.log(f"启动反馈 · 原始码 {e['reset_fault']} · 本次故障 #{e['reset_epoch']}")
        if previous and self.gate.reset_accepted and e["state"] == 1 and e["flags"] & RESET_PL:
            if not previous[7] & RESET_PL:
                self.w.experiments.log("F_Reset · PL 复位请求已确认 · 外部脉宽未测")
            if e["state"] == 1 and e["flags"] & HEALTHY and not previous[7] & HEALTHY:
                self.w.experiments.log("F_Reset 后反馈 · ERRI / ERRU 已连续双高 · 灯态待现场核实")
        if previous and previous[0] != key[0] and key[0] in (0, 8, 10, 11) and not e["flags"] & ((1 << 19) | (1 << 18)):
            self.stepped.setChecked(False)
            self.w.position_page.clear_task()
            self.w.accepted_selection = None
            self.w.edits.reset()
            self.w.edits.invalid.clear()
            for field, spin in self.w.refs.items():
                self.w.edits.baseline[field] = 0
                spin.setValue(0)
            self.w.mode.setCurrentIndex(self.w.mode.findData(Mode.IDLE))

    def refresh(self):
        w = self.w
        if not self.active:
            self.stepped.hide()
            for control in self.ch5_buttons.values():
                control.setEnabled(False)
            for item in self.new.values():
                item.hide()
                item.setEnabled(False)
        pause = "伺服下使能" if self.active else "暂停驱动并保留反馈"
        if w.actions[Action.PAUSE].text() != pause:
            w.actions[Action.PAUSE].setText(pause)
        w.actions[Action.SELECT].setText("应用模式与给定" if self.active else "提交模式")
        w.actions[Action.ALIGN_START].setText("启动初始对齐 · 输出 PWM" if self.active else "开始对齐")
        if not self.active:
            self.deck.refresh({}, {}, None, None, False, False)
            w.actions[Action.START].setText("启动")
            w.show_mode.setText("控制给定")
            w.sections[1].setText("运行条件")
            w.run_title.setVisible(bool(w.identity and not w.identity.get("read_only")))
            self.lamp.hide()
            self.bus_link.hide()
            self.bus_voltage.hide()
            self.apply_bus.hide()
            w.quick_prep["应用采样参数"].setText("应用采样参数")
            for title in ("应用采样参数", "三相零点校准"):
                w.quick_prep[title].show()
            w.reason.setMinimumHeight(0)
            return
        s = w.fresh_status()
        sample = self.fresh_sample()
        e = s.get("e4", {})
        phase = e.get("state")
        if self.debug_revision and (not s or not sample):
            self.cancel()
        mode = w.mode.currentData()
        selection = w.accepted_selection
        fields = w.reference_fields(mode)
        valid = not w.edits.invalid.intersection(fields)
        same = bool(valid and selection and mode == selection.mode and selection.revision == s.get("selected_revision")
                    and selection.values == w.draft_values(mode))
        trip = power_ready(w.identity)
        read_only = w.identity.get("read_only", False)
        in_ch5 = bool(e.get("flags", 0) & CH5_MODE)
        self.new[Action.PREPARE].setVisible(phase == 1 and not in_ch5 and e["flags"] & 14 == 14)
        self.new[Action.CONTACT].setVisible(phase == 5 and not e["flags"] & 64)
        self.lamp.setVisible(not self.lamp_checked and phase == 1 and self.gate.can_confirm(s, sample))
        allowed = permissions(s, sample, mode, same, trip)
        if not valid or mode == Mode.SPEED and abs(w.refs["speed_mm_s"].draft_value()) > e.get("v_limit", 0):
            allowed.difference_update((Action.SELECT, Action.SETPOINT))
        if self.direct(mode) and Action.SELECT not in allowed:
            allowed.discard(Action.SERVO)
        position = w.refs["position_mm"]
        outside = mode == Mode.POSITION and abs(position.draft_value()) > position.target_limit()
        if w.edits.awaiting_hold or "id_a" in w.edits.invalid or not w.position_page.valid_task(sample):
            allowed.discard(Action.PTP)
        if w.edits.awaiting_hold or outside:
            allowed.discard(Action.SETPOINT)
        if w.records.downloading:
            allowed.difference_update((Action.ENABLE, Action.SERVO))
        if mode == Mode.POSITION and w.refs["position_mm"].value() != 0:
            allowed.discard(Action.SELECT)
        panel = w.an706_panel
        prepare = bool(not read_only and s and sample and not s["armed"] and not s["stop_pending"] and
                       not e.get("bus_pending") and self.busy is None)
        if Action.CAUSE_CLEARED in allowed and not self.current_reset_ticket():
            allowed.discard(Action.CAUSE_CLEARED)
        if (prepare and phase == 0 and sample.get("e4", {}).get("state") == 0
                and sample.get("qep_buffer_requested") is False
                and (not panel.stop_check or panel.stop_check.result == "passed")):
            allowed.add(panel.qep)
        if prepare and self.gate.can_confirm(s, sample):
            self.gate.recovered = True
            if sample.get("qep_feedback_qualified"):
                self.gate.epoch = sample.get("qep_feedback_epoch")
            if not self.lamp_checked:
                allowed.add(self.lamp)
        panel.bus.request_relay.setToolTip("等待捕获保存完成" if w.records.downloading else "")
        # A transient disable between mouse press and release cancels the click in Qt.
        ch5_allowed = set()
        if prepare and phase == 1 and not panel.operation and not self.pending:
            if in_ch5:
                ch5_allowed.add(Action.CH5_EXIT)
                if self.calibrated(s, sample) and sample["e4"]["flags"] & CH5_MODE:
                    bits = s["drive_status"] & 0x5f
                    if not e["target"] and not bits and not w.records.downloading:
                        ch5_allowed.add(Action.CH5_RELAY)
                    if e["flags"] & 32 and e["target"] == bits == 1 and not e["flags"] & 64:
                        ch5_allowed.add(Action.CONTACT)
            elif self.can_apply(s, sample) and self.calibrated(s, sample):
                ch5_allowed.add(Action.CH5_ENTER)
        for action, control in self.ch5_buttons.items():
            control.setEnabled(action in ch5_allowed)
        if prepare and self.can_apply(s, sample):
            allowed.add(panel.apply)
            if self.calibrated(s, sample):
                allowed.update((panel.bus.apply, panel.bus.revoke))
            if sample.get("active_enable"):
                allowed.add(panel.clear)
        elif panel.operation and panel.operation.verb == "an706-config" and panel.operation.calibrate:
            panel.finish("校准中止 · 本轮反馈或操作条件已失效", True)
        if phase == 1 and not (self.calibrated(s, sample) and self.can_apply(s, sample)):
            allowed.difference_update((Action.PREPARE, Action.REFERENCE))
        if phase in range(3, 10):
            calibrated = self.calibrated(s, sample)
            bus_ready = bus_for_power(sample)
            if not (trip and calibrated and bus_ready):
                allowed.intersection_update({Action.END, Action.PAUSE})
        if not trip:
            allowed.intersection_update({Action.END, Action.PAUSE})
        if read_only:
            allowed.clear()
        if panel.stop_check and panel.stop_check.action == Action.END and not panel.stop_check.closed:
            allowed.discard(Action.END)
        if self.permit and (monotonic() >= self.permit_deadline or w.disconnecting or w.worker is not self.permit[0]):
            self.end_permit()
        if self.permit:
            allowed.intersection_update({Action.END})
        if Action.CLEAR in allowed:
            allowed.remove(Action.CLEAR)
            allowed.add(Action.ARM)
        if self.pending:
            action, token, ticket = self.pending
            if (token != self.token() or action not in allowed
                    or ticket and ticket != reset_ticket(s, sample)):
                self.cancel()
        taking = self.busy is not None or w.an706_panel.operation is not None
        if taking:
            allowed.intersection_update({Action.END} if self.busy is None else set())
        can_confirm = bool(self.pending and self.pending[0] in allowed)
        self.confirm.setEnabled(can_confirm)
        if self.pending:
            allowed.intersection_update({Action.END})
        self.lamp.setEnabled(self.lamp in allowed)
        for action, item in w.actions.items():
            if action != Action.STOP:
                item.setEnabled(action in allowed)
        self.new[Action.ACK_FAULT].setVisible(phase == 11)
        self.new[Action.END].setVisible(phase in range(3, 11) or bool(s.get("armed")))
        if mode != Mode.CURRENT or e.get("flags", 0) & 128:
            self.stepped.setChecked(False)
        self.stepped.setVisible(mode == Mode.CURRENT and phase in (5, 8) and not e["flags"] & 128)
        for op in (Action.SELECT, Action.CONFIRM, Action.ALIGN_START, Action.START, Action.ENABLE):
            w.actions[op].hide()
        w.run_title.hide()
        done = bool(e.get("flags", 0) & CALIBRATED)
        self.bus_link.setVisible(phase == 1 and done)
        self.apply_bus.setVisible(phase == 1 and done and not in_ch5 and bool(panel.bus.draft))
        self.apply_bus.setEnabled(panel.bus.apply.isEnabled() and not self.pending)
        w.quick_prep["确认行程零点"].setVisible(phase == 1 and done and not in_ch5 and not e["flags"] & 4)
        w.quick_prep["应用采样参数"].setText(panel.apply.text())
        w.quick_prep["应用采样参数"].setVisible(self.lamp_checked and phase in (1, 2) and not done)
        w.quick_prep["三相零点校准"].hide()
        w.show_mode.setText("伺服运行")
        w.sections[1].setText("供电准备" if phase in (1, 2, 3, 4, 5) else "运行状态")
        w.prep_summary.parentWidget().setVisible(phase in range(1, 11))
        if phase in range(3, 11):
            base = "行程已确认" if e["flags"] & 4 else "行程待确认"
            result = "三相已校准" if done else "待校准"
            w.prep_summary.setText(f"反馈与校准 · {result} · {base}")
        else:
            w.prep_summary.setText("反馈与校准")
        w.prep_result.setVisible(bool(panel.operation and panel.operation.verb not in ("stop", "qep-feedback")))
        for item in w.conditions:
            item.setVisible(w.sections[1].isChecked() and not self.pending)
        w.actions[Action.CLEAR].hide()
        w.actions[Action.ARM].setText("正在申请…" if self.permit else "申请运行许可")
        self.new[Action.SERVO].setVisible(phase in (5, 8) and mode != Mode.IDLE)
        self.new[Action.HALT].setVisible(phase == 9 and mode in (Mode.SPEED, Mode.POSITION))
        w.actions[Action.ARM].setVisible(phase == 3)
        w.actions[Action.PAUSE].setVisible(phase in (6, 7, 9) or phase == 10 and bool(e["flags"] & (1 << 19)))
        w.actions[Action.SETPOINT].setVisible(phase == 9)
        w.actions[Action.END].setText("结束本轮 · 释放继电器")
        # A late poll revokes send permissions above. It must not take focus
        # from a local editor or discard a half-typed sign/decimal point.
        last_phase = w.control.get("e4", {}).get("state")
        editable = not read_only and not self.pending and not taking and last_phase in (0, 1, 2, 3, 4, 5, 8)
        if last_phase in (5, 8):
            editable = bool(editable and s and not e["wait"] and e["target"] == 1 and s["drive_status"] & 127 == 49)
        self.stepped.setEnabled(editable)
        w.mode.setEnabled(editable)
        self.deck.refresh(s, sample, mode, phase, same, editable, outside)
        for field, spin in w.refs.items():
            can_edit = ((editable and field != "position_mm") or last_phase == 9 and
                        (field != "position_mm" or position_ready(s, sample)
                         or spin.isEnabled() and not (s and sample)))
            spin.setEnabled(not read_only and can_edit and field in fields
                            and not (field == "position_mm" and w.edits.awaiting_hold))
        panel.setEnabled(prepare and not self.pending and phase in (0, 1, 2))
        panel.e4_allowed = allowed
        panel.update_controls()
        success = "已验证" if w.identity.get("e4_schema") == 10 else "已对齐"
        align = success if e.get("flags", 0) & 128 else "已定基准 · 待对齐" if e.get("flags", 0) & 4 else "待定基准"
        alignment = f"行程与对齐        {align}    ›"
        if w.conditions[3].text() != alignment:
            w.conditions[3].setText(alignment)
        reason = hint(s, sample, trip, self.lamp_checked, self.gate, panel.applied,
                      w.identity.get("e4_schema"), w.identity.get("firmware_commit"))
        if phase == 11:
            cause = first_fault(e) if e["first_reason"] in (13, 14) else first_cause(e)
            wait = e.get("wait", 0) / 10000
            mask = e.get("break_mask", 0)
            broken = "、".join(name for bit, name in enumerate(("单相电流", "实测速度", "速度参考", "dq 给定")) if mask & (1 << bit))
            detail = ""
            if e.get("first_reason") in (17, 22):
                detail = (f"等待 {wait:g} 秒 · 上次中断 {broken or '未记录'}" if read_only
                          else f"等待阶段回读 {wait:g} 秒")
            current = "输出逻辑已关 · 实物待核" if not s["drive_status"] & 15 else "输出仍有请求 · 立即 STOP"
            if w.fault_capture.saved:
                save = "首次故障已保存" if w.experiments.pc else "故障详情已保存"
            else:
                save = w.fault_capture.text() or "等待故障详情"
            reason = "\n".join(filter(None, (cause, detail, current, save)))
        if phase == 7 and e["flags"] & (1 << 17) and mode != Mode.ALIGNMENT:
            reason += "\n对齐完成后接管" + MODES[mode]
        if phase == 9 and e["flags"] & (1 << 20):
            reason = "本轮已完成连续接管 · " + reason
        if phase == 9 and mode == Mode.POSITION and e.get("ptp", {}).get("phase") in (1, 2):
            reason = "位置任务进行中 · 参数修改仅用于下次任务。"
        if phase == 9 and w.edits.awaiting_hold:
            reason = "等待控制器回读当前保持位置，此前不能更新给定。"
        if phase == 1 and done and not in_ch5 and panel.applied and not panel.applied.mask & 16:
            if panel.bus.draft:
                reason = "三相已校准 · 已带出 CH5 实测结果，请确认仅应用 CH5。"
            else:
                reason = "三相已校准 · 请核对同一测量链的 CH5 实测结果。"
        if phase == 5 and e["flags"] & 64 and mode == Mode.IDLE:
            reason = "已确认触点 · 请选择控制模式。"
        elif phase == 4 and Action.RELAY in allowed:
            reason = "确认电源侧预充完成后点「请求继电器吸合」"
        remind = phase in (3, 4) and bool(e["flags"] & PRECHARGE_REMINDER)
        if remind:
            reason += "\n进入预充准备已超过 10 秒，预充是否完成请现场确认"
        if phase == 10 and e["flags"] & (1 << 19):
            reason = "停止运动 · 正在受控减速，保持使能。"
        if self.permit:
            reason = "正在申请运行许可…"
        elif phase == 3 and self.permit_note:
            reason = self.permit_note
        if phase == 4 and Action.RELAY in allowed:
            reason = "运行许可已获得 · 继电器未吸合。现场确认电源侧预充完成后手动请求继电器吸合。"
        if Action.SERVO in allowed:
            reason = ("按草稿和固定试验角使能，不自动对齐。" if self.direct(mode) else
                      "独立对齐后回待运行。" if mode == Mode.ALIGNMENT else
                      "已对齐，伺服使能后就地保持。" if mode == Mode.POSITION and e["flags"] & 128 else
                      "伺服使能后先对齐，再保持当前位置。" if mode == Mode.POSITION else
                      "先对齐，再连续接管。启动时不采用草稿给定。" if not e["flags"] & 128 else
                      "伺服使能从零给定启动。")
        if remind and "10 秒" not in reason:
            reason += "\n进入预充准备已超过 10 秒，预充是否完成请现场确认"
        if Action.ENABLE in allowed or Action.SERVO in allowed:
            udc = sample["vdc_v"]
            reason += f"\n实测 Udc {udc:.3f} V"
            if not 44 <= udc <= 50:
                reason += " · 超出本次 48 V 实验参考范围 44～50 V"
        if phase in (5, 8) and e["flags"] & 64 and not e["wait"]:
            if not sample or not sample.get("qep_feedback_qualified"):
                reason = "反馈过期或未就绪 · 禁止启动，请核查。"
            elif not bus_ready:
                reason = "CH5 无效 · 等待同帧电压回读。"
            elif not calibrated:
                reason = "本轮三相校准资格已失效 · 禁止启动，请核查。"
        if phase == 6 and not self.busy and not self.debug and not e["wait"]:
            reason = ("调试使能中止 · 等待回读后退回待机" if self.debug_revision
                      else "PWM 未完成启动，请核对反馈并伺服下使能。")
        if read_only:
            reason = "旧版配套只读 · 仅可监测和 STOP。请核对工作区及版本。"
        elif phase in range(3, 10) and self.gate.blocked:
            reason = "反馈曾中断或不一致，本轮资格失效。请立即 STOP 留证核查。"
        exit_check = panel.stop_check
        ending = bool(exit_check and exit_check.action == Action.END)
        if ending and exit_check.result == "pending":
            if phase != 10:
                reason = "正常停止待确认 · 等待新的状态和采样回读。"
        elif panel.operation and panel.operation.verb == "stop" and not panel.stop_check:
            reason = "STOP 待确认 · 等待本次回执和两项新回读。"
        elif panel.stop_check and panel.stop_check.result != "passed":
            reason = f"{exit_check.label} 核对{panel.stop_check.text} · 请独立核对断能。"
        elif phase == 0 and panel.stop_check and not s["stop_pending"]:
            reason = (f"{exit_check.label} 逻辑核对通过 · 独立核实断能。\n"
                      "24 V 连续请保持连接，重开后重新核灯。\n"
                      "仅驱动板已重新上电请先断开重连。\n"
                      "同次复发或供电存疑请 STOP 留证核查。")
        state = "CH5 独立标定" if in_ch5 else name(DISPLAY_STATES, phase)
        if phase in (5, 6, 8) and e["target"] in (3, 7):
            state = "使能切换中"
        elif phase in (7, 9):
            if e["target"] != 7 or s["drive_status"] & 127 != 63:
                state = reason = "等待 PWM 输出回读"
            else:
                state = "已使能 · " + state
        elif phase == 8:
            state = "已下使能" if e["target"] == 1 and s["drive_status"] & 127 == 49 else "等待待机回读"
        if s.get("stop_pending") or panel.operation and panel.operation.verb == "stop" or (
                exit_check and exit_check.result != "passed" and not (ending and phase == 10)):
            state = "停机核对" + (panel.stop_check.text if panel.stop_check else "中")
        # observe() logs the event once. A later sample can supply its exact speed.
        warning = self.warning and phase in (0, 8, 9, 10) and not e.get("first_reason")
        if warning:
            reason += "\n" + exit_warning(e, sample)
        if w.global_state.text() != state:
            w.global_state.setText(state)
        if w.reason.text() != reason:
            w.reason.setText(reason)
        # The left column may shrink wrapped instructions to one line when
        # the confirmation panel opens. Keep all safety text scrollable.
        if w.reason.width() > 100:
            height = max(0, w.reason.heightForWidth(w.reason.width()))
            if w.reason.minimumHeight() != height:
                w.reason.setMinimumHeight(height)
        for action in (Action.START, Action.ARM):
            w.actions[action].setToolTip(w.reason.text())
        w.reason.setVisible(not self.pending or phase == 11 or remind)
        self.bus_voltage.setVisible(phase in range(3, 11) or phase == 1 and bool(e.get("bus_version")))
        voltage = f"{sample['vdc_v']:.3f} V · 有效" if bus_for_power(sample) else "无效或反馈过期"
        power = ""
        if s and phase in range(3, 10):
            contact = "触点已人工确认" if e["flags"] & 64 else "触点待确认" if phase == 5 else "触点未确认"
            power = (f"\n运行许可 {'有' if s['armed'] else '无'} · {contact}"
                     f"\n继电器 请求 {e['target'] & 1} / 回读 {s['drive_status'] & 1}")
        self.bus_voltage.setText("CH5 母线 · " + voltage + power)
        contact = "触点已人工确认" if e.get("flags", 0) & 64 else "触点待现场确认"
        w.drive_line.setText(f"请求阶段 {e.get('target','—')} · PL 阶段 {s['drive_status'] & 7}\n"
                             f"PWM_EN {s['drive_status'] >> 3 & 1} · {contact}" if s else "回读未知")
        w.checklist.setText("核对 J16 整口、动力隔离、独立急停和真实零流。母线可能带电。")
        w.sample_line.setToolTip("控制 10 kHz · R5F 发布约 1 kHz · PC 趋势轮询约 10 Hz，短时序见控制帧")
        set_alert(w.reason, bool(warning) or phase == 11 or self.gate.blocked and phase != 0)
