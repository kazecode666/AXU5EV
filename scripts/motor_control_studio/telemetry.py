"""Display units and file handling for the existing GEM3 schema."""

import csv
import json
import math
from collections import deque
from itertools import islice

from scripts.motor_control_client import Mode
from .ch5 import CH5_MODE
from .style import CURVE_COLORS

TICK_HZ = 50_000_000
TREND_GAP = 0.35
TICK_MASK = (1 << 64) - 1
PROFILES = {1: "SELFTEST · 内部自测 · 无功率", 2: "REAL IO · 设计为功率禁止",
            3: "AN706 · 仅反馈测试，电机不可运行"}

# Stable protocol keys also identify the role of a trace, independent of UI translations.
REFERENCE_FIELDS = {"speed_ref_mm_s": "speed_mm_s", "position_ref_mm": "position_mm",
                    "id_ref_a": "id_a", "iq_ref_a": "iq_a"}
MEANINGS = {
    "ud_ref_v": "d 轴试验电压", "uq_ref_v": "q 轴试验电压", "electrical_angle_rad": "FOC 采用电角度",
    "adopted_speed_mm_s": "速度目标", "adopted_position_mm": "位置目标",
    "speed_ref_mm_s": "斜坡及保护后的速度参考", "speed_mm_s": "实际速度",
    "v_plan_mm_s": "轨迹规划速度 · S 曲线解析值",
    "position_loop_speed_ref_mm_s": "位置环 P 输出 · 速度限幅后、斜坡前",
    "position_ref_mm": "位置参考", "position_mm": "相对位置",
    "ia_a": "A 相电流", "ib_a": "B 相电流", "ic_a": "C 相电流", "current_sum_a": "三相电流和",
    "id_ref_a": "d 轴电流参考", "id_a": "d 轴电流", "iq_ref_a": "q 轴电流参考", "iq_a": "q 轴电流",
    "vdc_v": "母线采集电压", "foc_vdc_v": "母线电压 · FOC 使用值", "idc_a": "母线电流",
    "qep_count": "累计计数", "encoder_angle_rad": "编码器电角度",
}


def meaning(key, name):
    return f"{MEANINGS.get(key, name)}  ·  {key}"


# label, field, validity group, optional quality flag, color
PANELS = (
    ("三相电流", "A", (
        ("ia", "ia_a", 2, "current_valid", CURVE_COLORS[0]),
        ("ib", "ib_a", 2, "current_valid", CURVE_COLORS[1]),
        ("ic", "ic_a", 2, "current_valid", CURVE_COLORS[2]),
        ("i_sum", "current_sum_a", 2, None, CURVE_COLORS[3]),
    )),
    ("dq 电流", "A", (
        ("id", "id_a", 8, None, CURVE_COLORS[0]),
        ("iq", "iq_a", 8, None, CURVE_COLORS[3]),
        ("id_ref", "id_ref_a", 4, None, CURVE_COLORS[1]),
        ("iq_ref", "iq_ref_a", 4, None, CURVE_COLORS[2]),
    )),
    ("位置", "mm", (
        ("x_rel", "position_mm", 1, "position_valid", CURVE_COLORS[0]),
        ("x_ref", "position_ref_mm", 1, "position_valid", CURVE_COLORS[1]),
        ("x_target", "adopted_position_mm", 1, None, CURVE_COLORS[3]),
    )),
    ("速度", "mm/s", (
        ("v", "speed_mm_s", 1, "speed_valid", CURVE_COLORS[0]),
        ("v_ref", "speed_ref_mm_s", 1, "speed_valid", CURVE_COLORS[1]),
        ("v_target", "adopted_speed_mm_s", 1, None, CURVE_COLORS[3]),
        ("v_plan", "v_plan_mm_s", 1, "position_valid", "#ba2d4c"),
        ("v_ref_pos", "position_loop_speed_ref_mm_s", 1, "position_valid", CURVE_COLORS[2]),
    )),
    ("控制器计算电压（非端电压）", "V", (
        ("ud_raw", "ud_raw_v", 8, None, CURVE_COLORS[1]),
        ("uq_raw", "uq_raw_v", 8, None, CURVE_COLORS[2]),
        ("ud", "ud_v", 8, None, CURVE_COLORS[0]),
        ("uq", "uq_v", 8, None, CURVE_COLORS[3]),
        ("ud_ref", "ud_ref_v", 4, None, "#6C50B8"),
        ("uq_ref", "uq_ref_v", 4, None, "#9D6200"),
    )),
    ("母线电流", "A", (("idc", "idc_a", 2, None, CURVE_COLORS[0]),)),
    ("母线电压", "V", (
        ("Udc", "vdc_v", 2, None, CURVE_COLORS[0]),
        ("Udc (FOC)", "foc_vdc_v", 4, None, CURVE_COLORS[1]),
    )),
)
ENCODER_PANELS = (
    ("累计计数", "count", (("QEP", "qep_count", 0, None, CURVE_COLORS[0]),)),
    ("电角度", "rad", (("θe (QEP)", "encoder_angle_rad", 0, "encoder_angle_valid", CURVE_COLORS[3]),
                     ("θe (FOC)", "electrical_angle_rad", 4, None, CURVE_COLORS[0]))),
)
# Separate panel at the end of the existing list to preserve saved panel indices.
E4_PANELS = (("控制状态 · 逻辑回读", "编号", tuple(
    (title, "e4_" + key, 0, None, color)
    for (title, key), color in zip((("状态", "state"), ("退出步骤", "step"),
                                    ("请求阶段", "target"), ("PL 阶段", "stage"),
                                    ("PWM_EN", "pwm_en")), (*CURVE_COLORS[:4], "#8055A6")))),)
