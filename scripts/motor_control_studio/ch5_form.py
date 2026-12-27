"""CH5 evidence and preview. Only a reviewed, live round can produce a draft."""
from decimal import Decimal
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QComboBox, QGridLayout, QGroupBox, QLineEdit, QWidget

from .ch5 import fit, valid_zero_load
from .ch5_window import stats
from .panels import button, label
from .parameters import matched
from .e42_recording import zero_feedback


def selection(w, history):
    """Use the two cursor indices, otherwise the visible chart span, including gap markers."""
    if history:
        view = w.experiments
        path = view.opened_path
        if (not path or view.selected() != path or w.records.csv_job or not w.records.raw_path
                or str(w.records.raw_path.absolute()) != path or
                view.stack.currentWidget() is not w.records or Path(path).name != "trend.csv"):
            raise ValueError("请在实验记录中选中并打开同一份 PC 趋势")
        entry = view.index.get(path, {})
        identity = entry.get("device") or {}
        record = Path(path).parent.name
        chart = w.records.charts
    else:
        pc = w.experiments.pc
        if not (w.e4.active and w.trend_file and pc and pc.duration is None):
            raise ValueError("请先开始 PC 长时趋势，或选择已打开的历史趋势")
        chart, identity = w.charts, w.identity
        record = Path(w.trend_file.path).parent.name
    if not chart.rows or not chart.indices:
        raise ValueError("趋势暂无可用观测")
    if len(chart.positions) == 1:
        raise ValueError("请设置第二个游标，或清除游标后使用可见区间")
    if len(chart.positions) == 2:
        left, right = sorted(chart.positions)
        rows = chart.rows[left:right+1]
    else:
        left, right = chart.plots[chart.indices[0]].getViewBox().viewRange()[0]
        rows = [row for x, row in zip(chart.x, chart.rows) if left <= x <= right]
    samples = [row for _, row in rows]
    if not history and any(s and s.get("e4_session") != pc.time for s in samples):
        raise ValueError("区间跨 PC 记录，请缩小选区")
    return samples, identity, record


def display_decimal(text):
    # A calculated zero can have an exponent such as 0E-49.
    return Decimal(text) or Decimal(0)


def details_text(v):
    lines = [f"拟合  b = {display_decimal(v['b']):.15g} count，g = {display_decimal(v['g']):.15g} V/count",
             f"工程认可  {v['nominal_g']} V/count · G24 {v['nominal_q24']}（e4_motor.json）"]
    if v["gain_q24"] is not None:
        lines.insert(1, f"量化候选  B16 {v['bias_q16']} · G24 {v['gain_q24']}  →  "
                        f"{v['deployed_b']} count，{v['deployed_g']} V/count")
    for key, name in (("fit_check", "拟合"), ("quantized_check", "量化")):
        c = v[key]
        if c:
            relative = "不适用" if c["relative_pct"] is None else f"{display_decimal(c['relative_pct']):+.6g}%"
            lines.append(f"{name}复核  预测 {display_decimal(c['predicted_v']):.10g} V · 偏差 "
                         f"{display_decimal(c['error_v']):+.7g} V · 绝对误差 {display_decimal(c['abs_error_v']):.7g} V · 相对 {relative}")
    lines.append(f"预充压差 {v['coarse_limit_v']} V 仅粗筛。最大绝对误差加仪表不确定度须在允许误差内。")
    lines.extend(v["reasons"])
    return "\n".join(lines)


