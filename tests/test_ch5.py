"""Simulated E4 PC observations only. No field data, device or transport."""
from decimal import Decimal
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.motor_control_studio.ch5 import fit, quantize
from scripts.motor_control_studio.ch5_window import stats
from scripts.motor_control_studio.parameters import E4_APP, E4_BUILD, E4_PL, config_for


PAIRS = [["12.5", "4196.25"], ["37.5", "12388.25"], ["46.875", "15460.25"]]
REVIEW = dict(source="模拟", meter="模拟表", accuracy="±0.01 V", tolerance_v="0.05",
              uncertainty_v="0.01", basis="仅供离线测试", reviewed=True)


def device():
    cfg = config_for({"build_id": E4_BUILD})
    c = cfg["values"]
    return dict(boot=1, net_boot=2, build_id=E4_BUILD, application_id=E4_APP, pl_interface_id=E4_PL,
                e4_schema=4, e4_abi=0x45340004, a53_commit="a"*40, r5_commit="a"*40, firmware_commit="a"*40,
                params=cfg["fingerprint"], pl_hash=cfg["pl_hash"], protection_record="",
                **{k: c[k] for k in ("u_q24", "i_trip", "v_trip", "v_margin", "trip_ready",
                                     "trip_q24", "protection_source")})


def sample(i, n):
    return dict(tick=i*5_000_000, sample_id=i*500_000 % 2**32, adc_schema=2, raw_valid=True,
                active_enable=7, measurement_fault=8, qep_feedback_epoch=1,
                adc_lanes=[dict(raw=x, active_version=ver, sample_version=ver, bias_q16=0)
                           for x, ver in zip((1, -2, 1, 0, n), (2, 2, 2, 1, 0))],
                e4=dict(state=1, flags=12803, first_reason=0, drive_status=160, target=0,
                        reset_epoch=0, cal_version=2, bus_pending=0, bus_version=0))


def interval(rows, identity=None):
    return stats(rows, device() if identity is None else identity, record="模拟-01", supply="模拟",
                 meter_range="200", fluctuation_v="0.01")


def windows(first=4196):
    return [interval([sample(10*i+j, n+int(j == 3)) for j in range(4)])
            for i, n in enumerate((first, 12388, 15460))]


