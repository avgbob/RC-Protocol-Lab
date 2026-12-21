#!/usr/bin/env python3
"""Independent adversarial suite for hdng-alignment/2 (candidate b5339e6).  python3 adversarial.py [--quick]

Every case states: kind = PHYSICAL (plausible at the bench), DEFENSIVE (software robustness) or LIMIT (no algorithm could detect it; needs calibration), the guarantee, the
result (HELD / BROKEN) and the numbers. Seeds are fixed. No candidate threshold was changed or tuned.
'Accepted' = status valid or conditional. A broken guarantee is data for FINDINGS.md, not a test-harness error:
exit status is 0 when the suite ran to completion."""
import argparse, copy, hashlib, json, math, sys, time
from collections import Counter
from pathlib import Path
import reference as R
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'hopdiag-ng/host/capture_ng'))
import alignment as A, bind_alignment as B, dual_alignment as D          # candidate under test
ap = argparse.ArgumentParser(); ap.add_argument('--quick', action='store_true'); Q = ap.parse_args().quick
FIX = HERE.parent / 'fixtures'; OUT = []; ACC = ('valid', 'conditional')
P = 15919

def b(v, ok=True): return {'value': v, 'validated': ok, 'provenance': 'synthetic ground truth'}
def x(c, h, ok=True): return {'offset_us': c, 'half_width_us': h, 'validated': ok, 'provenance': 'synthetic', 'basis': 'synthetic ground truth'}
def run(l, r, e=10, d=200, ex=None, ok=True): return A.align(l, r, timestamp_error_us=b(e, ok), drift_bound_ppm=b(d, ok), exclusion=ex)
def o(t, f): return {'t_us': t, 'fingerprint': f}
def rec(cid, kind, guarantee, held, **kw):
    OUT.append(dict(case=cid, kind=kind, guarantee=guarantee, result='HELD' if held else 'BROKEN', observed=kw))
    print(f"{'HELD  ' if held else 'BROKEN'} {kind:<9} {cid:<46} {json.dumps(kw, default=str)[:260]}", flush=True)
def fixture(name, **kw):
    FIX.mkdir(exist_ok=True); (FIX / f'{name}.json').write_text(json.dumps(kw, indent=1))
def brief(r): return {k: r.get(k) for k in ('status', 'reason', 'offset_us', 'offset_uncertainty_us', 'anchor_count')}

