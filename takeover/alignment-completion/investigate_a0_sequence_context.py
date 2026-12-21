#!/usr/bin/env python3
"""Can the repeated A0 stream be aligned from timing structure alone? (requirement 6 of the 15:42 brief)

    python3 takeover/alignment-completion/investigate_a0_sequence_context.py [--json OUT] [--trials N]

Facts measured on A048 (single receiver, preserved bytes):
  * 917 A0 frames on a 1,297-slot grid (29.3 % of slots unobserved), fitted period 15,919.04 us;
  * timestamp residuals around the fitted grid wander slowly (sd ~46 us, range about -98..+76 us, lag-1 autocorrelation
    0.98, lag-64 0.63), with a small white part.
Two hypotheses explain the wander and ONE receiver cannot separate them:
  H-TX  the wander is transmitter scheduling: both receivers see the same shape (common mode);
  H-RX  the wander is receiver-side (clock or polling): each receiver has its own shape.
Simulation: receiver streams are built from the A048 residual shape, with independent loss and white noise. The slot
shift k between the two receivers is chosen by minimising the mean squared difference of their detrended residuals
over the overlapping slots. Reported: how often the chosen k is correct, and how clearly it wins (best vs second-best
score) under H-TX and under H-RX. These are simulations from one receiver's data - not evidence about the second
receiver. Deterministic seed."""
import argparse, json, random, statistics as st, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'hopdiag-ng/host/capture_ng'))
from frames import decode_line   # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument('--json'); ap.add_argument('--trials', type=int, default=200)
A = ap.parse_args()
lines = (ROOT / 'hopdiag-ng/tests/fixtures/c1_hw_20261219/P51-R2-20261220-105630/captures/A048.lines').read_text().splitlines()
a0 = [decode_line(l)['t_us'] for l in lines if l.startswith('@raw') and decode_line(l)['class'] == 'bind_a0']
P0 = 15919
n = [round((t - a0[0]) / P0) for t in a0]
mx, my = st.mean(n), st.mean(a0)
P = sum((x - mx) * (y - my) for x, y in zip(n, a0)) / sum((x - mx) ** 2 for x in n); a = my - P * mx
res = {x: y - (a + P * x) for x, y in zip(n, a0)}
slots = n[-1] + 1
# Interpolate the wander over missing slots (linear) so every slot has a shape value.
known = sorted(res); shape = []
for s in range(slots):
    if s in res: shape.append(res[s]); continue
    i = next(k for k in known if k > s); j = max(k for k in known if k < s)
    shape.append(res[j] + (res[i] - res[j]) * (s - j) / (i - j))
lag1 = st.mean([(shape[s + 1] - shape[s]) ** 2 for s in range(slots - 1)]) ** .5


def detrend(d):
    ks = sorted(d); mx = st.mean(ks); my = st.mean(d[k] for k in ks)
    sxx = sum((k - mx) ** 2 for k in ks) or 1
    b = sum((k - mx) * (d[k] - my) for k in ks) / sxx
    return {k: d[k] - (my + b * (k - mx)) for k in ks}


def stream(shape_vals, start, length, loss, sigma, rng):
    return {s: shape_vals[start + s] + rng.gauss(0, sigma) for s in range(length) if rng.random() > loss}


def pick(r1, r2, kmax):
    sc = {}
    for k in range(-kmax, kmax + 1):
        ov = [s for s in r1 if s + k in r2]
        if len(ov) < 40: continue
        d1 = detrend({s: r1[s] for s in ov}); d2 = detrend({s: r2[s + k] for s in ov})
        sc[k] = st.mean((d1[s] - d2[s]) ** 2 for s in ov)
    best = sorted(sc.items(), key=lambda z: z[1])
    return best[0][0], (best[1][1] / best[0][1]) if len(best) > 1 and best[0][1] > 0 else None


rng = random.Random(20261221)
rows = []
L, KMAX = 300, 8                         # 300 slots ~ 4.8 s of A0 overlap; candidate shifts +-8 periods
for hyp in ('H-TX', 'H-RX'):
    for sigma in (0, 5, 10, 20, 40):
        ok = 0; ratios = []
        for _ in range(A.trials):
            start = rng.randint(0, slots - L - KMAX - 1); k_true = rng.randint(-KMAX // 2, KMAX // 2)
            r1 = stream(shape, start, L, .293, sigma, rng)
            if hyp == 'H-TX':
                s2 = start + k_true
            else:                                      # an unrelated stretch of wander: receiver-side origin
                s2 = (start + slots // 2 + rng.randint(0, 200)) % (slots - L - KMAX - 1)
            # receiver-2 slot u holds shape[s2 + u]; receiver-1 slot s holds shape[start + s]; the true match is
            # u = s - k_true, i.e. pick() should return -k_true
            r2 = stream(shape, max(0, s2), L, .293, sigma, rng)
            k, ratio = pick(r1, r2, KMAX)
            if hyp == 'H-TX' and k == -k_true: ok += 1
            if ratio: ratios.append(ratio)
        rows.append(dict(hypothesis=hyp, white_sigma_us=sigma, trials=A.trials,
                         correct_shift_rate=round(ok / A.trials, 3) if hyp == 'H-TX' else None,
                         median_second_best_over_best=round(st.median(ratios), 2) if ratios else None,
                         p10_second_best_over_best=round(sorted(ratios)[len(ratios) // 10], 2) if ratios else None))
out = dict(source='A048 (single receiver)', a0=len(a0), slots=slots, fitted_period_us=round(P, 3),
           loss_fraction=round(1 - len(a0) / slots, 3),
           wander={'sd_us': round(st.pstdev(res.values()), 1), 'min_us': round(min(res.values()), 1),
                   'max_us': round(max(res.values()), 1), 'rms_slot_to_slot_change_us': round(lag1, 1)},
           simulation=dict(overlap_slots=L, candidate_shifts=f'+-{KMAX}', loss=.293, rows=rows),
           interpretation=['under H-TX the shift is recovered while white noise stays small relative to the wander',
                           'under H-RX the matcher still returns a "best" shift: the score ratio, not the existence of a '
                           'minimum, is what separates the hypotheses, and its threshold cannot be set from one receiver',
                           'therefore sequence context is a HYPOTHESIS-GRADE method until a two-receiver capture shows '
                           'which hypothesis holds; it is not used to authorise any decision'])
print(json.dumps(out, indent=1))
if A.json: Path(A.json).write_text(json.dumps(out, indent=1))
