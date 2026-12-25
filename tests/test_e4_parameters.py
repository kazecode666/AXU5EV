"""Check the single E4 generation and failures without field release."""
from pathlib import Path
import argparse
import json
import math
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from e4_params import design, STUDIO, configure, stage, validate, validate_timing


def reject(label, operation, *args, **kwargs):
    try:
        operation(*args, **kwargs)
    except ValueError as err:
        print("REJECT", label, str(err))
        return
    raise AssertionError(label)


def check_timing(c):
    policy = design()[1]
    validate(c)
    validate_timing(dict(policy, exit_n=1000))
    reject("wrong zero length", validate, dict(c, zero_n=1000))
    reject("single settle frame", validate_timing, dict(policy, settle_n=1))
    reject("exit <= settle", validate_timing, dict(policy, exit_n=policy["settle_n"]))
    reject("heartbeat disabled", validate_timing, dict(policy, heartbeat_n=0))
    print("PASS E4 timing policy, 1000 exit frames with 1024 zero samples")


def check(frozen, out):
    default = out / "formal"
    normal = stage(frozen, default)
    assert configure(default, verify=True) == normal
    assert (default / "motor.json").read_bytes() == STUDIO.read_bytes()
    c = json.loads((default / "params.json").read_bytes())
    check_timing(c)
    assert c["trip_ready"] and c["trip_q24"] == 25165824 and c["v_trip"] == 30 and c["v_margin"] == 10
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
    # Damage only the temporary negative-test copy. Preserve the canonical profile.
    fixture = out / "mixed"
    import shutil
    shutil.copytree(default, fixture)
    shutil.copyfile(frozen / "motor_params.h", fixture / "motor_params.h")
    reject("mixed header", configure, fixture, verify=True)
    print("PASS E4 parameters, field NOT_RUN")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O")
    p = argparse.ArgumentParser()
    p.add_argument("--frozen", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    check(a.frozen, a.output)
