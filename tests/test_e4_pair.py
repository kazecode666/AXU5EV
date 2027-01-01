"""Directed E4 mailbox and single-owner tests with host-only ADC/AXI stimuli."""
import argparse
import ctypes
import json
from pathlib import Path
from test_motor_control_ethernet import build_fixture, fixture_commit
from test_e3_control import Direct


class E4(Direct):
    def request(self, *words, error=None):
        self.n += 1
        self.c.fixture_e2_poll()
        line = " ".join(map(str, (self.n, *words))).encode()
        buf = ctypes.create_string_buffer(12288)
        count = self.c.motor_control_reply(buf, len(buf), line, len(line))
        self.max_reply = max(getattr(self, "max_reply", 0), count)
        row = json.loads(buf.raw[:count])
        if hasattr(self, "wire"):
            self.wire.append(dict(request=line.decode(), reply=row))
        if getattr(self, "events", None) is not None:
            self.events.append(dict(request=line.decode(), **{k: row.get(k) for k in
                ("boot", "net_boot", "r5_frame", "e4", "error", "decision", "receipt_tick", "armed",
                 "build_id", "application_id", "pl_interface_id", "params", "pl_hash", "trip_q24",
                 "a53_commit", "r5_commit", "e4_abi", "u_q24", "i_trip", "v_trip", "v_margin", "sample") if k in row}))
        assert row["id"] == self.n and row.get("error") == error, row
        return row

    def cmd(self, action, x=0, y=0, accept=True):
        r = self.request("command", action, 4, self.revision, x, y, 0, 0, 0)
        assert (r["decision"] == 0) == accept, (action, r)
        return r

    reopen = False

    def setup(self, run, *, precharge_only=False, ch5_only=False):
        self.revision = 0
        v = self.handshake()
        cfg = json.loads((run / "motor.json").read_bytes())
        assert v["params"] == cfg["fingerprint"] and v["pl_hash"] == cfg["pl_hash"]
        assert all(v[k] == cfg["values"][k] for k in ("i_trip", "v_trip", "v_margin", "trip_q24", "v_max"))
        expected = getattr(self, "build_commit", None) or fixture_commit()
        assert v["firmware_commit"] == v["a53_commit"] == v["r5_commit"] == expected
        print("HOST A53", v["a53_commit"], "R5F", v["r5_commit"])
        assert v["u_q24"] == 51200 and v["e4_abi"] == 0x4534000a
        assert v["pl_interface_id"] == 0x45345006
        assert v["e4_schema"] == 10 and v["application_id"] == 0x4534410a
        assert v["build_id"] == "mbdl4-e4-unified-4" and v["trip_ready"] is cfg["values"]["trip_ready"]
        c = self.c
        c.fixture_e4_bus(0)
        c.fixture_e4_fault(13 if not getattr(self, "reopen", False) else 8)
        self.request("qep-feedback", "enable")
        c.fixture_advance(110, 0)
        e = self.request("status")["e4"]
        if not self.reopen:
            ticket = e["reset_epoch"]
            assert ticket
            for code, rev in ((14, ticket), (13, 0), (13, ticket+1)):
                assert self.request("command", 21, 0, rev, code, 0, 0, 0, 0)["decision"]
            assert not self.request("command", 21, 0, ticket, 13, 0, 0, 0, 0)["decision"]
            assert self.request("command", 21, 0, ticket, 13, 0, 0, 0, 0)["decision"]
            c.fixture_e4_fault(8)
            c.fixture_advance(110, 0)
        else:
            assert e["flags"] & 16384 and not e["flags"] & 8192 and e["healthy"] == 100
        self.request("an706-config", 23, 7, "nominal", *(0, -58182)*3, 0, 0, 0, 0,
                     error="AN706_CONFIG_DENIED")
        self.cmd(23)
        mask = 15 if self.reopen else 7
        self.request("an706-config", 24, mask, "nominal", *(0, -58182)*3, 0, 58182 if mask==15 else 0, 0, 0)
        self.request("an706-zero", 25, "isolated", "zero-current")
        c.fixture_advance(1030, 0)
        a = self.request("sample")
        assert a["e4"]["flags"] & 2 and a["sample"]["cal_samples"] == 1024
        if ch5_only:
            return
        self.cmd(16)
        for action in (11, 15, 13, 14, 6, 3, 18, 24):
            self.cmd(action, accept=False)
        for rev, enable, gain in ((26, mask+16, 51198), (27, mask, 0), (28, mask+16, 51202)):
            bias = 2048 << 16 if enable & 16 else 0
            self.request("an706-bus", rev, enable, bias, gain)
            b = self.request("sample")
            s, e = b["sample"], b["e4"]
            assert s["active_enable"] == enable and s["cal_samples"] == 1024
            assert e["cal_version"] == 25 and e["state"] == 1 and e["bus_version"] == rev
            assert e["bus_gain_q24"] == gain
            assert not e["bus_pending"] and (s["vdc_v"] is not None) == bool(enable & 16)
            assert s["adc_lanes"][:3] == a["sample"]["adc_lanes"][:3]
            assert s["valid_mask"] & 39 == a["sample"]["valid_mask"] & 39 == 39
            assert s["current_valid"] and e["flags"] & 2
            lane = s["adc_lanes"][4]
            assert lane["active_version"] == lane["sample_version"] == rev
            assert lane["raw"] == 2048 and lane["bias_q16"] == bias
            assert s["vdc_v"] == (0 if enable & 16 else None) and not s["foc_vdc_valid"]
            print("BUS",v["params"],v["boot"],v["net_boot"],e["bus_sample"],enable,rev,s["cal_samples"],s["valid_mask"],s["adc_lanes"])
        self.revision = rev
        self.cmd(24)
        if precharge_only:
            return
        self.revision = self.cmd(0)["accepted_revision"]
        self.cmd(2)
        self.c.fixture_e4_bus(48000)
        self.c.fixture_advance(5000, 0)
        live = self.request("sample")["sample"]
        ch5 = live["adc_lanes"][4]
        # This host fixture has ADC/PS inputs but no matching FOC diagnostic
        # capture. A valid bus must not fabricate one from the DC reading.
        assert not live["foc_vdc_valid"] and live["foc_vdc_v"] is None
        assert live["valid_mask"] & 16 and ch5["active_version"] == ch5["sample_version"] == rev
        assert live["adc_lanes"][:3] == a["sample"]["adc_lanes"][:3]
        assert abs(live["vdc_v"] - (ch5["raw"] - ch5["bias_q16"] / 65536) * gain / 2**24) < .00001
        self.cmd(18, 48, 48, accept=False)
        self.cmd(11)
        assert self.request("status")["clear_confirmed"]
        assert self.cmd(15)["armed"]
        self.cmd(13)
        assert self.request("status")["drive_status"] & 7 == 1

    def measured_ch5(self, run):
        self.setup(run, ch5_only=True)
        self.request("an706-config", 26, 23, "nominal", *(0, -58182)*3, 0, 0, 0, 51202,
                     error="AN706_CONFIG_DENIED")
        for enable, bias, gain in ((23, 0, 0), (23, 0, -1), (7, 1, 0), (7, 0, 51202)):
            self.request("an706-bus", 26, enable, bias, gain, error="NOT_READY")
        self.request("an706-bus", 26, 23, 0, 2**31, error="BAD_REQUEST")

        def check_sample(raw, version, bias, gain, converted, *, live=None):
            packet = self.request("sample")
            e, s = packet["e4"], packet["sample"]
            lane = s["adc_lanes"][4]
            assert e["sample_bus_valid"] is (converted is not None)
            assert bool(e["flags"] & 8) == (e["sample_bus_valid"] if live is None else live)
            assert e["bus_gain_q24"] == gain and not e["bus_pending"]
            assert e["bus_version"] == lane["active_version"] == lane["sample_version"] == version
            assert lane["raw"] == raw and lane["bias_q16"] == bias
            assert e["cal_version"] == 25 and e["state"] == 1 and s["cal_samples"] == 1024
            assert s["current_valid"] and bool(s["valid_mask"] & 16) == (converted is not None)
            if converted is None:
                assert s["vdc_v"] is None
            else:
                assert abs(s["vdc_v"] - converted / 2**24) < 1e-7, s["vdc_v"]
            print("PASS CH5", raw, "B16", bias, "G24", gain, "version", version, "V", s["vdc_v"],
                  "paired", e["sample_bus_valid"], "live", bool(e["flags"] & 8),
                  "sample", s["sample_id"], "tick", s["tick"], "IRQ", packet["r5_frame"])
            return packet

        def read(raw, version, bias, gain, converted):
            self.c.fixture_e4_raw(raw)
            self.c.fixture_advance(3, 0)
            return check_sample(raw, version, bias, gain, converted)

        self.request("an706-bus", 26, 23, 0, 51202)
        for raw in (7864, 11796, 15729):
            read(raw, 26, 0, 51202, raw * 51202)
        # A negative half-count must stay invalid. Positive half ties round to even.
        bias = (100 << 16) + 32768
        self.request("an706-bus", 27, 23, bias, 51199)
        previous = read(100, 27, bias, 51199, None)
        self.c.fixture_e2_stream(0)  # Step IRQ and diagnostic latch separately.
        try:
            for old, new in ((100, 101), (101, 100)):
                self.c.fixture_e4_irq_before_diag(new)
                lag = check_sample(old, 27, bias, 51199, 25600 if old == 101 else None, live=new == 101)
                self.c.fixture_advance(0, 0)
                current = check_sample(new, 27, bias, 51199, 25600 if new == 101 else None)
                assert current["r5_frame"] == lag["r5_frame"] == previous["r5_frame"] + 1
                assert lag["e4"]["flags"] == current["e4"]["flags"]
                for key, step in (("sample_id", 500), ("tick", 5000)):
                    assert previous["sample"][key] == lag["sample"][key] == current["sample"][key] - step
                for packet in (lag, current):
                    assert packet["sample"]["active_enable"] == 23
                    assert packet["sample"]["adc_lanes"][:3] == previous["sample"]["adc_lanes"][:3]
                    assert not packet["sample"]["reference_permitted"]
                previous = current
        finally:
            self.c.fixture_e2_stream(1)
        read(32767, 27, bias, 51199, None)

        self.c.fixture_e4_raw(7864)
        self.c.fixture_e4_gain_error(-2)
        self.request("an706-bus", 28, 23, 0, 51202)
        bad = self.request("sample")
        self.c.fixture_e4_gain_error(0)
        assert bad["e4"]["bus_gain_q24"] == 51200
        assert bad["e4"]["first_reason"] == 24 and bad["e4"]["first_detail"] == 12
        assert not bad["sample"]["valid_mask"] & 16 and bad["sample"]["vdc_v"] is None
        print("PASS CH5 wrong gain readback blocked", bad["e4"])

    def continuous(self, run, folder):
        import csv
        self.events = []
        path = folder / "interrupts.csv"
        self.c.fixture_e4_log(str(path).encode())
        def advance(n, state):
            while n > 0:
                self.request("drive-heartbeat")
                count = min(n, 800)
                self.c.fixture_advance(count, 0)
                n -= count
            e = self.request("status")["e4"]
            assert e["state"] == state, e
            print("STAGE", state, "adopted", e["drive_status"], "angle", e["align_frames"])

        def run_mode(mode, v):
            def cmd(a):
                r = self.request("command", a, mode, self.revision, 0, v if a == 0 else 0, 0, 0, 0)
                assert r["decision"] == 0, r
                return r
            self.revision = cmd(0)["accepted_revision"]
            cmd(2)
            cmd(14)
            advance(10, 6)
            cmd(3)
            advance(1000, 9)
        try:
            self.setup(run)
            self.cmd(19)
            self.cmd(14)
            advance(10, 6)
            self.cmd(6)
            timing = json.loads((run / "motor.json").read_bytes())["values"]["probe_timing"]
            advance(timing["done"] + 500, 8)
            assert "probe" not in self.request("drive-heartbeat")["e4"]
            full = self.request("status")["e4"]
            probe = full["probe"]
            assert full["flags"] & 128 and full["angle_switched"] and full["alignment_exit_ok"]
            assert probe["seen"] == 63 and not probe["error"] and probe["path"] > 0
            assert len(probe["windows"]) == 6 and probe["bias"] != 0
            start = probe["windows"][0]
            for i, window in enumerate(probe["windows"]):
                delay = i * timing["period"]
                assert window[2] - start[2] == delay * 500 and window[3] - start[3] == delay
            print("PROBE", json.dumps(probe))
            self.request("an706-bus", 29, 7, 0, 0, error="NOT_READY")
            run_mode(2, 8)
            self.cmd(17)
            advance(2800, 8)
            run_mode(3, 0)
            self.cmd(20)
            self.c.fixture_advance(2200, 0)
            end = self.request("status")
            assert end["e4"]["state"] == 0 and not end["armed"] and not end["drive_status"] & 31
        finally:
            self.c.fixture_e4_log(None)
            (folder / "transactions.json").write_text(json.dumps(self.events, indent=1))
        boots = {(e["boot"], e["net_boot"]) for e in self.events if e.get("r5_frame")}
        assert len(boots) == 1
        assert len({e["params"] for e in self.events if "params" in e}) == 1
        with path.open() as f:
            rows = list(csv.DictReader(f))
        stages = []
        for row in rows:
            stage = int(row["REL"]) + 2*int(row["EN"]) + 4*int(row["PWM_EN"])
            if not stages or stage != stages[-1]:
                stages.append(stage)
            assert row["reason"] == "0"
        print("CONTINUOUS", boots, len(rows), stages)
        assert stages == [0,1,3,7,3,1,3,7,3,1,3,7,3,1,0]
        self.events = None

    def priority(self, trace=None):
        c = self.c
        c.EthTxPeek.argtypes = (ctypes.POINTER(ctypes.c_size_t),)
        c.EthTxPeek.restype = ctypes.c_void_p

        def take():
            size = ctypes.c_size_t()
            data = ctypes.string_at(c.EthTxPeek(ctypes.byref(size)), size.value)
            c.EthTxConsume(size.value)
            return json.loads(data)

        initial = f"trace-read {trace} 0" if trace else "trace-status"
        queued = f"trace-read {trace} 1" if trace else "command 19 0 0 0 0 0 0 0"
        first = f"{self.n+1} {initial}\n".encode()
        assert c.EthRxTryPush(first, len(first)) == 0 and c.EthNetService() == 1
        # A complete STOP supersedes a pending command or the next block
        # without waiting for the previous TX buffer to drain.
        second = f"{self.n+2} {queued}\n{self.n+3} command 4 0 0 0 0 0 0 0\n".encode()
        assert c.EthRxTryPush(second, len(second)) == 0 and c.EthNetService() == 0
        assert c.fixture_e2_last_pc() == self.n + 3
        pending = take()
        assert pending["id"] == self.n + 1 and c.EthNetService() == 1
        if trace:
            assert pending["index"] == 0 and pending["capture_id"] == trace and pending["records"]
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
    for name in ("formal",):
        run = args.profiles if (args.profiles / "motor_params.h").is_file() else args.profiles / name
        commit = fixture_commit()
        c = build_fixture(args.cc, args.output, 3, unified=True, mbdl4=True, e2=True, e4=True, run=run)
        d = E4(c)
        d.build_commit = commit
        d.continuous(run, args.output)
        d.reopen = True
        d.setup(run)
        h = d.request("drive-heartbeat")["e4"]["heartbeat"]
        assert h == 5000
        d.request("trace-status")
        d.request("sample")
        assert d.request("status")["e4"]["heartbeat"] == h-30
        print("PASS only explicit owner heartbeat renewed", h)
        d.priority()
        d.reopen = True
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
        d.reopen = False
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
        for missing, error in enumerate(("R5_COMMIT_MISMATCH", "R5_COMMIT_MISSING")):
            c.fixture_r5_commit(missing)
            d.request("status", error=error)
            d.request("version", error=error)
            d.request("qep-feedback", "enable", error="R5_INVALID")
            assert not d.cmd(4)["armed"]
            c.fixture_e2_restart()
            c.fixture_r5_commit(missing)
            assert not d.request("version")["data_valid"]
            d.request("version", error=error)
            c.fixture_e2_restart()
            v = d.handshake()
            assert v["a53_commit"] == v["r5_commit"] == commit
            print("PASS", error, "STOP effective, mixed reboot blocked, correct reconnect", v["params"], v["e4_abi"])
        d.setup(run, ch5_only=True)
        d.cmd(25)
        cal = d.request("status")["e4"]["cal_version"]
        assert cal == 25
        for stale in (0, cal - 1):
            d.revision = stale
            d.cmd(26, accept=False)
            e = d.request("status")["e4"]
            assert not e["target"] and not e["flags"] & (32 | 64) and not e["drive_status"] & 0x5f
        d.revision = cal
        d.cmd(26)
        d.cmd(26, accept=False)
        relay = d.request("drive-heartbeat")
        assert relay["e4"]["heartbeat"] == 5000 and relay["drive_status"] & 0x5f == 1 and not relay["armed"]
        assert relay["e4"]["flags"] & 32 and not relay["e4"]["flags"] & 64
        print("PASS CH5 refused missing/stale/duplicate requests, manual REL only, cal_version", cal)
        c.fixture_e2_disconnect()
        d.handshake()
        idle = d.request("status")
        assert not idle["drive_status"] & 31 and not idle["armed"] and not idle["e4"]["target"]
        assert not idle["e4"]["flags"] & (32768 | 32 | 64)
        d.request("drive-heartbeat", error="NOT_ARMED")
        d.cmd(26, accept=False)
        print("PASS CH5 owner lost: relay released, no request or permission restored")
        d.measured_ch5(run)
        c.fixture_bad_pair()
        d.request("status", error="R5_IDENTITY")
        print("PASS mismatched R5 rejected")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O")
    main()
