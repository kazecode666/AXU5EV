"""One independent Studio process for test_e4_review. TCP localhost only."""
from pathlib import Path
import json
import sys
from unittest.mock import patch

from test_motor_control_studio import QApplication, QFontDatabase, QSettings, Studio, style, until
from scripts.motor_control_client import Mode
from e4_loop_checks import enter, show
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt

root, port, case = Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
app = QApplication([])
font = Path("C:/Windows/Fonts/msyh.ttc")
if font.is_file():
    QFontDatabase.addApplicationFont(str(font))
style(app)
settings = QSettings(str(root/"isolated.ini"), QSettings.Format.IniFormat)
directory = {"switch":"A", "coldA":"A", "coldB":"B"}.get(case, "records")
settings.setValue("experimentRoot", str(root/directory))
with patch("scripts.motor_control_studio.window.QSettings", return_value=settings):
    w = Studio("127.0.0.1", port, demo_port=port)
w.resize(1720, 1080)
w.show()
sp, pos = w.e4.deck.tuning, w.position_page.tuning
keys = list(sp.inputs)
D = [.03, .15, .6, 1, .1]
initial = [.03, .05, .2, 0, 0]
six = [.013139, .355103, .6, 1, .1]
results = []
traffic = []
unsafe = []


def capture(topic, data):
    if topic == "traffic" and data["verb"] in ("command", "qep-feedback"):
        traffic.append([data["verb"], data["command_args"]])
    if topic == "sample" and ((data.get("stage_readback") or 0) & 6 or data.get("reference_permitted")):
        unsafe.append(data["tick"])


def loops():
    return w.latest["loops"]


def applied(name, speed, position):
    until(lambda: sp.pending is pos.pending is None and [loops()[k] for k in keys] == speed
          and loops()["kp_pos"] == position)
    l = loops()
    assert not l["f"] and not l["speed_active"] and not l["position_active"]
    row = dict(case=name, speed=speed, position=position, speed_status=sp.note, position_status=pos.note)
    row.update({k: l[k] for k in "speed_version position_version speed_request position_request speed_tick position_tick speed_auto position_auto".split()})
    results.append(row)
    print(row, flush=True)


def click(button):
    QTest.mouseClick(button, Qt.LeftButton)


def feedback():
    with patch.object(w.an706_panel, "confirm_for", return_value=True):
        w.an706_panel.enable_qep()
    until(lambda: sp.ready and pos.ready)


def count():
    return [args[0] for verb, args in traffic if verb == "command"]



