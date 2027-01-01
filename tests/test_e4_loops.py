"""PR120. Host-only manual IRQ scheduling across both production CPU endpoints."""
import csv
import json
import re
import os
from pathlib import Path
import subprocess
from time import perf_counter
import unittest
from unittest.mock import patch
from uuid import uuid4

from test_e4_pair import E4, build_fixture
from test_motor_control_studio import ROOT, native_compiler
from scripts.motor_control_studio.parameters import ALIGNMENT_FIRMWARE
from scripts.motor_control_studio.telemetry import loop_match, LOOP_REAL


def sample_bound(p):
    # Enumerate the complete E4 response including every optional peak.
    # Count the widest scalar representation, independent of the fixture value.
    from copy import deepcopy
    msg = deepcopy(p)
    msg["ipc_request_id"] = 0
    msg["sample"]["gain_source"] = "nominal"
    msg["e4"]["speed_peaks"] = [dict(speed_um_s=0, state=0, step=0, sample=0, trip_enabled=0)]*21
    source = (ROOT/"firmware/r5/motor_control/ethernet/motor_control_ethernet.c").read_text()
    real = set(re.findall(r"REAL_FIELD\([^,]+, (\w+)\)", source))
    real.update(re.findall(r'number\(response, "(\w+)"', source))
    real.update(LOOP_REAL)
    real.add("v_trip")

    def expand(obj):
        # probe.windows carries six arrays of four 32-bit integers.
        for k, x in (obj.items() if isinstance(obj, dict) else enumerate(obj)):
            if isinstance(x, (dict, list)):
                expand(x)
            elif isinstance(x, bool):
                obj[k] = False
            elif not isinstance(x, str):
                assert not isinstance(x, float) or k in real, k
                obj[k] = 10**(23 if k in real else 19 if isinstance(k, str) and k.endswith("tick") else 10)
    expand(msg)
    return len(json.dumps(msg, separators=(",", ":")))+1


class LoopTest(unittest.TestCase):
    def test_active(self):
        self.run_active(pause=False)

    def test_unload(self):
        self.run_active(pause=True)

    def run_active(self, *, pause):
        run = Path(os.environ["E4_PACKAGE"])
        folder = ROOT / ".runtime/pr120" / uuid4().hex
        print("IRQ log", folder, flush=True)
        folder.mkdir(parents=True)
        subprocess.run(["git", "diff", "--exit-code", ALIGNMENT_FIRMWARE, "--", "firmware/a53_ro",
                        "firmware/r5", "generated/experiment/e4_10"], cwd=ROOT, check=True)
        with patch("test_motor_control_ethernet.fixture_commit", return_value=ALIGNMENT_FIRMWARE):
            c = build_fixture(native_compiler(), folder, 3, unified=True, mbdl4=True, e2=True, e4=True, run=run)
        d = E4(c)
        d.setup(run)
        d.cmd(19)
        d.cmd(14)
        c.fixture_advance(10, 0)
        d.cmd(6)
        for _ in range(50):
            d.request("drive-heartbeat")
            c.fixture_advance(840, 0)
        assert d.request("status")["e4"]["state"] == 8
        c.fixture_e2_stream(0)
        rows = []
        envelopes = []

        def cmd(a, rev=0, mode=0, args=(0,)*5, decision=0, error=None):
            reply = d.request("command", a, mode, rev, *args, error=error)
            if not error:
                assert reply["decision"] == decision, (a, reply)
            return reply

        def sample(label=None, frames=0):
            c.fixture_advance(frames, 0)
            p = d.request("sample")
            if label:
                envelopes.append(sample_bound(p))
            s = p["sample"]
            l = s["loops"]
            if label:
                row = dict(event=label, state=p["e4"]["state"], stage=s.get("stage_readback"),
                           frame=s["sample_id"], pl_tick=s["tick"], iq=s.get("iq_a"),
                           iq_ref=s.get("iq_ref_a"), matched=int(loop_match(s)), **l)
                rows.append(row)
                print(label, *[row[k] for k in ("state", "stage", "speed_version", "position_version",
                                                  "r", "p", "i", "f", "q", "iq", "matched")], flush=True)
            return l

        sample("ready")
        config = (.03, .15, .6, 1, .1)
        sp = cmd(34, args=config)
        pos = cmd(35, args=(4,0,0,0,0))
        cmd(34, args=config, decision=6)
        assert not sample()["speed_version"]
        for i in range(1, 101):
            l = sample(frames=1)
            if l["speed_version"] and l["position_version"]:
                break
        sample("loaded")
        assert l["speed_request"] == sp["firmware_request_id"]
        assert l["position_request"] == pos["firmware_request_id"]
        assert not l["speed_active"] and not l["position_active"]
        assert 0 <= l["position_tick"] - l["speed_tick"] <= 450000
        assert (l["position_tick"]-l["speed_tick"]) % 50000 == 0
        rev = cmd(0, mode=2)["accepted_revision"]
        cmd(2, rev, 2)
        cmd(14, rev, 2)
        c.fixture_advance(10, 0)
        cmd(3, rev, 2)
        sample("enabled", 200)
        def target(v):
            cmd(1, rev, 2, (0,v,0,0,0))
        target(5)
        l = sample("assist", 351)
        assert rows[-1]["matched"]
        assert l["f"] == .1 and l["speed_active"]
        ver = l["revision"]
        for bad in ((0,.1,.4,0,0), (.03,-1,.4,0,0), (.03,.1,.09,0,0), (.03,.1,.7,0,0),
                    (.03,.1,.4,2,.1), (.03,.1,.4,1,.11), (1e305,.05,.4,0,0)):
            cmd(34, args=bad, error="OUT_OF_RANGE")
        cmd(34, args=("nan",.1,.4,0,0), error="BAD_REQUEST")
        cmd(35, args=(6.01,0,0,0,0), error="OUT_OF_RANGE")
        cmd(34, rev, 2, args=config, error="OUT_OF_RANGE")
        assert sample("reject") == l
        cmd(34, args=(.03,.15,.6,1,.05))
        assert sample("amplitude", 10)["f"] == .05
        cmd(34, args=(.03,.15,.6,0,.05))
        assert sample("off", 10)["f"] == 0
        cmd(34, args=config)
        l = sample("no retrigger", 300)
        assert l["f"] == 0 and l["revision"] == ver
        d.request("drive-heartbeat")
        # Measure the running host IRQ + simulated ADC/FOC, never infer ARM WCET.
        t = perf_counter()
        c.fixture_advance(1800, 0)
        print("host aggregate us/frame, enabled", (perf_counter()-t)*1e6/1800)
        sample("integrated")
        cmd(34, args=(.03,.15,.1,0,0))
        assert sample("lower", 10)["i"] == .1
        cmd(34, args=(.03,.15,.6,0,0))
        assert sample("raise", 10)["i"] <= .100751
        target(0)
        l = sample("ordinary zero", 600)
        assert l["r"] == 0 and l["i"] > 0
        if pause:
            check_unload(c, d, cmd, folder)
            return
        target(-5)
        start = l["tick"]
        for _ in range(240):
            l = sample(frames=10)
            if l["q"] <= 0:
                break
        assert l["q"] <= 0
        sample("reverse cross")
        print("q crossing ms", (l["tick"]-start)/50000)
        d.request("drive-heartbeat")
        sample("reverse", 500)
        cmd(33)
        sample("HALT", 1500)
        cmd(17)
        l = sample("PAUSE", 1500)
        assert not l["speed_active"] and not l["q"] and not l["i"]
        cmd(4)
        sample("STOP", 100)
        assert rows[-1]["state"] == 0 and rows[-1]["iq"] is None
        with (folder/"irq.csv").open("w", newline="") as f:
            writer = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        print("max packet", d.max_reply, "21 peaks + full numeric widths", max(envelopes))
        assert max(envelopes) < 12288
        assert d.max_reply < 12288
        t = perf_counter()
        c.fixture_advance(100000, 0)
        print("host fixture us/frame, STOP", (perf_counter()-t)*10)


