"""T05 standalone offline RL comparison. Python 3 + NumPy. No device I/O."""
from math import exp, sqrt
import numpy as np

T, R, L = 1e-4, 1.45, 0.0118
U = 0.9 * 48 / sqrt(3)
a = exp(-R*T/L)
# Q40 constants read from AX04_FOC_Iq.sv
cases = {"DSP": (4.3625, .5925, .2),
         "AX": tuple(x / 2**40 for x in (0x3B0000000000, 0xB99999999A, 0x32550B480))}


def test(gains, delay):
    kp, ki_ts, kaw = gains
    n = int(delay)
    tail = exp(-(1 - (delay-n))*R*T/L)
    b_old, b_new = (tail-a)/R, (1-tail)/R

    def step(state, ref, nonlinear):
        i, x, residual, *queue = state
        error = ref-i
        raw = kp*error+x
        u = raw * min(1., U/(abs(raw)+1e-6)) if nonlinear else raw
        queue.insert(0, u)
        return np.array([a*i + b_old*queue[n+1] + b_new*queue[n],
                         x + ki_ts*error - kaw*residual, raw-u, *queue[:-1]])

    matrix = np.array([step(v, 0., False) for v in np.eye(4+n)]).T
    rho = max(abs(np.linalg.eigvals(matrix)))
    state = np.zeros(4+n)
    samples = []
    for ref in (1., -1., 0.):
        for _ in range(600):
            state = step(state, ref, True)
            samples.append(state[:3])
    i, _, du = np.array(samples).T
    assert np.all(np.isfinite(i))
    return rho, max(i[:600]), max(abs(i)), np.count_nonzero(du), max(abs(i[-100:]))


if __name__ == "__main__":
    print("case delay/T rho first_peak_A peak_abs_A sat_ticks last10ms_absmax_A")
    for name, gains in cases.items():
        for lag in (0, .5, 1, 1.5, 2, 2.5, 3):
            rho, first, peak, sat, end = test(gains, lag)
            print(f"{name:3} {lag:3.1f} {rho:.7f} {first:.6f} {peak:.6f} {sat:4d} {end:.4g}")
