"""Permanent regression tests for the independent findings against Codex 483d9e2 (AR-01 .. AR-11).

Every probe of takeover/alignment-completion/review_probes.py (26, original results preserved in
takeover/alignment-completion/results/probes_483d9e2.json) has a test here under the same id, re-stated for the
hdng-alignment/2 interface. Each test asserts the GUARANTEE the probe checked, not an implementation detail.

MANDATORY NEGATIVE CONTROL: test_Q2_unique_fingerprints_without_shared_transmission (the false-valid 60 ms alignment,
operator 15:42). It must never be deleted, skipped or weakened."""
import inspect, math, random, sys, unittest
from pathlib import Path
HOST = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HOST / 'capture_ng'))
from alignment import align, offset_at, freshness, MAX_OBSERVATIONS, MAX_FINGERPRINT_LEN   # noqa: E402
import dual_alignment as DA                                                                  # noqa: E402

E = lambda v=10: {'value': v, 'validated': False, 'provenance': 'regression test'}
D = lambda v=200: {'value': v, 'validated': False, 'provenance': 'regression test'}
X = lambda c, hw: {'offset_us': c, 'half_width_us': hw, 'validated': False, 'provenance': 'regression test',
                   'basis': 'synthetic ground truth'}
ACCEPTED = ('valid', 'conditional')
o = lambda t, fp: {'t_us': t, 'fingerprint': fp}


def run(a, b, e=10, x=None, d=200):
    return align(a, b, timestamp_error_us=E(e), drift_bound_ppm=D(d), exclusion=x)


def covers(r, truth):
    return r['status'] in ACCEPTED and abs(r['offset_us'] - truth) <= r['offset_uncertainty_us']


class Q1_Q6_TimestampBound(unittest.TestCase):
    def test_Q1_default_timestamp_error_is_declared(self):
        p = inspect.signature(align).parameters
        self.assertIsNone(p['timestamp_error_us'].default)       # no numeric default
        a = [o(i * 1000, f'u{i}') for i in range(5)]
        r = align(a, a, drift_bound_ppm=D())
        self.assertEqual(r['status'], 'invalid'); self.assertIn('timestamp_error_us', r['reason'])
        r = align(a, a, timestamp_error_us=10, drift_bound_ppm=D())   # a bare number has no provenance
        self.assertEqual(r['status'], 'invalid')

    def test_Q6_interval_covers_truth_when_bound_holds(self):
        rng = random.Random(1); n = 0
        for _ in range(1500):
            e, truth, k = 10, rng.randint(-50_000, 50_000), rng.randint(3, 12)
            a = [o(i * 15_000 + rng.randint(-e, e), f'id-{i}') for i in range(k)]
            b = [o(i * 15_000 + truth + rng.randint(-e, e), f'id-{i}') for i in range(k)]
            r = run(a, b, e, X(truth + rng.randint(-3000, 3000), 7000))
            if r['status'] in ACCEPTED:
                n += 1; self.assertTrue(covers(r, truth), r)
        self.assertGreater(n, 1000)

    def test_Q6_bound_violation_is_detected(self):
        """Pairs whose offsets differ by more than 4e are impossible under the declared bound: never accepted."""
        rng = random.Random(2); detected = 0
        for _ in range(1500):
            truth, k = rng.randint(-50_000, 50_000), rng.randint(3, 12)
            a = [o(i * 15_000 + rng.randint(-30, 30), f'id-{i}') for i in range(k)]
            b = [o(i * 15_000 + truth + rng.randint(-30, 30), f'id-{i}') for i in range(k)]
            offs = [y['t_us'] - x['t_us'] for x, y in zip(a, b)]
            r = run(a, b, 10, X(truth, 7000))
            # Impossible under the declared bounds: spread beyond 4e plus what the drift bound allows over the span.
            if max(offs) - min(offs) > 40 + 2 * 200e-6 * (a[-1]['t_us'] - a[0]['t_us']):
                self.assertNotIn(r['status'], ACCEPTED, r); detected += 1
        self.assertGreater(detected, 300)

    def test_AR05_experiment_bounds_are_declared_assumptions(self):
        for b in (DA.TIMESTAMP_ERROR, DA.DRIFT_BOUND):
            self.assertFalse(b['validated']); self.assertTrue(b['provenance'])
        self.assertNotEqual(DA.TIMESTAMP_ERROR['value'], 10)       # Codex's unsupported default is not reused


