"""Check the single E4 generation and failures without field release."""
from pathlib import Path
import argparse
import json
import math
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from e4_params import SPEC, bus_gain_q24, check_ert, design, STUDIO, configure, stage, validate, validate_timing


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
    reject("stale ERT", check_ert, frozen)
    normal = stage(frozen, default)
    assert configure(default, verify=True) == normal
    assert (default / "motor.json").read_bytes() == STUDIO.read_bytes()
    c = json.loads((default / "params.json").read_bytes())
    check_timing(c)
    assert c["phase_sign"] == [-1, -1, -1] and c["i_q24"] == c["dc_q24"] == 58182
    reject("mixed polarity", validate, dict(c, phase_sign=[-1, 1, -1]))
    reject("test voltage", validate, dict(c, u_test_limit=1))
    assert c["trip_ready"] and c["trip_q24"] == 25165824 and c["v_trip"] == 100 and c["v_margin"] == 10
    assert c["v_max"] == 30 and c["v_limit"] == c["v_pos"] == c["v_traj"] == 20
    validate(dict(c, v_limit=30, v_pos=29, v_traj=28))
    q = 1 << 24
    assert [bus_gain_q24(v/q) for v in (51200.5, 51201.5)] == [51200, 51202]
    for invalid in (0, -1, 0.5/q, 128, 128-.5/q, math.nan):
        reject("bad gain", bus_gain_q24, invalid)
    assert c["u_q24"] == 51200
    reject("mixed CH5", validate, dict(c, u_q24=51201))
    spec = out / "alternate.json"
    spec.write_text(json.dumps(dict(json.loads(SPEC.read_bytes()), u_gain=51201/q)))
    with patch("e4_params.SPEC", spec):
        other = out / "alternate/formal"
        alt = stage(frozen, other)
        assert configure(other, verify=True) == alt and alt["values"]["u_q24"] == 51201
        assert all(alt[k] != normal[k] for k in ("pl_hash", "fingerprint"))
    assert (default / "motor.json").read_bytes() == STUDIO.read_bytes()
    print("PASS CH5 51200 and isolated 51201", normal["pl_hash"], alt["pl_hash"])
    floor = math.floor(math.hypot(c["id_limit"], c["iq_limit"]) * q + .5)
    print("Q24 reference", floor, "first admissible code", floor+1)
    validate(dict(c, i_trip=(floor+1)/q, trip_q24=floor+1))
    for label, diff in [
        ("equal vector", dict(i_trip=(floor+.9)/q, trip_q24=floor)),
        ("outside envelope", dict(i_trip=2+1/q, trip_q24=2*q+1)),
        ("round up", dict(i_trip=1.5-.1/q)),
        ("zero margin", dict(v_margin=0)),
        ("stale trip", dict(v_trip=30)),
        ("short margin", dict(v_margin=9.99)),
        ("speed gap", dict(v_margin=71)),
        ("invalid speed", dict(v_max=math.nan)),
        ("excess speed", dict(v_max=30.01)),
        ("slow deceleration", dict(acc_dn=90)),
        ("position above limit", dict(v_pos=21)),
        ("trajectory above position", dict(v_traj=21)),
        ("zero acceleration", dict(a_traj=0)),
        ("excess jerk", dict(j_traj=1001)),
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
