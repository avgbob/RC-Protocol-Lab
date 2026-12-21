"""Conservative offline alignment of two independently clocked packet observation streams (hdng-alignment/2).

Callers decode the protocol and pass validated fingerprints with unwrapped device timestamps (capture_ng/clock.unwrap,
one clock epoch per call). This module assumes no shared clock, no payload layout and no drift value.

Four things are kept apart (requirement 3 of the 15:42 brief):
  packet identity       - two observations carry the same validated fingerprint (same bytes);
  transmission identity - two observations are the same physical transmission. Same bytes do NOT imply this: a
                          payload can repeat (AR-01: a valid-looking 60 ms whole-cycle error from 'unique' packets).
                          It is established only inside an ALIAS-EXCLUSION window from evidence independent of the
                          fine timing (`exclusion`), e.g. protocol phase order (bind_alignment.py) or a coarse clock;
  clock offset          - receiver-2 minus receiver-1 time of one transmission, per re-anchoring segment, as the
                          intersection of per-pair intervals under the declared timestamp error;
  drift                 - only an interval bounded by observed segments (no point estimate, no extrapolation);
  validity              - per-segment validity intervals; offset_at() refuses times outside them; freshness() marks
                          a result stale.

Statuses (never merged): valid | conditional | ambiguous | insufficient_evidence | invalid | stale.
  valid        every check passed and every declared bound and the exclusion evidence are marked validated;
  conditional  every check passed, but at least one input is an unvalidated assumption (listed in `conditions`);
               a conditional result must not authorise an automatic action;
  ambiguous    more than one transmission correspondence remains possible;
  insufficient_evidence  too little shared observation to decide;
  invalid      malformed input or observations that contradict the declared bounds (a clock step, a bound violation);
  stale        a previously computed result whose validity no longer covers the present (freshness()).
No probability or confidence number is produced anywhere. Changes from hdng-alignment/1 (Codex 483d9e2) are listed
with the findings they answer in takeover/alignment-completion/CORRECTIONS.md."""
import bisect
import math
from collections import defaultdict

VERSION = 'hdng-alignment/2'
ALGORITHM = 'exclusion-gated-fingerprint-intersection/1'
STATUSES = ('valid', 'conditional', 'ambiguous', 'insufficient_evidence', 'invalid', 'stale')
MAX_OBSERVATIONS = 8192          # per receiver and call; callers keep a rolling window (experiment_live.py)
MAX_FINGERPRINT_LEN = 256
MAX_CANDIDATE_PAIRS = 20000      # ungated enumeration (no exclusion evidence) for the competitor report only
MAX_REPORTED = 32
MIN_PAIRS_PER_SEGMENT = 3
LIMITS = {'timestamp_error_us': (0.0, 100_000.0), 'drift_bound_ppm': (0.0, 10_000.0),
          'exclusion.half_width_us': (0.0, 3.6e9), 'exclusion.offset_us': (-4.3e12, 4.3e12)}
BOUND_KEYS = {'value', 'validated', 'provenance'}
EXCLUSION_KEYS = {'offset_us', 'half_width_us', 'validated', 'provenance', 'basis'}


def _number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _in(name, v, positive=True):
    lo, hi = LIMITS[name]
    if not _number(v):
        return f'{name} must be a finite number (not {type(v).__name__} {v!r})'
    if (positive and v <= lo) or v < lo or v > hi:
        return f'{name}={v!r} outside ({lo}, {hi}]'
    return None


def _text(v): return isinstance(v, str) and 0 < len(v.strip()) <= 2000


def _bound(b, name):
    if not isinstance(b, dict) or set(b) != BOUND_KEYS:
        return None, f'{name} must be {{value, validated, provenance}} (no default: AR-05)'
    err = _in(name, b['value'])
    if err: return None, err
    if not isinstance(b['validated'], bool) or not _text(b['provenance']):
        return None, f'{name} needs a boolean validated flag and a provenance text'
    return (float(b['value']), b['validated']), None


