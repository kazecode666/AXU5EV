"""Bind current limits and the generated FOC to the actual PL image."""
from hashlib import sha256
import json
from pathlib import Path
import re
import sys


def sources(run):
    files = [run / "params.json", *sorted((run / "r5").glob("*.[ch]")),
             *sorted((run / "hdl/AXU5EV_Experiment_FOC").glob("*.sv"))]
    if not (run / "r5/AXU5EV_Motor_Control_System.c").is_file() or len(files) < 31:
        raise ValueError("Missing ERT or HDL export")
    return {p.relative_to(run).as_posix(): sha256(p.read_bytes()).hexdigest() for p in files}


def probe_values(t):
    return dict(probe_timing=t, rise_n=t["period"], hold_n=t["latch"]-t["period"],
                fall_n=t["done"]-t["latch"], align_n=t["done"])


def export(run, *, release=False, verify=False, e4=None, probe=None):
    if sources(run) != json.loads((run / "generation.json").read_text()):
        raise ValueError("Mixed generation: regenerate ERT, HDL and parameters together")
    data = (run / "params.json").read_bytes()
    c = json.loads(data)
    if release and e4 is None:
        if c["trip_ready"] is True:
            if c.get("protection_source") != "bench-v1" or not re.fullmatch(
                    r"reviewed:[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", c.get("protection_record", "")):
                raise ValueError("Offline or unclassified protection cannot be released")
        elif (c["trip_ready"] is not False or "protection_source" in c or
              any(c[key] != 0 for key in ("i_trip", "v_trip", "v_margin", "trip_q24"))):
            raise ValueError("Inconsistent disabled protection")
    files = sorted((run / "hdl/AXU5EV_Experiment_FOC").glob("*.sv"))
    if len(files) != 29 or not any("obs_ud_raw" in f.read_text(encoding="utf8") for f in files):
        raise ValueError("Incomplete Motor_PL FOC export")
    pl = sha256(f"peak-v1:{c['id_q24']}:{c['iq_q24']}".encode())
    for f in files:
        for line in f.read_text(encoding="utf8").splitlines():
            if line.strip() and not line.strip().startswith("//"):
                pl.update(line.strip().encode() + b"\n")
    if e4 is not None:
        if release and (c.get("protection_source") != "e4-design-v1" or not c["trip_ready"]):
            raise ValueError("Unclassified E4 generation")
        # Bind the register/comparator image to the entire E4 policy, not only the dq clamps.
        c["e4"] = e4
        pl.update(b"AXU5EV-E4-D6:" + json.dumps(c, sort_keys=True, allow_nan=False).encode())
    sig = int(pl.hexdigest()[:8], 16) & 0x7fffffff
    # d6 was sealed with the legacy timing. Only software consumes the
    # new schedule, bound to the ERT and the Studio fingerprint below.
    if probe is not None:
        c.update(probe_values(probe))
    ert = sha256(json.dumps({name: digest for name, digest in sources(run).items()
                             if name.startswith("r5/")}, sort_keys=True).encode())
    fingerprint = sha256(json.dumps(c, sort_keys=True).encode() + pl.digest() + ert.digest()).hexdigest()
    header = ["#pragma once", f'#define MC_FINGERPRINT "{fingerprint}"', f"#define MC_PL_HASH {sig}u"]
    for name in ("id_limit", "iq_limit", "x_soft", "v_limit", "x_count", "align_n",
                 "id_q24", "iq_q24", "i_q24", "dc_q24", "u_q24"):
        val = c[name] if name in ("id_limit", "iq_limit", "v_limit", "x_soft") else str(int(c[name])) + "u"
        header.append(f"#define MC_{name.upper()} {val}")
    header.extend([f"#define MC_TRIP_READY {int(c['trip_ready'])}",
                   f"#define MC_TRIP_Q24 {int(c['trip_q24'])}u",
                   f"#define MC_V_TRIP {float(c['v_trip'])!r}"])
    header.append("#define MC_PHASE_SIGN {" + ",".join(map(str, c["phase_sign"])) + "}")
    if e4 is not None:
        header.extend(f"#define MC_{name.upper()} {float(c[name])!r}"
                      for name in ("v_max", "v_pos", "v_traj", "a_traj", "j_traj"))
        header += [f"#define MC_U_TEST_LIMIT {c['u_test_limit']}", f"#define MC_U_TEST_Q24 {c['u_test_q24']}u"]
        header += [f"#define MC_I_TRIP {float(c['i_trip'])!r}", f"#define MC_V_MARGIN {float(c['v_margin'])!r}"]
        header.extend(f"#define MC_{key.upper()} {value}u" for key, value in e4.items())
        header += ['#define MC_PROTECTION_SOURCE "' + c.get("protection_source", "disabled") + '"',
                   '#define MC_PROTECTION_RECORD "' + c.get("protection_record", "") + '"']
        if c.get("protection_source") == "offline-only":
            header += ["#if defined(__arm__) || defined(__aarch64__) || !defined(E4_HOST_TEST)",
                       "#error Offline E4 parameters are for host tests only", "#endif"]
    if probe is not None:
        header.extend(f"#define MC_PROBE_{key.upper()} {value}u" for key, value in probe.items())
    config = dict(values=c, fingerprint=fingerprint, pl_hash=sig,
                  pl_sha256=pl.hexdigest(), r5_sha256=ert.hexdigest())
    outputs = {"motor_params.h": "\n".join(header), "motor.json": json.dumps(config, indent=2)}
    for name, body in outputs.items():
        target = run / name
        expected = (body + "\n").encode()
        if verify:
            if target.read_bytes() != expected:
                raise ValueError(f"Mismatched export: {name}")
        else:
            target.write_bytes(expected)
    return sig


if __name__ == "__main__":
    run = Path(sys.argv[1])
    if sys.argv[2:] == ["--seal"]:
        with (run / "generation.json").open("x") as stream:
            json.dump(sources(run), stream, indent=2)
    elif sys.argv[2:] == ["--verify"]:
        print(export(run, release=True, verify=True))
    elif sys.argv[2:] == ["--release"]:
        print(export(run, release=True))
    elif not sys.argv[2:]:
        print(export(run))
    else:
        raise SystemExit("Expected --seal, --verify, --release or no flag")