class Q2_TransmissionIdentity(unittest.TestCase):
    def test_Q2_unique_fingerprints_without_shared_transmission(self):
        """MANDATORY NEGATIVE CONTROL (operator 15:42). Codex 483d9e2 returned `valid` with a 60,000 us error.
        Receiver 1 hears only the first cycle of payloads id-0..id-5, receiver 2 only the second: no shared
        transmission exists. It must never be accepted, with or without (correct) alias-exclusion evidence."""
        T, truth = 10_000, 500
        left = [o(i * T, f'id-{i}') for i in range(6)]
        right = [o((6 + i) * T + truth, f'id-{i}') for i in range(6)]
        r = run(left, right)
        self.assertEqual(r['status'], 'ambiguous'); self.assertIsNone(r['offset_us'])
        self.assertFalse(r['transmission_identity']['established'])
        r = run(left, right, x=X(truth, 4000))
        self.assertNotIn(r['status'], ACCEPTED)
        self.assertNotEqual(r.get('offset_us'), 60_500.0)

    def test_Q2_counter_cycle_alias_disjoint_windows(self):
        T, truth = 10_000, 500
        left = [o(i * T, f'ctr-{i % 16}') for i in range(16)]
        right = [o((16 + i) * T + truth, f'ctr-{i % 16}') for i in range(16)]
        self.assertNotIn(run(left, right)['status'], ACCEPTED)
        self.assertNotIn(run(left, right, x=X(truth, 4000))['status'], ACCEPTED)

    def test_AR03_packet_identity_is_not_transmission_identity(self):
        a = [o(i * 1000, f'u{i}') for i in range(5)]
        r = run(a, [dict(x, t_us=x['t_us'] + 5) for x in a])
        self.assertEqual(r['packet_identity']['shared_fingerprints'], 5)
        self.assertFalse(r['transmission_identity']['established'])


def split_case():
    left, right = [], []
    for i in range(4):
        left.append(o(i * 1000, f'u{i}')); right.append(o(i * 1000 + 500, f'u{i}'))
    for j, off in enumerate((9_998, 9_999, 10_001, 10_002)):
        x = 100_000 + j * 50_000
        left.append(o(x, f'r{j}')); right.append(o(x + off, f'r{j}')); right.append(o(x + off + 20_000 + j * 7_000, f'r{j}'))
    return sorted(left, key=lambda v: v['t_us']), sorted(right, key=lambda v: v['t_us'])


class Q3_Q4_Competitors(unittest.TestCase):
    def test_Q3_competitor_split_across_fixed_bins(self):
        left, right = split_case()
        r = run(left, right)
        self.assertNotIn(r['status'], ACCEPTED)
        near = [c for c in r['competing_candidates'] if 9_990 <= c['offset_min_us'] <= 10_010]
        self.assertEqual(len(near), 1); self.assertEqual(near[0]['pair_count'], 4)   # one cluster, not split
        self.assertNotIn(run(left, right, x=X(5000, 9000))['status'], ACCEPTED)

    def test_Q3_same_competitor_inside_one_bin(self):
        left, right = split_case()
        for v in right:
            if v['fingerprint'].startswith('r'):
                src = next(x['t_us'] for x in left if x['fingerprint'] == v['fingerprint'])
                if 9_990 < v['t_us'] - src < 10_010: v['t_us'] = src + 10_050
        right.sort(key=lambda v: v['t_us'])
        self.assertNotIn(run(left, right)['status'], ACCEPTED)

    def test_Q4_competitor_one_below_anchor_count_is_ignored(self):
        left, right = [], []
        for i in range(10):
            left.append(o(i * 1000, f'u{i}')); right.append(o(i * 1000 + 500, f'u{i}'))
        for j in range(9):
            x = 200_000 + j * 30_000
            left.append(o(x, f'r{j}')); right.append(o(x + 15_900, f'r{j}')); right.append(o(x + 503, f'r{j}'))
        left.sort(key=lambda v: v['t_us']); right.sort(key=lambda v: v['t_us'])
        r = run(left, right)
        self.assertNotIn(r['status'], ACCEPTED)
        self.assertTrue(any(c['pair_count'] == 9 and 15_800 < c['offset_min_us'] < 16_000 for c in r['competing_candidates']))
        self.assertNotIn(run(left, right, x=X(8000, 9000))['status'], ACCEPTED)

    def test_AR03_single_pair_competitor_still_counts(self):
        """requirement 5: fewer matching observations is not evidence against a competitor"""
        a = [o(i * 50_000, f'u{i}') for i in range(10)] + [o(600_000, 'z')]
        b = [o(i * 50_000 + 500, f'u{i}') for i in range(10)] + [o(600_000 + 3_500, 'z')]
        r = run(a, b, x=X(2000, 4000))
        self.assertEqual(r['status'], 'ambiguous'); self.assertEqual(len(r['competing_candidates']), 2)


