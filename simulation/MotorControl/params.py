"""Bind current limits and the generated FOC to the actual PL image."""
from hashlib import sha256
import json
from pathlib import Path
import sys


def export(run):
    data = (run / "params.json").read_bytes()
    c = json.loads(data)
    files = sorted((run / "hdl/AXU5EV_Experiment_FOC").glob("*.sv"))
    if len(files) != 29 or not any("obs_ud_raw" in f.read_text(encoding="utf8") for f in files):
        raise ValueError("Incomplete Motor_PL FOC export")
    pl = sha256(f"{c['id_q24']}:{c['iq_q24']}".encode())
    for f in files:
        for line in f.read_text(encoding="utf8").splitlines():
            if line.strip() and not line.strip().startswith("//"):
                pl.update(line.strip().encode() + b"\n")
    sig = int(pl.hexdigest()[:8], 16) & 0x7fffffff
    fingerprint = sha256(json.dumps(c, sort_keys=True).encode() + pl.digest()).hexdigest()
    header = ["#pragma once", f'#define MC_FINGERPRINT "{fingerprint}"', f"#define MC_PL_HASH {sig}u"]
    for name in ("id_limit", "iq_limit", "x_soft", "v_limit", "x_count", "align_n",
                 "id_q24", "iq_q24", "i_q24", "dc_q24", "u_q24"):
        val = c[name] if name in ("id_limit", "iq_limit", "v_limit", "x_soft") else str(int(c[name])) + "u"
        header.append(f"#define MC_{name.upper()} {val}")
    header.append("#define MC_PHASE_SIGN {" + ",".join(map(str, c["phase_sign"])) + "}")
    (run / "motor_params.h").write_bytes(("\n".join(header) + "\n").encode())
    (run / "motor.json").write_text(json.dumps(dict(values=c, fingerprint=fingerprint,
        pl_hash=sig, pl_sha256=pl.hexdigest()), indent=2) + "\n", encoding="utf8", newline="\n")
    return sig


if __name__ == "__main__":
    print(export(Path(sys.argv[1])))