E4_FIELDS = ("r5_frame", "state", "step", "target", "drive_status", "flags", "wait", "heartbeat",
             "healthy", "stable", "settled", "cal_version",
             "first_reason", "first_sample", "first_peak_q24", "first_i_limit_q24", "first_speed_um_s",
             "first_v_limit_um_s", "first_fault", "align_frames", "hold_count", "drop_count", "drop_delta_um",
             "hold_speed_um_s", "drop_speed_um_s", "angle_switched", "exit_sample", "pwm_off_sample",
             "en_off_sample", "relay_off_sample",
             "first_speed_valid", "reset_fault", "reset_epoch", "first_current_valid", "first_stage",
             "first_target", "bus_version", "bus_pending", "bus_sample", "first_peak_raw_q24",
             "first_state", "first_flags", "first_detail", "first_sample_flags", "first_expected_enable",
             "first_cal_version", "first_bus_version", "first_sum_valid", "first_sum_q24", "bus_gain_q24",
             "speed_trip_enabled", "v_trip", "first_phase", "first_signed_q24",
             "v_limit", "v_transition", "exit_mode", "break_mask", "break_sample", "hold_position_mm",
             "drop_position_mm", "alignment_exit_ok", "speed_peaks", "ptp")


ADC_VOLTS_PER_COUNT = 10 / 65536
ADC_LABELS = ("CH1 ia", "CH2 ib", "CH3 ic", "CH4 idc", "CH5 Udc")
ADC_PANELS = tuple(
    (title, unit, tuple((label, f"adc_ch{index}_{suffix}", 0, None, color)
                        for index, (label, color) in enumerate(zip(ADC_LABELS, (*CURVE_COLORS[:4], "#8055A6")), 1)))
    for title, unit, suffix in (("AN706 ADC 原码", "count", "raw"), ("AN706 ADC 名义输入电压（±5 V）", "V", "input_v"))
)
SERIES = tuple(line for _, _, lines in PANELS for line in lines) + (ENCODER_PANELS[1][2][-1],)
ADOPTION_FIELDS = ("adopted_tick", "v_limit", "v_pos", "ptp_phase", "ptp_cycles", "ptp_tick", "ptp_leg",
                   "adopted_mode", "adopted_revision", "adopted_id_a", "adopted_iq_a", "adopted_ud_v", "adopted_uq_v",
                   "adopted_angle_rad",
                   "fixed_angle", "command_revision", "p0_version", "p0_target", "p0_valid", "pwm_receipt",
                   "stage_readback", "control_state", "foc_reference_version", "alignment_state")
ADC_SERIES = tuple(line for _, _, lines in ADC_PANELS for line in lines)
ADC_FLAT_COLUMNS = tuple(f"{line[1]} [{unit}]" for _, unit, lines in ADC_PANELS for line in lines)

