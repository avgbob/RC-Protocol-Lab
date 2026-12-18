#!/usr/bin/env python3
"""Monte-Carlo operating characteristics of the Stage 2 design (blackout by traversal + clock discriminator + negative
control). Truth = M40 unless --truth. Reply model fitted to the 17 Dec retain-one data: first opportunity caught 78 %,
second 7 %, otherwise an off-model first reply uniform over 0..12 slots (15 %). Session-level heterogeneity: the
per-session exact-catch probability is drawn from Beta(mean 0.78, concentration 15)."""
from collections import Counter
import random, math, itertools, statistics as stt, sys, argparse
from f35b_model import *
from f35b_analysis import fit_models, order_contrast, profile_T0D, transfer

P1_BASE = 0.78

def simulate(sched, truth, rng, asc_p1=None, a_late=0.0):
    trials = []; T0, D = MODELS[truth] if isinstance(truth, str) else truth
    for sess in sched:
        m = asc_p1 if (asc_p1 is not None and sess['order'] == 'ASC') else P1_BASE
        p1 = rng.betavariate(m * 15, (1 - m) * 15)
        anchor = rng.choice(CYC)                                  # ACQ anchor (dominant channel)
        for rd in range(sess['rounds']):
            conds = [0, 1]; rng.shuffle(conds)                    # firmware permutation per round
            for c in conds:
                if c == 0: continue                               # control: receiver stays on its anchor
                cand = candidates(sess['order'], anchor, sess['gap'], T0, D)
                u = rng.random()
                if u < p1: k = cand[0]
                elif u < p1 + 0.07: k = cand[1]
                elif u < p1 + 0.07 + a_late: k = None if rng.random() < 0.25 else rng.randint(13, 60)
                else: k = rng.randint(0, 12)
                trials.append(dict(session=sess['session'], block=sess['block'], label=sess['label'], order=sess['order'],
                                   gap=sess['gap'], anchor=anchor, k=k, censored=False))
                if k is not None: anchor = tx_channel(sess['order'], k)   # chained receiver state (unchanged if censored)
    return trials

def true_effect(sched, truth):
    T0, D = MODELS[truth] if isinstance(truth, str) else truth; gaps = sorted({x['gap'] for x in sched}); d = []
    for g in gaps:
        for an in CYC:
            def e(o):
                c = candidates(o, an, g, T0, D); return S * (0.78 * c[0] + 0.07 * c[1] + 0.15 * 6)
            d.append(e('ASC') - e('TABLE'))
    return stt.mean(d)

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--n', type=int, default=200); ap.add_argument('--truth', default='M40')
    ap.add_argument('--rounds', type=int, default=2); ap.add_argument('--asc_p1', type=float, default=None); ap.add_argument('--gaps', default='8,40,96,164'); ap.add_argument('--reps', type=int, default=2); ap.add_argument('--key', default='block'); ap.add_argument('--late', type=float, default=0.0); ap.add_argument('--p1', type=float, default=0.78); ap.add_argument('--T0', type=float); ap.add_argument('--D', type=float)
    a = ap.parse_args()
    P1_BASE = a.p1
    if a.T0 is not None: a.truth = (a.T0, a.D)
    from f35b_schedule import build
    sched = build(gaps=[int(g) for g in a.gaps.split(',')], rounds=a.rounds, reps=a.reps)
    rng = random.Random(12345)
    sel = []; ci_T0 = []; ci_D = []; eqv = {'A-T': 0, 'N-A': 0}; rej = {'A-T': 0, 'N-A': 0}; ests = {'A-T': [], 'N-A': []}; cells = {'A-T': [], 'N-A': []}; ci90w = {'A-T': [], 'N-A': []}; anc = Counter()
    from collections import Counter
    trp = []; trd = []; selA = []; cov = []
    for it in range(a.n):
        tr = simulate(sched, a.truth, rng, a.asc_p1, a.late); tf = transfer(tr, nperm=256, rng=rng); anc.update((t['label'], t['anchor']) for t in tr); trp.append(tf['p'] < 0.05); trd.append(tf['diff'])
        f = fit_models(tr); sel.append(f['decision']); selA.append(fit_models([t for t in tr if t['order'] == 'ASC'])['decision'])
        p = profile_T0D(tr, coarse=True); tt = MODELS[a.truth] if isinstance(a.truth, str) else a.truth; cov.append((round(tt[0] * 2) / 2, round(tt[1] * 2) / 2) in p['region']); ci_T0.append(p['T0_hi'] - p['T0_lo']); ci_D.append(p['D_hi'] - p['D_lo'])
        for c in ('A-T', 'N-A'):
            r = order_contrast(tr, c, nperm=256, rng=rng, key=a.key)
            ests[c].append(r['est_ms']); cells[c].append(r['cells']); ci90w[c].append((r['ci90'][1]-r['ci90'][0]) if r['ci90'][0] is not None else 99); eqv[c] += r['decision'] == 'EQUIVALENT'; rej[c] += r['decision'] == 'DIFFERENT'
    from collections import Counter
    print('true cell-standardised A-T (ms):', round(true_effect(sched, a.truth), 2))
    print('late/censored share', a.late)
    print('truth', a.truth, 'rounds', a.rounds, 'gaps', a.gaps, 'sims', a.n)
    print('model decision (all trials)', Counter(sel)); print('model decision (V13-traversal sessions A+N only)', Counter(selA))
    print('true (T0, D) inside the 95%% profile region: %.2f' % (sum(cov) / len(cov)))
    print('T0 95%% CI width median %.1f ms, D 95%% CI width median %.1f ms' % (stt.median(ci_T0), stt.median(ci_D)))
    print('transfer A-T exact-hit share: mean diff %.3f, P(p<0.05) %.2f' % (stt.mean(trd), sum(trp) / len(trp)))
    print('mean blackout trials per (label, anchor):', {k: round(v / a.n, 1) for k, v in sorted(anc.items())})
    for c in ests: print('%s cells with both arms: median %d (min %d); 90%% CI width median %.1f ms' % (c, stt.median(cells[c]), min(cells[c]), stt.median(ci90w[c])))
    for c in ests: print(c, 'mean est %.2f ms sd %.2f | P(equivalent) %.2f P(different) %.2f' % (stt.mean(ests[c]), stt.pstdev(ests[c]), eqv[c] / a.n, rej[c] / a.n))