class Q5_Clock(unittest.TestCase):
    def test_Q5_monotone_step_is_reported(self):
        left = [o(i * 10_000, f'id-{i}') for i in range(8)]
        right = [o(i * 10_000 + 500 + (90 if i >= 4 else 0), f'id-{i}') for i in range(8)]
        r = run(left, right, x=X(500, 4000))
        self.assertNotIn(r['status'], ACCEPTED); self.assertIsNone(r['offset_us'])   # never averaged (v1: 545 us)
        offs = sorted(c['offset_min_us'] for c in r['competing_candidates'])
        self.assertEqual(offs, [500, 590])                                             # both sides of the step shown

    def test_AR04_step_between_segments_is_reported(self):
        left = [o(i * 50_000, f'id-{i}') for i in range(80)]
        right = [o(i * 50_000 + 500 + (300 if i >= 40 else 0), f'id-{i}') for i in range(80)]
        r = run(left, right, x=X(500, 4000))
        self.assertEqual(r['status'], 'invalid'); self.assertIn('clock step', r['reason'])

    def test_Q5_counter_wrap_is_unwrapped_or_flagged_as_wrap(self):
        W = 1 << 32
        roll1, roll2 = DA.Rolling(), DA.Rolling()
        for i in range(8):
            roll1.add({'epoch': 1}, {'class': 'bind_a0', 't_us': (W - 30_000 + i * 10_000) % W,
                                     'address': 'aa', 'payload': f'{i:02x}'})
            roll2.add({'epoch': 1}, {'class': 'bind_a0', 't_us': (W - 29_500 + i * 10_000) % W,
                                     'address': 'aa', 'payload': f'{i:02x}'})
        a, b = DA.fingerprints(roll1.recs), DA.fingerprints(roll2.recs)
        self.assertTrue(all(x['t_us'] < y['t_us'] for x, y in zip(a, a[1:])))
        self.assertEqual(run(a, b, x=X(500, 4000))['status'], 'conditional')
        raw = [o((W - 30_000 + i * 10_000) % W, f'{i}') for i in range(8)]
        r = run(raw, raw, x=X(0, 4000))
        self.assertEqual(r['status'], 'invalid'); self.assertIn('unwrap', r['reason'])

    def test_AR04_epoch_change_restarts_the_window(self):
        r = DA.Rolling()
        for i in range(5): r.add({'epoch': 1}, {'class': 'bind_a0', 't_us': 10_000 + i, 'address': 'a', 'payload': 'b'})
        r.add({'epoch': 2}, {'class': 'bind_a0', 't_us': 5, 'address': 'a', 'payload': 'b'})
        self.assertEqual(len(r.recs), 1); self.assertEqual(r.resets, 1)


class Q7_Q8_Consumers(unittest.TestCase):
    def setUp(self):
        a = [o(i * 10_000, f'id-{i}') for i in range(8)]
        self.r = run(a, [dict(x, t_us=x['t_us'] + 500) for x in a], x=X(500, 4000))

    def test_Q7_retune_consumer_checks_validity_interval(self):
        src = (HOST / 'capture_ng/experiment_live.py').read_text()
        self.assertIn("alignment['status'] == 'valid'", src)          # conditional never authorises the retune
        self.assertIn('newest_t1_us=newest', src)                       # freshness applied to the live result
        self.assertEqual(offset_at(self.r, 10**9)['status'], 'stale')
        self.assertEqual(offset_at({**self.r, 'status': 'ambiguous'}, 10_000)['status'], 'unavailable')
        self.assertEqual(freshness(self.r, 70_000 + 3_000_000, DA.FRESH_US)['status'], 'stale')
        self.assertFalse(DA.compute([], [])['authorises_automatic_action'])

    def test_Q8_drift_has_explicit_status(self):
        self.assertIn(self.r['drift']['status'], ('unavailable', 'bounded')); self.assertTrue(self.r['drift'].get('reason'))
        self.assertIsNone(self.r['drift_ppm'])                         # never a point estimate

    def test_Q8_gui_reads_drift_from_result(self):
        ui = (HOST.parent / 'app/ui.html').read_text()
        self.assertTrue('drift: unavailable' not in ui, 'GUI hardcodes drift')
        self.assertTrue('alignment.drift' in ui or 'al.drift' in ui, 'GUI does not read the drift object')

    def test_Q8_gui_shows_validity_interval(self):
        ui = (HOST.parent / 'app/ui.html').read_text()
        self.assertTrue('intervals_us' in ui, 'GUI does not show validity intervals')