class Ch5(unittest.TestCase):
    def test_two_point_preview_then_independent_verification(self):
        for rows in (PAIRS[:2], PAIRS[:2] + [["", ""]]):
            preview = fit(rows, False, **REVIEW, windows=windows()[:2])
            self.assertFalse(preview["eligible"])
            self.assertIn("待独立复核", preview["reasons"])
            self.assertIsNone(preview["fit_check"])
        points = windows()
        result = fit(PAIRS, False, **REVIEW, windows=points)
        self.assertTrue(result["eligible"], result["reasons"])
        self.assertEqual((result["b"], result["bias_q16"], result["gain_q24"]), ("100.25", 6569984, 51200))
        self.assertEqual(result["nominal_g"], "0.0030517578125")
        for name in ("fit_check", "quantized_check"):
            check = result[name]
            self.assertEqual(Decimal(check["predicted_v"]), Decimal("46.875"))
            for key in ("error_v", "abs_error_v", "relative_pct"):
                self.assertEqual(Decimal(check[key]), 0)
        points[0]["record"] = "改动"
        self.assertEqual(json.loads(json.dumps(result))["windows"][0]["record"], "模拟-01")

    def test_mismatched_gain_retains_both_residuals(self):
        rows = [PAIRS[0], ["37.51", "12388.25"], PAIRS[2]]
        result = fit(rows, False, **REVIEW, windows=windows())
        self.assertFalse(result["eligible"])
        self.assertEqual((result["gain_q24"], result["nominal_q24"]), (51220, 51200))
        self.assertIn("增益不匹配", str(result["reasons"]))
        self.assertEqual(Decimal(result["fit_check"]["error_v"]), Decimal(".01375"))
        self.assertAlmostEqual(float(result["quantized_check"]["error_v"]), .01331060537268)
        self.assertGreater(Decimal(result["quantized_check"]["relative_pct"]), 0)

    def test_zero_polarity_duplicate_clipping_and_quantization(self):
        zero = [["0", "100.25"]] + PAIRS[1:]
        self.assertTrue(fit(zero, True, **REVIEW, windows=windows(100))["eligible"])
        for rows, flag in ((zero, False), (PAIRS, True), ([PAIRS[0]]*2, False)):
            with self.assertRaises(ValueError):
                fit(rows, flag, "")
        for n in ("-32768", "32767", "NaN", "Infinity", "13333", "12388.25"):
            with self.assertRaises(ValueError):
                fit([["12.5", n], PAIRS[1]], False, "")
        for i in (-3, -2, 2, 3):
            self.assertEqual(quantize((Decimal(i) + Decimal(".5")) / 65536, 16), i + i % 2)
        result = fit([["1", "1"], ["25", "1.001"], PAIRS[2]], False, "")
        self.assertIn("定点系数越界", result["reasons"])
        self.assertIsNotNone(result["fit_check"])
        self.assertIsNone(result["quantized_check"])

    def test_rejected_third_point_never_refits(self):
        for pair, why in ((PAIRS[1], "重复"), (["46", "32767"], "削顶"), (["50.01", "15460.25"], "工作区"),
                          (["46.92", "15460.25"], "不确定度超出"), (["48", "15460.25"], "压差粗筛")):
            result = fit(PAIRS[:2]+[pair], False, **REVIEW, windows=windows())
            self.assertFalse(result["eligible"])
            self.assertIn(why, str(result["reasons"]))
            self.assertEqual((result["bias_q16"], result["gain_q24"]), (6569984, 51200))
        check = fit(PAIRS[:2]+[["46.92", "15460.25"]], False, "")["fit_check"]
        self.assertEqual(Decimal(check["error_v"]), Decimal("-.045"))
        self.assertEqual(Decimal(check["abs_error_v"]), Decimal(".045"))

    def test_missing_or_inconsistent_evidence(self):
        for key in REVIEW:
            result = fit(PAIRS, False, **dict(REVIEW, **{key: ""}), windows=windows())
            self.assertFalse(result["eligible"], key)
        self.assertFalse(fit(PAIRS, False, **REVIEW)["eligible"])
        for changes, why in ((dict(first_tick=0), "重叠"), (dict(mean="2"), "均值不符"),
                             (dict(meter_range="20"), "量程"), (dict(fluctuation_v="30"), "间距"),
                             (dict(supply=""), "供电"), (dict(params="old"), "配套")):
            points = windows()
            points[1].update(changes)
            result = fit(PAIRS, False, **REVIEW, windows=points)
            self.assertFalse(result["eligible"])
            self.assertIn(why, str(result["reasons"]))

    def test_observed_statistics(self):
        a, b = sample(8589, -3), sample(8590, -1)  # sample_id wraps during normal PC polling
        result = interval([a, a, b])
        self.assertEqual(result["reasons"], [])
        self.assertEqual((result["n"], result["duplicates"], result["observed"]), (2, 1, 2))
        self.assertEqual((result["minimum"], result["maximum"], result["mean"]), (-3, -1, "-2"))
        self.assertEqual((result["sigma"], result["peak_to_peak"], result["valid_rate"]), (1, 2, 1))
        result = interval([a, b, sample(8591, 32767), dict(sample(8592, 1), raw_valid=False)])
        self.assertEqual((result["clipped"], result["valid_rate"], result["mean"]), (1, .5, "-2"))
        self.assertTrue(result["reasons"])
        self.assertIsNone(interval([sample(1, -32768)])["mean"])
        self.assertIn("启动编号未知", interval([a, b], {})["reasons"])

    def test_interruptions_split_intervals(self):
        a, b = sample(0, 10), sample(1, 11)
        for bad in (None, sample(0, 11), sample(4, 11), dict(b, sample_id=50), dict(b, boot=5),
                    dict(b, e4_events="采样中断"), dict(b, e4=dict(b["e4"], first_reason=20)),
                    dict(b, e4=dict(b["e4"], bus_version=5)), dict(b, active_enable=15)):
            with self.assertRaises(ValueError):
                interval([a, bad])
        b["adc_lanes"][4]["sample_version"] += 1
        with self.assertRaises(ValueError):
            interval([a, b])

    def test_invalid_boot_or_incomplete_archive_never_authorizes(self):
        rows = [sample(0, 10), sample(1, 11)]
        for key in ("boot", "net_boot"):
            for bad in (0, -1, 2**32, None, True, "1"):
                self.assertIn("启动编号未知", interval(rows, dict(device(), **{key: bad}))["reasons"])
        for record in (None, {}, dict(params=device()["params"], reasons=[]), "未知"):
            points = windows()
            points[1] = record
            self.assertFalse(fit(PAIRS, False, **REVIEW, windows=points)["eligible"])
        for bad in (None, [None], [dict(rows[0], e4=3)], [dict(rows[1], adc_lanes=[1])]):
            with self.assertRaises(ValueError):
                interval(bad)

    def test_meter_swing_and_independent_zero_boundaries(self):
        zero = [["0", "100.25"]] + PAIRS[1:]
        for span, swing in (("0", "0"), ("1", "1.1"), ("NaN", "0"), ("1", "-0.1")):
            w = stats([sample(0, 100), sample(1, 101)], device(), record="", supply="",
                      meter_range=span, fluctuation_v=swing)
            self.assertTrue(w["reasons"])
        for i, span in ((0, "0.009"), (2, "46.884")):
            points = windows(100)
            points[i]["meter_range"] = span
            result = fit(zero, True, **REVIEW, windows=points)
            self.assertIn("量程", str(result["reasons"]))
            self.assertFalse(result["eligible"])
        points = windows(100)
        points[2]["meter_range"] = "46.885"
        self.assertTrue(fit(zero, True, **REVIEW, windows=points)["eligible"])
        points[0] = interval([sample(0, 100), sample(1, -32768), sample(2, 101)])
        result = fit(zero, True, **REVIEW, windows=points)
        self.assertFalse(result["eligible"])
        self.assertIn("削顶", str(result["reasons"]))


if __name__ == "__main__":
    unittest.main()