def _observations(side, who):
    if not isinstance(side, list):
        return f'{who}: observations must be a list'
    if len(side) > MAX_OBSERVATIONS:
        return f'{who}: {len(side)} observations exceed {MAX_OBSERVATIONS} (keep a rolling window)'
    prev = None
    for x in side:
        if not isinstance(x, dict) or type(x.get('t_us')) is not int:
            return f'{who}: every observation needs an integer t_us'
        if abs(x['t_us']) > 2 ** 62:
            return f'{who}: t_us out of range'
        fp = x.get('fingerprint')
        if not isinstance(fp, str) or not fp or len(fp) > MAX_FINGERPRINT_LEN:
            return f'{who}: every observation needs a fingerprint of 1..{MAX_FINGERPRINT_LEN} characters'
        if prev is not None and x['t_us'] <= prev:
            return (f'{who}: timestamps must increase strictly (backward step or repeat at {x["t_us"]}: unwrap the '
                    f'counter and split clock epochs before aligning)')
        prev = x['t_us']
    return None


def _clusters(pairs, gap):
    """single-linkage clusters of pair offsets (pairs: (offset, i, j, t1)); no fixed grid, so a competitor cannot be
    split by a bin boundary (AR-02)"""
    out, cur = [], []
    for p in sorted(pairs):
        if cur and p[0] - cur[-1][0] > gap:
            out.append(cur); cur = []
        cur.append(p)
    if cur: out.append(cur)
    return out


def _summary(c):
    o = [p[0] for p in c]
    return {'offset_min_us': o[0], 'offset_max_us': o[-1], 'pair_count': len(c),
            'left_observations': len({p[1] for p in c}), 'right_observations': len({p[2] for p in c})}


def _base():
    return dict(format=VERSION, algorithm=ALGORITHM, status='invalid', reason='',
                clock_domains=['receiver-1', 'receiver-2'],
                packet_identity={}, transmission_identity={'established': False, 'basis': None, 'pairs': 0},
                offset_us=None, offset_uncertainty_us=None,
                drift_ppm=None, drift_uncertainty_ppm=None,
                drift={'status': 'unavailable', 'reason': 'not evaluated'},
                validity={'intervals_us': [], 'extrapolation': 'none'},
                anchor_count=0, accepted_anchors=[], competing_candidates=[], exclusion=None, segments=[],
                observation_interval_us=None, validity_interval_us=None, conditions=[],
                assumptions=['timestamps are unwrapped device times of one clock epoch per receiver',
                             'fingerprints come from validated protocol decoding of complete packets',
                             'offset = receiver-2 time minus receiver-1 time of the same transmission'],
                physical_validation='none')


def align(left, right, *, timestamp_error_us=None, drift_bound_ppm=None, exclusion=None):
    """Public entry point; see _align. Never raises: an internal error is reported as `invalid` (AR-08)."""
    try:
        return _align(left, right, timestamp_error_us=timestamp_error_us, drift_bound_ppm=drift_bound_ppm,
                      exclusion=exclusion)
    except Exception as exc:                       # pragma: no cover - defensive
        return {**_base(), 'status': 'invalid', 'reason': f'internal error {type(exc).__name__}: {exc}'}


