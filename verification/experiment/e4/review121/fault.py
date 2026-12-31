"""Review a local capture with isolated preferences and no network worker."""
import json
import shutil
from pathlib import Path
import sys

import numpy as np
from refresh import window, until
from scripts.motor_control_studio.trend_reader import locate_tick


def check(folder, root):
    root.mkdir(parents=True)
    app, w = window(root)
    original = json.loads((folder/"experiment.json").read_bytes())
    packet = original["e42"]["fault_sample"]
    tick = packet["sample"]["tick"]
    pages, rows, _ = locate_tick(folder/"trend.csv", tick)
    w.identity = original["device"]
    w.send = lambda *args: requests.append(args)
    requests = []
    c = w.charts
    c.choose((3, 1, 2))
    c.stats_action.setChecked(True)
    c.selection.setCurrentIndex(c.selection.findData("speed_mm_s"))
    w.timer.stop()
    cap = w.fault_capture
    w.timeline.elapsed_ticks = pages[-1].elapsed
    w.timeline.last_tick = pages[-1].tick
    w.timeline.last_id = pages[-1].sample_id
    w.timeline.last_qep_epoch = pages[-1].epoch
    for _, row in rows:
        if not row:
            continue
        w.timeline.append(row)
        if row["tick"] >= tick:
            cap.observe("sample", row)
        cap.append(w.timeline)
        if row["tick"] > tick+110000000:
            break
    assert requests == [("request", "fault-sample")]
    cap.observe("fault-sample", dict(packet, e4=packet["latch"]))
    until(lambda: cap.saved)
    assert json.loads(cap.saved.read_bytes()) == packet
    w.draw_trend()
    assert not w.pause_draw.isChecked() and c.follow
    assert not c.fault_info.isHidden()
    print("Saved without pause",c.last_drawn_time, flush=True)
    cap.click()
    assert w.pause_draw.isChecked() and c.fault_tick == tick
    c.plots[3].setYRange(-.5, 1.5, padding=0)
    app.processEvents()
    def verify():
        label = c.fault_info.text()
        print(label, c.stats.text(), flush=True)
        assert all(s in label for s in ("#1421147000", "109.893200", "锁存 +100 mm/s", "阈值 ±100 mm/s",
                                         "PC 趋势峰值（本段） +0.8", "控制器阶段峰值", "保持 +100"))
        assert c.fault_info.isVisible()
        assert np.nanmax(c.curves["speed_mm_s"].yData) == .8
        assert "最大 0.8" in c.stats.text()
        assert all(r is None or r["tick"] != tick for _,r in c.rows)
        line, = (v for k,v in c.event_lines.items() if k[2]=="latch")
        assert abs(line.value()-109.8932) < 1e-9
    verify()
    assert w.grab().save(str(root/"fault.png"))
    # Read the local CSV page, using only the timestamp-matched manifest.
    snapshot = root/"records"/folder.parent.name/folder.name
    snapshot.mkdir(parents=True)
    for name in ("experiment.json", "trend.csv"):
        shutil.copyfile(folder/name, snapshot/name)
    w.nav[2].click()
    w.library.scan(snapshot)
    until(lambda: not w.library.jobs.pending, 20)
    path = snapshot/"trend.csv"
    w.experiments.select_path(str(path.absolute()))
    w.records.locate_tick(path, tick)
    until(lambda: not w.records.csv_job, 20)
    c = w.records.charts
    c.choose((3, 2))
    c.stats_action.setChecked(True)
    c.selection.setCurrentIndex(c.selection.findData("speed_mm_s"))
    c.focus_tick(tick)
    c.plots[3].setYRange(-.5, 1.5, padding=0)
    app.processEvents()
    verify()
    assert c.grab().save(str(root/"history.png"))
    c.fault_packet = {"sample": {}, "latch": {"first_speed_valid": 0, "speed_peaks": [{}]}}
    c.show_events()
    assert "时间未知" in c.fault_info.text() and "锁存 未知" in c.fault_info.text()
    assert "阈值 未知" in c.fault_info.text() and "控制器阶段峰值 未知" in c.fault_info.text()
    assert not any(k[2]=="latch" for k in c.event_lines)
    print("PASS missing data remains unknown")
    w.experiments.index.clear()
    w.close()
    until(lambda: not w.library.jobs.pending)


if __name__ == "__main__":
    check(*map(Path, sys.argv[1:]))