def recording_cases():
    import csv
    from threading import Event
    from scripts.motor_control_studio import library
    from scripts.motor_control_studio.charts import event_marker
    from scripts.motor_control_studio.experiments import marker_location
    from scripts.motor_control_studio.telemetry import export_trend
    from scripts.motor_control_studio.trend_reader import PageStart, read_page

    def finish(label):
        cap = w.experiments.pc
        until(lambda: cap.count >= 3)
        click(w.session_record)
        until(lambda: not w.library.jobs.pending and w.trend_file is None)
        meta = json.loads((cap.path.parent/"experiment.json").read_bytes())["e42"]
        markers = [m for m in meta["markers"] if m.get("loop")]
        page, _ = read_page(cap.path, PageStart())
        history = [x for _, x in page if x]
        out = root/(label+".csv")
        export_trend(cap.path, out, False)
        with out.open(encoding="utf-8-sig") as f:
            assert [r["e4_events"] for r in csv.DictReader(f)] == [x.get("e4_events", "") for x in history]
        snapshot = meta["initial_loops"]
        summary = dict(case=label, initial_tick=snapshot["tick"], initial_version=snapshot["values"]["speed_version"],
                       first_tick=history[0]["tick"], labels=[x.get("e4_events", "") for x in history],
                       markers=markers)
        print("REVIEW", summary, flush=True)
        results.append(summary)
        return summary

    # Hold the actual storage job inside reserve. Keep Qt and the TCP
    # worker running so the D receipt and the adoption arrive before ready().
    creating, release = Event(), Event()
    reserve = library.reserve
    def delayed(*args):
        creating.set()
        assert release.wait(10)
        return reserve(*args)

    for key, text in (("ki_asr","0.15"), ("iq_int_limit","0.6"), ("amplitude","0.1")):
        enter(sp, key, text)
    click(sp.inputs["assist"])
    with patch.object(library, "reserve", delayed):
        w.start_trend_button.click()
        try:
            assert w.library.busy, (w.start_trend_button.isEnabled(),w.notice.text())
            until(creating.is_set)
            click(sp.apply)
            until(lambda: loops()["speed_version"] == 1 and sp.pending is None)
            assert w.trend_file is None and w.library.busy and [loops()[k] for k in keys] == D
        finally:
            release.set()
        until(lambda: w.trend_file is not None)
    first = finish("during")
    assert first["initial_version"] == 1 and not first["markers"]
    assert not any("速度环 #" in label for label in first["labels"])

    for key, text in (("ki_asr","0.10"), ("iq_int_limit","0.40"), ("amplitude","0")):
        enter(sp, key, text)
    click(sp.inputs["assist"])
    # Dispatch the normal ready callback just after a fresh sample, then
    # submit A via the button before the next PC sample.
    w.start_trend_button.click()
    jobs = w.library.jobs
    jobs.poll.stop()
    job = next(f for f, done, _ in jobs.pending if getattr(done, "__name__", "") == "ready")
    until(job.done)
    last = w.latest["tick"]
    until(lambda: w.latest["tick"] != last)
    jobs.finish()
    assert w.trend_file is not None and w.experiments.pc.count == 0
    click(sp.apply)
    second = finish("after")
    marker, = second["markers"]
    assert second["initial_version"] == 1 and marker["label"] == "速度环 #2"
    assert second["labels"][0].count("速度环 #2") == 1
    assert sum(s.count("速度环 #2") for s in second["labels"]) == 1
    assert marker["label"] in event_marker(second["labels"][0], {})[2]
    assert second["initial_tick"] < marker_location(marker, {})[0] == marker["tick"] <= second["first_tick"]
    assert count() == [34, 34]


