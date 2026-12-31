"""Review a local capture with isolated preferences and no network worker."""
import csv
import json
import shutil
from pathlib import Path
import sys

import numpy as np
from refresh import window, until
from scripts.motor_control_studio.trend_reader import locate_tick
from scripts.motor_control_studio.telemetry import TrendCsv


def switch(c, label):
    """Compare the inclusive sample set, measurements and event offsets in both units."""
    def view():
        left, right = c.synced_x
        for i in c.indices:
            np.testing.assert_allclose(c.plots[i].viewRange()[0], (left, right), atol=1e-9, rtol=0)
        ids = [r["sample_id"] for x, (_, r) in zip(c.x, c.rows) if r and left <= x <= right]
        events = sorted((k[2], round(float(line.value()-left), 8)) for k, line in c.event_lines.items())
        assert ids and any(kind == "latch" for kind, _ in events)
        stats = c.stats.text().split("有效 ")[1]
        print(label, "PL" if c.absolute else "relative", *c.synced_x, len(ids), stats, events, flush=True)
        return ids, stats, events

    expected = view()
    left, right = c.synced_x
    ys = [c.plots[i].viewRange()[1] for i in c.indices]
    follow = c.follow
    points = c.positions.copy()
    for absolute in (True, False):
        c.timebase.setChecked(absolute)
        assert c.absolute == absolute and c.follow == follow
        assert c.positions == points
        for idx, markers in zip(points, (c.markers, c.second)):
            assert all(marker.value() == c.x[idx] for marker in markers)
        assert view() == expected
        assert abs(c.synced_x[1]-c.synced_x[0]-(right-left)) < 1e-9
        assert (abs(c.synced_x[0]-left) > 1) == absolute
        np.testing.assert_allclose([c.plots[i].viewRange()[1] for i in c.indices], ys)
        if follow:
            assert c.synced_x[1] == c.x[-1]


