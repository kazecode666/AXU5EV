"""App17 ordinary Trace reconnect. Real Studio and files, in-process transport only."""

import json
import os
import unittest
from unittest.mock import patch

import test_e4_studio as fixtures
from test_motor_control_studio import until


class TraceWire(fixtures.Wire):
    capture = 0

    def sendall(self, data):
        seq, verb, *args = data.decode().split()
        if not verb.startswith("trace-"):
            return super().sendall(data)
        self.requests.append((verb, args, self.frame))
        if verb == "trace-start":
            self.capture += 1
        reply = dict(id=int(seq), boot=101, net_boot=202, r5_frame=self.frame, capture_id=self.capture,
                     channel_mask=15, pl_ticks_hz=50000000, schema=1, count=int(bool(self.capture)),
                     active=False, trigger_tick=0)
        if verb == "trace-read":
            reply.update(index=0, next_index=1, records=[dict(tick=5000, sample_id=500, groups=0)])
        self.reply = json.dumps(reply).encode() + b"\n"


class Recovery(unittest.TestCase):
    def test_reconnect_and_protect_saved_source(self):
        ui = fixtures.E4Studio()
        ui.setUpClass()
        self.addCleanup(ui.doCleanups)
        with patch.object(fixtures, "Wire", TraceWire):
            w, wire = ui.setup_ui(False)
        r, e = w.records, w.experiments
        r.start.click()
        until(lambda: e.awaiting_download() and not w.library.jobs.pending)
        path, group = e.trace.path, e.trace.record["round_id"]
        w.disconnect_target()
        until(lambda: w.worker is None)
        w.connect_button.click()
        until(lambda: e.awaiting_download() and r.download.isEnabled())
        self.assertIsNone(e.trace)
        with patch.object(r, "choose_download") as legacy:
            r.download.click()
            legacy.assert_not_called()
        until(lambda: not e.awaiting_download() and not w.library.jobs.pending)
        data = json.loads((path.parent / "experiment.json").read_text(encoding="utf8"))
        self.assertEqual((data["state"], data["round_id"], data["capture_id"]), ("已保存", group, 1))
        self.assertNotIn("PC 计时", data["sampling"])

        # Neither touching nor truncating the only copy may authorize overwriting the source.
        for change in ("mtime", "size"):
            path = e.trace.path
            stamp = path.stat().st_mtime_ns
            if change == "size":
                path.write_bytes(b"")
            else:
                stamp -= 10_000_000_000
            os.utime(path, ns=(stamp, stamp))
            r.start.click()
            until(lambda: not w.library.busy and not w.library.jobs.pending)
            self.assertTrue(e.awaiting_download(), change)
            self.assertEqual(wire.capture, 1)
            r.download.click()
            until(lambda: not e.awaiting_download() and not w.library.jobs.pending)
            self.assertNotEqual(path, e.trace.path)
            self.assertTrue(path.is_file())
            self.assertNotIn(str(path), e.index)
            self.assertEqual(e.trace.record["round_id"], group)
        r.start.click()
        until(lambda: r.info.get("capture_id") == 2)
        self.assertEqual([a for v, a, _ in wire.requests if v == "trace-start"], [["15"], ["15", "1"]])


if __name__ == "__main__":
    unittest.main()
