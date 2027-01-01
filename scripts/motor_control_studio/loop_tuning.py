"""E4 parameter drafts and cold-start restoration. A receipt and a triggered model readback are distinct."""
import hashlib
import json
from decimal import Decimal, DecimalException

from .parameters import power_ready

from PySide6.QtCore import Qt
from PySide6.QtGui import QValidator
from PySide6.QtWidgets import QAbstractSpinBox, QCheckBox, QGridLayout, QLabel, QWidget

from scripts.motor_control_client import Action, Mode, validate_tuning
from .panels import button, label
from .style import set_alert
from .telemetry import TICK_MASK, frame_match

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
                edit.lineEdit().textEdited.connect(lambda _, k=key: self.dirty.add(k))
            else:
                edit.clicked.connect(lambda _, k=key: self.dirty.add(k))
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
        self.bit = 1 if action == SPEED else 2
        self.defaults = [f[2] for f in self.fields]
        self.note, self.pending = "", None
        self.recheck = None
        self.reset_session()

    def reset_session(self):
        self.dirty = set()
        self.seen = self.auto_pair = None
        self.checked = self.automatic = self.ready = False
        self.key = None
        self.hide()
        for value in self.actual.values():
            value.setText("—")

    def bind(self):
        # One local experiment workspace, motor configuration and endpoint.
        identity = self.w.identity
        self.note = ""
        self.populate(self.defaults)
        if identity.get("e4_schema") != 10 or identity.get("read_only") or not power_ready(identity):
            return
        self.update_key()

    def update_key(self):
        # A directory switch changes only where the next confirmation is stored.
        identity = self.w.identity
        profile = [str(self.w.library.root.resolve()), self.w.host.text().strip().lower(),
                   self.w.port.value(), identity["application_id"], identity["pl_interface_id"],
                   identity["params"], identity["firmware_commit"]]
        digest = hashlib.sha256(json.dumps(profile).encode()).hexdigest()
        self.key = f"e4/tuning/{digest}/{self.group}"

    def populate(self, values):
        for (key, edit), value in zip(self.inputs.items(), values):
            if key in self.dirty:
                continue
            if isinstance(edit, GainEdit):
                edit.lineEdit().setText(compact(value))
            else:
                edit.setChecked(bool(value))

    def available(self):
        return self.key and not self.w.disconnecting and self.w.worker is not None

    def submit(self, checked=False, *, defaults=False, saved=None):
        if not self.available() or self.pending is not None:
            return
        if not self.ready:
            self.note = "待有效反馈 · 草稿尚未发送"
            self.refresh(self.w.latest or {})
            return
        self.automatic = saved is not None
        self.checked = True
        try:
            values = saved if self.automatic else self.defaults if defaults else [
                int(edit.isChecked()) if isinstance(edit, QCheckBox) else float(edit.lineEdit().text())
                for edit in self.inputs.values()]
            validate_tuning(self.action, values)
        except ValueError as error:
            self.note = "拒绝 · " + ("请完整填写数字" if "float" in str(error) else str(error))
            self.refresh(self.w.latest or {})
            return
        if not self.automatic:
            # Only edits made after this click survive its confirmed readback.
            self.dirty.clear()
            if defaults:
                self.populate(values)
        self.submitted = self.key, values
        self.pending = ()
        self.note = self.origin() + "已申请，等待受理"
        self.refresh(self.w.latest or {})
        self.w.send("command", self.action, Mode.IDLE, 0, {"tuning": values})

    def origin(self):
        return "本机自动恢复 · " if self.automatic else ""

    def cancel(self, *, disconnected=False):
        if self.pending is not None:
            # STOP can follow adoption before the first readback. Only a lost
            # connection may need to match a submission without its receipt.
            if self.pending or disconnected:
                self.recheck = (self.submitted, self.pending, self.seen,
                                self.w.identity["boot"], self.w.identity["net_boot"])
            self.note = self.origin() + "未确认 · 请求中断，请核对回读"
            self.pending = None
            self.refresh(self.w.latest or {})

    def interrupt(self):
        self.cancel(disconnected=True)
        self.reset_session()

    def adoption_key(self, sample, pair, actual):
        if self.pending == pair:
            return self.submitted[0]
        if self.recheck is None:
            return None
        (key, values), receipt, previous, boot, net_boot = self.recheck
        self.recheck = None
        if key != self.key or (boot, net_boot) != (sample["boot"], sample["net_boot"]):
            return None
        # With a lost receipt, match the next group version and the entire submission.
        if receipt:
            return key if receipt == pair else None
        if pair[0] != previous[0] and pair[1] == previous[1] % 0xffffffff + 1 and actual == values:
            return key

    def reply(self, reply, decision):
        if self.pending is None:
            return
        if reply["decision"]:
            self.pending = None
            self.note = self.origin() + "拒绝 · " + decision
        else:
            self.pending = reply["firmware_request_id"], reply["accepted_revision"]
            self.note = self.origin() + "已受理 #%d · 待采用 v%d" % self.pending

    def restore_once(self, sample, data, actual):
        self.checked = True
        # Board mask is cleared by a write, enabling, or a stop after feedback.
        # A TCP reconnect or a build-default value cannot establish a cold start.
        if (not data.get("initial", 0) & self.bit or actual != self.defaults
                or sample.get("stage_readback") is None or sample["stage_readback"] & 6
                or self.w.control.get("armed") or sample.get("mode") != Mode.IDLE
                or sample["e4"]["state"] != 1 or data.get("pending", 0) & self.bit):
            return
        record = self.w.settings.value(self.key, "")
        if not record:
            return
        try:
            values = json.loads(record)
            if not isinstance(values, list):
                raise ValueError
            validate_tuning(self.action, values)
        except (TypeError, ValueError, OverflowError):
            self.note = "本机配置无效 · 未自动恢复"
            return
        if values != actual:
            self.submit(saved=values)

    def observe(self, sample):
        """Only an actual sample can confirm a request or start a restore."""
        if not self.available() or any(sample.get(k) != self.w.identity.get(k) for k in ("boot", "net_boot")):
            self.ready = False
            return
        data = sample["loops"]
        group = self.group + "_"
        tick = data[group+"tick"]
        pair = data[group+"request"], data[group+"version"]
        actual = [data[k] for k in self.inputs]
        # The diagnostic frame can precede the latest loop snapshot by one
        # IRQ (an706_sample_fresh). The dq path still requires a later P0.
        age = (sample["tick"] - data["tick"]) & TICK_MASK
        ids = (sample["sample_id"] - data["sample"]) & 0xffffffff
        fresh = ((age <= 50000 and frame_match(age, ids))
                 or (age == (1 << 64) - 5000 and ids == (1 << 32) - 500))
        self.ready = bool(tick and sample.get("qep_feedback_qualified") and sample.get("speed_valid") and fresh)
        if self.ready and self.note.startswith("待有效反馈"):
            self.note = ""
        if self.pending and self.pending != pair and not data.get("pending", 0) & self.bit:
            self.cancel()
        if tick and self.recheck and pair == self.seen:
            self.recheck = None  # STOP revoked the write before adoption.
        if tick and pair != self.seen and (self.pending is None or self.pending == pair):
            save_key = self.adoption_key(sample, pair, actual)
            confirmed = self.pending == pair
            self.auto_pair = pair if confirmed and self.automatic else None
            if confirmed:
                self.note = self.origin() + f"已采用 #{pair[0]}"
                self.pending = None
            elif self.note and "未确认" in self.note:
                self.note = f"已重读控制器 v{pair[1]}"
            self.seen = pair
            self.populate(actual)
            # An existing board version updates the display, not the directory settings.
            if all(pair):
                self.checked = True
            if save_key and all(pair):
                try:
                    validate_tuning(self.action, actual)
                except (ValueError, TypeError):
                    self.note = "控制器回读无效 · 未保存"
                    self.refresh(sample)
                    return
                self.w.settings.setValue(save_key, json.dumps(actual))
                self.w.settings.sync()
                if self.w.settings.status() != self.w.settings.Status.NoError:
                    self.note += " · 本机保存失败"
        if self.ready and not self.checked and self.pending is None and pair == (0, 0):
            self.restore_once(sample, data, actual)
        data[group+"auto"] = int(pair == self.auto_pair)
        self.refresh(sample)

    def refresh(self, sample):
        visible = self.available() and (self.action == POSITION or self.w.mode.currentData() == Mode.SPEED)
        self.setVisible(bool(visible))
        if not self.available():
            return
        data = sample.get("loops", {})
        prefix = self.group + "_"
        tick = data.get(prefix + "tick")
        state = "待有效反馈 · 可编辑"
        if tick:
            req, ver = data[prefix + "request"], data[prefix + "version"]
            if self.ready:
                state = ("闭环使用" if data[prefix+"active"] else "已装载 · 未闭环") + f" v{ver} · {tick}"
            else:
                state = f"上次采用 v{ver} · 待反馈"
            self.status.setToolTip(f"控制器请求 #{req} · sample {data[prefix+'sample']} · 采用 tick {tick}")
            for key, item in self.actual.items():
                text = ("开" if data[key] else "关") if key == "assist" else compact(data[key])
                item.setText(text)
                item.setToolTip(text)
        self.status.setText(" · ".join(filter(None, (self.note, state))))
        set_alert(self.status, any(s in self.note for s in ("拒绝", "未确认", "失败", "无效")))
        for button_ in (self.apply, self.restore):
            button_.setEnabled(self.pending is None)
