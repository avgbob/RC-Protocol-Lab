#!/usr/bin/env python3
"""The 26 historical probes, re-stated for hdng-alignment/2 by the acceptance reviewer (not copied from the candidate's
regression suite). The originals call align() without the inputs v2 requires, so running them directly on the candidate
passes vacuously ('invalid'). Here every synthetic probe supplies true bounds and an exclusion window that contains the
truth, all marked validated, and each has a CONTROL showing that the same call can be accepted."""
import json, random, sys
from pathlib import Path
import reference as R
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'hopdiag-ng/host/capture_ng'))
import alignment as A, dual_alignment as D
ACC = ('valid', 'conditional'); OUT = []
b = lambda v: dict(value=v, validated=True, provenance='probe'); X = lambda c, h: dict(offset_us=c, half_width_us=h, validated=True, provenance='probe', basis='probe')
o = lambda t, f: dict(t_us=t, fingerprint=f)
def run(l, r, e=10, ex=None, **k): return A.align(l, r, timestamp_error_us=k.pop('te', b(e)), drift_bound_ppm=k.pop('db', b(200)), exclusion=ex)
def ok(q, t): return abs(q['offset_us']-t) <= q['offset_uncertainty_us']
def rec(n, held, **kw): OUT.append(dict(probe=n, result='PASS' if held else 'FAIL', observed=kw)); print('PASS' if held else 'FAIL', n, json.dumps(kw, default=str)[:180])
u = [o(i*10_000, f'id-{i}') for i in range(8)]; v = [o(i*10_000+500, f'id-{i}') for i in range(8)]; W = X(500, 4000)
q = run(u, v, ex=W); rec('CONTROL_accepts_a_true_alignment', q['status'] == 'valid' and ok(q, 500), status=q['status'])
q = A.align(u, v, drift_bound_ppm=b(200), exclusion=W); rec('Q1_default_timestamp_error_is_declared', q['status'] == 'invalid' and 'timestamp_error_us' in q['reason'], reason=q['reason'])
l = [o(i*10_000, f'id-{i}') for i in range(6)]; r = [o((6+i)*10_000+500, f'id-{i}') for i in range(6)]
a, c = run(l, r), run(l, r, ex=W); rec('Q2_unique_fingerprints_without_shared_transmission', a['status'] not in ACC and c['status'] not in ACC, no_exclusion=a['status'], window_4ms=c['status'])
q = run(l, r, ex=X(500, 70_000)); rec('Q2x_same_capture_wide_true_window (NEW)', not (q['status'] in ACC and not ok(q, 500)), status=q['status'], offset=q['offset_us'], truth=500)
l = [o(i*10_000, f'c{i%16}') for i in range(16)]; r = [o((16+i)*10_000+500, f'c{i%16}') for i in range(16)]; a, c = run(l, r), run(l, r, ex=W)
rec('Q2_counter_cycle_alias_disjoint_windows', a['status'] not in ACC and c['status'] not in ACC, no_exclusion=a['status'], window_4ms=c['status'])
for name, offs in (('Q3_competitor_split_across_fixed_bins', (9998, 9999, 10001, 10002)), ('Q3_same_competitor_inside_one_bin', (10050,)*4)):
    l = u[:4]+[o(100_000+j*50_000, f'r{j}') for j in range(4)]; r = v[:4]+[o(100_000+j*50_000+d, f'r{j}') for j, d in enumerate(offs)]; r.sort(key=lambda z: z['t_us'])
    q = run(l, r, ex=X(500, 12_000)); rec(name, q['status'] == 'ambiguous' and len(q['competing_candidates']) == 2, status=q['status'], clusters=[z['pair_count'] for z in q['competing_candidates']])
l = [o(i*1000, f'u{i}') for i in range(10)]+[o(200_000+j*30_000, f'r{j}') for j in range(9)]; r = sorted([o(i*1000+500, f'u{i}') for i in range(10)]+[o(200_000+j*30_000+15_900, f'r{j}') for j in range(9)], key=lambda z: z['t_us'])
q = run(l, r, ex=X(500, 17_000)); rec('Q4_competitor_one_below_anchor_count_is_ignored', q['status'] == 'ambiguous', status=q['status'], clusters=[z['pair_count'] for z in q['competing_candidates']])
q = run(u, [o(z['t_us']+(90 if i >= 4 else 0), z['fingerprint']) for i, z in enumerate(v)], ex=W); rec('Q5_monotone_step_is_reported', q['status'] not in ACC, status=q['status'], reason=q['reason'][:60])
w = 2**32; s1, s2 = D.Rolling(), D.Rolling()
for i in range(8):
    s1.add({'epoch': 1}, {'class': 'bind_a0', 't_us': (w-30_000+i*10_000) % w}); s2.add({'epoch': 1}, {'class': 'bind_a0', 't_us': (w-29_500+i*10_000) % w})