TREND_FLAGS = ("current_valid", "position_valid", "speed_valid")
TREND_COLUMNS = tuple(
    f"{line[1]} [{unit}]" for _, unit, lines in PANELS for line in lines
) + ("electrical_angle_rad [rad]",)
AN706_CHANNEL_BITS = {"ia_a": 0, "ib_a": 1, "ic_a": 2, "idc_a": 3, "vdc_v": 4, "current_sum_a": 5}
AN706_COLUMNS = {"v_plan_mm_s", "position_loop_speed_ref_mm_s", "adopted_speed_mm_s", "adopted_position_mm", "ud_ref_v", "uq_ref_v", "electrical_angle_rad", "idc_a", "vdc_v", "foc_vdc_v", "current_sum_a"}
AN706_CSV_FIELDS = ("adc_schema", "adc_quality", "valid_mask", "raw_valid", "active_enable", "measurement_fault",
                    "cal_samples", "foc_vdc_valid", "convst_count", "encoder_version", "phase_count",
                    "qep_buffer_requested", "qep_receiver_ready", "qep_feedback_qualified", "qep_feedback_epoch",
                    "qep_count", "z_seen", "z_count", "z_tick", "encoder_angle_valid", "encoder_angle_rad", "adc_lanes", "gain_source")


def an706_csv(sample):
    if sample.get("adc_schema") != 2:
        return (None,) * len(AN706_CSV_FIELDS)
    return tuple(json.dumps(sample[field], separators=(",", ":")) if field == "adc_lanes" and field in sample
                 else sample.get(field) for field in AN706_CSV_FIELDS)


def adc_value(sample, field):
    if not sample or sample.get("adc_schema") != 2 or sample.get("raw_valid") is not True:
        return None
    lanes = sample.get("adc_lanes")
    index = int(field[6]) - 1   # Names assigned by ADC_PANELS, CH1–5 only.
    if not isinstance(lanes, (tuple, list)) or index >= len(lanes) or not isinstance(lanes[index], dict):
        return None
    raw = lanes[index].get("raw")
    if type(raw) is not int or not -32768 <= raw <= 32767:
        return None
    return raw if field.endswith("_raw") else raw * ADC_VOLTS_PER_COUNT


def bus_valid(sample):
    """CH5 conversion on the current frame, separate from FOC and precharge."""
    if not sample or sample.get("adc_schema") != 2:
        return None
    enabled, mask = sample.get("active_enable"), sample.get("valid_mask")
    if type(enabled) is not int:
        return None
    if not enabled & 16 or sample.get("raw_valid") is False:
        return False
    lanes = sample.get("adc_lanes") or ()
    if (type(mask) is not int or sample.get("raw_valid") is not True
            or len(lanes) < 5 or not isinstance(lanes[4], dict)):
        return None
    active, version = lanes[4].get("active_version"), lanes[4].get("sample_version")
    if type(active) is not int or type(version) is not int:
        return None
    e = sample.get("e4") or {}
    if e.get("bus_pending") or e.get("bus_version", active) != active:
        return False
    vdc = sample.get("vdc_v")
    return bool(mask & 16 and active > 0 and active == version and
                adc_value(sample, "adc_ch5_raw") is not None and
                type(vdc) in (int, float) and math.isfinite(vdc))


def foc_bus_valid(sample):
    valid = bus_valid(sample)
    if valid is not True:
        return valid
    flag = sample.get("foc_vdc_valid")
    return flag if type(flag) is bool else None


def first_peak_q24(e):
    # The PL peak is an unsigned 27-bit magnitude. Keep unavailable raw
    # words for diagnostics but never interpret them as real measurements.
    peak = e.get("first_peak_q24")
    valid = e.get("first_current_valid")
    signed = e.get("first_signed_q24")
    if (e.get("first_phase") in (1, 2, 3) and type(signed) is int and -(1 << 31) <= signed < 1 << 31
            and type(valid) is int and valid == 1 and type(peak) is int and peak == abs(signed)):
        return peak
    if type(valid) is int and valid == 1 and type(peak) is int and 0 <= peak < 1 << 27:
        return peak
    return None


def first_peak_text(e):
    peak = first_peak_q24(e)
    return "未知" if peak is None else f"{peak/2**24:g}"


def first_sum_q24(e):
    value = e.get("first_sum_q24")
    return value if e.get("first_sum_valid") == 1 and type(value) is int else None


def first_sum_text(e):
    value = first_sum_q24(e)
    return "未知" if value is None else f"{value * 1000 / 2**24:+.2f} mA"


def first_speed_um_s(e):
    # Invalid speed is encoded as zero on the wire. Older records have no validity bit.
    speed = e.get("first_speed_um_s")
    return speed if e.get("first_speed_valid") == 1 and type(speed) is int else None


