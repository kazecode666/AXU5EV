"""Analytic preview of the controller's quintic speed ramps (SI prefixes: mm, s)."""

from dataclasses import dataclass
from math import sqrt

import numpy as np


@dataclass(frozen=True)
class Segment:
    start: float
    end: float
    peak: float
    ramp: float
    duration: float

    def sample(self, t):
        """Evaluate position and signed velocity together, including short moves."""
        if not self.duration:
            return self.start, 0.
        u = min(t, self.duration - t)
        direction = 1 if self.end > self.start else -1
        v = self.peak * direction
        if u >= self.ramp:
            return self.start + v * (t - .5*self.ramp), v
        r = max(u / self.ramp, 0.)
        distance = v * self.ramp * r**4 * (2.5 - 3*r + r*r)
        speed = v * r**3 * (10 - 15*r + 6*r*r)
        return (self.start + distance if t == u else self.end - distance), speed


def segment(start, end, v_traj, a_traj, j_traj):
    d = abs(end - start)
    if d == 0:
        return Segment(start, end, 0., 0., 0.)
    k = 5.773502691896258
    v = min(v_traj, d/.2, sqrt(d*a_traj/1.875), (d*d*j_traj/k)**(1/3))
    ramp = max(.2, 1.875*v/a_traj, sqrt(k*v/j_traj))
    return Segment(start, end, v, ramp, 2*ramp + max(0., d/v - ramp))


def same_position(a, b):
    return a is not None and b is not None and abs(a - b) <= 1e-12


def preview(start, task):
    """Preview up to three round trips. Count only A→B→A, without arrival waits."""
    settings = task["v_traj"], task["a_traj"], task["j_traj"]
    a, b = task["position_mm"], task["b_mm"]
    initial = segment(start, a, *settings)
    rows = []
    elapsed = 0.

    def append(move, dwell=0.):
        nonlocal elapsed
        if move.duration:
            # Include both joins, even with a long cruise or almost no cruise.
            ramp = np.linspace(0., move.ramp, 81)
            cruise = np.linspace(move.ramp, move.duration-move.ramp, 81)
            times = np.unique(np.concatenate((ramp, cruise, move.duration-ramp)))
        else:
            times = [0.]
        for t in times:
            x, speed = move.sample(t)
            rows.append((elapsed+t, dict(position_ref_mm=x, v_plan_mm_s=speed,
                                         adopted_position_mm=move.end)))
        elapsed += move.duration
        if dwell:
            held = rows[-1][1]
            rows.extend((elapsed+t, held) for t in np.linspace(0., dwell, 41)[1:])
            elapsed += dwell

    if not task["repeat"]:
        append(initial)
        return rows, initial.peak, f"{elapsed:.3f} s", f"{start:g} → {a:g} mm"
    count = task["cycles"]
    dwell = task["dwell_ms"]/1000
    out = segment(a, b, *settings)
    back = segment(b, a, *settings)
    peak = out.peak
    route = f"A {a:g} → B {b:g} → A {a:g} mm"
    if not same_position(start, a):
        append(initial, dwell)
        peak = max(peak, initial.peak)
        route = f"首段 {start:g} → A · " + route
    cycle = 2 * (out.duration + dwell)
    duration = f"{elapsed + count*cycle - dwell:.3f} s" if count else f"{cycle:.3f} s/次"
    shown = min(count or 1, 3)
    for i in range(shown):
        append(out, dwell)
        append(back, 0. if i+1 == count else dwell)
    if shown != count:
        route += f" · 图示前 {shown} 次"
    return rows, peak, duration, route
