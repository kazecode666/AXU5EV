"""Read-only build parameters, checked against R5 on connection."""
import hashlib
import json
import re
from pathlib import Path

from scripts.motor_control_client import e4_firmware_matches

E4_BUILD = "mbdl4-e4-unified-3"
E4_APP = 0x45344106
E4_PL = 0x45345004
ALIGNMENT_FIRMWARE = "7a2fc9172998be95914f71f96283f16cb46d95f5"


def load_config(path=Path(__file__).with_name("motor.json")):
    cfg = json.loads(path.read_text(encoding="utf8"))
    pl = bytes.fromhex(cfg["pl_sha256"])
    digest = hashlib.sha256(json.dumps(cfg["values"], sort_keys=True).encode() + pl + bytes.fromhex(cfg["r5_sha256"]))
    if digest.hexdigest() != cfg["fingerprint"] or cfg["pl_hash"] != int.from_bytes(pl[:4], "big") & 0x7fffffff:
        raise ValueError("控制参数文件校验失败")
    return cfg


CONFIG = load_config()


E4_CONFIG = None


def config_for(info):
    global E4_CONFIG
    if info.get("build_id") != E4_BUILD:
        return CONFIG
    if E4_CONFIG is None:
        E4_CONFIG = load_config(Path(__file__).with_name("e4_motor.json"))
    return E4_CONFIG


def matched(info):
    cfg = config_for(info)
    if info.get("build_id") == E4_BUILD:
        c = cfg["values"]
        if (not e4_firmware_matches(info) or info.get("u_q24") != c["u_q24"]
                or any(info.get(k) != c[k] for k in ("i_trip", "v_trip", "v_margin"))
                or c.get("protection_source") != "e4-design-v1" or not c.get("e4") or info.get("trip_ready") is not c["trip_ready"]
                or info.get("trip_q24") != c["trip_q24"]
                or info.get("protection_source") != c.get("protection_source", "disabled")
                or info.get("protection_record") != c.get("protection_record", "")):
            return False
    return all(info.get(k) == cfg[v] for k, v in (("params", "fingerprint"), ("pl_hash", "pl_hash")))


def bench_review(info):
    """No path from a command-line option, settings or operator controls."""
    if not matched(info) or info.get("build_id") != E4_BUILD:
        return None
    cfg = config_for(info)
    root = Path(__file__).resolve().parents[2] / "coordination/reports/e4_bench"
    path = root / (cfg["fingerprint"] + ".json")
    if not path.is_file():
        return None
    try:
        review = json.loads(path.read_bytes())
        daily = {k: v for k, v in cfg["values"].items() if k != "e4"}
        digest = hashlib.sha256(json.dumps(daily, indent=2).encode()).hexdigest()
        if not (review["source"] == "bench-v1" and review["approved"] is True and
                re.fullmatch(r"reviewed:[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", review["record"]) and
                info["application_id"] == E4_APP and info["pl_interface_id"] == E4_PL and info["e4_schema"] == 6 and
                re.fullmatch(r"[a-f0-9]{40}", info["firmware_commit"]) and
                review["reviewer"].strip() and review["board"] == "AXU5EV-MBDL4-AN706-AQM30B2-parallel-ABI51X-v1" and
                all(review[k] == info[k] for k in ("firmware_commit", "a53_commit", "r5_commit", "u_q24", "e4_abi")) and
                review["params_sha256"] == digest and review["fingerprint"] == cfg["fingerprint"] and review["pl_sha256"] == cfg["pl_sha256"] and
                review["policy"] == cfg["values"]["e4"] and isinstance(review["evidence"], dict) and review["evidence"]):
            return None
        for name, digest in review["evidence"].items():
            evidence = (root / name).resolve()
            if not evidence.is_relative_to(root.resolve()) or not evidence.stat().st_size or (
                    hashlib.sha256(evidence.read_bytes()).hexdigest() != digest):
                return None
        return review["record"]
    except (AttributeError, KeyError, TypeError, ValueError, OSError, RuntimeError):
        return None


# Labels describe build constants. Live calibration belongs to diagnostics.
GROUPS = (
    ("系统与反馈", "pwm_hz:Hz dead_us:μs ts_acr:s ts_asr:s ts_pos:s rs:Ω ld:H lq:H tau:mm kf:N/A psi:Wb udc:V名义值 nm_count:nm/计数 delay_n:拍 zero_n:采样点 i_gain:A/count dc_gain:A/count u_gain:V/count phase_sign:三相符号 qep_sign:方向"),
    ("电流环", "id_limit:A给定上限 iq_limit:A给定及速度环输出上限 xi:阻尼 kp_acr:V/A ki_acr:V/(A·s) ki_ts_acr:每拍积分 kaw_acr:抗饱和 mod_max:调制限制"),
    ("速度环", "kp_asr:A/(mm/s) ki_asr:A/mm ki_ts_asr:每拍积分 kaw_asr:抗饱和 iq_int_limit:A积分限制 v_limit:mm/s给定上限 acc_up:mm/s² acc_dn:mm/s² v_ff_eps:mm/s v_over_eps:mm/s v_zero:mm/s"),
    ("位置与轨迹", "kp_pos:1/s x_dead:mm死区 v_pos:mm/s位置环限幅 v_traj:mm/s轨迹限幅 a_traj:mm/s² j_traj:mm/s³ ready_n:拍 ramp_s:s"),
    ("对齐与保护", "id_align:A对齐电流 rise_n:拍 hold_n:拍 fall_n:拍 theta_align:rad trim:rad x_soft:mm软限位 x_hard:mm故障边界 udc_min:V母线下限 udc_max:V母线上限 host_ms:ms心跳"),
    ("派生量 · motor_config.m", "align_n:拍 x_count:计数 iq_q24:Q24 id_q24:Q24 i_q24:Q24 dc_q24:Q24 u_q24:Q24 kp_q40:Q40 ki_ts_q40:Q40 kaw_q40:Q40"),
)


def describe(confirmed, cfg=CONFIG):
    lines = ["R5 与 PL 参数标识已匹配" if confirmed else "仅本地构建值，未与设备核对",
             "simulation/MotorControl/init_params.m  ·  电流按峰值标示",
             "增益是名义值，实际通道和零偏请查设备状态。", cfg["fingerprint"]]
    values = cfg["values"]
    if values.get("protection_source") == "e4-design-v1":
        lines.append("simulation/MotorControl/e4.json · 工程初值，现场放行另核 bench-v1")
    if values.get("protection_source") == "offline-only":
        lines.append("仅限离线模拟，禁止实机使用")
    elif values.get("protection_source") == "bench-v1":
        lines.append("台架保护记录 " + values["protection_record"])
    if values["trip_ready"]:
        lines.append(f"构建保护值 · 相电流 {values['i_trip']:g} A峰值，"
                     f"常规速度阈值 {values['v_trip']:g} mm/s，余量 {values['v_margin']:g} mm/s")
    else:
        lines.append("实测电流、速度保护未配置，禁止启动")
    for title, fields in GROUPS:
        lines.extend(("", title))
        for item in fields.split():
            key, unit = item.split(":")
            value = values[key]
            if key == "host_ms" and "e4" in values:
                value = values["e4"]["heartbeat_n"] / 10
            label = f"{value:.12g}" if isinstance(value, float) else str(value)
            lines.append(f"c.{key:<18} {label:<20} {unit}")
    return "\n".join(lines)
