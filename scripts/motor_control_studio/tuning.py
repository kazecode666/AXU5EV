"""Editable setpoints mirror the authorized editors. Measurements never write."""

import re
from PySide6.QtCore import Qt, QSignalBlocker
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDoubleSpinBox, QFrame, QHBoxLayout, QHeaderView,
    QLabel, QLineEdit, QTableWidget, QTableWidgetItem, QVBoxLayout,
)
from scripts.motor_control_client import Mode
from .monitor import LIVE, FIELDS
from .panels import button, label
from .parameters import CONFIG, matched


EDIT = {"speed_ref_mm_s": "speed_mm_s", "position_ref_mm": "position_mm",
        "id_ref_a": "id_a", "iq_ref_a": "iq_a"}
PARAMS = {
    "kp_acr": ("电流环 Kp", "V/A"), "ki_acr": ("电流环 Ki", "V/(A·s)"),
    "kp_asr": ("速度环 Kp", "A·s/mm"), "ki_asr": ("速度环 Ki", "A/mm"),
    "kp_pos": ("位置环 Kp", "1/s"), "v_limit": ("速度上限", "mm/s"),
    "iq_limit": ("Iq 上限", "A"), "x_soft": ("软限位", "mm"),
}
EXTRA = {
    "rs": ("相电阻", "Ω"), "ld": ("d 轴电感", "H"), "lq": ("q 轴电感", "H"),
    "tau": ("极距", "mm"), "kf": ("推力常数", "N/A"), "psi": ("永磁磁链", "Wb"),
    "ts_acr": ("电流周期", "s"), "ts_asr": ("速度周期", "s"), "ts_pos": ("位置周期", "s"),
    "pwm_hz": ("PWM 频率", "Hz"), "udc_min": ("母线下限", "V"), "udc_max": ("母线上限", "V"),
    "x_hard": ("硬限位", "mm"), "host_ms": ("心跳限时", "ms"),
}
PARAMS.update({key: value for key, value in EXTRA.items() if key in CONFIG["values"]})
NAMES = FIELDS | {k: v[0] for k, v in PARAMS.items()}
DEFAULTS = [*EDIT, "speed_mm_s", "position_mm", "id_a", "iq_a", "ia_a", "ib_a", "ic_a",
            "qep_count", "encoder_angle_rad", "vdc_v", *PARAMS]
GROUPS = ("全部分组", "给定参考", "实时反馈", "控制参数", "电机参数", "采样参数", "保护参数", "诊断快照", "收藏")


def group(key):
    if key in ("rs", "ld", "lq", "tau", "kf", "psi"):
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


class DraftSpin(QDoubleSpinBox):
    def wheelEvent(self, event):
        event.ignore()


