#!/usr/bin/env python3
"""Independent probes of the alignment engine (Phase 2 review of Codex 483d9e2).

    python3 takeover/alignment-completion/review_probes.py [--rev 483d9e2] [--engine PATH] [--json OUT]

By default the engine is loaded with `git show <rev>:hopdiag-ng/host/capture_ng/alignment.py` into a temporary module,
so the probes always run against the frozen candidate, whatever the working tree contains. With --engine PATH any
other implementation can be probed with the same cases (used to re-check corrections).

Each probe states the guarantee it checks and records PASS (guarantee held) or FAIL (counterexample found), plus the
observed result. Probes are synthetic software ground truths: they test logic, not RF physics."""
import argparse, importlib.util, json, math, random, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ap = argparse.ArgumentParser()
ap.add_argument('--rev', default='483d9e249d7e3b7188720274df05f6162be8f3bc')
ap.add_argument('--engine'); ap.add_argument('--json')
A = ap.parse_args()


def load_engine():
    if A.engine:
        path = Path(A.engine)
    else:
        src = subprocess.run(['git', '-C', str(ROOT), 'show', f'{A.rev}:hopdiag-ng/host/capture_ng/alignment.py'],
                             check=True, capture_output=True).stdout
        path = Path(tempfile.mkdtemp()) / 'alignment_frozen.py'; path.write_bytes(src)
    spec = importlib.util.spec_from_file_location('alignment_under_test', path)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod, str(path)


ENG, ENG_PATH = load_engine()
OUT = []


def call(*a, **k):
    try:
        return ENG.align(*a, **k)
    except Exception as exc:                               # an exception is itself an observation
        return {'status': 'EXCEPTION', 'reason': f'{type(exc).__name__}: {exc}'}


def record(pid, question, guarantee, ok, **obs):
    OUT.append(dict(probe=pid, question=question, guarantee=guarantee, result='PASS' if ok else 'FAIL', observed=obs))
    print(f"{'PASS' if ok else 'FAIL'}  {pid:<44} {json.dumps(obs, default=str)[:230]}")


def obs(t, fp): return {'t_us': t, 'fingerprint': fp}


def correct(res, truth):
    """valid result whose stated interval contains the true offset"""
    if res.get('status') != 'valid': return None
    o, u = res.get('offset_us'), res.get('offset_uncertainty_us')
    return o is not None and u is not None and abs(o - truth) <= u


# Q1 ---------------------------------------------------------------------------------------------------------------
def q1_default_error():
    import inspect
    sig = inspect.signature(ENG.align)
    default = sig.parameters['timestamp_error_us'].default
    record('Q1_default_timestamp_error_is_declared', 1,
           'the per-timestamp error bound is a required, provenance-carrying input, not a silent default',
           default is inspect.Parameter.empty, default=default)


# Q2 ---------------------------------------------------------------------------------------------------------------
def q2_unique_but_different_transmissions():
    """A transmitter sends payloads id-0..id-5 twice (cycle period 6*T). Receiver 1 hears only the first cycle,
    receiver 2 only the second: every fingerprint is unique on each side, but no physical transmission is shared."""
    T, truth = 10_000, 500
    left = [obs(i * T, f'id-{i}') for i in range(6)]
    right = [obs((6 + i) * T + truth, f'id-{i}') for i in range(6)]
    r = call(left, right)
    record('Q2_unique_fingerprints_without_shared_transmission', 2,
           'a valid result implies the anchors are the same physical transmissions',
           r['status'] != 'valid' or correct(r, truth),
           status=r['status'], offset_us=r.get('offset_us'), truth_us=truth,
           error_us=(r.get('offset_us') - truth) if r.get('offset_us') is not None else None)
    # The same with operational-style counters: a 4-bit counter repeats every 16 packets; windows do not overlap.
    left = [obs(i * T, f'ctr-{i % 16}') for i in range(16)]
    right = [obs((16 + i) * T + truth, f'ctr-{i % 16}') for i in range(16)]
    r = call(left, right)
    record('Q2_counter_cycle_alias_disjoint_windows', 2,
           'two captures with no physical overlap are never reported as aligned',
           r['status'] != 'valid', status=r['status'], offset_us=r.get('offset_us'), truth_us=truth)


