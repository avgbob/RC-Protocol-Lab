#!/usr/bin/env python3
"""Survey every committed raw capture: (1) A0/A1 phase order and boundary gaps on real recordings,
(2) is there ANY pair of recordings from two receivers of the same instrument type that overlap in time?"""
import json, re, statistics as st, sys
from collections import Counter
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'hopdiag-ng/host/capture_ng'))
from frames import decode_line as _dl
from functools import lru_cache
@lru_cache(maxsize=None)
def _body(h):
    d = _dl('@raw 0 28 ' + h); return d['class'], d.get('payload')
def decode_line(line):                       # decoding depends only on the frame bytes: identical frames are decoded once
    w = line.split()
    try: t = int(w[1]); c, p = _body(w[3])
    except (ValueError, IndexError): return {'class': 'malformed'}
    return {'class': c, 'payload': p, 't_us': t}
out = {'phase_order': [], 'instruments': {}, 'dual_receiver_candidates': []}
files = sorted(set(ROOT.glob('**/*.lines')) | set(ROOT.glob('**/captures/*.txt')) | set(ROOT.glob('**/acquisitions/*.txt')) | set(f for f in ROOT.glob('**/transcript*.log')))
for f in files:
    if 'alignment-acceptance' in str(f): continue
    recs = []
    for l in f.read_text(errors='replace').splitlines():
        i = l.find('@raw ')
        if i < 0 or '460a777f42' not in l: continue       # on-air bytes of the bind address (from A048): decode only these
        d = decode_line(l[i:])
        if d['class'] in ('bind_a0', 'bind_a1', 'bind_ack_empty', 'confirmation_50', 'confirmation_51'):
            recs.append((d['t_us'], d['class'], d['payload']))
    c = Counter(r[1] for r in recs)
    if not c['bind_a1']: continue
    b = [r for r in recs if r[1] in ('bind_a0', 'bind_a1')]
    trans = Counter(); gaps = []
    for x, y in zip(b, b[1:]):
        trans[x[1][-2:] + '>' + y[1][-2:]] += 1
        if x[1] != y[1]: gaps.append([x[1][-2:] + '>' + y[1][-2:], y[0] - x[0]])
    out['phase_order'].append({'file': str(f.relative_to(ROOT)), 'classes': dict(c), 'transitions': dict(trans),
        'boundary_gaps_us': gaps[:12], 'distinct_payloads': {k: len({r[2] for r in recs if r[1] == k}) for k in c}})
inst = Counter()
for f in ROOT.glob('**/*.json'):
    if f.stat().st_size > 2_000_000 or 'alignment-acceptance' in str(f): continue
    try: d = json.loads(f.read_text())
    except Exception: continue
    if isinstance(d, dict) and 'instrument' in d and 'lines_sha256' in d:
        inst[(str(f.parent.relative_to(ROOT)), str(d['instrument']))] += 1
sess = {}
for (p, i), n in inst.items(): sess.setdefault(p, {})[i] = n
out['instruments'] = sess
out['dual_receiver_candidates'] = [p for p, v in sess.items() if len(v) > 1]
Path(__file__).resolve().parents[1].joinpath('results/evidence_survey.json').write_text(json.dumps(out, indent=1))
for r in out['phase_order']: print(r['file'], r['classes'], r['transitions'], r['boundary_gaps_us'][:4])
print('sessions', len(sess), 'with >1 instrument:', out['dual_receiver_candidates'])
