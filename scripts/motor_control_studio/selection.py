"""One accepted mode selection, separate from drafts and later running commands."""

from dataclasses import dataclass
from enum import Enum
from math import isclose

from scripts.motor_control_client import Action, Mode
from .telemetry import REFERENCE_FIELDS, SERIES, display_value


MODES = {
    Mode.IDLE: "IDLE · 停止", Mode.CURRENT: "CURRENT · 电流测试", Mode.SPEED: "SPEED · 速度控制",
    Mode.POSITION: "POSITION · 位置控制", Mode.ALIGNMENT: "ALIGNMENT · 自动对齐",
}
REFERENCES = {
    Mode.IDLE: (), Mode.ALIGNMENT: (), Mode.CURRENT: ("id_a", "iq_a"),
    Mode.SPEED: ("speed_mm_s", "id_a"), Mode.POSITION: ("position_mm", "id_a"),
}
FIELDS = {"position_mm": ("位置", "mm"), "speed_mm_s": ("速度", "mm/s"),
          "id_a": ("Id", "A"), "iq_a": ("Iq", "A"), "fine_phase_rad": ("微调角", "rad")}
REFERENCE_LABELS = {key: f"{name} ({unit})" for key, (name, unit) in FIELDS.items()}


class Phase(Enum):
    IDLE = ""
    SENDING = "等待回执"
    SELECTED = "待确认"
    CONFIRMED = "已确认"
    WAITING = "等待回读"
    APPLIED = "已生效"
    REJECTED = "拒绝"
    UNKNOWN = "回读待核对"


REF_KEYS = {field: key for key, field in REFERENCE_FIELDS.items()}
REF_LINES = {line[1]: line for line in SERIES if line[1] in REFERENCE_FIELDS}


class Edits:
    """Local edit baseline and command lifecycle. Neither authorizes an operation."""

    def __init__(self):
        self.baseline = dict.fromkeys(REF_KEYS, 0.)
        self.reset()

    def reset(self):
        self.phase = Phase.IDLE
        self.mode = self.revision = None
        self.attempt = {}
        self.detail = ""
        self.applied = set()

    def begin(self, mode, values):
        self.reset()
        self.mode = mode
        self.attempt = dict(values)
        self.phase = Phase.SENDING

    def reply(self, action, reply, mode, sent, decision):
        if action in (Action.SELECT, Action.SETPOINT):
            self.begin(mode, sent)
            if reply["decision"]:
                self.phase, self.detail = Phase.REJECTED, decision
                return
            self.revision = reply["accepted_revision"]
            if not self.revision:
                self.phase = Phase.UNKNOWN
                return
            self.baseline.update(sent)
            self.phase = Phase.SELECTED if action == Action.SELECT else Phase.WAITING
        elif action == Action.CONFIRM and self.revision:
            if reply["decision"]:
                self.phase, self.detail = Phase.REJECTED, decision
            elif self.revision == reply.get("confirmed_revision"):
                self.phase = Phase.CONFIRMED
                self.detail = ""
        elif action in (Action.START, Action.ALIGN_START) and not reply["decision"]:
            if self.revision and self.revision == reply.get("confirmed_revision"):
                self.revision = reply["accepted_revision"]
                self.phase = Phase.WAITING
        elif action in (Action.PAUSE, Action.REFERENCE, Action.STOP) and not reply["decision"]:
            self.reset()

    def readback(self, state, sample):
        self.applied.clear()
        if self.phase not in (Phase.WAITING, Phase.APPLIED, Phase.UNKNOWN) or not self.revision:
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
        if sent is None or set(sent) != set(REFERENCES[mode]):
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

    def prompt(self, draft_mode, draft):
        lines = [f"本次采用  {MODES[self.mode]}  ·  已确认版本 #{self.revision}"]
        if self.values is None:
            lines.append("给定数值未知 · 本次连接没有匹配的提交记录")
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
            "给定": {REFERENCE_LABELS[k]: (self.values or {}).get(k) for k in REFERENCES[self.mode]},
        }
