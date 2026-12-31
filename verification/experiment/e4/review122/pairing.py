"""From each actual shortcut directory, replay both compiled dual host pairs without a socket."""
import ctypes
from pathlib import Path
import sys
from unittest.mock import patch

from scripts.motor_control_client import MotorControlClient, Action, RequestError
from scripts.motor_control_studio import parameters as p, window
from scripts.motor_control_studio.worker import candidate


class Wire:
    def __init__(self, path):
        lib = self.lib = ctypes.CDLL(str(next(path.rglob("motor_control_3.dll"))))
        lib.fixture_e2_stream(1)
        lib.fixture_boot()
        lib.fixture_e2_boot()
        lib.EthSessionReset()
        self.requests = []

    def settimeout(self, t):
        pass

    def close(self):
        pass

    def sendall(self, data):
        self.requests.append(data)
        self.lib.fixture_e2_poll()
        buf = ctypes.create_string_buffer(12288)
        n = self.lib.motor_control_reply(buf, len(buf), data[:-1], len(data)-1)
        self.line = buf.raw[:n]

    def recv(self, n):
        assert len(self.line) <= n
        return self.line


print(window.__file__, p.ALIGNMENT_FIRMWARE)
for folder in sys.argv[1:]:
    wire = Wire(Path(folder))
    with patch("socket.create_connection", return_value=wire):
        with MotorControlClient("127.0.0.1", timeout=.35) as client:
            for _ in range(10):
                identity = client.request("version")
                if identity["data_valid"]:
                    break
            assert candidate(identity)
            commit = identity["firmware_commit"]
            paired = commit == p.ALIGNMENT_FIRMWARE
            assert p.power_ready(identity) == paired
            assert not client.request("status")["armed"]
            if not paired:
                n = len(wire.requests)
                try:
                    client.command(Action.PREPARE)
                    raise AssertionError("mismatched PREPARE")
                except RequestError as exc:
                    assert "配套" in str(exc) and len(wire.requests) == n
            reply = client.command(Action.STOP)
            assert reply["decision"] == 0 and not reply["armed"]
            print("PASS", commit, "matched" if paired else "PREPARE blocked locally", "STOP accepted")
