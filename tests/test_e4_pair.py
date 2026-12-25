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
        assert v["e4_schema"] == 2 and v["application_id"] == 0x45344103
        assert v["build_id"] == "mbdl4-e4-2" and v["trip_ready"] is cfg["values"]["trip_ready"]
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

    def review(self, run):
        c = self.c
        v = self.handshake()
        assert v["application_id"] == 0x45344103 and v["e4_schema"] == 2
        assert v["build_id"] == "mbdl4-e4-2"
        assert v["params"] == json.loads((run / "motor.json").read_bytes())["fingerprint"]
        self.revision = 0
        self.request("qep-feedback", "enable")

        def observe(code):
            c.fixture_e4_fault(code)
            c.fixture_advance(110, 0)
            s = self.request("status")["e4"]
            a = self.request("sample")
            assert a["sample"]["measurement_fault"] == code and a["sample"]["qep_buffer_requested"]
            assert a["e4"]["reset_epoch"] == s["reset_epoch"]
            assert a["e4"]["reset_fault"] == s["reset_fault"]
            if code == 8:
                assert not s["reset_epoch"] and not s["reset_fault"], s
            else:
                assert s["reset_fault"] == code and s["reset_epoch"], s
            return s["reset_epoch"]

        def reset(code, epoch, accept=False):
            before = c.fixture_e4_resets()
            reply = self.request("command", 21, 0, epoch, code, 0, 0, 0, 0)
            assert (reply["decision"] == 0) == accept, reply
            assert c.fixture_e4_resets() == before + int(accept)
            assert not reply["armed"] and not reply["clear_confirmed"]

        def configure(mask, version, reject=False):
            gains = (58182,) * 4 + (51200,)
            pairs = [val for i, gain in enumerate(gains)
                     for val in ((0, gain) if mask & (1 << i) else (0, 0))]
            self.request("an706-config", version, mask, "nominal", *pairs,
                         error="AN706_CONFIG_DENIED" if reject else None)

        first = observe(13)
        if not v["trip_ready"]:
            reset(14, first)
            reset(13, 0)
            configure(7, 10, reject=True)
            observe(8)
            second = observe(13)
            assert second != first
            reset(13, first)
            assert not c.fixture_e4_resets()
            reset(13, second, True)
            reset(13, second)
            configure(7, 10, reject=True)
            assert c.fixture_e4_resets() == 1
            observe(8)
            e = self.request("status")["e4"]
            assert e["flags"] & 4609 == 4609 and e["state"] == 1
            print("PASS disabled ERRI epochs", first, second, "stale/wrong/replay=0 writes=1 flags", e["flags"])
            for i, mask in enumerate((7, 15, 23, 31, 7)):
                version = 24 + i * 2
                configure(mask, version)
                a = self.request("sample")
                assert a["e4"]["state"] == 1 and not a["e4"]["flags"] & 2
                assert a["sample"]["active_enable"] == mask
                self.request("an706-zero", version+1, "isolated", "zero-current")
                c.fixture_advance(1030, 0)
                a = self.request("sample")
                s, e = a["sample"], a["e4"]
                assert e["flags"] & 2 and e["state"] == 1 and e["cal_version"] == version+1
                assert s["cal_samples"] == 1024 and s["current_sum_a"] == 0
                assert s["active_enable"] == mask and s["valid_mask"] & 31 == mask
                assert s["raw_valid"] and s["adc_lanes"][4]["raw"] == 3656
                assert (s["vdc_v"] is not None) == bool(mask & 16) and not s["foc_vdc_valid"]
                for n, lane in enumerate(s["adc_lanes"]):
                    if mask & (1 << n):
                        assert lane["sample_version"] == lane["active_version"] == version+(n < 3)
                print("PASS mask", mask, "zero", e["cal_version"], "N=1024 sum=0 CH5", s["vdc_v"])
            for action in (11, 15, 13, 14, 6, 3, 18):
                self.cmd(action, accept=False)
            self.cmd(4)
            c.fixture_e2_disconnect()
            self.handshake()
            s = self.request("status")
            assert not s["armed"] and not s["clear_confirmed"] and not s["drive_status"] & 31
            assert s["e4"]["state"] == 0 and not c.fixture_e4_power_requests() and c.fixture_e4_resets() == 1
            print("PASS STOP and reconnect, CLEAR/ARM requests=0, relay/EN/PWM never enabled")

            c.fixture_bad_pair()
            self.request("status", error="R5_IDENTITY")
            print("PASS old R5 0x45344102 rejected")
            return
        second = observe(14)
        assert second != first
        reset(13, first)
        reset(13, second)
        observe(8)
        third = observe(14)
        assert third not in (first, second)
        reset(14, second)
        reset(14, 0)
        assert not c.fixture_e4_resets()
        self.cmd(4)
        reset(14, third)
        self.request("qep-feedback", "enable")
        fourth = observe(14)
        assert fourth not in (first, second, third)
        reset(14, third)
        assert not c.fixture_e4_resets()
        reset(14, fourth, True)
        reset(14, fourth)
        observe(8)
        assert c.fixture_e4_resets() == 1
        for mask in (7, 15):
            configure(mask, 24, reject=True)
        print("PASS power profile refused masks 7/15")
        s = self.request("status")
        assert s["e4"]["flags"] & 1 and not s["armed"] and not s["clear_confirmed"]
        print("PASS ERRI->ERRU->high->ERRU->STOP->ERRU epochs", first, second, third, fourth,
              "stale/wrong/replay writes=0 matched=1 healthy rechecked, no CLEAR/ARM")
        self.cmd(4)
        self.setup(run)
        c.fixture_e4_fault(14)
        s = self.request("status")["e4"]
        assert s["first_reason"] == 21 and s["first_sample"] and not s["first_speed_valid"], s
        self.cmd(4)
        kept = self.request("sample")["e4"]
        assert kept["first_sample"] == s["first_sample"] and not kept["first_speed_valid"]
        print("PASS fault frame", s["first_sample"], "speed unavailable retained across STOP and sample")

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
    parser.add_argument("--review", action="store_true", help="Only run first-review mailbox checks")
    args = parser.parse_args()
    args.output.mkdir(parents=True)
    for name in ("formal", "formal_test"):
        run = args.profiles / name
        c = build_fixture(args.cc, args.output, 3, unified=True, mbdl4=True, e2=True, e4=True, run=run)
        d = E4(c)
        if args.review:
            d.review(run)
            continue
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
