"""Manual E4 parameter drafts. A receipt and a triggered model readback are distinct."""
from decimal import Decimal, DecimalException

from PySide6.QtCore import Qt
from PySide6.QtGui import QValidator
from PySide6.QtWidgets import QAbstractSpinBox, QCheckBox, QGridLayout, QLabel, QWidget

from scripts.motor_control_client import Action, Mode, validate_tuning
from .panels import button, label
from .style import set_alert

SPEED = Action.SPEED_CONFIG
POSITION = Action.POSITION_CONFIG
# Key, caption, build default and arrow increment. Text input does not use the increment.
FIELDS = {
    SPEED: (("kp_asr", "Kp  A/(mm/s)", .03, ".001"), ("ki_asr", "Ki  A/mm", .05, ".001"),
            ("iq_int_limit", "±L  Apeak", .2, ".01"), ("assist", "单次起步", 0, None),
            ("amplitude", "幅值  Apeak", 0, ".01")),
    POSITION: (("kp_pos", "Kp  1/s", 5, ".1"),)
}


def compact(value):
    return str(float(value)).removesuffix(".0")


class GainEdit(QAbstractSpinBox):
    """Native line editor, with no decimal cap, range clipping or focus-out fallback."""
    def __init__(self, step):
        super().__init__()
        self.step = Decimal(step)
        self.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.setMinimumWidth(94)
        self.setStyleSheet("GainEdit {background:#f8fafc; border:1px solid #d7e2ea;"
                           "border-radius:5px; padding:2px 16px 2px 2px; min-height:21px;}"
                           "GainEdit:focus {border-color:#41b2a6; background:#f0fbf9;}")
        self.editingFinished.connect(self.trim)
        self.setToolTip(f"输入或粘贴原值 · 方向键每步 {step}")

    def trim(self):
        text = self.lineEdit().text()
        if text.count(".") == 1 and text.lstrip("+-").replace(".", "").isdigit():
            self.lineEdit().setText(text.rstrip("0").removesuffix(".") or "0")

    def validate(self, text, pos):
        return QValidator.State.Acceptable, text, pos

    def stepEnabled(self):
        return self.StepEnabledFlag.StepUpEnabled | self.StepEnabledFlag.StepDownEnabled

    def stepBy(self, steps):
        edit = self.lineEdit()
        try:
            result = Decimal(edit.text()) + self.step * steps
        except DecimalException:
            return
        if result.is_finite():
            edit.setText(str(result.normalize()))
            edit.textEdited.emit(edit.text())

    def wheelEvent(self, event):
        event.ignore()


class LoopTuning(QWidget):
    def __init__(self, w, action):
        super().__init__()
        self.w, self.action = w, action
        self.group = "speed" if action == SPEED else "position"
        self.fields = FIELDS[action]
        self.inputs, self.actual = {}, {}
        grid = QGridLayout(self)
        grid.setContentsMargins(1, 3, 1, 3)
        grid.setSpacing(3)
        grid.addWidget(QLabel("速度环" if action == SPEED else "位置环", objectName="sectionTitle"), 0, 0)
        grid.addWidget(QLabel("草稿"), 0, 1)
        grid.addWidget(QLabel("控制器采用"), 0, 2)
        for n, (key, title, initial, step) in enumerate(self.fields, 1):
            edit = GainEdit(step) if step else QCheckBox("开启")
            edit.setAccessibleName(title)
            if step:
                edit.lineEdit().setText(compact(initial))
                edit.lineEdit().textEdited.connect(self.edited)
            else:
                edit.clicked.connect(self.edited)
            self.inputs[key] = edit
            value = self.actual[key] = QLabel("—")
            value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            value.setMaximumWidth(116)
            grid.addWidget(QLabel(title), n, 0)
            grid.addWidget(edit, n, 1)
            grid.addWidget(value, n, 2)
        self.apply = button("应用参数", self.submit)
        self.restore = button("恢复构建默认值", lambda: self.submit(defaults=True), "link")
        grid.addWidget(self.apply, n+1, 0)
        grid.addWidget(self.restore, n+1, 1, 1, 2)
        self.status = label("", "detail")
        grid.addWidget(self.status, n+2, 0, 1, 3)
        self.note, self.pending, self.dirty, self.loaded = "", None, False, False
        self.hide()

    def edited(self):
        self.dirty = True

    def populate(self, values):
        for edit, value in zip(self.inputs.values(), values):
            if isinstance(edit, GainEdit):
                edit.lineEdit().setText(compact(value))
            else:
                edit.setChecked(bool(value))
        self.dirty = False

    def available(self):
        return (self.w.identity.get("e4_schema") == 9 and not self.w.identity.get("read_only")
                and not self.w.disconnecting and self.w.worker is not None)

    def submit(self, checked=False, *, defaults=False):
        if not self.available() or self.pending is not None:
            return
        try:
            values = [f[2] for f in self.fields] if defaults else [
                int(edit.isChecked()) if isinstance(edit, QCheckBox) else float(edit.lineEdit().text())
                for edit in self.inputs.values()]
            validate_tuning(self.action, values)
        except ValueError as error:
            self.note = "拒绝 · " + ("请完整填写数字" if "float" in str(error) else str(error))
            self.refresh(self.w.latest or {})
            return
        if defaults:
            self.populate(values)
        self.pending, self.note = (), "已申请，等待受理"
        self.refresh(self.w.latest or {})
        self.w.send("command", self.action, Mode.IDLE, 0, {"tuning": values})

    def interrupt(self):
        self.note = "未确认 · 请核对回读" if self.pending is not None else ""
        self.pending, self.loaded = None, False
        self.hide()
        for value in self.actual.values():
            value.setText("—")
        self.status.setText(self.note)

    def reply(self, reply, decision):
        if reply["decision"]:
            self.pending, self.note = None, "拒绝 · " + decision
        else:
            self.pending = reply["firmware_request_id"], reply["accepted_revision"]
            self.note = "已受理 #%d · 待采用 v%d" % self.pending

    def refresh(self, sample):
        visible = self.available() and (self.action == POSITION or self.w.mode.currentData() == Mode.SPEED)
        self.setVisible(visible)
        if not self.available():
            return
        data = sample.get("loops", {})
        prefix = self.group + "_"
        tick = data.get(prefix + "tick")
        state = "等待控制拍回读"
        if tick:
            req, ver = data[prefix + "request"], data[prefix + "version"]
            if self.pending == (req, ver):
                self.note, self.pending = f"已采用 #{req}", None
            state = ("闭环使用" if data[prefix + "active"] else "已装载 · 未闭环") + f" v{ver} · {tick}"
            if sample.get("tick", 0) - data["tick"] > 50000:
                state = f"上次采用 v{ver} · 等待控制拍"
            self.status.setToolTip(f"控制器请求 #{req} · sample {data[prefix+'sample']} · 采用 tick {tick}")
            for key, item in self.actual.items():
                text = ("开" if data[key] else "关") if key == "assist" else compact(data[key])
                item.setText(text)
                item.setToolTip(text)
            if not self.loaded and not self.dirty and not any(e.hasFocus() for e in self.inputs.values()):
                self.populate(data[k] for k in self.inputs)
                self.loaded = True
        self.status.setText(" · ".join(filter(None, (self.note, state))))
        set_alert(self.status, self.note.startswith(("拒绝", "未确认")))
        for button_ in (self.apply, self.restore):
            button_.setEnabled(self.pending is None)
