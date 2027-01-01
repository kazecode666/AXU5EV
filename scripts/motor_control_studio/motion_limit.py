"""One speed-limit draft and one controller readback shared by both E4 pages."""

from math import isfinite

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from scripts.motor_control_client import Action
from .panels import button, label
from .style import set_alert


def number(edit, low, high):
    """Read the whole draft. Never send a QSpinBox's last acceptable prefix."""
    try:
        value = float(edit.text().strip())
    except ValueError:
        value = None
    if value is None or not isfinite(value) or not low <= value <= high:
        raise ValueError(f"{edit.accessibleName()} 请填 {low:g} 至 {high:g}")
    return value


class MotionLimit(QWidget):
    def __init__(self, w, source=None):
        super().__init__()
        self.w = w
        self.source = source or self
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.setSpacing(3)
        row = QHBoxLayout()
        row.addWidget(QLabel("上限申请"))
        self.request = QLineEdit("20", alignment=Qt.AlignmentFlag.AlignRight)
        self.request.setAccessibleName("运行上限 (mm/s)")
        self.request.setToolTip("1 至 30 mm/s · 应用上限不会启动运动")
        self.request.setMinimumWidth(50)
        row.addWidget(self.request, 1)
        row.addWidget(QLabel("mm/s"))
        self.apply = button("应用上限", self.submit)
        row.addWidget(self.apply)
        layout.addLayout(row)
        self.result = label("", "detail")
        layout.addWidget(self.result)
        if source is None:
            w.actions[Action.LIMIT] = self.apply
            self.reset()
        else:
            self.request.textChanged.connect(source.request.setText)
            source.request.textChanged.connect(self.request.setText)

    def reset(self):
        self.request.setText("20")
        self.requested = self.effective = None
        self.error = ""

    def submit(self):
        w = self.w
        if w.identity.get("e4_schema") not in (8, 9, 10) or not w.actions[Action.LIMIT].isEnabled():
            return
        try:
            value = number(self.request, 1, 30)
        except ValueError as err:
            self.source.error = str(err)
            self.refresh(w.fresh_status(), w.e4.fresh_sample())
            return
        self.source.error = ""
        self.source.requested = value
        w.send_action(Action.LIMIT, values={"speed_mm_s": value})

    def refresh(self, status, sample):
        master = self.source
        active = self.w.identity.get("e4_schema") in (8, 9, 10)
        if master is not self:
            self.apply.setEnabled(active and master.apply.isEnabled())
        e = status.get("e4", {})
        value = sample.get("v_limit") if active else None
        if value is not None:
            master.effective = value
            if value == master.requested:
                master.requested = None
        reading = ("生效" if value is not None else "上次") + f" {master.effective:g} mm/s" if master.effective else "生效值待回读"
        if master.error:
            note = master.error
        elif master.requested is not None and master.requested != value:
            note = f"已申请 {master.requested:g}，待采样确认"
        elif e.get("v_transition"):
            note = "斜坡减速中"
        elif e.get("ptp", {}).get("phase") in (1, 2):
            note = "任务结束后可调整"
        elif not master.apply.isEnabled():
            note = "当前不可调限"
        else:
            note = "范围 1～30"
        self.result.setText(reading + " · " + note)
        set_alert(self.result, bool(master.error))
