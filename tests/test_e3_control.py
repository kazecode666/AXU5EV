"""Targeted full-cable checks, calling C directly without any socket."""
import argparse
import ctypes
import json
from pathlib import Path

from test_motor_control_ethernet import build_fixture
from e3_encon import run, ticket, validate


class Direct:
    def __init__(self, lib):
        self.c = lib
        self.n = 0
        lib.fixture_e2_stream(1)
        lib.fixture_boot()
        lib.fixture_e2_boot()
        lib.EthSessionReset()

    def request(self, verb, *args):
        self.n += 1
        self.c.fixture_e2_poll()
        line = " ".join(map(str, (self.n, verb, *args))).encode()
        buf = ctypes.create_string_buffer(4096)
        count = self.c.motor_control_reply(buf, len(buf), line, len(line))
        row = json.loads(buf.raw[:count])
        assert row["id"] == self.n and "error" not in row, row
        return row

    def handshake(self):
        for _ in range(10):
            row = self.request("version")
            if row["data_valid"]:
                return row
        raise AssertionError("handshake")


def check(c):
    client = Direct(c)
    for mode, action, fault, mask in (("revoke", "RELCON", 8, 1),
                                      ("stop", "ENCON", 8, 2),
                                      ("clear", "F_Reset", 13, 4)):
        c.fixture_fault(fault)
        log = []
        before = c.fixture_writes()
        run(client, mode, lambda event, r: log.append((event, r)),
            control=True, action=action, cause_cleared=mode == "clear")
        receipts = [r for _, r in log if r.get("action_mask")]
        assert len(receipts) == 1 and c.fixture_writes() == before + 1
        assert receipts[0]["action_mask"] == mask and receipts[0]["input_fault"] == fault
        assert log[-1][1]["feedback"] == "BUFFER_OFF"
        print(action, "PASS")
    try:
        validate("clear", "F_Reset", False, True)
    except ValueError:
        pass
    else:
        raise AssertionError("missing operator confirmation accepted")
    client.request("e3-open", *ticket(client.request("sample")))
    before = c.fixture_writes()
    try:
        client.request("e3-f-reset", *ticket(client.request("sample")))
    except AssertionError as exc:
        assert exc.args[0]["error"] == "E3_CONFIRM"
    else:
        raise AssertionError("missing wire confirmation accepted")
    for verb in ("e3-relcon", "e3-encon"):
        assert client.request(verb, *ticket(client.request("sample")))["decision"] == 6
    assert before == c.fixture_writes()
    print("PASS confirmation and latched-low refusals")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O")
    p = argparse.ArgumentParser()
    p.add_argument("--cc", required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    args.output.mkdir(parents=True)
    check(build_fixture(args.cc, args.output, 3, unified=True, mbdl4=True, e2=True, e3=3))