class Q9_Inputs(unittest.TestCase):
    a = [o(i * 10_000, f'id-{i}') for i in range(8)]
    b = [o(i * 10_000 + 500, f'id-{i}') for i in range(8)]

    def bad(self, **kw):
        base = dict(timestamp_error_us=E(), drift_bound_ppm=D(), exclusion=X(500, 4000)); base.update(kw)
        try:
            r = align(self.a, self.b, **base)
        except Exception as exc:                                    # never raises
            self.fail(f'raised {exc!r}')
        self.assertEqual(r['status'], 'invalid', (kw, r['reason']))

    def test_Q9_config_nan_error(self): self.bad(timestamp_error_us=E(float('nan')))
    def test_Q9_config_nan_tolerance(self): self.bad(drift_bound_ppm=D(float('nan')))
    def test_Q9_config_inf_tolerance(self): self.bad(drift_bound_ppm=D(float('inf')))
    def test_Q9_config_string_error(self): self.bad(timestamp_error_us=E('10'))
    def test_Q9_config_bool_error(self): self.bad(timestamp_error_us=E(True))
    def test_Q9_config_negative_max_valid(self):
        self.bad(timestamp_error_us=E(-1)); self.bad(drift_bound_ppm=D(-5)); self.bad(exclusion=X(500, -1))
    def test_Q9_config_huge_tolerance(self):
        self.bad(timestamp_error_us=E(1e12)); self.bad(drift_bound_ppm=D(1e9)); self.bad(exclusion=X(1e300, 10))
    def test_AR08_exclusion_and_bound_shapes(self):
        self.bad(exclusion={'offset_us': 500}); self.bad(exclusion=X(float('nan'), 10))
        self.bad(timestamp_error_us={'value': 10, 'validated': 'yes', 'provenance': 'x'})
        self.bad(timestamp_error_us={'value': 10, 'validated': False, 'provenance': ''})
        self.bad(timestamp_error_us={'value': 10, 'validated': False, 'provenance': 'x', 'extra': 1})

    def test_Q9_boolean_timestamps(self):
        t = [dict(x) for x in self.a]; t[0]['t_us'] = False; t[1]['t_us'] = True
        self.assertEqual(run(t, self.b, x=X(500, 4000))['status'], 'invalid')

    def test_Q9_megabyte_fingerprints(self):
        big = [o(i * 10_000, 'x' * (MAX_FINGERPRINT_LEN + 1) + str(i)) for i in range(3)]
        self.assertEqual(run(big, big, x=X(0, 4000))['status'], 'invalid')

    def test_Q9_missing_field(self):
        self.assertEqual(run([o(0, 'a'), {'t_us': 5}], self.b)['status'], 'invalid')

    def test_Q9_wrong_type(self):
        self.assertEqual(run('notalist', self.b)['status'], 'invalid')
        self.assertEqual(run(self.a, None)['status'], 'invalid')


class Q10_Properties(unittest.TestCase):
    def test_Q10_property_valid_implies_correct_mixed_streams(self):
        rng = random.Random(7); accepted = 0
        for trial in range(1500):
            e, truth, P = 10, rng.randint(-200_000, 200_000), 15_910
            n, cyc = rng.randint(20, 80), rng.choice([4, 8, 16, 32])
            tx = [(i * P, f'p{i % cyc}' if rng.random() < .7 else f'u{trial}-{i}') for i in range(n)]
            s2 = rng.randint(0, n // 2)
            a = [o(t + rng.randint(-e, e), f) for t, f in tx if rng.random() > .3]
            b = [o(t + truth + rng.randint(-e, e), f) for k, (t, f) in enumerate(tx) if k >= s2 and rng.random() > .3]
            for x in (None, X(truth + rng.randint(-2000, 2000), 7000)):
                r = run(a, b, e, x)
                if r['status'] in ACCEPTED:
                    accepted += 1; self.assertTrue(covers(r, truth), (trial, r['offset_us'], truth))
                if x is None:
                    self.assertNotIn(r['status'], ACCEPTED)            # no exclusion evidence: never accepted
        self.assertGreater(accepted, 100)

    def test_AR11_rolling_window_bounded_and_engine_cap_explained(self):
        r = DA.Rolling(size=64)
        for i in range(500): r.add({'epoch': 1}, {'class': 'bind_a0', 't_us': i * 15919, 'address': 'a', 'payload': 'b'})
        self.assertEqual(len(r.recs), 64); self.assertEqual(r.recs[-1]['t_us'], 499 * 15919)
        big = [o(i, 'x') for i in range(MAX_OBSERVATIONS + 1)]
        res = run(big, big[:5])
        self.assertEqual(res['status'], 'invalid'); self.assertIn('rolling window', res['reason'])
        self.assertGreaterEqual(MAX_OBSERVATIONS, DA.WINDOW)


if __name__ == '__main__':
    unittest.main()
