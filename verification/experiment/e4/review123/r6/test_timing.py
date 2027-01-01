"""Check the desktop and historical schema 10 displays with their own builds."""
import unittest
from scripts.motor_control_studio import parameters as p
from scripts.motor_control_studio.diagnostic_values import alignment_text, archived_motion
from scripts.motor_control_studio.e4 import hint
from scripts.motor_control_studio.e42_recording import Evidence


class Timing(unittest.TestCase):
    def test_current_and_history(self):
        for commit, first, latch, done in ((p.ALIGNMENT_FIRMWARE, 1200, 4800, 7200),
                                          (p.APP27B, 10000, 30000, 42000)):
            cfg = p.config_for(dict(build_id=p.E4_BUILD, firmware_commit=commit, e4_schema=10))
            self.assertEqual(cfg["values"]["align_n"], done)
            if commit == p.ALIGNMENT_FIRMWARE:
                self.assertIn("锁角 4800 拍 · 共 7200 拍", p.describe(False, cfg))
            for n, stage in ((first-1, "首窗"), (first, "配对"), (latch-1, "配对"),
                             (latch, "候选角校验"), (done-1, "候选角校验"), (done, "接管确认")):
                data = dict(state=7, flags=0, wait=0, align_frames=n, hold_position_mm=0,
                            angle_switched=int(n==done), probe=dict(theta=1, bias=2))
                msg = hint(dict(e4=data), {}, True, schema=10, firmware=commit)
                self.assertIn(stage, msg)
                self.assertIn(f"{n} / {done}", msg)
                record = dict(e42=dict(e4_schema=10, firmware_commit=commit, motion=data))
                text = alignment_text(archived_motion(record), {}, history=True)
                self.assertEqual("候选锁存" in text, n >= latch)
                self.assertEqual("本次已验证" in text, n == done)
            log = Evidence(dict(boot=1, net_boot=2, firmware_commit=commit))
            log.capture_motion(data)
            log.capture_motion(dict(state=10, flags=0, align_frames=0, angle_switched=0))
            self.assertEqual(log.report["motion"]["align_frames"], done)
            self.assertEqual(log.report["motion"]["angle_switched"], 1)
            print(commit[:7], "first/latch/done", first, latch, done)


if __name__ == "__main__":
    unittest.main(verbosity=2)
