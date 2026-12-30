"""One accepted mode selection, separate from drafts and later running commands."""

from dataclasses import dataclass
from enum import Enum
from math import isclose

from scripts.motor_control_client import Action, Mode
from .telemetry import REFERENCE_FIELDS, SERIES, display_value


MODES = {
    Mode.IDLE: "停止", Mode.CURRENT: "电流闭环", Mode.SPEED: "速度闭环",
    Mode.POSITION: "位置闭环", Mode.ALIGNMENT: "初始对齐", Mode.VOLTAGE: "电压开环",
}
REFERENCES = {
    Mode.IDLE: (), Mode.ALIGNMENT: (), Mode.CURRENT: ("id_a", "iq_a"),
    Mode.SPEED: ("speed_mm_s", "id_a"), Mode.POSITION: ("position_mm", "id_a"),
    Mode.VOLTAGE: ("ud_v", "uq_v", "fine_phase_rad"),
}
FIELDS = {"position_mm": ("x_ref", "mm"), "speed_mm_s": ("v_ref", "mm/s"),
          "id_a": ("id_ref", "Apeak"), "iq_a": ("iq_ref", "Apeak"),
          "ud_v": ("ud_ref", "V"), "uq_v": ("uq_ref", "V"), "fine_phase_rad": ("试验角", "rad")}
REFERENCE_LABELS = {key: f"{name} ({unit})" for key, (name, unit) in FIELDS.items()}
E4_EDIT = {"ud_ref_v": "ud_v", "uq_ref_v": "uq_v", "electrical_angle_rad": "fine_phase_rad"}
ADOPTED = {"position_mm": "adopted_position_mm", "speed_mm_s": "adopted_speed_mm_s",
           "id_a": "adopted_id_a", "iq_a": "adopted_iq_a", "ud_v": "adopted_ud_v",
           "uq_v": "adopted_uq_v", "fine_phase_rad": "adopted_angle_rad"}


def reference_fields(mode, fixed=False):
    return (*REFERENCES[mode], "fine_phase_rad") if fixed and mode == Mode.CURRENT else REFERENCES[mode]


def adopted(sample, mode):
    """The current P0 receipt identifies the actual reference, independently of a newer request."""
    if (not sample.get("adopted_revision") or sample.get("adopted_mode") != mode
            or not sample.get("groups", 0) & 1):
        return {}
    return {field: sample[ADOPTED[field]] for field in reference_fields(mode, sample.get("fixed_angle"))
            if sample.get(ADOPTED[field]) is not None}


class Phase(Enum):
    IDLE = ""
    SENDING = "等待回执"
    SELECTED = "待确认"
    CONFIRMED = "已确认"
    WAITING = "等待回读"
    APPLIED = "已生效"
    REJECTED = "拒绝"
    UNKNOWN = "回读待核对"


REF_KEYS = {field: key for key, field in (REFERENCE_FIELDS | E4_EDIT).items()}
REF_LINES = {line[1]: line for line in SERIES if line[1] in REFERENCE_FIELDS}


