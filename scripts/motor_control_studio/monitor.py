"""Global feedback from the live GEM3 sample stream."""

from math import isfinite
from time import monotonic

from PySide6.QtWidgets import QFrame, QGridLayout, QLabel, QSizePolicy

from .telemetry import SERIES, measured


class FeedbackStrip(QFrame):
    stale_seconds = 0.75
    fields = (
        ("A 相电流", "ia_a", "A"), ("B 相电流", "ib_a", "A"), ("C 相电流", "ic_a", "A"),
        ("Id", "id_a", "A"), ("Iq", "iq_a", "A"),
        ("实际速度", "speed_mm_s", "mm/s"), ("实际位置", "position_mm", "mm"),
        ("母线电流", "idc_a", "A"), ("母线电压", "vdc_v", "V"),
        ("电角度", "encoder_angle_rad", "rad"),
    )

    def __init__(self):
        super().__init__(objectName="feedbackStrip")
        self.received = None
        self.values = {}
        self.series = {line[1]: line for line in SERIES}
        grid = QGridLayout(self)
        grid.setContentsMargins(14, 5, 14, 6)
        grid.setVerticalSpacing(1)
        self.status = QLabel("在线反馈\n等候", objectName="monitorStatus")
        self.status.setMinimumWidth(58)
        grid.addWidget(self.status, 0, 0, 2, 1)
        for col, (title, key, unit) in enumerate(self.fields, 1):
            grid.addWidget(QLabel(f"{title}  /  {unit}", objectName="measureName"), 0, col)
            value = QLabel("—", objectName="measureValue")
            value.ensurePolished()
            value.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            value.setAccessibleName(title)
            if key == "ic_a":
                value.setToolTip("由两相测得的电流计算，Ic = −(Ia + Ib)。")
            if key == "encoder_angle_rad":
                value.setToolTip("编码器电角度 · 未对齐 · 与控制用电角度分开")
            grid.addWidget(value, 1, col)
            grid.setColumnStretch(col, 1)
            self.values[key] = value

    def clear_values(self, reason, state="等候"):
        self.received = None
        self.status.setText(f"在线反馈\n{state}")
        self.setToolTip(reason)
        for value in self.values.values():
            value.setText("—")

    def reset_session(self):
        self.clear_values("等待本次连接的有效样本")

    def update_sample(self, sample):
        # Studio only forwards samples accepted by its live timeline.
        self.received = monotonic()
        self.status.setText("在线反馈\n实时")
        self.setToolTip("在线 sample · 按同帧有效组及通道有效位显示")
        for key, value in self.values.items():
            if key == "ic_a":
                value.setToolTip("AN706 CH3 独立测量" if sample.get("adc_schema") == 2
                                 else "由两相测得的电流计算，Ic = −(Ia + Ib)。")
            if key == "encoder_angle_rad":
                angle = sample.get(key)
                reading = angle if (sample.get("qep_buffer_requested") is True and
                                    sample.get("qep_feedback_qualified") is True and
                                    sample.get("encoder_angle_valid") is True and
                                    isinstance(angle, (int, float)) and isfinite(angle)) else None
            else:
                reading = measured(sample, self.series[key])
            digits = "—" if reading is None else f"{reading:.4f}"
            if reading is not None and len(digits) > 10:
                digits = f"{reading:.2e}"
            if reading is not None and value.width() > 0 and value.fontMetrics().horizontalAdvance(digits) > value.width():
                digits = f"{reading:.1e}"
            value.setText(digits)

    def expire(self):
        if self.received is not None and monotonic() - self.received >= self.stale_seconds:
            self.clear_values("读数过期 · 超过 0.75 秒未收到新 tick", "过期")
            return True
        return False
