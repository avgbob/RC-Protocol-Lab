#!/usr/bin/env python3
"""Preregistered Stage 2 report: f35b_report.py trials_stage2.csv  (all endpoints, balance, censoring, decisions)."""
import csv, sys, json, random
from f35b_analysis import *
def main(path):
    tr = []
    for r in csv.DictReader(open(path)):
        tr.append(dict(session=int(r['session']), block=int(r['block']), label=r['label'], order=r['order'], gap=int(r['gap']),
                       anchor=int(r['anchor']), k=None if r['k'] in ('', 'None') else int(r['k'])))
    out = {}
    f = fit_models(tr); out['P1_clock_all'] = dict(decision=f['decision'], logLR_M40_vs=f['logLR_M40_vs'], counts_first_second_other_late={m: v[1:] for m, v in f['fits'].items()})
    pr = profile_T0D(tr); pr.pop('region'); out['P1_T0_D_profile'] = pr
    fa = fit_models([t for t in tr if t['order'] == 'ASC']); out['P2_model_under_V13_traversal'] = dict(decision=fa['decision'], logLR_M40_vs=fa['logLR_M40_vs'], counts_first_second_other_late={m: v[1:] for m, v in fa['fits'].items()})
    ft = fit_models([t for t in tr if t['order'] == 'TABLE']); out['P2b_model_under_V11_traversal'] = dict(decision=ft['decision'], logLR_M40_vs=ft['logLR_M40_vs'])
    out['P2c_transfer_exact_share'] = transfer(tr)
    out['P3_A_minus_T_block'] = order_contrast(tr, 'A-T', key='block')
    out['P3s_A_minus_T_anchor_standardised'] = order_contrast(tr, 'A-T', key='cell')
    out['P3u_A_minus_T_block_uncapped_sensitivity'] = order_contrast(tr, 'A-T', key='block', cap=False)
    out['NC_N_minus_A_block'] = order_contrast(tr, 'N-A', key='block')
    out['NC_model_N_only'] = fit_models([t for t in tr if t['label'] == 'N'])['decision']
    out['anchor_balance'] = {f'{l}-{a}': n for (l, a), n in sorted(anchor_balance(tr).items())}
    out['censored'] = {l: sum(1 for t in tr if t['label'] == l and t['k'] is None) for l in 'TAN'}
    # validity gate: a significant negative control voids the order contrast
    if out['NC_N_minus_A_block']['decision'] == 'DIFFERENT' or out['NC_model_N_only'] != fa['decision']:
        out['P3_A_minus_T_block']['decision'] = 'INCONCLUSIVE_NEGATIVE_CONTROL_FAILED'
    print(json.dumps(out, indent=1, default=str))
if __name__ == '__main__': main(sys.argv[1])
