"""Check disabled and simulation-only paths. Never create a power package."""
from pathlib import Path
import argparse
import json
import math
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from e4_params import OFFLINE, STUDIO, bench_policy, configure, stage, validate, validate_timing


def reject(label, operation, *args, **kwargs):
    try:
        operation(*args, **kwargs)
    except ValueError as err:
        print("REJECT", label, str(err))
        return
    raise AssertionError(label)


def check_timing(c):
    validate(c)
    validate_timing(dict(OFFLINE, exit_n=1000))
    reject("wrong zero length", validate, dict(c, zero_n=1000))
    reject("single settle frame", validate_timing, dict(OFFLINE, settle_n=1))
    reject("exit <= settle", validate_timing, dict(OFFLINE, exit_n=OFFLINE["settle_n"]))
    reject("heartbeat disabled", validate_timing, dict(OFFLINE, heartbeat_n=0))
    print("PASS E4 timing policy, 1000 exit frames with 1024 zero samples")


def check(frozen, out):
    default, case = out / "formal", out / "formal_test"
    normal = stage(frozen, default, "disabled")
    offline = stage(frozen, case, "offline-only")
    assert configure(default, verify=True) == normal
    assert configure(case, verify=True, host=True) == offline
    assert (default / "motor.json").read_bytes() == STUDIO.read_bytes()
    assert not normal["values"]["trip_ready"] and normal["values"]["trip_q24"] == 0
    c = json.loads((case / "params.json").read_bytes())
    check_timing(c)
    assert c["trip_ready"] and c["trip_q24"] == 25165824 and c["v_trip"] == 30 and c["v_margin"] == 10
    assert normal["pl_hash"] != offline["pl_hash"] and normal["fingerprint"] != offline["fingerprint"]
    reject("host package at Vitis gate", configure, case, verify=True)
    reject("missing bench snapshot", stage, frozen, out / "missing", "power")
    reject("host snapshot for power", stage, frozen, out / "power", "power", case)
    reject("default snapshot for power", stage, frozen, out / "power", "power", default)
    # A claimed provenance without a matching reviewed record must fail.
    # Exercise the gate in memory. No relabelled snapshot is exported.
    reject("missing review even with a claimed record", bench_policy, case,
           dict(c, protection_source="bench-v1", protection_record="reviewed:absent-e4-negative-test"))
    assert not (out / "power").exists()
    q = 1 << 24
    floor = math.floor(math.hypot(c["id_limit"], c["iq_limit"]) * q + .5)
    print("Q24 reference", floor, "first admissible code", floor+1)
    validate(dict(c, i_trip=(floor+1)/q, trip_q24=floor+1))
    for label, diff in [
        ("equal vector", dict(i_trip=(floor+.9)/q, trip_q24=floor)),
        ("outside envelope", dict(i_trip=2+1/q, trip_q24=2*q+1)),
        ("round up", dict(i_trip=1.5-.1/q)),
        ("zero margin", dict(v_margin=0)),
        ("speed gap", dict(v_trip=29.999)),
        ("false disable", dict(trip_ready=False)),
    ]:
        reject(label, validate, dict(c, **diff))
    # Damage only the temporary negative-test copy. Preserve both canonical profiles.
    fixture = out / "mixed"
    import shutil
    shutil.copytree(default, fixture)
    shutil.copyfile(case / "motor_params.h", fixture / "motor_params.h")
    reject("mixed header", configure, fixture, verify=True)
    print("PASS E4 parameters, power NOT_GENERATED")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O")
    p = argparse.ArgumentParser()
    p.add_argument("--frozen", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    check(a.frozen, a.output)
