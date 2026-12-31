"""E4-4B record integrity, replay and short-window recovery. Local files only."""
import csv
import json
import math
from pathlib import Path
import unittest
from uuid import uuid4

from scripts.motor_control_client import MotorControlClient, RequestError
from scripts.motor_control_studio.experiments import compare_files
from scripts.motor_control_studio.archive import discover, reserve, write_manifest
from scripts.motor_control_studio.fault_capture import fault_snapshot
from scripts.motor_control_studio.library import recover_trace
from scripts.motor_control_studio.record_view import applied_text
from scripts.motor_control_studio.telemetry import (
    SERIES, E4_PANELS, Timeline, TrendCsv, display_value, export_csv, first_peak_q24, load_record,
)
from scripts.motor_control_studio.trend_reader import PageStart, read_page


class Records(unittest.TestCase):
    def setUp(self):
        self.root = Path(".runtime/e4/review115/records").absolute() / uuid4().hex
        self.root.mkdir(parents=True)
        self.identity = dict(boot=11, net_boot=12, params="x", firmware_commit="f"*40)
        self.info = dict(channel_mask=31, schema=1, count=2, capture_id=36, pl_ticks_hz=50000000,
                         trigger_id=500, trigger_tick=5000, trigger_revision=41, triggered=True,
                         active=False, missed=1, ended_early=True, control_missing=1)
        # CH1/2/3 use ±raw around the same 1024-count bias. The 4th gain stays positive.
        self.row = dict(sample_id=500, tick=5000, groups=15, reference_permitted=True, adc_schema=2,
                        adc_lanes=[dict(raw=1024+n) for n in (1, -7, 13, 27, 2000)], current_valid=True,
                        raw_valid=True, valid_mask=47, active_enable=7, position_valid=False, speed_valid=False,
                        ia_a=-58182/2**24, ib_a=407274/2**24, ic_a=-756366/2**24, idc_a=1570914/2**24,
                        current_sum_a=-407274/2**24, adopted_mode=5, adopted_revision=41, mode=5,
                        p0_valid=True, pwm_receipt=True, stage_readback=15, control_state=9,
                        ud_raw_v=-.25, uq_raw_v=.5, ud_v=-.25, uq_v=.5, ud_ref_v=-.25, uq_ref_v=.5,
                        fixed_angle=True, adopted_ud_v=-.25, adopted_uq_v=.5, adopted_angle_rad=-.125,
                        duty_u_q30=1 << 29, duty_v_q30=1 << 29, duty_w_q30=1 << 29)

    def test_window_span_uses_record_clock_and_counts_complete_frames(self):
        from scripts.motor_control_studio.panels import window_profile, window_span, armed_window
        info = dict(self.info, pl_ticks_hz=25_000_000, trigger_tick=1)
        a = dict(self.row, tick=2**64 - 50_000, position_valid=True, speed_valid=True, valid_mask=31)
        b = dict(a, tick=25_000, groups=2)
        self.assertEqual(window_profile(info, [a, b]), f"10 kHz · 启动 · 完整帧 1/2 · 3 ms · PL tick {a['tick']}–{b['tick']}")
        self.assertEqual(window_span(info, [a]), "0 ms")
        self.assertEqual(window_span(info, []), "跨度未知")
        self.assertFalse(armed_window(info))
        info.update(count=0, active=True, triggered=False, ended_early=False)
        self.assertEqual(armed_window(info), "已就绪，等待启动")
        self.assertEqual(armed_window(dict(info, update_trigger=True)), "已就绪，等待新给定生效")

    def test_voltage_and_polarity_round_trip(self):
        for flat in (False, True):
            file = self.root / f"给定{flat}.csv"
            writer = TrendCsv(file, flat_adc=flat, e4=True)
            writer.append(dict(self.row, e4=dict(step=0, target=7, state=10), r5_frame=50))
            writer.close()
            rows, following = read_page(file, PageStart())
            self.assertIsNone(following)
            row = rows[0][1]
            for line in SERIES:
                if line[1] in ("ia_a", "ib_a", "ic_a", "idc_a", "ud_ref_v", "uq_ref_v"):
                    self.assertEqual(display_value(row, line), self.row[line[1]])
            self.assertEqual([display_value(row, line) for line in E4_PANELS[0][2]], [9, 0, 7, 7, 1])
            self.assertIn("ud_ref -0.25 V", applied_text(row))
            self.assertIn("试验角 -0.125 rad", applied_text(row))
            self.assertNotIn("Apeak", applied_text(row))
            self.assertEqual(self.row["adc_lanes"], row["adc_lanes"])

    def test_position_p_output_and_slew_are_separate(self):
        path = self.root / "位置.csv"
        writer = TrendCsv(path, e4=True)
        writer.append(dict(self.row, mode=3, adopted_mode=3, position_valid=True, speed_valid=True,
                           position_loop_speed_ref_mm_s=-20., speed_ref_mm_s=-.01, speed_mm_s=0.))
        writer.close()
        rows, _ = read_page(path, PageStart())
        sample = rows[0][1]
        for key, expected in (("position_loop_speed_ref_mm_s", -20.), ("speed_ref_mm_s", -.01), ("speed_mm_s", 0.)):
            line = next(item for item in SERIES if item[1] == key)
            self.assertEqual(display_value(sample, line), expected)

    def test_gap_and_missing_ps(self):
        path = self.root / "采集.ndjson"
        veto = dict(self.row, sample_id=1500, tick=15000, groups=2, pwm_receipt=False,
                    stage_readback=None, control_state=None, p0_valid=False)
        for key in tuple(veto):
            if key.startswith(("adopted_", "duty_", "ud_", "uq_")) or key in ("stage_readback", "control_state"):
                veto.pop(key)
        path.write_text("".join(json.dumps(o)+"\n" for o in ({"capture": self.info}, self.row, veto)))
        info, records = load_record(path)
        line = Timeline(gap=.00015)
        for row in records:
            line.append(row)
        self.assertIsNone(line.rows[1][1])
        self.assertEqual(len(line.rows), 3)
        for _, _, series in compare_files([("A", path), ("B", path)], "ia_a"):
            self.assertEqual(len(series), 3)
            self.assertTrue(math.isnan(series[1]))
            self.assertEqual(series[0], series[2])
        output = self.root / "采集.csv"
        export_csv(output, info, records, flat_adc=True)
        with output.open(encoding="utf-8-sig") as stream:
            reader = csv.DictReader(stream)
            first, last = list(reader)
            self.assertEqual(len(set(reader.fieldnames)), len(reader.fieldnames))
        self.assertEqual(first["adc_ch1_raw [count]"], "1025")
        self.assertEqual((first["duty_u"], first["ud_ref_v"], first["adopted_revision"]), ("0.5", "-0.25", "41"))
        self.assertEqual((last["duty_u"], last["adopted_revision"], last["ud_raw_v"]), ("", "", ""))
        self.assertEqual(last["elapsed_s"], "0.0002")

    def test_fault_identity_and_expired_slot(self):
        latch = dict(first_reason=13, first_sample=500, first_phase=1, first_signed_q24=-150000000,
                     first_peak_q24=150000000, first_current_valid=1)
        reply = dict(self.identity, e4=latch, sample=dict(self.row, groups=2, tick=None))
        packet = fault_snapshot(reply, self.identity)
        self.assertEqual(first_peak_q24(packet["latch"]), 150000000)
        self.assertEqual(packet["sample"]["adc_lanes"][1], dict(raw=1017))
        for key in ("duty_u_q30", "ud_ref_v", "ud_raw_v", "adopted_revision", "tick", "encoder_angle_rad",
                    "adopted_ud_v", "adopted_angle_rad", "pwm_receipt", "p0_valid", "reference_permitted"):
            self.assertIsNone(packet["sample"][key])
        for mismatch in (dict(net_boot=13), dict(e4=dict(latch, first_sample=1000))):
            with self.assertRaises(ValueError):
                fault_snapshot(dict(reply, **mismatch), self.identity)

    def test_partial_transfer_and_reconnection(self):
        header = dict(time="2026-12-29", snapshot=None, device=self.identity, events=[])
        path, data = reserve(self.root, "01_电流", "阶跃", "Trace", header)
        data.update(state="待下载", capture_id=36, trigger_tick=5000)
        write_manifest(path.parent, data)
        client = MotorControlClient.__new__(MotorControlClient)
        client.request = lambda verb, *args: self.info if not args else dict(
            records=[self.row], index=1, next_index=2, capture_id=36)
        with self.assertRaisesRegex(RequestError, "传输序号"):
            list(client.download_steps(path))
        self.assertFalse(path.exists())
        self.assertTrue(path.with_name(path.name + ".partial").exists())
        def recover(identity):
            return recover_trace(self.root, identity, self.info, "01_电流", "续传", "2026-12-29")[0]
        self.assertEqual(recover(self.identity), path)
        self.assertNotEqual(recover(dict(self.identity, boot=13)), path)
        data.update(state="已保存", file=[111, 222])
        write_manifest(path.parent, data)
        restored = discover(self.root)[0][str(path)]
        self.assertNotIn("file", restored)
        self.assertEqual(restored["state"], "缺少原始数据")
        self.assertEqual(recover(self.identity), path)


if __name__ == "__main__":
    unittest.main()