# Q3 ---------------------------------------------------------------------------------------------------------------
def q3_bin_split():
    """Four unique anchors at +500 us; a competing alias at +10,000 us supported by four repeated-packet pairs that
    straddle the fixed 100-us bin boundary (two at 9,998/9,999, two at 10,001/10,002)."""
    left, right = [], []
    for i in range(4):
        left.append(obs(i * 1000, f'u{i}')); right.append(obs(i * 1000 + 500, f'u{i}'))
    for j, off in enumerate((9_998, 9_999, 10_001, 10_002)):
        x = 100_000 + j * 50_000
        left.append(obs(x, f'r{j}'))
        right.append(obs(x + off, f'r{j}')); right.append(obs(x + off + 20_000 + j * 7_000, f'r{j}'))
    left.sort(key=lambda o: o['t_us']); right.sort(key=lambda o: o['t_us'])
    r = call(left, right)
    record('Q3_competitor_split_across_fixed_bins', 3,
           'a competing offset with support equal to the anchors makes the result ambiguous',
           r['status'] != 'valid', status=r['status'], offset_us=r.get('offset_us'),
           top_bins=r.get('competing_candidates', [])[:4])
    # Same competitor inside one bin is detected: shows the outcome depends on the bin grid, not the evidence.
    left2 = [o for o in left]; right2 = []
    for o in right:
        right2.append(o)
    for o in right2:
        if o['fingerprint'].startswith('r') and 9_990 < o['t_us'] - next(x['t_us'] for x in left2 if x['fingerprint'] == o['fingerprint']) < 10_010:
            o['t_us'] = next(x['t_us'] for x in left2 if x['fingerprint'] == o['fingerprint']) + 10_050
    right2.sort(key=lambda o: o['t_us'])
    r2 = call(left2, right2)
    record('Q3_same_competitor_inside_one_bin', 3, 'control: the competitor, when not split, is detected',
           r2['status'] != 'valid', status=r2['status'])


# Q4 ---------------------------------------------------------------------------------------------------------------
def q4_competitor_rule():
    """Ten unique anchors (the retune threshold) and a competitor with nine pairs at a far offset: support 9 vs 10."""
    left, right = [], []
    for i in range(10):
        left.append(obs(i * 1000, f'u{i}')); right.append(obs(i * 1000 + 500, f'u{i}'))
    for j in range(9):
        x = 200_000 + j * 30_000
        left.append(obs(x, f'r{j}')); right.append(obs(x + 15_900, f'r{j}')); right.append(obs(x + 500 + 3, f'r{j}'))
    left.sort(key=lambda o: o['t_us']); right.sort(key=lambda o: o['t_us'])
    r = call(left, right)
    record('Q4_competitor_one_below_anchor_count_is_ignored', 4,
           'a competitor with support comparable to the anchors (9 vs 10) is reported as ambiguity',
           r['status'] != 'valid', status=r['status'], anchors=len(r.get('accepted_anchors', [])),
           top_bins=r.get('competing_candidates', [])[:3])


# Q5 ---------------------------------------------------------------------------------------------------------------
def q5_forward_discontinuity():
    """Receiver 2's clock steps forward by 90 us between anchors (monotone, below the 100-us tolerance)."""
    left = [obs(i * 10_000, f'id-{i}') for i in range(8)]
    right = [obs(i * 10_000 + 500 + (90 if i >= 4 else 0), f'id-{i}') for i in range(8)]
    r = call(left, right)
    record('Q5_monotone_step_is_reported', 5,
           'a clock discontinuity inside the window is reported, not averaged into one offset',
           r['status'] != 'valid' or 'discontinu' in json.dumps(r),
           status=r['status'], offset_us=r.get('offset_us'), uncertainty_us=r.get('offset_uncertainty_us'))
    # 32-bit wrap of the firmware counter (hal_micros wraps every 2^32 us): the capture is never alignable.
    W = 1 << 32
    left = [obs((W - 30_000 + i * 10_000) % W, f'id-{i}') for i in range(8)]
    right = [obs((W - 29_500 + i * 10_000) % W, f'id-{i}') for i in range(8)]
    r = call(left, right)
    record('Q5_counter_wrap_is_unwrapped_or_flagged_as_wrap', 5,
           'a 32-bit counter wrap is unwrapped (or reported as a wrap), not as a malformed capture',
           r['status'] == 'valid' or 'wrap' in r.get('reason', ''), status=r['status'], reason=r.get('reason'))


