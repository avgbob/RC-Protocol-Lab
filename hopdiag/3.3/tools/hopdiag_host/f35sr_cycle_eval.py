#!/usr/bin/env python3
"""Recovery-cycle evaluation for the retain-one (Pascal) runs.

  f35sr_cycle_eval.py ALL.csv IDENT [--cycle 24-71-39-55] [--sessions 3,4,5] [--perm 5000]

Unit: the cut trial's excess latency (first reply after the cut minus the first transmission on the kept channel), in
tours (31.75 ms). Rounds (session, order, round) are the exchangeable blocks for every permutation test.

1. 4x4 matrix: initial anchor x kept channel, median excess (tours) and n.
2. Frozen-cycle test (if --cycle): Spearman(forward steps along the declared cycle, excess), one-sided, within-round
   permutation; no search over cycles.
3. Per-transition check: for every anchor -> kept transition, observed median vs the declared step count, and a
   per-transition one-sided sign of agreement (does it rank where the cycle says?).
4. Search over all 6 directed cycles: best cycle and its p from the MAXIMUM statistic under the same permutation
   (selection-corrected).
5. Held-out prediction (leave one round out): the cycle is chosen on the other rounds, the held-out round's trials are
   predicted; compared with alternative models fitted the same way:
     cycle (steps x slope + intercept), kept-only (channel reception / fixed-frequency scan), anchor-only,
     schedule (slots from cut to the kept channel's first transmission), free per-transition means (no single cycle),
     grand mean (null). Metric: mean absolute error in tours.
"""
import argparse, collections, csv, itertools, math, random, statistics

TOUR_MS = 31.75


