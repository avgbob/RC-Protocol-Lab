#!/usr/bin/env python3
"""EXPLORATORY (not pre-registered). Bearing of the Stage 2 clock plateau on the model-derived anchor-only loss penalty.
D1: for every (T0, D) on the Stage 2 maximum-likelihood plateau (0.5 ms grid, 34-48 ms), the model's V13 - V11 mean
    anchor-only loss latency over selectors 1-3 (anchors averaged), as in the 17 Dec re-analysis (predict.py).
D2: the number of the 519 comparable 17 Dec retain-one trials (re-analysis derived/retain_one_trials_rebuilt.csv) whose
    first reply falls at the model's first opportunity, for each plateau point.
    Caveat: those trials were the original fitting data; this is not a confirmation.
  explore_clock_penalty.py trials_stage2.csv RETAIN_ONE_TRIALS_REBUILT.csv > exploratory_clock_penalty.json"""
import csv, json, sys, statistics as st
from f35b_analysis import loglik
S = 3.97
V13_IDX = [[0, 1, 2, 3], [0, 3, 1, 2], [0, 2, 1, 3], [0, 3, 2, 1]]

def on(t, T0, D):
    return 0 if t < T0 else (1 + int((t - T0) // D)) % 4

def latency_anchor_loss(cycle, txo, anchor, T0, D):
    ai = txo.index(anchor)
    for k in range(1, 400):
        ch = txo[((2 * ai + 1 + k) % 8) // 2]
        if ch == anchor: continue
        if on(k * S, T0, D) == (cycle.index(ch) - cycle.index(anchor)) % 4: return k * S

def penalty(T0, D):
    return st.mean(st.mean(latency_anchor_loss(V13_IDX[s], V13_IDX[s], a, T0, D) for a in range(4)) -
                   st.mean(latency_anchor_loss(V13_IDX[s], [0, 1, 2, 3], a, T0, D) for a in range(4)) for s in (1, 2, 3))

def load_ro(path):
    RO = []
    for x in csv.DictReader(open(path)):
        if not (x['status'] == 'ok' and x['probe'] == '0' and x['cut_len'] in ('502', '504')): continue
        off = -float(x['last_anchor_tx_ms']); j = int(x['rx_step'])
        opps = [(t + off, o) for t, o in json.loads(x['opps'])]
        obs = next((t for t, o in opps if o), None)
        if obs is not None: RO.append((j, opps, obs))
    return RO

def ro_exact(RO, T0, D):
    n = 0
    for j, opps, obs in RO:
        c = [t for t, o in opps if on(t, T0, D) == j]
        if c and abs(obs - c[0]) < 0.5: n += 1
    return n

if __name__ == '__main__':
    tr = [dict(session=int(r['session']), block=int(r['block']), label=r['label'], order=r['order'], gap=int(r['gap']),
               anchor=int(r['anchor']), k=None if r['k'] in ('', 'None') else int(r['k'])) for r in csv.DictReader(open(sys.argv[1]))]
    RO = load_ro(sys.argv[2])
    pts = [(34 + i * .5, 34 + j * .5) for i in range(29) for j in range(29)]
    ll = {p: loglik(tr, *p)[0] for p in pts}; mx = max(ll.values()); plat = [p for p in pts if ll[p] >= mx - 1e-9]
    rows = [dict(T0=p[0], D=p[1], v13_minus_v11_anchor_loss_ms=round(penalty(*p), 2), retain_one_exact=ro_exact(RO, *p)) for p in plat]
    hi = [r for r in rows if r['T0'] >= 40]; lo = [r for r in rows if r['T0'] <= 39.5]
    out = dict(note='EXPLORATORY, not pre-registered; D2 uses the original fitting data', grid='0.5 ms, 34-48 ms',
               plateau_points=len(rows), retain_one_trials=len(RO),
               plateau_T0_range=[min(r['T0'] for r in rows), max(r['T0'] for r in rows)], plateau_D_range=[min(r['D'] for r in rows), max(r['D'] for r in rows)],
               plateau_T0_plus_D_range=[min(r['T0'] + r['D'] for r in rows), max(r['T0'] + r['D'] for r in rows)],
               D1_penalty_values_ms=sorted({r['v13_minus_v11_anchor_loss_ms'] for r in rows}),
               D1_share_plateau_v13_faster=round(sum(r['v13_minus_v11_anchor_loss_ms'] < 0 for r in rows) / len(rows), 3),
               D2_best_retain_one_exact_T0_ge_40=max(r['retain_one_exact'] for r in hi) if hi else None,
               D2_best_retain_one_exact_T0_le_39_5=max(r['retain_one_exact'] for r in lo) if lo else None,
               points=rows)
    print(json.dumps(out, indent=1))
