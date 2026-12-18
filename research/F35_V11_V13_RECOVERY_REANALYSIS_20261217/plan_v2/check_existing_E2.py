#!/usr/bin/env python3
"""Pre-run check: the Stage 2 model and analysis applied to the existing 17 Dec E2 frozen-gap trials (TABLE traversal
only, 08 00 92, gaps 24-95 ms). Input: research/F35_SGF22_FINAL_20261217/records/results_341/E2_interruptions.csv"""
import csv, sys, json
from f35b_model import *
from f35b_analysis import fit_models, profile_T0D
tr = []
for x in csv.DictReader(open(sys.argv[1])):
    if x['cond'] != '1' or x['cutlen'] != '0' or x['gapms'] == '0': continue
    tr.append(dict(session=x['session'], block=0, label='T', order='TABLE', gap=int(x['gapms']), anchor=int(x['anchor']),
                   k=round(int(x['first_reply_after_end_us']) / 3970)))
f = fit_models(tr)
print(json.dumps(dict(trials=len(tr), decision=f['decision'], logLR_M40_vs=f['logLR_M40_vs'],
                      first_second_otherAll_lateSubset={m: v[1:] for m, v in f['fits'].items()}, profile=profile_T0D(tr)), indent=1))
