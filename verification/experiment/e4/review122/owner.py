"""Exercise the same native fixture as mixed.py, one case per fresh process."""
import ctypes
from pathlib import Path
import sys

from scripts.motor_control_studio import parameters
from test_e4_mode_pair import Modes
from test_e4_review import RUN


c = ctypes.CDLL(str(Path(sys.argv[1]).resolve()))
d = Modes(c)
d.build_commit = parameters.ALIGNMENT_FIRMWARE
if sys.argv[2] == "trace":
    d.stop_during_download(RUN)
    print("Max serialized response", d.max_reply)
else:
    d.setup(RUN)
    for attempt in range(2):
        h = d.request("drive-heartbeat")["e4"]["heartbeat"]
        assert h == 5000
        for i, verb in enumerate(("sample", "diagnostics", "trace-status", "status"), 1):
            left = d.request(verb)["e4"]["heartbeat"]
            assert left == h - 10*i, (verb, left)
        print("PASS heartbeat credit", h, "after four reads", left)
    c.fixture_e2_disconnect()
    d.handshake()
    s = d.request("status")
    assert not s["armed"] and not s["drive_status"] & 31 and not s["selection_confirmed"]
    d.request("drive-heartbeat", error="NOT_ARMED")
    print("PASS disconnect, no owner, no replay")