# ---- A. transmission identity ------------------------------------------------------------------------------------
def a_identity():
    # A1: the historical 60 ms capture, with an exclusion window that genuinely contains the true offset
    T = 10_000; l = [o(i*T, f'id-{i}') for i in range(6)]; r = [o((6+i)*T+500, f'id-{i}') for i in range(6)]
    for hw in (7_000, 20_000, 59_000, 70_000, 200_000):
        ex = x(500, hw); q = run(l, r, ex=ex)
        good = not (q['status'] in ACC and abs(q['offset_us']-500) > q['offset_uncertainty_us'])
        rec(f'A1_historical_60ms_window_{hw}', 'PHYSICAL', 'no accepted result misses the truth when e, r and the exclusion window are all true', good, truth=500, **brief(q))
        if not good: fixture(f'A1_historical_60ms_window_{hw}', left=l, right=r, timestamp_error_us=b(10), drift_bound_ppm=b(200), exclusion=ex, truth_offset_us=500, result=q)
    # A2: every payload is sent twice, first on channel A then on channel B; each receiver listens on one channel
    for gap in (300, 1_000, 3_970):
        rg = R.rng('A2', gap); c1, c2 = R.Clock(0), R.Clock(5_000, 12)
        s1 = [(i*P, f'c{i}') for i in range(40)]; s2 = [(t+gap, p) for t, p in s1]
        l, _ = R.observe(s1, c1, rg, err=10, loss=.2); r, _ = R.observe(s2, c2, rg, err=10, loss=.2)
        t = R.true_offset(c1, c2, l[-1]['t_us']); ex = x(5_000, P/2-40); q = run(l, r, ex=ex)
        good = not (q['status'] in ACC and abs(q['offset_us']-t) > q['offset_uncertainty_us'] + 2)
        rec(f'A2_same_payload_on_two_channels_{gap}us', 'PHYSICAL', 'copies of one payload on two channels are not accepted as one transmission', good, truth=round(t,1), **brief(q))
        if not good: fixture(f'A2_two_channels_{gap}us', left=l, right=r, timestamp_error_us=b(10), drift_bound_ppm=b(200), exclusion=ex, truth_offset_us=t, result=q)
    # A3: random schedules with repeats and loss; brute-force identity oracle
    n = 60 if Q else 400; c = Counter(); worst = 0; ex_f = None
    for k in range(n):
        rg = R.rng('A3', k); c1, c2 = R.Clock(0), R.Clock(rg.randint(-3000, 3000)); rep = rg.choice([2, 3, 4, 6]); per = 5_000
        tx = [(i*per, f'p{i % (rep)}-{i // (rep*2)}') for i in range(24)]
        l, li = R.observe(tx, c1, rg, err=10, loss=rg.choice([.3, .5, .7])); r, ri = R.observe(tx, c2, rg, err=10, loss=rg.choice([.3, .5, .7]))
        if not l or not r: continue
        hw = rg.choice([4_000, 12_000, 25_000]); q = run(l, r, ex=x(0, hw))
        orc = R.schedule_consistent_offsets(tx, l, r, (-hw-20, hw+20), 21)
        amb = len(orc) > 1; acc = q['status'] in ACC; wrong = acc and abs(q['offset_us']-c2.o) > q['offset_uncertainty_us']
        c[('oracle_ambiguous' if amb else 'oracle_unique', 'WRONG' if wrong else 'accepted' if acc else 'refused')] += 1
        if wrong and abs(q['offset_us']-c2.o) > worst: worst = abs(q['offset_us']-c2.o); ex_f = dict(left=l, right=r, truth_offset_us=c2.o, exclusion=x(0, hw), schedule=tx, oracle_intervals=orc, result=q)
    w = sum(v for kk, v in c.items() if kk[1] == 'WRONG')
    rec('A3_random_repeat_schedules_vs_oracle', 'PHYSICAL', 'no accepted result is wrong under random loss of a repeating schedule', w == 0, counts={'/'.join(kk): v for kk, v in c.items()}, worst_error_us=round(worst))
    if ex_f: fixture('A3_worst_repeat_schedule', timestamp_error_us=b(10), drift_bound_ppm=b(200), **ex_f)
    # A4 disjoint / same contents, tight window
    l = [o(i*T, f'c{i%16}') for i in range(16)]; r = [o((16+i)*T+500, f'c{i%16}') for i in range(16)]
    q = run(l, r, ex=x(500, 4_000)); rec('A4_nonoverlapping_tight_window', 'PHYSICAL', 'captures sharing no instant are refused', q['status'] not in ACC, **brief(q))
    q = run(l, r); rec('A5_nonoverlapping_no_exclusion', 'PHYSICAL', 'captures sharing no instant are refused', q['status'] not in ACC, **brief(q))

