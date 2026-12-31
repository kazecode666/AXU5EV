"""Editable setpoints mirror the authorized editors. Measurements never write."""

from PySide6.QtGui import QColor, QIcon, QValidator
from PySide6.QtCore import Qt, QSignalBlocker
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDoubleSpinBox, QFrame, QHBoxLayout, QHeaderView,
    QLabel, QLineEdit, QStyledItemDelegate, QTableWidget, QTableWidgetItem, QVBoxLayout,
)
from scripts.motor_control_client import Mode
from .monitor import LIVE, FIELDS, matches
from .telemetry import MEANINGS, REFERENCE_FIELDS, adc_value, bus_valid, foc_bus_valid, meaning
from .diagnostic_values import first_cause
from .e3_variables import INTERLOCKS, values as interlock_values
from .selection import E4_EDIT, FIELDS as INPUTS, REF_KEYS, Phase
from .panels import button, label
from .style import icon_button
from .parameters import E4_BUILD, CONFIG, config_for, matched, version_matches
from .telemetry import first_peak_text
from .e4 import CH5_MODE, RESET_PL, RESET_SPENT, DISPLAY_STATES, STEPS, first_speed_text, name as state_name


EDIT = REFERENCE_FIELDS | E4_EDIT
PARAMS = {
    "kp_acr": ("电流环 Kp", "V/A"), "ki_acr": ("电流环 Ki", "V/(A·s)"),
    "kp_asr": ("速度环 Kp", "A·s/mm"), "ki_asr": ("速度环 Ki", "A/mm"),
    "kp_pos": ("位置环 Kp", "1/s"), "v_limit": ("默认速度上限", "mm/s"),
    "iq_limit": ("iq 给定限幅", "A"), "x_soft": ("软限位", "mm"),
}
EXTRA = {
    "rs": ("相电阻", "Ω"), "ld": ("d 轴电感", "H"), "lq": ("q 轴电感", "H"),
    "tau": ("极距", "mm"), "kf": ("推力常数", "N/A"), "psi": ("永磁磁链", "Wb"),
    "ts_acr": ("电流周期", "s"), "ts_asr": ("速度周期", "s"), "ts_pos": ("位置周期", "s"),
    "pwm_hz": ("PWM 频率", "Hz"), "udc_min": ("母线下限", "V"), "udc_max": ("母线上限", "V"),
    "x_hard": ("硬限位", "mm"), "host_ms": ("心跳限时", "ms"),
}
PARAMS.update({key: value for key, value in EXTRA.items() if key in CONFIG["values"]})
PARAMS["udc"] = ("标称母线电压 Udc", "V")
COMMON = FIELDS | {k: v[0] for k, v in PARAMS.items()}
E4_FIELDS = {
    "state": "控制状态", "trip": "保护有效性", "ctrl": "CTRL_EN 请求", "err": "ERRI / ERRU",
    "reset": "F_Reset 低有效", "reset_ack": "PL 复位请求", "healthy": "连续双高", "relay": "RELCON 请求 / 逻辑",
    "enable": "ENCON 请求 / 逻辑", "pwm": "PWM 请求 / PWM_EN", "cause": "首故障原因",
    "ch123": "CH1 / 2 / 3 资格", "cal": "三相校准点数", "ch4": "CH4 资格",
    "raw": "CH5 有效原码", "adc": "CH5 ADC 端名义", "ch5": "CH5 母线换算",
    "foc": "FOC 电压资格", "charge": "预充确认", "contact": "触点确认",
    "step": "退出步骤", "source": "保护来源",
    "i_trip": "实测相电流过流阈值", "v_trip": "当拍超速判停", "v_margin": "构建余量",
    "v_limit": "当前运行上限", "v_pos": "当段位置环限速",
    "heartbeat": "心跳剩余", "first": "首故障采样号",
    "first_current": "首故障单相电流峰值", "first_speed": "首故障速度", "record": "保护记录",
}
E4_NAMES = {"e4." + key: title for key, title in E4_FIELDS.items()}
E4_UNITS = {"e4.v_limit": "mm/s", "e4.v_pos": "mm/s", "e4.i_trip": "A峰值", "e4.v_trip": "mm/s", "e4.v_margin": "mm/s", "e4.heartbeat": "帧",
            "e4.first_current": "A", "e4.first_speed": "mm/s", "e4.raw": "count", "e4.adc": "V", "e4.ch5": "V"}
