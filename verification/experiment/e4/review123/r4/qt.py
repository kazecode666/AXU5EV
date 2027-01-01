"""Time the two previously intermittent scenarios without changing any wait."""
import sys
import time
import unittest
from unittest.mock import patch

import test_e4_studio
import test_e4_handshake


class Result(unittest.TextTestResult):
    def startTest(self, test):
        super().startTest(test)
        self.start = time.monotonic()
        self.history = []
        self.timer = None
        name = test.id().split(".")[-1]
        if name not in ("test_precharge_end", "test_app22_rollback"):
            return
        module = sys.modules[type(test).__module__]
        wait = module.until

        def measured(*args, **kwargs):
            caller = sys._getframe(1)
            before = time.monotonic()
            try:
                return wait(*args, **kwargs)
            finally:
                w = caller.f_locals.get("w", getattr(test, "w", None))
                t = time.monotonic()
                self.history.append((caller.f_code.co_name, caller.f_lineno,
                                     round(t-self.start, 4), round(t-before, 4),
                                     len(caller.f_locals.get("replies", ())),
                                     w.notice.text() if w else ""))
        self.timer = patch.object(module, "until", measured)
        self.timer.start()

    def stopTest(self, test):
        if self.timer:
            self.timer.stop()
            print("ELAPSED", test.id(), round(time.monotonic()-self.start, 4),
                  "waits (function,line,end_s,elapsed_s,replies,notice)", flush=True)
            for row in self.history:
                print("WAIT", *row)
            if wire := getattr(test, "wire", None):
                for stamp, seq, phase, action in wire.timings:
                    print("WIRE", round(stamp-self.start, 4), seq, phase, action)
        super().stopTest(test)


suite = unittest.defaultTestLoader.loadTestsFromNames(sys.argv[1:] or
    ["test_e4_r3", "test_e4_studio", "test_e4_layout", "test_ch5", "test_e4_handshake"])
result = unittest.TextTestRunner(verbosity=2, resultclass=Result).run(suite)
sys.exit(not result.wasSuccessful())
