"""One accepted mode selection, separate from drafts and later running commands."""

from dataclasses import dataclass

from scripts.motor_control_client import Action, Mode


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
