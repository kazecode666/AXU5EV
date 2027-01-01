"""Direct host execution of the real E4 IRQ and generated ARM control model."""
from pathlib import Path
import argparse
import os
import shutil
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
    main = local_main((firmware / "ax04b_main.c").read_text(encoding="utf-8"))
    # Alter only the measurement presented to the supervisor. AXI writes,
    # stage receipts, protection and the ERT still use the production path.
    main = main.replace('#include "e4_control.h"', '#include "e4_control.h"\n'
                        'static StopReason fixture_measure(const Ax04bModelResult *, StopReason);')
    (folder / "ax04b_main_host.inc").write_text(
        main.replace("e4_measure(&result, trip)", "fixture_measure(&result, trip)"), encoding="utf-8")
    generated = run / "r5"
    binary = folder / "control.exe"
    subprocess.run([cc, "-std=c11", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function",
                    "-O2", "-fno-fast-math", "-ffp-contract=off", "-DE4_SCENARIO",
                    "-DMBDL4_CONTROL", "-DMOTOR_CONTROL_AN706_UNIFIED", "-DE4_CONTROL", "-DAX05A_ONLINE",
                    "-DAX04B_BUILD_MODE=3", "-DAX04B_APPLICATION_ID=0x4534410au",
                    *[f"-I{p}" for p in (folder, firmware, run, generated)],
                    str(ROOT / "tests/e4_control.c"), str(firmware / "ax04b_adapter.c"),
                    *map(str, sorted(generated.glob("*.c"))), "-lm", "-o", str(binary)], check=True)
    return binary


def short_exit(source, target):
    # Exercise the same published ERT and policy export with only the exit
    # budget shortened. Keep this derivative restricted to host tests.
    sys.path.insert(0, str(ROOT / "scripts"))
    from e4_params import design, configure, export, validate_timing, probe_timing
    configure(source, verify=True, host=True)
    policy = dict(design()[1], exit_n=1000)
    validate_timing(policy)
    shutil.copytree(source, target)
    export(target, e4=policy, probe=probe_timing())
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cc", default="gcc")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--params", type=Path, required=True, help="E4 d6 package with motor_params.h and r5/")
    parser.add_argument("--cases", nargs="+", help="Run selected directed scenarios only")
    options = parser.parse_args()
    if Path(options.cc).is_absolute():
        os.environ["PATH"] = str(Path(options.cc).parent) + os.pathsep + os.environ["PATH"]
    plans = (
        ("formal", ["receipts", *(f"guard-{cut}-{event}" for cut in range(10)
                      for event in ("stop", "disconnect", "feedback", "travel", "current", "p0", "reset", "overrun")),
                    *(f"expire-{cut}" for cut in range(5)),
                    *(f"servo-speed-r4-{i}" for i in range(90001,90004)),
                    *(f"servo-speed-r5-{i}" for i in range(95001,95005)),
                    "a165", "offset-30", "offset-80", "offset-90", "offset-95", "offset--45", "offset--60", "tail-+", "tail--",
                    *(f"done-{at}{sign}{speed}" for at in (0,1) for sign in "+-" for speed in "56x"),
                    "blocked", "bias-corrupt", "warnings", "warning-trip", "hard+", "hard-", "servo-current", "servo-speed", "servo-position",
                    *(f"servo-{phase}{sign}{n}" for phase in ("cold", "ready")
                      for n in (499, 500, 501) for sign in ("+", "-")),
                    *(f"servo-{mode}-handoff-{kind}{sign}" for mode in ("speed","position","current")
                      for kind in ("done6","gap6","residual","check-2","check-3","check-5","check-6","check-x","trip")
                      for sign in "+-"),
                    *(f"servo-{mode}-handoff-cut-{cut}" for mode in ("speed","position","current")
                      for cut in ("version","stop","feedback","lost")),
                    "servo-handoff+", "servo-handoff-", "servo-reentry", "servo-pause", "servo-abort", "servo-invalid",
                    "five-modes", "voltage-travel", "current-travel", "voltage-speed", "current-speed",
                    "voltage-stop", "current-stop", "current-negative", "voltage-reject",
                    "retry-cal", "deny-cal", "reject-config", "zero-exact", "zero-cross", "zero-timeout",
                    "zero-invalid", "zero-version", "reset-timeout", "reset-stop", "reset-return", "reset-loss",
                    "reset-high-loss", "reset-high-return", "reset-bounce", "feedback-speed+", "feedback-speed-",
                    "reset-erru", "reset-high", "reset-both", "reset-recover", "reset-denied", "reset-stall", "cal-sum", "cal-mask",
                    "feedback-sum", "feedback-gain", "feedback-invalid", "feedback-version", "feedback-torn", "feedback-recal", "formal-sum",
                    "feedback-current", "feedback-old-id", "feedback-old-peak", "feedback-old-reason",
                    "feedback-bad-version", "ch5-current", "precharge-current",
                    "ch5-relay", "ch5-stop", "ch5-loss", "ch5-timeout", "ch5-denied", "ch5-fault",
                    "ch5-reentry", "ch5-ramp", "ch5-exit-reject",
                    "unload", "unload-invalid", "unload-stop", "unload-trip", "unload-post", "unload-timeout",
                    "trace", "trace-gap", "trace-delay", "cancel-align", "cancel-start", "noise", "rebound-pwm", "rebound-relay",
                         "precharge", "precharge-before", "precharge-after", "precharge-stop",
                         "precharge-fault-under", "precharge-fault-over", "precharge-fault-invalid",
                         "run-fault-under", "run-fault-over", "run-fault-invalid",
                         "cycle", "no-bus", "lost", "abort", "fault", "stop", "stage", "invalid", "timeout",
                         "pending+", "pending-", "rise+", "rise-", "hold+", "hold-", "hold-edge+", "hold-edge-", "drop+", "drop-",
                         "switch+", "switch-", "exit-speed", "exit-speed-", "speed-over+", "speed-over-",
                         "trip-travel", "trip-invalid", "trip-stop", "speed+", "speed-", "speed-run", "speed-run+", "speed-ready", "speed-ready-", "pwm-off+", "pwm-off-", "travel",
                         "ptp-stop", "ptp-fault", "ptp-loss",
                         "current", "r5-current", "ready-end", "a0", "a5", "a15", "a45", "a90", "a180", "a-90"]),
        ("short", ["short-cal", "missing-cal"]))
    unknown = set(options.cases or ()) - {name for _, cases in plans for name in cases}
    if unknown:
        parser.error(f"Unknown E4 cases: {sorted(unknown)}")
    # Historical plant verdicts have no matching R6 physical data. Never
    # evaluate or report them against the scripted counter fixture.
    historical = {case for case in plans[0][1] if case.startswith(
        ("servo-speed-r4-", "servo-speed-r5-", "offset-")) or (case.startswith("a") and case[1:].lstrip("-").isdigit())}
    if historical.intersection(options.cases or ()):
        parser.error("Physical cases require the original frozen package and fixture")
    if not options.cases:
        print("NOT_RUN historical plant cases", sorted(historical))
    for profile, scenarios in plans:
        scenarios = [case for case in scenarios if case not in historical]
        if options.cases:
            scenarios = [name for name in scenarios if name in options.cases]
            if not scenarios:
                continue
        folder = options.output / profile
        run = options.params
        if profile == "short":
            run = short_exit(options.params, options.output / "short_params")
        binary = build(folder, run, options.cc)
        for name in scenarios:
            result = subprocess.run([binary, name], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            print(result.stdout, end="", flush=True)
            (folder / (name + ".log")).write_text(result.stdout, encoding="utf-8")
            result.check_returncode()
