"""Production A53/R5/ERT in process, d5 test load and stationary QEP. No socket."""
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
        print("adopted", self.mode.name, revision, "sample", s["sample_id"], "angle", s["electrical_angle_rad"],
              "i", s["id_a"], s["iq_a"], "u", s["ud_v"], s["uq_v"])
        return s

    def pause(self):
        self.command(Action.PAUSE)
        self.run_frames(2800)
        status = self.request("status")
        assert status["e4"]["state"] == 8 and status["drive_status"] & 15 == 1

    def exercise(self, run):
        revision = self.start_test(run)
        first = self.received(revision)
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
        current = self.received(self.command(Action.START))
        assert current["fixed_angle"] and current["ud_ref_v"] is None
        assert abs(current["id_a"] + 0.25) < 0.005 and abs(current["iq_a"] - 0.5) < 0.005
        zero = self.received(self.command(Action.SETPOINT))
        assert abs(zero["id_a"]) < 0.005 and abs(zero["iq_a"]) < 0.005
        self.pause()
        self.select(Mode.ALIGNMENT)
        self.command(Action.ENABLE)
        ramp = self.received(self.command(Action.ALIGN_START), 2500)
        assert ramp["fixed_angle"] and ramp["alignment_state"] == 1 and ramp["id_a"] > 0.1
        self.run_frames(40500)
        ready = self.request("status")
        assert ready["e4"]["state"] == 8 and ready["e4"]["flags"] & 128
        self.select(Mode.SPEED, speed=10)
        self.command(Action.ENABLE)
        speed = self.received(self.command(Action.START))
        assert not speed["fixed_angle"] and 0 < speed["speed_ref_mm_s"] < 10 and speed["iq_ref_a"] > 0
        self.pause()
        self.select(Mode.POSITION)
        self.command(Action.ENABLE)
        position = self.received(self.command(Action.START), 600)
        assert position["host_ready"] and position["position_ref_mm"] == position["position_mm"]
        target = self.received(self.command(Action.SETPOINT, position=-2), 3000)
        assert target["adopted_position_mm"] == -2 and target["position_ref_mm"] < 0 and target["iq_ref_a"] < 0
        self.command(Action.END)
        self.c.fixture_advance(3000, 0)
        assert self.request("status")["e4"]["state"] == 0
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
    finally:
        (args.output / "mode-wire.json").write_text(json.dumps(session.wire, indent=1))
