#!/usr/bin/env python3
"""Paired round-level comparison of competing recovery cycles.

  f35sr_compare.py ALL.csv IDENT --cycle A-B-C-D --cycle E-F-G-H [...] [--sessions i,j] [--exclude-touch]

For every round (session, order, round) and every declared cycle: the within-round Kendall score
S_c = sum over pairs of cut trials in that round of sign(steps_c(a) - steps_c(b)) * sign(latency(a) - latency(b)).
Cycles are then compared head to head on the SAME rounds: for each pair (c1, c2) the per-round differences
S_c1 - S_c2, their sum, the number of rounds favouring each, an exact two-sided sign test over rounds with a
non-zero difference, and a round-permutation (sign-flip) p on the summed difference. Also reported per cycle:
mean within-round tau and the number of rounds with a positive score. Unit = round.
"""
import argparse, collections, itertools, math, random, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import f35sr_cycle_eval as E


def round_scores(d, cyc):
    blk = E.blocks_of(d); out = {}
    for b, idx in blk.items():
        s = 0; n = 0
        for i, j in itertools.combinations(idx, 2):
            dx = E.steps(cyc, d[i]['a'], d[i]['k']) - E.steps(cyc, d[j]['a'], d[j]['k']); dy = d[i]['y'] - d[j]['y']
            n += 1
            if dx and dy: s += 1 if dx * dy > 0 else -1
        out[b] = (s, n)
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('csv'); ap.add_argument('ident')
    ap.add_argument('--cycle', action='append', required=True); ap.add_argument('--sessions'); ap.add_argument('--perm', type=int, default=20000)
    a = ap.parse_args()
    ses = {int(s) for s in a.sessions.split(',')} if a.sessions else None
    d = E.load(a.csv, a.ident, ses)
    if not d: print('no cut trials'); return
    cycles = {c: [int(x) for x in c.split('-')] for c in a.cycle}
    sc = {c: round_scores(d, v) for c, v in cycles.items()}
    rounds = sorted(next(iter(sc.values())))
    print(f'{a.ident}: {len(d)} cut trials in {len(rounds)} rounds')
    for c in cycles:
        tot = sum(s for s, n in sc[c].values()); pairs = sum(n for s, n in sc[c].values())
        pos = sum(1 for s, n in sc[c].values() if s > 0)
        print(f'  {c}: within-round tau {tot / pairs if pairs else 0:+.3f} ({tot}/{pairs} pairs), rounds with positive score {pos}/{len(rounds)}')
    rng = random.Random(7)
    for c1, c2 in itertools.combinations(cycles, 2):
        diffs = [sc[c1][r][0] - sc[c2][r][0] for r in rounds]
        nz = [x for x in diffs if x]; k = sum(1 for x in nz if x > 0); n = len(nz)
        p_sign = min(1.0, 2 * sum(math.comb(n, j) for j in range(max(k, n - k), n + 1)) / 2 ** n) if n else 1.0
        obs = abs(sum(diffs)); ge = sum(1 for _ in range(a.perm) if abs(sum(x if rng.random() < .5 else -x for x in diffs)) >= obs)
        print(f'  {c1} vs {c2}: summed difference {sum(diffs):+d}; rounds favouring first {k}, second {n - k}, tied {len(diffs) - n}; '
              f'sign test p {p_sign:.4g}; sign-flip p {(ge + 1) / (a.perm + 1):.4g}')


if __name__ == '__main__':
    main()
