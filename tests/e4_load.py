"""Measure foreground edit and communication costs in Flow's running Qt window."""
from time import monotonic
from collections import defaultdict
import json
from PySide6.QtCore import Qt, QEvent, QTimer, QObject, QPoint, QEventLoop
from PySide6.QtTest import QTest


def measure(w, board, traffic, mode):
    t = w.workspace.tuning
    t.filter.setCurrentText("控制给定")
    edit = w.refs["id_a"].lineEdit()
    w.diagnostics.period.setCurrentIndex(2)
    QTest.qWait(300)
    assert w.experiments.pc and edit.isVisible() and t.isVisible() and not w.pause_draw.isChecked()
    samples = w.experiments.pc.count
    lengths, timings = {}, defaultdict(list)
    hook = board.reply_hook

    def reply(data):
        lengths[json.loads(data)["id"]] = len(data)
        return hook(data)

    def timed(name, fn):
        def run(*a, **kw):
            start = monotonic()
            result = fn(*a, **kw)
            timings[name].append(1000 * (monotonic() - start))
            return result
        return run

    class Paint(QObject):
        pending = None

        def eventFilter(self, obj, e):
            if self.pending and e.type() == QEvent.Type.Paint:
                timings["paint"].append(1000 * (monotonic() - self.pending))
                self.pending = None
            return False

    board.reply_hook = reply
    meter = Paint()
    edit.installEventFilter(meter)
    functions = [(obj, name, getattr(obj, name)) for obj, name in (
        (w, "update_shared"), (w.charts, "show_rows"), (w.e4, "refresh"), (t, "refresh"))]
    for i, (obj, name, fn) in enumerate(functions):
        setattr(obj, name, timed(("shared", "chart", "panel", "table")[i], fn))
    edit.setCursorPosition(0)
    a = edit.cursorRect().center()
    b = a + QPoint(edit.fontMetrics().horizontalAdvance("0."), 0)
    ticks = []
    timer = QTimer()
    timer.setTimerType(Qt.TimerType.PreciseTimer)
    timer.timeout.connect(lambda: ticks.append(monotonic()))
    start = monotonic()
    timer.start(10)
    QTest.mousePress(edit, Qt.MouseButton.LeftButton, pos=a)
    loop = QEventLoop()
    moves = 0

    def move():
        nonlocal moves
        point = b if moves % 2 == 0 else a
        moves += 1
        if meter.pending is None:
            meter.pending = monotonic()
        QTest.mouseMove(edit, point)

    drag = QTimer()
    drag.setTimerType(Qt.TimerType.PreciseTimer)
    drag.timeout.connect(move)
    drag.start(33)
    done = QTimer(singleShot=True, timerType=Qt.TimerType.PreciseTimer)
    done.timeout.connect(loop.quit)
    done.start(4000)
    loop.exec()
    drag.stop()
    QTest.mouseRelease(edit, Qt.MouseButton.LeftButton, pos=a)
    w.diagnostics.period.setCurrentIndex(0)
    timer.stop()
    end = monotonic()
    edit.removeEventFilter(meter)
    board.reply_hook = hook
    for obj, name, fn in functions:
        setattr(obj, name, fn)
    timings["10ms_timer"] = [1000*(y-x) for x,y in zip(ticks,ticks[1:])]
    def stats(seq):
        data = sorted(seq)
        if not data:
            return []
        return [len(data), *[round(data[int((len(data)-1)*q)], 3) for q in (.5,.95,1)]]
    wire = [x for x in traffic if start <= x["started"] and x["finished"] <= end]
    print("LOAD", mode, round(end-start,3), w.experiments.pc.count-samples, "samples",
          len(wire), "requests", sum(bool(x["error"]) for x in wire), "errors",
          {k:stats(v) for k,v in timings.items()}, flush=True)
    for verb in ("drive-heartbeat", "sample", "diagnostics"):
        rows = [x for x in wire if x["verb"] == verb]
        print("WIRE", mode, verb, stats(lengths[x["id"]] for x in rows),
              "roundtrip", stats((x["received"]-x["sent"])*1000 for x in rows),
              "queue", stats((x["started"]-x["queued"])*1000 for x in rows),
              "gap", stats((y["sent"]-x["sent"])*1000 for x,y in zip(rows,rows[1:])), flush=True)
    assert timings["paint"] and timings["chart"] and w.experiments.pc.count > samples
    assert not any(x["error"] or x["verb"] == "command" for x in wire)
