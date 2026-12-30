"""One live view of the sample stream and explicitly labelled diagnostic pins."""

from datetime import datetime
from time import monotonic

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHeaderView, QLabel, QLineEdit, QScrollArea, QSizePolicy,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from .diagnostics import DRIVE_FIELDS, ENCODER_FIELDS, FAULT_FIELDS, PWM_FIELDS
from .diagnostic_values import COUNTERS
from .panels import label
from .telemetry import PANELS, ADC_PANELS, ENCODER_PANELS, E4_PANELS, MEANINGS, display_value, meaning


DEFAULT = ("ia_a", "ib_a", "ic_a", "id_a", "iq_a", "speed_mm_s", "position_mm", "qep_count")
LIVE = {line[1]: (line[0], unit, line)
        for _, unit, lines in PANELS + ADC_PANELS + ENCODER_PANELS + E4_PANELS for line in lines}


def matches(query, names):
    """An exact symbol wins over incidental substrings in diagnostic keys."""
    def compact(value):
        return "".join(value.casefold().split())
    q = compact(query)
    if not q:
        return set(names)
    exact, partial = set(), set()
    for key, name in names.items():
        terms = [compact(v) for v in (key, name, MEANINGS.get(key, ""))]
        if q in terms:
            exact.add(key)
        elif any(q in term for term in terms):
            partial.add(key)
    return exact or partial


SNAP = {key: title for key, title, _ in DRIVE_FIELDS + ENCODER_FIELDS + FAULT_FIELDS + PWM_FIELDS + COUNTERS
        if key not in ("speed", "position")}
SNAP.update(frozen_frame="诊断采样", rt_frame="实时帧编号")
FIELDS = {key: title for key, (title, _, _) in LIVE.items()} | {"diag." + k: v for k, v in SNAP.items()}


class FeedbackStrip(QScrollArea):
    stale_seconds = .75

    def __init__(self):
        super().__init__()
        self.received = None
        self.clock = "—"
        self.values, self.titles = {}, {}
        self.setWidgetResizable(True)
        self.setFixedHeight(76)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.panel = QFrame(objectName="feedbackStrip")
        self.setWidget(self.panel)
        self.grid = QGridLayout(self.panel)
        self.grid.setContentsMargins(14, 5, 14, 6)
        self.grid.setVerticalSpacing(0)
        self.status = QLabel("在线反馈\n等候", self.panel)
        self.status.hide()
        for key, title in FIELDS.items():
            self.titles[key] = QLabel(title, self.panel, objectName="measureName")
            self.titles[key].setToolTip(meaning(key, title))
            value = QLabel("—", self.panel, objectName="measureValue")
            value.setAccessibleName(MEANINGS.get(key, title))
            value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            value.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            self.values[key] = value
        self.choose(DEFAULT)

    def choose(self, keys):
        self.keys = keys
        width = max(110, self.values["ia_a"].fontMetrics().horizontalAdvance("-1.0e+300") + 12)
        self.panel.setMinimumWidth(32 + width * len(keys))
        for column in range(1, 9):
            self.grid.setColumnStretch(column, 0)
        for key, value in self.values.items():
            for item in (value, self.titles[key]):
                self.grid.removeWidget(item)
                item.hide()
        for column, key in enumerate(keys, 1):
            self.grid.setColumnStretch(column, 1)
            title, value = self.titles[key], self.values[key]
            title.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            if key in LIVE:
                title.setText(f"{FIELDS[key]}  /  {LIVE[key][1]}")
            for row, item in enumerate((title, value)):
                self.grid.addWidget(item, row, column)
                item.show()

    def clear_values(self, reason, state="等候"):
        self.received = None
        self.status.setText(f"在线反馈\n{state}")
        self.setToolTip(reason)
        for key in LIVE:
            self.values[key].setText("—")
            self.values[key].setToolTip("")

    def reset_session(self):
        self.clear_values("等待本次连接的有效样本")

    def update_sample(self, sample):
        self.received = monotonic()
        self.clock = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        self.status.setText("在线反馈\n实时")
        self.setToolTip("按同帧有效组及通道有效位显示")
        self.values["ic_a"].setToolTip("AN706 CH3 独立测量" if sample.get("adc_schema") == 2
                                       else "由两相测得的电流计算，Ic = −(Ia + Ib)。")
        for key, (_, _, series) in LIVE.items():
            reading = display_value(sample, series)
            value = self.values[key]
            digits = "—" if reading is None else (str(reading) if isinstance(reading, int)
                     and (key == "qep_count" or key.endswith("_raw")) else f"{reading:.4f}")
            if reading is not None and (len(digits) > 11 or (value.width() > 0 and
                    value.fontMetrics().horizontalAdvance(digits) > value.width())):
                digits = f"{reading:.1e}"
                if value.fontMetrics().horizontalAdvance(digits) > value.width():
                    digits = f"{reading:.0e}"
            if value.text() != digits:
                value.setText(digits)
            if key != "ic_a":
                tip = meaning(key, LIVE[key][0]) + (f"  /  {reading} {LIVE[key][1]}" if reading is not None else "")
                if value.toolTip() != tip:
                    value.setToolTip(tip)

    def expire(self):
        if self.received is not None and monotonic() - self.received >= self.stale_seconds:
            self.clear_values("超过 0.75 秒未收到新 tick", "过期")
            return True
        return False


