"""Exercise pending PWM and repeated handoff-fault snapshots through Evidence."""
import json
import unittest
import test_e4_r3
import test_e4_studio
from scripts.motor_control_studio.diagnostic_values import TAKEN_OVER
from scripts.motor_control_studio.e42_recording import summary


def pending(version=8, sample=633000):
    h = test_e4_r3.History()
    h.setUp()
    h.complete(9, 777, flags=TAKEN_OVER, alignment_exit_ok=1)
    h.publish(0, align_frames=0, probe=dict(seen=0))
    h.log.observe("error", "disconnect")
    for state in (1, 6):
        h.publish(state, cal_version=version)
    assert not h.log.report.get("prior_rounds")
    h.publish(11, first_state=6, first_target=7, first_stage=7, first_reason=18,
              first_detail=21, first_sample=sample, cal_version=version, align_frames=0,
              angle_switched=0, probe=dict(seen=0, error=1))
    return h


class Rounds(unittest.TestCase):
    def test_pending(self):
        for version, sample in ((7, 0), (8, 633000), (7, 0xffffffff)):
            h = pending(version, sample)
            h.publish(11, first_reason=18, first_sample=sample)
            m = h.archived("辨相 QEP 跳变", "闭环接管成功")
            self.assertEqual(m["probe"], dict(seen=0, error=1))
            self.assertFalse(m.get("angle_switched") or m.get("alignment_exit_ok"))
            self.assertFalse(m["flags"] & TAKEN_OVER)
            prev, = h.log.report["prior_rounds"]
            self.assertEqual(prev["motion"]["probe"]["windows"][0][2], 777)
            self.assertTrue(prev["motion"]["alignment_exit_ok"])
            h.publish(0, first_reason=0)
            h.publish(11, first_state=7, first_sample=(sample+1) % 2**32, first_reason=13)
            h.archived("实测相电流超限", "辨相 QEP 跳变")
            self.assertEqual(len(h.log.report["prior_rounds"]), 2)

    def test_same_fault(self):
        h = test_e4_r3.History()
        h.setUp()
        record = h.log.report
        packet = {"id": 21633000}
        for j in range(3):
            h.complete(11, 777, first_state=7, first_reason=18, first_detail=28, first_sample=21633000)
            if not j:
                record["fault_sample"] = packet
        h.publish(11, first_reason=18, first_sample=21633000)
        self.assertIs(record["fault_sample"], packet)
        self.assertFalse(record.get("prior_rounds"))
        self.assertEqual(sum(x["kind"]=="first_fault" for x in record["events"]), 1)
        h.complete(11, 778, first_state=7, first_reason=18, first_detail=28, first_sample=21633000)
        self.assertEqual(len(record["prior_rounds"]), 1)
        self.assertIs(record["prior_rounds"][0]["fault_sample"], packet)

    def test_reopen(self):
        test_e4_studio.E4Studio.setUpClass()
        ui = test_e4_studio.E4Studio()
        ui._testMethodName = self._testMethodName
        self.addCleanup(ui.doCleanups)
        w, _ = ui.setup_ui(False)
        entry = dict(e42=pending().log.report, name="pending", time="", source="PC 趋势",
                     device=dict(e4_schema=10))
        path = ui.root / "pending.json"
        path.write_text(json.dumps(entry, ensure_ascii=False), encoding="utf8")
        loaded = json.loads(path.read_bytes())
        w.experiments.show_overview(str(path), loaded)
        export = path.with_suffix(".txt")
        export.write_text("\n".join(summary(loaded)), encoding="utf8")
        for text in (w.experiments.overview.toPlainText(), export.read_text(encoding="utf8")):
            self.assertIn("辨相 QEP 跳变", text)
            self.assertIn("校验 2  未知", text)
            self.assertNotIn("闭环接管成功", text)
            self.assertNotIn("P0 v5", text)
