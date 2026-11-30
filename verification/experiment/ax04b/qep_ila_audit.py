"""Read routed QEP debug reports and require the matching ILA UUID."""

import argparse
import json
from pathlib import Path
import re


def check(passed, detail):
    if not passed:
        raise ValueError(detail)


def audit(hardware):
    check(
        (hardware / "qep_debug_profile.txt").read_text().strip() == "REAL_IO_QEP_DEBUG_R01",
        "QEP debug build marker missing or invalid",
    )
    reports = hardware / "reports"
    timing = (reports / "timing_summary.rpt").read_text()
    summary = timing.split("| Design Timing Summary", 1)[1].split("| Clock Summary", 1)[0]
    timing_row = re.search(
        r"^\s*" + r"\s+".join([r"(-?\d+\.\d+)", r"-?\d+\.\d+", r"(\d+)", r"\d+"] * 3)
        + r"\s*$",
        summary,
        re.MULTILINE,
    )
    check(timing_row is not None, "Routed design timing table not found")
    slacks = [float(timing_row[index]) for index in (1, 3, 5)]
    failures = [int(timing_row[index]) for index in (2, 4, 6)]
    check(min(slacks) >= 0 and not any(failures), "Setup, hold or pulse width failed")
    check_timing = (reports / "check_timing.rpt").read_text()
    for name in (
        "no_clock", "constant_clock", "pulse_width_clock", "unconstrained_internal_endpoints",
        "multiple_clock", "generated_clocks", "loops", "partial_input_delay",
        "partial_output_delay", "latch_loops",
    ):
        check(f"checking {name} (0)" in check_timing, f"Unexpected check_timing: {name}")

    route = (reports / "route_status.rpt").read_text()
    count = {}
    for metric in ("routable nets", "fully routed nets", "nets with routing errors"):
        count[metric] = int(re.search(rf"# of {metric}\.+\s*:\s*(\d+)", route)[1])
    check(
        count["routable nets"] == count["fully routed nets"] > 0
        and count["nets with routing errors"] == 0,
        "Design not fully routed",
    )

    cdc = (reports / "cdc.rpt").read_text()
    sync_names = ("qep_observe_meta_reg", "encoder.receiver/sync1_reg")
    matches = 0
    for port, bit in zip(("j16_qepa_i", "j16_qepb_i", "j16_qepz_i"), (2, 1, 0)):
        for name in sync_names:
            endpoint = rf"{re.escape(name)}\[{bit}\]/D"
            pattern = rf"^\s*\d+\s+CDC-3\s+Info\s+.*?\s+2\s+False Path\s+{port}\s+\S+{endpoint}\s*$"
            check(re.search(pattern, cdc, re.MULTILINE) is not None, f"CDC sync missing: {port}/{name}")
            matches += 1
    warnings = re.findall(r"^\s*\d+\s+CDC-\d+\s+Warning\b[^\r\n]*", cdc, re.MULTILINE)
    check(re.search(r"^\s*CDC-\d+\s+Critical\b", cdc, re.MULTILINE) is None, "Critical CDC")
    for warning in warnings:
        check("CDC-15" in warning and warning.count("dbg_hub/") >= 2, warning.strip())
    skew = (reports / "bus_skew.rpt").read_text()
    skew_slacks = [float(value) for value in re.findall(r"^\s*Slack \(MET\)\s*:\s*([\d.]+)ns", skew, re.MULTILINE)]
    check(skew_slacks and "Slack (VIOLATED)" not in skew, "Missing or violated debug hub bus skew")

    drc = (reports / "drc.rpt").read_text()
    check(not re.search(r"\|\s+(?:Critical Warning|Error)\s+\|", drc), "DRC error or critical warning")
    drc_warnings = dict(
        (rule, int(number)) for rule, number in
        re.findall(r"^\|\s+([\w-]+)\s+\|\s+Warning\s+\|[^|]+\|\s+(\d+)\s+\|", drc, re.MULTILINE)
    )
    check(
        drc_warnings.keys() <= {"DPIP-2", "DPOP-3", "DPOP-4", "PDCN-1569", "REQP-1617", "RTSTAT-10"},
        "Review new DRC warning categories before release",
    )
    util = (reports / "utilization.rpt").read_text()
    resources = {}
    for name in ("CLB LUTs", "CLB Registers", "Block RAM Tile", "DSPs"):
        row = re.search(rf"^\|\s+{name}\s+\|\s+([\d.]+)\s+\|[^|]+\|[^|]+\|\s+(\d+)\s+\|", util, re.MULTILINE)
        check(row is not None, f"Cannot read utilization: {name}")
        resources[name] = {"used": float(row[1]), "available": int(row[2])}
        check(float(row[1]) <= int(row[2]), f"Resource limit exceeded: {name}")

    probes = json.loads((hardware / "ax04b_real.ltx").read_text(encoding="utf-8"))
    cores = [
        core
        for data in probes["ltx_root"]["ltx_data"]
        for core in data["debug_cores"]
        if core["type"] == "ILA_V3"
    ]
    check(len(cores) == 1 and cores[0]["name"].endswith("/realtime_ila"), "Unexpected ILA core")
    core = cores[0]
    run_log = (hardware / "project/ax02a_ps.runs/impl_1/runme.log").read_text(encoding="utf-8", errors="replace")
    uuid_match = re.search(rf"Core:\s+{re.escape(core['name'])}\s+UUID:\s+([0-9a-fA-F-]+)", run_log)
    check(uuid_match and uuid_match[1].replace("-", "").upper() == core["uuid"].upper(),
          "ILA UUID differs between bitstream run and LTX")

    return {
        "status": "QEP_ILA_ROUTED_REPORTS_PASS",
        "setup_hold_pulse_width_slack_ns": slacks,
        "route": count,
        "qep_sync_input_paths": matches,
        "debug_hub_cdc15_warning_count": len(warnings),
        "debug_hub_min_bus_skew_slack_ns": min(skew_slacks),
        "drc_warnings": drc_warnings,
        "resources": resources,
        "ila_uuid": core["uuid"],
        "offline_startup": "SEPARATE_CHECK",
        "board": "NOT_RUN",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("hardware", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.hardware), indent=2))
