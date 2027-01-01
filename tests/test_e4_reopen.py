"""Feed the actual dual C dispatcher into Studio. No hardware or sockets."""
import argparse
import json
from pathlib import Path
import sys

from test_e4_pair import E4, build_fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.motor_control_client import Action
from scripts.motor_control_studio.e42_stop import observe_stop


def sample(row):
    return dict(row["sample"], **{k: row[k] for k in ("id", "e4", "boot", "net_boot", "r5_frame")})


def exercise(board, profile, phase):
    c = board.c
    board.wire = []
    board.setup(profile, precharge_only=phase == 3)
    if phase in (8, 9):
        board.cmd(19)
        board.cmd(14)
        c.fixture_advance(10, 0)
        board.cmd(6)
        left = json.loads((profile / "motor.json").read_bytes())["values"]["align_n"] + 500
        while left:
            board.request("drive-heartbeat")
            step = min(left, 800)
            c.fixture_advance(step, 0)
            left -= step
        assert board.request("status")["e4"]["state"] == 8
        if phase == 9:
            def send(action):
                row = board.request("command", action, 2, board.revision, 0, 8 if not action else 0, 0, 0, 0)
                assert not row["decision"]
                return row
            board.revision = send(0)["accepted_revision"]
            send(2)
            send(14)
            c.fixture_advance(10, 0)
            send(3)
            c.fixture_advance(1000, 0)
    before = board.request("status")
    assert before["e4"]["state"] == phase
    assert c.fixture_e4_resets() == 1
    request = dict(id=board.n + 1, verb="command", action=Action.END)
    check = observe_stop(None, before, "traffic", request)
    ack = board.cmd(20)
    observe_stop(check, before, "reply", (Action.END, ack))
    print("END", phase, json.dumps(ack), "result", check.result, flush=True)
    assert check.result == "pending", check.record
    # Allow actual IRQ control to unload and revoke outputs. A heartbeat
    # reply can renew the drive but is never passed off as a status read.
    for _ in range(100):
        c.fixture_advance(100, 0)
        state = board.request("status")
        check.status(state)
        check.sample(sample(board.request("sample")))
        if check.closed:
            break
        if state["armed"] and state["e4"]["state"] == 10:
            board.request("drive-heartbeat")
    assert check.result == "passed", check.record
    assert check.record["fresh_sample"]["idle_readback"] and check.record["fresh_status"]["idle_readback"]
    assert check.record["fresh_status"]["state"] == 0
    c.fixture_e2_stream(0)
    board.request("qep-feedback", "enable")
    c.fixture_advance(99, 0)
    early = board.request("status")["e4"]
    assert early["flags"] & 16384 and early["healthy"] == 99 and not early["flags"] & 8193, early
    board.cmd(23, accept=False)
    c.fixture_advance(1, 0)
    ready = board.request("status")["e4"]
    assert ready["healthy"] == 100 and not ready["flags"] & 8192
    board.cmd(23)
    c.fixture_e2_stream(1)
    # As at setup, d6 requires the signed phase gains from the package.
    cfg = json.loads((profile / "motor.json").read_bytes())["values"]
    phases = [item for sign in cfg["phase_sign"] for item in (0, sign * int(cfg["i_q24"]))]
    board.request("an706-config", 33, 7, "nominal", *phases, 0, 0, 0, 0)
    latest = board.request("sample")
    assert latest["e4"]["flags"] & 8192
    assert all(x["active_version"] == x["sample_version"] == 33 for x in latest["sample"]["adc_lanes"][:3])
    actions = [int(w["request"].split()[2]) for w in board.wire if w["request"].split()[1] == "command"]
    assert not actions.count(Action.STOP) and actions.count(Action.END) == 1 and Action.PAUSE not in actions
    assert c.fixture_e4_resets() == 1
    assert len({(x["reply"]["boot"], x["reply"]["net_boot"]) for x in board.wire if "boot" in x["reply"]}) == 1
    print("PASS", phase, "END=1 STOP=0 resets=1/0 healthy=99->100 lamp=1 config=33")
    return check.record


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cc", required=True)
    parser.add_argument("--profile", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True)
    for phase in (3, 8, 9):
        c = build_fixture(args.cc, args.output, 3, unified=True, mbdl4=True, e2=True, e4=True, run=args.profile)
        board = E4(c)
        record = {}
        try:
            record = exercise(board, args.profile, phase)
        finally:
            (args.output / f"end{phase}.json").write_text(json.dumps(
                dict(phase=phase, check=record, wire=board.wire), indent=1) + "\n", encoding="utf8")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    main()
