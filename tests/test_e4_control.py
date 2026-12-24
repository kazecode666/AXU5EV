"""Direct host execution of the real E4 IRQ and generated ARM control model."""
from pathlib import Path
import argparse
import os
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "verification/experiment/ax04b"))
from run_r5_runtime_test import BSP, local_main


def build(folder, run, cc):
    folder.mkdir(parents=True)
    firmware = ROOT / "firmware/r5/motor_control/ax04b"
    (folder / "ax04b_host_platform.h").write_text(BSP, encoding="utf-8")
    for header in ("ax04b_bsp.h", "xil_cache.h", "xil_exception.h", "xil_io.h",
                   "xil_printf.h", "xparameters.h", "xscugic.h"):
        (folder / header).write_text('#include "ax04b_host_platform.h"\n', encoding="utf-8")
    (folder / "ax04b_main_host.inc").write_text(
        local_main((firmware / "ax04b_main.c").read_text(encoding="utf-8")), encoding="utf-8")
    generated = run / "r5"
    binary = folder / "control.exe"
    subprocess.run([cc, "-std=c11", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function",
                    "-O2", "-fno-fast-math", "-ffp-contract=off", "-DE4_HOST_TEST", "-DE4_SCENARIO",
                    "-DMBDL4_CONTROL", "-DMOTOR_CONTROL_AN706_UNIFIED", "-DE4_CONTROL", "-DAX05A_ONLINE",
                    "-DAX04B_BUILD_MODE=3", "-DAX04B_APPLICATION_ID=0x45344101u",
                    *[f"-I{p}" for p in (folder, firmware, run, generated)],
                    str(ROOT / "tests/e4_control.c"), str(firmware / "ax04b_adapter.c"),
                    *map(str, sorted(generated.glob("*.c"))), "-lm", "-o", str(binary)], check=True)
    return binary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cc", default="gcc")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--params", type=Path, default=ROOT / ".runtime/e4/ert175")
    options = parser.parse_args()
    if Path(options.cc).is_absolute():
        os.environ["PATH"] = str(Path(options.cc).parent) + os.pathsep + os.environ["PATH"]
    for profile, scenarios in (
        ("formal", ["disabled"]),
        ("formal_test", ["cycle", "no-bus", "lost", "abort", "fault", "stop", "stage", "invalid", "timeout",
                         "speed+", "speed-", "speed-run", "speed-ready", "travel",
                         "current", "r5-current", "ready-end", "a0", "a5", "a15", "a45", "a-90"])):
        folder = options.output / profile
        binary = build(folder, options.params / profile, options.cc)
        for name in scenarios:
            result = subprocess.run([binary, name], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            print(result.stdout, end="", flush=True)
            (folder / (name + ".log")).write_text(result.stdout, encoding="utf-8")
            result.check_returncode()