class Edits:
    """Local edit baseline and command lifecycle. Neither authorizes an operation."""

    def __init__(self):
        self.baseline = dict.fromkeys(REF_KEYS, 0.)
        self.invalid = set()
        self.edited_since_submit = set()
        self.reset()

    def reset(self):
        self.phase = Phase.IDLE
        self.mode = self.revision = None
        self.awaiting_hold = False
        self.attempt = {}
        self.detail = ""
        self.applied = set()

    def begin(self, mode, values):
        self.reset()
        self.mode = mode
        self.attempt = dict(values)
        self.phase = Phase.SENDING

    def reply(self, action, reply, mode, sent, decision):
        if action == Action.PTP:
            action = Action.SETPOINT
            sent = {k: sent[k] for k in REFERENCES[Mode.POSITION]}
        if action in (Action.SELECT, Action.SETPOINT):
            self.begin(mode, sent)
            position_update = "e4" in reply and action == Action.SETPOINT and mode == Mode.POSITION
            if reply["decision"]:
                self.phase, self.detail = Phase.REJECTED, decision
                if position_update:
                    self.detail += f" · {format_values(self.attempt)}"
                    return self.attempt
                return
            self.revision = reply["accepted_revision"]
            if not self.revision:
                self.phase = Phase.UNKNOWN
                return
            # E4 MOVE can still reject both position and id_ref after acceptance.
            if not position_update:
                self.baseline.update(sent)
            self.phase = Phase.SELECTED if action == Action.SELECT else Phase.WAITING
        elif action == Action.CONFIRM and self.revision:
            if reply["decision"]:
                self.phase, self.detail = Phase.REJECTED, decision
            elif self.revision == reply.get("confirmed_revision"):
                self.phase = Phase.CONFIRMED
                self.detail = ""
        elif action in (Action.SERVO, Action.HALT) and not reply["decision"]:
            self.begin(mode, {k: 0. for k in REFERENCES[mode] if k != "position_mm"})
            self.awaiting_hold = mode == Mode.POSITION
            self.phase = Phase.WAITING
        elif action in (Action.START, Action.ALIGN_START) and not reply["decision"]:
            if self.revision and self.revision == reply.get("confirmed_revision"):
                self.revision = reply["accepted_revision"]
                self.phase = Phase.WAITING
                if "e4" in reply and self.mode == Mode.POSITION:
                    # Zero at SELECT is a protocol placeholder, never a MOVE.
                    self.attempt.pop("position_mm", None)
                    self.awaiting_hold = True
        elif action in (Action.PAUSE, Action.PWM_OFF, Action.REFERENCE, Action.STOP) and not reply["decision"]:
            self.reset()

    def follow_controller(self, state, sample):
        """Only P0 can change the baseline on an automatic leg or a lowered speed cap."""
        mode = state.get("selected_mode")
        revision = sample.get("adopted_revision")
        if (not revision or revision != state.get("dispatched_revision") or mode != self.mode
                or not state.get("selection_confirmed") or state["e4"]["state"] != 9
                or self.phase in (Phase.IDLE, Phase.SENDING, Phase.REJECTED) or self.awaiting_hold):
            return
        values = adopted(sample, mode)
        if mode == Mode.POSITION and sample.get("ptp_phase") in (1, 2, 3, 4):
            key = "position_mm"
        elif mode == Mode.SPEED and revision != self.revision:
            key = "speed_mm_s"
        else:
            return
        if key not in values or (revision == self.revision and self.attempt.get(key) == values[key]):
            return
        old = self.attempt.get(key)
        self.revision, self.phase = revision, Phase.WAITING
        self.attempt[key] = self.baseline[key] = values[key]
        return key, old

    def readback(self, state, sample, e4=False):
        self.applied.clear()
        if (e4 and self.phase == Phase.WAITING and not self.revision
                and state.get("e4", {}).get("state") in (7, 9) and sample.get("adopted_mode") == self.mode
                and sample.get("adopted_revision") == state.get("dispatched_revision")):
            self.revision = sample.get("adopted_revision")
        if self.phase not in (Phase.WAITING, Phase.APPLIED, Phase.UNKNOWN) or not self.revision:
            return
        if e4:
            # An accepted transaction, the next reference and a measured response
            # are distinct. The speed ramp need not equal the requested target.
            values = adopted(sample, self.mode)
            if (self.mode == Mode.POSITION and sample.get("host_receipt_revision") == self.revision
                    and sample.get("host_status") in (3, 4, 6, 7)):
                self.phase = Phase.REJECTED
                self.detail = f"位置控制器拒绝 {format_values(self.attempt)}，原给定仍生效"
                return self.attempt
            matched = (self.revision == state.get("dispatched_revision") == sample.get("adopted_revision")
                       and self.mode == state.get("selected_mode") == sample.get("adopted_mode")
                       and state.get("selection_confirmed") and sample.get("groups", 0) & 1)
            if matched:
                if self.awaiting_hold and "position_mm" not in values:
                    self.phase = Phase.WAITING
                    return
                self.applied = {k for k, value in self.attempt.items() if k in values and
                                isclose(value, values[k], rel_tol=1e-6, abs_tol=1e-6)}
                self.phase = Phase.APPLIED if self.applied == self.attempt.keys() else Phase.UNKNOWN
                if self.mode == Mode.POSITION and self.phase == Phase.APPLIED and not self.awaiting_hold:
                    self.baseline.update(values)
            elif self.phase == Phase.APPLIED:
                self.phase = Phase.UNKNOWN
            return
        matched = (self.revision == state.get("dispatched_revision") == sample.get("command_revision")
                   and self.mode == state.get("selected_mode") == sample.get("mode")
                   and state.get("selection_confirmed") and sample.get("groups", 0) & 1
                   and sample.get("reference_permitted") is True)
        if matched:
            for field, expected in self.attempt.items():
                actual = display_value(sample, REF_LINES[REF_KEYS[field]])
                if actual is not None and isclose(expected, actual, rel_tol=1e-6, abs_tol=1e-7):
                    self.applied.add(field)
        primary = {Mode.SPEED: {"speed_mm_s"}, Mode.POSITION: {"position_mm"},
                   Mode.CURRENT: {"id_a", "iq_a"}, Mode.ALIGNMENT: set()}
        if matched and self.mode in primary and primary[self.mode] <= self.applied:
            self.phase = Phase.APPLIED
        elif self.phase == Phase.APPLIED:
            self.phase = Phase.UNKNOWN

    def field_phase(self, field):
        if field not in self.attempt:
            return Phase.IDLE
        if self.phase == Phase.APPLIED and field not in self.applied:
            return Phase.WAITING
        return self.phase


