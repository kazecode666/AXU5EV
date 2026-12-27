"""Exercise the real E4 connection thread with a slow, in-process wire."""
from time import monotonic, sleep
import unittest
from unittest.mock import patch

from test_e4_studio import Action, Mode, ROOT, Wire, parameters
from scripts.motor_control_studio.worker import Connection


class SlowWire(Wire):
    def __init__(self, cfg, worker):
        super().__init__(cfg)
        self.worker = worker
        self.sent = []
        self.enqueued = {}
        self.beats = 0
        self.stopped = False

    def enqueue(self, action):
        self.enqueued.setdefault(action.name, monotonic())
        self.worker.submit("command", action, Mode.SPEED, 1, {})

    def recv(self, n):
        # Submit while the single outstanding request is waiting for its
        # response. No Qt timer ordering or hardware is required.
        verb, args, sent = self.requests[-1]
        name = Action(int(args[0])).name if verb == "command" else verb
        self.sent.append((name, self.phase, sent))
        if name == "ARM_MBDL4":
            self.phase = 9  # Simulate an already running controller.
        elif name == "drive-heartbeat":
            self.beats += 1
            if self.beats == 1:
                self.enqueue(Action.SETPOINT)
                self.enqueue(Action.PAUSE)
            elif self.beats == 2:
                self.phase, self.step = 8, 0  # Pause completed after this reply.
            elif self.beats == 3:
                self.enqueue(Action.START)
                self.enqueue(Action.END)
        elif name == "END":
            self.enqueue(Action.ALIGN_START)  # Arrived while waiting for the exit reply.
            # A lower-priority probe must run after all superseded actions
            # are dropped, before STOP can mask any replay.
            self.worker.submit("request", "diagnostics")
        elif name == "diagnostics":
            self.enqueue(Action.END)
            self.enqueue(Action.STOP)
        elif name == "STOP" and not self.stopped:
            self.stopped = True
            self.enqueue(Action.END)
        elif name == "sample" and self.stopped:
            self.enqueue(Action.END)
            self.worker.submit("disconnect")
        if self.beats:
            sleep(.090)
        return super().recv(n)


class Scheduler(unittest.TestCase):
    def test_slow_round_trip(self):
        cfg = parameters.load_config(ROOT / "scripts/motor_control_studio/e4_motor.json")
        worker = Connection("127.0.0.1", 5002)
        wire = SlowWire(cfg, worker)
        with patch.object(parameters, "E4_CONFIG", cfg), patch("socket.create_connection", side_effect=wire.connect):
            wire.enqueue(Action.ARM_MBDL4)
            worker.start()
            try:
                self.assertTrue(worker.wait(4500))
            finally:
                if worker.isRunning():
                    worker.submit("disconnect")
                    self.assertTrue(worker.wait(1500))
        start = wire.sent[0][2]
        print("E4 scheduler (ms, phase, request):",
              " ".join(f"{(t-start)*1000:.1f}/{phase}/{name}" for name, phase, t in wire.sent))
        # One explicit STOP plus the connection's final STOP on disconnect.
        self.assertEqual(wire.actions(), [Action.ARM_MBDL4, Action.PAUSE, Action.END, Action.STOP, Action.STOP])
        beats = [i for i, (name, _, _) in enumerate(wire.sent) if name == "drive-heartbeat"]
        self.assertEqual([wire.sent[i][1] for i in beats], [9, 10, 8, 10, 10])
        latency = {}
        probe = next(i for i, (name, _, _) in enumerate(wire.sent) if name == "diagnostics")
        for i, action in [(beats[0], "PAUSE"), (beats[2], "END"), (probe, "STOP")]:
            name, _, t = wire.sent[i+1]
            self.assertEqual(name, action)
            latency[name] = round(1000 * (t - wire.enqueued[name]), 1)
            self.assertLess(latency[name], 350)
        gap = max(wire.sent[hi][2] - wire.sent[lo][2] for lo, hi in zip(beats, beats[1:]))
        self.assertLess(gap, .500)
        print(f"E4 enqueue to send (ms) {latency}, maximum heartbeat gap {gap*1000:.1f} ms")
        samples = [phase for name, phase, _ in wire.sent if name == "sample"]
        self.assertIn(8, samples)
        self.assertIn(10, samples)
        self.assertEqual(samples[-1], 0)


if __name__ == "__main__":
    unittest.main()