def rk(v):
    s = sorted(range(len(v)), key=lambda i: v[i]); r = [0.0] * len(v); i = 0
    while i < len(v):
        j = i
        while j + 1 < len(v) and v[s[j + 1]] == v[s[i]]: j += 1
        for k in range(i, j + 1): r[s[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def rho(x, y):
    a, b = rk(x), rk(y); n = len(a); ma, mb = sum(a) / n, sum(b) / n
    d = math.sqrt(sum((p - ma) ** 2 for p in a) * sum((q - mb) ** 2 for q in b))
    return sum((p - ma) * (q - mb) for p, q in zip(a, b)) / d if d else 0.0


def steps(cyc, a, k): return (cyc.index(k) - cyc.index(a)) % 4


def load(path, ident, sessions):
    out = []
    for r in csv.DictReader(open(path)):
        if r['ident'] != ident or r['cond'] == '0' or not r['excess_ms'] or r['kept'] == r['init_anchor']: continue
        if sessions and int(r['session']) not in sessions: continue
        out.append(dict(a=int(r['init_anchor']), k=int(r['kept']), y=float(r['excess_ms']) / TOUR_MS,
                        blk=(r['session'], r['order'], r['round']), wait=int(r['first_opportunity_slots'] or 0)))
    return out


def blocks_of(d):
    b = collections.defaultdict(list)
    for i, t in enumerate(d): b[t['blk']].append(i)
    return b


def perm_y(d, blk, rng):
    y = [t['y'] for t in d]
    for idx in blk.values():
        v = [y[i] for i in idx]; rng.shuffle(v)
        for i, val in zip(idx, v): y[i] = val
    return y


def fit_predict(train, test, model, cycles):
    gm = statistics.mean(t['y'] for t in train)
    if model == 'null': return [gm] * len(test)
    if model == 'cycle':
        best = max(cycles, key=lambda c: rho([steps(c, t['a'], t['k']) for t in train], [t['y'] for t in train]))
        xs = [steps(best, t['a'], t['k']) for t in train]; ys = [t['y'] for t in train]
        mx = statistics.mean(xs); sxx = sum((x - mx) ** 2 for x in xs)
        b = sum((x - mx) * (y - gm) for x, y in zip(xs, ys)) / sxx if sxx else 0.0
        return [gm + b * (steps(best, t['a'], t['k']) - mx) for t in test]
    key = {'kept': lambda t: t['k'], 'anchor': lambda t: t['a'], 'transition': lambda t: (t['a'], t['k']),
           'schedule': lambda t: t['wait'] // 2}[model]
    m = collections.defaultdict(list)
    for t in train: m[key(t)].append(t['y'])
    return [statistics.mean(m[key(t)]) if m.get(key(t)) else gm for t in test]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('csv'); ap.add_argument('ident')
    ap.add_argument('--cycle'); ap.add_argument('--sessions'); ap.add_argument('--perm', type=int, default=5000)
    a = ap.parse_args()
    ses = {int(s) for s in a.sessions.split(',')} if a.sessions else None
    d = load(a.csv, a.ident, ses)
    if len(d) < 8: print('too few cut trials', len(d)); return
    chans = sorted({t['k'] for t in d} | {t['a'] for t in d})
    blk = blocks_of(d); rng = random.Random(2026)
    print(f'identity {a.ident}: {len(d)} cut trials (anchor != kept) in {len(blk)} rounds; channels {chans}')
    print('\n1. median excess latency in tours (n), rows = initial anchor, columns = kept channel')
    m = collections.defaultdict(list)
    for t in d: m[(t['a'], t['k'])].append(t['y'])
    print('        ' + ''.join(f'{k:>11}' for k in chans))
    for an in chans:
        print(f'  {an:>4}  ' + ''.join(f'{(f"{statistics.median(m[(an, k)]):.1f} ({len(m[(an, k)])})" if m[(an, k)] else "-"):>11}' for k in chans))
    cycles = [[chans[0]] + list(p) for p in itertools.permutations(chans[1:])]
    ys = [t['y'] for t in d]
    if a.cycle:
        cyc = [int(c) for c in a.cycle.split('-')]
        xs = [steps(cyc, t['a'], t['k']) for t in d]; r0 = rho(xs, ys)
        ge = sum(1 for _ in range(a.perm) if rho(xs, perm_y(d, blk, rng)) >= r0)
        print(f'\n2. FROZEN cycle {"->".join(map(str, cyc))}: Spearman(steps, excess) = {r0:+.3f}; within-round permutation p (one-sided) = {(ge + 1) / (a.perm + 1):.4g}')
        print('\n3. per transition (anchor -> kept): declared steps | median excess tours (n) | steps implied by rounding')
        bad = 0
        for an in chans:
            for k in chans:
                if an == k or not m[(an, k)]: continue
                st = steps(cyc, an, k); med = statistics.median(m[(an, k)]); imp = max(1, min(3, round(med)))
                ok = imp == st; bad += not ok
                print(f'   {an:>3} -> {k:<3} declared {st} | {med:4.1f} ({len(m[(an, k)])}) | {imp} {"ok" if ok else "MISMATCH"}')
        print(f'   transitions disagreeing with the declared step count: {bad}')
    r_best = {tuple(c): rho([steps(c, t['a'], t['k']) for t in d], ys) for c in cycles}
    best = max(r_best, key=r_best.get); r0 = r_best[best]
    ge = 0
    for _ in range(a.perm):
        yy = perm_y(d, blk, rng)
        if max(rho([steps(c, t['a'], t['k']) for t in d], yy) for c in cycles) >= r0: ge += 1
    print(f'\n4. search over all 6 directed cycles: best {"->".join(map(str, best))} rho {r0:+.3f}; selection-corrected p (max statistic, within-round permutation) = {(ge + 1) / (a.perm + 1):.4g}')
    for c, r in sorted(r_best.items(), key=lambda kv: -kv[1]): print(f'     {"->".join(map(str, c))}  {r:+.3f}')
    print('\n5. leave-one-round-out prediction, mean absolute error (tours); cycle chosen on the training rounds only')
    keys = list(blk)
    chosen = collections.Counter()
    for model in ('cycle', 'transition', 'kept', 'anchor', 'schedule', 'null'):
        err = []
        for kb in keys:
            test = [d[i] for i in blk[kb]]; train = [t for t in d if t['blk'] != kb]
            if model == 'cycle':
                bc = max(cycles, key=lambda c: rho([steps(c, t['a'], t['k']) for t in train], [t['y'] for t in train]))
                chosen['->'.join(map(str, bc))] += 1
            pr = fit_predict(train, test, model, cycles)
            err += [abs(p - t['y']) for p, t in zip(pr, test)]
        print(f'   {model:10} MAE {statistics.mean(err):.2f}')
    print(f'   cycle chosen in the {len(keys)} training folds: {dict(chosen)}')


if __name__ == '__main__':
    main()
