#!/usr/bin/env python3
"""Per-cell predictions for Stage 2 (written before any run): first and second reply opportunities (slots and ms after
the end of the frozen gap) for every traversal x gap x pre-gap anchor, under the fitted model M40 (T0 41.7, D 39.7) and
the three alternatives (31.76 ms steps; hybrids). Also the M40 prediction's robustness over T0 40-43.5, D 38.5-41."""
import csv, itertools
from f35b_model import *
GAPS = (8, 40, 96, 164)
rows = []
for o in ('TABLE', 'ASC'):
    for g in GAPS:
        for a in CYC:
            r = dict(traversal=o, arm='T (V11)' if o == 'TABLE' else 'A/N (V13)', gap_ms=g, anchor=a,
                     L_ms=round((7 - 2 * txo(o).index(a)) * S + g, 2))
            for m in MODELS:
                c = candidates(o, a, g, *MODELS[m], n=2)
                r[f'{m}_slot1'] = c[0]; r[f'{m}_ms1'] = round(c[0] * S, 1); r[f'{m}_slot2'] = c[1]
            alt = {candidates(o, a, g, T0, D)[0] for T0, D in itertools.product((40.0, 41.7, 43.5), (38.5, 39.7, 41.0))}
            r['M40_robust_over_fit_range'] = len(alt) == 1
            r['discriminates'] = ' '.join(m for m in MODELS if m != 'M40' and r[f'{m}_slot1'] != r['M40_slot1'])
            rows.append(r)
with open('predictions_stage2.csv', 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
for o in ('TABLE', 'ASC'):
    ms = [r['M40_ms1'] for r in rows if r['traversal'] == o]
    print(o, 'M40 mean first-opportunity latency %.1f ms (max %.1f) over 16 cells' % (sum(ms) / len(ms), max(ms)))
print('cells where M40 differs from', {m: sum(r[f'{m}_slot1'] != r['M40_slot1'] for r in rows) for m in MODELS if m != 'M40'}, 'of', len(rows))
print('cells robust over the fit range', sum(r['M40_robust_over_fit_range'] for r in rows), 'of', len(rows))
