"""Archived probe identity, observed takeover flags and firmware labels."""
import json
import unittest

from test_e4_studio import Wire
from scripts.motor_control_studio import parameters as p, record_view
from scripts.motor_control_studio.e42_recording import Evidence, summary
from scripts.motor_control_studio.diagnostic_values import TAKEN_OVER


class History(unittest.TestCase):
    def setUp(self):
        self.log = Evidence(dict(boot=1, net_boot=2))
        self.frame = 0

    def publish(self, state, flags=0, **rest):
        self.frame += 1
        self.log.status(dict(boot=1, net_boot=2, r5_frame=self.frame,
                             e4=dict(state=state, flags=flags, **rest)))

    def complete(self, state, sid, **fields):
        self.publish(state, angle_switched=1, align_frames=42000, cal_version=7,
                     probe=dict(seen=63, error=0, windows=[[0, 95, sid, 5]]*6), **fields)

    def archived(self, expected, absent):
        entry = json.loads(json.dumps(dict(e42=self.log.report, name="offline", time="", source="test")))
        for text in (record_view.overview(entry), "\n".join(summary(entry))):
            self.assertIn(expected, text)
            self.assertNotIn(absent, text)
        return entry["e42"]["motion"]

    def test_pause_reuse_new_round_and_stop(self):
        self.complete(9, 12, flags=TAKEN_OVER)
        self.publish(10, align_frames=42000)
        self.complete(8, 12)
        self.complete(9, 12)
        self.publish(0, align_frames=0, probe=dict(seen=0))
        self.log.status(dict(boot=9, net_boot=2, r5_frame=98, e4=dict(state=7, flags=0, align_frames=2)))
        a = self.archived("闭环接管成功", "正常退出 未确认")
        self.assertTrue(a["flags"] & TAKEN_OVER)
        self.assertEqual(a["probe"]["windows"][0][2], 12)
        self.publish(7, align_frames=20, cal_version=7)
        self.assertFalse(self.log.report["motion"].get("probe"))
        self.complete(8, 13, alignment_exit_ok=1)
        self.archived("正常退出 成功", "闭环接管成功")
        # The entire next alignment occurred between records.
        self.complete(8, 14)
        self.archived("正常退出 未确认", "闭环接管成功")

    def test_fault_latch_after_disconnect(self):
        self.complete(11, 0, first_flags=TAKEN_OVER, first_reason=14, first_state=9,
                      first_detail=0, first_sample=0)
        self.publish(0, first_flags=0, first_reason=0, align_frames=42000, angle_switched=0)
        self.publish(1, first_flags=0, first_reason=0, align_frames=0)
        a = self.archived("闭环接管成功", "正常退出 未确认")
        self.assertEqual((a["first_state"],a["first_reason"],a["first_detail"],a["first_flags"]),
                         (9,14,0,TAKEN_OVER))

    def test_failure_is_not_completion(self):
        self.publish(11, first_state=7, first_reason=18, first_detail=29, first_sample=7,
                     align_frames=40231, probe=dict(seen=63, error=9, windows=[[0, 9, 1, 2]]*6))
        self.publish(0, align_frames=0, first_reason=0, probe=dict(seen=0))
        self.archived("跨位置校验", "闭环接管成功")

    def test_badges(self):
        current = p.config_for(dict(build_id=p.E4_BUILD, e4_schema=10))
        for commit, cfg, name, allowed in (
            (p.ALIGNMENT_FIRMWARE, current, "app28", True),
            (p.APP27B, p.APP27B_CONFIG, "app27b", False),
            (p.APP27B, current, "E4 配套未核实", False),
            (p.ALIGNMENT_FIRMWARE, p.APP27B_CONFIG, "E4 配套未核实", False),
            (p.APP27, p.APP27_CONFIG, "app27（中间版）", False),
            (p.APP27, current, "E4 配套未核实", False),
            (p.ALIGNMENT_FIRMWARE, p.APP27_CONFIG, "E4 配套未核实", False),
            (p.APP26, p.APP26_CONFIG, "app26", False),
            (p.APP26, current, "E4 配套未核实", False),
            (p.ALIGNMENT_FIRMWARE, p.APP26_CONFIG, "E4 配套未核实", False),
            (p.APP25B, p.APP25B_CONFIG, "app25b", False),
            (p.APP25B, current, "E4 配套未核实", False),
            (p.ALIGNMENT_FIRMWARE, p.APP25B_CONFIG, "E4 配套未核实", False),
            (p.APP25, p.APP25_CONFIG, "app25（中间版）", False),
            (p.APP24B, p.APP24_CONFIG, "app24b", False),
            (p.APP24, p.APP24_CONFIG, "app24（中间版）", False),
            (p.APP23, p.APP23_CONFIG, "app23", False),
            (p.APP22, p.APP22_CONFIG, "app22", True),
            ("1"*40, current, "E4 未知版本", False),
            (p.APP24B, current, "E4 配套未核实", False),
        ):
            wire = Wire(cfg)
            wire.commit = commit
            info = wire.version()
            if commit == p.APP23:
                info.update(e4_schema=9, e4_abi=0x45340009, application_id=p.APP23_ID)
            self.assertEqual(p.build_label(info), name)
            self.assertEqual(p.power_ready(info), allowed)
            for broken in (dict(a53_commit="0"*40), dict(pl_interface_id=0),
                           dict(params="0"*64), dict(trip_ready=False)):
                self.assertEqual(p.build_label(info | broken), "E4 配套未核实")
                self.assertFalse(p.power_ready(info | broken))
