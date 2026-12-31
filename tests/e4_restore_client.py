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
settings.setValue("experimentRoot", str(root/"records"))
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


try:
    w.connect_button.click()
    w.worker.event.connect(capture)
    until(lambda: w.control and w.latest and w.worker)
    w.e4.deck.pick(Mode.SPEED)
    show(sp)
    assert not sp.ready and not sp.pending and not pos.pending and not traffic
    if case == "seed":
        enter(sp, "kp_asr", "0.031")
        click(sp.apply)
        assert "待" in sp.note and not sp.pending and not count()
    if case == "restore":
        w.begin_trend(root/"restore.csv")
    feedback()
    if case == "seed":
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
        enter(sp, "ki_asr", "0.299999", True)
        enter(sp, "iq_int_limit", ".7")
        click(sp.apply)
        assert "拒绝" in sp.note and count() == [34, 35]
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
