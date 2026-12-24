"""Current E3 readbacks shared by the variable table and device diagnostics."""

from .e3_records import REASONS


INTERLOCKS = {
    "e3.ctrl_en": "CTRL_EN 请求",
    "e3.relcon": "继电器 RELCON",
    "e3.encon": "驱动使能 ENCON",
    "e3.f_reset": "F_Reset 低有效",
    "e3.pwm_en": "PWM_EN 输出许可",
    "e3.erri": "反馈输入 ERRI",
    "e3.erru": "反馈输入 ERRU",
    "e3.qualified": "反馈一致资格",
    "e3.spent": "单次机会已用",
    "e3.armed": "正式控制授权",
    "e3.stop_pending": "停机待确认",
    "e3.reason": "PL 撤销原因",
}


def levels(row, fresh):
    """Use the channel validity checked by Feedback, independently of bit 6."""
    if not fresh or row.get("feedback") in ("STALE", "RESTART"):
        return ("未知", "未知")
    fault = row["sample"].get("measurement_fault", 0)
    valid_states = ("HEALTHY", "ERRI", "ERRU", "ERRI+ERRU", "UNQUALIFIED", "AGGREGATE_FAULT", "BASELINE")
    if (not row["e3_status"] & 32 or row.get("feedback") not in valid_states
            or type(fault) is not int or not fault & 8):
        return ("反馈无效", "反馈无效")
    return tuple("低 · 有效" if fault & bit else "高 · 有效" for bit in (1, 2))


def values(panel, status):
    if not panel.fresh:
        return dict.fromkeys(INTERLOCKS, "未知")
    row = panel.row
    bits = row["e3_status"]
    erri, erru = levels(row, True)

    def flag(key):
        if type(status.get(key)) is not bool:
            return "未知"
        return "是" if status[key] else "否"

    return {
        "e3.ctrl_en": "开" if bits & 32 else "关",
        "e3.relcon": "高" if bits & 1 else "低",
        "e3.encon": "高" if bits & 2 else "低",
        "e3.f_reset": "低 · 有效" if bits & 4 else "高 · 空闲",
        "e3.pwm_en": "异常" if bits & 24 else "0 · 禁止",
        "e3.erri": erri,
        "e3.erru": erru,
        "e3.qualified": "已取得" if bits & 64 else "未取得",
        "e3.spent": "是" if bits & 128 else "否",
        "e3.armed": flag("armed"),
        "e3.stop_pending": flag("stop_pending"),
        "e3.reason": REASONS[row["e3_reason"]],
    }
