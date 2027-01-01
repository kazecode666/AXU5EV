"""Read-only build parameters, checked against R5 on connection."""
import hashlib
import json
from pathlib import Path

from scripts.motor_control_client import E4_BUILD, E4_PREVIOUS, e4_firmware_matches

APP22_ID = 0x45344108
APP23_ID = 0x45344109
E4_APP = 0x4534410a
E4_PL = 0x45345006
D5_FIRMWARE = "2503e940db4b74a96966135b581ac57afabb230a"
APP17 = "090ed6fa8052e39fbe80bfa543312b73a9924d12"
APP18 = "86a90d82d4f87398efd71af8f55db0a3c7a995b5"
APP19 = "d88ea3505d60251519f0230f2ca9dc41d243da0a"
APP20 = "0aa9b1a9f260bcc5fd472bfcfe270356020a4e67"
APP21 = "ea188a7eef1a9214c0ab398f3c9712e212ff87b1"
APP23_PR122 = "72feabbfedeeb6673bf7cc138ebde0d4a9fd70a3"
APP24 = "a1f048262163b389c04797ef97283f09e3eb2ac8"
APP24B = "709bf5f0c4a33bf40860f6ad9aa734266adbcf12"
APP25 = "ff7b20d84c876bdec1fab5e03aa20cbfe7162e38"
ALIGNMENT_FIRMWARE = "ae70aeceda58f8514a8bcae6d40e9547e5ceaae5"
APP27B = "bac1925077324e89b62eb72f7aa95d12ac3bff52"
APP27 = "5fe7d089fce08040ecf506d8cbb459a439322618"
APP26 = "e355b940b737e134613129c94f97719f321dc3e8"
APP25B = "ed4d41f20b35207669e7789373edcdacd4e124a8"
APP23 = "ae7901f72908a1dfedb86450e78908234f4e22a1"
APP22 = "53cdaa9f03974b63a6258ed91cf9253118076722"
APP23_PR121 = "f8252c01d4f4b9c0d714dbf6dc955e1fb61c1761"
EXIT_WARNING_FIRMWARE = (APP19, APP20, APP21, APP22, APP23_PR121, APP23_PR122, APP23, APP24, APP24B, APP25, APP25B, APP26, APP27, APP27B, ALIGNMENT_FIRMWARE)


def load_config(path=Path(__file__).with_name("motor.json")):
    cfg = json.loads(path.read_text(encoding="utf8"))
    pl = bytes.fromhex(cfg["pl_sha256"])
    digest = hashlib.sha256(json.dumps(cfg["values"], sort_keys=True).encode() + pl + bytes.fromhex(cfg["r5_sha256"]))
    if digest.hexdigest() != cfg["fingerprint"] or cfg["pl_hash"] != int.from_bytes(pl[:4], "big") & 0x7fffffff:
        raise ValueError("控制参数文件校验失败")
    return cfg


CONFIG = load_config()


E4_CONFIG = None
APP27B_CONFIG = load_config(Path(__file__).with_name("e4_motor_app27b.json"))
APP27_CONFIG = load_config(Path(__file__).with_name("e4_motor_app27.json"))
APP26_CONFIG = load_config(Path(__file__).with_name("e4_motor_app26.json"))
APP25B_CONFIG = load_config(Path(__file__).with_name("e4_motor_app25b.json"))
APP25_CONFIG = load_config(Path(__file__).with_name("e4_motor_app25.json"))
APP24_CONFIG = load_config(Path(__file__).with_name("e4_motor_app24b.json"))
APP23_CONFIG = load_config(Path(__file__).with_name("e4_motor_app23.json"))
APP22_CONFIG = load_config(Path(__file__).with_name("e4_motor_app22.json"))
D5_CONFIG = load_config(Path(__file__).with_name("e4_motor_d5.json"))
D4_CONFIG = load_config(Path(__file__).with_name("e4_motor_d4.json"))


def config_for(info):
    global E4_CONFIG
    if info.get("build_id") == E4_PREVIOUS:
        return D4_CONFIG if info.get("e4_schema") == 6 else D5_CONFIG
    if info.get("build_id") != E4_BUILD:
        return CONFIG
    if info.get("e4_schema") == 8:
        return APP22_CONFIG
    if info.get("e4_schema") == 9:
        return APP23_CONFIG
    if info.get("e4_schema") == 10 and info.get("firmware_commit") in (APP24, APP24B):
        return APP24_CONFIG
    if info.get("e4_schema") == 10 and info.get("firmware_commit") == APP25:
        return APP25_CONFIG
    if info.get("e4_schema") == 10 and info.get("firmware_commit") == APP25B:
        return APP25B_CONFIG
    if info.get("e4_schema") == 10 and info.get("firmware_commit") == APP26:
        return APP26_CONFIG
    if info.get("e4_schema") == 10 and info.get("firmware_commit") == APP27:
        return APP27_CONFIG
    if info.get("e4_schema") == 10 and info.get("firmware_commit") == APP27B:
        return APP27B_CONFIG
    if E4_CONFIG is None:
        E4_CONFIG = load_config(Path(__file__).with_name("e4_motor.json"))
    return E4_CONFIG


def alignment_timing(commit):
    if commit == ALIGNMENT_FIRMWARE:
        return config_for(dict(build_id=E4_BUILD, e4_schema=10))["values"]["probe_timing"]
    # Archived schema 10 uses the old chart boundaries, including app27b.
    return dict(period=10000, latch=30000, done=42000)


