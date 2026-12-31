"""Exercise app23 with real Qt input, the localhost service, ERT, CSV reader and export."""
import csv
import json
from pathlib import Path

from PySide6.QtCore import Qt, QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QScrollArea

from test_motor_control_studio import Action, until
from scripts.motor_control_studio.telemetry import export_trend


def enter(box, key, text, paste=False):
    edit = box.inputs[key].lineEdit()
    edit.setFocus()
    edit.selectAll()
    if paste:
        QApplication.clipboard().setText(text)
        edit.paste()
    else:
        QTest.keyClicks(edit, text)
    assert edit.text() == text


def show(box):
    area = box.parent()
    while area and not isinstance(area, QScrollArea):
        area = area.parent()
    if area:
        area.ensureWidgetVisible(box, 0, 4)


def speed_checks(test, w, traffic, touch, samples, capture, root):
    box = w.e4.deck.tuning
    show(box)
    mark = len(traffic)
    enter(box, "kp_asr", "0.009876")
    spin = box.inputs["kp_asr"]
    QTest.keyClick(spin, Qt.Key_Up)
    test.assertEqual(spin.lineEdit().text(), "0.010876")
    QTest.keyClick(spin, Qt.Key_Down)
    test.assertEqual(spin.lineEdit().text(), "0.009876")
    edit = box.inputs["kp_asr"].lineEdit()
    mid = edit.rect().center()
    QTest.mousePress(edit, Qt.LeftButton, pos=mid)
    QTest.mouseMove(edit, mid + QPoint(18, 0))
    QTest.mouseRelease(edit, Qt.LeftButton, pos=mid + QPoint(18, 0))
    text = edit.selectedText()
    samples(2)
    test.assertTrue(text)
    test.assertEqual((edit.text(), edit.selectedText()), ("0.009876", text))
    for key, value in (("kp_asr", "0"), ("kp_asr", "nan"), ("ki_asr", "-0.2"), ("iq_int_limit", ".601"),
                       ("amplitude", ".101")):
        field = box.inputs[key].lineEdit()
        saved = field.text()
        enter(box, key, value)
        touch(box.apply)
        test.assertIn("拒绝", box.status.text())
        enter(box, key, saved)
    test.assertFalse(any(x["verb"] == "command" for x in traffic[mark:]))
    enter(box, "iq_int_limit", ".4")
    data = Path(__file__).resolve().parents[1] / "verification/experiment/e4/review120/design.csv"
    cases = [("low", .009876, .024321)]
    with data.open() as stream:
        cases.extend((r["case"] + "-" + r["kg"], float(r["kp"]), float(r["ki"]))
                     for r in csv.DictReader(stream)
                     if r["case"].startswith("T") or r["case"] == "short" and r["kg"] == "1.9")
    initial = w.latest
    result = []
    for name, kp, ki in cases:
        previous = w.latest["loops"]["speed_version"]
        enter(box, "kp_asr", f"{kp:.6f}")
        enter(box, "ki_asr", f"{ki:.6f}", paste=True)
        before = len(traffic)
        touch(box.apply)
        until(lambda: box.pending is None and w.latest["loops"]["speed_version"] == previous + 1)
        samples(1)
        row = w.latest
        loops = row["loops"]
        test.assertEqual([x["action"] for x in traffic[before:] if x["verb"] == "command"], [Action.SPEED_CONFIG])
        test.assertEqual((loops["kp_asr"], loops["ki_asr"], loops["iq_int_limit"]), (kp, ki, .4))
        for key in ("kp_asr", "ki_asr"):
            test.assertEqual(float(box.actual[key].text()), loops[key])
        for key in ("command_revision", "adopted_revision", "adopted_speed_mm_s", "stage_readback", "mode",
                    "alignment_done", "reference_permitted"):
            test.assertEqual(row[key], initial[key], key)
        test.assertEqual(row["e4"]["state"], 9)
        test.assertTrue(loops["speed_active"] and not loops["f"])
        test.assertAlmostEqual(loops["p"], kp * loops["e"], places=12)
        test.assertTrue(loops["dq_match"])
        wire, = [x for x in traffic[before:] if x["action"] == Action.SPEED_CONFIG]
        test.assertEqual(wire["command_args"][1:6], [0, 0, kp, ki, .4])
        result.append(dict(case=name, kp=kp, ki=ki, pc=wire["id"], iq=row["iq_a"], iq_ref=row["iq_ref_a"],
                           p0_version=row["p0_version"], foc_version=row["foc_reference_version"],
                           foc_sample=row["sample_id"], **loops))
    show(box)
    capture(w, root / "gain.png", "速度环 · 5 kg，h=3 · 手动写入及控制拍采用", box, stage="PR120")
    w.charts.choose((15, 16, 17))
    samples(3)
    capture(w, root / "terms.png", "静止编码器回环 · 速度、PI 各项与相对位移", stage="PR120")
    w.e4.deck.plot()
    enter(box, "amplitude", "0.10")
    box.inputs["assist"].click()
    touch(box.apply)
    until(lambda: not box.pending and w.latest["loops"]["assist"])
    test.assertEqual(w.latest["loops"]["f"], 0)
    touch(box.restore)
    until(lambda: not box.pending and w.latest["loops"]["kp_asr"] == .03)
    test.assertEqual([w.latest["loops"][k] for k in box.inputs], [.03, .05, .2, 0, 0])
    return result


