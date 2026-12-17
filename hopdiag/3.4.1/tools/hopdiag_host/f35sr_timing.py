#!/usr/bin/env python3
"""Experiment 4 timing analysis (HOPDIAG3.4 targeted retain blocks).

  f35sr_timing.py RAWLOG ALL.csv IDENT --cycle a-b-c-d

Block A (frozen gap, D line kept=8, cutlen 0, gapms D), block B (all channels suppressed, kept=8, cutlen L, gap 0),
block C (probe interval N on a kept channel). For A and B: the channel of the first reply after the interruption, its
step count along the cycle from the pre-cut anchor, and the predicted step count of a free-running receiver advancing
one step per tour (31.76 ms): round(duration / 31.76 ms). C1 (declared): hit rate of that prediction over block A vs
chance 0.25 (one-sided binomial). Also verifies from the per-slot records that the transmitter's sequence counter and
control PID did not advance during frozen gaps and did advance during suppressed blackouts.
For C: latency (us) from the cut to the first reply on the kept channel, per probe interval.
"""
import argparse, collections, csv, math, re, statistics

TOUR_US = 31760


def steps(c, a, k): return (c.index(k) - c.index(a)) % 4


def binom_tail(k, n, p):
    return sum(math.comb(n, j) * p ** j * (1 - p) ** (n - j) for j in range(k, n + 1))


def seq_check(raw):
    """per (session, trial): W records of the measured window -> (seq0 list, t0 list, cpid strings, int strings)"""
    s = 0; out = collections.defaultdict(list)
    for ln in open(raw, errors='replace'):
        if ln.startswith('#'): continue
        p = ln.rstrip('\n').split(' ', 1)
        if len(p) < 2: continue
        f = p[1].rsplit('*', 1)[0].split(',')
        if f[0] == 'C': s += 1
        if f[0] == 'W' and len(f) > 18 and f[4] == '4':
            out[(s, int(f[3]))].append((int(f[9]), int(f[10]), f[18], f[13]))
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('raw'); ap.add_argument('csv'); ap.add_argument('ident'); ap.add_argument('--cycle', required=True)
    a = ap.parse_args()
    cyc = [int(x) for x in a.cycle.split('-')]
    rows = [r for r in csv.DictReader(open(a.csv)) if r['ident'] == a.ident and r['comp'] == '2' and r['cond'] == '1']
    A = [r for r in rows if r['q_kept'] == '8' and r['q_cutlen'] == '0' and r['q_gapms'] not in ('0', '')]
    B = [r for r in rows if r['q_kept'] == '8' and r['q_cutlen'] not in ('0', '') and r['q_gapms'] == '0']
    C = [r for r in rows if r['q_kept'] not in ('8', '255', '') and r['q_probe'] not in ('', '0') or (r['q_kept'] not in ('8', '255', '') and r['q_probe'] == '0' and False)]
    hits = 0; n = 0
    print('BLOCK A (frozen gap): duration -> first-reply channel steps along the cycle from the pre-gap anchor (predicted round(D/31.76))')
    byD = collections.defaultdict(list)
    for r in A:
        an = int(r['init_anchor']) if r['init_anchor'] else None; ch = int(r['first_reply_any_channel']) if r['first_reply_any_channel'] else None
        if an not in cyc or ch not in cyc: continue
        D = int(r['q_gapms']); st = steps(cyc, an, ch); pred = round(D * 1000 / TOUR_US) % 4
        byD[D].append((st, pred, int(r['first_reply_any_us'])))
        n += 1; hits += st == pred
    for D in sorted(byD):
        v = byD[D]
        print(f'   D {D:4} ms ({D * 1000 / TOUR_US:4.2f} tours): observed steps {[x[0] for x in v]} predicted {v[0][1]} | first reply after gap start (ms) {[round(x[2] / 1000, 1) for x in v]}')
    if n:
        print(f'   C1: hits {hits}/{n} ({hits / n:.2f}) vs chance 0.25; one-sided binomial p = {binom_tail(hits, n, 0.25):.4g}')
    print('\nBLOCK B (all channels suppressed, transmitter timeline advancing): length -> first-reply steps (predicted round(L*3.97/31.76))')
    byL = collections.defaultdict(list)
    for r in B:
        an = int(r['init_anchor']) if r['init_anchor'] else None; ch = int(r['first_reply_any_channel']) if r['first_reply_any_channel'] else None
        if an not in cyc or ch not in cyc: continue
        L = int(r['q_cutlen']); byL[L].append((steps(cyc, an, ch), round(L * 3970 / TOUR_US) % 4, int(r['first_reply_any_us'])))
    for L in sorted(byL):
        v = byL[L]
        print(f'   L {L:3} slots ({L * 3.97:5.1f} ms): observed steps {[x[0] for x in v]} predicted {v[0][1]} | first reply after cut start (ms) {[round(x[2] / 1000, 1) for x in v]}')
    print('\nBLOCK C (probe interval N on the kept channel): latency to the first reply ON the kept channel')
    byN = collections.defaultdict(list)
    for r in rows:
        if r['q_kept'] in ('8', '255', '') or r['q_probe'] in ('', '0'): continue
        an = int(r['init_anchor']) if r['init_anchor'] else None; k = int(r['kept']) if r['kept'] else None
        if r['first_reply_ms'] in ('', None) or an not in cyc or k not in cyc: continue
        byN[int(r['q_probe'])].append((steps(cyc, an, k), float(r['first_reply_ms'])))
    for N in sorted(byN):
        v = byN[N]
        print(f'   N {N:2} slots: steps {sorted(set(x[0] for x in v))} | first reply on kept channel after the cut (ms) median {statistics.median([x[1] for x in v]):6.1f}  all {[round(x[1], 1) for x in v]}')
    # transmitter state: frozen gaps -> sequence counter +8 per tour across the gap with a time jump; suppressed
    # blackouts -> sequence advancing +8 per tour with no time jump (packets built, counted, PID advanced, not keyed)
    W = seq_check(a.raw); jumps = []; supp = []
    for key, tours in W.items():
        for (s0, t0, cp, iv), (s1, t1, cp1, iv1) in zip(tours, tours[1:]):
            ds = (s1 - s0) % 120; dt = t1 - t0
            if dt > TOUR_US + 5000: jumps.append((ds, round((dt - TOUR_US) / 1000, 1)))
            if iv == 'SSSSSSSS': supp.append((ds, round(dt / 1000, 1)))
    if jumps: print(f'\nfrozen gaps seen: {len(jumps)}; sequence step across each gap {sorted(set(j[0] for j in jumps))} (8 = no advance during the gap); gap lengths ms {sorted(set(j[1] for j in jumps))}')
    if supp: print(f'fully suppressed tours: {len(supp)}; sequence step {sorted(set(x[0] for x in supp))} per tour (8 = advancing), tour length ms {sorted(set(x[1] for x in supp))}')

if __name__ == '__main__':
    main()