NAMES = COMMON | INTERLOCKS | {"udc": PARAMS["udc"][0]}
E3_NAMES = {k: MEANINGS.get(k, name) for k, name in NAMES.items() if k not in EDIT and not k.startswith("diag.")}
E3_NAMES["vdc_v"] = "实测母线电压 Udc"
NAMES.update(E4_NAMES)
for channel, source in enumerate(("A 相", "B 相", "C 相", "母线电流", "母线电压"), 1):
    E3_NAMES[f"adc_ch{channel}_raw"] = f"CH{channel} {source}原码"
    E3_NAMES[f"adc_ch{channel}_input_v"] = f"CH{channel} {source}输入电压"
DEFAULTS = [*REFERENCE_FIELDS, "speed_mm_s", "position_mm", "id_a", "iq_a", "ia_a", "ib_a", "ic_a",
            "qep_count", "encoder_angle_rad", "vdc_v", *PARAMS]
GROUPS = ("本次实验", "控制给定", "实时反馈", "控制器参数", "电机参数", "采样参数", "运行限制", "诊断快照",
          "收藏", "控制与联锁", "驱动与保护", "只看可编辑量", "全部变量")
LEGACY_GROUPS = dict(zip(("全部分组", "给定参考", "控制参数", "保护参数"), (0, 1, 3, 6)))
MONITORING = ("ia_a", "ib_a", "ic_a", "current_sum_a", "e4.cal", "e4.raw", "e4.adc", "vdc_v",
              "qep_count", "encoder_angle_rad", "speed_mm_s", "position_mm")
INTERLOCK_GROUP = GROUPS.index("控制与联锁")


ALIASES = {"adc_ch5_raw": "e4.raw", "adc_ch5_input_v": "e4.adc", "e4.ch5": "vdc_v"}


def canonical(keys):
    return list(dict.fromkeys(ALIASES.get(k, k) for k in keys if k in NAMES))


def e4_values(w):
    values = dict.fromkeys(E4_NAMES, "未知")
    c = config_for(w.identity)["values"]
    trip = c["trip_ready"]
    values.update({"e4.trip": "禁止驱动" if not trip else
                   "仅离线模拟" if w.identity["protection_source"] == "offline-only" else "已配置",
                   "e4.source": w.identity["protection_source"],
                   "e4.record": w.identity["protection_record"] or "无"})
    for key in ("i_trip", "v_margin"):
        values["e4." + key] = f"{c[key]:g}" if trip else "未配置"
    status = w.fresh_status()
    if not status:
        return values
    e, bits = status["e4"], status["drive_status"]
    f = e["flags"]
    current = w.e4.fresh_sample()
    enabled = current.get("speed_trip_enabled")
    if enabled is not None:
        values["e4.v_trip"] = f"{current.get('v_trip', c['v_trip']):g}" if enabled else "本阶段未启用"
    for key in ("v_limit", "v_pos"):
        if current.get(key) is not None and (key != "v_pos" or current.get("mode") == Mode.POSITION):
            values["e4." + key] = f"{current[key]:g}"
    values.update({"e4.state": "CH5 独立标定" if f & CH5_MODE else state_name(DISPLAY_STATES, e["state"]),
                   "e4.step": state_name(STEPS, e["step"]) if e["state"] == 10 else "—",
                   "e4.reset": "低 · 有效" if bits & 64 else "高",
                   "e4.reset_ack": ("历史确认" if e["state"] == 0 and f & RESET_PL else
                                    "已确认" if f & RESET_PL else "未确认" if f & RESET_SPENT else "未发出"),
                   "e4.cause": first_cause(e),
                   "e4.charge": (("人工许可已生效" if f & 32 else "人工许可未生效") if f & CH5_MODE else
                                 "已人工确认" if f & 32 else "待现场确认"),
                   "e4.contact": "已人工确认" if f & 64 else "待现场确认",
                   "e4.first": str(e["first_sample"]) if e["first_reason"] else "无",
                   "e4.first_current": first_peak_text(e) if e["first_reason"] else "—",
                   "e4.first_speed": first_speed_text(e) if e["first_reason"] else "—",
                   "e4.heartbeat": str(e["heartbeat"]) if status["armed"] or f & CH5_MODE and e["target"] else "—"})
    for i, key in enumerate(("relay", "enable", "pwm")):
        values["e4." + key] = f"{e['target'] >> i & 1} / {bits >> (3 if i == 2 else i) & 1}"
    sample = w.e4.fresh_sample()
    if sample:
        ctrl, err = sample.get("qep_buffer_requested"), sample.get("measurement_fault", 0)
        values["e4.ctrl"] = "开" if ctrl else "关" if ctrl is False else "未知"
        values["e4.err"] = (" / ".join("低" if err & bit else "高" for bit in (1, 2))
                            if ctrl and err in (8, 13, 14, 15) else "反馈无效")
        count = e.get("healthy")
        limit = c["e4"]["settle_n"]
        if (ctrl and err in (8, 13, 14, 15) and 1 <= e.get("state", 0) <= 10
                and not status.get("stop_pending") and matched(w.identity)
                and type(count) is int and 0 <= count <= limit
                and not w.e4.gate.stopping and not w.e4.gate.blocked):
            values["e4.healthy"] = f"{count} / {limit} 帧"
        mask, valid = sample["active_enable"], sample["valid_mask"]
        def channel(i):
            if not mask & (1 << i):
                return "关"
            lane = sample["adc_lanes"][i]
            ok = (sample["raw_valid"] and valid & (1 << i)
                  and lane["active_version"] == lane["sample_version"] != 0)
            return "有效" if ok else "无效"
        raw = adc_value(sample, "adc_ch5_raw")
        foc, bus = foc_bus_valid(sample), bus_valid(sample)
        values.update({
            "e4.ch123": "PL 值待核" if mask and not w.an706_panel.applied else "/".join(channel(i) for i in range(3)),
            "e4.ch4": channel(3) if mask & 8 else "未启用",
            "e4.raw": str(raw) if raw is not None else "无效",
            "e4.adc": f'{adc_value(sample, "adc_ch5_input_v"):.5f}' if raw is not None else "—",
            "e4.ch5": "未标定" if not mask & 16 else f'{sample["vdc_v"]:.4f}' if bus
                      else "无效" if bus is False else "未知",
            "e4.foc": "有效" if foc else "无资格" if foc is False else "未知",
            "e4.cal": ("本轮未校准" if e["state"] != 2 and not f & 2 else
                       f'{sample["cal_samples"]} / 1024' if e["state"] == 2 else
                       "本轮已通过" if w.an706_panel.applied else "待核对本轮版本"),
        })
    return values


