"""PR106 E3 publisher boundary. Virtual microseconds, no socket or GUI settings."""

import argparse
import csv
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import e3_encon
from scripts.motor_control_studio import e3_session as studio


class Publisher:
    """10 x 100 us frames per publication. Manual commands publish immediately."""

    timeout = .350
    _request_id = 0

    def __init__(self, session, case, change):
        self.session, self.case, self.change = session, case, change
        self.us = -105500  # two initial samples, then a 100 ms idle poll ending at zero
        self.trace = []
        self.bits = self.epoch = self.reason = 0
        self.last_sample = None

    def wait(self, ready, seconds):
        if not ready() and seconds:
            if self.case in ("late", "tick") and self.us == 350:
                self.us += 20000 if self.case == "late" else 15625
            elif self.case in ("stop", "disconnect") and self.us == 350:
                self.us += 100
                self.session.interrupt(self.case == "disconnect")
            else:
                self.sleep(seconds)
        return ready()

    def sleep(self, seconds):
        self.us += round(seconds * 1e6)

    def request(self, verb, *args):
        self._request_id += 1
        self.us += 100
        if self.case == "late_reply" and self.us == 1450:
            self.us += 19000
        frame = 3142 + 10 * (self.us // 1000)
        if self.case == "too_old" and self.us < 3000:
            frame = min(frame, 3142)
        if self.case == "stall" and self.us >= 0:
            frame = 3142
        if verb.startswith("e3-") and verb != "e3-revoke":
            assert self.trace[-1]["verb"] == "sample"
            assert tuple(args[:6]) == e3_encon.ticket(self.last_sample)
            assert self.last_sample["r5_frame"] != 3142
            self.bits = {"e3-open": 96, "e3-encon": 226}[verb]
        if verb in ("command", "e3-revoke"):
            if verb == "command":
                assert args == (4, 0, 0, 0, 0, 0, 0, 0)
            self.bits = 0
            self.epoch += 1
            self.reason = 1
        row = dict(id=self._request_id, boot=12, net_boot=34, r5_frame=frame,
                   e3_status=self.bits, e3_reason=self.reason, stop_epoch=self.epoch)
        if verb == "status":
            row.update(armed=False, stop_pending=False, drive_status=self.bits | self.reason << 8)
        elif verb == "sample":
            buffered = bool(self.bits & 32)
            fault = 8 if buffered else 4
            sample = dict(tick=frame * 5000, sample_id=frame * 500, groups=3 if buffered else 2,
                          fault=fault, measurement_fault=fault, qep_buffer_requested=buffered)
            row.update(sample=sample, irq_tick=sample["tick"], irq_sample=sample["sample_id"],
                       irq_buffer=int(buffered), irq_fault=fault)
            if self.case == "held-open" and buffered and self.last_sample["e3_status"] == 96:
                row = dict(self.last_sample, id=self._request_id)
            self.last_sample = row
        else:
            row.update(receipt_tick=frame * 5000, decision=0, action_mask=self.bits & 3)
        if self.change:
            self.change(verb, row, self.us)
        if self.us >= 0:
            self.trace.append(dict(case=self.case, us=self.us, id=row["id"], verb=verb,
                                   r5_frame=row["r5_frame"], tick=row.get("irq_tick", row.get("receipt_tick", "")),
                                   timeout_us=round(self.timeout * 1e6), args=" ".join(map(str, args))))
        return row


class PublicationTests(unittest.TestCase):
    evidence = []

    def exercise(self, case, change=None, action=False, timeout=.350):
        emitted = []
        s = studio.E3Session(lambda topic, data: emitted.append(data))
        pub = Publisher(s, case, change)
        pub.timeout = timeout
        s.active = True
        s.client = pub
        s.identity = dict(e3_encon.CONTROL, boot=12, net_boot=34)
        with patch.object(studio, "monotonic", lambda: pub.us / 1e6), \
             patch.object(e3_encon.time, "monotonic_ns", lambda: pub.us * 1000), \
             patch.object(e3_encon.time, "sleep", pub.sleep), \
             patch.object(s.lock, "wait_for", pub.wait), \
             patch.object(studio, "save_session", return_value=Path("sim")):
            s.poll(initial=True)
            pub.sleep(.100)
            s.poll(initial=False)
            self.assertEqual(pub.us, 0)
            pub.us = 2150 if case == "too_old" else 150
            self.assertTrue(s.submit("revoke" if action else "buffer", "ENCON" if action else None, False))
            job, s.pending = s.pending, None
            if case in ("stall", "restart", "loss"):
                with self.assertRaises(ConnectionError):
                    s.experiment(*job)
            else:
                s.experiment(*job)
        _, rows = emitted[-1]
        self.assertEqual(pub.timeout, timeout)
        self.assertEqual(rows[-1]["event"], "result")
        self.trace = pub.trace
        self.verbs = [r["verb"] for r in self.trace]
        self.error = rows[-1]["error"]
        self.session = s
        self.repeats = [r for r in rows if r["event"] == "SAME_FRAME"]
        if case in ("advance", "stall", "stop"):
            for r in self.trace:
                if case == "stop" and r["verb"] == "command":
                    r["note"] = "450 us 点击 STOP"
                for row in rows:
                    if row["event"] == "ERROR" and row["id"] == r["id"]:
                        r["note"] = row["error"]
                if r["id"] in {row["id"] for row in self.repeats}:
                    r["note"] = "SAME_FRAME"
            self.trace[-1]["note"] = self.error or "BUFFER_OFF"
            self.evidence.extend(self.trace)

    def test_advance(self):
        self.exercise("advance")
        self.assertEqual(self.error, "")
        self.assertEqual(len(self.repeats), 1)
        self.assertEqual(self.verbs, ["sample", "status", "sample", "sample", "e3-open",
                                      "sample", "sample", "command", "status", "sample"])
        self.assertEqual([self.trace[i]["us"] for i in (0, 2)], [0, 350])
        self.assertEqual([self.trace[i]["r5_frame"] for i in (0, 2, 3)], [3142, 3142, 3152])
        self.assertEqual(self.trace[4]["args"], "12 34 0 1576000 15760000 0")

    def test_stall(self):
        self.exercise("stall")
        self.assertIn("未知", self.error)
        self.assertFalse(any(v.startswith("e3-") for v in self.verbs))
        self.assertEqual(self.verbs.count("command"), 1)
        self.assertEqual(len(self.repeats), 1)
        self.assertEqual(self.verbs[3:5], ["sample", "command"])
        stop = self.verbs.index("command")
        self.assertLessEqual(self.trace[stop]["us"] - 100, studio.PUBLISH_BUDGET * 1e6)
        for row in self.trace[3:stop]:
            self.assertEqual(row["verb"], "sample")
            self.assertLessEqual(row["us"] - 100 + row["timeout_us"], studio.PUBLISH_BUDGET * 1e6)

    def test_windows_wait_budget(self):
        self.exercise("tick")  # a 1 ms Windows wait may wake a scheduler tick later
        self.assertFalse(self.error)
        self.assertEqual(self.verbs.count("e3-open"), 1)
        self.exercise("late_reply")
        self.assertIn("超时", self.error)
        self.assertEqual(self.verbs[4], "command")
        self.exercise("late")
        self.assertIn("超时", self.error)
        self.assertEqual(self.verbs[3], "command")
        self.assertNotIn("e3-open", self.verbs)

    def test_original_budget(self):
        self.exercise("too_old")
        self.assertIn("停滞", self.error)
        self.assertEqual(self.verbs[3], "command")
        self.exercise("short", timeout=.001)
        self.assertIn("预算不足", self.error)
        self.assertEqual(self.verbs[3], "command")
        self.exercise("short", timeout=.002)
        self.assertEqual(self.error, "")
        self.assertEqual(self.trace[3]["timeout_us"], 900)
        self.assertEqual(self.trace[4]["timeout_us"], 2000)

    def test_stop(self):
        for case in ("stop", "disconnect"):
            self.exercise(case)
            self.assertIn("STOP 优先", self.error)
            self.assertEqual(self.verbs, ["sample", "status", "sample", "command", "status", "sample"])
            self.assertEqual(self.trace[3]["us"], 550)
            self.assertEqual(self.session.closing, case == "disconnect")

    def test_interlocks_and_tickets(self):
        self.exercise("action", action=True)
        self.assertEqual(self.error, "")
        self.assertEqual(self.verbs[4:10],
                         ["e3-open", "sample", "sample", "e3-encon", "sample", "e3-revoke"])
        self.exercise("held-open", action=True)
        self.assertIn("采样未推进", self.error)
        self.assertEqual(self.verbs[4:8], ["e3-open", "sample", "sample", "command"])

    def test_not_identical(self):
        for at, key, value in ((250, "armed", True), (250, "stop_pending", True),
                               (250, "drive_status", 1), (350, "stop_epoch", 1), (350, "irq_fault", 13), (350, "irq_tick", 0),
                               (350, "e3_status", 32), (350, "e3_reason", 2),
                               (350, "sample_id", 1500000), (350, "measurement_fault", 13),
                               (1450, "stop_epoch", 1), (1450, "r5_frame", 3141),
                               (1450, "r5_frame", 3153), (1450, "sample_id", 1571000),
                               (1450, "groups", 0), (1450, "fault", 13), (1450, "irq_sample", 1571000)):
            def change(verb, row, us):
                if us == at:
                    target = row if key in row else row["sample"]
                    target[key] = value
            with self.subTest(at=at, key=key, value=value):
                self.exercise("invalid", change, action=True)
                self.assertTrue(self.error)
                self.assertNotIn("e3-open", self.verbs)
                self.assertEqual(self.verbs.count("command"), 1)
                self.assertEqual(len(self.repeats), int(at == 1450))

    def test_transport(self):
        for case in ("restart", "loss"):
            def change(verb, row, us):
                if us == 1450:
                    if case == "restart":
                        row["net_boot"] += 1
                    else:
                        raise TimeoutError("socket")
            self.exercise(case, change)
            self.assertIn("未知", self.error)
            self.assertFalse(any(v.startswith("e3-") for v in self.verbs))
            self.assertTrue(self.session.lost)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--trace", type=Path)
    args, rest = parser.parse_known_args()
    result = unittest.main(argv=[sys.argv[0], *rest], exit=False).result
    if not result.wasSuccessful():
        sys.exit(1)
    if args.trace:
        with args.trace.open("x", newline="", encoding="utf8") as f:
            writer = csv.DictWriter(f, [*PublicationTests.evidence[0], "note"], lineterminator="\n")
            writer.writeheader()
            writer.writerows(PublicationTests.evidence)