def peaks(c, packet, label):
    """Use synthetic copies of the fault packet. Never change the 018 trend."""
    stats = c.stats.text()
    sid = packet["latch"]["first_sample"]
    run = dict(state=9, step=2, speed_um_s=30000, sample=sid-500)
    position = dict(run, step=3, speed_um_s=-70000, sample=sid-1000)

    def check(state, expected, entries, exit_step=0, **fields):
        sample = dict(packet["sample"], mode=3, speed_mm_s=10, **fields)
        latch = dict(packet["latch"], first_state=state, step=exit_step, first_reason=13,
                     first_speed_um_s=10000, speed_peaks=entries)
        c.fault_packet = dict(packet, sample=sample, latch=latch)
        c.show_events()
        text = c.fault_info.text()
        print(label, state, fields, text.split("PC 趋势峰值")[-1], flush=True)
        assert "锁存 +10 mm/s" in text and "PC 趋势峰值（本段） +0.8" in text and text.endswith(expected), text
        assert c.stats.text() == stats and np.nanmax(c.curves["speed_mm_s"].yData) == .8
        return c.fault_packet

    earlier = check(9, "速度 +30 mm/s", [position, run], adopted_mode=2)
    check(9, "位置 -70 mm/s", [run, position], adopted_mode=3)
    check(9, "未知", [run], adopted_mode=None)
    check(9, "未知", [dict(run, speed_um_s=None)], adopted_mode=2)
    check(9, "未知", [dict(position, sample=sid)], adopted_mode=2)
    check(9, "未知", [run], adopted_mode=2, sample_id=sid-1)
    check(9, "未知", [run], adopted_mode=2, p0_valid=False)
    check(9, "未知", [position], adopted_mode=2)
    check(9, "未知", [run, dict(run, speed_um_s=-32000)], adopted_mode=2)
    check(7, "保持 -30 mm/s", [dict(run, state=7, speed_um_s=-30000), dict(position, state=7)])
    check(10, "卸流 +30 mm/s", [dict(position, state=10), dict(run, state=10)], exit_step=2)
    check(10, "未知", [dict(run, state=10)])
    check(8, "待运行 +30 mm/s", [dict(run, state=8, step=0), position])
    c.fault_packet = packet
    c.show_events()
    return earlier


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
    writer = TrendCsv(root/"continuous.csv", e4=True)
    stream = (r for _, r in rows if r)
    for row in stream:
        writer.append(row)
        # Studio observes the latch before adding this sample to the timeline.
        if row["tick"] >= tick:
            cap.observe("sample", row)
        w.timeline.append(row)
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
    w.update_shared()
    assert w.history_tag.isHidden()
    c.plots[3].setYRange(-.5, 1.5, padding=0)
    c.plots[2].setYRange(-4, 4, padding=0)
    c.set_window(5.25)
    switch(c, "live")

    def advance(tag=None):
        held = c.rows
        row = next(stream)
        w.timeline.append(row)
        writer.append(row)
        cap.append(w.timeline)
        w.redraw = True
        w.draw_trend()
        w.update_shared()
        app.processEvents()
        assert w.history_tag.isHidden() == (tag is None)
        assert w.pause_draw.isChecked() == (tag is not None)
        if tag:
            assert w.history_tag.text() == tag and not c.follow and c.rows == held
        else:
            assert c.follow and c.rows == tuple(w.timeline.rows)
            assert abs(c.synced_x[1]-c.x[-1]) < 1e-9 and writer.count > 0
        print(tag or "live", "drawn", c.rows[-1][1]["sample_id"], "received", row["sample_id"],
              "saved", writer.count, flush=True)
        np.testing.assert_allclose(c.plots[3].viewRange()[1], (-.5, 1.5))
        np.testing.assert_allclose(c.plots[2].viewRange()[1], (-4, 4))

    w.pause_draw.click()
    advance("历史波形")
    c.set_window(20)
    switch(c, "manual-default")
    assert "有效 97 点" in c.stats.text()
    c.set_window(5.25)
    switch(c, "manual")
    assert w.grab().save(str(root/"manual.png"))
    w.pause_draw.click()
    advance()
    assert abs(c.window-5.25) < 1e-9
    cap.click()
    advance("故障回看")
    assert c.rows == tuple(cap.context)
    switch(c, "review")
    earlier = peaks(c, packet, "review")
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
    w.pause_draw.click()
    advance()
    assert abs(c.window-7) < 1e-9 and abs(c.synced_x[1]-c.synced_x[0]-7) < 1e-9
    w.pause_draw.click()
    advance("历史波形")
    assert c.rows != tuple(cap.context)
    writer.close()
    with writer.path.open(encoding="utf-8-sig") as stream_csv:
        saved = [int(row["sample_id"]) for row in csv.DictReader(stream_csv)]
    assert saved == [r["sample_id"] for _, r in rows if r][:writer.count]
    assert requests == [("request", "fault-sample")]
    # Read the local CSV page, using only the timestamp-matched manifest.
    snapshot = root/"records"/folder.parent.name/folder.name
    snapshot.mkdir(parents=True)
    for name in ("experiment.json", "trend.csv"):
        shutil.copyfile(folder/name, snapshot/name)
    w.nav[2].click()

    def open_record(folder, expected):
        w.library.scan(folder)
        until(lambda: not w.library.jobs.pending, 20)
        path = folder/"trend.csv"
        w.experiments.select_path(str(path.absolute()))
        w.records.locate_tick(path, tick)
        until(lambda: not w.records.csv_job, 20)
        assert w.records.charts.fault_packet == expected

    open_record(snapshot, packet)
    c = w.records.charts
    c.choose((3, 2))
    c.stats_action.setChecked(True)
    c.selection.setCurrentIndex(c.selection.findData("speed_mm_s"))
    c.focus_tick(tick)
    c.plots[3].setYRange(-.5, 1.5, padding=0)
    app.processEvents()
    switch(c, "history")
    peaks(c, packet, "history")
    verify()
    assert c.grab().save(str(root/"history.png"))
    # Exact sample endpoints must survive conversion, including their statistics.
    c.plots[3].setXRange(107.2326, 112.2021, padding=0)
    c.manual_view(3, (True, False))
    assert all(bound in c.x for bound in c.synced_x)
    switch(c, "history-edges")
    c.mode_button.setChecked(True)
    assert len(c.positions) == 2
    switch(c, "history-cursors")
    c.mode_button.setChecked(False)
    c.fault_packet = {"sample": {}, "latch": {"first_speed_valid": 0, "speed_peaks": [{}]}}
    c.show_events()
    assert "时间未知" in c.fault_info.text() and "锁存 未知" in c.fault_info.text()
    assert "阈值 未知" in c.fault_info.text() and "控制器阶段峰值 未知" in c.fault_info.text()
    assert not any(k[2]=="latch" for k in c.event_lines)
    print("PASS missing data remains unknown")
    # Load the earlier RUN peak via a separate synthetic archive on disk as well.
    synthetic = snapshot.with_name("20261231_155110_R1离线构造_019")
    synthetic.mkdir()
    data = dict(original, e42=dict(original["e42"], fault_sample=earlier))
    (synthetic/"experiment.json").write_bytes(json.dumps(data, ensure_ascii=False).encode())
    shutil.copyfile(snapshot/"trend.csv", synthetic/"trend.csv")
    open_record(synthetic, earlier)
    c.focus_tick(tick)
    text = c.fault_info.text()
    assert "锁存 +10 mm/s" in text and "PC 趋势峰值（本段） +0.8" in text and "速度 +30 mm/s" in text
    assert "最大 0.8" in c.stats.text()
    print("PASS synthetic archive", text, c.stats.text())
    w.experiments.index.clear()
    w.close()
    until(lambda: not w.library.jobs.pending)


if __name__ == "__main__":
    check(*map(Path, sys.argv[1:]))