try:
    w.connect_button.click()
    w.worker.event.connect(capture)
    until(lambda: w.control and w.latest and w.worker)
    w.e4.deck.pick(Mode.SPEED)
    show(sp)
    assert not sp.ready and not sp.pending and not pos.pending and not traffic
    if case in ("seed", "switch"):
        enter(sp, "kp_asr", "0.031")
        click(sp.apply)
        assert "待" in sp.note and not sp.pending and not count()
    if case == "restore":
        w.begin_trend(root/"restore.csv")
    feedback()
    if case == "record":
        recording_cases()
    elif case in ("seed", "switch"):
        assert not count()
        for k, text, paste in (("kp_asr","0.03",False), ("ki_asr","0.15",True),
                               ("iq_int_limit","0.60",False), ("amplitude","0.10",True)):
            enter(sp, k, text, paste)
        click(sp.inputs["assist"])
        click(sp.apply)
        enter(sp, "kp_asr", "0.03125")
        until(lambda: not sp.pending and loops()["ki_asr"] == .15)
        assert sp.inputs["kp_asr"].lineEdit().text() == "0.03125"
        w.tabs.setCurrentWidget(w.position_page)
        show(pos)
        enter(pos, "kp_pos", "4")
        click(pos.apply)
        applied("D", D, 4)
        assert count() == [34, 35]
        w.tabs.setCurrentWidget(w.live)
        if case == "switch":
            keys_a = sp.key, pos.key
            (root/"B").mkdir()
            with patch("scripts.motor_control_studio.library.QFileDialog.getExistingDirectory",
                       return_value=str(root/"B")):
                w.library.choose_root()
            until(lambda: not w.library.jobs.pending)
            assert count() == [34, 35] and w.library.root == root/"B"
            assert not settings.contains(sp.key) and not settings.contains(pos.key)
            enter(sp, "kp_asr", "0.035")
            click(sp.apply)
            applied("B speed", [.035, *D[1:]], 4)
            w.tabs.setCurrentWidget(w.position_page)
            enter(pos, "kp_pos", "5.5")
            click(pos.apply)
            applied("B both", [.035, *D[1:]], 5.5)
            assert [json.loads(settings.value(k)) for k in keys_a] == [D, [4]]
            assert [json.loads(settings.value(k)) for k in (sp.key, pos.key)] == [[.035, *D[1:]], [5.5]]
            enter(pos, "kp_pos", "4.6")
            w.tabs.setCurrentWidget(w.live)
        enter(sp, "ki_asr", "0.299999", True)
        enter(sp, "iq_int_limit", ".7")
        click(sp.apply)
        assert "拒绝" in sp.note and count() == [34, 35]*(2 if case == "switch" else 1)
        if case == "switch":
            keys_b = sp.key, pos.key

            def saved():
                return [json.loads(settings.value(k)) for k in (*keys_a, *keys_b)]

            expected = [D, [4], [.035, *D[1:]], [5.5]]
            with patch("scripts.motor_control_studio.library.QFileDialog.getExistingDirectory",
                       return_value=str(root/"A")):
                w.library.choose_root()
            until(lambda: not w.library.jobs.pending)
            assert (sp.key, pos.key) == keys_a and saved() == expected
            assert count() == [34, 35, 34, 35]
            w.disconnect_button.click()
            until(lambda: w.worker is None)
            w.connect_button.click()
            w.worker.event.connect(capture)
            until(lambda: w.latest and w.control)
            w.e4.deck.pick(Mode.SPEED)
            feedback()
            applied("B read back in A", [.035, *D[1:]], 5.5)
            shown = [float(sp.actual["kp_asr"].text()), float(pos.actual["kp_pos"].text())]
            actions = [a for a in count() if a in (34, 35)]
            results[-1].update(shown=shown, saved_before=expected, saved_after=saved(), actions=actions)
            print("RECONNECT", json.dumps(results[-1], ensure_ascii=False), flush=True)
            assert shown == [.035, 5.5] and actions == [34, 35, 34, 35]
            assert saved() == expected, saved()
    elif case in ("coldA", "coldB"):
        applied(case, D if case == "coldA" else [.035, *D[1:]], 4 if case == "coldA" else 5.5)
        assert count() == [34, 35] and loops()["speed_auto"] and loops()["position_auto"]
    elif case == "restore":
        applied("cold", D, 4)
        assert count() == [34, 35] and loops()["speed_auto"] and loops()["position_auto"]
        assert not sp.dirty and not pos.dirty
        show(sp)
        app.processEvents()
        assert sp.grab().save(str(root/"restore.png"))
        w.tabs.setCurrentWidget(w.position_page)
        show(pos)
        app.processEvents()
        assert pos.grab().save(str(root/"restore-position.png"))
        w.tabs.setCurrentWidget(w.live)
        enter(sp, "kp_asr", "0.035")
        click(sp.apply)
        applied("Kp only", [.035, *D[1:]], 4)
        w.stop_trend()
        assert count() == [34, 35, 34]
        w.disconnect_button.click()
        until(lambda: w.worker is None)
        before = len(count())
        w.connect_button.click()
        w.worker.event.connect(capture)
        until(lambda: w.latest and w.control)
        w.e4.deck.pick(Mode.SPEED)
        feedback()
        applied("TCP reconnect", [.035, *D[1:]], 4)
        assert len(count()) == before and not loops()["speed_auto"]
        enter(sp, "kp_asr", "0.013139")
        enter(sp, "ki_asr", "0.355103", True)
        click(sp.apply)
        applied("six digits", six, 4)
    elif case == "six":
        applied("cold six", six, 4)
        assert count() == [34, 35]
        click(sp.restore)
        applied("reset speed", initial, 4)
    elif case == "position":
        applied("position only", initial, 4)
        assert count() == [35]
        w.tabs.setCurrentWidget(w.position_page)
        click(pos.restore)
        applied("reset position", initial, 5)
    else:
        applied("both defaults", initial, 5)
        assert count() == []
    assert not unsafe, unsafe
    assert all(a in (4, 34, 35) for a in count())
    (root/(case+".json")).write_text(json.dumps(dict(steps=results, traffic=traffic), ensure_ascii=False), encoding="utf8")
except Exception:
    print("STATE", sp.key, sp.note, sp.status.text(), pos.note, w.notice.text(), traffic, w.latest.get("loops"),
          {k:w.latest.get(k) for k in ("speed_valid","qep_feedback_qualified","stage_readback","mode")},
          (w.latest.get("e4") or {}).get("state"), flush=True)
    raise
finally:
    w.close()
    until(lambda: w.worker is None and not w.library.jobs.pending)
