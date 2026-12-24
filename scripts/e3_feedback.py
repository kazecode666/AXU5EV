"""Classify consecutive E3 sample replies. Offline only, never opens a socket."""
import json
import sys
from pathlib import Path


def uint(d, key, bits=32):
    value = d[key]
    if type(value) is not int or not 0 <= value < (1 << bits):
        raise ValueError(key)
    return value


class Feedback:
    def __init__(self):
        self.previous = None
        self.boot = None

    def check(self, reply, *, repeated_idle=False):
        """elapsed_ms is the local request-to-response time, including queueing."""
        last, self.previous = self.previous, None
        try:
            boot = (uint(reply, "boot"), uint(reply, "net_boot"))
            s = reply["sample"]
            if not all(boot) or reply.get("data_valid", True) is not True or "error" in reply:
                return "INVALID"
            if uint(reply, "elapsed_ms") >= 350:
                return "STALE"
            frame = uint(reply, "r5_frame")
            sid, tick = uint(s, "sample_id"), uint(s, "tick", 64)
            live = uint(reply, "e3_status", 8)
            requested = s["qep_buffer_requested"]
            if type(requested) is not bool or requested != bool(live & 32):
                return "INVALID"
            if requested and uint(s, "groups") & 3 != 3:
                return "INVALID"
            ps = uint(s, "fault") & 15
            pl = uint(s, "measurement_fault", 4)
            lag = uint(reply, "irq_tick", 64) - tick
            if lag not in (0, 5000) or (uint(reply, "irq_sample") - sid) & 0xffffffff != lag // 10:
                return "STALE"
            if uint(reply, "irq_buffer", 1) != int(requested):
                return "INVALID"
            if requested and uint(reply, "irq_fault", 4) != pl:
                return "INVALID"
            self.previous = (boot, frame, sid, tick)
            old_boot, self.boot = self.boot, boot
            if old_boot and old_boot != boot:
                return "RESTART"
            if last:
                # Studio can observe one unchanged, disabled publication twice.
                # Keep the baseline. Never count this as a sample or a ticket.
                if repeated_idle and live == 0 and self.previous == last:
                    return "SAME_FRAME"
                frames = (frame - last[1]) & 0xffffffff
                delta = tick - last[3]
                if not 0 < frames < 2**31 or delta <= 0 or delta % 5000 or (
                        (sid - last[2]) & 0xffffffff) != (delta // 5000 * 500 & 0xffffffff):
                    self.previous = None
                    return "STALE"
            if not requested:
                return "BUFFER_OFF" if not live & 31 else "INVALID"
            if ps != pl or not pl & 8:
                return "INVALID"
            if pl & 3:
                return ("", "ERRI", "ERRU", "ERRI+ERRU")[pl & 3]
            if pl & 4:
                return "AGGREGATE_FAULT"
            if not last:
                return "BASELINE"
            return "HEALTHY" if live & 64 else "UNQUALIFIED"
        except (KeyError, ValueError, TypeError):
            self.previous = None
            return "INVALID"


if __name__ == "__main__":
    check = Feedback()
    for n, line in enumerate(Path(sys.argv[1]).read_text(encoding="utf-8").splitlines(), 1):
        try:
            row = json.loads(line)
        except ValueError:
            row = {}
        if isinstance(row, dict) and row.get("event", "sample") != "sample":
            continue
        print(n, check.check(row))