class Tuning(QFrame):
    def __init__(self, window):
        super().__init__(objectName="paper")
        self.w = window
        self.keys = list(DEFAULTS)
        self.favorites = set()
        self.order_manual = False
        self.rows = {}
        self.editors = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(7, 8, 7, 8)
        header = QHBoxLayout()
        header.addWidget(QLabel("给定与反馈", objectName="sectionTitle"))
        header.addStretch()
        header.addWidget(button("底栏收藏", lambda: window.open_tool(window.watch), "link"))
        layout.addLayout(header)
        self.filter = QComboBox()
        self.filter.addItems(GROUPS)
        self.filter.currentIndexChanged.connect(self.search)
        self.query = QLineEdit(placeholderText="搜索变量 / 字段")
        self.query.textChanged.connect(self.search)
        line = QHBoxLayout()
        line.addWidget(self.query, 1)
        line.addWidget(self.filter)
        layout.addLayout(line)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["变量", "当前值", "待提交", "单位"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setStyleSheet("QTableWidget {font-size:12px;} QTableWidget::item {padding-left:2px;}"
                                "QHeaderView::section {padding:5px 2px;}")
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(32)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setMinimumSectionSize(52)
        self.table.currentCellChanged.connect(self.describe)
        self.table.horizontalHeader().sectionClicked.connect(self.sort)
        layout.addWidget(self.table, 1)
        line = QHBoxLayout()
        line.setSpacing(2)
        for title, fn, hint in (("＋", self.add, "添加选中变量"), ("−", self.remove, "从监视表移除"),
                                ("↑", lambda: self.move(-1), "上移"), ("↓", lambda: self.move(1), "下移"),
                                ("☆", self.star, "切换收藏"), ("加入波形", self.plot, "加入实时波形")):
            item = button(title, fn)
            item.setToolTip(hint)
            item.setAccessibleName(hint)
            item.setStyleSheet("padding: 4px 6px; min-width: 14px")
            line.addWidget(item)
        layout.addLayout(line)
        self.info = label()
        self.info.setMinimumHeight(38)
        layout.addWidget(self.info)
        self.progress = label("", "diagValue")
        layout.addWidget(self.progress)
        self.w.mode.currentIndexChanged.connect(self.by_mode)
        for key, field in EDIT.items():
            self.w.refs[field].valueChanged.connect(lambda value, k=key: self.mirror(k, value))
        self.by_mode()

    def mirror(self, key, value):
        spin = self.editors.get(key)
        if spin and not spin.hasFocus():
            with QSignalBlocker(spin):
                spin.setValue(value)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        wide = self.width() > 405
        for i, width in enumerate((91 if wide else 72, 114 if wide else 90, 66 if wide else 52), 1):
            self.table.setColumnWidth(i, width)

    def by_mode(self):
        if not self.order_manual:
            first = {Mode.POSITION: "position_ref_mm", Mode.CURRENT: "iq_ref_a"}.get(
                self.w.mode.currentData(), "speed_ref_mm_s")
            ordered = [key for ref in (first, *EDIT) for key in (ref, EDIT[ref])]
            self.keys = list(dict.fromkeys(k for k in (*ordered, *self.keys) if k in self.keys))
        self.rebuild()

    def selected(self):
        row = self.table.currentRow()
        return self.table.item(row, 0).data(Qt.ItemDataRole.UserRole) if row >= 0 and self.table.item(row, 0) else None

    def rebuild(self, focus=None):
        focus = focus or self.selected()
        query = self.query.text().strip().casefold()
        section = self.filter.currentIndex()
        self.table.blockSignals(True)
        self.table.setRowCount(0)
        self.rows.clear()
        self.editors.clear()
        source = self.keys if not query and not section else list(dict.fromkeys([*self.keys, *NAMES]))
        for key in source:
            profile = self.w.identity.get("hardware_profile")
            if profile in (1, 2) and (key.startswith("adc_ch") or key in ("idc_a", "current_sum_a", "vdc_v", "foc_vdc_v")):
                continue
            if profile == 3 and not self.w.identity.get("mbdl4_control") and key in EDIT:
                continue
            if query not in (key + NAMES[key]).casefold():
                continue
            if section and not (key in self.favorites if section == 8 else group(key) == section):
                continue
            i = self.table.rowCount()
            self.table.insertRow(i)
            self.rows[key] = i
            unit = PARAMS[key][1] if key in PARAMS else LIVE[key][1] if key in LIVE else "快照"
            prefix = "＋" if key not in self.keys else "★ " if key in self.favorites else ""
            for col, text in enumerate((prefix + NAMES[key], "—", "本机构建" if key in PARAMS else "只读", unit)):
                item = QTableWidgetItem(text)
                if col == 1:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                item.setData(Qt.ItemDataRole.UserRole, key)
                item.setToolTip(f"{NAMES[key]}  ·  {key}  ·  {unit}")
                self.table.setItem(i, col, item)
            if key in EDIT:
                origin = self.w.refs[EDIT[key]]
                spin = DraftSpin()
                spin.setAlignment(Qt.AlignmentFlag.AlignRight)
                spin.setStyleSheet("QDoubleSpinBox {padding: 1px 16px 1px 1px; font-size:12px;}"
                                   "QDoubleSpinBox::up-button,QDoubleSpinBox::down-button {width:14px;}")
                spin.setDecimals(origin.decimals())
                spin.setRange(origin.minimum(), origin.maximum())
                spin.setValue(origin.value())
                spin.setSingleStep(origin.singleStep())
                spin.setAccessibleName(NAMES[key] + "草稿")
                spin.valueChanged.connect(origin.setValue)
                spin.setKeyboardTracking(False)
                self.editors[key] = spin
                self.table.setCellWidget(i, 2, spin)
        self.table.blockSignals(False)
        self.table.selectRow(self.rows.get(focus, 0))
        self.refresh()

    def search(self):
        self.rebuild()

    def describe(self):
        key = self.selected()
        if not key:
            self.info.setText("输入中文名或字段名，选中后点 ＋ 添加。")
        elif key in PARAMS:
            source = "本机构建值 · 参数标识已匹配" if matched(self.w.identity) else "本机构建值 · 未核对"
            self.info.setText(f"{key}   {source}。协议无在线写入及独立读回接口。")
        elif key in LIVE:
            source = ("无新鲜样本" if not self.w.monitor.received else "实时采样 · 无效"
                      if self.w.monitor.values[key].text() == "—" else "实时采样 · 有效")
            self.info.setText(f"{key}  ·  {source}  {self.w.monitor.clock}" +
                              ("\n草稿与左栏同步，由左栏显式提交。" if key in EDIT else "\n反馈只读 · 单位 " + LIVE[key][1]))
        else:
            self.info.setText(key + "  " + self.table.item(self.rows[key], 1).text() + "\n" + self.w.diagnostics.stamp.text())

    def refresh(self):
        for key, row in self.rows.items():
            if key in PARAMS:
                value = f"{CONFIG['values'][key]:.6g}"
            elif key in LIVE:
                value = self.w.monitor.values[key].text()
            else:
                d = self.w.diagnostics
                field = d.fields.get(key[5:])
                value = field.text() if field and not field.isHidden() else (
                    d.counter_cells[key[5:]][0].text() if key[5:] in d.counter_cells else "—")
                self.table.item(row, 3).setText("历史" if d.historical or "历史" in d.stamp.text() else "快照")
            cell = self.table.item(row, 1)
            if cell.text() != value:
                cell.setText(value)
                cell.setToolTip(f"{key}  {value}")
            if key in self.editors:
                spin = self.editors[key]
                origin = self.w.refs[EDIT[key]]
                with QSignalBlocker(spin):
                    spin.setRange(origin.minimum(), origin.maximum())
                    if not spin.hasFocus():
                        spin.setValue(origin.value())
                enabled = origin.isEnabled() and not origin.isHidden() and self.w.actions_enabled()
                spin.setEnabled(enabled)
                spin.setToolTip(f"{origin.minimum()} … {origin.maximum()}  ·  仅编辑草稿" if enabled else "当前模式或设备不允许提交此项")
        self.describe()
        self.progress.setText(re.sub(r" #\d+", "", self.w.draft_status))

    def add(self, key=None):
        key = key or self.selected()
        if not key:
            return
        if key not in self.keys:
            self.keys.append(key)
        self.query.clear()
        self.filter.setCurrentIndex(0)
        self.rebuild(key)

    def remove(self):
        key = self.selected()
        if key in self.keys:
            self.keys.remove(key)
            self.favorites.discard(key)
            self.rebuild()

    def star(self):
        key = self.selected()
        if key:
            self.favorites.symmetric_difference_update({key})
            self.add(key)

    def move(self, delta):
        key = self.selected()
        if key in self.keys:
            i = self.keys.index(key)
            if 0 <= i+delta < len(self.keys):
                self.order_manual = True
                self.keys.insert(i+delta, self.keys.pop(i))
                self.rebuild(key)

    def sort(self, col):
        self.reverse = not getattr(self, "reverse", True)
        if col == 1:
            def order(key):
                try:
                    return float(self.table.item(self.rows[key], 1).text())
                except (KeyError, ValueError):
                    return float("-inf")
        else:
            order = lambda key: (group(key), NAMES[key])
        self.order_manual = True
        self.keys.sort(key=order, reverse=self.reverse)
        self.rebuild()

    def plot(self):
        key = self.selected()
        if key in LIVE:
            self.w.charts.add_signal(key)
            self.w.report(f"{NAMES[key]} 已加入波形")
        else:
            self.w.report("该量没有连续采样时基，仅保留最近读数。")
