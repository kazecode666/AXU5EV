"""Local conversion preview for the two calibration channels."""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from PySide6.QtWidgets import QComboBox, QDialog, QGridLayout, QLabel, QLineEdit


def gain_preview(text, from_q24):
    try:
        value = Decimal(text)
        if not value.is_finite():
            raise ValueError
        scaled = value if from_q24 else value * (1 << 24)
        rounded = scaled.to_integral_value(rounding=ROUND_HALF_UP)
        if from_q24 and rounded != value or not -(2**31) <= rounded < 2**31 or not rounded:
            raise ValueError
        return int(rounded), rounded / (1 << 24)
    except (InvalidOperation, ArithmeticError, ValueError):
        raise ValueError("需要非零 signed int32 Q24 范围内的增益") from None


class GainDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("ADC 增益换算")
        grid = QGridLayout(self)
        self.units = QComboBox()
        self.units.addItems(["输入 A/count", "输入 signed Q24"])
        grid.addWidget(self.units, 0, 0, 1, 2)
        self.channels = []
        for row, channel in enumerate(("A", "B"), 1):
            field, result = QLineEdit(), QLabel("—")
            grid.addWidget(QLabel(channel), row, 0)
            grid.addWidget(field, row, 1)
            grid.addWidget(result, row, 2)
            self.channels.append((field, result))
            field.textChanged.connect(self.refresh)
        grid.addWidget(QLabel("仅本地预览。半整数远离零取整，输出为量化后的增益。"), 3, 0, 1, 3)
        self.units.currentIndexChanged.connect(self.refresh)

    def refresh(self):
        for field, result in self.channels:
            try:
                q24, gain = gain_preview(field.text(), self.units.currentIndex() == 1)
                result.setText(f"{q24} Q24   /   {gain:f} A/count")
            except ValueError as error:
                result.setText(str(error) if field.text() else "—")
