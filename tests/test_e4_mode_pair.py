"""Production A53/R5/ERT in process with d5 test load and QEP stimuli. No socket."""
import argparse
import json
from pathlib import Path

from test_e4_pair import E4
from test_motor_control_ethernet import Action, Mode, build_fixture, fixture_commit


class Modes(E4):
    def command(self, action, d=0, q=0, angle=0, *, speed=0, position=0, accept=True):
        answer = self.request("command", int(action), int(self.mode), self.revision, position, speed, d, q, angle)
        assert (answer["decision"] == 0) == accept, answer
        return answer["accepted_revision"]

    def select(self, mode, d=0, q=0, angle=0, speed=0):
        self.mode = mode
        self.revision = self.command(Action.SELECT, d, q, angle, speed=speed)
        assert self.command(Action.CONFIRM) == self.revision

    def start_test(self, run, mode=Mode.VOLTAGE, d=0.125, q=0, angle=0, *, start=True):
        self.setup(run, precharge_only=True)
        self.select(mode, d, q, angle)
        self.c.fixture_e4_bus(48000)
        self.c.fixture_advance(10, 0)
        for action in [Action.CLEAR, Action.ARM_MBDL4, Action.RELAY, Action.CONTACT, Action.ENABLE]:
            self.command(action)
        status = self.request("status")
        assert status["drive_status"] & 15 == 3 and status["e4"]["state"] == 6
        if start:
            return self.command(Action.ALIGN_START if mode == Mode.ALIGNMENT else Action.START)

    def run_frames(self, n):
        while n:
            count = min(2000, n)
            self.request("drive-heartbeat")
            self.c.fixture_advance(count, 0)
            n -= count

    def received(self, revision, frames=500):
        self.run_frames(frames)
        packet = self.request("sample")
        s = packet["sample"]
        assert packet["e4"]["state"] in (7, 9) and packet["e4"]["drive_status"] & 15 == 15, packet
        assert s["adopted_mode"] == self.mode and s["adopted_revision"] == revision and revision, s
        assert s["pwm_receipt"] and s["groups"] == 15 and s["foc_reference_version"] == s["p0_version"], s
        assert s["p0_target"] == s["sample_id"] and s["foc_vdc_valid"] and abs(s["foc_vdc_v"] - 48) < 0.01
        if self.mode == Mode.VOLTAGE:
            assert s["adopted_id_a"] is None and s["adopted_iq_a"] is None
            assert s["adopted_ud_v"] == s["ud_ref_v"] and s["adopted_uq_v"] == s["uq_ref_v"]
        elif self.mode == Mode.CURRENT:
            assert s["adopted_id_a"] == s["id_ref_a"] and s["adopted_iq_a"] == s["iq_ref_a"]
        print("adopted", self.mode.name, revision, "sample", s["sample_id"], "angle", s["electrical_angle_rad"],
              "i", s["id_a"], s["iq_a"], "u", s["ud_v"], s["uq_v"])
        return s

    def pause(self):
        self.command(Action.PAUSE)
        self.run_frames(2800)
        status = self.request("status")
        assert status["e4"]["state"] == 8 and status["drive_status"] & 15 == 1

    def full_window(self, action=Action.START, frames=500, **options):
        armed = self.request("trace-start", 31)
        assert armed["active"] and not armed["triggered"] and not armed["count"]
        revision = self.command(action, **options)
        sample = self.received(revision, frames)
        trace = self.request("trace-status")
        assert trace["capture_id"] == armed["capture_id"] and trace["trigger_revision"] == revision
        assert trace["full"] and trace["count"] == 256 and not trace["missed"] and not trace["control_missing"]
        assert trace["triggered"] and not trace["ended_early"] and not trace["discontinuous"]
        assert trace["first_mode"] == self.mode and trace["update_trigger"] == (action == Action.SETPOINT)
        if self.mode == Mode.VOLTAGE:
            assert trace["first_id_ref_a"] is None and trace["first_iq_ref_a"] is None
            assert trace["first_ud_ref_v"] == sample["ud_ref_v"] and trace["first_uq_ref_v"] == sample["uq_ref_v"]
        return sample

    def exercise(self, run):
        self.start_test(run, start=False)
        first = self.full_window()
        revision = first["adopted_revision"]
        assert first["fixed_angle"] and first["ud_ref_v"] == first["ud_v"] == 0.125 and first["id_ref_a"] is None
        assert abs(first["id_a"] - 0.125/1.45) < 0.005
        self.command(Action.SETPOINT, 0.5001, accept=False)
        self.received(revision, frames=5)
        reverse = self.received(self.command(Action.SETPOINT, -0.25, 0.125, -1.25))
        assert reverse["adopted_angle_rad"] == -1.25 and reverse["ud_v"] == -0.25 and reverse["uq_v"] == 0.125
        assert reverse["id_a"] < 0 < reverse["iq_a"]
        assert len({reverse[f"duty_{axis}_q30"] for axis in "uvw"}) == 3
        self.pause()
        self.select(Mode.CURRENT, -0.25, 0.5, -0.5)
        self.command(Action.ENABLE)
        current = self.full_window()
        assert current["fixed_angle"] and current["ud_ref_v"] is None
        assert abs(current["id_a"] + 0.25) < 0.005 and abs(current["iq_a"] - 0.5) < 0.005
        zero = self.received(self.command(Action.SETPOINT))
        assert abs(zero["id_a"]) < 0.005 and abs(zero["iq_a"]) < 0.005
        self.pause()
        self.select(Mode.ALIGNMENT)
        self.command(Action.ENABLE)
        ramp = self.full_window(Action.ALIGN_START, 2500)
        assert ramp["fixed_angle"] and ramp["alignment_state"] == 1 and ramp["id_a"] > 0.1
        self.run_frames(40500)
        ready = self.request("status")
        assert ready["e4"]["state"] == 8 and ready["e4"]["flags"] & 128
        self.select(Mode.SPEED, speed=10)
        self.command(Action.ENABLE)
        speed = self.full_window()
        assert not speed["fixed_angle"] and 0 < speed["speed_ref_mm_s"] < 10 and speed["iq_ref_a"] > 0
        reverse = self.received(self.command(Action.SETPOINT, speed=-15), 2150)
        assert reverse["adopted_speed_mm_s"] == -15 and reverse["speed_ref_mm_s"] == -15 and reverse["iq_ref_a"] < 0
        zero = self.received(self.command(Action.SETPOINT), 1800)
        assert abs(zero["speed_ref_mm_s"]) < 1e-6
        self.pause()
        self.select(Mode.POSITION)
        self.command(Action.ENABLE)
        position = self.full_window(frames=600)
        assert position["host_ready"] and position["position_ref_mm"] == position["position_mm"]
        target = self.full_window(Action.SETPOINT, 3000, position=-2)
        assert target["adopted_position_mm"] == -2 and target["position_ref_mm"] < 0 and target["iq_ref_a"] < 0
        self.command(Action.SETPOINT, position=1, accept=False)
        self.run_frames(2500)
        assert not self.request("sample")["sample"]["host_ready"]  # reference alone cannot prove arrival
        self.c.fixture_move(-2, 1000)
        self.run_frames(600)
        arrived = self.request("sample")["sample"]
        assert arrived["host_ready"] and arrived["position_mm"] == -2
        reverse = self.full_window(Action.SETPOINT, 3200, position=1)
        assert reverse["adopted_position_mm"] == 1 and reverse["position_ref_mm"] > -2
        trace = self.request("trace-status")
        self.request("trace-read", trace["capture_id"], 0, error="STOP_FIRST")
        self.command(Action.END)
        self.c.fixture_advance(3000, 0)
        assert self.request("status")["e4"]["state"] == 0
        for i in range(256):
            row = self.request("trace-read", trace["capture_id"], i)["records"][0]
            assert row["sample_id"] == trace["trigger_id"] + i * 500 and row["tick"] == trace["trigger_tick"] + i * 5000
            assert row["adopted_revision"] == trace["trigger_revision"] and row["adopted_position_mm"] == 1
            assert row["groups"] == 15 and row["pwm_receipt"] and row["foc_reference_version"] == row["p0_version"]
        print("PASS 256 records after END", trace["trigger_id"], trace["trigger_tick"], row["sample_id"])
        print("PASS E4 mode command, P0, synthetic electrical response, PAUSE, END")

    def delayed_fault(self, run):
        self.reopen = True
        self.received(self.start_test(run))
        self.request("fault-sample", error="FAULT_UNAVAILABLE")
        self.c.fixture_e4_trip(2, 500)
        # The live outlier lasts one frame. Query after the 512-slot history
        # has wrapped, without arming, reading or freezing a Trace.
        self.c.fixture_advance(600, 0)
        e = self.request("status")["e4"]
        assert e["first_reason"] == 13 and e["first_phase"] == 2 and not (e["drive_status"] & 15), e
        signed = -500 * 58182
        assert e["first_signed_q24"] == signed and e["first_peak_q24"] == -signed, e
        assert e["first_i_limit_q24"] == 1.5 * 2**24
        self.command(Action.STOP)
        fault = self.request("fault-sample")["sample"]
        assert fault["sample_id"] == e["first_sample"] and fault["current_valid"], fault
        assert fault["adc_lanes"][1]["raw"] == 10812 + 500 and abs(fault["ib_a"] - signed / 2**24) < 1e-6
        live = self.request("sample")["sample"]
        assert live["sample_id"] != e["first_sample"] and live["adc_lanes"][1]["raw"] == 10812
        print("PASS E4 no-Trace first fault", e["first_sample"], fault["ib_a"], "A, later", live["sample_id"])
        self.reset_fault()

    def reset_fault(self):
        self.command(Action.ACK_FAULT)
        self.c.fixture_advance(2, 0)
        self.request("fault-sample", error="FAULT_UNAVAILABLE")
        state = self.request("status")
        assert not state["armed"] and not state["selection_confirmed"] and not state["drive_status"] & 31
        self.command(Action.START, accept=False)
        self.reopen = False

    def position_ready_race(self, run):
        self.start_test(run, mode=Mode.ALIGNMENT, d=0)
        self.run_frames(43100)
        self.select(Mode.POSITION, d=0.125)
        self.command(Action.ENABLE)
        previous = self.command(Action.START)
        assert self.received(previous, 600)["host_ready"]
        self.c.fixture_e2_stream(0)
        try:
            # Synchronize to one ERT 10 ms in-position check. Drift just
            # beyond the 20 um tolerance, then return and settle 599 frames.
            self.c.fixture_move(21, 1)
            for _ in range(100):
                if not self.request("sample")["sample"]["host_ready"]:
                    break
                self.c.fixture_advance(1, 0)
            else:
                raise AssertionError("No ERT readiness check")
            self.c.fixture_move(-21, 1)
            self.c.fixture_advance(598, 0)
            assert self.request("sample")["sample"]["host_ready"]
            self.request("trace-start", 31)
            rejected = self.command(Action.SETPOINT, d=0.375, position=1)
            self.c.fixture_move(21, 1)  # next ERT check withdraws Ready
            for frames in (1, 110):
                self.c.fixture_advance(frames, 0)
                s = self.request("sample")["sample"]
                assert s["host_receipt_revision"] == rejected and s["host_status"] == 3
                assert s["adopted_revision"] == previous and s["adopted_position_mm"] == 0
                assert s["adopted_id_a"] == s["id_ref_a"] == 0.125, s
            assert not self.request("trace-status")["triggered"]
            self.c.fixture_move(-21, 1)
            self.c.fixture_advance(600, 0)
            same = self.command(Action.SETPOINT, d=-0.25)  # same position, id only
            s = self.received(same)
            assert s["host_status"] == 5 and s["adopted_position_mm"] == 0 and s["id_ref_a"] == -0.25
            assert self.request("trace-status")["trigger_revision"] == same
            sent = self.command(Action.SETPOINT, d=-0.125, position=1)
            s = self.received(sent)
            assert s["host_status"] == 2 and s["adopted_position_mm"] == 1 and s["id_ref_a"] == -0.125
            self.command(Action.STOP)
            print("PASS position Ready race, retained 0 mm and 0.125 A, revisions", previous, rejected, same, sent)
        finally:
            self.c.fixture_e2_stream(1)

    def trace_fault(self, run, *, update):
        previous = self.start_test(run, start=update)
        if update:
            self.received(previous)
        # Separate IPC calls from the PL clock to check each individual IRQ.
        self.c.fixture_e2_stream(0)
        try:
            armed = self.request("trace-start", 31)
            assert armed["update_trigger"] == update and armed["active"] and not armed["count"]
            if update:
                self.command(Action.SETPOINT, 0.65, accept=False)
                self.c.fixture_advance(5, 0)
                assert not self.request("trace-status")["triggered"]
            before = self.request("sample")["sample"]
            revision = self.command(Action.SETPOINT, -0.25) if update else self.command(Action.START)
            self.c.fixture_advance(1, 0)
            dispatched = self.request("sample")["sample"]
            assert dispatched["command_revision"] == revision
            assert dispatched["adopted_revision"] == (previous or 0)
            assert not self.request("trace-status")["triggered"]
            self.c.fixture_advance(3, 0)
            live = self.request("trace-status")
            assert live["triggered"] and live["count"] == 3 and live["trigger_revision"] == revision
            assert live["trigger_id"] == before["sample_id"] + 1000 == dispatched["accepted_target"]
            assert live["trigger_tick"] == before["tick"] + 10000
            if update:
                # Withhold one diagnostic latch, keep the IRQ and P0 clock
                # running. This hole must not become a duplicate or a zero.
                self.c.fixture_e4_irq_before_diag(before["adc_lanes"][4]["raw"])
                self.c.fixture_advance(4, 0)
            phase, delta = (3, 500) if update else (1, -500)
            self.c.fixture_e4_trip(phase, delta)
            self.c.fixture_advance(600, 0)
            info = self.request("trace-status")
            assert info["ended_early"] and not info["active"] and not info["full"]
            assert info["discontinuous"] == update and info["missed"] == int(update) and not info["duplicates"]
            assert info["count"] == (8 if update else 4) and info["control_missing"] == 1
            e = info["e4"]
            assert e["state"] == 11 and not e["drive_status"] & 15
            assert e["first_reason"] == 13 and e["first_phase"] == phase
            assert e["first_signed_q24"] == -58182 * delta and e["first_i_limit_q24"] == 25165824
            self.command(Action.STOP)
            self.c.fixture_advance(10, 0)
            last = self.request("fault-sample")["sample"]
            assert last["sample_id"] == e["first_sample"] and last["raw_valid"] and last["current_valid"]
            lane = last["adc_lanes"][phase - 1]
            assert lane["raw"] - (lane["bias_q16"] >> 16) == delta
            assert last["ic_a" if update else "ia_a"] == e["first_signed_q24"] / 2**24
            rows = [self.request("trace-read", info["capture_id"], i)["records"][0]
                    for i in range(info["count"])]
            assert rows[-1] == last
            assert rows[0]["p0_version"] == rows[0]["foc_reference_version"] == dispatched["accepted_version"]
            assert rows[0]["stage_readback"] == (63 if update else 55)
            assert all(r["adopted_revision"] == revision and r["pwm_receipt"] and
                       r["ud_ref_v"] == (-0.25 if update else 0.125) for r in rows[:-1])
            offsets = [0, 1, 2, 4, 5, 6, 7, 8] if update else [0, 1, 2, 3]
            assert [(r["sample_id"], r["tick"]) for r in rows] == [
                (live["trigger_id"] + n * 500, live["trigger_tick"] + n * 5000) for n in offsets]
            print("PASS", "update" if update else "start", live["trigger_id"], live["trigger_tick"],
                  "rev", revision, "count", info["count"], "missed", info["missed"],
                  "trip", phase, e["first_sample"], e["first_signed_q24"])
            self.reset_fault()
        finally:
            self.c.fixture_e2_stream(1)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O")
    parser = argparse.ArgumentParser()
    parser.add_argument("--cc", required=True)
    parser.add_argument("--profiles", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True)
    run = args.profiles
    commit = fixture_commit()
    dll = build_fixture(args.cc, args.output, 3, unified=True, mbdl4=True, e2=True, e4=True, run=run)
    session = Modes(dll)
    session.build_commit = commit
    session.wire = []
    try:
        session.exercise(run)
        session.delayed_fault(run)
        session.trace_fault(run, update=False)
        session.trace_fault(run, update=True)
        session.position_ready_race(run)
    finally:
        (args.output / "mode-wire.json").write_text(json.dumps(session.wire, indent=1))
