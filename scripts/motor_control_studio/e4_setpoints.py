"""E4 control deck. User edits, accepted commands and sampled response are separate."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QFrame, QLabel, QSizePolicy, QWidget

from scripts.motor_control_client import Mode
from .charts import SPEED_RESPONSE
from .monitor import LIVE
from .motion_limit import MotionLimit
from .loop_tuning import LoopTuning, SPEED
from .panels import button, label
from .selection import FIELDS, MODES, Phase, adopted
from .style import set_alert
from .telemetry import display_value


# Stable chart groups, including the existing d/q split and position error.
PLOTS = {Mode.VOLTAGE: (4, 1, 6), Mode.CURRENT: (1, 12, 4), Mode.ALIGNMENT: (1, 0, 3),
         Mode.SPEED: SPEED_RESPONSE, Mode.POSITION: (2, 14, 3)}


def sample_number(sample, key):
    value = display_value(sample, LIVE[key][2]) if key in LIVE and sample else None
    return "—" if value is None else f"{value:.4f}"


def displayed(value):
    return "—" if value is None else f"{value:.5f}".rstrip("0").rstrip(".") or "0"


class Setpoints:
    def __init__(self, w):
        self.w = w
        self.grid = QWidget()
        choices = QGridLayout(self.grid)
        choices.setContentsMargins(0, 0, 0, 0)
        choices.setSpacing(3)
        self.buttons = {}
        for n, mode in enumerate(PLOTS):
            item = button(MODES[mode], lambda checked, m=mode: self.pick(m))
            item.setCheckable(True)
            item.setStyleSheet("QPushButton {padding: 4px 2px;} QPushButton:checked "
                               "{background: #def4ef; border-color: #46a694; color: #00675f; font-weight:600;}")
            choices.addWidget(item, *divmod(n, 3))
            self.buttons[mode] = item
        self.wave = button("模式波形", self.plot, "link")
        self.wave.setToolTip("恢复当前模式的给定、参考和反馈组合。可在波形区增减信号。")
        choices.addWidget(self.wave, 1, 2)
        self.limits = label("", "detail")
        layout = w.mode_box.layout()
        layout.insertWidget(0, self.grid)
        layout.insertWidget(2, self.limits)
        self.meter = QFrame(objectName="instrument")
        grid = QGridLayout(self.meter)
        grid.setContentsMargins(7, 4, 7, 4)
        grid.setSpacing(2)
        self.cells = []
        for i in range(3):
            row = []
            for j in range(3):
                cell = QLabel(objectName="metricName" if i == 0 else "actualValue" if j == 2 else "refValue")
                cell.setAlignment(Qt.AlignmentFlag.AlignCenter)
                cell.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
                cell.setStyleSheet("font-size:13px;")
                grid.addWidget(cell, i, j)
                grid.setColumnStretch(j, 1)
                row.append(cell)
            self.cells.append(row)
        layout.insertWidget(5, self.meter)
        self.limit = MotionLimit(w)
        layout.addWidget(self.limit)
        self.tuning = LoopTuning(w, SPEED)
        layout.addWidget(self.tuning)
        self.limit.hide()
        self.grid.hide()
        self.limits.hide()
        self.meter.hide()

    def pick(self, mode):
        w = self.w
        if mode != w.mode.currentData():
            # Switching a draft is local. Do not carry an id or a test angle
            # into a different frame of reference.
            w.edits.reset()
            w.edits.invalid.clear()
            for field, spin in w.refs.items():
                w.edits.baseline[field] = 0.
                spin.setValue(0)
            w.mode.setCurrentIndex(w.mode.findData(mode))
            # The position page has its own preview. Rebuilding the hidden
            # scope here can age the feedback before SELECT and lose its view.
            if w.tabs.currentWidget() is w.live:
                self.plot()
        self.buttons[mode].setChecked(True)

    def plot(self):
        mode = self.w.mode.currentData()
        if mode in PLOTS:
            self.w.charts.choose(PLOTS[mode])

    def show_response(self, sample, mode, phase):
        self.meter.setVisible(phase in (6, 7, 9, 10) and mode in PLOTS)
        if self.meter.isHidden():
            return
        target = adopted(sample, mode)
        def read(key):
            return sample_number(sample, key)
        if mode == Mode.VOLTAGE:
            rows = (("采用 V", "限幅后 V", "反馈 Apeak"),
                    ("ud " + displayed(target.get("ud_v")), read("ud_v"), "id " + read("id_a")),
                    ("uq " + displayed(target.get("uq_v")), read("uq_v"), "iq " + read("iq_a")))
        elif mode == Mode.SPEED:
            rows = (("目标 mm/s", "v_ref", "v"), (displayed(target.get("speed_mm_s")),
                    read("speed_ref_mm_s"), read("speed_mm_s")), ("iq_ref / iq", read("iq_ref_a"), read("iq_a")))
        elif mode == Mode.POSITION:
            rows = (("目标 mm", "x_ref", "x_rel"), (displayed(target.get("position_mm")),
                    read("position_ref_mm"), read("position_mm")), ("v_ref / v", read("speed_ref_mm_s"), read("speed_mm_s")))
        elif mode == Mode.ALIGNMENT:
            rows = (("对齐 Apeak", "参考", "反馈"),
                    ("id", read("id_ref_a"), read("id_a")),
                    ("iq", read("iq_ref_a"), read("iq_a")))
        else:
            rows = (("采用 Apeak", "参考 Apeak", "反馈 Apeak"),
                    ("id " + displayed(target.get("id_a")), read("id_ref_a"), read("id_a")),
                    ("iq " + displayed(target.get("iq_a")), read("iq_ref_a"), read("iq_a")))
        for line, values in zip(self.cells, rows):
            for cell, text in zip(line, values):
                if cell.text() != text:
                    cell.setText(text)
                    cell.setToolTip(text)

    def refresh(self, status, sample, mode, phase, same, editable, outside=False):
        w = self.w
        self.grid.setVisible(w.e4.active)
        self.limit.setVisible(w.identity.get("e4_schema") in (8, 9, 10) and mode in (Mode.SPEED, Mode.POSITION))
        self.limit.refresh(status, sample)
        self.tuning.refresh(sample)
        if not w.e4.active:
            self.limits.hide()
            self.meter.hide()
            return
        for choice, item in self.buttons.items():
            item.setChecked(mode == choice)
            item.setEnabled(editable)
        self.wave.setEnabled(mode in PLOTS)
        aligned = bool(status.get("e4", {}).get("flags", 0) & 128)
        self.show_response(sample, mode, phase)
        fields = w.reference_fields(mode)
        fixed = "固定试验角 ±π rad · dq 未定位磁极"
        info = {Mode.IDLE: "请选择控制模式。切换后须手动启动。",
                Mode.VOLTAGE: "每轴 ±0.5 V · 矢量限 0.9 Udc/√3\n" + fixed,
                Mode.CURRENT: "id ±0.5 · iq ±1.2 Apeak\n" + ("角度来自 QEP" if aligned else "伺服使能先对齐 · 调试可选" + fixed),
                Mode.ALIGNMENT: ("手动启动四方向微动辨识，通过校验后卸流。"
                                 if w.identity.get("e4_schema") == 10 else "手动启动后升流、保持、切角、卸流。"),
                Mode.SPEED: "速度目标受生效上限约束 · id ±0.5 Apeak",
                Mode.POSITION: "相对本轮行程零点 ±110 mm\nid ±0.5 Apeak · 就绪后再发目标"}
        description = info[mode]
        self.limits.setToolTip(info[mode] + ("\n开环指令矢量最大 0.707 V。显示的是指令电压，非端电压实测值。"
                                         if mode == Mode.VOLTAGE else ""))
        self.limits.show()
        if mode in (Mode.CURRENT, Mode.VOLTAGE) and phase == 9:
            target = adopted(sample, mode)
            source = ("试验角 ±π · 采用 " + displayed(target["fine_phase_rad"]) + " rad"
                      if "fine_phase_rad" in target else "角度来自 QEP"
                      if target and sample.get("fixed_angle") is False else "角度来源待回读")
            description = info[mode].split("\n")[0] + "\n" + source
        elif phase == 11:
            description = "已停止输出申请 · 请核对首次故障和当前回读。"
        elif mode in (Mode.SPEED, Mode.POSITION) and not aligned:
            description += "\n伺服使能时先对齐再接管。"
        elif mode == Mode.ALIGNMENT and aligned:
            description = "本轮已对齐，可选择运动模式。"
        self.limits.setText(description)
        selected = status.get("selected_mode")
        chosen = bool(status.get("selection_confirmed"))
        active = sample.get("adopted_mode") if sample.get("adopted_revision") else None
        w.actual.setText(("故障停机" if phase == 11 else "退出中" if phase == 10 else "运行 " + MODES.get(active, "待回读")
                          if phase in (7, 9) and status["e4"]["target"] == 7 and status.get("drive_status", 0) & 127 == 63
                          else "已选 " + MODES.get(selected, "未知") if chosen else "未启动" if status else "状态未知"))
        w.actual.setToolTip("按控制器选择回执与当前采样判断，PWM 状态见顶栏")
        edits = w.edits
        # A pending MOVE is already sent, but is not yet the undo baseline.
        prior = edits.attempt if edits.phase == Phase.WAITING else edits.baseline
        dirty = any(w.refs[k].draft_value() != prior.get(k, edits.baseline[k]) for k in fields)
        incomplete = edits.invalid.intersection(fields)
        expected = fields if phase == 9 else ()
        if incomplete:
            text = "输入不完整或越界，请重新输入 " + "、".join(FIELDS[k][0] for k in sorted(incomplete))
        elif mode == Mode.SPEED and abs(w.refs["speed_mm_s"].draft_value()) > status.get("e4", {}).get("v_limit", float("inf")):
            text = "目标速度超出已生效上限，请调整给定或先应用新的运行上限。"
        elif outside:
            spin = w.refs["position_mm"]
            value = spin.draft_value()
            name = "保持位置" if value == edits.baseline["position_mm"] else "目标位置"
            text = f"{name} {value:+} mm 超出目标范围，请输入 ±{spin.target_limit():g} mm 内的返回目标。"
        elif edits.phase == Phase.REJECTED:
            text = f"未采用 · {edits.detail}。仍生效值见采用栏。"
        elif edits.phase == Phase.UNKNOWN:
            text = edits.detail or "未核实采用值，请核对采样与 PWM。"
        elif edits.phase in (Phase.SENDING, Phase.SELECTED):
            text = "已发送 · 等待控制器确认"
        elif dirty or chosen and not same and phase not in (7, 9, 10):
            text = "草稿未发送 · " + ("点击更新给定" if phase == 9 else
                                      "伺服使能时采用草稿" if w.e4.stepped.isChecked() or mode == Mode.VOLTAGE
                                      else "伺服使能后再更新")
        elif edits.phase == Phase.WAITING:
            text = "请求已受理，等待采样确认采用值"
        elif edits.phase == Phase.APPLIED:
            text = "已采用 · 请对照反馈" if expected else "已采用"
            if (sample.get("pwm_receipt") and sample.get("groups", 0) & 8 and
                    any(sample.get(f"u{k}_raw_v") is not None and sample.get(f"u{k}_v") is not None and
                        sample[f"u{k}_raw_v"] != sample[f"u{k}_v"] for k in "dq")):
                text += " · 电压已限幅"
        elif same and chosen:
            text = "模式与给定已确认 · PWM 见顶栏回读"
        else:
            text = "草稿 · 尚未应用" if mode != Mode.IDLE else ""
        w.stage.setText(text)
        w.stage.setVisible(bool(text))
        set_alert(w.stage, outside or bool(incomplete) or edits.phase in (Phase.REJECTED, Phase.UNKNOWN))
