"""Directed checks of continuous E4 recording and historical readback, no device."""
import csv
import json
import os
from pathlib import Path
from statistics import mean
import unittest
import uuid

from scripts.motor_control_studio.diagnostic_values import alignment_text
from scripts.motor_control_studio.e42_recording import Evidence
from scripts.motor_control_studio.experiments import marker_location
from scripts.motor_control_studio.record_view import overview
from scripts.motor_control_studio.telemetry import ADC_FLAT_COLUMNS, TREND_FLAGS, TrendCsv, export_trend, load_record
from scripts.motor_control_studio.trend_reader import locate_tick


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


class Round(unittest.TestCase):
    def setUp(self):
        self.out = Path(".runtime/e4/history") / uuid.uuid4().hex
        self.out.mkdir(parents=True)

    def test_alignment_latch(self):
        e = dict(angle_switched=1, align_frames=42000, hold_position_mm=-6.234, drop_position_mm=-6.134,
                 hold_count=2**32-6235, drop_count=2**32-6135)
        entry = dict(name="回移", time="", source="", e42=dict(motion=e))
        for text in (alignment_text(e, {}), overview(entry)):
            for value in ("x_align -6.2340 mm", "+74.808°", "x_rel -6.1340 mm", "回移 +0.100 mm"):
                self.assertIn(value, text)
        del e["hold_position_mm"]
        unrelated = dict(position_mm=30, qep_count=-6235, position_valid=True, e4=e)
        self.assertIn("x_align 未知", overview(entry, [(0, unrelated)]))
        self.assertIn("x_align 未知", alignment_text(e, unrelated))

    def test_exit_then_stop(self):
        from scripts.motor_control_client import Action, Mode
        from scripts.motor_control_studio.archive import write_manifest
        from test_e42_stop import ACK, BOOTS, REQUEST, SAMPLE, STATUS, STOP

        for action, last in ((Action.STOP, 21000000), (Action.STOP, 0),
                             (Action.END, 21000000), (Action.END, 2**32 - 2000)):
            with self.subTest(action=action.name, last=last):
                ev = Evidence(BOOTS)
                # Alignment exits on frame 96. Only END starts a new exit on frame 100.
                current = (last + 2000) % 2**32 if action == Action.END else last
                terminal = dict(STOP, exit_sample=current, relay_off_sample=current + 500)

                def sample(frame, state, mode=Mode.IDLE):
                    e = terminal if state == 0 else dict(STOP, state=state, exit_sample=0 if state == 7 else last)
                    ev.observe("sample", dict(SAMPLE, id=frame-69, r5_frame=frame, tick=frame*5000, e4=e,
                                              sample_id=(last + (frame-96)*500) % 2**32, groups=1,
                                              adopted_mode=mode, adopted_revision=frame if mode else 0,
                                              adopted_tick=frame*5000))

                sample(95, 7, Mode.ALIGNMENT)
                sample(97, 8)
                sample(99, 9, Mode.CURRENT)
                ev.observe("traffic", dict(REQUEST, action=action))
                ack = dict(ACK, e4=dict(STOP, state=10 if action == Action.END else 0, exit_sample=current))
                ev.observe("reply", (action, ack, Mode.IDLE, 0, {}))
                ev.observe("status", dict(STATUS, e4=terminal))
                sample(102, 0)
                sample(103, 0)
                ev.finish()
                write_manifest(self.out, dict(e42=ev.report))
                saved = json.loads((self.out / "experiment.json").read_bytes())["e42"]
                markers = saved["markers"]
                expected = [("对齐启动已采用 #95", (last-500) % 2**32), ("退出模式", last),
                            ("READY", None), ("电流启动已采用 #99", (last+1500) % 2**32)]
                if action == Action.END:
                    expected.append(("退出模式", current))
                self.assertEqual([(m["label"], m["sample_id"]) for m in markers], expected + [("已停止", None)])
                check, = saved["stop_checks"]
                self.assertEqual(check["operation"], action.name)
                self.assertEqual(check["request"]["id"], check["receipt"]["id"])
                self.assertEqual(check["result"], "passed")

    def test_event_frames(self):
        identity = dict(boot=2, net_boot=3)
        evidence = Evidence(identity)

        def step(tick, sid, state, **kw):
            e = dict(state=state, exit_sample=kw.pop("exit_sample", 0), first_sample=kw.pop("first_sample", None))
            row = dict(identity, tick=tick, sample_id=sid % 2**32, groups=1, e4=e)
            evidence.mark_motion(dict(row, **kw))
            if evidence.report["markers"]:
                return evidence.report["markers"][-1]

        step(5000, -1500, 8)
        start = step(45000, 2500, 9, adopted_mode=3, adopted_revision=1, adopted_tick=20000)
        self.assertEqual((start["tick"], start["sample_id"]), (20000, 0))
        self.assertEqual((start["observed"], start["observed_sample_id"]), (45000, 2500))
        change = step(70000, 5000, 9, adopted_mode=3, adopted_revision=2, adopted_tick=50000)
        self.assertEqual(change["sample_id"], 3000)
        stop = step(90000, 7000, 10, exit_sample=5500)
        self.assertEqual((stop["tick"], stop["sample_id"]), (75000, 5500))
        fault = step(105000, 8500, 11, exit_sample=5500, first_sample=8000)
        self.assertEqual((fault["tick"], fault["sample_id"]), (100000, 8000))
        for phase, field in ((10, "exit_sample"), (8, "exit_sample"), (11, "first_sample")):
            evidence = Evidence(identity)
            step(5000, -500, 9)
            step(20000, 1000, phase, **{field: 0})
            marker = evidence.report["markers"][0]
            self.assertEqual((marker["tick"], marker["sample_id"]), (10000, 0))
        for extra in (dict(boot=1), dict(net_boot=4), dict(sample_id=1), dict(adopted_tick=9999),
                      dict(adopted_tick=0), dict(tick=50000005)):
            evidence = Evidence(identity)
            step(5000, -500, 8)
            row = dict(identity, tick=20000, sample_id=1000, groups=1, e4=dict(state=9),
                       adopted_tick=10000, adopted_revision=1, adopted_mode=3)
            evidence.mark_motion(dict(row, **extra))
            self.assertIsNone(evidence.report["markers"][-1]["sample_id"])
        old = dict(tick=20000, sample_id=2500, observed=45000, exact=True)
        self.assertIn("未知", marker_location(old, {})[1])
        self.assertNotIn("#2500", marker_location(old, {})[1])
        self.assertIn("#0", marker_location(old, {20000: 0})[1])
        self.assertIn("PC 观测", marker_location(dict(old, exact=False, tick=45000), {})[1])
        self.assertEqual(marker_location(start, {}), (20000, "PL 20000 · 采样 #0"))
        evidence = Evidence(identity)
        step(5000, -500, 9)
        unknown = step(20000, 1001, 11, first_sample=0)
        self.assertIsNone(unknown["tick"])
        self.assertIn("事件采样 #0 · PC 观测 20000 · 采样 #1001", marker_location(unknown, {})[1])

    @unittest.skipUnless(os.getenv("E4_ARRIVALS"), "Requires test_e4_mode_pair --motion-only arrivals.json")
    def test_controller_endpoints(self):
        cases = json.loads(Path(os.environ["E4_ARRIVALS"]).read_bytes())
        self.assertEqual(len(cases), 12)
        for key, packets in cases.items():
            with self.subTest(key=key):
                ev = Evidence(packets[0])
                path = self.out / (key + ".csv")
                trend = TrendCsv(path, e4=True)
                try:
                    for packet in packets:
                        row = dict(packet["sample"], **{k: packet[k] for k in
                                   ("id", "boot", "net_boot", "e4", "r5_frame")})
                        ev.sample(row)
                        trend.append(row)
                finally:
                    trend.close()
                saved = path.with_suffix(".json")
                saved.write_text(json.dumps(ev.report))
                events = [m for m in json.loads(saved.read_bytes())["markers"] if "leg" in m]
                legs = [2, 3, 2, 3]
                if key == "first-a":
                    legs.insert(0, 1)
                elif key.startswith("cancel"):
                    legs = legs[:int(key.split("-")[2])-1]
                self.assertEqual([m["leg"] for m in events], legs)
                self.assertEqual(len(set(m["revision"] for m in events)), len(events))
                self.assertEqual(events[-1]["cycles"], legs.count(3))
                self.assertEqual(events[-1]["cycles"], packets[-1]["sample"]["ptp_cycles"])
                for event in events:
                    tick, label = marker_location(event, {})
                    self.assertIsNotNone(event["tick"])
                    self.assertIn(f"#{event['sample_id']}", label)
                    _, rows, _ = locate_tick(path, tick)
                    r = next(r for _, r in rows if r and r["tick"] == event["observed"])
                    p = r["e4"]["ptp"]
                    self.assertEqual((event["sample_id"], event["revision"]), (p["arrival_sample"], p["arrival_revision"]))
                    if key.startswith("dwell") and event is not events[-1]:
                        polled = next(q["sample"] for q in packets if q["sample"]["tick"] == r["tick"])
                        self.assertFalse(polled["host_ready"])
                        self.assertLess(tick, r["adopted_tick"])
                print(key, [m["label"] for m in events], events[-1]["cycles"])

    def test_wrap_and_missing_lanes(self):
        path = self.out / "trend.csv"
        stream = TrendCsv(path, e4=True)
        try:
            for n in range(410):
                stream.append(dict(tick=5000 * (n + 1), sample_id=(500 * (n - 400)) % 2**32,
                                   r5_frame=n, groups=0, adc_schema=2, raw_valid=n != 400,
                                   adc_lanes=[dict(raw=-1024)], e4=dict(state=8, v_limit=25.5, ptp={"cycles": n}),
                                   **dict.fromkeys(TREND_FLAGS, False)))
        finally:
            stream.close()
        self.assertEqual(len(locate_tick(path, 400 * 5000 + 1)[0]), 1)
        pages, samples, _ = locate_tick(path, 401 * 5000)
        self.assertEqual(len(pages), 2)
        t, sample = samples[0]
        self.assertAlmostEqual(t, .04)
        self.assertEqual(sample["sample_id"], 0)
        self.assertEqual(sample["e4"]["ptp"]["cycles"], 400)
        self.assertEqual(sample["e4"]["v_limit"], 25.5)
        slim, expanded = self.out / "slim.csv", self.out / "expanded.csv"
        export_trend(path, slim, False)
        export_trend(slim, expanded, True)
        data = rows(expanded)
        self.assertFalse(any(data[400][k] for k in ADC_FLAT_COLUMNS))
        self.assertEqual([data[401][k] for k in ADC_FLAT_COLUMNS], ["-1024"] + [""]*4 + ["-0.15625"] + [""]*4)

    @unittest.skipUnless(os.getenv("E4_HISTORY"), "Local 003 and 004 archives required")
    def test_app16_history(self):
        root = Path(os.environ["E4_HISTORY"])
        pc, = root.glob("20261229_*E4-4B*_003")
        trace, = root.glob("20261229_*E4-4B*_004")
        manifest = json.loads((pc / "experiment.json").read_bytes())
        sample = manifest["e42"]["fault_sample"]
        info, window = load_record(trace / "trace.ndjson")
        for key in ("boot", "net_boot"):
            self.assertEqual(info[key], manifest["device"][key])
            self.assertEqual(info[key], sample[key])
        self.assertEqual((info["capture_id"], len(window)), (1, 256))
        self.assertEqual(window[0]["tick"], info["trigger_tick"])
        self.assertEqual(window[-1]["tick"] - window[0]["tick"], 1275000)
        tick = sample["sample"]["tick"]
        self.assertEqual(tick - window[0]["tick"], 260005000)
        path = pc / "trend.csv"
        pages, samples, _ = locate_tick(path, tick)
        self.assertGreater(len(pages), 1)
        text = overview(manifest, samples)
        for item in ("初始对齐已完成，退出时卸流等待超时", "等待 10001 拍", "连续达标 41 拍", "上次中断 未知",
                     "故障拍速度 无效", "±30 mm/s", "QEP -6235", "回移 +0.000 mm", "+74.808°"):
            self.assertIn(item, text)
        sample["boot"] += 1
        self.assertIn("x_align 未知", overview(manifest, samples))
        sample["boot"] -= 1
        original = rows(path)
        hold = [r for r in original if r["e4_state"] == "7" and 10000 <= int(r["e4_align_frames"]) < 40000]
        self.assertEqual(len(hold), 27)
        for key, expected in (("id_a [A]", .5042), ("iq_a [A]", .0005)):
            self.assertAlmostEqual(mean(float(r[key]) for r in hold), expected, places=4)
        self.assertFalse(any(int(r["idc_a_valid"]) for r in original))
        slim, expanded = self.out / "slim.csv", self.out / "expanded.csv"
        export_trend(path, slim, False)
        export_trend(slim, expanded, True)
        reread = rows(expanded)
        self.assertEqual(len(reread), 5343)
        for key in ADC_FLAT_COLUMNS:
            self.assertEqual([r[key] for r in original], [r[key] for r in reread])
        print(text, "5343 × 10 ADC fields verified", sep="\n")
