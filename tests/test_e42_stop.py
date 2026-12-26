"""E4-2 STOP evidence, using wire-shaped dictionaries only. No transport or GUI."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.motor_control_client import Action, Mode
from scripts.motor_control_studio.e42_stop import StopCheck, observe_stop


BOOTS = dict(boot=101, net_boot=202)
REQUEST = dict(id=31, verb="command", action=Action.STOP, error=None)
ACK = dict(BOOTS, id=31, ipc_request_id=20, firmware_request_id=11, receipt_tick=500000,
           r5_frame=100, decision=0, stop_pending=True, armed=False, drive_status=160)
STOP = dict(state=0, flags=4608, first_reason=0, target=0, drive_status=160)
FAULT = dict(STOP, state=11, flags=4608 | 1024, first_reason=7)
STATUS = dict(BOOTS, id=32, r5_frame=101, e4=STOP, armed=False, stop_pending=False, drive_status=160)
SAMPLE = dict(BOOTS, id=33, r5_frame=102, tick=510000, sample_id=51000, e4=STOP, active_enable=7,
              cal_samples=1024, qep_buffer_requested=False, qep_feedback_qualified=False, measurement_fault=4, adc_quality=0)


def acknowledged(**overrides):
    check = StopCheck(BOOTS, REQUEST)
    check.receipt(dict(ACK, **overrides))
    return check


class StopTest(unittest.TestCase):
    def test_end_downgrade_and_fail_closed(self):
        request = dict(REQUEST, action=Action.END)
        receipt = dict(ACK, armed=True, drive_status=63, e4=dict(STOP, state=10, exit_sample=50000))
        def ending():
            check = observe_stop(None, BOOTS, "traffic", request)
            return observe_stop(check, BOOTS, "reply", (Action.END, receipt))
        check = ending()
        for stage in (7, 3, 1):
            check.status(dict(STATUS, armed=True, drive_status=stage, e4=dict(STOP, state=10, drive_status=stage)))
            self.assertFalse(check.record["fresh_status"])
        check.sample(dict(SAMPLE, e4=dict(STOP, exit_sample=50000, relay_off_sample=50500)))
        observe_stop(check, BOOTS, "status", dict(STATUS, heartbeat_reply=True))
        self.assertEqual(check.result, "pending")
        check.status(STATUS)
        self.assertEqual(check.result, "passed")
        for row in (dict(STATUS, e4=FAULT), dict(STATUS, boot=222), dict(STATUS, drive_status=1)):
            check = ending()
            check.status(row)
            check.sample(SAMPLE)
            self.assertNotIn(check.result, ("pending", "passed"))
        check = ending()
        check.sample(SAMPLE)
        check.interrupt()
        check.status(STATUS)
        self.assertEqual(check.result, "unknown")
        check = observe_stop(None, BOOTS, "traffic", request)
        check.receipt(dict(receipt, decision=1))
        self.assertEqual(check.result, "conflict")

    def test_end_requires_real_receipt_tick(self):
        check = observe_stop(None, BOOTS, "traffic", dict(REQUEST, action=Action.END))
        reply = dict(ACK, e4=STOP)
        del reply["receipt_tick"]
        check.receipt(reply)
        check.status(STATUS)
        check.sample(SAMPLE)
        self.assertEqual(check.result, "unknown")
        self.assertTrue(check.closed)

    def test_end_lag_and_wrapping_release_boundary(self):
        for release in (100000, 0, 2**32 - 500):
            start = (release - 50000) % 2**32
            end = dict(STOP, exit_sample=start, relay_off_sample=release)
            ack = dict(ACK, e4=dict(end, state=10, relay_off_sample=0))
            def begin():
                check = observe_stop(None, BOOTS, "traffic", dict(REQUEST, action=Action.END))
                check.receipt(ack)
                return check
            status = dict(STATUS, r5_frame=200, e4=end)
            old = dict(SAMPLE, r5_frame=200, tick=995000, sample_id=(release-500) % 2**32,
                       measurement_fault=8, qep_buffer_requested=True, e4=end)
            new = dict(SAMPLE, r5_frame=201, tick=1005000, id=34,
                       sample_id=(release+500) % 2**32, e4=end)
            for early in (True, False):
                check = begin()
                if not early:
                    check.status(status)
                check.sample(old)
                self.assertEqual(check.result, "pending")
                self.assertEqual(check.record["pre_exit_sample"]["measurement_fault"], 8)
                self.assertIsNone(check.record["fresh_sample"])
                check.status(dict(status, id=34, r5_frame=201))
                check.sample(dict(new, id=35))
                self.assertEqual(check.result, "passed")
            print("END lag PASS", release, json.dumps(check.record, ensure_ascii=False))
            check = begin()
            check.sample(dict(old, e4=dict(end, target=1)))
            check.status(status)
            check.sample(new)
            self.assertEqual(check.result, "conflict")
            self.assertEqual(check.record["conflict_sample"]["target"], 1)
            for field in (dict(measurement_fault=8), dict(qep_feedback_qualified=True),
                          dict(e4=dict(end, drive_status=1))):
                check = begin()
                check.sample(dict(new, **field))
                check.status(dict(status, id=35, r5_frame=202))
                check.sample(dict(new, id=36))
                self.assertEqual(check.result, "conflict")
                self.assertFalse(check.record["fresh_sample"]["idle_readback"])
            print("END fresh contradiction retained", release, json.dumps(check.record["fresh_sample"]))

    def test_end_terminal_frame_fallback(self):
        check = observe_stop(None, BOOTS, "traffic", dict(REQUEST, action=Action.END))
        check.receipt(dict(ACK, r5_frame=2**32-200, e4=dict(STOP, state=10)))
        check.status(dict(STATUS, r5_frame=2**32-1))
        check.sample(dict(SAMPLE, r5_frame=0, tick=1490000, measurement_fault=8))
        self.assertEqual(check.result, "pending")
        check.sample(dict(SAMPLE, r5_frame=1, id=34, tick=1500000))
        self.assertEqual(check.result, "passed")

    def test_new_status_and_sample_required_in_either_order(self):
        for e4 in (STOP, FAULT):
            for first, second in (("status", "sample"), ("sample", "status")):
                check = StopCheck(BOOTS, REQUEST)
                rows = dict(status=dict(STATUS, e4=e4), sample=dict(SAMPLE, e4=e4))
                getattr(check, second)(rows[second])  # pre-ack evidence is ineligible
                check.receipt(ACK)
                getattr(check, first)(rows[first])
                self.assertEqual(check.text, "待确认")
                self.assertIsNone(check.record["fresh_" + second])
                getattr(check, second)(rows[second])
                self.assertEqual(check.text, "核对通过")
                check.interrupt("record closed")
                record = json.loads(json.dumps(check.record, allow_nan=False))
                self.assertEqual(record["result"], "passed")
                self.assertTrue(record["receipt"]["stop_pending"])
                self.assertTrue(record["fresh_sample"]["idle_readback"])
                self.assertFalse(record["fresh_status"]["stop_pending"])
                self.assertFalse(any(record["fresh_sample"]["pl_logic"].values()))
                self.assertEqual(record["fresh_sample"]["cal_samples"], 1024)
                self.assertEqual(record["physical"], "NOT_RUN")

    def test_stale_ids_frames_and_receipt_watermark(self):
        check = acknowledged()
        for stale in (dict(id=30), dict(id=31), dict(r5_frame=100), dict(r5_frame=99), dict(r5_frame=100 + 2**31)):
            check.status(dict(STATUS, **stale))
            check.sample(dict(SAMPLE, **stale))
        for tick in (499999, 500000, 509999, 500000 + 2**63):
            check.sample(dict(SAMPLE, tick=tick))
        self.assertIsNone(check.record["fresh_status"])
        self.assertIsNone(check.record["fresh_sample"])
        check.status(STATUS)
        check.sample(SAMPLE)
        self.assertEqual(check.result, "passed")

    def test_consistent_request_and_frame_order(self):
        for bad in (dict(id=32), dict(r5_frame=101, id=34)):
            check = acknowledged()
            check.status(dict(STATUS, r5_frame=102))
            check.sample(dict(SAMPLE, **bad))
            self.assertEqual(check.result, "unknown")

    def test_counter_rollover(self):
        check = StopCheck(BOOTS, dict(REQUEST, id=2**32-1))
        check.receipt(dict(ACK, id=2**32-1, r5_frame=2**32-1, receipt_tick=2**64-5000))
        check.sample(dict(SAMPLE, id=1, r5_frame=0, tick=5000))
        check.status(dict(STATUS, id=2, r5_frame=1))
        self.assertEqual(check.result, "passed")

    def test_missing_or_unrelated_evidence_stays_unknown(self):
        for topic, rows, keys in (
                ("receipt", ACK, "id boot net_boot r5_frame receipt_tick ipc_request_id firmware_request_id "
                                 "armed drive_status stop_pending decision"),
                ("status", STATUS, "id boot net_boot r5_frame armed stop_pending drive_status e4"),
                ("sample", SAMPLE, "id boot net_boot r5_frame tick e4 qep_buffer_requested "
                                   "qep_feedback_qualified adc_quality measurement_fault")):
            for key in keys.split():
                with self.subTest(topic=topic, missing=key):
                    check = StopCheck(BOOTS, REQUEST) if topic == "receipt" else acknowledged()
                    bad = rows.copy()
                    bad.pop(key)
                    getattr(check, topic)(bad)
                    check.receipt(ACK)
                    check.status(STATUS)
                    check.sample(SAMPLE)
                    self.assertEqual(check.text, "未知")
                    self.assertTrue(check.record["reasons"])
            for stale in (dict(boot=55), dict(net_boot=55), dict(r5_frame=True)):
                check = StopCheck(BOOTS, REQUEST) if topic == "receipt" else acknowledged()
                getattr(check, topic)(dict(rows, **stale))
                self.assertEqual(check.result, "unknown")
        self.assertEqual(acknowledged(id=30).result, "unknown")
        self.assertEqual(acknowledged(decision=1).result, "conflict")
        self.assertEqual(acknowledged(armed=True).result, "conflict")

    def test_first_conflict_cannot_be_erased(self):
        for source, row, cases in (
                ("status", STATUS, [dict(armed=True), dict(stop_pending=True), dict(drive_status=0)]),
                ("sample", SAMPLE, [dict(qep_buffer_requested=True), dict(qep_feedback_qualified=True),
                                    dict(measurement_fault=8), dict(adc_quality=1 << 12)])):
            for bad in cases:
                with self.subTest(source=source, bad=bad):
                    check = acknowledged()
                    getattr(check, source)(dict(row, **bad))
                    check.status(STATUS)
                    check.sample(SAMPLE)
                    self.assertEqual(check.text, "待查")
                    self.assertFalse(check.record["fresh_" + source]["idle_readback"])
        for bad in ([dict(flags=256), dict(flags=1), dict(state=1), dict(target=1), dict(state=11),
                     dict(flags=1024)] + [dict(drive_status=bit) for bit in (1, 2, 4, 8, 16, 64)]):
            check = acknowledged()
            check.sample(dict(SAMPLE, e4=dict(STOP, **bad)))
            check.sample(SAMPLE)
            check.status(STATUS)
            self.assertEqual(check.result, "conflict", bad)

    def test_disagreement_preserves_both_frames(self):
        check = acknowledged()
        check.status(STATUS)
        check.status(dict(STATUS, armed=True, id=33, r5_frame=102))
        check.sample(dict(SAMPLE, id=34, r5_frame=103))
        self.assertEqual(check.result, "conflict")
        self.assertFalse(check.record["fresh_status"]["armed"])
        self.assertTrue(check.record["conflict_status"]["armed"])
        check = acknowledged()
        check.sample(dict(SAMPLE, e4=FAULT))
        check.status(STATUS)
        self.assertEqual(check.result, "conflict")
        self.assertTrue(check.record["fresh_sample"]["idle_readback"])

    def test_worker_interruption_and_superseding_stop(self):
        for topic in ("sample_gap", "error"):
            check = acknowledged()
            check.status(STATUS)
            observe_stop(check, BOOTS, topic, "断开")
            check.sample(SAMPLE)
            self.assertEqual(check.result, "unknown")
        prev = observe_stop(None, BOOTS, "traffic", REQUEST)
        observe_stop(prev, BOOTS, "an706-operation-reply", (3, "stop", ACK))
        self.assertIsNone(prev.record["receipt"])
        observe_stop(prev, BOOTS, "reply", (Action.STOP, ACK, Mode.IDLE, 0, {}))
        prev.status(STATUS)
        new = observe_stop(prev, BOOTS, "traffic", dict(REQUEST, id=34))
        self.assertEqual(prev.result, "unknown")
        new.receipt(dict(ACK, id=34, r5_frame=103, receipt_tick=515000))
        new.status(STATUS)
        new.sample(dict(SAMPLE, id=35, r5_frame=105, tick=525000))
        self.assertEqual(new.result, "pending")
        self.assertIsNone(new.record["fresh_status"])
        new.status(dict(STATUS, id=36, r5_frame=106))
        self.assertEqual(new.result, "passed")
        failed = observe_stop(new, BOOTS, "traffic", dict(REQUEST, error="TimeoutError"))
        self.assertEqual(failed.result, "unknown")
        self.assertEqual(new.result, "passed")


if __name__ == "__main__":
    unittest.main()
