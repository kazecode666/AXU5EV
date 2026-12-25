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
from params import export, sources

# In the disabled image these counters are used for feedback and diagnostics only.
DISABLED = dict(zero_ma=0, zero_um_s=0, settle_n=100, exit_n=10000, vdc_lo_mv=0,
                vdc_hi_mv=0, precharge_n=0, precharge_timeout=0, heartbeat_n=5000,
                sum_ma=100, vdc_diff_mv=0)
OFFLINE = dict(DISABLED, zero_ma=100, zero_um_s=1000, vdc_lo_mv=44000, vdc_hi_mv=50000,
               precharge_n=5000, precharge_timeout=100000, vdc_diff_mv=1000)
STUDIO = ROOT / "scripts/motor_control_studio/e4_motor.json"


def validate_timing(p):
    if not (1 < p["settle_n"] < p["exit_n"] and p["heartbeat_n"] > 0):
        raise ValueError("Invalid E4 time budgets")
    return p


def validate(c):
    if c["zero_n"] != 1024:
        raise ValueError("E4 requires 1024 zero samples")
    if c["trip_ready"] is False:
        if any(c[k] != 0 for k in ("trip_q24", "i_trip", "v_trip", "v_margin")) or \
                "protection_source" in c or "protection_record" in c:
            raise ValueError("Invalid inhibited profile")
        return
    q = 1 << 24
    vector = math.floor(math.hypot(c["id_limit"], c["iq_limit"]) * q + .5)
    if not (c["trip_ready"] is True and 0 < c["i_trip"] <= 2 and
            vector < c["trip_q24"] == math.floor(c["i_trip"] * q) and
            c["v_margin"] > 0 and c["v_limit"] < c["v_trip"] <= 100*c["tau"]/(2*math.pi) and
            c["v_trip"] >= c["v_limit"] + c["v_margin"]):
        raise ValueError("Invalid E4 thresholds or margin")


def bench_policy(run, c):
    # Only a reviewed record committed alongside the release may enable the build.
    # A filename or a modified provenance label alone is insufficient.
    digest = sha256((run / "params.json").read_bytes()).hexdigest()
    record = c["protection_record"]
    if not re.fullmatch(r"reviewed:[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", record):
        raise ValueError("Invalid E4 review identifier")
    approved = ROOT / "coordination/reports/e4_bench" / (record.split(":")[1] + ".json")
    if not approved.is_file():
        raise ValueError("Missing E4 bench review for " + record)
    review = json.loads(approved.read_bytes())
    p = review["policy"]
    if not (review["record"] == record and review["params_sha256"] == digest and
            review["board"] == "AXU5EV-MBDL4-AN706-AQM30B2-parallel-ABI51X-v1" and
            review["approved"] is True and review["evidence"] and review["reviewer"] and
            set(p) == set(DISABLED) and all(type(v) is int and 0 < v < 2**31 for v in p.values()) and
            12000 <= p["vdc_lo_mv"] < p["vdc_hi_mv"] <= 60000 and
            p["vdc_diff_mv"] < p["vdc_lo_mv"] and p["zero_ma"] < c["i_trip"]*1000 and
            p["sum_ma"] < c["i_trip"]*1000 and p["zero_um_s"] < c["v_trip"]*1000 and
            p["precharge_n"] < p["precharge_timeout"]):
        raise ValueError("Missing or mismatched E4 bench review")
    if not isinstance(review["evidence"], dict):
        raise ValueError("Expected evidence file hashes")
    for name, expected in review["evidence"].items():
        path = (approved.parent / name).resolve()
        if not path.is_relative_to(approved.parent.resolve()) or sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError("Mismatched bench evidence")
    return validate_timing(p)


ERT = ROOT / "generated/experiment/e4_01/r5"


def check_ert(run):
    seal = json.loads((ERT.parent / "generation.json").read_bytes())
    for key, digest in seal.items():
        if sha256((ROOT / key).read_bytes()).hexdigest() != digest:
            raise ValueError("Changed E4 model, daily inputs or ERT: " + key)
    if {p.name: p.read_bytes() for p in ERT.glob("*.[ch]")} != {
            p.name: p.read_bytes() for p in (run / "r5").glob("*.[ch]")}:
        raise ValueError("Not the reviewed E4 ERT")


def configure(run, *, verify, host=False):
    check_ert(run)
    c = json.loads((run / "params.json").read_bytes())
    validate(c)
    if c.get("protection_source") == "offline-only" and host:
        policy = validate_timing(OFFLINE)
    elif c["trip_ready"]:
        if c.get("protection_source") != "bench-v1" or not c.get("protection_record", "").startswith("reviewed:"):
            raise ValueError("Offline-only or unclassified profile cannot be released")
        policy = bench_policy(run, c)
    else:
        policy = validate_timing(DISABLED)
    export(run, release=not host, verify=verify, e4=policy)
    return json.loads((run / "motor.json").read_bytes())


def stage(frozen, run, kind, bench=None):
    # Verify existing T06 seal, daily limits, FOC and ERT. Never edit the model exports.
    export(frozen, release=True, verify=True)
    cfg = json.loads((frozen / "motor.json").read_bytes())
    if cfg["values"]["trip_ready"] is not False:
        raise ValueError("Use the frozen T06 disabled generation as the base")
    if kind not in ("disabled", "offline-only", "power") or (kind == "power") != (bench is not None):
        raise ValueError("Power requires an explicit bench-v1 snapshot. Other paths forbid it")
    snapshot = bench if bench is not None else frozen
    c = json.loads((snapshot / "params.json").read_bytes())
    if bench is not None:
        validate(c)
        if c.get("protection_source") != "bench-v1" or not c["trip_ready"]:
            raise ValueError("Only a reviewed bench-v1 snapshot may enter the power build")
        bench_policy(bench, c)
    baseline = json.loads((ROOT / "scripts/motor_control_studio/motor.json").read_bytes())
    if any(cfg[k] != baseline[k] for k in ("pl_sha256", "r5_sha256")):
        raise ValueError("Different ERT/FOC generation")
    guard = {"i_trip", "v_trip", "v_margin", "trip_ready", "trip_q24", "protection_record", "protection_source"}
    if {k:v for k,v in c.items() if k not in guard} != {k:v for k,v in baseline["values"].items() if k not in guard}:
        raise ValueError("Different daily parameters. Review the new model generation first")
    run.mkdir(parents=True)
    shutil.copytree(frozen / "hdl", run / "hdl")
    shutil.copytree(ERT, run / "r5")
    if kind == "offline-only":
        c.update(i_trip=1.5, v_trip=30, v_margin=10, trip_ready=True,
                 trip_q24=25165824, protection_source="offline-only", protection_record="offline:e4-1")
        (run / "params.json").write_bytes(json.dumps(c, indent=2).encode())
    else:
        shutil.copyfile(snapshot / "params.json", run / "params.json")
    (run / "generation.json").write_bytes(json.dumps(sources(run), indent=2).encode())
    cfg = configure(run, verify=False, host=kind == "offline-only")
    print(kind, "fingerprint", cfg["fingerprint"], "PL", cfg["pl_hash"])
    return cfg


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("kind", choices=["disabled", "offline-only", "power", "verify"])
    parser.add_argument("run", type=Path)
    parser.add_argument("--frozen", type=Path)
    parser.add_argument("--bench", type=Path, help="motor_config output for reviewed bench-v1 only")
    args = parser.parse_args()
    if args.kind == "verify":
        print(configure(args.run, verify=True)["fingerprint"])
    elif args.frozen:
        stage(args.frozen, args.run, args.kind, args.bench)
    else:
        parser.error("--frozen is required")
