#!/usr/bin/env python3
"""Targeted-transition scoring (retain-one Compl 2). Unit = targeted cut trial.
  f35sr_targeted.py ALL.csv IDENT --rule a-b-c-d --alt e-f-g-h [--sessions i,j] [--quality Q.csv] [--minq 0.5]
For each targeted cut: observed excess latency (tours) vs each cycle's predicted step count; absolute errors; paired
error difference (alt minus rule) with a two-sided sign-flip permutation over trials. Sensitivity: trials whose kept
channel's locked reply rate (from a separate quality block) is below --minq removed."""
import argparse, csv, random, statistics, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import f35sr_cycle_eval as E


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('csv'); ap.add_argument('ident'); ap.add_argument('--rule', required=True); ap.add_argument('--alt', required=True)
    ap.add_argument('--sessions'); ap.add_argument('--quality'); ap.add_argument('--minq', type=float, default=0.5); ap.add_argument('--perm', type=int, default=50000)
    a = ap.parse_args()
    ses = {int(s) for s in a.sessions.split(',')} if a.sessions else None
    rows = [r for r in csv.DictReader(open(a.csv)) if r['ident'] == a.ident and r['comp'] == '2' and r['cond'] == '1' and r['excess_ms'] and r['kept'] != r['init_anchor']
            and (not ses or int(r['session']) in ses)]
    rule = [int(x) for x in a.rule.split('-')]; alt = [int(x) for x in a.alt.split('-')]
    q = {}
    if a.quality:
        for r in csv.DictReader(open(a.quality)):
            if r['ident'] == a.ident and r['kept_quality']: q.setdefault(int(r['kept']), []).append(float(r['kept_quality']))
        q = {k: statistics.median(v) for k, v in q.items()}
        print('kept-channel locked reply rate (quality block, median):', {k: round(v, 3) for k, v in sorted(q.items())})

    def score(sel, label):
        d = []
        print(f'\n{label}: {len(sel)} targeted cuts')
        for r in sel:
            an, k = int(r['init_anchor']), int(r['kept']); y = float(r['excess_ms']) / E.TOUR_MS
            er, ea = abs(y - E.steps(rule, an, k)), abs(y - E.steps(alt, an, k)); d.append(ea - er)
            print(f'   {an:>3} -> {k:<3} observed {y:4.1f} tours | rule {E.steps(rule, an, k)} (err {er:.1f}) | alt {E.steps(alt, an, k)} (err {ea:.1f})')
        if not d: return
        rng = random.Random(5); obs = abs(sum(d))
        ge = sum(1 for _ in range(a.perm) if abs(sum(x if rng.random() < .5 else -x for x in d)) >= obs)
        nr = sum(1 for x in d if x > 0); na = sum(1 for x in d if x < 0)
        print(f'   mean error rule {statistics.mean(abs(float(r["excess_ms"]) / E.TOUR_MS - E.steps(rule, int(r["init_anchor"]), int(r["kept"]))) for r in sel):.2f}, '
              f'alt {statistics.mean(abs(float(r["excess_ms"]) / E.TOUR_MS - E.steps(alt, int(r["init_anchor"]), int(r["kept"]))) for r in sel):.2f} tours; '
              f'trials closer to rule {nr}, to alt {na}, tied {len(d) - nr - na}; sign-flip p (two-sided) {(ge + 1) / (a.perm + 1):.4g}')
    score(rows, 'PRIMARY (all targeted cuts)')
    if q:
        score([r for r in rows if q.get(int(r['kept']), 1.0) >= a.minq], f'SENSITIVITY (kept-channel quality >= {a.minq})')
    score([r for r in rows if r['timing_anomalies_meas'] == '0'], 'SENSITIVITY (no timing anomaly in the measured window)')


if __name__ == '__main__':
    main()