def matched(info):
    cfg = config_for(info)
    if info.get("build_id") == E4_BUILD:
        c = cfg["values"]
        if (not e4_firmware_matches(info) or info.get("u_q24") != c["u_q24"]
                or any(info.get(k) != c[k] for k in ("i_trip", "v_trip", "v_margin", "v_max"))
                or c.get("protection_source") != "e4-design-v1" or not c.get("e4") or info.get("trip_ready") is not c["trip_ready"]
                or info.get("trip_q24") != c["trip_q24"]
                or info.get("protection_source") != c.get("protection_source", "disabled")
                or info.get("protection_record") != c.get("protection_record", "")):
            return False
    return all(info.get(k) == cfg[v] for k, v in (("params", "fingerprint"), ("pl_hash", "pl_hash")))


def build_label(info):
    # A readable archived pair does not confer PREPARE authority.
    names = {(8, APP22_ID, APP22): "app22", (9, APP23_ID, APP23): "app23",
             (10, E4_APP, APP24): "app24（中间版）", (10, E4_APP, APP24B): "app24b",
             (10, E4_APP, APP25): "app25（中间版）", (10, E4_APP, APP25B): "app25b",
             (10, E4_APP, APP26): "app26", (10, E4_APP, APP27): "app27（中间版）",
             (10, E4_APP, APP27B): "app27b", (10, E4_APP, ALIGNMENT_FIRMWARE): "app28"}
    key = (info.get("e4_schema"), info.get("application_id"), info.get("firmware_commit"))
    if info.get("build_id") == E4_BUILD and info.get("pl_interface_id") == E4_PL and matched(info):
        return names.get(key, "E4 未知版本")
    return "E4 配套未核实"


def power_ready(info):
    pair = {8: (APP22_ID, APP22), 10: (E4_APP, ALIGNMENT_FIRMWARE)}
    return (info.get("build_id") == E4_BUILD
            and (info.get("application_id"), info.get("firmware_commit")) == pair.get(info.get("e4_schema"))
            and info.get("pl_interface_id") == E4_PL and info.get("trip_ready") is True
            and matched(info))


def version_matches(info):
    # Compatible older E4 pairs can still report status and receive STOP.
    return power_ready(info) if info.get("build_id") == E4_BUILD else matched(info)


# Labels describe build constants. Live calibration belongs to diagnostics.
GROUPS = (
    ("系统与反馈", "pwm_hz:Hz dead_us:μs ts_acr:s ts_asr:s ts_pos:s rs:Ω ld:H lq:H tau:mm kf:N/A psi:Wb udc:V名义值 nm_count:nm/计数 delay_n:拍 zero_n:采样点 i_gain:A/count dc_gain:A/count u_gain:V/count phase_sign:三相符号 qep_sign:方向"),
    ("电流环", "id_limit:A给定上限 iq_limit:A给定及速度环输出上限 xi:阻尼 kp_acr:V/A ki_acr:V/(A·s) ki_ts_acr:每拍积分 kaw_acr:抗饱和 mod_max:调制限制"),
    ("速度环", "kp_asr:A/(mm/s) ki_asr:A/mm ki_ts_asr:每拍积分 kaw_asr:抗饱和 iq_int_limit:A积分限制 v_limit:mm/s默认给定上限 acc_up:mm/s² acc_dn:mm/s² v_ff_eps:mm/s v_over_eps:mm/s v_zero:mm/s"),
    ("位置与轨迹", "kp_pos:1/s x_dead:mm死区 v_pos:mm/s位置环限幅 v_traj:mm/s轨迹限幅 a_traj:mm/s² j_traj:mm/s³ ready_n:拍 ramp_s:s"),
    ("对齐与保护", "id_align:A对齐电流 rise_n:拍 hold_n:拍 fall_n:拍 theta_align:rad trim:rad x_soft:mm软限位 x_hard:mm故障边界 udc_min:V母线下限 udc_max:V母线上限 host_ms:ms心跳"),
    ("派生量 · motor_config.m", "align_n:拍 x_count:计数 iq_q24:Q24 id_q24:Q24 i_q24:Q24 dc_q24:Q24 u_q24:Q24 kp_q40:Q40 ki_ts_q40:Q40 kaw_q40:Q40"),
)


def describe(confirmed, cfg=CONFIG):
    lines = ["R5 与 PL 参数标识已匹配" if confirmed else "仅本地构建值，未与设备核对",
             "simulation/MotorControl/init_params.m  ·  电流按峰值标示",
             "增益是名义值，实际通道和零偏请查设备状态。", cfg["fingerprint"]]
    values = cfg["values"]
    if timing := values.get("probe_timing"):
        lines.append(f"四方向微动 · 每窗 {timing['period']} 拍 · 锁角 {timing['latch']} 拍 · 共 {timing['done']} 拍")
        lines.append("rise_n、hold_n、fall_n 分别为首窗、其余辨识窗和校验段的拍数。")
    if values.get("protection_source") == "e4-design-v1":
        lines.append("simulation/MotorControl/e4.json · 工程初值，预充由操作者现场判断")
        if "v_max" in values:
            lines.append(f"运行上限默认 {values['v_limit']:g} mm/s · 可申请 1～{values['v_max']:g} mm/s，生效值看采样回读")
    if values.get("protection_source") == "offline-only":
        lines.append("仅限离线模拟，禁止实机使用")
    elif values.get("protection_source") == "bench-v1":
        lines.append("台架保护记录 " + values["protection_record"])
    if values["trip_ready"]:
        if cfg is E4_CONFIG:
            lines.append("超速判停适用于 PWM 有输出且已离开或未进入初始对齐的阶段。")
        lines.append(f"构建保护值 · 实测相电流过流阈值 {values['i_trip']:g} A峰值，"
                     f"超速保护 {values['v_trip']:g} mm/s，余量 {values['v_margin']:g} mm/s")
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
