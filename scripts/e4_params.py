"""Compose an E4-only export from the sealed T06 model generation. No target access."""
from hashlib import sha256
from pathlib import Path
import argparse
import json
import math
import re
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "simulation/MotorControl"))
from params import export, sources, probe_values

SPEC_SOURCE = ROOT / "simulation/MotorControl"
SPEC = SPEC_SOURCE / "e4.json"
# zero_ma is retained only in the frozen d6 parameter fingerprint.
KEYS = set("zero_ma zero_um_s settle_n exit_n vdc_lo_mv vdc_hi_mv precharge_n "
           "precharge_timeout heartbeat_n sum_ma vdc_diff_mv".split())
STUDIO = ROOT / "scripts/motor_control_studio/e4_motor.json"


def validate_timing(p):
    if not (1 < p["settle_n"] < p["exit_n"] and p["heartbeat_n"] > 0):
        raise ValueError("Invalid E4 time budgets")
    return p


def bus_gain_q24(value):
    if type(value) not in (int, float) or not 0 < value < 128:
        raise ValueError("Invalid CH5 slope")
    gain = round(value * 2**24)  # nearest, ties to even
    if not 0 < gain <= 0x7fffffff:
        raise ValueError("CH5 slope outside signed Q24")
    return gain


def validate(c):
    if c["u_q24"] != bus_gain_q24(c["u_gain"]):
        raise ValueError("Inconsistent CH5 gain")
    if (c["phase_sign"] != [-1, -1, -1] or c["i_q24"] <= 0 or c["dc_q24"] <= 0
            or c["u_test_limit"] != 0.5 or c["u_test_q24"] != 8388608
            or math.sqrt(2)*c["u_test_limit"] > c["rs"]*c["id_limit"]):
        raise ValueError("E4 d6 needs signed ABC, positive magnitudes and the reviewed voltage bound")
    if c["zero_n"] != 1024:
        raise ValueError("E4 requires 1024 zero samples")
    if not all(type(c[k]) in (int, float) and math.isfinite(c[k])
               for k in ("i_trip", "v_trip", "v_margin", "v_max", "v_limit", "v_pos",
                         "v_traj", "a_traj", "j_traj", "acc_dn")):
        raise ValueError("Non-numeric E4 protection")
    q = 1 << 24
    vector = math.floor(math.hypot(c["id_limit"], c["iq_limit"]) * q + .5)
    if not (c["trip_ready"] is True and 0 < c["i_trip"] <= 2 and
            vector < c["trip_q24"] == math.floor(c["i_trip"] * q) and
            1 <= c["v_traj"] <= c["v_pos"] <= c["v_limit"] <= c["v_max"] <= 30 and
            1 <= c["a_traj"] <= 200 and 1 <= c["j_traj"] <= 1000 and 0 < c["acc_dn"] <= 100 and
            c["v_max"]**2/(2*c["acc_dn"]) < (c["x_hard"] - c["x_soft"])/2 and
            c["v_margin"] >= 10 and c["v_trip"] == 100 <= 100*c["tau"]/(2*math.pi) and
            c["v_trip"] >= c["v_max"] + c["v_margin"]):
        raise ValueError("Invalid E4 thresholds or margin")


def design():
    spec = json.loads(SPEC.read_bytes())
    p = spec.pop("policy")
    if set(spec) != {"i_trip", "v_trip", "v_margin", "v_max", "u_gain", "u_test_limit"}:
        raise ValueError("Incomplete E4 design")
    src = (SPEC_SOURCE / "init_params.m").read_text(encoding="utf8")
    signs, = re.findall(r"^c\.phase_sign = \[([^\]]+)\];", src, re.M)
    c = dict(spec, phase_sign=[int(v) for v in signs.split()], u_test_q24=round(spec["u_test_limit"] * 2**24),
             u_q24=bus_gain_q24(spec["u_gain"]), trip_ready=True, trip_q24=math.floor(spec["i_trip"] * 2**24),
             protection_source="e4-design-v1")
    if not (set(p) == KEYS and all(type(v) is int and 0 < v < 2**31 for v in p.values()) and
            12000 <= p["vdc_lo_mv"] < p["vdc_hi_mv"] <= 60000 and
            p["vdc_diff_mv"] < p["vdc_lo_mv"] and
            p["sum_ma"] < c["i_trip"]*1000 and p["zero_um_s"] < c["v_trip"]*1000 and
            p["precharge_n"] < p["precharge_timeout"]):
        raise ValueError("Invalid E4 policy")
    return c, validate_timing(p)


ERT = ROOT / "generated/experiment/e4_11/r5"
MODEL = ROOT / "simulation/experiment/AXU5EV_Motor_Control_System.slx"
TIMING = ERT.parent / "probe_timing.json"
INPUTS = (MODEL, TIMING, MODEL.parent / "parameters/axu5ev_probe_timing.m", *sorted((ROOT / "verification/experiment").glob("ax04_control_*.[ch]")), SPEC_SOURCE / "init_params.m", SPEC_SOURCE / "motor_config.m", SPEC,
          MODEL.parent / "parameters/axu5ev_experiment_parameters.m",
          MODEL.parent / "scripts/axu5ev_experiment_initialize_model.m",
          MODEL.parent / "scripts/axu5ev_experiment_generate_control.m")


