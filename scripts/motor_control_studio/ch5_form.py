"""CH5 evidence and preview. Only a reviewed, live round can produce a draft."""
from decimal import Decimal
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QGridLayout, QGroupBox, QHBoxLayout, QLineEdit,
                               QMenu, QPushButton, QVBoxLayout, QWidget)

from .ch5 import ADC_RANGE, CH5_MODE, DCIN, P3, fit, p3_connected, valid_zero_load
from .ch5_store import compatible_windows, load_calibration, load_pending, measurement_profile, save_calibration
from .ch5_trend import has_points, recover_trend
from .ch5_window import STABLE_SAMPLES, stable_window, stats
from .telemetry import TICK_HZ
from .panels import FILE_IO, button, label
from .parameters import matched
from .e42_recording import zero_feedback


PRECHARGE_NOTICE = ("现场确认预充完成后点击「请求继电器吸合」，无已验证方法请勿操作。"
                    "P3 单侧电压或等待时间均不能证明预充完成。")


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
             f"工程名义值  {v['nominal_g']} V/count · G24 {v['nominal_q24']}（仅用于配套核对）"]
    if v["gain_q24"] is not None:
        lines.insert(1, f"量化候选  B16 {v['bias_q16']} · G24 {v['gain_q24']}  →  "
                        f"{v['deployed_b']} count，{v['deployed_g']} V/count")
    for key, name in (("fit_check", "拟合"), ("quantized_check", "量化")):
        c = v[key]
        if c:
            relative = "不适用" if c["relative_pct"] is None else f"{display_decimal(c['relative_pct']):+.6g}%"
            lines.append(f"{name}复核  预测 {display_decimal(c['predicted_v']):.10g} V · 偏差 "
                         f"{display_decimal(c['error_v']):+.7g} V · 绝对误差 {display_decimal(c['abs_error_v']):.7g} V · 相对 {relative}")
    lines.append(f"约 1% 仅作相对偏差参考，{v['coarse_limit_v']} V 压差粗筛与正式预充保护不变。")
    lines.extend(v["reasons"])
    return "\n".join(lines)


