"""PR123 R6. Replay only the supplied records, never a mechanical model."""
import json
import unittest

from test_e4_r3 import History
from scripts.motor_control_studio.diagnostic_values import TAKEN_OVER
from scripts.motor_control_studio.e42_recording import summary
from scripts.motor_control_studio import record_view


class Rounds(unittest.TestCase):
    def test_failed_first_receipt(self):
        for version in (7, 8):
            h = History()
            h.setUp()
            h.complete(9, 777, flags=TAKEN_OVER, alignment_exit_ok=1)
            h.publish(0, align_frames=0)
            h.publish(1)
            h.publish(6, target=7, cal_version=version)
            self.assertNotIn("prior_rounds", h.log.report)
            h.publish(11, first_state=6, first_target=7, first_stage=3, first_reason=18,
                      first_detail=0, first_sample=633000, cal_version=version, align_frames=0,
                      angle_switched=0, probe=dict(seen=0))
            record = json.loads(json.dumps(h.log.report))
            now = record["motion"]
            print("first receipt", version, "seen", now["probe"]["seen"],
                  "taken", bool(now["flags"] & TAKEN_OVER), "prior", len(record.get("prior_rounds", [])))
            self.assertFalse(now["flags"] & TAKEN_OVER or now.get("angle_switched") or now.get("alignment_exit_ok"))
            self.assertEqual(now["probe"]["seen"], 0)
            old, = record["prior_rounds"]
            self.assertEqual(old["motion"]["probe"]["windows"][0][2], 777)
            self.assertTrue(old["motion"]["flags"] & TAKEN_OVER)
            entry = dict(name="R6", time="", source="PC", e42=record, device=dict(e4_schema=10))
            for text in ("\n".join(summary(entry)), record_view.overview(entry)):
                self.assertNotIn("闭环接管成功", text)
                self.assertIn("阶段不一致", text)
                self.assertNotIn("#777", text)

    def test_switched_fault(self):
        h = History()
        h.setUp()
        p = dict(cal_version=25, align_frames=42000, angle_switched=1,
                 probe=dict(seen=63, windows=[[0, 95, 5282500, 9312]]*6))
        h.publish(7, **p)
        d = h.log.report
        d["fault_sample"] = dict(id=21633000, sample=dict(sample_id=21633000, groups=0), latch={})
        for _ in range(3):
            h.publish(11, first_state=7, first_reason=18, first_detail=28, first_sample=21633000, **p)
        total = sum(t["kind"]=="first_fault" for t in d["events"])
        print("handoff", total, "prior", len(d.get("prior_rounds", [])), d.get("fault_sample"))
        self.assertEqual(total, 1)
        self.assertFalse(d.get("prior_rounds"))
        self.assertEqual(d["fault_sample"]["id"], 21633000)
        h.archived("接管前未停稳", "闭环接管成功")


if __name__ == "__main__":
    unittest.main(verbosity=2)
