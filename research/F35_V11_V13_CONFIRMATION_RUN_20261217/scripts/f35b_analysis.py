#!/usr/bin/env python3
"""Preregistered Stage 2 analysis. Input: one row per blackout trial (session, block, label, order, gap, anchor = channel
of the last received anchor before the cut, k = first reply slot after the end of the gap or None if censored).
(1) Clock discriminator: per-model likelihood of the first-reply slot with mixture weights (first opportunity, second
    opportunity, off-model uniform over 0..12 slots) estimated by maximum likelihood; profile likelihood over (T0, D).
(2) Order contrasts at the level of randomisation (sessions within blocks). Primary statistic: mean over blocks of the
    difference of session mean latencies (key='block'); sensitivity: anchor-standardised (key='cell', gap x anchor
    cells containing both arms). Exact within-block label permutation test (2^blocks relabelings), CI by test
    inversion, TOST against +-7.94 ms (one dwell).
(3) Model transfer: share of trials at the M40 first opportunity, by arm, same permutation scheme."""
import math, itertools, random, functools, statistics as stt
from f35b_model import *
MARGIN = 7.94          # equivalence margin, ms (one dwell = 2 slots)
CAP_SLOT = 40          # P3/NC: latency winsorised at 40 slots (158.8 ms); later replies and no reply score as the cap
CENSOR_SLOT = 1008     # end of the measurement block: no reply = failed recovery, scored at the window end
OFF_SUPPORT = 13       # off-model first replies spread over slots 0..12

@functools.lru_cache(maxsize=None)
def cand_c(order, anchor, gap, T0, D):
    return tuple(candidates(order, anchor, gap, T0, D, n=2))

def loglik(trials, T0, D):
    """Four-category mixture, weights fitted by maximum likelihood for each model:
       first  - first reply at the model's first opportunity (any slot, even beyond the early window);
       second - at its second opportunity;
       early  - any other first reply in slots 0..12, spread uniformly over those 13 slots;
       late   - any other first reply after slot 12, or no reply at all (censored / failed recovery).
    'late' is one lumped category: it carries no timing information, so it cannot favour a model by its shape, only by
    how many trials each model fails to explain. Every trial therefore has a proper probability under every model
    (revision 2 fix: late and censored trials were previously scored with the 0..12 uniform density)."""
    n1 = n2 = ne = nl = 0
    for t in trials:
        c = cand_c(t['order'], t['anchor'], t['gap'], T0, D)
        if t['k'] is not None and t['k'] == c[0]: n1 += 1
        elif t['k'] is not None and t['k'] == c[1]: n2 += 1
        elif t['k'] is not None and t['k'] <= OFF_SUPPORT - 1: ne += 1
        else: nl += 1
    N = n1 + n2 + ne + nl; ll = 0.0
    for n, div in ((n1, 1), (n2, 1), (ne, OFF_SUPPORT), (nl, 1)):
        if n: ll += n * (math.log(n / N) - math.log(div))
    return ll, n1, n2, ne + nl, nl

def fit_models(trials, thr=math.log(20)):
    r = {m: loglik(trials, *MODELS[m]) for m in MODELS}
    best = max(r, key=lambda m: r[m][0])
    lr = {m: r['M40'][0] - r[m][0] for m in MODELS if m != 'M40'}
    if all(v >= thr for v in lr.values()): dec = 'M40'
    elif best != 'M40' and r[best][0] - r['M40'][0] >= thr: dec = 'NOT_M40:' + best
    else: dec = 'INCONCLUSIVE'
    return dict(fits=r, logLR_M40_vs=lr, decision=dec)

def profile_T0D(trials, coarse=False):
    st = 0.5 if coarse else 0.25
    T0s = [28 + i * st for i in range(int(24 / st) + 1)]; Ds = [28 + i * st for i in range(int(20 / st) + 1)]
    grid = {(a, b): loglik(trials, a, b)[0] for a in T0s for b in Ds}
    mx = max(grid.values()); ok = [k for k, v in grid.items() if v >= mx - 2.996]      # chi2(2) 95 % / 2
    best = max(grid, key=grid.get)
    return dict(region=set(ok), T0=best[0], D=best[1], T0_lo=min(k[0] for k in ok), T0_hi=max(k[0] for k in ok),
                D_lo=min(k[1] for k in ok), D_hi=max(k[1] for k in ok), region_size=len(ok))

def latency_ms(t, cap=True):
    k = CENSOR_SLOT if t['k'] is None else t['k']
    return (min(k, CAP_SLOT) if cap else k) * S

def _cell_AB(trials, lab, x, y, basex, key='block', cap=True):
    """For label map lab: diff(delta) = A - delta * B, where delta is subtracted from trials whose OBSERVED label is x."""
    cells = {}
    for t in trials:
        L = lab[t['session']]
        if L not in (x, y): continue
        c = cells.setdefault(t['block'] if key == 'block' else (t['gap'], t['anchor']), {x: [], y: []})
        c[L].append((latency_ms(t, cap), 1.0 if basex[t['session']] else 0.0))
    A = []; B = []
    for c in cells.values():
        if c[x] and c[y]:
            A.append(stt.mean(v for v, _ in c[x]) - stt.mean(v for v, _ in c[y]))
            B.append(stt.mean(w for _, w in c[x]) - stt.mean(w for _, w in c[y]))
    if not A: return float('nan'), float('nan'), 0
    return stt.mean(A), stt.mean(B), len(A)

