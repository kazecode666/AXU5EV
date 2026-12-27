"""CH5 independent meter pairs and fixed-point deployment."""
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN, localcontext

from PySide6.QtWidgets import QCheckBox, QGridLayout, QGroupBox, QLineEdit
from .panels import button, label
from .parameters import E4_BUILD, config_for


def quantize(value, bits):
    code = int((value * (1 << bits)).to_integral_value(rounding=ROUND_HALF_EVEN))
    if not -2**31 <= code < 2**31:
        raise ValueError("定点系数越界")
    return code


def fit(rows, zero, source, nominal):
    if not source.strip() or len(rows) != 3:
        raise ValueError("填写同窗记录编号和三个独立测量点")
    with localcontext() as ctx:
        ctx.prec = 50
        c = config_for(dict(build_id=E4_BUILD))["values"]
        policy = c["e4"]
        points = [(Decimal(u), Decimal(n)) for u, n in rows]
        if any(not u.is_finite() or not n.is_finite() or not 0 <= u <= c["udc_max"] or
               not -32768 < n < 32767 for u, n in points):
            raise ValueError("检查量程、原码与削顶")
        (u1, n1), (u2, n2), (u3, n3) = points
        if len({n1, n2, n3}) < 3 or len({u1, u2, u3}) < 3 or not policy["vdc_lo_mv"] <= u3 * 1000 <= policy["vdc_hi_mv"]:
            raise ValueError("测量点须独立，复核点取工作区")
        if (u1 == 0 or u2 == 0) and not (zero and u1 == 0) or zero and u1 != 0:
            raise ValueError("仅在独立核实真实零输入且未削顶时使用零窗")
        g = (u2 - u1) / (n2 - n1)
        if g <= 0:
            raise ValueError("斜率异常，请检查测点与极性")
        b = n1 if zero else n1 - u1 / g
        gain, bias = quantize(g, 24), quantize(b, 16)
        if gain != nominal:
            raise ValueError(f"斜率 Q24 {gain} ≠ {nominal}，核查来源并重建配套参数")
        gd, bd = Decimal(gain) / 2**24, Decimal(bias) / 2**16
        residual = gd * (n3 - bd) - u3
        if abs(residual) * 1000 > policy["vdc_diff_mv"]:
            raise ValueError(f"第三点偏差 {residual:+.5f} V 超出预充压差预算，请核查")
        return dict(source=source.strip(), pairs=rows, zero=zero, bias_q16=bias, gain_q24=gain,
                    b=str(b), g=str(g), deployed_b=str(bd), deployed_g=str(gd),
                    delta_b=str(bd-b), delta_g=str(gd-g), check_error_v=str(residual))


class BusForm(QGroupBox):
    def __init__(self, panel):
        super().__init__("CH5 标定")
        self.panel = panel
        grid = QGridLayout(self)
        self.readback = label("未标定")
        grid.addWidget(self.readback, 0, 0, 1, 3)
        self.details = QCheckBox("同窗实测与部署详情")
        grid.addWidget(self.details, 1, 0, 1, 3)
        grid.addWidget(label("DCIN1+ 对 MOT_GND / V"), 2, 1)
        grid.addWidget(label("同窗原码均值 / count"), 2, 2)
        self.inputs = []
        for i, title in enumerate(("拟合 1", "拟合 2", "独立复核"), 3):
            grid.addWidget(label(title), i, 0)
            pair = []
            for j, hint in enumerate(("DCIN1+ 对 MOT_GND / V", "同窗 CH5 原码均值 / count"), 1):
                edit = QLineEdit()
                edit.setPlaceholderText(hint)
                edit.setMaxLength(28)
                edit.textChanged.connect(self.invalidate)
                grid.addWidget(edit, i, j)
                pair.append(edit)
            self.inputs.append(pair)
        self.source = QLineEdit()
        self.source.setPlaceholderText("仪表与窗口记录编号")
        self.source.textChanged.connect(self.invalidate)
        grid.addWidget(self.source, 6, 0, 1, 2)
        self.zero = QCheckBox("首点真零且未削顶")
        self.zero.toggled.connect(self.invalidate)
        grid.addWidget(self.zero, 6, 2)
        self.result = label("测量未知时留空")
        grid.addWidget(self.result, 7, 0, 1, 3)
        self.compute = button("计算并复核", self.calculate)
        self.apply = button("仅应用 CH5", lambda: panel.submit_bus(True), "primary")
        self.revoke = button("撤销换算", lambda: panel.submit_bus(False))
        for j, item in enumerate((self.compute, self.apply, self.revoke)):
            grid.addWidget(item, 8, j)
        self.details.toggled.connect(self.expand)
        self.draft = None
        self.expand(False)

    def expand(self, show):
        grid = self.layout()
        for i in range(grid.count()):
            if grid.getItemPosition(i)[0] >= 2:
                grid.itemAt(i).widget().setVisible(show)

    def reset(self):
        for pair in self.inputs:
            for field in pair:
                field.clear()
        self.source.clear()
        self.zero.setChecked(False)
        self.details.setChecked(False)
        self.invalidate()

    def invalidate(self):
        self.draft = None
        self.apply.setEnabled(False)
        self.result.setText("待计算 · 核实窗口一致、无削顶")

    def calculate(self):
        self.invalidate()
        c = config_for(dict(build_id=E4_BUILD))["values"]
        try:
            rows = [[edit.text() for edit in pair] for pair in self.inputs]
            v = fit(rows, self.zero.isChecked(), self.source.text(), c["u_q24"])
        except (InvalidOperation, ArithmeticError, ValueError) as error:
            self.result.setText(str(error) if isinstance(error, ValueError) else "请填写有效的电压和原码")
            return
        self.draft = v
        self.result.setText(f"拟合 b {float(v['b']):.7f} · g {float(v['g']):.12g} V/count\n"
                            f"部署 Q16 {v['bias_q16']} · Q24 {v['gain_q24']}    "
                            f"Δb {float(v['delta_b']):.3g} · Δg {float(v['delta_g']):.3g}\n"
                            f"第三点偏差 {float(v['check_error_v']):+.6f} V · 按仪表与记录复核")
        self.panel.update_controls()
