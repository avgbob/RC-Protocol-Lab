#!/usr/bin/env python3
"""Quantify the extrapolation sensitivity of the historical 10-anchor fit."""
import json, math
from pathlib import Path
from statistics import mean
from sys import path
root=Path(__file__).resolve().parents[2]
path.insert(0,str(root/'hopdiag-ng/host/capture_ng'))
from frames import decode_line
p=root/'hopdiag-ng/tests/fixtures/c1_hw_20261219/P51-R2-20261220-105630/captures/A048.lines'
t=[decode_line(line)['t_us'] for line in p.read_text().splitlines() if line.startswith('@raw') and decode_line(line)['class']=='bind_a0'][:10]
xbar=mean(t); scale=math.sqrt(sum((x-xbar)**2 for x in t))
print(json.dumps({'anchors':len(t),'observation_span_us':t[-1]-t[0],'sqrt_centered_sum_sq_us':scale,'timestamp_sigma_assumptions_us':[2,5],'drift_sigma_ppm':[2/scale*1e6,5/scale*1e6],'extrapolated_30s_sigma_us':[2/scale*30e6,5/scale*30e6],'note':'Illustrative sensitivity, not measured clock uncertainty or confidence'},indent=2))