# Q6 ---------------------------------------------------------------------------------------------------------------
def q6_uncertainty():
    rng = random.Random(20261221)
    bad_cover = 0; contradicted_valid = 0; n = 0
    for trial in range(2000):
        e = 10; truth = rng.randint(-50_000, 50_000)
        k = rng.randint(3, 12)
        left = [obs(i * 15_000 + rng.randint(-e, e), f'id-{i}') for i in range(k)]
        right = [obs(i * 15_000 + truth + rng.randint(-e, e), f'id-{i}') for i in range(k)]
        r = call(left, right, timestamp_error_us=e)
        if r['status'] == 'valid':
            n += 1
            if not correct(r, truth): bad_cover += 1
    record('Q6_interval_covers_truth_when_bound_holds', 6,
           'when every timestamp error is within the declared bound, the stated interval contains the true offset',
           bad_cover == 0, valid_results=n, intervals_missing_truth=bad_cover)
    # Errors of 30 us (the scale seen in A048 grid residuals) with the default 10-us bound: is the bound violation
    # detected, or is a valid result returned whose residual already contradicts the declared bound?
    viol = 0; miss = 0; n = 0
    for trial in range(2000):
        e_true, truth = 30, rng.randint(-50_000, 50_000)
        k = rng.randint(3, 12)
        left = [obs(i * 15_000 + rng.randint(-e_true, e_true), f'id-{i}') for i in range(k)]
        right = [obs(i * 15_000 + truth + rng.randint(-e_true, e_true), f'id-{i}') for i in range(k)]
        r = call(left, right)
        if r['status'] == 'valid':
            n += 1
            if r['residual_us']['max'] > 4 * 10: viol += 1        # |o_i - o_j| <= 4e must hold under the bound
            if not correct(r, truth): miss += 1
    record('Q6_bound_violation_is_detected', 6,
           'a residual that is impossible under the declared bound (> 4e) is not reported as valid',
           viol == 0, valid_results=n, valid_despite_contradicted_bound=viol, intervals_missing_truth=miss)


# Q7 / Q8 -----------------------------------------------------------------------------------------------------------
def q7_q8_consumers():
    lv = subprocess.run(['git', '-C', str(ROOT), 'show', f'{A.rev}:hopdiag-ng/host/capture_ng/experiment_live.py'],
                        check=True, capture_output=True, text=True).stdout
    ui = subprocess.run(['git', '-C', str(ROOT), 'show', f'{A.rev}:hopdiag-ng/app/ui.html'],
                        check=True, capture_output=True, text=True).stdout
    retune_checks_interval = 'validity_interval' in lv
    record('Q7_retune_consumer_checks_validity_interval', 7,
           'the automated retune consumer checks status, anchor count and the validity interval of the offset',
           retune_checks_interval, retune_condition=[l.strip() for l in lv.splitlines() if "status'] == 'valid'" in l])
    reads = 'drift_ppm' in ui; hard = 'drift: unavailable' in ui
    record('Q8_gui_reads_drift_from_result', 8,
           'the GUI shows the drift field from the result (so a future estimate cannot be hidden or contradicted)',
           reads and not hard, gui_reads_drift_field=reads, gui_hardcodes_unavailable=hard)
    shows_validity = 'validity_interval' in ui
    record('Q8_gui_shows_validity_interval', 8, 'the GUI shows where the offset is valid',
           shows_validity, gui_mentions_validity_interval=shows_validity)
    r = call([obs(0, 'a')], [obs(5, 'a')])
    record('Q8_drift_has_explicit_status', 8, 'drift unavailability is explicit (status and reason), not only null',
           isinstance(r.get('drift'), dict), keys=sorted(r.keys()))


