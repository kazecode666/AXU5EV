"""PR120 review. Isolated host IRQ and QSettings, no physical endpoint."""
import csv
import ctypes
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

from test_e4_pair import E4
from test_motor_control_studio import Action, QApplication, QSettings, ROOT, style, native_compiler, Loopback, build_fixture
from scripts.motor_control_client import Mode
from scripts.motor_control_studio.loop_tuning import LoopTuning
from scripts.motor_control_studio.e42_recording import Evidence
from scripts.motor_control_studio.experiments import marker_location
from scripts.motor_control_studio.charts import event_marker
from scripts.motor_control_studio.telemetry import TrendCsv, export_trend
from scripts.motor_control_studio.trend_reader import PageStart, read_page

RUN = Path(os.environ.get("E4_PACKAGE", "D:/Project/AXU5EV/.runtime/e4/d6/package25b"))
D = (.03, .15, .6, 1, .1)
A = (.03, .10, .4, 0, 0)
DEFAULT = (.03, .05, .2, 0, 0)
KEYS = "kp_asr ki_asr iq_int_limit assist amplitude".split()


def pair(root):
    return build_fixture(native_compiler(), root, 3, unified=True, mbdl4=True, e2=True, e4=True, run=RUN)


class Review(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        style(cls.app)
        cls.root = ROOT/".runtime/pr120r1"/uuid4().hex
        cls.root.mkdir(parents=True)
        cls.lib = pair(cls.root)
        print("REVIEW", cls.root, flush=True)

    def fresh(self):
        path = self.root/(uuid4().hex+".dll")
        shutil.copyfile(self.lib._name, path)
        return ctypes.CDLL(str(path))

    def test_interrupt(self):
        events = []
        for why in ("STOP", "link"):
            c = self.fresh()
            d = E4(c)
            d.handshake()
            c.fixture_e2_stream(0)
            def command(action, *values):
                return d.request("command", action, 0, 0, *values, *([0]*(5-len(values))))

            def check(phase, frames=0):
                c.fixture_advance(frames, 0)
                sample = d.request("sample")["sample"]
                l = sample["loops"]
                row = dict(reason=why, phase=phase, now=sample["tick"], **l)
                events.append(row)
                print(why, phase, *[row[k] for k in ("now","speed_tick","position_tick","speed_version",
                                                     "position_version","initial","pending","kp_asr","kp_pos")],
                      sample.get("qep_feedback_qualified"),sample.get("speed_valid"),sample.get("stage_readback"))
                return l
            def feedback():
                d.request("qep-feedback", "enable")
                return check("feedback", 250)
            def interrupt():
                if why == "link":
                    c.fixture_e2_disconnect()
                    c.EthSessionReset()
                    d.handshake()
                else:
                    assert not command(4)["decision"]
                return check("cancel", 20)
            assert command(34, *D)["decision"] == 4
            initial = feedback()
            assert initial["initial"] == 3
            assert not command(34, *D)["decision"] and not command(35, 4)["decision"]
            assert check("pending")["pending"] == 3
            assert not interrupt()["pending"]
            l = feedback()
            assert l["speed_version"] == l["position_version"] == 0
            assert [l[k] for k in KEYS] == list(DEFAULT) and l["kp_pos"] == 5
            assert not command(34, *D)["decision"] and not command(35, 4)["decision"]
            l = check("applied", 200)
            assert l["speed_version"] == l["position_version"] == 1
            assert [l[k] for k in KEYS] == list(D) and l["kp_pos"] == 4
            assert not command(34, *A)["decision"] and not command(35, 6)["decision"]
            assert not interrupt()["pending"]
            l = feedback()
            assert [l[k] for k in KEYS] == list(D) and l["kp_pos"] == 4
            assert not command(35, 5)["decision"]
            assert not command(34, *DEFAULT)["decision"]
            l = check("defaults", 200)
            assert l["speed_version"] == l["position_version"] == 2 and l["kp_pos"] == 5
            # Submit immediately after a position tick, then interrupt between
            # the next 1 ms speed tick and the next 10 ms position tick.
            assert not command(35, 4)["decision"]
            for _ in range(100):
                c.fixture_advance(1, 0)
                if not d.request("sample")["sample"]["loops"]["pending"]:
                    break
            assert not command(34, *D)["decision"] and not command(35, 6)["decision"]
            l = check("only speed applied", 10)
            assert l["pending"] == 2 and l["kp_pos"] == 4 and l["speed_version"] == 3
            assert not interrupt()["pending"]
            l = feedback()
            assert [l[k] for k in KEYS] == list(D) and l["kp_pos"] == 4
            assert l["speed_version"] == l["position_version"] == 3 and not l["initial"]
        with (self.root/"interrupt.csv").open("w", newline="") as f:
            writer = csv.DictWriter(f, events[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(events)

    def test_stop_readback(self):
        # Control IRQs and the first delivery to Qt independently. All packets,
        # including STOP receipts, come from the host builds of both cores.
        from unittest.mock import patch
        from test_motor_control_studio import Studio, until

        rows = []
        for phase, frames in (("before", 0), ("adopted", 200), ("observed", 200), ("mixed", 10)):
            settings = QSettings(str(self.root/f"stop_{phase}.ini"), QSettings.Format.IniFormat)
            settings.setValue("experimentRoot", str(self.root))
            with patch("scripts.motor_control_studio.window.QSettings", return_value=settings):
                w = Studio("127.0.0.1", 1234, demo_port=1234)
            boxes = list(w.loop_boxes.values())
            speed, position = boxes
            actions = []

            def connect():
                nonlocal c, d
                c = self.fresh()
                d = E4(c)
                w.identity = d.handshake()
                c.fixture_e2_stream(0)
                w.worker = Mock()
                w.control = {}
                for box in boxes:
                    box.bind()
                d.request("qep-feedback", "enable")
                observe(250)

            def send(kind, action, mode, revision, args):
                values = args.get("tuning", [])
                actions.append(int(action))
                reply = d.request(kind, int(action), int(mode), revision, *values, *([0]*(5-len(values))))
                assert not reply["decision"]
                w.on_event("reply", (action, reply, mode, revision, args))

            def observe(n):
                c.fixture_advance(n, 0)
                p = d.request("sample")
                w.latest = dict(p["sample"], **{k:p[k] for k in ("boot", "net_boot", "e4")})
                for box in boxes:
                    box.observe(w.latest)
                return w.latest["loops"]

            def stored():
                return [json.loads(settings.value(box.key)) for box in boxes]

            c = d = None
            w.send = send
            try:
                connect()
                for box, values in zip(boxes, (D, [4])):
                    box.populate(values)
                    box.apply.click()
                # Submit both defaults just after a position tick so only speed
                # reaches its next sampling instant in the mixed case.
                for _ in range(100):
                    if not observe(1)["pending"]:
                        break
                original = [list(D), [4]]
                assert stored() == original
                for box in boxes:
                    box.restore.click()
                receipts = [box.pending for box in boxes]
                assert all(receipts)
                if phase == "observed":
                    observe(frames)
                else:
                    c.fixture_advance(frames, 0)
                send("command", Action.STOP, Mode.IDLE, 0, {})
                assert all(box.pending is None for box in boxes)
                assert all(box.apply.isEnabled() and box.restore.isEnabled() for box in boxes)
                after_stop = stored()
                loops = observe(20)
                assert all(box.recheck is None for box in boxes)
                assert not loops["pending"] and actions == [34, 35, 34, 35, 4]
                saved = stored()
                pairs = [(loops[g+"_request"], loops[g+"_version"]) for g in ("speed", "position")]
                actions.clear()
                for box in boxes:
                    box.interrupt()
                connect()
                cold = observe(200)
                observed = [[cold[k] for k in KEYS], [cold["kp_pos"]]]
                rows.append(dict(phase=phase, accepted=receipts, readback=pairs, at_stop=after_stop,
                                 saved=saved, cold_actions=actions.copy(), cold_values=observed))
                print("STOP", json.dumps(rows[-1]), flush=True)
            finally:
                w.worker = None
                w.close()
                until(lambda: not w.library.jobs.pending)
        (self.root/"stop_readback.json").write_text(json.dumps(rows, indent=2))
        for row in rows:
            phase = row["phase"]
            expected = [list(D if phase == "before" else DEFAULT), [4 if phase in ("before", "mixed") else 5]]
            assert row["at_stop"] == (expected if phase == "observed" else original)
            assert row["saved"] == row["cold_values"] == expected, row
            assert row["cold_actions"] == {"before":[34, 35], "mixed":[35]}.get(phase, [])
            assert [a == b for a,b in zip(row["accepted"], row["readback"])] == [
                phase != "before", phase not in ("before", "mixed")]

    def test_restore_policy(self):
        # Exercise the Qt consumer with the real version and idle sample,
        # substituting only the send queue and the indicated negative cases.
        c = self.fresh()
        d = E4(c)
        identity = d.handshake()
        c.fixture_e2_stream(0)
        d.request("qep-feedback", "enable")
        c.fixture_advance(250, 0)
        p = d.request("sample")
        boot = dict(p["sample"], **{k: p[k] for k in ("boot", "net_boot", "e4")})
        w = SimpleNamespace(identity=identity, latest=boot, worker=True, disconnecting=False, control={},
                            library=SimpleNamespace(root=self.root), host=Mock(), port=Mock(), mode=Mock(),
                            settings=QSettings(str(self.root/"policy.ini"), QSettings.Format.IniFormat), send=Mock())
        w.host.text.return_value = "localhost"
        w.port.value.return_value = 1234
        w.mode.currentData.return_value = Mode.SPEED

        def bind():
            box = LoopTuning(w, Action.SPEED_CONFIG)
            box.bind()
            return box

        key = bind().key
        assert key
        w.settings.setValue(key, json.dumps(D))
        for identity_change in (dict(e4_schema=8), dict(params="bad"), dict(read_only=True)):
            w.identity = dict(identity, **identity_change)
            assert bind().key is None
        w.identity = identity
        w.port.value.return_value += 1
        bind().observe(boot)
        w.port.value.return_value -= 1
        for changed in (dict(initial=0), dict(pending=1), dict(speed_request=5, speed_version=1)):
            box = bind()
            box.observe(dict(boot, loops=dict(boot["loops"], **changed)))
            w.send.assert_not_called()
            if "speed_version" in changed:
                assert box.actual["kp_asr"].text() == "0.03" and box.actual["ki_asr"].text() == "0.05"
                assert json.loads(w.settings.value(key)) == list(D)
        for row in (dict(boot, mode=2), dict(boot, stage_readback=7), dict(boot, net_boot=0)):
            bind().observe(row)
            w.send.assert_not_called()
        # No retry within this connection. A negative receipt, an accepted
        # but cancelled write and an unrelated draft must not replace D.
        for rejected in (True, False):
            box = bind()
            box.observe(boot)
            w.send.assert_called_once_with("command", Action.SPEED_CONFIG, Mode.IDLE, 0, {"tuning":list(D)})
            box.reply(dict(decision=int(rejected), firmware_request_id=7, accepted_revision=1), "拒绝")
            box.observe(boot)
            assert box.pending is None and ("拒绝" if rejected else "未确认") in box.note
            assert json.loads(w.settings.value(key)) == list(D) and w.send.call_count == 1
            w.send.reset_mock()
        # Submission belongs to A even when its receipt arrives after switching.
        # A disconnected submission is confirmed only by the corresponding readback.
        for case in ("switch", "receipt", "wrong_request", "wrong_values", "wrong_version", "other_root"):
            w.library.root = self.root
            w.settings.setValue(key, json.dumps(D))
            box = bind()
            box.observe(dict(boot, loops=dict(boot["loops"], speed_request=6, speed_version=2)))
            box.inputs["kp_asr"].lineEdit().setText("0.035")
            box.submit()
            if case in ("switch", "receipt", "wrong_request"):
                box.reply(dict(decision=0, firmware_request_id=7, accepted_revision=3), "")
            if case != "switch":
                box.interrupt()
                box.bind()
            if case in ("switch", "other_root"):
                w.library.root = self.root/"elsewhere"
                box.update_key()
            group = dict(boot["loops"], speed_request=8 if case == "wrong_request" else 7,
                         speed_version=4 if case == "wrong_version" else 3, kp_asr=.035)
            if case == "wrong_values":
                group["ki_asr"] = .2
            box.observe(dict(boot, loops=group))
            assert box.actual["kp_asr"].text() == "0.035"
            expected = [.035, *DEFAULT[1:]] if case in ("switch", "receipt") else list(D)
            assert json.loads(w.settings.value(key)) == expected, case
            assert box.key == key or not w.settings.contains(box.key)
            assert w.send.call_count == 1 and box.pending is None
            w.send.reset_mock()
            print("PASS submission ownership", case)
        # STOP may certify an accepted write only for its own group and session.
        for case in ("queued", "request", "version", "directory", "boot"):
            w.identity, w.library.root = identity, self.root
            box = bind()
            box.observe(dict(boot, loops=dict(boot["loops"], speed_request=6, speed_version=2)))
            box.restore.click()
            if case != "queued":
                box.reply(dict(decision=0, firmware_request_id=7, accepted_revision=3), "")
            box.cancel()
            assert box.pending is None and bool(box.recheck) == (case != "queued")
            if case == "directory":
                w.library.root = self.root/"elsewhere"
                box.update_key()
            if case == "boot":
                w.identity = dict(identity, boot=identity["boot"]+1)
            group = dict(boot["loops"], speed_request=8 if case == "request" else 7,
                         speed_version=4 if case == "version" else 3)
            box.observe(dict(boot, boot=w.identity["boot"], loops=group))
            assert box.recheck is None and json.loads(w.settings.value(key)) == list(D)
            assert box.key == key or not w.settings.contains(box.key)
            assert w.send.call_count == 1
            w.send.reset_mock()
            print("PASS STOP ignored", case)
        print("PASS restore scope, active, pending, rejection and cancellation")

    def test_feedback_slot(self):
        results = []
        for automatic in (True, False):
            c = self.fresh()
            d = E4(c)
            identity = d.handshake()
            c.fixture_e2_stream(0)
            d.request("qep-feedback", "enable")

            def sample(frames):
                c.fixture_advance(frames, 0)
                p = d.request("sample")
                return dict(p["sample"], **{k:p[k] for k in ("boot", "net_boot", "e4")})

            previous, aligned = sample(250), sample(1)
            offset = dict(previous, loops=aligned["loops"].copy())
            assert (offset["tick"], offset["sample_id"], offset["loops"]["tick"],
                    offset["loops"]["sample"]) == (1410000, 141000, 1415000, 141500)
            actions = []
            def send(kind, action, mode, revision, args):
                values = args["tuning"]
                receipt = d.request(kind, int(action), int(mode), revision, *values, *([0]*(5-len(values))))
                assert not receipt["decision"]
                actions.append(int(action))
                boxes[action].reply(receipt, "受理")

            w = SimpleNamespace(identity=identity, latest=previous, worker=True, disconnecting=False, control={},
                                library=SimpleNamespace(root=self.root), host=Mock(), port=Mock(), mode=Mock(),
                                settings=QSettings(str(self.root/f"slot{automatic}.ini"), QSettings.Format.IniFormat),
                                send=send)
            w.host.text.return_value = "localhost"
            w.port.value.return_value = 1234
            w.mode.currentData.return_value = Mode.SPEED
            boxes = {a:LoopTuning(w, a) for a in (Action.SPEED_CONFIG, Action.POSITION_CONFIG)}
            for box, values in zip(boxes.values(), (D, (4,))):
                box.bind()
                if automatic:
                    w.settings.setValue(box.key, json.dumps(values))
                else:
                    box.populate(values)
                    box.dirty.update(box.inputs)

            def check(name, row, expected, click=False):
                w.latest = row
                for box in boxes.values():
                    box.observe(row)
                    if click and not automatic:
                        box.apply.click()
                results.append(dict(automatic=automatic, case=name, tick=row["tick"], sample=row["sample_id"],
                                    loop_tick=row["loops"]["tick"], loop_sample=row["loops"]["sample"],
                                    ready=[box.ready for box in boxes.values()], actions=actions.copy()))
                assert all(box.ready == expected for box in boxes.values()), results[-1]

            for label, changes in (("QEP off", dict(qep_feedback_qualified=False)),
                                   ("speed invalid", dict(speed_valid=False)), ("wrong boot", dict(boot=0)),
                                   ("two slots behind", dict(tick=1405000, sample_id=140500)),
                                   ("wrong id", dict(sample_id=141001)),
                                   ("old loop", dict(tick=1470000, sample_id=147000)),
                                   ("aligned bad id", dict(tick=1415000, sample_id=141499))):
                check(label, dict(offset, **changes), False, True)
                assert not actions
            check("diagnostic one slot behind", offset, True, True)
            assert actions == [34, 35]
            check("aligned, pending", sample(0), True)
            adopted = sample(200)
            check("adopted", adopted, True)
            l = adopted["loops"]
            assert actions == [34, 35] and [l[k] for k in KEYS] == list(D) and l["kp_pos"] == 4
            for box in boxes.values():
                assert box.pending is None and "已采用" in box.note
                assert l[box.group+"_version"] == 1 and l[box.group+"_auto"] == int(automatic)
            results[-1].update({k:l[k] for k in KEYS+["kp_pos","speed_tick","position_tick",
                                                     "speed_request","position_request"]})
            check("normal ten slots", dict(adopted, tick=l["tick"]+50000, sample_id=l["sample"]+5000), True)
            check("expired", dict(adopted, tick=l["tick"]+55000, sample_id=l["sample"]+5500), False, True)
            assert actions == [34, 35]
        (self.root/"slots.json").write_text(json.dumps(results, indent=2))

    def test_recording_start(self):
        self.cold_sessions(("record",))

    def test_directories(self):
        self.cold_sessions(("switch", "coldA", "coldB"))

    def test_restore(self):
        self.cold_sessions(("seed", "restore", "six", "position", "defaults"))

    def cold_sessions(self, cases):
        # Keep the same TCP listener and QSettings path. Each cold boot loads a
        # pristine DLL (all C statics reset) and starts an independent Qt process.
        with Loopback(self.fresh()) as board:
            for case in cases:
                if case != cases[0]:
                    fresh = Loopback(self.fresh())
                    fresh.listener.close()
                    with board.lock:
                        board.c = fresh.c
                board.c.fixture_e2_stream(1)
                board.reply_hook = lambda packet: board.c.fixture_advance(100, 0)
                subprocess.run([sys.executable, str(ROOT/"tests/e4_restore_client.py"),
                                str(self.root), str(board.port), case], check=True, timeout=50)
            if "restore" not in cases:
                return
            with (self.root/"restore.csv").open(encoding="utf-8-sig") as f:
                rows = list(csv.DictReader(f))
            for group, label in (("speed", "速度环"), ("position", "位置环")):
                event, = [r for r in rows if label + " #1（本机自动恢复）" in r["e4_events"]]
                assert event["loop_" + group + "_auto"] == "1"
            print("PASS cold boot recovery and grouped defaults")

    def test_events(self):
        results = []
        for reason in ("record", "STOP", "link", "fault", "ramp"):
            c = self.fresh()
            d = E4(c)
            d.setup(RUN)
            d.cmd(19)
            d.cmd(14)
            c.fixture_advance(10, 0)
            d.cmd(6)
            for _ in range(50):
                d.request("drive-heartbeat")
                c.fixture_advance(840, 0)
            assert d.request("status")["e4"]["state"] == 8
            c.fixture_e2_stream(0)

            def cmd(action, rev=0, mode=0, args=(0,)*5):
                reply = d.request("command", action, mode, rev, *args)
                assert reply["decision"] == 0, reply
                return reply["accepted_revision"]

            def read(frames=0):
                c.fixture_advance(frames, 0)
                pkt = d.request("sample")
                return dict(pkt["sample"], **{k: pkt[k] for k in ("boot", "net_boot", "r5_frame", "e4")})

            def begin(first):
                ev = Evidence(first)
                ev.begin_loops(first)
                return ev

            def log(ev, name, rows):
                path, out = self.root/(name+".csv"), self.root/(name+"-export.csv")
                writer = TrendCsv(path, e4=True)
                for row in rows:
                    ev.sample(row)
                    writer.append(row)
                writer.close()
                page, _ = read_page(path, PageStart())
                labels = [r.get("e4_events", "") for _, r in page if r]
                export_trend(path, out, False)
                with out.open(encoding="utf-8-sig") as f:
                    assert [r["e4_events"] for r in csv.DictReader(f)] == labels
                markers = [m for m in ev.report["markers"] if m.get("loop")]
                for m in markers:
                    assert m["revision"] is None
                    assert marker_location(m, {})[0] == m["tick"]
                    label, = [s for s in labels if m["label"] in s]
                    assert m["label"] in event_marker(label, {})[2]
                results.append(dict(case=name, initial=ev.report["initial_loops"], labels=labels, markers=markers))
                return [(m["loop"], m["count"]) for m in markers]

            ev = begin(read())
            cmd(34, args=D)
            adopted = read(100)
            rev = cmd(0, mode=2)
            cmd(2, rev, 2)
            cmd(14, rev, 2)
            c.fixture_advance(10, 0)
            cmd(3, rev, 2)
            c.fixture_advance(200, 0)
            cmd(1, rev, 2, (0,5,0,0,0))
            start = read(351)
            l = start["loops"]
            assert l["f"] == .1 and l["starts"] == 1 and not l["ends"]
            if reason == "record":
                cmd(34, args=(.03,.15,.6,0,.1))
                off = read(50)
                assert log(ev, "D", [adopted, start, off]) == [
                    ("speed", 1), ("start", 1), ("speed", 2), ("end", 1)]
                ev = begin(off)
                unchanged = read(20)
                early = begin(unchanged)
                cmd(34, args=A)
                fresh, last = read(30), read(20)
                assert log(ev, "A", [unchanged, fresh, last]) == [("speed", 3)]
                assert not any(s in unchanged.get("e4_events", "") for s in ("速度环", "补偿"))
                assert log(early, "first", [fresh, last]) == [("speed", 3)]
                continue
            if reason == "link":
                ev.sample(start)
                c.fixture_e2_disconnect()
                ev.interrupt_assist()
                ev.interrupt_assist()
                interrupted, = [m for m in ev.report["markers"] if m.get("loop") == "end"]
                assert not interrupted["exact"] and interrupted["tick"] is None
                results.append(dict(case="link_without_sample", marker=interrupted))
                c.EthSessionReset()
                d.handshake()
            elif reason == "STOP":
                cmd(4)
            elif reason == "fault":
                cmd(34, args=A)
                cmd(35, args=(4,0,0,0,0))
                assert read()["loops"]["pending"] == 3
                c.fixture_e4_fault(13)
                c.fixture_advance(1, 0)
            else:
                for _ in range(21):
                    d.request("drive-heartbeat")
                    c.fixture_advance(500, 0)
                fading = read()
                assert 0 < fading["loops"]["f"] < .1, fading["loops"]
                for _ in range(4):
                    d.request("drive-heartbeat")
                    c.fixture_advance(500, 0)
            end = read()
            last = end["loops"]
            print("REVIEW end", reason, start["tick"], end["tick"], last["end_tick"], last["end_reason"],
                  last["starts"], last["ends"], end["e4"]["state"], flush=True)
            assert last["starts"] == last["ends"] == 1
            assert not last["pending"] and [last[k] for k in KEYS] == list(D) and last["kp_pos"] == 5
            assert last["end_reason"] == {"STOP":1, "link":3, "fault":2, "ramp":0}[reason]
            if reason in ("STOP", "link"):
                assert last["end_tick"] == start["tick"]
            else:
                assert start["tick"] < last["end_tick"] <= end["tick"]
            if reason == "STOP":
                cmd(4)
            again = read(100)
            assert again["loops"]["ends"] == 1 and again["loops"]["end_tick"] == last["end_tick"]
            if reason != "link":
                ev.sample(start)
                ev.sample(again)
                marker, = [m for m in ev.report["markers"] if m.get("loop") == "end"]
                assert marker["tick"] == last["end_tick"]
            results.append(dict(case=reason, active_tick=start["tick"], start_tick=l["start_tick"],
                                F=l["f"], end_tick=last["end_tick"], end_reason=last["end_reason"],
                                observed=end["tick"], starts=last["starts"], ends=again["loops"]["ends"]))
        (self.root/"events.json").write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf8")
