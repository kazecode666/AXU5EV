"""PR122 accelerated IRQ time, real A53 serializer, FIFO and client over loopback."""
import ctypes
import json
import socket
import sys
import threading
from collections import defaultdict
from pathlib import Path
from time import monotonic

import numpy as np
from scripts.motor_control_client import MotorControlClient
from scripts.motor_control_studio import parameters
from test_e4_mode_pair import Action, Mode, Modes
from test_e4_review import pair, RUN


def serve(c, listener):
    c.EthTxPeek.restype = ctypes.c_void_p
    n = ctypes.c_size_t()
    with listener, listener.accept()[0] as sock:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        while data := sock.recv(8192):
            assert not c.EthRxTryPush(data, len(data))
            c.fixture_e2_poll()
            if not c.EthNetService():
                continue
            c.EthRxTakeCredit()
            p = c.EthTxPeek(ctypes.byref(n))
            line = ctypes.string_at(p, n.value)
            assert line.endswith(b"\n") and line.count(b"\n") == 1
            c.EthTxConsume(n.value)
            sock.sendall(line)


def run(folder, seconds, fixture=None):
    folder.mkdir(parents=True)
    c = ctypes.CDLL(str(fixture)) if fixture else pair(folder)
    d = Modes(c)
    if fixture:
        d.build_commit = parameters.ALIGNMENT_FIRMWARE
    print(parameters.__file__, parameters.ALIGNMENT_FIRMWARE, flush=True)
    d.start_test(RUN, Mode.ALIGNMENT, d=0)
    d.n = 9500
    sizes = {}

    def length(label, verb="drive-heartbeat", error=None):
        d.n += 1
        c.fixture_e2_poll()
        line = f"{d.n} {verb}".encode()
        buf = ctypes.create_string_buffer(12288)
        size = c.motor_control_reply(buf, len(buf), line, len(line))
        assert buf.raw[size-1:size] == b"\n"
        result = json.loads(buf.raw[:size])
        assert result["id"] == d.n and result.get("error") == error, result
        sizes[label] = [size, result.get("e4", {}).get("state")]
        print(label, sizes[label], flush=True)
        return result

    d.run_frames(12000)
    length("alignment")
    d.run_frames(31000)
    length("ready")
    d.select(Mode.SPEED)
    d.command(Action.ENABLE)
    d.command(Action.START)
    d.run_frames(500)
    beat = length("zero")
    assert beat["armed"] and beat["e4"]["state"] == 9
    full = length("status", "status")
    assert full["e4"]["speed_peaks"]
    print("fields", sorted(beat["e4"]), flush=True)
    server = socket.create_server(("127.0.0.1", 0))
    t = threading.Thread(target=serve, args=(c, server), daemon=True)
    t.start()
    times, lengths = defaultdict(list), defaultdict(list)
    ticks, frames, host = [], [], []
    start = monotonic()
    with MotorControlClient(*server.getsockname(), timeout=.35) as client:
        client._request_id = d.n
        client._reply_size = 12288
        client._boots = (beat["net_boot"], beat["boot"])
        for ms in range(0, seconds*1000, 20):
            c.fixture_advance(200, 0)
            for verb, period in (("drive-heartbeat", 80), ("sample", 100), ("diagnostics", 1000)):
                if ms % period:
                    continue
                before = monotonic()
                row = client.request(verb)
                times[verb].append((monotonic()-before)*1000)
                lengths[verb].append(client.rx_bytes)
                assert row["e4"]["state"] == 9 and not row["e4"]["first_reason"]
                if verb == "sample":
                    ticks.append(row["sample"]["tick"])
                    assert row["sample"]["speed_ref_mm_s"] == 0
                if verb == "drive-heartbeat":
                    frames.append(row["r5_frame"])
                    host.append(before)
                    assert row["armed"] and row["e4"]["heartbeat"]
        d.n = client._request_id
    t.join(2)
    assert not t.is_alive()
    assert min(np.diff(ticks)) > 0 and min(np.diff(frames)) > 0
    stats = dict(seconds=seconds, wall=monotonic()-start, max_host_gap_ms=max(np.diff(host))*1000,
                 max_irq_gap_ms=max(np.diff(frames))/10, max_sample_gap_ms=max(np.diff(ticks))/50000)
    for verb, x in times.items():
        sizes_v = lengths[verb]
        stats[verb] = dict(count=len(x), bytes=[min(sizes_v), max(sizes_v)],
                           ms=np.percentile(x, [50, 95, 100]).tolist())
    print(json.dumps(stats), flush=True)
    d.command(Action.SETPOINT, speed=5)
    d.run_frames(1200)
    length("speed")
    d.command(Action.SETPOINT)
    d.run_frames(1200)
    c.fixture_e2_stream(0)
    d.command(Action.PAUSE)
    assert length("exit")["e4"]["state"] == 10
    c.fixture_e2_stream(1)
    d.run_frames(2800)
    d.select(Mode.POSITION)
    d.command(Action.ENABLE)
    d.command(Action.START)
    d.run_frames(600)
    d.ptp(2, pos=5, v=4)
    d.run_frames(100)
    assert length("ptp")["e4"]["ptp"]["phase"] == 1
    c.fixture_e4_fault(13)
    c.fixture_advance(20, 0)
    length("fault", error="NOT_ARMED")
    assert length("fault-status", "status")["e4"]["first_reason"]
    (folder/"result.json").write_text(json.dumps(dict(stats, sizes=sizes), indent=2)+"\n")


if __name__ == "__main__":
    run(Path(sys.argv[1]), int(sys.argv[2]), *sys.argv[3:])
