#!/usr/bin/env python3
"""How the candidate's own GUI renderer (alignView in ui.html) presents each outcome. Runs the real JS in Node."""
import json, re, subprocess, sys
from pathlib import Path
import reference as R
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT/'hopdiag-ng/host/capture_ng'))
import alignment as A, dual_alignment as D
ui = (ROOT/'hopdiag-ng/app/ui.html').read_text(); a = ui.index('const AL_TEXT='); z = ui.index('async function experimentView'); js = ui[a:z]
P = 15919
def bind(c, n=2000, k=9, keep=lambda i: True): return [dict(t_us=round(c.read(i*P)), **{'class': 'bind_a0' if i < n else 'bind_a1'}, address='c7953cbba5', payload='a0' if i < n else 'a1') for i in range(n+k) if keep(i)]
c1, c2 = R.Clock(0), R.Clock(50_000, 47)
long = D.compute(bind(c1), bind(c2)); alt = D.compute(bind(c1, 60, 9, lambda i: i % 2 == 0), bind(c2, 60, 9, lambda i: i % 2))
b = dict(value=10, validated=True, provenance='x'); u = [dict(t_us=i*10_000, fingerprint=f'u{i}') for i in range(6)]
s = A._clusters; A._clusters = lambda *q: 1/0
internal = A.align(u, u, timestamp_error_us=b, drift_bound_ppm=b, exclusion=dict(offset_us=0, half_width_us=3000, validated=True, provenance='x', basis='x')); A._clusters = s
badin = A.align('x', u, timestamp_error_us=b, drift_bound_ppm=b)
step = A.align(u, [{**q, 't_us': q['t_us']+(45 if i > 2 else 0)} for i, q in enumerate(u)], timestamp_error_us=b, drift_bound_ppm=b, exclusion=dict(offset_us=0, half_width_us=3000, validated=True, provenance='x', basis='x'))
none = D.compute([], []); amb = D.compute(bind(c1)[:200], bind(c2)[:200])
cases = dict(long_conditional=long, periodic_loss_false=alt, internal_failure=internal, invalid_input=badin, contradiction=step, insufficient=none, ambiguous=amb)
code = "const esc=s=>String(s??''),raw=()=>'';" + js + ";const c=JSON.parse(require('fs').readFileSync(0));const o={};for(const k in c)o[k]=alignView(c[k]);console.log(JSON.stringify(o))"
h = json.loads(subprocess.run(['node', '-e', code], input=json.dumps(cases), capture_output=True, text=True, check=True).stdout)
out = {}
for k, v in h.items():
    t = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', v)); badge = re.search(r'class="badge ([\w-]+)">([^<]+)', v)
    out[k] = dict(status=cases[k]['status'], badge=badge.groups(), reason=cases[k]['reason'][:110], says_identity_established='established for' in t, mapped='data-align-timelines="mapped"' in v)
    print(k, out[k])
first, last = long['receivers_observed'][1]['first_t_us'], long['receivers_observed'][1]['last_t_us']
true_first = R.true_offset(c1, c2, 0); drawn = first-long['offset_us']
out['timeline_bar'] = dict(observed_bar_uses='single latest-segment offset over the whole receiver-2 span', start_drawn_at_us=drawn, true_start_us=first-true_first, drawing_error_us=round(drawn-(first-true_first), 1), stated_uncertainty_us=round(long['offset_uncertainty_us'], 1), note='32 s span, 47 ppm (within the declared 200 ppm)')
print(out['timeline_bar']); (HERE.parent/'results/gui_consumer.json').write_text(json.dumps(out, indent=1))