def measured(sample, series):
    _, field, group, flag, _ = series
    if field.startswith("e4_"):
        if (sample and type(sample.get("stage_readback")) is int
                and field in ("e4_state", "e4_stage", "e4_pwm_en")):
            bits = sample["stage_readback"]
            return {"e4_state": sample.get("control_state"), "e4_stage": bits & 7,
                    "e4_pwm_en": bits >> 3 & 1}.get(field)
        e = sample.get("e4") if sample else None
        if not e:
            return None
        if field in ("e4_stage", "e4_pwm_en"):
            bits = e.get("drive_status")
            if type(bits) is int:
                return bits & 7 if field == "e4_stage" else bits >> 3 & 1
            return None
        if field == "e4_first_peak_q24":
            return first_peak_q24(e)
        if field == "e4_first_sum_q24":
            return first_sum_q24(e)
        if field == "e4_first_speed_um_s":
            return first_speed_um_s(e)
        result = e.get(field[3:])
        return result if type(result) is int else None
    if field.startswith("adc_ch"):
        return adc_value(sample, field)
    if field in ("qep_count", "encoder_angle_rad"):
        if not sample or not (sample.get("qep_buffer_requested") is True
                              and sample.get("qep_feedback_qualified") is True):
            return None
        value = sample.get(field)
        if flag and sample.get(flag) is not True:
            return None
        return value if type(value) in (int, float) and math.isfinite(value) else None
    if not sample or not sample.get("groups", 0) & group:
        return None
    if field in ("position_loop_speed_ref_mm_s", "v_plan_mm_s") and (sample.get("mode") != 3
            or sample.get("reference_permitted") is not True):
        return None
    if field in ("adopted_speed_mm_s", "adopted_position_mm") and (
            not sample.get("adopted_revision") or sample.get("adopted_mode") != (2 if field == "adopted_speed_mm_s" else 3)):
        return None
    if sample.get("e4") and field in ("vdc_v", "foc_vdc_v"):
        valid = bus_valid(sample) if field == "vdc_v" else foc_bus_valid(sample)
        if valid is not True:
            return None
    if sample.get("adc_schema") == 2 and field in AN706_CHANNEL_BITS:
        if not sample.get("valid_mask", 0) & (1 << AN706_CHANNEL_BITS[field]):
            return None
    elif flag and not sample.get(flag):
        return None
    if field == "foc_vdc_v" and sample.get("foc_vdc_valid") is False:
        return None
    value = sample.get(field)
    return value if isinstance(value, (int, float)) and math.isfinite(value) else None


LOOP_REAL = ("kp_asr ki_asr iq_int_limit assist amplitude r v e p i f reset clear_i kp_pos u q delta dx peak").split()
LOOP_FIELDS = LOOP_REAL + ("tick speed_tick position_tick start_tick end_tick sample speed_sample position_sample "
                           "speed_version position_version speed_request position_request speed_active position_active "
                           "revision version target committed p0 saturated hits starts ends dq_match pending initial source end_reason speed_auto position_auto").split()


def loop_match(sample):
    """A speed result is held for ten frames. Keep the original PL and dq frame ids."""
    l = sample.get("loops")
    if (not l or not l.get("speed_active") or l.get("reset") or not l.get("committed")
            or l.get("source") not in (2, 3) or l["source"] != sample.get("adopted_mode")
            or l["source"] != sample.get("mode") or (sample.get("stage_readback") or 0) & 7 != 7
            or not l["p0"] or not sample.get("p0_valid") or sample.get("groups", 0) & 13 != 13):
        return False
    age = (sample["tick"] - l["tick"]) & TICK_MASK
    return (0 < age <= 50000 and frame_match(age, (sample["sample_id"] - l["sample"]) & 0xffffffff)
            # PAUSE can keep the mode and command revision while P0 has
            # already adopted the withdrawal command (revision zero).
            and l["revision"] != 0 and l["revision"] == sample.get("command_revision") == sample.get("adopted_revision")
            and sample.get("foc_reference_version") == sample.get("p0_version")
            and sample.get("p0_target") == sample["sample_id"])