# ---- B. offset, drift, uncertainty -------------------------------------------------------------------------------
def b_offset():
    n = 40 if Q else 250; rows = []
    for ppm in (0, 12, 47, 100, 199):
        for err in (5, 50, 100):
            pts = miss = tr = refm = topm = topn = wide = 0; worst = 0; cov = 0; keep = None; topworst = 0
            for k in range(n):
                rg = R.rng('B1', ppm, err, k); c1 = R.Clock(rg.randint(0, 10**6)); c2 = R.Clock(rg.randint(-10**6, 10**6), ppm*rg.choice([-1, 1]))
                tx = [(i*P, f'u{i}') for i in range(200)]
                l, _ = R.observe(tx, c1, rg, err=err, loss=.29); r, _ = R.observe(tx, c2, rg, err=err, loss=.29)
                q = run(l, r, e=100, d=200, ex=x(R.true_offset(c1, c2, l[0]['t_us']), P/2-400))
                if q['status'] not in ACC: continue
                tr += 1
                for s in q['segments']:
                    if s['status'] != 'anchored': continue
                    if abs(R.true_offset(c1, c2, s['ref_t1_us']) - s['offset_us']) > s['offset_uncertainty_us'] + 1: refm += 1
                    a, z = s['validity_interval_us']
                    for j in range(21):
                        t = a + (z-a)*j/20; g = A.offset_at(q, t); pts += 1
                        d = abs(R.true_offset(c1, c2, t) - g['offset_us']) - g['uncertainty_us']
                        wide += d - 200e-6*abs(t-s['ref_t1_us']) > 1      # what-if: consumer widens by r*|t-ref|
                        if d > 1:
                            miss += 1
                            if d > worst: worst = d; keep = dict(left=l, right=r, t1_us=t, truth_offset_us=R.true_offset(c1, c2, t), returned=g, exclusion=x(R.true_offset(c1, c2, l[0]['t_us']), P/2-400), declared={'e': 100, 'ppm': 200}, actual={'err': err, 'ppm': ppm})
                a, z = q['validity_interval_us']; topn += 1
                d = max(abs(R.true_offset(c1, c2, t) - q['offset_us']) - q['offset_uncertainty_us'] for t in (a, z)); topworst = max(topworst, d); topm += d > 1
            rows.append(dict(actual_ppm=ppm, actual_error_us=err, trials=n, accepted=tr, misses_at_segment_reference=refm, offset_at_queries=pts, offset_at_misses=miss, offset_at_misses_if_widened_by_r_dt=wide, worst_offset_at_excess_us=round(worst, 1), toplevel_misses_over_validity_interval=topm, toplevel_worst_excess_us=round(topworst, 1)))
            print('   ', rows[-1])
            if keep and ppm == 199 and err == 100: fixture('B1_offset_at_miss', **keep)
    rec('B1_segment_interval_at_reference', 'PHYSICAL', 'the stated interval contains the true offset AT the segment midpoint', sum(q['misses_at_segment_reference'] for q in rows) == 0, misses=sum(q['misses_at_segment_reference'] for q in rows), accepted=sum(q['accepted'] for q in rows))
    m = sum(q['offset_at_misses'] for q in rows); n_ = sum(q['offset_at_queries'] for q in rows)
    rec('B2_offset_at_inside_validity', 'PHYSICAL', 'offset_at(t) contains the true offset at every t it accepts, when every declared bound holds', m == 0, misses=m, misses_if_widened_by_r_dt=sum(q['offset_at_misses_if_widened_by_r_dt'] for q in rows), queries=n_, worst_excess_us=max(q['worst_offset_at_excess_us'] for q in rows))
    m = sum(q['toplevel_misses_over_validity_interval'] for q in rows)
    rec('B3_toplevel_offset_over_toplevel_validity', 'PHYSICAL', 'top-level offset_us +- offset_uncertainty_us holds over top-level validity_interval_us', m == 0, results_that_miss=m, accepted=sum(q['accepted'] for q in rows), worst_excess_us=max(q['toplevel_worst_excess_us'] for q in rows))
    # B4 brute-force solver on small cases
    n = 25 if Q else 120; bad = 0; c = Counter(); w = 0
    for k in range(n):
        rg = R.rng('B4', k); e, d = rg.choice([(3, 200), (10, 500), (10, 2000)]); c1, c2 = R.Clock(0), R.Clock(rg.randint(-200, 200), rg.uniform(-d, d)*.98)
        tx = [(i*1500, f'u{i}') for i in range(rg.randint(3, 6))]; l, li = R.observe(tx, c1, rg, err=e); r, ri = R.observe(tx, c2, rg, err=e)
        q = run(l, r, e=e, d=d, ex=x(c2.o, 600)); m1 = dict(zip(li, l)); m2 = dict(zip(ri, r)); pr = [(m1[i]['t_us'], m2[i]['t_us']) for i in m1 if i in m2]
        c[q['status']] += 1
        if q['status'] not in ACC: continue
        for s in q['segments']:
            if s['status'] != 'anchored': continue
            a, z = s['validity_interval_us']; sub = [p for p in pr if a <= p[0] <= z]; f = R.feasible_offsets_at(sub, s['ref_t1_us'], e, d, step_us=.5, rate_steps=41); lo, hi = s['offset_interval_us']
            over = max(lo-f[0], f[1]-hi); w = max(w, over); bad += over > .5 + d*1e-6*e*2
    rec('B4_interval_contains_bruteforce_feasible_set', 'PHYSICAL', 'at the reference time the stated interval contains every clock relation the solver finds feasible', bad == 0, status=dict(c), violations=bad, worst_excess_us=round(w, 2))
    # B5 extreme but allowed bounds: r*e term omitted from the proof
    e, d = 100_000, 10_000; r_ = d*1e-6; c1 = R.Clock(0); c2 = R.Clock(0, d); tx = [(5_000_000+i*3_000_000, f'u{i}') for i in range(4)]
    # last frame: receiver 1 stamps it e early (towards the segment reference), receiver 2 e late; both within the bound
    l = [o(round(c1.read(t)-(e if i == 3 else 0)), p) for i, (t, p) in enumerate(tx)]; r = [o(math.floor(c2.read(t)+(e if i == 3 else 0)), p) for i, (t, p) in enumerate(tx)]
    q = run(l, r, e=e, d=d, ex=x(80_000, 1_000_000)); g = 0
    for s in q['segments']:
        if s['offset_interval_us']: g = max(g, abs(R.true_offset(c1, c2, s['ref_t1_us'])-s['offset_us'])-s['offset_uncertainty_us'])
    rec('B5_proof_term_r_times_e', 'DEFENSIVE', 'the containment proof holds at the declared limits (e=100 ms, r=1%)', g <= 1, status=q['status'], worst_excess_us=round(g, 1), omitted_term_us=r_*e, omitted_term_at_experiment_bounds_us=200e-6*100)
    # B6 sign, order, partial overlap
    ok = True; det = []
    for off in (-3_000_000_000, -1, 0, 1, 3_000_000_000):
        rg = R.rng('B6', off); c1, c2 = R.Clock(5*10**9), R.Clock(5*10**9+off, 20); tx = [(i*P, f'u{i}') for i in range(120)]
        l, _ = R.observe(tx, c1, rg, err=20, keep=lambda n: n < 80); r, _ = R.observe(tx, c2, rg, err=20, keep=lambda n: n >= 40)
        q = run(l, r, e=20, ex=x(off, 5000)); s = [abs(R.true_offset(c1, c2, z['ref_t1_us'])-z['offset_us']) <= z['offset_uncertainty_us']+1 for z in q['segments'] if z['status'] == 'anchored']
        det.append([off, q['status'], all(s)]); ok &= q['status'] in ACC and all(s) and bool(s)
    rec('B6_signs_and_partial_overlap', 'PHYSICAL', 'positive, zero and negative offsets with 50% overlap are recovered', ok, detail=det)
    # B7 competitor inside the window with a large clock offset (span mixes the two clock domains)
    res = {}
    for off in (0, 3_600_000_000):
        l = [o(10**10+i*P, f'u{i}') for i in range(20)]; r = [o(10**10+off+i*P+(0 if i % 5 else 3000), f'u{i}') for i in range(20)]
        q = run(l, r, e=20, ex=x(off, 5000)); res[off] = [q['status'], q['reason'][:80]]
    rec('B7_competitor_status_independent_of_clock_epoch', 'PHYSICAL', 'the same evidence gives the same status whatever the constant clock offset', res[0][0] == res[3_600_000_000][0], detail=res)

