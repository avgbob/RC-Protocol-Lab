#!/usr/bin/env python3
"""Stratified recovery-cycle test (null centred at zero): statistic = sum over rounds of Kendall concordance between
forward steps along a cycle and excess latency, counting only pairs of trials WITHIN the same round. Permuting latency
within rounds gives an exact-in-expectation zero-centred null. Reports the frozen-cycle p (one-sided) for given cycles and
the best of six with the max-statistic (selection-corrected) p.
  f35sr_strat.py ALL.csv IDENT [--cycle a-b-c-d ...] [--sessions i,j] [--perm N]"""
import argparse, itertools, random, statistics, sys
sys.path.insert(0, __import__('os').path.dirname(__file__))
import f35sr_cycle_eval as E


def S(xs, ys, blk):
    s = 0
    for idx in blk.values():
        for i, j in itertools.combinations(idx, 2):
            dx = xs[i] - xs[j]; dy = ys[i] - ys[j]
            if dx and dy: s += 1 if dx * dy > 0 else -1
    return s


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('csv'); ap.add_argument('ident'); ap.add_argument('--cycle', nargs='*', default=[])
    ap.add_argument('--sessions'); ap.add_argument('--perm', type=int, default=5000)
    a = ap.parse_args()
    ses = {int(s) for s in a.sessions.split(',')} if a.sessions else None
    d = E.load(a.csv, a.ident, ses); blk = E.blocks_of(d); rng = random.Random(99)
    chans = sorted({t['k'] for t in d} | {t['a'] for t in d})
    cycles = [[chans[0]] + list(p) for p in itertools.permutations(chans[1:])]
    X = {tuple(c): [E.steps(c, t['a'], t['k']) for t in d] for c in cycles}
    ys = [t['y'] for t in d]
    obs = {c: S(X[c], ys, blk) for c in X}
    pairs = sum(len(v) * (len(v) - 1) // 2 for v in blk.values())
    nulls = []
    for _ in range(a.perm):
        yy = E.perm_y(d, blk, rng); nulls.append({c: S(X[c], yy, blk) for c in X})
    print(f'{a.ident}: {len(d)} cut trials in {len(blk)} rounds, {pairs} within-round pairs')
    best = max(obs, key=obs.get)
    pmax = (sum(1 for n in nulls if max(n.values()) >= obs[best]) + 1) / (a.perm + 1)
    print(f'  best of 6: {"->".join(map(str, best))}  S={obs[best]}  tau_w={obs[best] / pairs:+.3f}  selection-corrected p={pmax:.4g}')
    for c, v in sorted(obs.items(), key=lambda kv: -kv[1]):
        nm = statistics.mean(n[c] for n in nulls)
        print(f'     {"->".join(map(str, c))}  tau_w {v / pairs:+.3f}  (null mean {nm / pairs:+.3f})')
    for cs in a.cycle:
        c = tuple(int(x) for x in cs.split('-'))
        p = (sum(1 for n in nulls if n[c] >= obs[c]) + 1) / (a.perm + 1)
        print(f'  FROZEN {cs}: tau_w {obs[c] / pairs:+.3f}, one-sided p = {p:.4g}')


if __name__ == '__main__':
    main()
