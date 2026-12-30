"""PR120 phase II. python study.py (numpy). SI time, mm, peak A. No hardware."""
import csv
import math
from pathlib import Path
import numpy as np

HERE = Path(__file__).parent
KF = 30.4 / math.sqrt(2)
TI = 0.0002


def gains(m, h, k=KF, tv=0.0037):
    p = (h+1) * m / (2*h*tv*1000*k)
    return p, p/(h*tv)


def cases(m):
    table = dict(base=(.03, .05, .2), Ki=(.03, .1, .2), L=(.03, .05, .4),
                 A=(.03, .10, .4), **{'A+': (.03, .15, .4)}, B=(.03, .15, .6),
                 C=(.04, .15, .6), D=(.03, .15, .6), short=(.01314, .3551, .4))
    for h in (10, 5, 3):
        table[f'T{h}'] = (*[round(x, 6) for x in gains(m, h)], .4)
    return table


def margin(m, kp, ki):
    # x,v,i. ZOH with 100 us from computation to adoption. Never cascade Tv here.
    g = 1000*KF/m
    def hold(t):
        a = math.exp(-t/TI)
        b = TI*(1-a)
        c = TI*(t-b)
        return np.array([[1, t, g*c], [0, 1, g*b], [0, 0, a]]), np.array([g*(t*t/2-c), g*(t-b), 1-a])
    a, b = hold(.0001)
    c, d = hold(.0009)
    def loop(f):
        z = np.exp(2j*np.pi*f*.001)
        x = np.linalg.solve(z*np.eye(3)-c@a, d+c@b/z)[0]
        return (kp+ki*.001/(z-1))*x*(1-z**-5)/.005
    lo = .01
    for hi in np.arange(.25, 500, .25):
        if abs(loop(hi)) <= 1:
            break
        lo = hi
    for _ in range(46):
        mid = (lo+hi)/2
        if abs(loop(mid)) > 1:
            lo = mid
        else:
            hi = mid
    return mid, 180+np.angle(loop(mid), deg=True) % 360-360


def plant(m, drag, target, name, tuning):
    """Symmetric Coulomb friction with sticking, no viscous term or cogging."""
    kp, ki, limit = tuning
    g = 1000*KF/m
    x = v = iq = q = r = integ = delta = ff = 0.
    age = count = 0
    decay = -1
    active = False
    history = [0]*50
    out = []
    for n in range(60000):
        # 0..3 s motion, 3..4 zero, then reverse under retained integral.
        t = n/10000
        cmd = target if n < 30000 else 0 if n < 40000 else -target
        r += max(-.01, min(.01, cmd-r))
        pos = round(x*1000)
        speed = (pos-history[n%50])*.2
        history[n%50] = pos
        oldq = q
        if n%10 == 9:
            sign = (r > 0)-(r < 0)
            err = r-speed
            clear = abs(r) > .5 and sign*err < -3
            if n in (9, 40009):
                active = name == 'D' and abs(speed) <= 1
                age, count, decay = 0, 0, -1
            if clear or cmd*r <= 0:
                active = False
            ff = 0.
            if active and abs(r) > .5:
                age += 1
                if age%5 == 0:
                    count = count+1 if sign*speed >= 3 else 0
                if decay < 0 and (count >= 2 or age >= 1000):
                    decay = age
                ff = sign*.1*min(1., age/20, max(0., (decay+200-age)/200) if decay >= 0 else 1.)
            p = kp*err
            raw = p+integ+ff
            q = min(1.2, max(-1.2, raw))
            out.append((t, cmd, r, speed, p, integ, ff, raw, q, iq, x, v))
            integ = 0. if clear else min(limit, max(-limit, integ+ki*.001*err-.4*delta))
            delta = raw-q
        # analytic first-order current, integrate mean force, friction impulse stops at zero
        nxt = oldq+(iq-oldq)*math.exp(-.0001/TI)
        free = v+g*.0001*(oldq+(iq-nxt)*TI/.0001)
        new = math.copysign(max(0., abs(free)-drag*g*.0001), free)
        x += .00005*(new+v)
        v, iq = new, nxt
    return np.array(out).T


def summary(a, target):
    t, cmd, r, speed, p, i, ff, raw, q, iq, x, v = a
    direction = np.sign(target)
    def first(mask):
        return float(t[np.argmax(mask)]) if mask.any() else -1
    def stat(y):
        return np.std(y[2000:3000])
    rev = first((t >= 4) & (direction*q <= 0))
    return [np.max(direction*speed[:3000]), np.sum(abs(r[:3000]-speed[:3000]))*.001,
            np.max(abs(iq[:3000])), np.mean(iq[:3000]**2)**.5, np.sum(abs(raw[:3000])>1.2),
            direction*(x[1999]-x[1499]), direction*(x[2999]-x[1999]), stat(speed),
            i[3999], q[3999], rev-4 if rev >= 0 else -1, direction*(x[4999]-x[-1]),
            first(ff != 0), first((ff == 0) & (np.cumsum(abs(ff)) > 0)),
            first(abs(i) >= np.max(abs(i[:3000]))-1e-10)]


def export(file, header, rows):
    with (HERE/file).open('w', newline='', encoding='utf8') as fp:
        w = csv.writer(fp, lineterminator='\n')
        w.writerow(header.split())
        for row in rows:
            w.writerow([round(float(x), 9) if isinstance(x, (float, np.floating)) else x for x in row])


if __name__ == '__main__':
    print("AUM3-S4", gains(.91, 5, 22.203, .0046))
    assert abs(gains(.91, 5, 22.203, .0046)[0]-.00534593)<1e-8
    rows, data, wave = [], [], []
    for m in (1.9, 3.8, 5.):
        for key, param in cases(m).items():
            kp, ki, lim = param
            rows.append((key, m, *param, kp/ki*1000, lim/ki, *margin(m, kp, ki),
                         min(lim,ki*2.8315)+.8*kp, min(lim,ki*1.84)+5*kp))
            for drag in (0., .30, .50):
                for target in (5, -5, 10, -10):
                    a = plant(m, drag, target, key, param)
                    data.append((key, m, drag, target, *summary(a,target),
                                 np.sum(abs(a[5,:3000]) >= lim-1e-12)))
                    if key in ('B','D') and m == 1.9 and drag == .30 and target == 5:
                        wave.extend((key, *row) for row in a.T[::10])
    export('design.csv','case kg kp ki L Ti_ms L_over_Ki fc_Hz PM_deg pc5 pc10',rows)
    export('response.csv','case kg load_A target peak IAE peak_iq rms_iq sat_ms dx1.5_2 dx2_3 ripple_std I_zero q_zero reverse_q_s reverse_dx5_6 F_start F_end first_Ipeak limit_ms', data)
    export('handover.csv','case t cmd r v P I F u q iq dx mechanical_v',wave)
