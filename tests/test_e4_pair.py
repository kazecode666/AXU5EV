"""Directed E4 mailbox and single-owner tests with host-only ADC/AXI stimuli."""
import argparse
import ctypes
import json
from pathlib import Path
from test_motor_control_ethernet import build_fixture
from test_e3_control import Direct


class E4(Direct):
    def request(self, *words, error=None):
        self.n += 1
        self.c.fixture_e2_poll()
        line = " ".join(map(str, (self.n, *words))).encode()
        buf = ctypes.create_string_buffer(6144)
        count = self.c.motor_control_reply(buf, len(buf), line, len(line))
        row = json.loads(buf.raw[:count])
        assert row["id"] == self.n and row.get("error") == error, row
        return row

    def cmd(self, action, x=0, y=0, accept=True):
        r = self.request("command", action, 4, self.revision, x, y, 0, 0, 0)
        assert (r["decision"] == 0) == accept, (action, r)
        return r

    def setup(self, run):
        self.revision = 0
        v = self.handshake()
        cfg = json.loads((run / "motor.json").read_bytes())
        assert v["params"] == cfg["fingerprint"] and v["pl_hash"] == cfg["pl_hash"]
        assert v["build_id"] == "mbdl4-e4-1" and v["trip_ready"] is cfg["values"]["trip_ready"]
        self.request("qep-feedback", "enable")
        self.c.fixture_advance(110, 0)
        self.request("an706-config", 24, 31, "nominal", *(0, 58182)*4, 0, 51200)
        self.request("an706-zero", 25, "isolated", "zero-current")
        self.c.fixture_advance(1030, 0)
        assert self.request("sample")["e4"]["flags"] & 2
        self.cmd(16)
        self.revision = self.cmd(0)["accepted_revision"]
        self.cmd(2)
        if not v["trip_ready"]:
            self.cmd(11, accept=False)
            self.cmd(15, accept=False)
            s = self.cmd(20)
            assert not s["armed"] and not s["clear_confirmed"] and not s["drive_status"] & 31
            return
        self.c.fixture_e4_bus(48000)
        self.c.fixture_advance(5010, 0)
        self.cmd(18, 48, 48)
        self.cmd(11)
        assert self.request("status")["clear_confirmed"]
        assert self.cmd(15)["armed"]
        self.cmd(13)
        assert self.request("status")["drive_status"] & 7 == 1

    def priority(self):
        c = self.c
        c.EthTxPeek.argtypes = (ctypes.POINTER(ctypes.c_size_t),)
        c.EthTxPeek.restype = ctypes.c_void_p

        def take():
            size = ctypes.c_size_t()
            data = ctypes.string_at(c.EthTxPeek(ctypes.byref(size)), size.value)
            c.EthTxConsume(size.value)
            return json.loads(data)

        first = f"{self.n+1} trace-status\n".encode()
        assert c.EthRxTryPush(first, len(first)) == 0 and c.EthNetService() == 1
        # A complete STOP supersedes a pending contact confirmation without
        # waiting for the previous TX buffer to drain.
        second = f"{self.n+2} command 19 0 0 0 0 0 0 0\n{self.n+3} command 4 0 0 0 0 0 0 0\n".encode()
        assert c.EthRxTryPush(second, len(second)) == 0 and c.EthNetService() == 0
        assert c.fixture_e2_last_pc() == self.n + 3
        assert take()["id"] == self.n + 1 and c.EthNetService() == 1
        reply = take()
        self.n += 3
        assert reply["id"] == self.n and not reply["drive_status"] & 31 and not reply["armed"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cc", required=True)
    parser.add_argument("--profiles", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True)
    for name in ("formal", "formal_test"):
        run = args.profiles / name
        c = build_fixture(args.cc, args.output, 3, unified=True, mbdl4=True, e2=True, e4=True, run=run)
        d = E4(c)
        d.setup(run)
        if name == "formal":
            print("PASS default: config, zero, reference, CLEAR/ARM refused, END")
            c.fixture_bad_pair()
            d.request("status", error="R5_IDENTITY")
            print("PASS mismatched R5 identity invalidates connection")
            continue
        h = d.request("drive-heartbeat")["e4"]["heartbeat"]
        assert h == 5000
        d.request("trace-status")
        d.request("sample")
        assert d.request("status")["e4"]["heartbeat"] == h-30
        print("PASS only explicit owner heartbeat renewed", h)
        d.priority()
        assert not d.request("status")["stop_pending"]
        print("PASS queued STOP preempted CONTACT during TX")
        d.setup(run)
        assert d.cmd(20)["e4"]["state"] == 10
        c.fixture_advance(120, 0)
        d.request("drive-heartbeat", error="NOT_ARMED")
        end = d.request("status")
        assert not end["armed"] and not end["drive_status"] & 31 and end["e4"]["state"] == 0
        print("PASS END followed by a late heartbeat: NOT_ARMED, same connection reads STOP")
        d.setup(run)
        c.fixture_e2_disconnect()
        d.handshake()
        s = d.request("status")
        assert not s["armed"] and not s["drive_status"] & 31 and not s["selection_confirmed"]
        d.request("drive-heartbeat", error="NOT_ARMED")
        print("PASS disconnect and replacement: no relay, no heartbeat owner, no replay")
        d.setup(run)
        c.fixture_e2_network()
        d.handshake()
        assert d.request("status")["e4"]["state"] == 0
        print("PASS A53 reboot revoked relay")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O")
    main()
