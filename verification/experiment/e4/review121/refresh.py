"""Replay one deterministic stream through a real Studio window, never a socket."""
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path
from time import perf_counter as stamp
from unittest.mock import Mock, patch

import numpy as np
from PySide6.QtCore import QEvent, QObject, QSettings
from PySide6.QtGui import QInputMethodEvent, QFontDatabase
# Pin the archived package before the fixture suite inserts its own repo root.
if __name__ == "__main__" and len(sys.argv) == 4:
    import scripts.motor_control_studio as studio
    studio.__path__ = [str(Path(sys.argv.pop()).resolve() / "scripts/motor_control_studio")]

from test_motor_control_studio import QApplication, Studio, style, until
from test_e4_review import pair, E4
from scripts.motor_control_studio import parameters


def window(root):
    app = QApplication.instance() or QApplication([])
    if Path("C:/Windows/Fonts/msyh.ttc").exists():
        QFontDatabase.addApplicationFont("C:/Windows/Fonts/msyh.ttc")
    style(app)
    settings = QSettings(str(root/"test.ini"), QSettings.Format.IniFormat)
    settings.setValue("experimentRoot", str(root/"records"))
    with patch("scripts.motor_control_studio.window.QSettings", return_value=settings):
        w = Studio("127.0.0.1", 1234, demo_port=1234)
    w.resize(1660, 940)
    w.show()
    w.activateWindow()
    until(lambda: w.isActiveWindow() and not w.library.jobs.pending)
    return app, w


def replay(root, stream):
    app, w = window(root)
    w.worker = Mock()
    w.send = Mock()
    # Keep the recorded payloads identical. Only the handshake must identify
    # the build paired with the Studio version under test.
    identity = dict(stream["identity"])
    for key in ("firmware_commit", "a53_commit", "r5_commit"):
        identity[key] = parameters.ALIGNMENT_FIRMWARE
    print(parameters.__file__, parameters.ALIGNMENT_FIRMWARE, sys.modules[Studio.__module__].__file__, flush=True)
    assert parameters.matched(identity)
    w.on_event("connected", identity)
    w.on_event("status", stream["status"])
    w.workspace.reset_standard()
    c = w.charts
    c.choose((0, 3, 2))
    w.record_button.click()
    app.processEvents()
    edit = w.record_name
    assert edit.isVisible() and app.focusObject() is edit and w.workspace.tuning.isVisible()
    w.timer.stop()  # Dispatch one sample and one draw per frame, including paint.
    rows = stream["rows"]
    for sample in rows[:-60]:
        w.timeline.append(sample)
    results = defaultdict(list)
    class Paint(QObject):
        start = None

        def eventFilter(self, obj, ev):
            if self.start and ev.type() == QEvent.Paint:
                results["ime_to_paint"].append((stamp()-self.start)*1000)
                self.start = None
            return False
    meter = Paint()
    edit.installEventFilter(meter)

    def wrap(obj, name, key):
        fn = getattr(obj, name)
        def timed(*args, **kw):
            t = stamp()
            result = fn(*args, **kw)
            results[key].append((stamp()-t)*1000)
            return result
        setattr(obj, name, timed)
    wrap(c, "show_rows", "chart")
    wrap(c, "update_stats", "stats")
    wrap(w.workspace.tuning, "refresh", "table")
    wrap(w, "update_shared", "shared")
    for i, sample in enumerate(rows[-60:]):
        if i == 10:
            results.clear()
        w.sample_time = w.status_time = stamp()
        w.on_event("sample", sample)
        meter.start = stamp()
        app.sendEvent(app.focusObject(), QInputMethodEvent("duiqi"[:i%5+1], []))
        w.draw_trend()
        app.processEvents()
        results["frame"].append((stamp()-w.sample_time)*1000)
        assert app.focusObject() is edit and not w.pause_draw.isChecked()
    ev = QInputMethodEvent()
    ev.setCommitString("对齐")
    app.sendEvent(app.focusObject(), ev)
    assert edit.text() == w.library.name.text() == "对齐"
    assert c.rows[-1][1]["tick"] == rows[-1]["tick"]
    assert len(results["chart"]) == 50 and results["table"] and results["ime_to_paint"]
    report = {k:[len(v), *np.round(np.percentile(v, [50, 95, 100]), 3)] for k,v in results.items()}
    print(json.dumps(report), "points",len(c.rows), flush=True)
    (root/"timing.json").write_text(json.dumps(results))
    w.worker = None
    w.close()
    until(lambda: not w.library.jobs.pending)


if __name__ == "__main__":
    root, cache = map(Path, sys.argv[1:])
    root.mkdir(parents=True)
    if not cache.exists():
        lib = pair(root)
        d = E4(lib)
        ident = d.handshake()
        lib.fixture_e2_stream(0)
        d.request("qep-feedback", "enable")
        lib.fixture_advance(250, 0)
        stream = dict(identity=ident, status=d.request("status"), rows=[])
        for n in range(660):
            lib.fixture_advance(1000, 0)
            p = d.request("sample")
            row = dict(p["sample"], **{k:p[k] for k in ("boot", "net_boot", "e4", "r5_frame")})
            stream["rows"].append(row)
        cache.write_text(json.dumps(stream))
    print("stream sha256", hashlib.sha256(cache.read_bytes()).hexdigest(), flush=True)
    replay(root, json.loads(cache.read_bytes()))
