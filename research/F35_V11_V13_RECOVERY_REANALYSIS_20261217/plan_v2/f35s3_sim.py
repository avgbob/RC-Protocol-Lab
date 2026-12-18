#!/usr/bin/env python3
"""Operating characteristics of optional Stage 3 (interleaved retain-one, step-1 channel kept, 08 00 92, TABLE vs ASC,
plus an ASC duplicate as negative control). Same session/block/permutation framework as Stage 2. Latency = first reply
on the kept channel after the last transmitted anchor packet (cut 504 slots from TX index 0)."""
import random, statistics as stt, sys, argparse
sys.path.insert(0, '.')
from f35b_model import S, CYC, txo, on, MODELS
from f35b_analysis import order_contrast
from f35b_schedule import build

def opps(order, anchor, T0, D, n=3):
    o = txo(order); kept = CYC[(CYC.index(anchor) + 1) % 4]; ai = o.index(anchor); p = (o.index(kept) - ai) % 4
    slots = sorted(s for m in range(40) for s in (2 * p - 1 + 8 * m, 2 * p + 8 * m) if s > 0)
    # time from the last transmitted anchor packet; the cut starts at TX index 0 so the anchor dwell may precede it
    return [s for s in slots if on(s * S, T0, D) == 1][:n], kept

def simulate(sched, rng, T0=41.7, D=39.7):
    tr = []
    for x in sched:
        p1 = rng.betavariate(0.78 * 15, 0.22 * 15); anchor = rng.choice(CYC)
        for _ in range(x['rounds']):
            c, kept = opps(x['order'], anchor, T0, D); u = rng.random()
            k = c[0] if u < p1 else c[1] if u < p1 + 0.07 else rng.randint(1, 40)
            tr.append(dict(session=x['session'], block=x['block'], label=x['label'], order=x['order'], gap=0, anchor=anchor, k=k))
            anchor = kept
    return tr

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--n', type=int, default=200); ap.add_argument('--rounds', type=int, default=3)
    ap.add_argument('--reps', type=int, default=8); a = ap.parse_args()
    sched = build(gaps=(0,), reps=a.reps, rounds=a.rounds, seed=0x53A11CE); rng = random.Random(99)
    from collections import Counter
    res = {'A-T': Counter(), 'N-A': Counter()}; est = {'A-T': [], 'N-A': []}
    for _ in range(a.n):
        tr = simulate(sched, rng)
        for c in res:
            r = order_contrast(tr, c, nperm=256, rng=rng, key='block'); res[c][r['decision']] += 1; est[c].append(r['est_ms'])
    pred = {o: stt.mean(opps(o, an, 41.7, 39.7)[0][0] * S for an in CYC) for o in ('TABLE', 'ASC')}
    print('blocks', a.reps, 'rounds', a.rounds, 'sessions', len(sched), 'minutes about %.1f' % (len(sched) * (5.6 + 2 * a.rounds * 5.04) / 60))
    print('M40 first-opportunity mean latency: TABLE %.1f ms, ASC (V13) %.1f ms' % (pred['TABLE'], pred['ASC']))
    for c in res: print(c, 'est mean %.1f sd %.1f' % (stt.mean(est[c]), stt.pstdev(est[c])), dict(res[c]))