def ert_seal(run):
    files = [*INPUTS, *sorted((run / "r5").glob("*.[ch]"))]
    return {f.relative_to(ROOT).as_posix() if f in INPUTS
            else (ERT / f.name).relative_to(ROOT).as_posix():
            sha256(f.read_bytes()).hexdigest() for f in files}


def import_ert(run):
    """Import a fresh axu5ev_experiment_generate_control export into a new version only."""
    report = json.loads((run / "ert_work/control_generation.json").read_bytes())
    if not (report["status"] == report["host_mex"] == "PASS" and
            report["production"] == "ARM Compatible->ARM Cortex-R" and
            Path(report["source"]).samefile(MODEL) and Path(report["build_info"]).is_file() and
            Path(report["generated_directory"]).samefile(run / "r5") and
            sorted(report["exported_files"]) == sorted(f.name for f in (run / "r5").glob("*.[ch]"))):
        raise ValueError("Expected the new E4 Cortex-R generation and host MEX")
    timing = report["probe_timing"]
    ERT.parent.mkdir(parents=True)
    TIMING.write_bytes((json.dumps(timing, indent=2) + "\n").encode())
    shutil.copytree(run / "r5", ERT)
    (ERT.parent / "generation.json").write_bytes(json.dumps(ert_seal(ERT.parent), indent=2).encode())


def check_ert(run):
    seal = json.loads((ERT.parent / "generation.json").read_bytes())
    if ert_seal(ERT.parent) != seal or ert_seal(run) != seal:
        raise ValueError("Changed E4 model, parameters or ERT")


def probe_timing():
    return json.loads(TIMING.read_bytes())


def check_d6(cfg, old):
    expected = dict(old["values"], **probe_values(probe_timing()))
    if cfg["values"] != expected or any(cfg[k] != old[k] for k in ("pl_hash", "pl_sha256")):
        raise ValueError("d6 PL or frozen parameters changed")


def configure(run, *, verify, host=False):
    check_ert(run)
    c = json.loads((run / "params.json").read_bytes())
    validate(c)
    guard, policy = design()
    daily = json.loads(STUDIO.with_name("motor.json").read_bytes())["values"]
    if c != dict(daily, **guard):
        raise ValueError("Not the unified daily generation")
    export(run, release=True, verify=verify, e4=policy, probe=probe_timing())
    return json.loads((run / "motor.json").read_bytes())


def restage(frozen, run):
    """Keep d6 and its previous software intact, replace only the sealed ERT."""
    export(frozen, release=True, verify=True, e4=design()[1])
    old = json.loads((frozen / "motor.json").read_bytes())
    run.mkdir(parents=True)
    shutil.copytree(frozen / "hdl", run / "hdl")
    shutil.copytree(ERT, run / "r5")
    shutil.copyfile(frozen / "params.json", run / "params.json")
    (run / "generation.json").write_bytes(json.dumps(sources(run), indent=2).encode())
    cfg = configure(run, verify=False)
    check_d6(cfg, old)
    print("E4", cfg["fingerprint"], cfg["pl_hash"], cfg["r5_sha256"])


def stage(frozen, run):
    # Verify existing T06 seal, daily limits, FOC and ERT. Never edit the model exports.
    export(frozen, release=True, verify=True)
    cfg = json.loads((frozen / "motor.json").read_bytes())
    if cfg["values"]["trip_ready"] is not False:
        raise ValueError("Use the frozen T06 disabled generation as the base")
    c = cfg["values"]
    baseline = json.loads((ROOT / "scripts/motor_control_studio/motor.json").read_bytes())
    if any(cfg[k] != baseline[k] for k in ("pl_sha256", "r5_sha256")):
        raise ValueError("Different ERT/FOC generation")
    if c != baseline["values"]:
        raise ValueError("Different daily parameters. Review the new model generation first")
    c.update(design()[0])
    validate(c)
    run.mkdir(parents=True)
    shutil.copytree(frozen / "hdl", run / "hdl")
    shutil.copytree(ERT, run / "r5")
    (run / "params.json").write_bytes(json.dumps(c, indent=2).encode())
    (run / "generation.json").write_bytes(json.dumps(sources(run), indent=2).encode())
    cfg = configure(run, verify=False)
    print("E4", "fingerprint", cfg["fingerprint"], "PL", cfg["pl_hash"])
    return cfg


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("kind", choices=["stage", "restage", "verify", "import-ert"])
    parser.add_argument("run", type=Path)
    parser.add_argument("--frozen", type=Path)
    args = parser.parse_args()
    if args.kind == "verify":
        print(configure(args.run, verify=True)["fingerprint"])
    elif args.kind == "import-ert":
        import_ert(args.run)
    elif args.frozen:
        (restage if args.kind == "restage" else stage)(args.frozen, args.run)
    else:
        parser.error("--frozen is required")
