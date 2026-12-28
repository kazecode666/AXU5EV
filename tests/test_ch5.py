"""Simulated E4 PC observations only. No field data, device or transport."""
from decimal import Decimal
import json
from pathlib import Path
import sys
import unittest
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.motor_control_studio.ch5 import DCIN, P3, fit, quantize, valid_zero_load
from scripts.motor_control_studio.ch5_store import load_calibration, save_calibration
from scripts.motor_control_studio.ch5_window import stable_window, stats
from scripts.motor_control_studio.parameters import E4_APP, E4_BUILD, E4_PL, config_for


PAIRS = [["12.5", "4196.25"], ["37.5", "12388.25"], ["46.875", "15460.25"]]
REVIEW = dict(source="模拟", meter="模拟表", accuracy="±0.01 V", tolerance_v="0.05",
              uncertainty_v="0.01", basis="仅供离线测试", reviewed=True)


def device():
    cfg = config_for({"build_id": E4_BUILD})
    c = cfg["values"]
    return dict(boot=1, net_boot=2, build_id=E4_BUILD, application_id=E4_APP, pl_interface_id=E4_PL,
                e4_schema=6, e4_abi=0x45340006, a53_commit="a"*40, r5_commit="a"*40, firmware_commit="a"*40,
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
    def test_feedback_phase_sum_is_diagnostic_only(self):
        s = dict(current_valid=True, reference_permitted=False)
        self.assertTrue(valid_zero_load(s))
        for value in (0, .100, .101, -.101, .2, -.2):
            self.assertTrue(valid_zero_load(dict(s, current_sum_a=value)))
        for invalid in (dict(current_valid=False), dict(reference_permitted=True)):
            self.assertFalse(valid_zero_load(dict(s, **invalid)))
        points = [stable_window([dict(sample(10*i+j, n+int(j == 3)), **s, current_sum_a=(-1)**j*.2)
                                 for j in range(4)], device(), record="模拟")
                  for i, n in enumerate((4196, 12388, 15460))]
        self.assertEqual([w["mean"] for w in points], [pair[1] for pair in PAIRS])
        self.assertFalse(fit(PAIRS, False, **REVIEW, windows=points)["eligible"])
        for point in points:
            point["meter_range"] = "200"
        self.assertTrue(fit(PAIRS, False, **REVIEW, windows=points)["eligible"])

    def test_automatic_selection_uses_only_latest_stable_segment(self):
        def latest(rows):
            return stable_window(rows, device(), record="模拟")
        rows = [sample(i, n) for i, n in enumerate((100, 200, 300, 301, 302, 303, 303, 303))]
        w = latest(rows)
        self.assertEqual((w["first_tick"], w["n"], w["mean"]), (rows[5]["tick"], 3, "303"))
        a, b, c = sample(0, 10), sample(1, 11), sample(2, 11)
        for bad in ([a], [a, a], [a, b, None], [a, b, sample(5, 10)], [a, b, sample(2, 500)],
                    rows[2:6], [a, b, sample(1, 10)], [a, b, dict(c, e4_events="中断")],
                    [a, b, dict(c, current_valid=False)], [a, b, sample(2, 32767)],
                    [a, b, dict(c, valid_mask=7)], [a, b, dict(c, cal_samples=1023)]):
            with self.assertRaises(ValueError):
                latest(bad)
        self.assertEqual(latest([a, None, b, c])["first_tick"], b["tick"])
        self.assertEqual(latest([dict(a, current_valid=False), b, c])["first_tick"], b["tick"])
        # A deliberate cursor interval remains inspectable outside the automatic noise band.
        self.assertEqual(interval([a, sample(1, 20)])["peak_to_peak"], 10)

    def test_p3_requires_confirmed_relay_only_and_contact_drop(self):
        def connected(i, n):
            s = sample(i, n)
            e = s["e4"]
            e.update(flags=e["flags"] | 32768 | 32 | 64, target=1, drive_status=161)
            return s
        def capture(rows):
            return stable_window(rows, device(), record="模拟", measurement=P3, meter_range="200")
        for key, bit in (("flags", 32768), ("flags", 32), ("flags", 64), ("target", 1),
                         ("drive_status", 1), ("drive_status", 2), ("drive_status", 8)):
            rows = [connected(0, 11), connected(1, 12)]
            for row in rows:
                row["e4"][key] ^= bit
            with self.assertRaises(ValueError):
                capture(rows)
        with self.assertRaises(ValueError):
            capture([sample(0, 11), sample(1, 12)])
        points = [capture([connected(10*i+j, n+int(j == 3)) for j in range(4)])
                  for i, n in enumerate((4196, 12388, 15460))]
        def result(drop, measurement=P3):
            return fit(PAIRS, False, **REVIEW, windows=points, measurement=measurement, contact_drop_v=drop)
        self.assertTrue(result(".04")["eligible"])
        for drop in ("", "-.01", ".041"):
            self.assertIn("触点压降", str(result(drop)["reasons"]))
        self.assertFalse(result("", DCIN)["eligible"])
        points[1] = windows()[1]
        self.assertFalse(result(".04")["eligible"])

        # Simulate the three intended meter levels with discrete ADC codes.
        codes = ((7964, 7964, 7965), (11896, 11897), (15828, 15829, 15829))
        points = [capture([connected(10*i+j, n) for j, n in enumerate(row)]) for i, row in enumerate(codes)]
        pairs = [[u, w["mean"]] for u, w in zip(("24", "36", "48"), points)]
        checked = fit(pairs, False, **REVIEW, windows=points, measurement=P3, contact_drop_v=".03")
        self.assertTrue(checked["eligible"])
        self.assertEqual((checked["gain_q24"], checked["bias_q16"]), (51200, 100 << 16))

    def test_measured_gain_and_corrupt_record_recovery(self):
        root = Path(__file__).resolve().parents[1] / ".runtime/e4/review111r2" / uuid4().hex
        def result(chain, codes, check="48"):
            pairs = [[u, str(n)] for u, n in zip(("24", "36", check), codes)]
            points = [dict(interval([sample(10*i+j, n) for j in range(3)]),
                           chain=chain, meter=REVIEW["meter"], voltage_v=pairs[i][0]) for i, n in enumerate(codes)]
            return fit(pairs, False, **REVIEW, windows=points, chain=chain)

        a = result("A", (7864, 11796, 15729))
        self.assertTrue(a["eligible"], a["reasons"])
        self.assertEqual((a["gain_q24"], a["bias_q16"]), (51202, 0))
        self.assertEqual(Decimal(a["b"]), 0)
        self.assertAlmostEqual(float(a["fit_check"]["error_v"]), .003051881994)
        self.assertAlmostEqual(float(a["quantized_check"]["error_v"]), .002973675728)
        b = result("B", (7865, 11798, 15731))
        self.assertTrue(b["eligible"], b["reasons"])
        self.assertEqual((b["gain_q24"], b["bias_q16"]), (51189, -65536))
        excessive = result("A", (7864, 11796, 15729), "48.05")
        self.assertFalse(excessive["eligible"])
        with self.assertRaises(ValueError):
            save_calibration(root, excessive, device(), "A")
        first = save_calibration(root, a, device(), "A")
        second = save_calibration(root, b, device(), "B")
        self.assertEqual(load_calibration(root, device(), "B")["gain_q24"], 51189)
        self.assertFalse(list(first.parent.glob("*.tmp")))
        second.write_text("{", encoding="utf8")
        restored = load_calibration(root, dict(device(), boot=9), "A")
        self.assertEqual(restored["record_file"], first.name)
        self.assertEqual(restored["skipped_files"], [second.name])
        self.assertEqual(restored["gain_q24"], 51202)
        self.assertFalse(restored["reviewed"] or restored["eligible"])
        with self.assertRaisesRegex(ValueError, "已跳过损坏记录"):
            load_calibration(root, device(), "B")

    def test_only_matching_measurements_can_be_reused_without_permission(self):
        root = Path(__file__).resolve().parents[1] / ".runtime/e4/review111" / uuid4().hex
        chain = "模拟驱动板 A / AN706 ±5 V"
        points = [dict(w, voltage_v=row[0], meter=REVIEW["meter"], chain=chain) for w, row in zip(windows(), PAIRS)]
        result = fit(PAIRS, False, **REVIEW, windows=points, chain=chain)
        with self.assertRaises(ValueError):
            save_calibration(root, dict(result, reviewed=False), device(), chain)
        path = save_calibration(root, result, device(), chain)
        reloaded = load_calibration(root, dict(device(), boot=3, net_boot=4), chain)
        self.assertEqual(reloaded["pairs"], PAIRS)
        self.assertEqual(reloaded["gain_q24"], result["gain_q24"])
        self.assertFalse(reloaded["reviewed"])
        self.assertFalse(reloaded["eligible"])
        other = dict(device(), a53_commit="b"*40, r5_commit="b"*40, firmware_commit="b"*40)
        for identity, name in ((device(), "B"), (other, chain), (dict(device(), params="old"), chain),
                               (dict(device(), e4_abi=0x45340004), chain), (dict(device(), pl_hash=0), chain),
                               (dict(device(), u_q24=51300), chain), (dict(device(), r5_commit="b"*40), chain)):
            with self.assertRaises(ValueError):
                load_calibration(root, identity, name)
        original = path.read_bytes()
        for key in ("sigma", "cal_version", "active_versions", "fluctuation_v", "measurement", "voltage_v"):
            data = json.loads(original)
            data["result"]["windows"][1].pop(key)
            path.write_text(json.dumps(data), encoding="utf8")
            with self.assertRaises(ValueError):
                load_calibration(root, device(), chain)
        data = json.loads(original)
        data["result"]["gain_q24"] += 1
        path.write_text(json.dumps(data), encoding="utf8")
        with self.assertRaises(ValueError):
            load_calibration(root, device(), chain)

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

    def test_measured_gain_retains_both_residuals(self):
        rows = [PAIRS[0], ["37.51", "12388.25"], PAIRS[2]]
        result = fit(rows, False, **REVIEW, windows=windows())
        self.assertTrue(result["eligible"], result["reasons"])
        self.assertEqual((result["gain_q24"], result["nominal_q24"]), (51220, 51200))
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
        tiny = fit([["0", "0"], ["0.000001", "100"]], True, "")
        self.assertIn("量化增益 G24 必须为正", tiny["reasons"])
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
        a["e4"]["bus_gain_q24"] = 51202
        b["e4"]["bus_gain_q24"] = 51200
        with self.assertRaises(ValueError):
            interval([a, b])
        b["e4"]["bus_gain_q24"] = 51202
        self.assertEqual(interval([a, b])["bus_gain_q24"], 51202)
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