def display_value(sample, series):
    """A placeholder zero in an inactive loop is not an applied reference."""
    key = series[1]
    if key.startswith("loop_"):
        data = (sample or {}).get("loops", {})
        if data.get("tick") and 0 <= sample["tick"] - data["tick"] <= 50000:
            return data.get(key[5:])
        return None
    if key == "position_error_mm":
        # Derived display only. Keep the wire format and the raw CSV schema unchanged.
        actual, reference = (display_value(sample, line) for line in PANELS[2][2][:2])
        return reference - actual if reference is not None and actual is not None else None
    if sample and key in REFERENCE_FIELDS:
        if "stage_readback" in sample and key in ("id_ref_a", "iq_ref_a"):
            return measured(sample, series) if sample.get("p0_valid") else None
        if sample.get("reference_permitted") is not True:
            return None
        if key in ("id_ref_a", "iq_ref_a") and sample.get("mode") not in (1, 2, 3, 4):
            return None
    if sample and key in ("speed_ref_mm_s", "position_ref_mm"):
        if sample.get("mode") not in ((Mode.SPEED, Mode.POSITION) if key == "speed_ref_mm_s" else (Mode.POSITION,)):
            return None
    return measured(sample, series)


def e4_csv(sample):
    values = dict(sample.get("e4", {}), r5_frame=sample.get("r5_frame"))
    for key in ("speed_trip_enabled", "v_trip"):
        if key in sample:
            values[key] = sample[key]
    values.setdefault("first_peak_raw_q24", values.get("first_peak_q24"))
    values["first_peak_q24"] = first_peak_q24(values)
    values["first_speed_um_s"] = first_speed_um_s(values)
    values["first_sum_q24"] = first_sum_q24(values)
    # ABI-51X at 20x is 1 µm/count. Preserve raw words as well as the
    # signed displacement across counter wrap, only after angle adoption.
    if values.get("angle_switched") and {"hold_count", "drop_count"} <= values.keys():
        delta = values["drop_count"] - values["hold_count"]
        values["drop_delta_um"] = (delta + 2**31) % 2**32 - 2**31
    flags = values.get("flags")
    # Bit 5 is the operator's one-shot permission in standalone CH5 mode.
    precharged = manual_permit = None
    if type(flags) is int:
        if flags & CH5_MODE:
            manual_permit = bool(flags & 32)
        else:
            precharged = bool(flags & 32)
    return (*[json.dumps(values[key], separators=(",", ":")) if isinstance(values.get(key), (dict, list))
              else values.get(key) for key in E4_FIELDS], bus_valid(sample), foc_bus_valid(sample),
            precharged, manual_permit, sample.get("e4_events"))


class TrendCsv:
    """Persist each received sample independently of drawing and firmware Trace."""

    def __init__(self, path, flat_adc=False, *, e4=False):
        self.path = path
        self.flat_adc = flat_adc
        self.adc_columns = tuple((col, line) for col, line in zip(ADC_FLAT_COLUMNS, ADC_SERIES)
                                 if flat_adc or e4)
        self.e4 = e4
        self.count = 0
        self.stream = path.open("x", encoding="utf-8-sig", newline="")
        self.writer = csv.writer(self.stream)
        try:
            self.writer.writerow(("pl_tick [50 MHz ticks]", "sample_id", "groups", *TREND_FLAGS,
                                  *(f"{line[1]}_valid" for line in SERIES), *TREND_COLUMNS, *AN706_CSV_FIELDS, "mode", "reference_permitted",
                                  *(col for col, _ in self.adc_columns),
                                  *(ADOPTION_FIELDS if e4 else ()),
                                  *(("e4_" + key for key in E4_FIELDS) if e4 else ()),
                                  *(("e4_ch5_converted_valid", "e4_ch5_foc_valid", "e4_precharged",
                                     "e4_ch5_manual_permit", "e4_events") if e4 else ()),
                                  *(("loop_" + key for key in LOOP_FIELDS) if e4 else ())))
        except OSError:
            self.stream.close()
            raise

    def append(self, sample):
        values = [measured(sample, line) for line in SERIES]
        self.writer.writerow((sample["tick"], sample["sample_id"], sample["groups"],
                              *(int(bool(sample[flag])) for flag in TREND_FLAGS),
                              *(int(value is not None) for value in values), *values, *an706_csv(sample),
                              sample.get("mode"), sample.get("reference_permitted"),
                              *(adc_value(sample, line[1]) for _, line in self.adc_columns),
                              *(tuple(sample.get(key) for key in ADOPTION_FIELDS) if self.e4 else ()),
                              *(e4_csv(sample) if self.e4 else ()),
                              *((sample.get("loops", {}).get(k) for k in LOOP_FIELDS) if self.e4 else ())))
        self.count += 1

    def close(self):
        self.stream.close()