def check_unload(c, d, cmd, folder):
    """Read each P0, including the zero-current handoff before PWM is disabled."""
    from scripts.motor_control_studio.telemetry import TrendCsv, export_trend
    from scripts.motor_control_studio.trend_reader import PageStart, read_page

    trace, exported = folder/"trend.csv", folder/"export.csv"
    writer = TrendCsv(trace, e4=True)
    rows = []
    for n in range(2000):
        if n == 1:
            cmd(17)
        if n:
            c.fixture_advance(1, 0)
        p = d.request("sample")
        s = dict(p["sample"], e4=p["e4"], r5_frame=p["r5_frame"])
        l = s["loops"]
        l["dq_match"] = int(loop_match(s))
        writer.append(s)
        rows.append(dict(frame=n, state=p["e4"]["state"], step=p["e4"]["step"],
                         **{k:s.get(k) for k in ("tick", "sample_id", "mode", "stage_readback",
                                                 "command_revision", "adopted_mode", "adopted_revision",
                                                 "p0_version", "foc_reference_version", "iq_ref_a", "iq_a")},
                         loop_tick=l["tick"], loop_rev=l["revision"], source=l["source"],
                         q=l["q"], dq_match=l["dq_match"]))
        if p["e4"]["state"] == 8:
            break
    writer.close()
    with (folder/"pause.csv").open("w", newline="") as f:
        out = csv.DictWriter(f, rows[0], lineterminator="\n")
        out.writeheader()
        out.writerows(rows)
    assert rows[-1]["state"] == 8
    for row in rows[:4]:
        print("REVIEW", row)
    assert abs(rows[0]["q"]-.1192) < 1e-9 and rows[0]["dq_match"]
    assert rows[3]["adopted_revision"] == 0 and rows[3]["iq_ref_a"] == 0 and rows[3]["q"] > .1
    assert not any(r["dq_match"] for r in rows if not r["adopted_revision"])
    export_trend(trace, exported, False)
    page, more = read_page(trace, PageStart(), limit=len(rows)+1)
    decoded = [x for _, x in page if x]
    with exported.open(encoding="utf-8-sig") as f:
        for sample, record, row in zip(decoded, csv.DictReader(f), rows, strict=True):
            assert sample["tick"] == row["tick"]
            assert sample["loops"]["dq_match"] == int(record["loop_dq_match"]) == row["dq_match"]
            for key in ("iq_ref_a", "iq_a"):
                if row[key] is not None:
                    assert sample.get(key) == float(record[key+" [A]"]) == row[key]
    print("PASS PAUSE and CSV", len(rows))