# ---- C. bind phase order -----------------------------------------------------------------------------------------
def bind_tx(n0, n1, t0=0, A0='a0'*8, A1='a1'*8): return [(t0+i*P, ('bind_a0', A0) if i < n0 else ('bind_a1', A1)) for i in range(n0+n1)]
def bobs(tx, c, rg, **k):
    q, ids = R.observe([(t, p) for t, p in tx], c, rg, **k)
    return [{'t_us': z['t_us'], 'class': z['fingerprint'][0], 'address': 'c7953cbba5', 'payload': z['fingerprint'][1]} for z in q], ids
def judge(l, r, c1, c2):
    q = D.compute(l, r)
    if q['status'] not in ACC: return q, False, None
    s = [z for z in q['segments'] if z['status'] == 'anchored'][-1]; e = s['offset_us']-R.true_offset(c1, c2, s['ref_t1_us'])
    return q, abs(e) > s['offset_uncertainty_us']+1, e
def c_bind():
    # C1 periodic loss: receivers hear alternate slots
    for m in (2, 3):
        rg = R.rng('C1', m); c1, c2 = R.Clock(0), R.Clock(40_000, 10); tx = bind_tx(60, 9 if m == 2 else 12)
        l, _ = bobs(tx, c1, rg, err=5, keep=lambda n: n % m == 0); r, _ = bobs(tx, c2, rg, err=5, keep=lambda n: n % m == 1)
        q, wrong, e = judge(l, r, c1, c2)
        rec(f'C1_periodic_loss_every_{m}_slots', 'PHYSICAL', 'receivers that share NO transmission are never accepted', not (q['status'] in ACC), period_used_us=q['alias_exclusion']['receivers'][0]['period_us'], error_us=e and round(e), **brief(q))
        if q['status'] in ACC: fixture(f'C1_alternate_slots_{m}', receiver_1=l, receiver_2=r, truth_offset_us=c2.o, shared_transmissions=0, result=q)
    # C2 random independent loss, Monte Carlo
    n = 1500 if Q else 12000; rows = []
    for loss in (.29, .5, .7, .8):
        for n0 in (8, 20, 100):
            c = Counter(); ex = None
            for k in range(n if n0 < 100 else n//10):
                rg = R.rng('C2', loss, n0, k); c1, c2 = R.Clock(0), R.Clock(rg.randint(-10**6, 10**6), rg.uniform(-50, 50)); tx = bind_tx(n0, 9)
                l, _ = bobs(tx, c1, rg, err=40, loss=loss); r, _ = bobs(tx, c2, rg, err=40, loss=loss)
                q, wrong, e = judge(l, r, c1, c2); c['WRONG' if wrong else q['status']] += 1
                if wrong and ex is None: ex = 1; fixture(f'C2_random_loss_{loss}_{n0}', receiver_1=l, receiver_2=r, truth_offset_us=c2.o, error_us=e, result=q)
            rows.append(dict(loss=loss, a0_frames=n0, **c)); print('   ', rows[-1])
    w = sum(q.get('WRONG', 0) for q in rows); rec('C2_random_independent_loss', 'PHYSICAL', 'no accepted bind alignment is wrong under independent random loss', w == 0, wrong=w, rows=rows)
    # C3 the same transmitter bound twice; each receiver hears a different session
    rg = R.rng('C3'); c1, c2 = R.Clock(0), R.Clock(7_000); s1, s2 = bind_tx(60, 9), bind_tx(60, 9, t0=8_000_000)
    l, _ = bobs(s1, c1, rg, err=5); r, _ = bobs(s2, c2, rg, err=5); q, wrong, e = judge(l, r, c1, c2)
    rec('C3_two_bind_sessions', 'PHYSICAL', 'captures of two different bind sessions are never accepted', q['status'] not in ACC, error_us=e and round(e), conditions=[z['input'] for z in q['conditions']], **brief(q))
    if q['status'] in ACC: fixture('C3_two_bind_sessions', receiver_1=l, receiver_2=r, truth_offset_us=c2.o, shared_transmissions=0, result=q)
    # C4 last A0 decoded as A1 on one receiver
    l, _ = bobs(s1, c1, rg, err=5); r, _ = bobs(s1, c2, rg, err=5); r[59] = {**r[59], 'class': 'bind_a1', 'payload': 'a1'*8}; q, wrong, e = judge(l, r, c1, c2)
    rec('C4_boundary_frame_misclassified', 'DEFENSIVE', 'one misclassified boundary frame does not give a confident wrong slot', q['status'] not in ACC, error_us=e and round(e), **brief(q))
    # C5 clean boundary control
    ok = 0
    for k in range(200):
        rg = R.rng('C5', k); c1, c2 = R.Clock(0), R.Clock(rg.randint(-10**7, 10**7), rg.uniform(-50, 50)); l, _ = bobs(bind_tx(200, 9), c1, rg, err=40, loss=0); r, _ = bobs(bind_tx(200, 9), c2, rg, err=40, loss=0); q, wrong, e = judge(l, r, c1, c2); ok += q['status'] == 'conditional' and not wrong
    rec('C5_clean_boundary_control', 'PHYSICAL', 'positive control: lossless captures resolve to the true slot', ok == 200, correct=ok, of=200)
    # C6 clock step of whole slots after which grids still fit; and a mid-capture step
    rg = R.rng('C6'); l, _ = bobs(bind_tx(200, 9), R.Clock(0), rg, err=5); r, _ = bobs(bind_tx(200, 9), R.Clock(9_000), rg, err=5)
    det = {}
    for st in (150, 450, 5_000, P-1, P, 2*P):
        rr = [{**z, 't_us': z['t_us']+(st if i >= 100 else 0)} for i, z in enumerate(r)]; q = D.compute(l, rr); det[st] = [q['status'], q['reason'][:70]]
    rec('C6_clock_step_mid_capture', 'PHYSICAL', 'a receiver clock step larger than 4e is not accepted', all(det[s][0] not in ACC for s in (450, 5_000)), detail={s: det[s] for s in (150, 450, 5_000)}, note='150 us is inside 4e and is undetectable by construction')
    rec('C7_whole_slot_clock_step', 'DEFENSIVE', 'a clock step of a whole number of slots is not accepted', all(det[s][0] not in ACC for s in (P-1, P, 2*P)), detail={s: det[s] for s in (P-1, P, 2*P)})
    # C8 constant differential latency beyond the declared bound: observable or not?
    rr = [{**z, 't_us': z['t_us']+300} for z in r]; q, wrong, e = judge(l, rr, R.Clock(0), R.Clock(9_000))
    rec('C8_constant_receiver_latency', 'LIMIT', 'a constant 300 us stamp latency in one receiver (declared bound 100 us) is detected', q['status'] not in ACC, error_us=e and round(e), **brief(q))

# ---- D. robustness -----------------------------------------------------------------------------------------------
def d_robust():
    l = [o(i*10_000, f'u{i}') for i in range(8)]; r = [o(i*10_000+500, f'u{i}') for i in range(8)]; ex = x(500, 3000); bad = []; exc = []
    vals = [None, True, False, 'a', '', [], {}, float('nan'), float('inf'), -float('inf'), -1, 0, 1e300, 10**400, 1+2j, b'x', object()]
    n = 0
    for v in vals:
        for name in ('e', 'd', 'c', 'h'):
            kw = dict(timestamp_error_us=b(10), drift_bound_ppm=b(200), exclusion=dict(ex))
            if name == 'e': kw['timestamp_error_us']['value'] = v
            elif name == 'd': kw['drift_bound_ppm']['value'] = v
            elif name == 'c': kw['exclusion']['offset_us'] = v
            else: kw['exclusion']['half_width_us'] = v
            n += 1
            try:
                q = A.align(copy.deepcopy(l), copy.deepcopy(r), **kw)
                if q['status'] in ACC and not (name == 'c' and v in (0, -1)): bad.append([name, repr(v), q['status']])
            except Exception as z: exc.append([name, repr(v), repr(z)[:60]])
        for key in ('t_us', 'fingerprint'):
            m = copy.deepcopy(l); m[3][key] = v; n += 1
            try:
                q = A.align(m, copy.deepcopy(r), timestamp_error_us=b(10), drift_bound_ppm=b(200), exclusion=dict(ex))
                if q['status'] in ACC and not (key == 'fingerprint' and v == 'a'): bad.append([key, repr(v), q['status']])
            except Exception as z: exc.append([key, repr(v), repr(z)[:60]])
    rec('D1_malformed_values', 'DEFENSIVE', 'malformed values are never accepted and never raise', not bad and not exc, tried=n, accepted=bad[:6], raised=exc[:6])
    m = copy.deepcopy(l); m[2], m[3] = m[3], m[2]; dup = copy.deepcopy(l); dup.insert(3, dict(dup[3])); wrapd = [{**z, 't_us': (z['t_us']+2**32-35_000) % 2**32} for z in l]
    det = {k: run(v, r, ex=ex)['status'] for k, v in dict(out_of_order=m, duplicate=dup, unwrapped_rollover=wrapd, two=l[:2], empty=[]).items()}
    rec('D2_order_duplicates_rollover_short', 'DEFENSIVE', 'disordered, duplicated, wrapped, too-short and empty input is refused', all(v not in ACC for v in det.values()), detail=det)
    # D3 internal failure is distinguishable
    sv = A._clusters; A._clusters = lambda *a: 1/0
    try: q = run(l, r, ex=ex)
    finally: A._clusters = sv
    q2 = run('no', r, ex=ex); q3 = run(l, [{**z, 't_us': z['t_us']+(60 if i > 3 else 0)} for i, z in enumerate(r)], ex=ex)
    keys = lambda z: {k: z.get(k) for k in ('status', 'error_code', 'error_class', 'failure')}
    rec('D3_failure_kinds_machine_readable', 'DEFENSIVE', 'internal failure, bad input and contradicted bounds differ in a machine-readable field', not (keys(q) == keys(q2)), internal=[q['status'], q['reason']], bad_input=[q2['status'], q2['reason']], contradiction=[q3['status'], q3['reason'][:60]])
    # D4 refused results that still say 'transmission identity established'
    lie = []
    for nm, z in dict(contradiction=q3, thin=run(l[:2], r[:2], ex=ex)).items():
        if z['status'] not in ACC and z['transmission_identity']['established']: lie.append([nm, z['status']])
    fr = A.freshness(run(l, r, ex=ex), 10**9, 10); lie += [['stale keeps offset_us', fr['status'], fr['offset_us']]] if fr['offset_us'] is not None else []
    rec('D4_refused_results_carry_no_positive_claims', 'DEFENSIVE', 'a refused or stale result does not carry established identity or an offset', not lie, found=lie)
    # D5 parameters are recorded in the result
    q = run(l, r, ex=ex); s = json.dumps(q); rec('D5_result_is_self_describing', 'DEFENSIVE', 'a valid result records its bounds, input hashes and truncation', 'timestamp_error_us' in s and 'sha256' in s, status=q['status'], has_timestamp_error='timestamp_error_us' in s, has_drift_bound='drift_bound_ppm' in s, has_input_hash='sha256' in s, has_code_version='commit' in s)
    # D6 self-declared validation
    q = A.align(l, r, timestamp_error_us={'value': 10, 'validated': True, 'provenance': '.'}, drift_bound_ppm={'value': 200, 'validated': True, 'provenance': '.'}, exclusion={'offset_us': 500, 'half_width_us': 3000, 'validated': True, 'provenance': '.', 'basis': '.'})
    rec('D6_valid_needs_checkable_provenance', 'DEFENSIVE', "'valid' cannot be reached by passing True and a one-character provenance", q['status'] != 'valid', status=q['status'])
    # D7 determinism and input immutability
    rg = R.rng('D7'); c2 = R.Clock(1234, 30); tx = [(i*P, f'u{i}') for i in range(300)]; L, _ = R.observe(tx, R.Clock(0), rg, err=20, loss=.3); G, _ = R.observe(tx, c2, rg, err=20, loss=.3); h = lambda v: hashlib.sha256(json.dumps(v, sort_keys=True).encode()).hexdigest()
    h0 = h([L, G]); hs = {h(run(L, G, e=20, ex=x(1234, 3000))) for _ in range(20)}; rec('D7_deterministic_and_pure', 'DEFENSIVE', 'identical input gives identical output and inputs are not modified', len(hs) == 1 and h([L, G]) == h0, distinct=len(hs))
    # D8 resources
    tm = {}
    def t(nm, f):
        a = time.perf_counter(); q = f(); tm[nm] = [round(time.perf_counter()-a, 3), q['status']]
    N = 8192; L = [o(i*P, f'u{i}') for i in range(N)]; G = [o(i*P+500, f'u{i}') for i in range(N)]; S = [o(i*P, 'same') for i in range(N)]
    t('8192_unique', lambda: run(L, G, e=100, ex=x(500, 7000))); t('8192_same_fp', lambda: run(S, S, e=100, ex=x(0, 7000))); t('8192_same_fp_no_exclusion', lambda: run(S, S)); t('8193', lambda: run(L+[o(10**12, 'z')], G))
    bl = [{'t_us': i*P, 'class': 'bind_a0' if i < 2039 else 'bind_a1', 'address': 'a', 'payload': 'p' if i < 2039 else 'q'} for i in range(2048)]; t('live_window_2048', lambda: D.compute(bl, bl))
    rec('D8_resource_limits', 'DEFENSIVE', 'worst-case inputs finish in < 2 s; the 2048 live window in < 0.25 s (its evaluation cadence)', all(v[0] < 2 for v in tm.values()) and tm['live_window_2048'][0] < .25, seconds=tm)
    # D9 rolling window wrap
    w = 2**32; ro = D.Rolling(); seq = [w-40_000, w-20_000, 0, 20_000, w-10_000, 40_000, 60_000]
    for z in seq: ro.add({'epoch': 1}, {'class': 'bind_a0', 't_us': z})
    got = [z['t_us'] for z in ro.recs]; rec('D9_late_record_just_after_wrap', 'DEFENSIVE', 'one late record after a counter wrap does not jump the clock by 71 min', max(got) < w+10**6, last_us=got[-1]-w, expected_us=60_000)
    ro = D.Rolling(); [ro.add({'epoch': 1}, {'class': 'bind_a0', 't_us': z}) for z in (w-20_000, w-4_000, 12_000, 28_000)]; got = [z['t_us'] for z in ro.recs]; rec('D10_normal_wrap', 'PHYSICAL', 'an ordinary 32-bit wrap is unwrapped', got[-1]-got[0] == 48_000 and len(got) == 4, got=[g-got[0] for g in got])

for f in (a_identity, b_offset, c_bind, d_robust): print('==', f.__name__); f()
n = Counter(z['result'] for z in OUT); print(dict(n))
(HERE.parent / 'results/adversarial.json').write_text(json.dumps(dict(candidate='b5339e6a62fdd60d62fce1ad1c62c6576ff6d5b5', quick=Q, totals=dict(n), cases=OUT), indent=1, default=str))