def frame_match(ticks, samples):
    """One control frame advances the PL clock by 5000 and the uint32 ADC ID by 500."""
    frames, remainder = divmod(ticks, 5000)
    return remainder == 0 and (samples - frames * 500) % 2**32 == 0


class Timeline:
    """Keep integer tick differences until conversion to seconds."""

    def __init__(self, frequency=TICK_HZ, window=None, gap=TREND_GAP):
        self.frequency = frequency
        self.window = window
        self.gap = gap
        self.rows = deque(maxlen=1000)
        self.elapsed_ticks = 0
        self.last_tick = None
        self.last_id = None
        self.last_qep_epoch = None

    def interrupt(self):
        if self.rows and self.rows[-1][1] is not None:
            self.rows.append((self.rows[-1][0], None))

    def repeats_last(self, tick, sample_id, *, an706):
        """CSV pagination and insertion must agree on which rows share a point."""
        if self.last_tick is None:
            return False
        delta = (tick - self.last_tick) & TICK_MASK
        return not delta or (an706 and delta <= TICK_MASK // 2
                             and sample_id is not None and sample_id == self.last_id)

    def append(self, sample):
        """Return True when this sample starts a new tick epoch."""
        restarted = False
        tick = sample["tick"]
        sample_id = sample.get("sample_id")
        qep_epoch = sample.get("qep_feedback_epoch")
        if self.last_tick is not None:
            if self.repeats_last(tick, sample_id, an706=sample.get("adc_schema") == 2):
                # The chart keeps one point. Retain duplicate provenance for
                # CH5 window review without mutating the original sample.
                if self.rows and self.rows[-1][1] and sample.get("e4"):
                    time, previous = self.rows[-1]
                    fields = ("tick", "sample_id", "boot", "net_boot", "adc_schema", "raw_valid",
                              "adc_lanes", "active_enable", "qep_feedback_epoch", "measurement_fault")
                    state = ("state", "flags", "drive_status", "target", "first_reason", "reset_epoch",
                             "cal_version", "bus_version", "bus_gain_q24", "bus_pending")
                    conflict = (any(previous.get(k) != sample.get(k) for k in fields) or
                                any((previous.get("e4") or {}).get(k) != sample["e4"].get(k) for k in state)
                                or bool(sample.get("e4_events")))
                    self.rows[-1] = (time, dict(previous, ch5_duplicates=previous.get("ch5_duplicates", 0) + 1,
                                                ch5_conflict=previous.get("ch5_conflict", False) or conflict))
                return False
            delta = (tick - self.last_tick) & TICK_MASK
            if delta > TICK_MASK // 2:
                restarted = True
                self.rows.clear()
                self.elapsed_ticks = 0
            else:
                id_mismatch = False
                if self.last_id is not None and sample_id is not None:
                    id_mismatch = not frame_match(delta, sample_id - self.last_id)
                if (delta > self.gap * self.frequency or id_mismatch or tick < self.last_tick
                        or qep_epoch != self.last_qep_epoch):
                    self.interrupt()
                self.elapsed_ticks += delta
        self.rows.append((self.elapsed_ticks / self.frequency, sample))
        self.last_id = sample_id
        self.last_tick = tick
        self.last_qep_epoch = qep_epoch
        if self.window is not None:
            cutoff = (self.elapsed_ticks - self.window * self.frequency) / self.frequency
            while self.rows[0][0] < cutoff:
                self.rows.popleft()
        return restarted


