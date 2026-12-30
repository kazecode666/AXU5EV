"""Shared drive commands. Readbacks are logical signals, never contact measurements."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QHBoxLayout, QVBoxLayout, QWidget

from scripts.motor_control_client import Action


def show_value(label, text, tone="off"):
    label.setText(text)
    if label.property("tone") != tone:
        label.setProperty("tone", tone)
        label.style().unpolish(label)
        label.style().polish(label)


class DriveStrip(QWidget):
    def __init__(self, w):
        super().__init__(objectName="driveStrip")
        self.w = w
        bar = QHBoxLayout(self)
        bar.setContentsMargins(0, 2, 0, 0)
        bar.setSpacing(10)
        self.quick = {}
        self.groups = {}
        self.ctrl = w.quick_prep["开启编码器反馈"]
        self.ctrl.setText("开启反馈")
        self.ctrl.setAccessibleName("开启编码器和驱动反馈")
        self.reset = w.actions[Action.CAUSE_CLEARED]
        for action in (Action.CLEAR, None, Action.CAUSE_CLEARED, Action.RELAY, Action.ENABLE):
            item = w.actions[action] if action else self.ctrl
            group = QVBoxLayout()
            group.setSpacing(1)
            group.addWidget(item)
            value = QLabel("—", objectName="pin", alignment=Qt.AlignmentFlag.AlignCenter)
            group.addWidget(value)
            bar.addLayout(group)
            self.quick[action] = (item, value)
            self.groups[action] = group
        self.pwm = QLabel(objectName="pin")
        self.pwm.setToolTip("PWM_EN 逻辑回读 · 仅由控制状态机管理")
        self.pins = [QLabel(objectName="pin") for _ in range(2)]
        self.power = QLabel(objectName="pin")
        self.power.setToolTip("功率许可 · 当前保护配置")
        self.fault = QLabel(objectName="pin")
        grid = QVBoxLayout()
        grid.setSpacing(2)
        grid.addWidget(self.pwm)
        grid.addWidget(self.power)
        bar.addLayout(grid)
        errors = QVBoxLayout()
        pair = QHBoxLayout()
        pair.setSpacing(8)
        for pin in self.pins:
            pair.addWidget(pin)
        errors.addLayout(pair)
        errors.addWidget(self.fault)
        errors.setSpacing(2)
        bar.addLayout(errors)

    def refresh(self, relay_request):
        w = self.w
        s = w.fresh_status()
        e = s.get("e4", {})
        bits = s.get("drive_status")
        sample = w.e4.fresh_sample() if w.e4.active else w.latest if w.monitor.received else {}
        if w.disconnecting or not w.identity:
            sample = {}
        ctrl = sample.get("qep_buffer_requested")
        err = sample.get("measurement_fault")
        if err is None and w.is_an706() and not w.e4.active:
            err = sample.get("fault")
        valid = ctrl and err in (8, 13, 14, 15)
        for i, title in enumerate(("ERRI", "ERRU")):
            low = valid and err & (1 << i)
            level = ("低" if low else "高") if valid else "无效" if sample else "—"
            show_value(self.pins[i], title + " " + level, "fault" if low else "on" if valid else "off")
        show_value(self.fault, ("故障输入正常" if err == 8 else "故障输入异常") if valid
                   else "故障输入无效" if sample else "故障输入 —",
                   "on" if valid and err == 8 else "fault" if valid else "off")
        disabled = w.identity.get("trip_ready") is False or w.identity.get("read_only")
        show_value(self.power, "禁止驱动" if disabled else
                   "运行许可已授予" if s.get("armed") else "未获运行许可" if s else "运行许可 —",
                   "on" if not disabled and s.get("armed") else "off")
        pwm = bits is not None and bits & 8
        title = (f"PWM 请求 {int(bool(e['target'] & 4))} · 回读 " if "target" in e else "PWM ")
        show_value(self.pwm, title + ("未知" if bits is None else "输出" if pwm else "未输出"), "on" if pwm else "off")
        clear, status = self.quick[Action.CLEAR]
        clear.setVisible(not w.e4.active)
        status.setVisible(not w.e4.active)
        self.ctrl.setText("反馈使能（CTRL_EN）" if w.e4.active else "开启反馈")
        clear.setText("控制器清故障" if w.identity.get("mbdl4_control") or not w.identity else "清除故障")
        clear.setToolTip(("解除控制器输出禁止，保留首故障记录。驱动板复位需单独操作。" if w.e4.active else "控制器清除故障")
                         + (" · 保护阈值未配置" if disabled else ""))
        show_value(status, "已确认" if s.get("clear_confirmed") else "可申请" if clear.isEnabled() else "—")
        self.reset.setVisible(w.e4.active or not w.identity)
        self.quick[Action.CAUSE_CLEARED][1].setVisible(w.e4.active or not w.identity)
        self.reset.setToolTip("驱动板复位（F_Reset） · 核实动力隔离和故障原因后仅请求一次")
        show_value(self.quick[Action.CAUSE_CLEARED][1],
                   "待确认" if w.e4.pending and w.e4.pending[0] == Action.CAUSE_CLEARED else
                   "可复位" if self.reset.isEnabled() else "低脉冲" if bits is not None and bits & 64 else
                   "PL 已响应" if e.get("flags", 0) & 4096 and e.get("state") == 1 else "—",
                   "wait" if self.reset.isEnabled() or w.e4.pending and w.e4.pending[0] == Action.CAUSE_CLEARED else "off")
        self.ctrl.setVisible(w.is_an706() or not w.identity)
        self.quick[None][1].setVisible(not self.ctrl.isHidden())
        self.ctrl.setToolTip("申请开启共享缓冲和编码器反馈 · STOP 撤销 · 无独立电平回读")
        show_value(self.quick[None][1], "请求 " + ("—" if ctrl is None else "开" if ctrl else "关"),
                   "on" if ctrl else "off")
        for op, mask, title in ((Action.RELAY, 1, "RELCON"), (Action.ENABLE, 2, "ENCON")):
            btn, result = self.quick[op]
            diagnostic = mask == 2 and (w.e4.active or not w.identity)
            btn.setVisible(not diagnostic and (not w.identity or bool(w.identity.get("mbdl4_control") or w.identity.get("t11_preview"))))
            if not w.identity or w.identity.get("mbdl4_control"):
                btn.setText(("继电器（RELCON）吸合" if mask == 1 else "驱动使能（ENCON）") if w.e4.active
                            else "请求继电器吸合" if mask == 1 else "请求驱动使能")
            result.setVisible(diagnostic or not btn.isHidden())
            request = "—"
            if "target" in e:
                request = "开" if e["target"] & mask else "关"
            elif mask == 1:
                request = {"是*": "开*", "否*": "关*"}.get(relay_request, "—")
            logic = "—" if bits is None else "开" if bits & mask else "关"
            text = ("ENCON · " if diagnostic else "") + f"请求{request} · 逻辑{logic}"
            show_value(result, text, "on" if logic == "开" else "wait" if request == "开" else "off")
            detail = f"{title}  " + text + " · 触点与驱动实物未测" + (" · * 诊断快照" if "*" in request else "")
            if not btn.isEnabled():
                detail += "\n" + ("保护未配置，禁止驱动" if disabled else "须满足运行许可和当前阶段条件")
            result.setToolTip(detail)
            btn.setToolTip(detail)
