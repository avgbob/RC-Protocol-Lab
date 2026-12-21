#!/usr/bin/env python3
"""Real single-receiver recordings: cross-session pairs (share NO transmission by construction) through the candidate,
and the loss structure near the A0->A1 boundary (planning input for the calibration session)."""
import itertools, json, sys
from collections import Counter
from pathlib import Path
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT/'hopdiag-ng/host/capture_ng'))
from frames import decode_line
import dual_alignment as D
B = ROOT/'hopdiag-ng/tests/fixtures/c1_hw_20261219'
F = dict(S03='S03-20261220-021920/captures/A056.lines', P051='P051-20261220-053251/transcript.log', P51R1='P51-R1-20261220-100101/captures/A047.lines', P51R2='P51-R2-20261220-105630/captures/A048.lines')
rec = {}; out = dict(recordings={}, cross_session_pairs={})
for k, f in F.items():
    q = []
    for l in (B/f).read_text(errors='replace').splitlines():
        i = l.find('@raw ')
        if i >= 0 and '460a777f42' in l:
            d = decode_line(l[i:])
            if d['class'] in ('bind_a0', 'bind_a1'): q.append(d)
    j = next(i for i, d in enumerate(q) if d['class'] == 'bind_a1'); s = j
    while s and q[s]['t_us'] > q[s-1]['t_us'] and q[s]['t_us']-q[s-1]['t_us'] < 5_000_000: s -= 1
    q = q[s:]; g = [round((b['t_us']-a['t_us'])/15915) for a, b in zip(q, q[1:])]; n = sum(g)
    j = next(i for i, d in enumerate(q) if d['class'] == 'bind_a1'); rec[k] = q
    out['recordings'][k] = dict(file=f, frames=len(q), slots=n+1, loss=round(1-len(q)/(n+1), 3), gap_slots=dict(sorted(Counter(g).items())), boundary_gap_slots=g[j-1] if j else None, boundary_gap_us=q[j]['t_us']-q[j-1]['t_us'] if j else None, a0_payloads=sorted({d['payload'] for d in q if d['class'] == 'bind_a0'}), a1_payloads=sorted({d['payload'] for d in q if d['class'] == 'bind_a1'}))
    print(k, out['recordings'][k])
for a, b in itertools.combinations(F, 2):
    r = D.compute(rec[a], rec[b]); out['cross_session_pairs'][a+'|'+b] = {k: r[k] for k in ('status', 'reason', 'offset_us', 'anchor_count')} | {'alias': r['alias_exclusion']['status'], 'shared_fingerprints': r['packet_identity'].get('shared_fingerprints')}
    print(a, b, out['cross_session_pairs'][a+'|'+b])
# same real recording, but each side keeps a different real half of the slots around the boundary? -> covered synthetically (C1)
(HERE.parent/'results/real_data.json').write_text(json.dumps(out, indent=1))
