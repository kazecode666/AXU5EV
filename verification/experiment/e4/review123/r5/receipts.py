"""Run with a fresh host DLL built by test_e4_pair. No socket or hardware."""
import csv
import ctypes
import json
import os
from pathlib import Path
import shutil
import sys

from test_e4_pair import E4
from scripts.motor_control_studio import parameters, record_view
from scripts.motor_control_studio.e42_recording import Evidence, summary
from scripts.motor_control_studio.fault_capture import fault_snapshot

pair, out = map(Path, sys.argv[1:])
dll, = pair.rglob("motor_control_3.dll")
out.mkdir(parents=True)
counts = []
with (Path(__file__).parent.parent / "r2/reverse861.csv").open() as src:
    for row in list(csv.reader(src))[1:]:
        assert int(row[0]) == len(counts)
        counts.extend([int(row[2])] * (int(row[1])+1-len(counts)))
assert len(counts) == 40232
frozen = counts.copy()
# Preserve the raw stream. Separately retime the six recorded pulse
# endpoints, holding the original settled positions between responses.
starts=(9301,10501,11701,12901,30051,40051)
counts=[frozen[0]]*42006
for start,old_start in zip(starts,(501,10501,16501,22501,30051,40051)):
    old,new = (120,205) if start<30000 else (180,210)
    end=new if start<30000 else new-10
    for i in range(new+1):
        counts[start+i]=frozen[old_start+min(old,round(i*old/end))]
    if start>=30000:
        # The same endpoint is the specified measurement throughout
        # the 21 samples. Raw input is independently replayed above.
        counts[start+new+1:start+new+11]=[frozen[old_start+old]]*10
        new+=10
    if start!=40051:
        for i in range(1,601):
            counts[start+new+i]=frozen[old_start+old+i]
        counts[start+new+601:]=[counts[start+new+600]]*(len(counts)-start-new-601)
    else:
        counts[start+new+1:]=[counts[start+new]]*(len(counts)-start-new-1)

def replay(name, raw, expected, seen, responses):
    # New globals per run, as on boot. Feed raw encoder counts only.
    lib = ctypes.CDLL(str(Path(shutil.copyfile(dll, out / (name + ".dll"))).resolve()))
    d = E4(lib)
    d.build_commit = parameters.ALIGNMENT_FIRMWARE
    d.setup(Path(os.environ["E4_PACKAGE"]))
    identity = d.request("version")
    evidence = Evidence(identity)
    d.cmd(19)
    d.cmd(14)
    lib.fixture_advance(10, 0)
    words = (ctypes.c_uint32 * len(raw))(*raw)
    lib.fixture_e4_replay(words, len(raw))
    d.cmd(6)
    for _ in range(55):
        d.request("drive-heartbeat")
        lib.fixture_advance(800, 0)
        state = d.request("status")
        e = state["e4"]
        evidence.status(state)
        if e["state"] in (8, 11):
            break
        if name == "interrupted" and e["align_frames"] >= 40000:
            d.cmd(4)
            lib.fixture_advance(2, 0)
            state = d.request("status")
            e = state["e4"]
            evidence.status(state)
            break
    probe = e["probe"]
    windows = probe["windows"]
    print("RESULT", name, e["state"], e["first_reason"], e["first_detail"], probe, flush=True)
    assert probe["seen"] == seen and probe["error"] == expected
    assert [w[1] for w in windows[4:] if w and w[2] and w[3]][:len(responses)] == responses
    for j, delay in enumerate(s-starts[0] for s in starts):
        if seen & (1 << j):
            start = windows[0]
            assert windows[j] == [ctypes.c_int32(raw[starts[0]+delay]).value, windows[j][1],
                                  start[2]+delay*500, start[3]+delay]
    if expected:
        assert e["state"] == 11 and e["first_reason"] == 18 and e["first_detail"] == 20+expected
        assert not state["armed"] and not e["angle_switched"]
        if expected==5:
            assert e["first_sample"] == windows[0][2] + (30000-starts[0])*500
        else:
            assert e["first_sample"] == windows[len(responses)+3][2] + 220*500
        packet = fault_snapshot(d.request("fault-sample"), identity)
        assert packet["latch"]["probe"] == probe
        evidence.report["fault_sample"] = packet
    elif name == "interrupted":
        assert not state["armed"] and not e["angle_switched"]
    else:
        assert e["state"] == 8 and e["angle_switched"] and e["alignment_exit_ok"]
    entry = dict(name=name,time="offline",source="host",e42=evidence.report)
    path = out / (name+".json")
    path.write_text(json.dumps(entry), encoding="utf8")
    loaded = json.loads(path.read_bytes())
    assert loaded["e42"]["motion"]["probe"] == probe
    for text in (record_view.overview(loaded), "\n".join(summary(loaded))):
        for i, v in enumerate(responses):
            assert f"R {v} µm  #{windows[4+i][2]}  P0 v{windows[4+i][3]}" in text
        if seen != 63:
            assert "校验 2  未知" in text
    print("PASS",name,flush=True)

replay("raw861", frozen,5,15,[])
replay("frozen861",counts,9,63,[145,173])
for gap, drift in ((99,1),(100,-1),(101,1),(-100,-1)):
    # The latch is -1. Drift before the first P0 and compensate the
    # pre-window term so both observed responses remain +100 counts.
    a = counts[:30001]
    a[-1] = ctypes.c_int32(a[-1]).value
    p = a[-1]+drift
    for n in range(30001,42005):
        target = p if n<=30051 else p+100+drift if n<=30271 else p+gap if n<=40051 else p+gap+100
        a.append(a[-1]+max(-1,min(1,target-a[-1])))
    replay("gap"+str(gap),a,9 if gap<100 else 0,63,[100,100])
replay("first7",counts[:30052],7,31,[0])
replay("second7",counts[:40052],7,63,[145,0])
replay("interrupted",counts,0,31,[145])
