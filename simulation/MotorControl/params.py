"""Bind current limits and the generated FOC to the actual PL image."""
from hashlib import sha256
import json
from pathlib import Path
import sys


def sources(run):
    files = [run / "params.json", *sorted((run / "r5").glob("*.[ch]")),
             *sorted((run / "hdl/AXU5EV_Experiment_FOC").glob("*.sv"))]
    if not (run / "r5/AXU5EV_Motor_Control_System.c").is_file() or len(files) < 31:
        raise ValueError("Missing ERT or HDL export")
    return {p.relative_to(run).as_posix(): sha256(p.read_bytes()).hexdigest() for p in files}


def export(run):
    if sources(run) != json.loads((run / "generation.json").read_text()):
        raise ValueError("Mixed generation: regenerate ERT, HDL and parameters together")
    data = (run / "params.json").read_bytes()
    c = json.loads(data)
    files = sorted((run / "hdl/AXU5EV_Experiment_FOC").glob("*.sv"))
    if len(files) != 29 or not any("obs_ud_raw" in f.read_text(encoding="utf8") for f in files):
        raise ValueError("Incomplete Motor_PL FOC export")
    pl = sha256(f"peak-v1:{c['id_q24']}:{c['iq_q24']}".encode())
    for f in files:
        for line in f.read_text(encoding="utf8").splitlines():
            if line.strip() and not line.strip().startswith("//"):
                pl.update(line.strip().encode() + b"\n")
    sig = int(pl.hexdigest()[:8], 16) & 0x7fffffff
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
    (run / "motor_params.h").write_bytes(("\n".join(header) + "\n").encode())
    (run / "motor.json").write_text(json.dumps(dict(values=c, fingerprint=fingerprint,
        pl_hash=sig, pl_sha256=pl.hexdigest(), r5_sha256=ert.hexdigest()), indent=2) + "\n", encoding="utf8", newline="\n")
    return sig


if __name__ == "__main__":
    run = Path(sys.argv[1])
    if sys.argv[2:] == ["--seal"]:
        with (run / "generation.json").open("x") as stream:
            json.dump(sources(run), stream, indent=2)
    else:
        print(export(run))