def group(key):
    if key in INTERLOCKS or key in E4_NAMES:
        return INTERLOCK_GROUP
    if key in ("rs", "ld", "lq", "tau", "kf", "psi", "udc"):
        return 4
    if key in ("ts_acr", "ts_asr", "ts_pos", "pwm_hz"):
        return 5
    if key in ("x_soft", "x_hard", "udc_min", "udc_max", "host_ms", "v_limit", "iq_limit"):
        return 6
    if key in PARAMS:
        return 3
    if key.startswith("diag."):
        return 7
    return 1 if key in EDIT else 2


class GroupDivider(QStyledItemDelegate):
    """Draw section boundaries without inserting selectable rows."""

    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        if index.data(Qt.ItemDataRole.UserRole + 1):
            painter.save()
            painter.setPen(QColor("#cbdde2"))
            painter.drawLine(option.rect.topLeft(), option.rect.topRight())
            painter.restore()


class DraftSpin(QDoubleSpinBox):
    def __init__(self, window, field):
        super().__init__()
        self.w, self.field = window, field
        self.position_typed = False
        self.follow_on_blur = False
        # Both editors represent one draft. A mouse press on Apply must see
        # the last digit even when the focus has not yet moved.
        self.setKeyboardTracking(True)
        self.lineEdit().textEdited.connect(self.track_input)
        self.undo = self.lineEdit().addAction(QIcon("studioicons:undo.svg"), QLineEdit.ActionPosition.LeadingPosition)
        self.undo.setVisible(False)
        self.undo.triggered.connect(self.restore)
        self.valueChanged.connect(self.decorate)
        self.lineEdit().selectionChanged.connect(self.paint_selection)

    def paint_selection(self):
        # Paint the small native selection without waiting for a full scope frame.
        if self.hasFocus():
            self.lineEdit().repaint()

    def textFromValue(self, value):
        text = super().textFromValue(value)
        point = self.locale().decimalPoint()
        if point in text:
            text = text.rstrip("0")
            if text.endswith(point):
                text += "0"
        return text

    def follow_controller(self, previous, *, rejected=False):
        if self.field in self.w.edits.invalid or (not self.follow_on_blur and self.draft_value() != previous):
            return
        peer = self.w.workspace.tuning.editors.get(REF_KEYS[self.field])
        # Selection protects only the displayed text. A grouped submit must
        # already use the new target, even before the editor loses focus.
        editor = self if self.hasFocus() else peer
        if editor and editor.hasFocus() and (not rejected or editor.lineEdit().hasSelectedText()):
            self.follow_on_blur = True
        else:
            self.restore()

    def draft_value(self):
        if self.follow_on_blur:
            return self.w.edits.baseline[self.field]
        # The five display decimals must not round the controller's double
        # precision hold into a different MOVE on an id_ref-only update.
        if self.field == "position_mm" and self.w.e4.active and not self.position_typed:
            prior = self.w.edits.baseline[self.field]
            if self.textFromValue(self.value()) == self.textFromValue(prior):
                return prior
        return self.value()

    def target_limit(self):
        if self.field == "position_mm" and self.w.e4.active:
            return config_for(self.w.identity)["values"]["x_soft"]
        return self.maximum()

    def restore(self):
        self.w.edits.invalid.discard(self.field)
        origin = self.w.refs[self.field]
        prior = self.w.edits.baseline[self.field]
        origin.setValue(prior)
        if self.w.e4.active and self.field == "position_mm":
            origin.position_typed = False
            peer = self.w.workspace.tuning.editors.get(REF_KEYS[self.field])
            if peer:
                with QSignalBlocker(peer):
                    peer.setValue(prior)
            self.w.e4.refresh()
        self.decorate()

    def validate(self, text, pos):
        state, text, pos = super().validate(text, pos)
        if state == QValidator.State.Invalid and getattr(self, "w", None) and self.w.identity.get("build_id") == E4_BUILD:
            # Never silently turn 21 into 2 by rejecting the final character.
            state = QValidator.State.Intermediate
        return state, text, pos

    def stepBy(self, steps):
        before = self.value()
        super().stepBy(steps)
        if self.value() != before:
            self.w.edits.edited_since_submit.add(self.field)

    def track_input(self):
        self.w.edits.edited_since_submit.add(self.field)
        self.w.refs[self.field].follow_on_blur = False
        if self.field == "position_mm":
            # Qt resets isModified on Ctrl+Z back to the original display.
            self.w.refs[self.field].position_typed = self.lineEdit().isModified()
        valid = self.hasAcceptableInput()
        was_invalid = self.field in self.w.edits.invalid
        if valid:
            self.w.edits.invalid.discard(self.field)
        else:
            self.w.edits.invalid.add(self.field)
        if self.w.e4.active:
            # A partial or out-of-range last digit has no valueChanged signal.
            # Keep the exact text visible on both sides, never the last valid
            # prefix, even when the correction equals that earlier value.
            peer = self.w.refs[self.field]
            if peer is self:
                peer = self.w.workspace.tuning.editors.get(REF_KEYS[self.field])
            if peer and (not valid or not peer.hasAcceptableInput()):
                with QSignalBlocker(peer):
                    peer.lineEdit().setText(self.cleanText() + peer.suffix())
            if valid == was_invalid:
                self.w.e4.refresh()

    def focusOutEvent(self, event):
        pending = self.lineEdit().text() if self.field in self.w.edits.invalid else None
        super().focusOutEvent(event)
        origin = self.w.refs[self.field]
        if origin.follow_on_blur:
            origin.follow_on_blur = False
            origin.restore()
        if pending is not None and self.w.e4.active and self.field in self.w.edits.invalid:
            self.lineEdit().setText(pending)

    def decorate(self):
        edits = self.w.edits
        prior = edits.baseline[self.field]
        changed = self.w.refs[self.field].draft_value() != prior or self.field in edits.invalid
        phase = edits.field_phase(self.field)
        pending = edits.phase in (Phase.WAITING, Phase.SENDING) and self.field in edits.attempt
        state = "edited" if changed else "pending" if pending else "clean"
        if self.property("entry") != state:
            self.setProperty("entry", state)
            self.undo.setVisible(changed)
            self.style().unpolish(self)
            self.style().polish(self)
        key = REF_KEYS[self.field]
        detail = meaning(key, INPUTS[self.field][0]) + f" · ±{self.target_limit():g} {INPUTS[self.field][1]}"
        if changed:
            self.undo.setToolTip(f"撤销修改，恢复 {prior:g}")
            detail += f"  ·  已修改，原值 {prior:g}"
        if phase != Phase.IDLE:
            detail += f"  ·  {phase.value}"
        if self.toolTip() != detail:
            self.setToolTip(detail)

    def wheelEvent(self, event):
        event.ignore()


