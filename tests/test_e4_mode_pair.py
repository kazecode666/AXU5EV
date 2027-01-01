"""Production A53/R5/ERT in process with d6 test load and QEP stimuli. No socket."""
import argparse
import csv
import json
from pathlib import Path

from test_e4_pair import E4
from test_motor_control_ethernet import Action, Mode, build_fixture, fixture_commit


class Modes(E4):
    saved = 0
    folder = None

    def arm_window(self, mask=31):
        return self.request("trace-start", mask, self.saved)

    def download(self):
        trace = self.request("trace-status")
        number = trace["capture_id"]
        assert not trace["active"] and trace["count"] and trace["triggered"]
        rows = []
        for i in range(trace["count"]):
            if i % 64 == 0:
                self.request("drive-heartbeat")
            packet = self.request("trace-read", number, i)
            assert packet["capture_id"] == number and packet["next_index"] == i + 1
            assert packet["e4"]["state"] == 8 and packet["e4"]["drive_status"] & 127 == 49
            row = packet["records"][0]
            assert row["tick"] == trace["trigger_tick"] + i * 5000
            assert row["sample_id"] == (trace["trigger_id"] + i * 500) % 2**32
            rows.append(row)
        if self.folder:
            path = self.folder / f"ready-{number}.json"
            path.write_text(json.dumps({"trace": trace, "rows": rows}, indent=1))
            assert json.loads(path.read_text())["rows"] == rows
        self.saved = number
        print("PASS READY", number, len(rows), rows[0]["tick"], rows[-1]["tick"])
        return rows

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
        assert 0 < s["adopted_tick"] <= s["tick"]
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
        armed = self.arm_window()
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

    def limit(self, requested, active=None):
        answer = self.request("command", int(Action.LIMIT), 0, 0, 0, requested, 0, 0, 0)
        assert (answer["decision"] == 0) == (active is None), answer
        assert answer["e4"]["v_limit"] == (requested if active is None else active)
        return answer

    def ptp(self, target, *, b=0, pos=28, v=26, a=200, j=1000, repeat=0, count=0, dwell=0,
            accept=True, d=0):
        reply = self.request("command", int(Action.PTP), int(Mode.POSITION), self.revision, target, 0,
                             d, 0, 0, b, pos, v, a, j, repeat, count, dwell)
        assert (reply["decision"] == 0) == accept, reply
        if accept:
            p = reply["e4"]["ptp"]
            assert (p["a_mm"], p["b_mm"], p["v_pos"], p["v_traj"], p["a_traj"], p["j_traj"],
                    p["repeat"], p["count"], p["dwell_ms"]) == (target, b, pos, v, a, j, repeat, count, dwell)
        return reply["accepted_revision"]

    def stop_during_download(self, run):
        self.start_test(run, start=False)
        self.full_window()
        self.pause()
        number = self.request("trace-status")["capture_id"]
        self.priority(number)
        self.c.fixture_advance(10, 0)
        assert self.request("status")["e4"]["state"] == 0
        trace = self.request("trace-status")
        assert trace["capture_id"] == number and trace["count"] == 256
        for i in range(256):
            assert self.request("trace-read", number, i)["records"][0]["tick"] == trace["trigger_tick"] + 5000*i
        self.saved = number
        print("PASS STOP preempted queued READY download, original 256 records still intact")

    def motion(self, run):
        path = self.folder / "motion-irq.csv"
        self.c.fixture_e4_log(str(path).encode())
        try:
            self.run_motion(run)
        finally:
            self.c.fixture_e4_log(None)
        active = ready = 0
        with path.open() as handle:
            for row in csv.DictReader(handle):
                state = int(row["state"])
                assert not int(row["reason"])
                if 4 <= state <= 10:
                    assert row["id"] == row["applied_target"]
                    assert int(row["version"]) == int(row["applied_version"]) + 1
                    assert row["zero"] == "25" and row["bus"] == "28"
                    active += 1
                    if state == 8:
                        assert row["REL"] == "1" and row["EN"] == row["PWM_EN"] == "0"
                        ready += 1
        assert active > 100000 and ready > 5000
        print("PASS", active, "consecutive commit and P0 pairs,", ready, "READY frames")

    def run_motion(self, run):
        self.setup(run, precharge_only=True)
        self.mode, self.revision = Mode.IDLE, 0
        self.c.fixture_e4_bus(48000)
        self.c.fixture_advance(10, 0)
        self.limit(0, 20)
        self.limit(31, 20)
        for action in (Action.CLEAR, Action.ARM_MBDL4, Action.RELAY, Action.CONTACT):
            self.command(action)
        state = self.request("status")
        assert state["armed"] and not state["selection_confirmed"] and state["e4"]["state"] == 5
        self.command(Action.ENABLE, accept=False)
        self.command(Action.ALIGN_START, accept=False)
        self.select(Mode.ALIGNMENT)
        self.command(Action.ENABLE)
        self.arm_window(47)
        self.command(Action.ALIGN_START)
        timing = json.loads((run / "motor.json").read_bytes())["values"]["probe_timing"]
        self.run_frames(timing["period"])
        assert not self.request("trace-status")["triggered"]
        self.run_frames(timing["done"] - timing["period"] + 1000)
        trace = self.request("trace-status")
        e = trace["e4"]
        assert e["alignment_exit_ok"] == e["angle_switched"] == 1 and e["align_frames"] == timing["done"]
        assert e["state"] == 8 and e["cal_version"] == 25 and e["bus_version"] == 28 and e["flags"] & 128
        assert trace["triggered"] and trace["unload_trigger"] and trace["ended_early"]
        assert trace["trigger_id"] == e["exit_sample"] + 500 and e["pwm_off_sample"] < e["en_off_sample"]
        peaks = {p["step"] for p in e["speed_peaks"] if p["state"] == 7 and p["trip_enabled"]}
        assert peaks == {1, 2, 3, 4}, e
        self.request("trace-start", 15, error="TRACE_BUSY")
        self.request("trace-start", 15, trace["capture_id"] + 1, error="TRACE_BUSY")
        self.request("trace-read", trace["capture_id"] + 1, 0, error="TRACE_UNAVAILABLE")
        first = self.download()
        assert first[0]["stage_readback"] & 15 == 15 and first[-1]["stage_readback"] & 15 == 1

        self.select(Mode.CURRENT, d=0.125)
        self.command(Action.ENABLE)
        self.request("trace-read", self.saved, 0, error="STOP_FIRST")
        sample = self.full_window()
        assert not sample["fixed_angle"] and abs(sample["id_a"] - 0.125) < 0.005
        self.pause()
        second = self.download()
        assert first[-1]["tick"] < second[0]["tick"] and len(second) == 256
        self.limit(30)
        self.select(Mode.SPEED, speed=-30)
        self.limit(25)
        assert not self.request("status")["selection_confirmed"]
        self.command(Action.ENABLE, accept=False)
        self.limit(30)
        self.select(Mode.SPEED, speed=-30)
        self.command(Action.ENABLE)
        full = self.received(self.command(Action.START), 3200)
        assert full["speed_ref_mm_s"] == -30 and full["v_limit"] == 30 and full["v_trip"] == 100
        self.command(Action.SETPOINT, speed=31, accept=False)
        self.limit(10)
        self.run_frames(500)
        packet = self.request("sample")
        s = packet["sample"]
        assert packet["e4"]["v_transition"] and -26 < s["speed_ref_mm_s"] < -24
        assert s["adopted_speed_mm_s"] == -10 and s["adopted_revision"] != full["adopted_revision"]
        self.limit(31, 10)
        self.run_frames(1600)
        assert not self.request("status")["e4"]["v_transition"]
        self.limit(30)
        late = self.received(s["adopted_revision"], 400)
        assert late["speed_ref_mm_s"] == late["adopted_speed_mm_s"] == -10
        print("PASS applied limits -30 ->", s["speed_ref_mm_s"], "-> -10, no restore")
        self.received(self.command(Action.SETPOINT, speed=-30), 2200)
        self.c.fixture_e2_stream(0)
        try:
            self.arm_window(47)
            self.command(Action.PAUSE)
            self.run_frames(3000)
            for elapsed in range(3000, 3500):
                if self.request("status")["e4"]["state"] == 8:
                    break
                self.c.fixture_advance(1, 0)
            else:
                raise AssertionError("Withdrawal did not finish within 350 ms")
            print("PASS -30 -> READY", elapsed, "frames")
        finally:
            self.c.fixture_e2_stream(1)

        trace = self.request("trace-status")
        assert trace["unload_trigger"] and trace["triggered"] and not trace["missed"]
        offset = (trace["trigger_id"] - trace["e4"]["exit_sample"]) // 500
        assert 2900 < offset < 3100
        print("PASS speed unload trigger at frame", offset)
        self.download()
        self.c.fixture_move(1, 70)
        self.run_frames(200)
        self.select(Mode.POSITION)
        self.command(Action.ENABLE)
        start = self.command(Action.START)
        self.ptp(0.17, accept=False)
        hold = self.received(start, 700)
        assert hold["host_ready"] and abs(hold["adopted_position_mm"] - .07) < 1e-10
        for invalid in (dict(v=29), dict(pos=31), dict(a=201), dict(j=1001), dict(count=1),
                        dict(repeat=1, b=.17), dict(repeat=1, b=111), dict(repeat=1, dwell=60001)):
            self.ptp(.17, accept=False, **invalid)
        self.c.fixture_e2_stream(0)
        try:
            self.position_plans()
            self.command(Action.END)
            self.c.fixture_advance(4000, 0)
            state = self.request("status")
            assert state["e4"]["state"] == 0 and not state["armed"] and not state["drive_status"] & 31
        finally:
            self.c.fixture_e2_stream(1)
        self.reopen = True
        print("PASS manual supply without selection, ALIGN, CURRENT, SPEED, POSITION, END")

    def arrival_cases(self, from_b):
        # Simulate sparse sample polling. No PC poll at the reversing edge.
        cases = {"first-a": from_b}
        for dwell in (0, 20, 300):
            rows = [self.request("sample")]
            self.ptp(.17, b=.07, repeat=1, count=2, dwell=dwell)
            for i, sign in enumerate((-1, 1, -1, 1)):
                self.run_frames(5100)
                moving = self.request("sample")
                rows.append(moving)
                assert not moving["sample"]["host_ready"]
                leg = 2 if sign < 0 else 3
                assert moving["sample"]["ptp_leg"] == leg
                self.request("drive-heartbeat")
                self.c.fixture_move(sign, 100)
                self.run_frames(300)
                rows.append(self.request("sample"))
                assert not rows[-1]["sample"]["host_ready"]
                self.run_frames(350 + dwell * 10)
                packet = self.request("sample")
                rows.append(packet)
                p = packet["e4"]["ptp"]
                assert p["arrival_revision"] == moving["sample"]["adopted_revision"]
                assert p["arrival_leg"] == leg and p["cycles"] == (i+1)//2
                assert bool(packet["sample"]["host_ready"]) == (i == 3)
                assert p["phase"] == (3 if i == 3 else 1)
            cases[f"dwell-{dwell}"] = rows

        for count in (2, 0):
            for cancel_leg in (2, 3):
                for dwell in (False, True):
                    rows = [self.request("sample")]
                    self.ptp(.17, b=.07, repeat=1, count=count, dwell=300)
                    for leg in range(2, cancel_leg+1):
                        self.run_frames(5100)
                        rows.append(self.request("sample"))
                        s = rows[-1]["sample"]
                        assert s["ptp_leg"] == leg and not s["host_ready"] and not s["ptp_cycles"]
                        if leg == cancel_leg and not dwell:
                            self.command(Action.CANCEL_PTP)
                            rows.append(self.request("sample"))
                            assert not rows[-1]["e4"]["ptp"]["cycles"]
                        self.request("drive-heartbeat")
                        self.c.fixture_move(-1 if leg == 2 else 1, 100)
                        self.run_frames(650)
                        rows.append(self.request("sample"))
                        if leg != cancel_leg:
                            self.run_frames(3000)
                        elif dwell:
                            assert rows[-1]["e4"]["ptp"]["phase"] == 2
                            self.command(Action.CANCEL_PTP)
                    self.run_frames(7000)
                    rows.append(self.request("sample"))
                    p, held = rows[-1]["e4"]["ptp"], rows[-1]["sample"]
                    assert p["phase"] == 4 and held["host_ready"] and p["cycles"] == cancel_leg-2
                    assert held["ptp_cycles"] == p["cycles"] and p["arrival_leg"] == cancel_leg
                    assert p["arrival_revision"] == held["adopted_revision"] == s["adopted_revision"]
                    assert held["adopted_position_mm"] == (.07 if cancel_leg == 2 else .17)
                    cases[f"cancel-{count}-{cancel_leg}-{int(dwell)}"] = rows
                    if cancel_leg == 2:
                        revision = self.ptp(.17)
                        self.run_frames(5100)
                        self.request("drive-heartbeat")
                        self.c.fixture_move(1, 100)
                        assert self.received(revision, 650)["host_ready"]
        (self.folder / "arrivals.json").write_text(json.dumps(cases))
        print("PASS sparse 0/20/300 ms x2 and 8 cancellations with no further MOVE")

    def position_plans(self):
        for target, sign in ((20.07, 1), (.07, -1)):
            revision = self.ptp(target)
            self.c.fixture_advance(1, 0)
            dispatched = self.request("sample")["sample"]
            assert dispatched["host_receipt_revision"] == revision and dispatched["host_status"] == 2
            assert dispatched["adopted_revision"] != revision and not dispatched["ptp_tick"]
            self.c.fixture_advance(1, 0)
            adopted = self.request("sample")["sample"]
            assert adopted["adopted_revision"] == revision and adopted["adopted_position_mm"] == target
            assert adopted["tick"] == adopted["adopted_tick"] == adopted["ptp_tick"] == dispatched["tick"] + 5000
            self.limit(25, 30)
            self.ptp(.17, accept=False)
            self.command(Action.SETPOINT, position=.17, accept=False)
            s = self.received(revision, 5000)
            print("PTP", target, "tick", s["ptp_tick"], "plan", s["v_plan_mm_s"],
                  "position loop", s["position_loop_speed_ref_mm_s"], "ref", s["speed_ref_mm_s"])
            assert abs(s["v_plan_mm_s"] - sign * 26) < 1e-6
            assert s["position_loop_speed_ref_mm_s"] == s["speed_ref_mm_s"] == sign * 28
            self.run_frames(8000)
            assert self.request("sample")["e4"]["ptp"]["phase"] == 1
            for _ in range(5):
                self.request("drive-heartbeat")
                self.c.fixture_move(sign * 2, 2000)
            self.run_frames(600)
            done = self.request("sample")
            assert done["e4"]["ptp"]["phase"] == 3 and done["sample"]["host_ready"]
            self.limit(5)
            same = self.received(revision, 600)
            assert abs(same["position_ref_mm"] - target) < 1e-9 and abs(same["v_plan_mm_s"]) < 1e-9
            assert same["v_pos"] == 5
            self.limit(30)
            assert self.received(revision, 50)["v_pos"] == 28

        from_b = [self.request("sample")]
        revision = self.ptp(.17, b=.07, v=6, a=60, j=500, repeat=1, count=2, dwell=20)
        for i, (leg, cycles) in enumerate(((1, 0), (2, 0), (3, 1), (2, 1), (3, 2))):
            sign = -1 if leg == 2 else 1
            self.run_frames(850)
            from_b.append(self.request("sample"))
            sample = from_b[-1]["sample"]
            assert sample["ptp_leg"] == leg and 0 < sign * sample["v_plan_mm_s"] < 6
            assert sample["adopted_position_mm"] == (.07 if leg == 2 else .17)
            if not i:
                assert sample["adopted_revision"] == revision
            self.run_frames(5200)
            waiting = self.request("sample")
            assert not waiting["sample"]["host_ready"] and waiting["e4"]["ptp"]["leg"] == leg
            assert waiting["e4"]["ptp"]["phase"] == 1  # elapsed trajectory does not authorize reversal
            self.request("drive-heartbeat")
            self.c.fixture_move(sign, 100)
            for _ in range(600):
                self.c.fixture_advance(1, 0)
                if self.request("sample")["sample"]["host_ready"]:
                    break
            else:
                raise AssertionError("Position never settled")
            from_b.append(self.request("sample"))
            arrived = from_b[-1]["e4"]["ptp"]
            assert arrived["cycles"] == cycles
            if i == 4:
                assert arrived["phase"] == 3 and arrived["target_mm"] == .17
                break
            assert arrived["phase"] == 2 and arrived["dwell_left_ms"] == 20
            self.c.fixture_advance(199, 0)
            p = self.request("sample")["e4"]["ptp"]
            assert p["leg"] == leg and p["dwell_left_ms"] == 1 and p["phase"] == 2
            self.c.fixture_advance(3, 0)
            assert self.request("sample")["sample"]["adopted_revision"] != sample["adopted_revision"]

        self.arrival_cases(from_b)
        revision = self.ptp(.17, b=.07, repeat=1)
        s = self.received(revision, 600)
        assert s["ptp_leg"] == 2 and not s["ptp_cycles"] and s["adopted_position_mm"] == .07
        self.command(Action.CANCEL_PTP)
        self.limit(20, 30)
        self.c.fixture_move(-1, 100)
        held = self.received(revision, 9000)
        assert held["host_ready"] and held["ptp_phase"] == 4 and held["adopted_position_mm"] == .07
        self.received(self.command(Action.SETPOINT, d=.125, position=.07))
        print("PASS positive and negative PTP, short segments, two cycles, 20 ms dwell and continuous cancel")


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
        self.download()
        self.select(Mode.CURRENT, -0.25, 0.5, -0.5)
        self.command(Action.ENABLE)
        current = self.full_window()
        assert current["fixed_angle"] and current["ud_ref_v"] is None
        assert abs(current["id_a"] + 0.25) < 0.005 and abs(current["iq_a"] - 0.5) < 0.005
        zero = self.received(self.command(Action.SETPOINT))
        assert abs(zero["id_a"]) < 0.005 and abs(zero["iq_a"]) < 0.005
        self.pause()
        self.download()
        self.select(Mode.ALIGNMENT)
        self.command(Action.ENABLE)
        ramp = self.full_window(Action.ALIGN_START, 2500)
        assert ramp["fixed_angle"] and ramp["alignment_state"] == 1 and ramp["id_a"] > 0.1
        self.run_frames(40500)
        ready = self.request("status")
        assert ready["e4"]["state"] == 8 and ready["e4"]["flags"] & 128
        self.download()
        self.select(Mode.SPEED, speed=10)
        self.command(Action.ENABLE)
        speed = self.full_window()
        assert not speed["fixed_angle"] and 0 < speed["speed_ref_mm_s"] < 10 and speed["iq_ref_a"] > 0
        reverse = self.received(self.command(Action.SETPOINT, speed=-15), 2150)
        assert reverse["adopted_speed_mm_s"] == -15 and reverse["speed_ref_mm_s"] == -15 and reverse["iq_ref_a"] < 0
        zero = self.received(self.command(Action.SETPOINT), 1800)
        assert abs(zero["speed_ref_mm_s"]) < 1e-6
        self.pause()
        self.download()
        self.select(Mode.POSITION)
        self.command(Action.ENABLE)
        position = self.received(self.command(Action.START), 600)
        assert position["host_ready"] and position["position_ref_mm"] == position["position_mm"]
        target = self.received(self.command(Action.SETPOINT, position=-2), 3000)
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
        self.saved = trace["capture_id"]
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
        self.limit(30)
        self.select(Mode.POSITION, d=0.125)
        self.command(Action.ENABLE)
        previous = self.command(Action.START)
        assert self.received(previous, 600)["host_ready"]
        for target, sign in ((-.1, -1), (0, 1)):
            previous = self.ptp(target, d=.125, pos=1, v=1)
            self.c.fixture_move(sign, 100)
            held = self.received(previous, 6000)
            assert held["host_ready"] and held["ptp_phase"] == 3 and held["v_pos"] == 1
        self.c.fixture_e2_stream(0)
        try:
            self.arm_window()
            for ptp in (True, False):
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
                rejected = (self.ptp(1, d=.375, pos=30, v=25, repeat=1, b=-1) if ptp else
                            self.command(Action.SETPOINT, d=.375, position=1))
                # 400 um / 5 ms is below the speed trip but demands -1.9 mm/s.
                # Neither the rejected MOVE nor its first sample can lift the
                # existing 1 mm/s position-loop limit.
                self.c.fixture_move(400, 1)
                for frames in (0, 110):
                    if frames:
                        self.c.fixture_advance(frames, 0)
                    s = self.request("sample")["sample"]
                    assert s["host_receipt_revision"] == rejected and s["host_status"] == 3
                    print("Ready race", ptp, frames, s["host_status"], s["position_loop_speed_ref_mm_s"])
                    assert s["position_loop_speed_ref_mm_s"] == -1 and s["v_pos"] == 1
                    assert s["ptp_phase"] == (5 if ptp else 0) and not s["ptp_tick"]
                    assert s["adopted_revision"] == previous and s["adopted_position_mm"] == 0
                    assert s["adopted_id_a"] == s["id_ref_a"] == 0.125, s
                assert not self.request("trace-status")["triggered"]
                self.ptp(1, d=.375, pos=20, v=18, accept=False)
                self.command(Action.SETPOINT, d=.375, position=1, accept=False)
                self.c.fixture_move(-400, 1)
                self.c.fixture_advance(600, 0)
                self.limit(10)
                self.limit(30)
                restored = self.received(previous, 20)
                assert restored["host_ready"] and restored["v_pos"] == 1 and restored["position_ref_mm"] == 0
            same = self.command(Action.SETPOINT, d=-0.25)  # same position, id only
            s = self.received(same)
            assert s["host_status"] == 5 and s["adopted_position_mm"] == 0 and s["id_ref_a"] == -0.25
            assert s["v_pos"] == 1
            assert self.request("trace-status")["trigger_revision"] == same
            sent = self.command(Action.SETPOINT, d=-0.125, position=1)
            s = self.received(sent)
            assert s["host_status"] == 2 and s["adopted_position_mm"] == 1 and s["id_ref_a"] == -0.125
            assert s["v_pos"] == 30
            self.c.fixture_move(1, 1000)
            assert self.received(sent, 6000)["host_ready"]
            resumed = self.ptp(-19, pos=27, v=25)
            s = self.received(resumed, 5000)
            assert s["host_status"] == 2 and s["v_pos"] == 27 and abs(s["v_plan_mm_s"] + 25) < 1e-6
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
            armed = self.arm_window()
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
            self.saved = info["capture_id"]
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
    parser.add_argument("--motion-only", action="store_true")
    parser.add_argument("--profiles", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True)
    run = args.profiles
    commit = fixture_commit()
    dll = build_fixture(args.cc, args.output, 3, unified=True, mbdl4=True, e2=True, e4=True, run=run)
    session = Modes(dll)
    session.build_commit = commit
    session.folder = args.output
    session.wire = []
    try:
        session.motion(run)
        session.stop_during_download(run)
        if not args.motion_only:
            session.exercise(run)
            session.delayed_fault(run)
            session.trace_fault(run, update=False)
            session.trace_fault(run, update=True)
            session.position_ready_race(run)
    finally:
        print("Largest C response in bytes", getattr(session, "max_reply", 0))
        (args.output / "mode-wire.json").write_text(json.dumps(session.wire, indent=1))