q = run([o(z['t_us'], f'id{i}') for i, z in enumerate(s1.recs)], [o(z['t_us'], f'id{i}') for i, z in enumerate(s2.recs)], ex=W); rec('Q5_counter_wrap_is_unwrapped_or_flagged_as_wrap', q['status'] == 'valid' and ok(q, 500), status=q['status'])
for name, act in (('Q6_interval_covers_truth_when_bound_holds', 10), ('Q6_bound_violation_is_detected', 30)):
    n = miss = viol = 0
    for k in range(2000):
        g = R.rng(name, k); t = g.randint(-50_000, 50_000); m = g.randint(3, 12)
        l = [o(i*15_000+g.randint(-act, act), f'i{i}') for i in range(m)]; r = [o(i*15_000+t+g.randint(-act, act), f'i{i}') for i in range(m)]; q = run(l, r, ex=X(t, 5000))
        if q['status'] in ACC:
            n += 1; miss += not ok(q, t); f = [y['t_us']-z['t_us'] for z, y in zip(l, r)]; viol += max(f)-min(f) > 40+2*200e-6*15_000*m
    rec(name, (miss == 0) if act == 10 else (viol == 0), accepted=n, of=2000, missing_truth=miss, contradicted_but_accepted=viol)
lv = (ROOT/'hopdiag-ng/host/capture_ng/experiment_live.py').read_text(); ui = (ROOT/'hopdiag-ng/app/ui.html').read_text()
z = A.freshness(run(u, v, ex=W), 10**9, 2_000_000); rec('Q7_retune_consumer_checks_validity_interval', "== 'valid'" in lv and 'newest_t1_us=newest' in lv and z['status'] == 'stale', via='freshness() before the status check', stale=z['status'])
rec('Q8_gui_reads_drift_from_result', 'al.drift' in ui and 'drift: unavailable' not in ui); rec('Q8_gui_shows_validity_interval', 'data-align-validity' in ui)
q = run(u[:1], v[:1]); rec('Q8_drift_has_explicit_status', 'status' in q['drift'] and 'reason' in q['drift'], drift=q['drift'])
for n, val in (('nan_error', float('nan')), ('string_error', '10'), ('bool_error', True)): q = run(u, v, te=b(val), ex=W); rec('Q9_config_'+n, q['status'] == 'invalid', status=q['status'])
for n, val in (('nan_tolerance', float('nan')), ('inf_tolerance', float('inf')), ('huge_tolerance', 1e12)): q = run(u, v, ex=X(500, val)); rec(f'Q9_config_{n} (now the exclusion half width)', q['status'] == 'invalid', status=q['status'])
q = A.freshness(run(u, v, ex=W), 70_000, -1); rec('Q9_config_negative_max_valid (now freshness max age)', q['status'] == 'invalid', status=q['status'])
for n, l in (('boolean_timestamps', [o(False, 'id-0'), o(True, 'id-1')]+u[2:]), ('megabyte_fingerprints', [o(i, 'x'*10**6) for i in range(3)]), ('missing_field', [{'t_us': 5}]), ('wrong_type', 'notalist')): q = run(l, v, ex=W); rec('Q9_'+n, q['status'] == 'invalid', status=q['status'])
n = wrong = 0
for k in range(3000):
    g = R.rng('Q10', k); t = g.randint(-200_000, 200_000); m = g.randint(20, 80); cyc = g.choice([4, 8, 16, 32]); tx = [(i*15_910, f'p{i%cyc}' if g.random() < .7 else f'u{i}') for i in range(m)]; s = g.randint(0, m//2)
    l = [o(a+g.randint(-10, 10), f) for a, f in tx if g.random() > .3]; r = [o(a+t+g.randint(-10, 10), f) for i, (a, f) in enumerate(tx) if i >= s and g.random() > .3]; q = run(l, r, ex=X(t+g.randint(-2000, 2000), 7000))
    if q['status'] in ACC: n += 1; wrong += not ok(q, t)
rec('Q10_property_valid_implies_correct_mixed_streams', wrong == 0 and n > 1000, accepted=n, wrong=wrong)
h = [z for z in OUT if 'NEW' not in z['probe'] and 'CONTROL' not in z['probe']]
print(len(h), 'historical probes ported:', sum(z['result'] == 'PASS' for z in h), 'PASS', sum(z['result'] == 'FAIL' for z in h), 'FAIL')
(HERE.parent/'results/historical_probes_ported_to_candidate.json').write_text(json.dumps(OUT, indent=1, default=str))
