"""E3 regression. Only the localhost C fixture is ever connected."""
import argparse
import ctypes
import json
from pathlib import Path
import shutil
import sys
import unittest
import uuid

from test_motor_control_ethernet import ROOT, Loopback, build_fixture, Action, RequestError
from e3_feedback import Feedback
from e3_encon import identify, run, ticket


class E3(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.binaries = {}
        for profile in (1, 2):
            c = build_fixture(cls.cc, cls.folder, 3, unified=True, mbdl4=True, e2=True, e3=profile)
            cls.binaries[profile] = c._name

    def board(self, profile=2):
        # A private mapping for each simulated power cycle, same compiled bytes.
        path = self.folder / (uuid.uuid4().hex + ".dll")
        shutil.copyfile(self.binaries[profile], path)
        c = ctypes.CDLL(str(path))
        c.fixture_e2_stream(1)
        return self.enterContext(Loopback(c))

    def opened(self, profile=2):
        b = self.board(profile)
        x = self.enterContext(b.client())
        version = x.handshake()
        self.assertEqual(version["e3_status"], 0)
        sample = x.request("sample")
        self.assertEqual(x.request("e3-open", *ticket(sample))["decision"], 0)
        b.c.fixture_fault(8)
        self.assertEqual(x.request("status")["e3_status"], 96)
        return b, x

    def pulse(self, x):
        reply = x.request("e3-encon", *ticket(x.request("sample")))
        self.assertEqual((reply["decision"], reply["e3_status"]), (0, 226))
        return reply

    def test_offline(self):
        f = Feedback()
        rows = [json.loads(s) for s in
                (ROOT / "verification/experiment/e3/feedback.ndjson").read_text().splitlines()]
        self.assertEqual([f.check(r) for r in rows],
                         "BUFFER_OFF HEALTHY HEALTHY ERRI ERRU ERRI+ERRU AGGREGATE_FAULT INVALID HEALTHY STALE RESTART BUFFER_OFF".split())
        f = Feedback()  # malformed inputs are separate from the reboot sequence
        self.assertEqual(f.check({}), "INVALID")
        self.assertEqual(f.check(dict(rows[2], elapsed_ms=350)), "STALE")
        self.assertEqual(f.check(dict(rows[2], e3_status=0)), "INVALID")
        self.assertEqual(f.check(dict(rows[2], irq_tick=20000)), "STALE")
        self.assertEqual(f.check(dict(rows[2], irq_sample=1800)), "STALE")
        self.assertEqual(f.check(dict(rows[2], irq_fault=13)), "INVALID")
        self.assertEqual(f.check(dict(rows[2], sample=dict(rows[2]["sample"], fault=13))), "INVALID")
        self.assertEqual(f.check(dict(rows[2], sample=dict(rows[2]["sample"], groups=2))), "INVALID")

    def test_interlocks(self):
        b, x = self.opened()
        for fault, decision in [(4, 5), (0, 5), (13, 6), (14, 7), (15, 8), (12, 9)]:
            b.c.fixture_fault(fault)
            reply = x.request("e3-encon", *ticket(x.request("sample")))
            self.assertEqual(reply["decision"], decision)
            self.assertFalse(reply["e3_status"] & 31)
        b.c.fixture_fault(8)
        self.assertFalse(x.request("status")["e3_status"] & 31)
        self.assertEqual(b.c.fixture_writes(), 0)
        for action in Action:
            if action != Action.STOP:
                with self.assertRaisesRegex(RequestError, "E3_INHIBITED"):
                    x.command(action)
        for verb in ("drive-heartbeat", "qep-feedback", "an706-clear", "e3-relcon"):
            with self.assertRaisesRegex(RequestError, "E3_INHIBITED"):
                x.request(verb)
        self.assertEqual(b.c.fixture_writes(), 0)

    def test_wrong_image(self):
        for pl in (0x41584205, 0x45335001):
            self.assertEqual(ctypes.CDLL(self.binaries[2]).fixture_bad_pl(pl), 1)
        b, x = self.opened()
        b.c.fixture_bad_pair()
        with self.assertRaisesRegex(ConnectionError, "R5_IDENTITY"):
            x.request("status")
        self.assertEqual(b.c.fixture_writes(), 0)

    def test_relcon_is_separate(self):
        b, x = self.opened(1)
        with self.assertRaises(ValueError):
            identify(x.handshake())
        with self.assertRaisesRegex(RequestError, "E3_INHIBITED"):
            x.request("e3-encon", *ticket(x.request("sample")))
        r = x.request("e3-relcon", *ticket(x.request("sample")))
        self.assertEqual(r["e3_status"], 225)
        self.assertFalse(x.command(Action.STOP)["e3_status"] & 63)
        self.assertEqual(b.c.fixture_writes(), 1)

    def test_cli_early_cancellation(self):
        for mode in ("stop", "revoke", "buffer", "read", "stop-only"):
            with self.subTest(mode=mode):
                b = self.board()
                b.c.fixture_fault(8)
                log = []
                with b.client() as x:
                    run(x, mode, lambda k, v: log.append((k, v)))
                self.assertEqual(b.c.fixture_writes(), int(mode in ("stop", "revoke")))
                previous = 0
                for _, row in log:
                    self.assertLessEqual(previous, row["pc_start_ns"])
                    self.assertLessEqual(row["pc_start_ns"], row["pc_end_ns"])
                    previous = row["pc_end_ns"]
                if mode != "read":
                    self.assertEqual(log[-1][1]["feedback"], "BUFFER_OFF")

    def test_cli_expiry_and_denial(self):
        for fault in (8, 13, 14, 15, 0):
            b = self.board()
            b.c.fixture_fault(fault)
            log = []
            def observe(event, row):
                log.append((event, row))
                if event == "e3-encon":
                    # The localhost fixture advances only at explicit boundaries.
                    b.advance(1000, 0)
            with b.client() as x:
                if fault == 8:
                    run(x, "expire", observe)
                    self.assertIn("LOCAL_EXPIRY", [r.get("cause") for _, r in log])
                else:
                    with self.assertRaisesRegex(RuntimeError, "禁止使能"):
                        run(x, "expire", observe)
                self.assertEqual(b.c.fixture_writes(), int(fault == 8))
                self.assertEqual(log[-1][1]["feedback"], "BUFFER_OFF")

    def test_ticket_and_replay(self):
        b, x = self.opened()
        old = ticket(x.request("sample"))
        b.advance(500, 0)
        self.assertEqual(x.request("e3-encon", *old)["decision"], 2)
        with self.assertRaisesRegex(RequestError, "E3_TICKET"):
            x.request("e3-encon", *old)
        for i in range(6):
            bad = list(ticket(x.request("sample")))
            bad[i] ^= 1
            with self.assertRaisesRegex(RequestError, "E3_TICKET"):
                x.request("e3-encon", *bad)
        self.assertEqual(b.c.fixture_writes(), 0)
        self.pulse(x)
        again = x.request("e3-encon", *ticket(x.request("sample")))
        self.assertEqual(again["decision"], 11)
        x._request_id -= 1
        with self.assertRaisesRegex(ConnectionError, "STALE_REQUEST"):
            x.request("e3-encon", *old)
        self.assertEqual(b.c.fixture_writes(), 1)

    def test_stop_priority(self):
        self.check_priority("command 4 0 0 0 0 0 0 0")

    def test_revoke_priority(self):
        self.check_priority("e3-revoke")

    def check_priority(self, verb):
        b, x = self.opened()
        queued = ("41 e3-encon " + " ".join(map(str, ticket(x.request("sample")))) +
                  f"\n42 {verb}\n").encode()
        with b.lock:
            self.assertEqual(b.c.EthRxTryPush(queued, len(queued)), 0)
            self.assertEqual(b.c.EthNetService(), 1)
            self.assertEqual(b.c.fixture_e2_last_pc(), 42)
            self.assertEqual(b.c.fixture_writes(), 0)

    def test_interrupted_ticket(self):
        b, x = self.opened()
        for op in ("status", "diagnostics", "version"):
            old = ticket(x.request("sample"))
            x.request(op)
            with self.assertRaisesRegex(RequestError, "E3_TICKET"):
                x.request("e3-encon", *old)
        old = ticket(x.request("sample"))
        x.close()
        with b.client() as y:
            self.assertFalse(y.handshake()["e3_status"] & 63)
            with self.assertRaisesRegex(RequestError, "E3_TICKET"):
                y.request("e3-encon", *old)
        self.assertEqual(b.c.fixture_writes(), 0)

    def test_timeout_no_renewal(self):
        b, x = self.opened()
        x.request("trace-start", 15)
        b.advance(80, 0)
        info = x.request("trace-stop")
        self.pulse(x)
        for verb in ("sample", "status", "diagnostics", "trace-status"):
            self.assertEqual(x.request(verb)["e3_status"] & 31, 2)
        self.assertTrue(x.request("trace-read", info["capture_id"], 0)["records"])
        b.advance(948, 1)
        self.assertEqual(x.request("status")["e3_reason"], 6)
        self.assertEqual(x.request("status")["e3_status"] & 31, 0)
        self.assertEqual(b.c.fixture_writes(), 1)

    def test_live_fault(self):
        b, x = self.opened()
        self.pulse(x)
        b.c.fixture_fault(14)
        self.assertEqual(x.request("status")["e3_reason"], 2)
        b.c.fixture_fault(8)
        self.assertFalse(x.request("status")["e3_status"] & 31)
        self.assertEqual(b.c.fixture_writes(), 1)

    def test_connection_and_cores(self):
        for event in ("disconnect", "network", "restart"):
            with self.subTest(event=event):
                b, x = self.opened()
                self.pulse(x)
                if event != "disconnect":
                    with b.lock:
                        getattr(b.c, "fixture_e2_" + event)()
                    with self.assertRaises(ConnectionError):
                        x.request("status")
                x.close()
                with b.client() as y:
                    self.assertFalse(y.handshake()["e3_status"] & 63)
                    self.assertFalse(y.request("status")["e3_status"] & 31)
                    self.assertEqual(b.c.fixture_writes(), 1)

    def test_unconfirmed_stop(self):
        b, x = self.opened()
        self.pulse(x)
        b.c.fixture_e2_pause(1)
        with self.assertRaisesRegex(ConnectionError, "STOP_UNCONFIRMED"):
            x.command(Action.STOP)
        self.assertEqual(b.c.fixture_writes(), 1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cc", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args, rest = parser.parse_known_args()
    args.output.mkdir(parents=True)
    E3.cc, E3.folder = args.cc, args.output
    unittest.main(argv=[sys.argv[0], *rest])
