#!/usr/bin/env python3
"""Recovery-direction test for the retain-one (Pascal) runs: does the receiver recover faster when the kept channel is
the next LOWER or the next HIGHER frequency of its anchor (circular frequency-sorted hop set, wraparound included)?

  f35sr_direction.py CSV [CSV ...] [--ident B1] [--predict lower|higher]

Outcome per cut trial: excess latency = first reply after the cut minus the first transmission on the kept channel
(the unavoidable wait is removed). Class score: lower = 1, opposite = 2, higher = 3. Statistic: Spearman(class, excess).
Statistical unit: the round. The p value comes from a permutation of class labels WITHIN each (order, round) block, so
round-to-round drift and the per-round grouping are respected; a round-level sign test (mean excess higher minus lower,
rounds with both classes) is reported beside it. Strata: transmitted order, kept frequency, initial anchor, cut phase,
wraparound, and the kept channel's own reception quality (reply rate once answered) with the misses that quality
alone would predict.
"""
import argparse, collections, csv, math, random, statistics

CLS = {'lower': 1, 'opposite': 2, 'higher': 3}


def rank(v):
    s = sorted(range(len(v)), key=lambda i: v[i]); r = [0.0] * len(v); i = 0
    while i < len(v):
        j = i
        while j + 1 < len(v) and v[s[j + 1]] == v[s[i]]: j += 1
        for k in range(i, j + 1): r[s[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def spearman(a, b):
    ra, rb = rank(a), rank(b); n = len(a); ma, mb = sum(ra) / n, sum(rb) / n
    num = sum((p - ma) * (q - mb) for p, q in zip(ra, rb))
    den = math.sqrt(sum((p - ma) ** 2 for p in ra) * sum((q - mb) ** 2 for q in rb))
    return num / den if den else 0.0


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('csv', nargs='+'); ap.add_argument('--ident')
    ap.add_argument('--predict', choices=('lower', 'higher'), default='lower', help='direction declared in advance')
    ap.add_argument('--perm', type=int, default=20000)
    a = ap.parse_args()
    rows = [r for f in a.csv for r in csv.DictReader(open(f))]
    rows = [r for r in rows if r['cond'] != '0' and r['rel_freq'] in CLS and r['excess_ms'] not in ('', None)
            and (not a.ident or r['ident'] == a.ident)]
    if not rows: print('no cut trials'); return
    sign = 1 if a.predict == 'lower' else -1          # 'lower fastest' predicts a positive correlation with the class score
    x = [CLS[r['rel_freq']] for r in rows]; y = [float(r['excess_ms']) for r in rows]
    blk = [(r['ident'], r['order'], r['round']) for r in rows]
    r0 = sign * spearman(x, y)
    groups = collections.defaultdict(list)
    for i, b in enumerate(blk): groups[b].append(i)
    random.seed(12345); ge = 0
    for _ in range(a.perm):
        xx = x[:]
        for idx in groups.values():
            lab = [x[i] for i in idx]; random.shuffle(lab)
            for i, l in zip(idx, lab): xx[i] = l
        if sign * spearman(xx, y) >= r0: ge += 1
    p = (ge + 1) / (a.perm + 1)
    print(f'declared direction: {a.predict.upper()} neighbour recovers fastest | cut trials {len(rows)} in {len(groups)} rounds')
    print(f'Spearman(class, excess latency) signed for the prediction = {r0:+.3f}; within-round permutation p (one-sided) = {p:.4g}')
    # round-level sign test
    diffs = []
    for b, idx in sorted(groups.items()):
        lo = [y[i] for i in idx if x[i] == 1]; hi = [y[i] for i in idx if x[i] == 3]
        if lo and hi: diffs.append((b, statistics.mean(hi) - statistics.mean(lo)))
    k = sum(1 for _, d in diffs if sign * d > 0); n = len(diffs)
    ps = sum(math.comb(n, j) for j in range(k, n + 1)) / 2 ** n if n else float('nan')
    print(f'round-level: rounds with both lower and higher cuts {n}; prediction holds in {k}; sign-test p (one-sided) = {ps:.4g}')
    for b, d in diffs: print(f'   {b}: higher - lower = {d:+.1f} ms')
    print('\nexcess latency (ms) by class:')
    for c in ('lower', 'opposite', 'higher'):
        v = [float(r['excess_ms']) for r in rows if r['rel_freq'] == c]
        if v: print(f'  {c:8} n={len(v):2} median {statistics.median(v):6.1f}  range {min(v):.1f}..{max(v):.1f}')
    for key, name in (('order', 'transmitted order'), ('kept', 'kept frequency'), ('init_anchor', 'initial anchor'),
                      ('cut_phase', 'cut phase (slot in tour)'), ('wraps', 'step wraps around the row edge')):
        print(f'\nby {name}: class -> median excess ms (n)')
        for val in sorted(set(r[key] for r in rows)):
            g = [r for r in rows if r[key] == val]
            cells = []
            for c in ('lower', 'opposite', 'higher'):
                v = [float(r['excess_ms']) for r in g if r['rel_freq'] == c]
                cells.append(f'{c} {statistics.median(v):6.1f} ({len(v)})' if v else f'{c}    -   (0)')
            print(f'  {val:>12}: ' + ' | '.join(cells))
    print('\nreception quality of each kept channel once answered (reply rate) and the misses it alone predicts:')
    for val in sorted(set(r['kept'] for r in rows)):
        q = [float(r['kept_quality']) for r in rows if r['kept'] == val and r['kept_quality'] not in ('', None)]
        if q:
            m = statistics.median(q); exp = (1 - m) / m if m > 0 else float('inf')
            obs = statistics.median([int(r['missed_before_first_reply']) for r in rows if r['kept'] == val])
            print(f'  {val:>3}: quality {m:.3f} -> expected misses {exp:.2f}; observed median misses {obs}')


if __name__ == '__main__':
    main()