def _align(left, right, *, timestamp_error_us=None, drift_bound_ppm=None, exclusion=None):
    """left/right: [{'t_us': int, 'fingerprint': str}, ...] for receivers 1 and 2 (strictly increasing t_us).
    timestamp_error_us = {'value', 'validated', 'provenance'}: bound on |timestamp - true event time|, any observation.
    drift_bound_ppm    = {'value', 'validated', 'provenance'}: bound on the relative rate of the two clocks.
    exclusion = None or {'offset_us', 'half_width_us', 'validated', 'provenance', 'basis'}: independent evidence that
                the offset lies within offset_us +- half_width_us. It only selects which correspondence can be a shared
                transmission (alias exclusion); it is never used as a measurement."""
    res = _base()
    eb, err = _bound(timestamp_error_us, 'timestamp_error_us')
    if err: return {**res, 'reason': err}
    db, err = _bound(drift_bound_ppm, 'drift_bound_ppm')
    if err: return {**res, 'reason': err}
    e, e_ok = eb; rppm, r_ok = db; r = rppm * 1e-6
    ex = None
    if exclusion is not None:
        if not isinstance(exclusion, dict) or set(exclusion) != EXCLUSION_KEYS:
            return {**res, 'reason': 'exclusion must be {offset_us, half_width_us, validated, provenance, basis}'}
        err = (_in('exclusion.offset_us', exclusion['offset_us'], positive=False) or
               _in('exclusion.half_width_us', exclusion['half_width_us']))
        if err: return {**res, 'reason': err}
        if not isinstance(exclusion['validated'], bool) or not _text(exclusion['provenance']) or not _text(exclusion['basis']):
            return {**res, 'reason': 'exclusion needs a boolean validated flag, a provenance and a basis'}
        ex = (float(exclusion['offset_us']), float(exclusion['half_width_us']), exclusion['validated'])
        res['exclusion'] = dict(exclusion)
    for side, who in ((left, 'receiver-1'), (right, 'receiver-2')):
        err = _observations(side, who)
        if err: return {**res, 'reason': err}
    conds = []
    if not e_ok: conds.append({'input': 'timestamp_error_us', 'value': e, 'provenance': timestamp_error_us['provenance']})
    if not r_ok: conds.append({'input': 'drift_bound_ppm', 'value': rppm, 'provenance': drift_bound_ppm['provenance']})
    if ex and not ex[2]:
        conds.append({'input': 'exclusion', 'value': ex[1], 'basis': exclusion['basis'], 'provenance': exclusion['provenance']})
    res['conditions'] = conds
    if not left or not right:
        return {**res, 'status': 'insufficient_evidence', 'reason': 'one receiver has no observations'}

    a, b = defaultdict(list), defaultdict(list)
    for i, x in enumerate(left): a[x['fingerprint']].append((x['t_us'], i))
    for j, x in enumerate(right): b[x['fingerprint']].append((x['t_us'], j))
    common = sorted(a.keys() & b.keys())
    rep = [k for k in common if len(a[k]) > 1 or len(b[k]) > 1]
    res['packet_identity'] = {'shared_fingerprints': len(common), 'repeated_shared_fingerprints': len(rep),
                              'note': 'same fingerprint = same bytes, not the same transmission'}
    if not common:
        return {**res, 'status': 'insufficient_evidence', 'reason': 'no fingerprint observed by both receivers'}
    span = max(left[-1]['t_us'], right[-1]['t_us']) - min(left[0]['t_us'], right[0]['t_us'])
    gap = 4 * e + 2 * r * span          # two observations of one transmission differ by <= 2e each, plus drift

    if ex is None:
        total = sum(len(a[k]) * len(b[k]) for k in common)
        res['candidate_pairs'] = total
        if total > MAX_CANDIDATE_PAIRS:
            return {**res, 'status': 'ambiguous',
                    'reason': f'{total} candidate correspondences and no alias-exclusion evidence'}
        cl = sorted(_clusters([(y - x, i, j, x) for k in common for x, i in a[k] for y, j in b[k]], gap),
                    key=lambda c: (-len(c), c[0][0]))
        res['competing_candidates'] = [_summary(c) for c in cl[:MAX_REPORTED]]
        return {**res, 'status': 'ambiguous',
                'reason': ('more than one candidate correspondence' if len(cl) > 1 else
                           'one consistent offset, but fingerprints unique inside the observed windows do not establish '
                           'transmission identity (whole-cycle aliases, AR-01) without alias-exclusion evidence')}

    c0, hw, _ = ex
    lo_w, hi_w = c0 - hw - 2 * e, c0 + hw + 2 * e
    min_rep = math.inf
    for k in common:
        for seq in (a[k], b[k]):
            for (t0, _), (t1, _) in zip(seq, seq[1:]):
                min_rep = min(min_rep, t1 - t0)
    res['transmission_identity']['min_observed_repeat_interval_us'] = None if min_rep == math.inf else min_rep
    if min_rep <= hi_w - lo_w:
        return {**res, 'status': 'ambiguous',
                'reason': 'a fingerprint repeats within the exclusion window: the window cannot exclude aliases'}
    pairs = []
    for k in common:
        bt = [t for t, _ in b[k]]
        for x, i in a[k]:
            s = bisect.bisect_left(bt, x + lo_w)
            while s < len(bt) and bt[s] <= x + hi_w:
                pairs.append((bt[s] - x, i, b[k][s][1], x)); s += 1
    if not pairs:
        return {**res, 'status': 'insufficient_evidence', 'reason': 'no shared observation inside the exclusion window'}
    cl = sorted(_clusters(pairs, gap), key=lambda c: (-len(c), c[0][0]))
    res['competing_candidates'] = [_summary(c) for c in cl[:MAX_REPORTED]]
    if len(cl) > 1:
        # Every competitor counts, whatever its support (requirement 5): fewer matches is not evidence against it.
        return {**res, 'status': 'ambiguous', 'reason': '%d candidate offsets inside the exclusion window' % len(cl)}
    sel = sorted(cl[0], key=lambda p: p[3])
    if len({p[1] for p in sel}) != len(sel) or len({p[2] for p in sel}) != len(sel):
        return {**res, 'status': 'ambiguous', 'reason': 'an observation pairs with more than one observation'}
    if any(sel[n][2] >= sel[n + 1][2] for n in range(len(sel) - 1)):
        return {**res, 'status': 'ambiguous', 'reason': 'paired observations are not in the same order on both receivers'}
    res['transmission_identity'] = {'established': True, 'basis': exclusion['basis'], 'pairs': len(sel),
                                    'validated': ex[2], 'min_observed_repeat_interval_us':
                                    res['transmission_identity']['min_observed_repeat_interval_us']}
    res['anchor_count'] = len(sel)
    keep = sel if len(sel) <= MAX_REPORTED else sel[:MAX_REPORTED // 2] + sel[-(MAX_REPORTED // 2):]
    res['accepted_anchors'] = [{'left_index': i, 'right_index': j, 't1_us': t, 'offset_us': o} for o, i, j, t in keep]
    res['observation_interval_us'] = [sel[0][3], sel[-1][3]]

    # Sequential re-anchoring. Inside a segment drift moves the offset by at most e; a pair that empties the running
    # interval means the declared bounds are false or a clock stepped (AR-04/AR-05): invalid, never averaged.
    seg_len = max(1, int(2 * e / r)) if r > 0 else math.inf
    segs, cur, run = [], [], None
    for p in sel:
        if cur and p[3] - cur[0][3] > seg_len:
            segs.append(cur); cur = []; run = None
        w = 2 * e + (r * (p[3] - cur[0][3]) if cur else 0)
        run = (p[0] - w, p[0] + w) if run is None else (max(run[0], p[0] - w), min(run[1], p[0] + w))
        if run[0] > run[1]:
            res['segments'] = [_seg(s, e, r) for s in segs + [cur]]
            return {**res, 'status': 'invalid', 'break_t1_us': p[3],
                    'reason': 'observations contradict the declared timestamp/drift bounds (clock step or bound '
                              'violation) at receiver-1 time %d us' % p[3]}
        cur.append(p)
    segs.append(cur)
    res['segments'] = out = [_seg(s, e, r) for s in segs]
    empty = [s for s in out if s['offset_interval_us'] is None]
    if empty:
        return {**res, 'status': 'invalid', 'break_t1_us': empty[0]['ref_t1_us'],
                'reason': 'observations contradict the declared timestamp/drift bounds inside a re-anchoring segment '
                          '(clock step or bound violation) near receiver-1 time %d us' % empty[0]['ref_t1_us']}
    good = [s for s in out if s['status'] == 'anchored']
    res['validity'] = {'intervals_us': [s['validity_interval_us'] for s in good], 'extrapolation': 'none',
                       'note': 'receiver-1 clock; offset_at() refuses times outside these intervals'}
    if not good:
        return {**res, 'status': 'insufficient_evidence',
                'reason': 'no re-anchoring segment has %d paired observations' % MIN_PAIRS_PER_SEGMENT}
    # Every segment, thin ones included, must be joinable to its neighbour within the drift bound: a thin segment is
    # too small to give an offset, not exempt from the declared bounds (found by test_Q6_bound_violation_is_detected).
    for s, t in zip(out, out[1:]):
        dt = t['ref_t1_us'] - s['ref_t1_us']
        if (t['offset_interval_us'][0] - s['offset_interval_us'][1] > r * dt or
                s['offset_interval_us'][0] - t['offset_interval_us'][1] > r * dt):
            return {**res, 'status': 'invalid', 'break_t1_us': t['ref_t1_us'],
                    'reason': 'offset change between re-anchoring segments exceeds the drift bound (clock step) '
                              'near receiver-1 time %d us' % t['ref_t1_us']}
    if len(good) >= 2:
        f, l = good[0], good[-1]; dt = l['ref_t1_us'] - f['ref_t1_us']
        lo = max((l['offset_interval_us'][0] - f['offset_interval_us'][1]) / dt * 1e6, -rppm)
        hi = min((l['offset_interval_us'][1] - f['offset_interval_us'][0]) / dt * 1e6, rppm)
        res['drift'] = ({'status': 'bounded', 'ppm_interval': [round(lo, 3), round(hi, 3)], 'span_us': dt,
                         'basis': 'first and last segment offset intervals; interval only, no point estimate',
                         'conditional_on': [c['input'] for c in conds]}
                        if hi - lo < 2 * rppm else
                        {'status': 'unavailable', 'reason': 'observed span too short to narrow the declared drift bound'})
    else:
        res['drift'] = {'status': 'unavailable', 'reason': 'one re-anchoring segment: drift is not observable'}
    last = good[-1]
    res.update(offset_us=last['offset_us'], offset_uncertainty_us=last['offset_uncertainty_us'],
               validity_interval_us=[good[0]['validity_interval_us'][0], last['validity_interval_us'][1]])
    status = 'conditional' if conds else 'valid'
    return {**res, 'status': status,
            'reason': 'one transmission correspondence inside the exclusion window, consistent with every declared bound'
                      + ('' if status == 'valid' else '; conditional on: ' + ', '.join(c['input'] for c in conds))}


def _seg(s, e, r):
    t0, t1 = s[0][3], s[-1][3]; ref = (t0 + t1) // 2
    lo, hi = -math.inf, math.inf
    for o, _, _, t in s:
        w = 2 * e + r * abs(t - ref)
        lo, hi = max(lo, o - w), min(hi, o + w)
    ok = len(s) >= MIN_PAIRS_PER_SEGMENT and lo <= hi
    return {'status': 'anchored' if ok else 'thin', 'pairs': len(s), 'ref_t1_us': ref, 'validity_interval_us': [t0, t1],
            'offset_interval_us': [lo, hi] if lo <= hi else None, 'offset_us': (lo + hi) / 2 if lo <= hi else None,
            'offset_uncertainty_us': (hi - lo) / 2 if lo <= hi else None}


def offset_at(result, t1_us):
    """Consumer API (AR-06): offset at receiver-1 time t1_us, only inside an anchored segment; never extrapolates."""
    none = {'offset_us': None, 'uncertainty_us': None}
    if not isinstance(result, dict) or result.get('format') != VERSION:
        return {**none, 'status': 'unavailable', 'reason': 'not an %s result' % VERSION}
    if result.get('status') not in ('valid', 'conditional'):
        return {**none, 'status': 'unavailable', 'reason': 'alignment status is %s' % result.get('status')}
    if not _number(t1_us):
        return {**none, 'status': 'unavailable', 'reason': 'time must be a finite number'}
    for s in result.get('segments', []):
        if s['status'] == 'anchored' and s['validity_interval_us'][0] <= t1_us <= s['validity_interval_us'][1]:
            return {'status': result['status'], 'offset_us': s['offset_us'], 'uncertainty_us': s['offset_uncertainty_us'],
                    'reason': 'inside an anchored segment', 'conditions': result.get('conditions', [])}
    return {**none, 'status': 'stale', 'reason': 'outside every anchored validity interval (no extrapolation)'}


def freshness(result, newest_t1_us, max_age_us):
    """A valid/conditional result whose last validity interval ended more than max_age_us before the newest
    receiver-1 observation becomes `stale` (the original status is kept as `stale_from`)."""
    if not isinstance(result, dict) or result.get('status') not in ('valid', 'conditional'):
        return result
    if not _number(newest_t1_us) or not _number(max_age_us) or max_age_us < 0:
        return {**result, 'status': 'invalid', 'reason': 'freshness check needs finite times'}
    end = (result.get('validity_interval_us') or [None, None])[1]
    if end is None or newest_t1_us - end > max_age_us:
        return {**result, 'status': 'stale', 'stale_from': result['status'],
                'reason': 'no anchored observation for %s us (limit %s us)' % (
                    None if end is None else newest_t1_us - end, max_age_us)}
    return result