def format_values(values):
    parts = []
    for key, value in values.items():
        name, unit = FIELDS[key]
        number = f"{value:+.6f}".rstrip("0").rstrip(".") if value else "0"
        parts.append(f"{name} {number} {unit}")
    return "  ·  ".join(parts)


@dataclass(frozen=True)
class Selection:
    mode: Mode
    revision: int
    values: dict | None

    @classmethod
    def from_reply(cls, action, reply, mode, revision, sent, previous):
        accepted = reply["accepted_revision"]
        if (not accepted or accepted != reply.get("selected_revision") or mode != reply.get("selected_mode")):
            return None
        # A legacy fine-phase change inherits the prior selection's setpoints.
        if action == Action.FINE_PHASE:
            if not previous or (previous.mode, previous.revision) != (mode, revision):
                return None
            sent = previous.values
        fixed = mode == Mode.CURRENT and "fine_phase_rad" in (sent or {})
        if sent is None or set(sent) != set(reference_fields(mode, fixed)):
            return None
        return cls(mode, accepted, dict(sent))

    @classmethod
    def confirmed(cls, status, accepted):
        """Only the controller can confirm a revision. It does not echo its values."""
        revision = status.get("confirmed_revision")
        mode = status.get("selected_mode")
        if not (status.get("selection_confirmed") and revision and
                revision == status.get("selected_revision") and mode in MODES):
            return None
        if accepted and (accepted.mode, accepted.revision) == (mode, revision):
            return accepted
        return cls(Mode(mode), revision, None)

    def prompt(self, draft_mode, draft, *, hold=False):
        lines = [f"已确认  {MODES[self.mode]}  ·  等待手动启动"]
        if self.values is None:
            lines.append("给定数值未知 · 本次连接没有匹配的提交记录")
        elif hold and self.mode == Mode.POSITION:
            lines.append("启动时 x_ref 取当前位置并保持，就绪后另行提交目标。")
            lines.append(format_values({"id_a": self.values["id_a"]}))
        elif self.values:
            lines.append(format_values(self.values) + "（本机提交）")
        else:
            lines.append("使用控制器对齐参数")
        if self.mode != draft_mode or self.values != draft:
            lines.append(f"\n草稿 · 未提交  {MODES[draft_mode]}")
            if draft:
                lines.append(format_values(draft))
        return "\n".join(lines)

    def snapshot(self):
        return {
            "已确认模式": MODES[self.mode],
            "已确认版本": self.revision,
            "来源": "本机提交且设备已确认" if self.values is not None else "仅版本可核对，给定值未知",
            "给定": {REFERENCE_LABELS[k]: (self.values or {}).get(k) for k in self.values or REFERENCES[self.mode]},
        }