# Q9 ---------------------------------------------------------------------------------------------------------------
def q9_inputs():
    a = [obs(i * 10_000, f'id-{i}') for i in range(8)]; b = [obs(i * 10_000 + 500, f'id-{i}') for i in range(8)]
    for name, kw in (('nan_error', dict(timestamp_error_us=float('nan'))),
                     ('nan_tolerance', dict(tolerance_us=float('nan'))),
                     ('inf_tolerance', dict(tolerance_us=float('inf'))),
                     ('string_error', dict(timestamp_error_us='10')),
                     ('bool_error', dict(timestamp_error_us=True)),
                     ('negative_max_valid', dict(max_valid_us=-1)),
                     ('huge_tolerance', dict(tolerance_us=10 ** 12))):
        r = call(a, b, **kw)
        safe = r['status'] in ('invalid', 'insufficient_evidence') or (r['status'] == 'valid' and name == 'huge_tolerance' and False)
        record(f'Q9_config_{name}', 9, 'a malformed or meaningless configuration value is rejected (status invalid)',
               r['status'] == 'invalid', status=r['status'], reason=r.get('reason'), offset_us=r.get('offset_us'),
               uncertainty_us=r.get('offset_uncertainty_us'))
    tb = [dict(o) for o in a]; tb[0]['t_us'] = False; tb[1]['t_us'] = True
    r = call(tb, b)
    record('Q9_boolean_timestamps', 9, 'boolean timestamps are rejected', r['status'] == 'invalid', status=r['status'])
    big = [obs(i * 10_000, 'x' * 1_000_000 + str(i)) for i in range(3)]
    r = call(big, [obs(o['t_us'] + 5, o['fingerprint']) for o in big])
    record('Q9_megabyte_fingerprints', 9, 'oversized fingerprints are rejected', r['status'] == 'invalid',
           status=r['status'])
    r = call([obs(0, 'a'), {'t_us': 5}], b)
    record('Q9_missing_field', 9, 'a missing field fails closed', r['status'] == 'invalid', status=r['status'])
    r = call('notalist', b)
    record('Q9_wrong_type', 9, 'a wrong container type fails closed', r['status'] == 'invalid', status=r['status'])


# Q10 --------------------------------------------------------------------------------------------------------------
def q10_property():
    """Random streams mixing unique and repeated fingerprints, independent loss, bounded errors. Guarantee: a valid
    result is correct (interval contains the truth) - the guarantee the unit tests are meant to establish."""
    rng = random.Random(7); wrong = 0; valid = 0; examples = []
    for trial in range(3000):
        e, truth, P = 10, rng.randint(-200_000, 200_000), 15_910
        n = rng.randint(20, 80); cyc = rng.choice([4, 8, 16, 32])
        tx = [(i * P, f'p{i % cyc}' if rng.random() < .7 else f'u{trial}-{i}') for i in range(n)]
        start2 = rng.randint(0, n // 2)
        left = [obs(t + rng.randint(-e, e), f) for t, f in tx if rng.random() > .3]
        right = [obs(t + truth + rng.randint(-e, e), f) for k, (t, f) in enumerate(tx) if k >= start2 and rng.random() > .3]
        r = call(left, right, timestamp_error_us=e)
        if r['status'] == 'valid':
            valid += 1
            if not correct(r, truth):
                wrong += 1
                if len(examples) < 3: examples.append(dict(trial=trial, offset=r['offset_us'], truth=truth))
    record('Q10_property_valid_implies_correct_mixed_streams', 10,
           'over random mixed streams with loss, every valid result contains the true offset',
           wrong == 0, valid_results=valid, wrong_valid_results=wrong, examples=examples)


for f in (q1_default_error, q2_unique_but_different_transmissions, q3_bin_split, q4_competitor_rule,
          q5_forward_discontinuity, q6_uncertainty, q7_q8_consumers, q9_inputs, q10_property):
    f()
print(f"{sum(r['result'] == 'PASS' for r in OUT)} PASS, {sum(r['result'] == 'FAIL' for r in OUT)} FAIL  (engine: {A.engine or A.rev})")
if A.json: Path(A.json).write_text(json.dumps(dict(engine=A.engine or A.rev, probes=OUT), indent=1))