def load_record(path):
    with path.open(encoding="utf-8-sig") as stream:
        try:
            info = json.loads(next(stream))["capture"]
            rows = [json.loads(line) for line in islice(stream, 257)]
            if (not 0 <= info["count"] <= 256 or len(rows) != info["count"]
                    or info["pl_ticks_hz"] <= 0 or type(info["capture_id"]) is not int):
                raise ValueError("记录数量或 PL 时基无效")
            for row in rows:
                if (any(type(row.get(key)) is not int for key in ("tick", "sample_id", "groups"))
                        or not 0 <= row["tick"] <= TICK_MASK or not 0 <= row["sample_id"] < 2**32
                        or not 0 <= row["groups"] <= 15):
                    raise ValueError("采样身份或有效组无效")
                if info.get("channel_mask") in (31, 47):
                    if row["groups"] & 1 and any(type(row.get(key)) is not int for key in ("stage_readback", "control_state")):
                        raise ValueError("高速短窗缺少阶段")
                    if row.get("pwm_receipt") and row["groups"] & 8 and any(
                            type(row.get(f"duty_{axis}_q30")) is not int for axis in "uvw"):
                        raise ValueError("高速短窗缺少占空比")
                    if row.get("pwm_receipt") and row["groups"] & 8 and any(
                            type(row.get(key)) not in (int, float) for key in ("ud_raw_v", "uq_raw_v", "ud_v", "uq_v")):
                        raise ValueError("高速短窗缺少 dq 电压")
        except (AttributeError, KeyError, StopIteration, TypeError) as error:
            raise ValueError("缺少记录元数据或采样字段") from error
    return info, rows


def adc_text(sample):
    raw = [adc_value(sample, line[1]) for line in ADC_SERIES[:5]]
    return "  ".join("—" if value is None else f"{value} / {value * ADC_VOLTS_PER_COUNT:+.5f}" for value in raw)


def export_trend(source, destination, flat):
    """Project ADC columns on export. Never rewrite an open recording or interpolate gaps."""
    with source.open(encoding="utf-8-sig", newline="") as src, destination.open("x", encoding="utf-8-sig", newline="") as dst:
        reader = csv.DictReader(src)
        fields = [k for k in reader.fieldnames if k not in ADC_FLAT_COLUMNS]
        writer = csv.writer(dst)
        writer.writerow([*fields, *(ADC_FLAT_COLUMNS if flat else ())])
        for row in reader:
            extra = []
            if flat:
                try:
                    lanes = json.loads(row.get("adc_lanes") or "[]")
                except ValueError:
                    lanes = []
                sample = {"adc_lanes": lanes, "raw_valid": row.get("raw_valid") in ("True", "1"),
                          "adc_schema": 2 if row.get("adc_schema") == "2" else 0}
                extra = [row.get(key) or adc_value(sample, line[1]) for key, line in zip(ADC_FLAT_COLUMNS, ADC_SERIES)]
            writer.writerow([*(row[key] for key in fields), *extra])


def flat_adc_values(sample):
    return tuple(measured(sample, line) for line in ADC_SERIES)


ALIGN_FIELDS = ("pl_sequence", "p0_valid", "p0_target", "p0_version", "foc_reference_version",
                "control_state", "alignment_state", "alignment_done", "stage_readback", "pwm_receipt",
                "fault", "stop_reason", "speed_trip_enabled", "v_trip")
ALIGN_FIELDS += tuple(k for k in ADOPTION_FIELDS if k not in ALIGN_FIELDS)
ALIGN_DERIVED = ("pwm_en", "duty_u", "duty_v", "duty_w", "dq_limit_observed")


def alignment_values(row):
    valid = row.get("pwm_receipt") and row["groups"] & 8
    duty = [row[f"duty_{k}_q30"] / 2**30 for k in "uvw"] if valid else [None] * 3
    # Difference at the observed Q20 resolution, not a hardware trip flag.
    limited = any(row[f"u{k}_raw_v"] != row[f"u{k}_v"] for k in "dq") if valid else None
    return (*(row.get(key) for key in ALIGN_FIELDS), measured(row, E4_PANELS[0][2][-1]),
            *duty, limited)


def export_csv(path, info, rows, flat_adc=False):
    alignment = info.get("channel_mask") in (31, 47)
    fields = ("capture_id", "tick", "sample_id", "groups", "elapsed_s",
              "current_valid", "position_valid", "speed_valid", *(line[1] for line in SERIES), *AN706_CSV_FIELDS)
    with path.open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow((*fields, *(ALIGN_FIELDS + ALIGN_DERIVED if alignment else ()),
                         *(ADC_FLAT_COLUMNS if flat_adc else ())))
        for row in rows:
            elapsed = ((row["tick"] - rows[0]["tick"]) & TICK_MASK) / info["pl_ticks_hz"]
            writer.writerow((info["capture_id"], row["tick"], row["sample_id"], row["groups"], elapsed,
                             *(row.get(flag) for flag in fields[5:8]),
                             *(measured(row, line) for line in SERIES), *an706_csv(row),
                             *(alignment_values(row) if alignment else ()),
                             *(flat_adc_values(row) if flat_adc else ())))
