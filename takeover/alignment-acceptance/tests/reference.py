"""Independent ground-truth generator and brute-force reference solver for the acceptance audit.

Imports NOTHING from the candidate. Written from the physical model, not from the candidate's algorithm:

  transmission n leaves the transmitter at true time T_n with payload p_n
  receiver k stamps it  t_k = o_k + (1 + rho_k) * T_n + eps,   |eps| <= e
  the offset at the receiver-1 clock reading x is  D(x) = t_2(T) - x,  T being the true time at which clock 1 reads x

The solver is an exhaustive grid search over (offset, rate), so it shares no shortcut with an interval method."""
import math
import random


class Clock:
    def __init__(self, offset=0.0, ppm=0.0):
        self.o, self.r = float(offset), ppm * 1e-6

    def read(self, T): return self.o + (1 + self.r) * T
    def true(self, x): return (x - self.o) / (1 + self.r)


def true_offset(c1, c2, x):
    """exact offset (receiver-2 minus receiver-1) when clock 1 reads x"""
    return c2.read(c1.true(x)) - x


def relative_ppm(c1, c2):
    return ((1 + c2.r) / (1 + c1.r) - 1) * 1e6


def observe(tx, clock, rng, *, err=0.0, loss=0.0, keep=None, errfn=None):
    """tx: [(T, payload)] -> (observations, transmission ids). Integer stamps; |stamp - clock.read(T)| <= err always
    (rounding is taken out of the error budget, so the declared bound genuinely holds)."""
    out, ids = [], []
    for n, (T, p) in enumerate(tx):
        if keep is not None and not keep(n): continue
        if rng.random() < loss: continue
        c = clock.read(T)
        x = errfn(n, T) if errfn else rng.uniform(-err, err)
        s = round(c + x)
        s = min(max(s, math.ceil(c - err)), math.floor(c + err)) if err >= 1 else round(c)
        if out and s <= out[-1]['t_us']: continue
        out.append({'t_us': int(s), 'fingerprint': p}); ids.append(n)
    return out, ids


def feasible_offsets_at(pairs, x, e, r_ppm, *, step_us=1.0, rate_steps=81):
    """BRUTE FORCE. pairs: [(t1, t2)] of KNOWN shared transmissions. Every constant-rate clock relation
    t2 - t1 = d + rho * (t1 - x) with |rho| <= r that explains every pair within 2e (each side |eps| <= e, plus the
    rate acting on receiver 1's own stamp error). Returns (min d, max d) over the grid, or None."""
    lo = min(b - a for a, b in pairs) - 2 * e - r_ppm * 1e-6 * max(abs(a - x) for a, _ in pairs) - step_us
    hi = max(b - a for a, b in pairs) + 2 * e + r_ppm * 1e-6 * max(abs(a - x) for a, _ in pairs) + step_us
    best = None
    for q in range(rate_steps):
        rho = (-1 + 2 * q / (rate_steps - 1)) * r_ppm * 1e-6
        tol = 2 * e + abs(rho) * e
        res = [(b - a) - rho * (a - x) for a, b in pairs]
        d = math.ceil(lo / step_us) * step_us
        while d <= hi:
            if all(abs(v - d) <= tol for v in res):
                best = (d, d) if best is None else (min(best[0], d), max(best[1], d))
            d += step_us
    return best


def schedule_consistent_offsets(tx, left, right, window, e, *, step_us=None):
    """BRUTE FORCE identity oracle. Which offsets d in `window` are consistent with what the transmitter really sent,
    when any frame may be lost? d is consistent if there is one time placement of the known schedule on receiver 1
    (receiver 1's own ids are not used) such that every receiver-2 stamp, moved by -d, also lands on a transmission of
    the same payload. Clock 1 is taken as the schedule clock (rate 0). Returns merged [lo, hi] intervals; more than
    one interval means the data cannot identify the transmissions."""
    step = step_us or max(1.0, e / 2)
    ok = []
    sched = {}
    for T, p in tx: sched.setdefault(p, []).append(T)
    d = window[0]
    while d <= window[1]:
        if all(any(abs(o['t_us'] - d - T) <= e for T in sched.get(o['fingerprint'], ())) for o in right):
            ok.append(d)
        d += step
    out = []
    for d in ok:
        if out and d - out[-1][1] <= step * 1.01: out[-1][1] = d
        else: out.append([d, d])
    return out


def rng(*key): return random.Random('acceptance-2026-12-21:' + ':'.join(map(str, key)))