def _perms(trials, x, y, nperm, rng):
    """Label maps from swapping x and y between the two sessions carrying them within each block (the randomisation)."""
    blocks = {}
    for t in trials: blocks.setdefault(t['block'], {})[t['session']] = t['label']
    pairs = []
    for b, m in sorted(blocks.items()):
        sx = [s for s, l in m.items() if l == x]; sy = [s for s, l in m.items() if l == y]
        if sx and sy: pairs.append((sx[0], sy[0]))
    base = {t['session']: t['label'] for t in trials}
    full = 2 ** len(pairs) <= nperm
    flips = itertools.product((0, 1), repeat=len(pairs)) if full else ([rng.random() < .5 for _ in pairs] for _ in range(nperm))
    out = []
    for f in flips:
        lab = dict(base)
        for (a, b), z in zip(pairs, f):
            if z: lab[a], lab[b] = lab[b], lab[a]
        out.append(lab)
    return out, len(pairs), full

def order_contrast(trials, contrast, nperm=4096, rng=None, alpha=0.05, key='block', cap=True):
    """contrast 'A-T' (V13 traversal minus V11 traversal), 'N-A' (negative control), 'N-T'."""
    rng = rng or random.Random(0xA5A5)
    x, y = contrast.split('-')
    base = {t['session']: t['label'] for t in trials}
    basex = {s: l == x for s, l in base.items()}
    est, _, ncell = _cell_AB(trials, base, x, y, basex, key, cap)
    labs, npairs, exact = _perms(trials, x, y, nperm, rng)
    AB = [_cell_AB(trials, l, x, y, basex, key, cap)[:2] for l in labs]
    AB = [(a, b) for a, b in AB if a == a]
    A0, B0 = _cell_AB(trials, base, x, y, basex, key, cap)[:2]
    def p(delta):
        o = abs(A0 - delta * B0)
        return sum(1 for a, b in AB if abs(a - delta * b) >= o - 1e-9) / len(AB)
    p0 = p(0.0)
    grid = [est + i * 0.25 for i in range(-200, 201)]
    acc90 = [d for d in grid if p(d) > 0.10]; acc95 = [d for d in grid if p(d) > 0.05]
    ci90 = (min(acc90), max(acc90)) if acc90 else (None, None)
    ci95 = (min(acc95), max(acc95)) if acc95 else (None, None)
    cens = {L: sum(1 for t in trials if t['label'] == L and t['k'] is None) for L in (x, y)}
    pmin = 2.0 / len(AB) if AB else 1.0
    if max(cens.values()) >= 2: dec = 'INCONCLUSIVE_CENSORED'
    elif npairs < 6: dec = 'INCONCLUSIVE_BLOCKS_LOST'
    elif pmin > alpha: dec = 'INCONCLUSIVE_TOO_FEW_BLOCKS'
    elif p0 < alpha: dec = 'DIFFERENT'
    elif ci90[0] is not None and ci90[0] > -MARGIN and ci90[1] < MARGIN and ci90[0] > grid[0] and ci90[1] < grid[-1]: dec = 'EQUIVALENT'
    else: dec = 'INCONCLUSIVE'
    return dict(contrast=contrast, est_ms=est, cells=ncell, blocks=npairs, p=p0, n_perm=len(AB), exact=exact,
                ci90=ci90, ci95=ci95, censored=cens, decision=dec)

def transfer(trials, nperm=4096, rng=None):
    """Model transfer: share of trials at the M40 first opportunity, A (V13 traversal) minus T, block-permuted."""
    rng = rng or random.Random(0x7A5F)
    def hit(t):
        return t['k'] is not None and t['k'] == cand_c(t['order'], t['anchor'], t['gap'], *MODELS['M40'])[0]
    base = {t['session']: t['label'] for t in trials}
    def d(lab):
        a = [hit(t) for t in trials if lab[t['session']] == 'A']; b = [hit(t) for t in trials if lab[t['session']] == 'T']
        return (sum(a) / len(a) - sum(b) / len(b)) if a and b else float('nan')
    labs, _, _ = _perms(trials, 'A', 'T', nperm, rng); obs = d(base); v = [d(l) for l in labs]
    share = {L: (sum(hit(t) for t in trials if t['label'] == L), sum(1 for t in trials if t['label'] == L)) for L in 'TAN'}
    return dict(diff=obs, p=sum(1 for x in v if abs(x) >= abs(obs) - 1e-9) / len(v), share=share)

def anchor_balance(trials):
    from collections import Counter
    return Counter((t['label'], t['anchor']) for t in trials)