class BusForm(QGroupBox):
    def __init__(self, panel):
        super().__init__("CH5 标定")
        self.panel = panel
        self.studio = self.draft = self.context = None
        self.pending_checked = False
        self.pending_round = None
        self.windows = [None] * 3
        self.voltage_state = None
        self.revision = 0
        self.bindings = [None] * 3
        self.in_mode = False
        self.setMaximumWidth(1000)
        body = QVBoxLayout(self)
        body.setSpacing(8)

        self.editors = []

        def edit(hint):
            field = QLineEdit()
            field.setMaxLength(100)
            field.setMinimumWidth(55)
            field.setPlaceholderText(hint)
            field.setToolTip(hint)
            field.setAccessibleName(hint)
            field.textChanged.connect(self.invalidate)
            self.editors.append(field)
            return field

        self.measurement = QComboBox()
        self.measurement.addItem(DCIN, DCIN)
        self.measurement.addItem(P3, P3)
        self.measurement.setCurrentIndex(1)
        self.record_state = label("未记录")
        self.start_record = button("开启 PC 趋势", self.begin_record)
        self.start_record.setEnabled(False)
        top = QHBoxLayout()
        for item in (label("测点"), self.measurement, self.record_state, self.start_record):
            top.addWidget(item, int(item is self.record_state))
        body.addLayout(top)

        self.relay = label("继电器请求、逻辑与触点状态未知")
        body.addWidget(self.relay)
        self.enter_mode = QPushButton("进入独立标定")
        self.request_relay = QPushButton("请求继电器吸合")
        self.confirm_contact = QPushButton("确认触点已吸合")
        self.exit_mode = QPushButton("释放继电器并退出")
        switches = QHBoxLayout()
        for item in (self.enter_mode, self.request_relay, self.confirm_contact, self.exit_mode):
            switches.addWidget(item)
            item.setEnabled(False)
        body.addLayout(switches)
        self.precharge = label()
        body.addWidget(self.precharge)

        self.inputs, self.take, self.summaries = [], [], []
        self.collect, self.points = [], []
        points = QGridLayout()
        points.setColumnStretch(3, 1)
        for j, name in enumerate(("用途", "万用表实测 / V", "", "原码均值 / count  ·  PL 时段 / s")):
            points.addWidget(label(name, "metricName"), 0, j)
        body.addLayout(points)
        self.details = QCheckBox("窗口来源、游标取点与计算详情")
        form = QWidget()
        self.details.toggled.connect(form.setVisible)
        form.hide()
        grid = QGridLayout(form)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setColumnStretch(1, 1)
        self.origin = QComboBox()
        self.origin.addItems(("本次 PC 趋势", "已打开的历史趋势"))
        self.origin.currentIndexChanged.connect(self.invalidate)
        grid.addWidget(self.origin, 0, 0)
        grid.addWidget(label("用两个游标或可见区间取点。手填原码仅供预览。"), 0, 1, 1, 2)
        for j, name in enumerate(("用途", "原码 / count", "")):
            grid.addWidget(label(name, "metricName"), 1, j)
        for i, name in enumerate(("拟合 1", "拟合 2", "独立复核")):
            u = edit("实测电压")
            u.setAccessibleName(name + "实测电压")
            u.setMaximumWidth(157)
            n = edit("手填仅预览")
            self.inputs.append((u, n))
            self.collect.append(button("采集", lambda checked=False, i=i: self.capture(i, live=True), "primary"))
            self.points.append(label("待采集"))
            for j, item in enumerate((label(name, "diagValue"), u, self.collect[i], self.points[i])):
                points.addWidget(item, i+1, j)
            self.take.append(button("取选区", lambda checked=False, i=i: self.capture(i)))
            for j, item in enumerate((label(name), n, self.take[i])):
                grid.addWidget(item, 2+i*2, j)
            self.summaries.append(label())
            self.summaries[i].setTextFormat(Qt.TextFormat.PlainText)
            grid.addWidget(self.summaries[i], 3+i*2, 0, 1, 3)
            n.textChanged.connect(lambda _, i=i: self.unbind(i))
        self.preview = label("", "diagValue")
        self.error = label("", "diagValue")
        self.result = label()
        self.result.setTextFormat(Qt.TextFormat.PlainText)
        self.readback = label("未标定")
        self.chain = edit("测量链标识（可选，沿用原记录）")
        self.chain.setToolTip("同一硬件和 ADC 量程才可复用。未命名的记录仅匹配空标识。")
        self.recover = QPushButton("从 PC 趋势恢复")
        self.trends = QMenu(self.recover)
        self.trends.aboutToShow.connect(self.list_trends)
        self.recover.setMenu(self.trends)
        self.reuse = button("复用匹配记录", self.reuse_record)
        self.reuse.setToolTip("载入上次经设备回读、测量链与工程匹配的标定")
        self.persist = label()
        self.persist.setTextFormat(Qt.TextFormat.PlainText)
        records = QHBoxLayout()
        records.addWidget(label(ADC_RANGE))
        records.addWidget(self.chain, 1)
        records.addWidget(self.recover)
        records.addWidget(self.reuse)
        body.addWidget(self.preview)
        body.addWidget(self.error)
        body.addWidget(self.result)
        body.addLayout(records)
        body.addWidget(self.persist)
        body.addWidget(self.details)
        body.addWidget(form)
        self.zero = QCheckBox("首点已独立证实真零，ADC 量程有效且无削顶")
        self.zero.toggled.connect(self.invalidate)
        self.inputs[0][0].textChanged.connect(lambda _: self.zero.setChecked(False))
        grid.addWidget(self.zero, 8, 0, 1, 3)
        self.calculation = label()
        self.calculation.setTextFormat(Qt.TextFormat.PlainText)
        self.calculation.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        grid.addWidget(self.calculation, 9, 0, 1, 3)
        self.actual = label()
        grid.addWidget(self.actual, 10, 0, 1, 3)
        self.reviewed = QCheckBox("已核对同一测量链和三点，接受复核结果")
        self.reviewed.toggled.connect(self.withdraw)
        self.reviewed.clicked.connect(lambda checked: checked and self.calculate())
        body.addWidget(self.reviewed)
        self.compute = button("计算并复核", self.calculate)
        self.apply = button("仅应用 CH5", lambda: panel.submit_bus(True), "primary")
        self.revoke = button("撤销换算", lambda: panel.submit_bus(False))
        actions = QHBoxLayout()
        for item in (self.compute, self.apply, self.revoke):
            actions.addWidget(item)
        body.addLayout(actions)
        body.addWidget(self.readback)
        self.apply.setEnabled(False)
        self.revoke.setEnabled(False)
        self.measurement.currentIndexChanged.connect(self.point_changed)
        self.measurement.currentIndexChanged.connect(self.conditions_changed)
        for edit_field in (self.chain, *(pair[0] for pair in self.inputs)):
            edit_field.textChanged.connect(self.conditions_changed)
        self.point_changed()
        self.result.setText("填实测电压后点采集。两点拟合，第三点单独复核。")

    def point_changed(self):
        self.invalidate()
        p3 = self.measurement.currentData() == P3
        self.precharge.setText(PRECHARGE_NOTICE if p3 else "直接测 DCIN1+ 时继电器保持释放。")

    def focus_capture(self):
        self.details.setChecked(False)
        scroll = self.studio.device.stack.currentWidget()
        QTimer.singleShot(0, self, lambda: scroll.ensureWidgetVisible(self, 0, 5))

    def begin_record(self):
        w = self.studio
        if w and w.e4.active and not w.trend_file and w.start_trend_button.isEnabled():
            w.choose_trend_file()

    def point_conditions(self, i):
        return dict(voltage_v=self.inputs[i][0].text().strip(), measurement=self.measurement.currentData(),
                    chain=self.chain.text().strip())

    def conditions_changed(self):
        changed = []
        for i, bound in enumerate(self.bindings):
            if bound:
                if self.point_conditions(i) != bound:
                    self.discard(i)
                    changed.append(str(i + 1))
        if changed:
            self.persist.clear()
            self.result.setText("第 " + "、".join(changed) + " 行读数或测量条件已变，请重新载入或采集")

    def discard(self, i):
        self.unbind(i)
        self.inputs[i][1].clear()
        self.points[i].setText("待采集")

    def unbind(self, i):
        self.windows[i] = self.bindings[i] = None
        if i == 0:
            self.zero.setChecked(False)
        self.summaries[i].clear()
        self.points[i].setText("手填预览" if self.inputs[i][1].text() else "待采集")
        self.collect[i].setText("采集")

    def bind_window(self, i, v):
        self.inputs[i][1].setText(v["mean"] or "")
        self.windows[i] = v
        self.bindings[i] = self.point_conditions(i)
        self.collect[i].setText("重采")
        avg = f"{display_decimal(v['mean']):.9g}" if v["mean"] else "无效"
        self.points[i].setText(f"{avg}  ·  {v['first_tick']/TICK_HZ:.3f} – {v['last_tick']/TICK_HZ:.3f}")
        sigma = f"{v['sigma']:.5g}" if v["sigma"] is not None else "未知"
        self.summaries[i].setText(
            f"{v['record']} · boot {v['boot']} / {v['net_boot']} · tick {v['first_tick']}～{v['last_tick']}\n"
            f"有效 {v['n']}/{v['observed']} · 重复 {v['duplicates']} · 削顶 {v['clipped']} · "
            f"范围 {v['minimum']}～{v['maximum']} · σ {sigma} · 峰峰 {v['peak_to_peak']} count · "
            f"校准 #{v['cal_version']} · CH5 #{v['bus_version']}  " + "、".join(v["reasons"]))

    def capture(self, i, live=False):
        self.invalidate()
        w = self.studio
        point = self.point_conditions(i)
        measurement = point["measurement"]
        try:
            if live and (not w or not w.trend_file or not w.experiments.pc or w.experiments.pc.duration is not None):
                raise ValueError("请先开启 PC 趋势记录，再采集本点")
            if not point["voltage_v"]:
                raise ValueError("请填写本点万用表实测电压")
            if live:
                current, sample = w.fresh_status(), w.e4.fresh_sample()
                if not current or not sample or not w.e4.calibrated(current, sample):
                    raise ValueError("等待本轮三相校准和新反馈")
                if measurement == P3 and not p3_connected(current["e4"]):
                    raise ValueError("P3 须在独立标定中确认吸合后取点")
                samples = []
                for _, row in reversed(w.timeline.rows):
                    if not row or row.get("e4_session") != w.experiments.pc.time:
                        break
                    samples.append(row)
                    if len(samples) == STABLE_SAMPLES:
                        break
                samples.reverse()
                if not samples or samples[-1]["tick"] != sample["tick"]:
                    raise ValueError("等待本次 PC 趋势更新")
                record = Path(w.trend_file.path).parent.name
                v = stable_window(samples, w.identity, record=record, measurement=measurement)
            else:
                samples, identity, record = selection(w, self.origin.currentIndex())
                v = stats(samples, identity, record=record, measurement=measurement)
        except ValueError as error:
            self.discard(i)
            self.result.setText(f"第 {i+1} 行待采集 · {error}")
            return
        v.update(point)
        self.bind_window(i, v)
        if i == 0:
            self.zero.setChecked(False)
        if w.e4.active:
            w.experiments.ch5_event("ch5_point", index=i, measurement=v["measurement"], window=v,
                                    voltage_v=self.inputs[i][0].text())
        if all(pair[0].text() and pair[1].text() for pair in self.inputs[:2]):
            self.calculate()
        else:
            self.result.setText("已采集 · 继续补齐拟合点")

    def reset(self):
        self.pending_checked = False
        for field in self.editors:
            field.clear()
        for i in range(3):
            self.unbind(i)
        self.zero.setChecked(False)
        self.details.setChecked(False)
        self.in_mode = False
        self.measurement.setEnabled(True)
        self.measurement.setCurrentIndex(1)
        self.precharge.setText(PRECHARGE_NOTICE)
        self.relay.setText("继电器请求、逻辑与触点状态未知")
        self.record_state.setText("未记录")
        self.start_record.show()
        self.start_record.setEnabled(False)
        if self.studio:
            self.chain.setText(self.studio.settings.value("ch5Chain", ""))
        self.persist.clear()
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
        self.pending_round = None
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
        self.revision += 1
        self.withdraw()
        field = self.sender()
        if field in (*self.inputs[0], *self.inputs[1], self.zero, self.measurement):
            self.preview.clear()
            self.error.clear()
        elif field in self.inputs[2]:
            self.error.clear()
        self.reviewed.setChecked(False)
        self.reviewed.setText("已核对同一测量链和三点，接受复核结果")
        self.calculation.clear()

    def save_verified(self, evidence):
        """Only save the reviewed measurements after the new configuration was read back."""
        w = self.studio
        if not w or not evidence or not evidence.get("eligible"):
            return
        chain = evidence["chain"]
        root, identity = w.library.root, dict(w.identity)

        def saved(path):
            w.settings.setValue("ch5Chain", chain)
            if identity == w.identity:
                self.persist.setText(f"已保存 · {path.parent.name}/{path.name}")
                w.experiments.ch5_event("ch5_saved", chain=chain, record=path.name,
                                        measurement=evidence["measurement"])

        self.persist.setText("正在保存标定记录")
        w.library.jobs.submit(lambda: save_calibration(root, evidence, identity, chain), saved, self.persist.setText)

    def list_trends(self):
        """Choose a specific archived session, even when no device is connected."""
        self.trends.clear()
        for path, data in sorted(self.studio.experiments.index.items(), reverse=True,
                                 key=lambda item: Path(item[0]).parent.name):
            if has_points(data):
                action = self.trends.addAction(Path(path).parent.name.replace("&", "&&"))
                action.triggered.connect(lambda checked=False, p=path: self.reuse_record(trend=p))
        if not self.trends.actions():
            self.trends.addAction("未找到三点记录，请在实验记录中导入目录").setEnabled(False)

    def reuse_record(self, *, trend=None):
        w = self.studio
        if not w or (not w.identity and not trend):
            self.persist.setText("回读记录需配套工程 · 离线请选「从 PC 趋势恢复」")
            return
        self.invalidate()
        chain = self.chain.text().strip()
        root, identity, revision = w.library.root, dict(w.identity), self.revision

        # A long CSV read must not let the operator approve the previous rows
        # as the new selection. Keep editing, STOP and acquisition responsive.
        def loading(active):
            for control in (self.reviewed, self.reuse, self.recover):
                control.setEnabled(not active)

        def failed(message):
            loading(False)
            self.persist.setText("未载入，保留当前测点 · " + message)

        def load():
            if trend:
                return recover_trend(trend, identity, chain)
            return load_calibration(root, identity, chain)

        def restore(result):
            loading(False)
            if (revision != self.revision or identity != w.identity or self.reviewed.isChecked()
                    or self.in_mode or root != w.library.root):
                self.persist.setText("设备或输入已变化，未覆盖当前测点")
                return
            self.populate(result)
            self.calculate()
            message = f"已载入原三点并重算 · {result['record_file']} · 待确认，未应用"
            if result["skipped_files"]:
                message += "\n已跳过损坏记录 " + "、".join(result["skipped_files"])
            self.persist.setText(message)
            if w.e4.active:
                w.experiments.ch5_event("ch5_reuse", chain=chain, measurement=result["measurement"],
                                        source=result["source"], record=result["record_file"],
                                        skipped_files=result["skipped_files"])

        loading(True)
        self.persist.setText("正在核对原始窗口…" if trend else "正在查找匹配记录…")
        w.library.jobs.submit(load, restore, failed, executor=FILE_IO)

    def populate(self, result):
        self.invalidate()
        self.measurement.setCurrentIndex(self.measurement.findData(result["measurement"]))
        for i, window in enumerate(result["windows"]):
            self.inputs[i][0].setText(result["pairs"][i][0])
            self.bind_window(i, window)
        self.zero.setChecked(result["zero"])

    def offer_pending(self):
        # Once per fresh feedback round. Never override an edited or withdrawn
        # proposal, or carry a proposal forward across a configuration change.
        self.pending_checked = True
        if self.panel.applied.mask & 16 or any(self.windows) or any(f.text() for row in self.inputs for f in row):
            return
        w = self.studio
        try:
            result = load_pending(w.library.root, w.identity, self.chain.text())
        except (OSError, ValueError) as exc:
            self.persist.setText(f"未载入 CH5 待下发配置 · {exc}")
            return
        if result:
            self.populate(result)
            self.review_pending()
            self.persist.setText(f"已接受的实测结果 · {result['source']} · 待确认同一套实物，未下发")

    def review_pending(self):
        self.reviewed.setText("三点实测复核已接受 · 应用时确认同一套实物")
        self.reviewed.setChecked(True)
        self.calculate()
        if self.draft:
            self.pending_round = self.context[:-1]  # exclude the PC recording

    def evaluate(self):
        pairs = [[edit.text() for edit in pair] for pair in self.inputs]
        for i, window in enumerate(self.windows):
            if window and self.point_conditions(i) != self.bindings[i]:
                raise ValueError(f"第 {i+1} 行读数或测量条件已变，请重采")
        return fit(pairs, self.zero.isChecked(), windows=self.windows, reviewed=self.reviewed.isChecked(),
                   measurement=self.measurement.currentData(), chain=self.chain.text().strip())

    def calculate(self):
        self.withdraw()
        self.calculation.clear()
        missing = [str(i+1) for i, window in enumerate(self.windows) if not window]
        if missing and self.reviewed.isChecked():
            self.reviewed.setChecked(False)
            self.result.setText("第 " + "、".join(missing) + " 行缺少同窗数据，请重采或载入原记录")
            return
        try:
            v = self.evaluate()
        except (ArithmeticError, ValueError) as error:
            self.result.setText(str(error))
            return
        preview = f"增益 {display_decimal(v['g']):.10g} V/count   ·   偏置 {display_decimal(v['b']):.10g} count"
        if v["gain_q24"] is not None:
            preview += f"   ·   G24 {v['gain_q24']}   ·   B16 {v['bias_q16']}"
        self.preview.setText(preview)
        check = v["quantized_check"]
        if check and check["relative_pct"] is not None:
            self.error.setText(f"量化后预测 {display_decimal(check['predicted_v']):.8f} V   ·   "
                               f"偏差 {display_decimal(check['error_v']):+.6f} V "
                               f"（{display_decimal(check['relative_pct']):+.6f}%）   ·   约 1% 仅供参考")
        else:
            self.error.setText("待独立复核")
        self.calculation.setText(details_text(v))
        w = self.studio
        context = self.live_context()
        if not v["eligible"]:
            message = "仅预览 · " + ("、".join(v["reasons"]) if self.reviewed.isChecked() else v["reasons"][0])
        elif self.in_mode:
            message = "请释放继电器并退出独立标定后再复核"
            self.reviewed.setChecked(False)
        elif w and w.e4.active and not w.trend_file:
            message = "仅预览 · 请开启 PC 长时趋势记录下发与回读，再重新复核"
            self.reviewed.setChecked(False)
        elif not context or not compatible_windows(self.windows, measurement_profile(w.identity, self.chain.text())):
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
                    or state["flags"] & CH5_MODE or not zero_feedback(state)
                    or state["drive_status"] & 16 or state.get("first_reason") != 0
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

    def refresh_status(self):
        w = self.studio
        if not w:
            return
        recording = bool(w.trend_file and w.experiments.pc and w.experiments.pc.duration is None)
        self.record_state.setText("PC 趋势记录中" if recording else "未记录")
        self.start_record.setVisible(not recording)
        self.start_record.setEnabled(not recording and w.start_trend_button.isEnabled())
        s = (w.fresh_status() or {}).get("e4")
        if not s:
            self.relay.setText("继电器请求、逻辑与触点状态未知")
            if self.measurement.currentData() == P3:
                self.precharge.setText(PRECHARGE_NOTICE)
            return
        flags = s.get("flags", 0)
        mode = bool(flags & CH5_MODE)
        if mode and not self.in_mode:
            self.measurement.setCurrentIndex(1)
        self.in_mode = mode
        self.measurement.setEnabled(not mode)
        requested = s.get("target", 0) != 0
        logic = bool(s.get("drive_status", 0) & 1)
        contact = requested and logic and bool(flags & 64)
        self.relay.setText(f"{'独立标定' if mode else '继电器'} · 请求{'吸合' if requested else '释放'} · "
                           f"RELCON 逻辑{'开' if logic else '关'} · 触点{'已确认吸合' if contact else '未核实'}")
        if p3_connected(s):
            self.precharge.setText("人工预充许可已生效 · 触点已确认 · 空载稳定后测 P3，结束后释放继电器并退出。")
        elif mode and flags & 32:
            self.precharge.setText("人工预充许可已生效 · 请现场确认触点吸合后再测 P3。")
        elif self.measurement.currentData() == P3:
            self.precharge.setText(PRECHARGE_NOTICE)

    def refresh_permissions(self, available):
        self.refresh_status()
        context = self.live_context() if available else None
        if context and not self.pending_checked:
            self.offer_pending()
        e = getattr(self.studio, "e4", None)
        self.revoke.setToolTip("请开启 PC 长时趋势记录撤销与回读" if e and not self.studio.trend_file else "")
        if not context and e and e.pending and e.pending[0] in (self.apply, self.revoke):
            e.cancel()
        if self.context and self.context != context:
            # Retain only an untouched local proposal, never its confirmation.
            proposal = self.pending_round
            self.invalidate()
            self.pending_round = proposal
            self.result.setText("本轮资格已变化 · 请重新核对")
        if context and self.pending_round and not self.draft:
            proposal, self.pending_round = self.pending_round, None
            if context[:-1] == proposal:
                self.review_pending()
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
