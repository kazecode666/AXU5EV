"""A missed alignment start must not turn a new failure into takeover."""
import json
import unittest

import test_e4_r3
import test_e4_studio
from scripts.motor_control_studio.diagnostic_values import TAKEN_OVER
from scripts.motor_control_studio.e42_recording import summary


def history():
    case = test_e4_r3.History()
    case.setUp()
    case.frame = 0xfffffffc
    case.complete(9, 0xffffffff, flags=TAKEN_OVER, alignment_exit_ok=1)
    case.publish(0, align_frames=0, probe=dict(seen=0))
    case.log.observe("error", "offline gap")
    case.publish(1)
    case.frame = -1
    return case


class Rounds(unittest.TestCase):
    def test_missed_start(self):
        for version in (7, 8):
            case = history()
            case.publish(11, first_state=7, first_reason=13, first_sample=0,
                         align_frames=100, cal_version=version, probe=dict(seen=0))
            m = case.archived("实测相电流超限", "闭环接管成功")
            self.assertEqual(m["align_frames"], 100)
            self.assertFalse(m.get("angle_switched") or m.get("alignment_exit_ok"))
            self.assertEqual(m["probe"], {"seen": 0})
            self.assertTrue(case.log.report["prior_rounds"][0]["motion"]["flags"] & TAKEN_OVER)
            case.publish(0, align_frames=0, first_reason=0)
            case.publish(11, first_state=7, first_reason=18, first_detail=29,
                         first_sample=1, align_frames=40311, cal_version=version, probe=dict(seen=63, error=9))
            case.archived("跨位置校验", "实测相电流超限")
            self.assertEqual(case.log.report["first_fault"]["first_sample"], 1)
            self.assertEqual(len([e for e in case.log.report["events"] if e["kind"]=="first_fault"]), 2)
            case.publish(7, align_frames=5)
            self.assertFalse(case.log.report["motion"].get("first_reason"))
            self.assertFalse(case.log.report["first_fault"])

    def test_lean(self):
        case = history()
        for phase in (1, 8, 9, 10, 8):
            case.publish(phase)
        case.archived("闭环接管成功", "校验结果未知")
        case.publish(11, first_state=7, first_reason=13, first_sample=55)
        m = case.log.report["motion"]
        self.assertFalse(m.get("angle_switched") or m.get("probe") or m.get("flags") & TAKEN_OVER)

    def test_offscreen_reopen(self):
        test_e4_studio.E4Studio.setUpClass()
        ui = test_e4_studio.E4Studio()
        ui._testMethodName = self._testMethodName
        self.addCleanup(ui.doCleanups)
        w, _ = ui.setup_ui(False)
        for version in (7, 8):
            case = history()
            case.publish(11, first_state=7, first_reason=13, first_sample=0, align_frames=100,
                         cal_version=version, **({"probe": {"seen": 0}} if version == 8 else {}))
            entry = dict(e42=case.log.report, name="offline", time="", source="PC 趋势",
                         device=dict(e4_schema=10))
            if version == 8:
                entry["snapshot"] = {"设备回读": entry.pop("device")}
                entry["e42"]["motion"].pop("probe")
            path = ui.root / f"round-{version}.json"
            path.write_text(json.dumps(entry, ensure_ascii=False), encoding="utf8")
            loaded = json.loads(path.read_bytes())
            w.experiments.show_overview(str(path), loaded)
            export = path.with_suffix(".txt")
            export.write_text("\n".join(summary(loaded)), encoding="utf8")
            for text in (w.experiments.overview.toPlainText(), export.read_text(encoding="utf8")):
                self.assertIn("实测相电流超限", text)
                self.assertIn("四方向微动", text)
                self.assertIn("校验 2  未知", text)
                self.assertNotIn("闭环接管成功", text)
                self.assertNotIn("P0 v5", text)