def position_checks(test, w, touch, samples, capture, root):
    box = w.position_page.tuning
    show(box)
    enter(box, "kp_pos", "4")
    touch(box.apply)
    until(lambda: not box.pending and w.latest["loops"]["kp_pos"] == 4)
    samples(1)
    test.assertTrue(w.latest["loops"]["position_active"])
    test.assertEqual(w.latest["loops"]["kp_asr"], .03)
    capture(w, root / "position_gain.png", "独立位置环 · 10 ms 控制拍采用 Kp=4", box, stage="PR120")
    touch(box.restore)
    until(lambda: not box.pending and w.latest["loops"]["kp_pos"] == 5)


def recorded(test, evidence, trend, rows, traffic, root):
    out = root / "review.csv"
    export_trend(trend, out, False)
    with out.open(encoding="utf-8-sig") as f:
        exported = list(csv.DictReader(f))
    for event in evidence:
        key = "speed_version", "speed_request", "speed_tick", "speed_sample", "kp_asr", "ki_asr", "iq_int_limit"
        test.assertTrue(any(all(r.get("loops", {}).get(k) == event[k] for k in key) for r in rows))
        test.assertTrue(any(all(r.get("loop_"+k) and float(r["loop_"+k]) == event[k] for k in key)
                            for r in exported))
    test.assertTrue(any(r.get("loops", {}).get("kp_pos") == 4 for r in rows))
    test.assertTrue(any("位置环 #1" in r.get("e4_events", "") for r in rows))
    matched = []
    for mode in (1, 2, 3):
        candidates = [r for r in rows if r.get("adopted_mode") == mode and r.get("iq_a") is not None
                      and r.get("p0_version") == r.get("foc_reference_version") and (
                          abs((r.get("iq_ref_a") or 0) - .30) < 1e-6 if mode == 1 else r["loops"]["dq_match"])]
        test.assertTrue(candidates, mode)
        row = max(candidates, key=lambda r: abs(r["loops"]["q"]))
        loop = row["loops"]
        test.assertEqual(loop["dq_match"], int(mode != 1))
        test.assertEqual(loop["source"], mode if mode != 1 else 0)
        test.assertEqual(loop["reset"], int(mode == 1))
        outrow = next(x for x in exported if int(x["pl_tick [50 MHz ticks]"]) == row["tick"])
        test.assertEqual(int(outrow["loop_dq_match"]), loop["dq_match"])
        test.assertEqual(float(outrow["iq_a [A]"]), row["iq_a"])
        matched.append({**{k: row[k] for k in ("tick", "sample_id", "adopted_mode", "iq_ref_a", "iq_a",
                                               "p0_version", "foc_reference_version")},
                        **{k: loop[k] for k in ("source", "reset", "speed_active", "q", "dq_match")}})
    (root / "dq.json").write_text(json.dumps(matched, indent=2))
    heart = [x["received"] for x in traffic if x["verb"] == "drive-heartbeat"]
    (root / "online.json").write_text(json.dumps(dict(
        events=evidence, rows=len(rows), peak_bytes=max(x["rx_bytes"] for x in traffic),
        heartbeats=len(heart), gaps=[round(b-a, 5) for a, b in zip(heart, heart[1:])]), indent=2))
    print("PASS Qt keyboard + paste, dual config, same-tick readback, record and export", len(evidence))