class Watch(QWidget):
    def __init__(self, strip, diag, settings):
        super().__init__()
        self.strip, self.diag, self.settings = strip, diag, settings
        layout = QVBoxLayout(self)
        self.search = QLineEdit(placeholderText="搜索中文名或工程字段")
        self.search.textChanged.connect(self.filter)
        layout.addWidget(self.search)
        self.hint = label("勾选 4–8 项固定到底栏，按设备配置保存在本机。")
        layout.addWidget(self.hint)
        self.table = QTableWidget(len(FIELDS), 5)
        self.table.setHorizontalHeaderLabels(["收藏 / 变量", "数值与单位", "工程字段", "来源与质量", "采集时刻"])
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        for column, width in enumerate((132, 107, 131, 112, 99)):
            self.table.setColumnWidth(column, width)
        layout.addWidget(self.table)
        for row, (key, title) in enumerate(FIELDS.items()):
            for col, text in enumerate((title, "—", key, "—", "—")):
                self.table.setItem(row, col, QTableWidgetItem(text))
            self.table.item(row, 0).setToolTip(meaning(key, title))
        self.profile({})
        self.table.itemChanged.connect(self.changed)

    def profile(self, info):
        self.path = "pins/" + str(info.get("build_id", info.get("application_id", "offline")))
        keys = self.settings.value(self.path, ",".join(DEFAULT)).split(",")
        self.apply(keys if 4 <= len(set(keys)) == len(keys) <= 8 and set(keys) <= FIELDS.keys() else DEFAULT)

    def apply(self, keys):
        self.table.blockSignals(True)
        for row, key in enumerate(FIELDS):
            self.table.item(row, 0).setCheckState(Qt.CheckState.Checked if key in keys else Qt.CheckState.Unchecked)
        self.table.blockSignals(False)
        self.strip.choose(keys)

    def changed(self, item):
        if item.column():
            return
        key = self.table.item(item.row(), 2).text()
        keys = list(self.strip.keys)
        if key in keys:
            keys.remove(key)
        else:
            keys.append(key)
        if not 4 <= len(keys) <= 8:
            self.hint.setText("请保留 4–8 项。已有 8 项时请先取消一项。")
            self.apply(self.strip.keys)
            return
        self.apply(keys)
        self.settings.setValue(self.path, ",".join(keys))
        self.hint.setText(f"已收藏 {len(keys)} 项 · 快照显示年龄，冻结不影响在线反馈。")

    def filter(self, text):
        found = matches(text, FIELDS)
        for row, key in enumerate(FIELDS):
            self.table.setRowHidden(row, key not in found)

    def refresh(self):
        diag = self.diag
        visible = self.isVisible()
        age = int(monotonic() - diag.received) if diag.snapshot else 0
        for row, key in enumerate(FIELDS):
            if not visible and key not in self.strip.keys:
                continue
            cell = self.strip.values[key]
            if key in LIVE:
                units = LIVE[key][1]
                value = cell.text()
                state = "实时 · 有效" if value != "—" else ("实时 · 无效" if self.strip.received else self.strip.status.text().split()[-1])
                stamp = self.strip.clock if self.strip.received else "—"
                value += " " + units
            else:
                name = key[5:]
                state = "历史快照" if diag.historical or age >= 5 else "快照"
                stamp = diag.clock_time if diag.snapshot else "—"
                state += f" {age}s" if diag.snapshot else " · 未读"
                field = diag.fields.get(name)
                value = field.text() if field else diag.counter_cells[name][0].text()
                if field and field.isHidden():
                    value = "—"
                if key in self.strip.keys:
                    heading = self.strip.titles[key]
                    heading.setText(f"{state} {FIELDS[key][:5]}")
                    cell.setText(cell.fontMetrics().elidedText(value, Qt.TextElideMode.ElideRight, cell.width()))
                    cell.setToolTip(f"{FIELDS[key]} · {value} · {diag.stamp.text()}")
            if visible:
                for col, text in ((1, value), (3, state), (4, stamp)):
                    item = self.table.item(row, col)
                    if item.text() != text:
                        item.setText(text)
                        item.setToolTip(text)