class Tuning(QFrame):
    def __init__(self, window):
        super().__init__(objectName="paper")
        self.w = window
        self.keys = list(DEFAULTS)
        self.experiment = list(MONITORING)
        self.editable_state = ()
        self.e3 = self.e4 = False
        self.names = COMMON
        self.favorites = set()
        self.order_manual = False
        self.rows = {}
        self.editors = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(7, 8, 7, 8)
        header = QHBoxLayout()
        self.title = QLabel("变量与参数", objectName="sectionTitle")
        header.addWidget(self.title)
        header.addStretch()
        header.addWidget(button("固定至底栏", lambda: window.open_tool(window.watch), "link"))
        layout.addLayout(header)
        self.filter = QComboBox()
        self.filter.addItems(GROUPS)
        self.filter.view().setRowHidden(INTERLOCK_GROUP, True)
        self.filter.currentIndexChanged.connect(self.search)
        self.query = QLineEdit(placeholderText="搜索变量 / 字段")
        self.query.addAction(QIcon("studioicons:search.svg"), QLineEdit.ActionPosition.LeadingPosition)
        self.query.setPlaceholderText("搜索变量")
        self.query.setClearButtonEnabled(True)
        self.query.textChanged.connect(self.search)
        line = QHBoxLayout()
        line.addWidget(self.query, 1)
        line.addWidget(self.filter)
        layout.addLayout(line)
        self.source = label("", "sectionTitle")
        layout.addWidget(self.source)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["变量", "当前值", "编辑值", "单位"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(False)
        self.table.setShowGrid(False)
        self.table.setItemDelegate(GroupDivider(self.table))
        self.table.setWordWrap(False)
        self.table.setStyleSheet("QTableWidget {font-size:14px;} QTableWidget::item {padding:0 3px;}"
                                "QHeaderView::section {padding:5px 2px;}")
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setMinimumSectionSize(42)
        self.table.currentCellChanged.connect(self.describe)
        self.table.horizontalHeader().sectionClicked.connect(self.sort)
        layout.addWidget(self.table, 1)
        line = QHBoxLayout()
        line.setSpacing(2)
        for title, fn, hint in (("plus", self.add, "添加选中变量"), ("minus", self.remove, "从监视表移除"),
                                ("north", lambda: self.move(-1), "上移"), ("south", lambda: self.move(1), "下移"),
                                ("star", self.star, "切换收藏"), ("wave", self.plot, "加入实时波形")):
            item = button(title, fn)
            if title == "wave":
                self.wave = item
            icon_button(item, title, hint)
            item.setText("加入波形" if title == "wave" else "")
            item.setObjectName("link" if title == "wave" else "tool")
            line.addWidget(item)
        layout.addLayout(line)
        self.info = label()
        layout.addWidget(self.info)
        self.w.mode.currentIndexChanged.connect(self.by_mode)
        for key, field in EDIT.items():
            self.w.refs[field].valueChanged.connect(lambda value, k=key: self.mirror(k, value))
        self.by_mode()

    def mirror(self, key, value):
        self.w.refs[EDIT[key]].follow_on_blur = False
        spin = self.editors.get(key)
        if spin and spin.value() != value:
            with QSignalBlocker(spin):
                spin.setValue(value)
            spin.decorate()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.resize_columns()

    def resize_columns(self):
        wide = self.width() > 400
        compact = self.e4 and self.editors and not wide
        widths = (76, 98, 56) if compact else (98 if wide else 78, 120 if wide else 118, 78 if wide else 70)
        if not self.e3 and not self.editors:
            widths = (120 if wide else 104, 48, 76)
        elif self.e3:
            widths = (116 if wide else 104, 48, 60 if wide else 48)
        for i, width in enumerate(widths, 1):
            self.table.setColumnWidth(i, width)
        header = self.table.horizontalHeader()
        if compact:
            # Preserve the symbol and sign, including the favourite marker.
            # Very narrow custom layouts can scroll instead of hiding labels.
            header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
            self.table.setColumnWidth(0, max(86, self.table.viewport().width() - sum(widths)))
        elif header.sectionResizeMode(0) != QHeaderView.ResizeMode.Stretch:
            header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)

    @property
    def members(self):
        return self.experiment if self.e4 else self.keys

    def restore_lists(self, data):
        self.keys = list(dict.fromkeys(k for k in data["keys"] if k in NAMES))
        self.favorites = set(data["favorites"]) & NAMES.keys()
        if "experiment" in data:
            self.experiment = canonical(data["experiment"])
        elif any(k.startswith("e4.") for k in self.keys):
            # app3 shared the stock list. A missing member of the E4
            # defaults is a deletion, including before the first move.
            # app3 preloaded e4.ch5 even when only vdc_v was visible.
            # Do not let that hidden copy undo a deletion or a manual move.
            favorites = set(canonical(self.favorites))
            keys = canonical(k for k in self.keys if k != "e4.ch5" or
                             ("vdc_v" not in self.keys and "vdc_v" in favorites))
            keep = set(keys)
            stock = set(DEFAULTS) | INTERLOCKS.keys() | E4_NAMES.keys()
            order = keys if data["manual"] else [*(k for k in MONITORING if k in keep), *keys]
            self.experiment = canonical(k for k in order if k in MONITORING or
                                        k in favorites or k not in stock)
        else:
            # First E4 visit from a layout belonging to a different profile.
            self.experiment = list(MONITORING)

    def by_mode(self):
        if self.e3 and not INTERLOCKS.keys() & self.keys:
            self.keys[:0] = INTERLOCKS
        if not self.order_manual:
            first = {Mode.POSITION: "position_ref_mm", Mode.CURRENT: "iq_ref_a"}.get(
                self.w.mode.currentData(), "speed_ref_mm_s")
            ordered = [key for ref in (first, *REFERENCE_FIELDS) for key in (ref, EDIT[ref])]
            order = (INTERLOCK_GROUP, 1, 2, 3, 6, 4, 5, 7)
            rest = sorted(self.keys, key=lambda k: order.index(group(k)))
            self.keys = list(dict.fromkeys(k for k in (*ordered, *rest) if k in self.keys))
        self.rebuild()

    def selected(self):
        row = self.table.currentRow()
        return self.table.item(row, 0).data(Qt.ItemDataRole.UserRole) if row >= 0 and self.table.item(row, 0) else None

    def profile(self):
        # Workspace is constructed before the E3 controls. Keep presentation
        # preferences, never instantiate editors for the one-shot profile.
        active = hasattr(self.w, "e3") and self.w.e3.enabled
        with QSignalBlocker(self.filter), QSignalBlocker(self.query):
            e4 = self.w.e4.active
            if (active, e4) != (self.e3, self.e4):
                self.e3, self.e4 = active, e4
                self.names = E3_NAMES if active else COMMON | E4_NAMES if e4 else COMMON
                self.title.setText("控制与反馈" if active else "变量与参数")
                self.table.horizontalHeaderItem(2).setText("权限" if active else "编辑值")
                self.filter.view().setRowHidden(INTERLOCK_GROUP, not (active or e4))
                for group_id in (1, 7):
                    self.filter.view().setRowHidden(group_id, active)
                if active or e4:
                    if active:
                        self.keys.extend(key for key in INTERLOCKS if key not in self.keys)
                    self.previous_filter = self.filter.currentIndex(), self.query.text()
                    self.filter.setCurrentIndex(INTERLOCK_GROUP if active else 0)
                    self.query.clear()
                else:
                    self.filter.setCurrentIndex(self.previous_filter[0])
                    self.query.setText(self.previous_filter[1])
                self.resize_columns()
            if self.filter.view().isRowHidden(self.filter.currentIndex()):
                self.filter.setCurrentIndex(INTERLOCK_GROUP if active else 0)

    def rebuild(self, focus=None):
        self.profile()
        focus = focus or self.selected()
        query = self.query.text().strip()
        found = matches(query, self.names)
        if self.e4:
            found = set(canonical(found))
        if query.casefold() == "udc":
            found.update(("udc", "vdc_v"))
        if self.e3 and query:
            # Continue accepting E2 chart symbols next to the Chinese labels.
            aliases = matches(query, FIELDS)
            if query.casefold() == "udc":
                found.update(("udc", "vdc_v"))
            elif query.casefold() in {name.casefold() for name, _, _ in LIVE.values()}:
                found = aliases
            else:
                found |= aliases
        section = self.filter.currentIndex()
        self.editable_state = self.editable_keys()
        self.table.blockSignals(True)
        self.table.setRowCount(0)
        self.rows.clear()
        self.editors.clear()
        source = list(dict.fromkeys([*self.members, *self.names]))
        if not query and not section:
            if self.e3:
                source = self.keys
            elif self.e4:
                source = self.experiment
            else:
                source = [k for k in self.keys if k in LIVE or k in self.favorites]
        prior_section = None
        for key in source:
            profile = self.w.identity.get("hardware_profile")
            if profile in (1, 2) and (key.startswith("adc_ch") or key in ("idc_a", "current_sum_a", "vdc_v", "foc_vdc_v")):
                continue
            if profile == 3 and not self.w.identity.get("mbdl4_control") and key in EDIT:
                continue
            if key not in self.names or key not in found:
                continue
            if section == 8:
                if key not in (canonical(self.favorites) if self.e4 else self.favorites):
                    continue
            elif section == 10:
                if key not in E4_NAMES and key not in INTERLOCKS and key not in ("udc_min", "udc_max", "x_hard", "host_ms"):
                    continue
            elif section == 11:
                if key not in self.editable_state:
                    continue
            elif section and section != 12 and group(key) != section:
                continue
            i = self.table.rowCount()
            self.table.insertRow(i)
            self.rows[key] = i
            unit = PARAMS[key][1] if key in PARAMS else LIVE[key][1] if key in LIVE else "快照"
            if key in INTERLOCKS or key in E4_NAMES:
                unit = E4_UNITS.get(key, "—")
            starred = key in (canonical(self.favorites) if self.e4 else self.favorites)
            prefix = ("★ " if starred else "") + ("＋" if key not in self.members else "")
            section_id = max(2, group(key))  # references and feedback share one section
            boundary = prior_section is not None and prior_section != section_id
            prior_section = section_id
            permission = "只读" if self.e3 or self.e4 else ""
            for col, text in enumerate((prefix + self.names[key], "—", permission, unit)):
                item = QTableWidgetItem(text)
                if col == 1:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                elif col in (2, 3):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                item.setData(Qt.ItemDataRole.UserRole, key)
                if boundary:
                    item.setData(Qt.ItemDataRole.UserRole + 1, True)
                item.setToolTip(meaning(key, self.names[key]) + "  /  " + unit)
                if self.e3 and col == 2:
                    item.setForeground(QColor("#526275"))
                if col == 1 and key not in INTERLOCKS and key not in E4_NAMES:
                    font = item.font()
                    font.setFamily("Consolas")
                    font.setPixelSize(13 if self.e4 and key in EDIT else 14)
                    item.setFont(font)
                self.table.setItem(i, col, item)
            if (key in EDIT and self.w.identity and not self.w.identity.get("read_only")
                    and (EDIT[key] in self.w.reference_fields(self.w.mode.currentData()) if self.e4
                         else key in REFERENCE_FIELDS)):
                origin = self.w.refs[EDIT[key]]
                self.table.item(i, 2).setText("")
                self.table.item(i, 3).setText(INPUTS[EDIT[key]][1])
                spin = DraftSpin(self.w, EDIT[key])
                spin.setAlignment(Qt.AlignmentFlag.AlignRight)
                spin.setObjectName("cellSpin")
                if self.e4:
                    spin.setStyleSheet("QDoubleSpinBox#cellSpin {font: 13px Consolas;}")
                spin.setDecimals(origin.decimals())
                spin.setRange(origin.minimum(), origin.maximum())
                spin.setValue(origin.value())
                spin.setSingleStep(origin.singleStep())
                spin.setAccessibleName(NAMES[key] + " 编辑值")
                spin.valueChanged.connect(origin.setValue)
                self.editors[key] = spin
                self.table.setCellWidget(i, 2, spin)
        self.table.blockSignals(False)
        self.table.setColumnHidden(2, not self.e3 and not self.editors)
        self.resize_columns()
        self.table.selectRow(self.rows.get(focus, 0))
        self.refresh()

    def search(self):
        if self.sender() is self.query and self.query.text().strip() and self.filter.currentIndex() != 0:
            self.filter.setCurrentIndex(0)
            return
        self.rebuild()

    def describe(self):
        local = any(k in PARAMS for k in self.rows)
        self.source.setVisible(local or bool({"e4.trip", "e4.i_trip", "e4.v_trip", "e4.v_margin"} & self.rows.keys()))
        known = self.w.identity.get("params") is not None
        self.source.setText("本地参数 · 版本匹配" if version_matches(self.w.identity) else
                            "本地参数 · 版本不匹配" if known else "本地参数 · 未核对")
        self.source.setToolTip("本机构建参数只读，未从设备读取数值。")
        self.wave.setEnabled(self.selected() in LIVE or self.selected() in ("e4.raw", "e4.adc"))
        if self.e4 and E4_NAMES.keys() & self.rows.keys():
            self.info.setVisible(self.filter.currentIndex() == INTERLOCK_GROUP)
            self.info.setText("请求与逻辑回读 · 触点须实测")
            self.info.setToolTip("保护与来源来自同一套构建参数，不能在线修改。")
            return
        if self.e3 and INTERLOCKS.keys() & self.rows.keys():
            self.info.show()
            self.info.setText("请求与 PL 逻辑 · 驱动响应须实测。\n历史回执请查看实验记录。")
            self.info.setToolTip("一致资格也包括稳定低锁存，吸合和使能还须两份有效双高反馈。")
            return
        self.info.setVisible(local)
        if self.e3 and "udc" in self.rows and "vdc_v" in self.rows:
            self.info.setText("标称 Udc 来自构建参数，实测 Udc 来自当前采样。")
            self.info.setToolTip("请按通道有效性与量程核对实际电压。")
        else:
            self.info.hide()

    def editable_keys(self):
        return tuple(k for k, field in EDIT.items() if (self.e4 or self.w.actions_enabled())
                     and self.w.refs[field].isEnabled() and not self.w.refs[field].isHidden())

    def refresh(self):
        if self.filter.currentIndex() == 11 and self.editable_state != self.editable_keys():
            self.rebuild()
            return
        logic = interlock_values(self.w.e3, self.w.control) if self.e3 else {}
        c = config_for(self.w.identity)["values"]
        if self.e4:
            logic = e4_values(self.w)
        for key, row in self.rows.items():
            if key in logic:
                value = logic[key]
            elif key in PARAMS:
                value = f"{c[key]:.6g}" if not self.e4 or key != "host_ms" else f"{c['e4']['heartbeat_n']/10:g}"
            elif key in LIVE:
                value = "未知" if self.e3 and not self.w.e3.fresh else self.w.monitor.values[key].text()
                if self.e4 and key in ("vdc_v", "foc_vdc_v"):
                    sample = self.w.e4.fresh_sample()
                    if not sample:
                        value = "未知"
                    elif not sample["active_enable"] & 16:
                        value = "未标定" if key == "vdc_v" else "无资格"
            else:
                d = self.w.diagnostics
                field = d.fields.get(key[5:])
                value = field.text() if field and not field.isHidden() else (
                    d.counter_cells[key[5:]][0].text() if key[5:] in d.counter_cells else "—")
                source = "历史" if d.historical or "历史" in d.stamp.text() else "快照"
                if self.table.item(row, 3).text() != source:
                    self.table.item(row, 3).setText(source)
            cell = self.table.item(row, 1)
            shown = value
            if (key in LIVE or key in PARAMS) and len(value) > 9:
                shown = f"{float(value):.2e}"
            if cell.text() != shown:
                cell.setText(shown)
            tip = meaning(key, self.names[key]) + "  /  " + value
            if cell.toolTip() != tip:
                cell.setToolTip(tip)
            if key in self.editors:
                spin = self.editors[key]
                origin = self.w.refs[EDIT[key]]
                with QSignalBlocker(spin):
                    if (spin.minimum(), spin.maximum()) != (origin.minimum(), origin.maximum()):
                        spin.setRange(origin.minimum(), origin.maximum())
                    if not spin.hasFocus():
                        if spin.value() != origin.value():
                            spin.setValue(origin.value())
                        if self.e4 and spin.field in self.w.edits.invalid and spin.cleanText() != origin.cleanText():
                            spin.lineEdit().setText(origin.cleanText())
                enabled = origin.isEnabled() and (self.e4 or self.w.actions_enabled())
                spin.setEnabled(enabled)
                spin.decorate()
        self.describe()

    def add(self, key=None):
        key = key or self.selected()
        if not key:
            return
        if self.e4:
            key = ALIASES.get(key, key)
        if key not in self.members:
            self.members.append(key)
        self.query.clear()
        self.filter.setCurrentIndex(0)
        self.rebuild(key)

    def remove(self):
        key = self.selected()
        if key in self.members:
            self.members.remove(key)
            self.rebuild()

    def star(self):
        key = self.selected()
        if key:
            if self.e4:
                aliases = {k for k, v in ALIASES.items() if v == key} | {key}
                if aliases & self.favorites:
                    self.favorites.difference_update(aliases)
                else:
                    self.favorites.add(key)
                self.rebuild(key)
            else:
                self.favorites.symmetric_difference_update({key})
                self.add(key)

    def move(self, delta):
        key = self.selected()
        if key in self.members:
            shown = [i for i, k in enumerate(self.members) if k in self.rows]
            i = self.members.index(key)
            target = shown.index(i) + delta
            if 0 <= target < len(shown):
                self.order_manual = True
                j = shown[target]
                self.members[i], self.members[j] = self.members[j], self.members[i]
                self.rebuild(key)

    def sort(self, col):
        self.reverse = not getattr(self, "reverse", True)

        def order(key):
            if col == 1:
                text = self.table.item(self.rows[key], 1).text()
                try:
                    return 0, float(text)
                except ValueError:
                    return 1, text
            return group(key), self.names[key]

        self.order_manual = True
        visible = sorted((k for k in self.members if k in self.rows), key=order, reverse=self.reverse)
        ordered = iter(visible)
        self.members[:] = [next(ordered) if key in self.rows else key for key in self.members]
        self.rebuild()

    def plot(self):
        key = self.selected()
        key = {"e4.raw": "adc_ch5_raw", "e4.adc": "adc_ch5_input_v"}.get(key, key)
        if key in LIVE:
            self.w.charts.add_signal(key)
            self.w.report(f"{self.names[key]} 已加入波形")
        else:
            self.w.report("该量没有连续采样时基，仅保留最近读数。")
