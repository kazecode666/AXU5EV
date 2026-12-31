"""Use the same 018 trend for all UI actions. No board, no original-directory writes."""
import json
from pathlib import Path
import sys
from unittest.mock import Mock

import numpy as np
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QDoubleSpinBox, QInputDialog
from refresh import window, until
from scripts.motor_control_studio.trend_reader import locate_tick
from scripts.motor_control_studio.telemetry import display_value


def run(source, root):
    root.mkdir(parents=True)
    app, w = window(root)
    data = json.loads((source/"experiment.json").read_bytes())
    pages, rows, _ = locate_tick(source/"trend.csv", data["e42"]["fault_sample"]["sample"]["tick"])
    w.timer.stop()
    w.send = Mock()
    w.on_event("connected", data["device"])
    w.show_connection("离线回放")
    w.workspace.reset_standard()
    c = w.charts
    c.choose((0, 3))
    t = w.timeline
    t.elapsed_ticks, t.last_tick = pages[-1].elapsed, pages[-1].tick
    trend = iter(r for _,r in rows if r)
    results = []

    def frame():
        r = next(trend)
        t.append(r)
        w.redraw = True
        w.draw_trend()
        app.processEvents()
        return r

    def check(case, span, paused, shot=False):
        app.processEvents()
        assert w.pause_draw.isChecked() == paused
        assert w.pause_draw.text() == ("回到实时" if paused else "暂停画面")
        a, b = [c.plots[i].viewRange() for i in (0, 3)]
        np.testing.assert_allclose(a[0], b[0])
        np.testing.assert_allclose(a[1], (-.6, .6))
        np.testing.assert_allclose(b[1], (-.1, 1))
        assert abs(a[0][1]-a[0][0]-span) < 1e-7
        if not paused:
            assert c.follow and abs(a[0][1]-t.rows[-1][0]) < 1e-7
        for i in c.indices:
            for line in c.series[i]:
                expected = np.array([display_value(r, line) for _, r in c.rows], dtype=float)
                np.testing.assert_allclose(c.curves[line[1]].yData, expected, equal_nan=True)
        results.append(dict(case=case, sample=t.last_id, drawn=c.rows[-1][1]["sample_id"],
                            x=a[0], current=a[1], speed=b[1], paused=paused))
        print(results[-1], flush=True)
        if shot:
            assert w.grab().save(str(root/(case+".png")))

    def axes(i, x, y):
        def edit():
            dlg = app.activeModalWidget()
            boxes = dlg.findChildren(QDoubleSpinBox)
            for field, value in zip(boxes, (*x,*y), strict=True):
                field.setValue(value)
            dlg.accept()
        QTimer.singleShot(0, edit)
        c.axes(i)

    while frame()["sample_id"] < 1414500000:
        pass

    def custom():
        dlg = app.activeModalWidget()
        assert isinstance(dlg, QInputDialog)
        dlg.setDoubleValue(1.25)
        dlg.accept()
    QTimer.singleShot(0, custom)
    w.trend_window.setCurrentIndex(w.trend_window.count()-1)
    w.trend_window.activated.emit(w.trend_window.currentIndex())
    assert c.window == w.trend_window.currentData() == 1.25
    axes(0, (0,1.25), (-.6,.6))
    axes(3, (0,1.25), (-.1,1))
    check("initial", 1.25, False)
    frame()
    c.place(c.x[-2])
    anchor = c.x[c.positions[0]]
    frame()
    assert c.x[c.positions[0]] == anchor
    c.clear_cursor()
    c.channels["speed_ref_mm_s"].setChecked(False)
    c.set_preset((3,0))
    c.set_preset((0,3))
    frame()
    check("tracking", 1.25, False, True)
    w.pause_draw.click()
    paused = c.last_drawn_time
    axes(0, (paused-.95,paused-.2), (-.6,.6))
    for _ in range(3):
        frame()
    assert c.last_drawn_time == paused and t.last_id != c.rows[-1][1]["sample_id"]
    check("paused", .75, True, True)
    w.pause_draw.click()
    while frame()["sample_id"] < 1420606000:
        pass
    check("resumed", .75, False, True)
    assert w.workspace.snapshot()["seconds"] == .75
    c.auto_y(0)
    app.processEvents()
    assert c.plots[0].getViewBox().autoRangeEnabled()[1]
    assert not c.plots[3].getViewBox().autoRangeEnabled()[1]
    p = w.position_page
    p.view.setCurrentIndex(1)
    p.draw()
    p.charts.plots[2].setXRange(0, .625, padding=0)
    p.charts.manual_view(2, (True,False))
    assert not p.pause.isChecked()
    p.pause.click()
    frame()
    p.pause.click()
    assert abs(np.ptp(p.charts.plots[2].viewRange()[0])-.625)<1e-7
    print("PASS independent auto Y, position view manual pause and resume", flush=True)
    assert not any(call.args[0]=="command" for call in w.send.call_args_list)
    (root/"live.json").write_text(json.dumps(results,indent=2)+"\n")
    w.close()
    until(lambda: not w.library.jobs.pending)


if __name__ == "__main__":
    run(*map(Path, sys.argv[1:]))