class BusForm(QGroupBox):
    def __init__(self, panel):
        super().__init__("CH5 标定")
        self.panel = panel
        self.studio = self.draft = self.context = None
        self.windows = [None] * 3
        self.voltage_state = None
        self.setMaximumWidth(1000)
        body = QGridLayout(self)
        self.readback = label("未标定")
        self.result = label("仅看原码可留空。两点拟合后另取工作区独立复核点。")
        self.details = QCheckBox("同窗实测与部署详情")
        body.addWidget(self.readback, 0, 0)
        body.addWidget(self.result, 1, 0)
        body.addWidget(self.details, 2, 0)
        form = QWidget()
        body.addWidget(form, 3, 0)
        form.hide()
        self.details.toggled.connect(form.setVisible)
        grid = QGridLayout(form)
        grid.setContentsMargins(0, 0, 0, 0)
        for column in range(1, 6):
            grid.setColumnStretch(column, 2 if column == 2 else 1)
        self.origin = QComboBox()
        self.origin.addItems(("本次 PC 趋势", "已打开的历史趋势"))
        self.origin.currentIndexChanged.connect(self.invalidate)
        grid.addWidget(self.origin, 0, 0, 1, 2)
        grid.addWidget(label("DCIN1+ 对 MOT_GND。选两个游标或可见区间，逐点填入。接表、换档、供电变化须分段。"),
                       0, 2, 1, 5)
        self.editors = []

        def edit(hint):
            field = QLineEdit()
            field.setMaxLength(100)
            field.setPlaceholderText(hint)
            field.setToolTip(hint)
            field.textChanged.connect(self.invalidate)
            self.editors.append(field)
            return field

        for j, title in enumerate(("测点", "仪表 U / V", "均值 N / count", "供电状态", "档位 / V", "表峰峰 / V", "取原码")):
            grid.addWidget(label(title), 1, j)
        self.inputs, self.conditions, self.take, self.summaries = [], [], [], []
        for i, name in enumerate(("拟合 1", "拟合 2", "独立复核")):
            pair = [edit("同窗仪表均值"), edit("手填仅预览")]
            fields = [edit("供电与触点"), edit("直流量程"), edit("仪表波动")]
            self.inputs.append(pair)
            self.conditions.append(fields)
            self.take.append(button("填入", lambda checked=False, i=i: self.capture(i)))
            title = label(name)
            title.setWordWrap(False)
            for j, item in enumerate((title, *pair, *fields, self.take[i])):
                grid.addWidget(item, i*2+2, j)
            self.summaries.append(label())
            self.summaries[i].setTextFormat(Qt.TextFormat.PlainText)
            grid.addWidget(self.summaries[i], i*2+3, 0, 1, 7)
            pair[1].textChanged.connect(lambda _, i=i: self.unbind(i))
            for field in fields:
                field.textChanged.connect(lambda _, i=i: self.unbind(i))

        self.source, self.meter, self.accuracy = edit("测量记录编号 / 复核人"), edit("仪表型号及编号"), edit("档位精度")
        self.uncertainty_v, self.tolerance_v, self.basis = edit("不确定度 / V"), edit("允许误差 / V"), edit("误差评审依据")
        for row, fields in ((8, (self.source, self.meter, self.accuracy)),
                            (10, (self.uncertainty_v, self.tolerance_v, self.basis))):
            for j, field in enumerate(fields):
                grid.addWidget(label(field.placeholderText()), row, j*2, 1, 3 if j == 2 else 2)
                grid.addWidget(field, row+1, j*2, 1, 3 if j == 2 else 2)
        self.zero = QCheckBox("首点已独立证实真零，量程有效且无削顶")
        self.zero.toggled.connect(self.invalidate)
        for item in (self.inputs[0][0], self.meter, self.accuracy, self.source):
            item.textChanged.connect(lambda _: self.zero.setChecked(False))
        grid.addWidget(self.zero, 12, 0, 1, 7)
        self.calculation = label()
        self.calculation.setTextFormat(Qt.TextFormat.PlainText)
        self.calculation.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        grid.addWidget(self.calculation, 13, 0, 1, 7)
        self.reviewed = QCheckBox("已核对同步稳定、线性区、点间显著分离、第三点独立及误差依据")
        self.reviewed.toggled.connect(self.withdraw)
        grid.addWidget(self.reviewed, 14, 0, 1, 7)
        self.compute = button("计算并复核", self.calculate)
        self.apply = button("仅应用 CH5", lambda: panel.submit_bus(True), "primary")
        self.revoke = button("撤销换算", lambda: panel.submit_bus(False))
        for j, item in enumerate((self.compute, self.apply, self.revoke)):
            grid.addWidget(item, 15, 2*j, 1, 3 if j == 2 else 2)
        self.actual = label()
        grid.addWidget(self.actual, 16, 0, 1, 7)
        self.apply.setEnabled(False)
        self.revoke.setEnabled(False)

    def unbind(self, i):
        self.windows[i] = None
        if i == 0:
            self.zero.setChecked(False)
        self.summaries[i].clear()

    def capture(self, i):
        self.invalidate()
        self.unbind(i)
        supply, span, fluctuation = (field.text() for field in self.conditions[i])
        try:
            samples, identity, record = selection(self.studio, self.origin.currentIndex())
            v = stats(samples, identity, record=record, supply=supply, meter_range=span, fluctuation_v=fluctuation)
        except ValueError as error:
            self.result.setText(str(error))
            return
        self.inputs[i][1].setText(v["mean"] or "")
        self.windows[i] = v
        sigma = f"{v['sigma']:.5g}" if v["sigma"] is not None else "未知"
        v = {k: value if value is not None else "未知" for k, value in v.items()}
        self.summaries[i].setText(
            f"{record} · boot {v['boot']} / {v['net_boot']} · tick {v['first_tick']}～{v['last_tick']}\n"
            f"有效 {v['n']}/{v['observed']} ({v['valid_rate']:.1%}) · 重复 {v['duplicates']} · 削顶 {v['clipped']} · "
            f"范围 {v['minimum']}～{v['maximum']} · σ {sigma} · 峰峰 {v['peak_to_peak']} count  "
            + "、".join(v["reasons"]))

    def reset(self):
        for field in self.editors:
            field.clear()
        for i in range(3):
            self.unbind(i)
        self.zero.setChecked(False)
        self.details.setChecked(False)
        self.actual.clear()
        self.readback.setText("当前设备未知 · 可离线预览")
        self.revoke.setEnabled(False)
        self.invalidate()

    def update_voltage(self, version, valid, initial=False):
        state = version, valid
        if initial or self.voltage_state is not None and self.voltage_state != state:
            self.voltage_state = state
            text = "已应用 · 三相校准保持" if valid else "配置已回读 · 当前电压无效"
            self.result.setText(f"CH5 #{version} {text}")
        return self.result.text()

    def withdraw(self):
        self.voltage_state = None
        self.draft = self.context = None
        self.apply.setEnabled(False)
        controller = getattr(self.studio, "e4", None)
        if controller and controller.pending and controller.pending[0] in (self.apply, self.revoke):
            controller.cancel()
        self.result.setText("待计算 · 两点拟合，第三点独立复核")

    def unconfirm(self, message):
        self.invalidate()
        self.revoke.setEnabled(False)
        self.result.setText(message)

    def invalidate(self):
        self.withdraw()
        self.reviewed.setChecked(False)
        self.calculation.clear()

    def evaluate(self):
        pairs = [[edit.text() for edit in pair] for pair in self.inputs]
        return fit(pairs, self.zero.isChecked(), self.source.text(), windows=self.windows,
                   meter=self.meter.text(), accuracy=self.accuracy.text(), reviewed=self.reviewed.isChecked(),
                   tolerance_v=self.tolerance_v.text(), uncertainty_v=self.uncertainty_v.text(), basis=self.basis.text())

    def calculate(self):
        self.withdraw()
        self.calculation.clear()
        try:
            v = self.evaluate()
        except (ArithmeticError, ValueError) as error:
            self.result.setText(str(error))
            return
        self.calculation.setText(details_text(v))
        w = self.studio
        context = self.live_context()
        if not v["eligible"]:
            message = "仅预览 · " + v["reasons"][0]
        elif w and w.e4.active and not w.trend_file:
            message = "仅预览 · 请开启 PC 长时趋势记录下发与回读，再重新复核"
            self.reviewed.setChecked(False)
        elif not context or any(x["firmware_commit"] != w.identity["firmware_commit"] for x in self.windows):
            message = "仅预览 · 核对本轮反馈、工程及三相校准后重新复核"
            self.reviewed.setChecked(False)
        else:
            self.context, self.draft = context, v
            message = "复核完成 · 可确认仅应用 CH5，尚未下发"
        self.result.setText(message)
        if w and w.e4.active:
            w.experiments.ch5_event("ch5_preview", preview=v, result=message)
        self.panel.update_controls()

    def live_context(self):
        w = self.studio
        if not w or not w.e4.active or not w.worker or w.disconnecting or not matched(w.identity):
            return None
        e = w.e4
        s, sample = w.fresh_status(), e.fresh_sample()
        if (e.busy is not None or self.panel.operation or not s or not sample
                or not e.can_apply(s, sample) or not e.calibrated(s, sample)):
            return None
        boots = tuple(w.identity.get(k) for k in ("boot", "net_boot"))
        for row in (s, sample):
            state = row["e4"]
            if (not all(boots) or (row.get("boot"), row.get("net_boot")) != boots
                    or not zero_feedback(state) or state["drive_status"] & 16 or state.get("first_reason") != 0
                    or not state["flags"] & 8192 or state.get("bus_pending") != 0):
                return None
        if not valid_zero_load(sample):
            return None
        pc = w.experiments.pc
        if not (w.trend_file and pc and pc.evidence and pc.duration is None):
            return None
        return w.worker, boots, w.identity["params"], w.identity["firmware_commit"], self.panel.applied, pc

    def history_changed(self):
        if self.origin.currentIndex() and (self.draft or self.reviewed.isChecked()):
            self.invalidate()

    def refresh_permissions(self, available):
        context = self.live_context() if available else None
        e = getattr(self.studio, "e4", None)
        self.revoke.setToolTip("请开启 PC 长时趋势记录撤销与回读" if e and not self.studio.trend_file else "")
        if not context and e and e.pending and e.pending[0] in (self.apply, self.revoke):
            e.cancel()
        if self.context and self.context != context:
            self.invalidate()
            self.result.setText("本轮资格已变化 · 请重新核对")
        allowed = self.panel.e4_allowed
        self.apply.setEnabled(bool(context and self.draft and self.apply in allowed))
        self.revoke.setEnabled(bool(context and self.panel.applied.mask & 16 and self.revoke in allowed))

    def recheck(self, enable):
        live = self.live_context()
        if not enable:
            return bool(live and self.panel.applied.mask & 16)
        if live and live == self.context and self.draft and self.reviewed.isChecked():
            try:
                if self.evaluate() == self.draft:
                    return True
            except (ArithmeticError, ValueError):
                pass
        self.invalidate()
        return False
