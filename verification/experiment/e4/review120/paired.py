"""Compare app22 and app23 after every advance_frames step in the real R5 IRQ fixture."""
from pathlib import Path
from zipfile import ZipFile
import argparse
import hashlib
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[4]
SCENARIOS = ["servo-speed", "servo-position", "servo-reentry", "servo-pause", "speed-ready"]
PROBE = """
        static FILE *record;
        if (!record) record = fopen("states.bin", "wb");
        assert(record);
        const double fields[] = {
            AXU5EV_Motor_Control_System_DW.x_s_z_DSTATE,
            AXU5EV_Motor_Control_System_DW.UnitDelay_DSTATE,
            AXU5EV_Motor_Control_System_DW.PI_Reset_Output,
            AXU5EV_Motor_Control_System_DW.obs_v_ref_pos,
            AXU5EV_Motor_Control_System_DW.spd_cnt_z_DSTATE,
            AXU5EV_Motor_Control_System_DW.pos_cnt_z_DSTATE,
            e4.state, e4.step, simulated_drive, pl.offered_iq
        };
        assert(fwrite(AXU5EV_Motor_Control_System_Y.runtime_frame, 8, 41, record) == 41);
        assert(fwrite(AXU5EV_Motor_Control_System_Y.reference_commit, 8, 8, record) == 8);
        assert(fwrite(fields, 8, 10, record) == 10);
"""
parser = argparse.ArgumentParser()
parser.add_argument("work", type=Path, help="new folder below .runtime")
parser.add_argument("d6", type=Path, help="existing hardware folder with package and package23")
parser.add_argument("--cc", default="gcc")
parser.add_argument("--current", default="348d7db", help="app23 source revision")
args = parser.parse_args()
work = args.work.resolve()
work.mkdir(parents=True)
for rev, package in (("d55fa75", "package"), (args.current, "package23")):
    folder = work / rev
    folder.mkdir()
    archive = folder / "sources.zip"
    subprocess.run(["git", "archive", "-o", str(archive), rev, "firmware/r5", "tests/e4_control.c",
                    "tests/test_e4_control.py", "verification/experiment/ax04b/test_r5_runtime.c",
                    "verification/experiment/ax04b/run_r5_runtime_test.py",
                    "verification/experiment/ax05a/test_online.c"], cwd=ROOT, check=True)
    with ZipFile(archive) as files:
        files.extractall(folder)
    fixture = folder / "tests/e4_control.c"
    code = fixture.read_text(encoding="utf8")
    step = "        frame(true);\n        if (relay_required"
    assert code.count(step) == 1
    fixture.write_text(code.replace(step, "        frame(true);\n"+PROBE+"        if (relay_required"),
                       encoding="utf8")
    out = folder / "build"
    subprocess.run([sys.executable, "tests/test_e4_control.py", "--cc", args.cc, "--params",
                    str(args.d6.resolve()/package), "--output", str(out), "--cases", SCENARIOS[0]],
                   cwd=folder, check=True, stdout=subprocess.DEVNULL)
    for scenario in SCENARIOS:
        if scenario != SCENARIOS[0]:
            subprocess.run([str(out/"formal/control.exe"), scenario], cwd=folder, check=True,
                           stdout=subprocess.DEVNULL)
        target = folder / (scenario+".bin")
        (folder/"states.bin").rename(target)
        if package == "package23":
            result = target.read_bytes()
            assert result and len(result) % (59*8) == 0
            assert result == (work/"d55fa75"/target.name).read_bytes(), scenario
            print("PASS", scenario, len(result)//(59*8), "frames x 59", hashlib.sha256(result).hexdigest())
