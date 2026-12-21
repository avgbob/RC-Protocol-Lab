"""Engine unit tests for hdng-alignment/2.

The 14 cases of Codex's hdng-alignment/1 suite (483d9e2) are kept, ported to the v2 interface, under the same names.
Where v2 deliberately returns a different status the test says why (see takeover/alignment-completion/CORRECTIONS.md):
  * without alias-exclusion evidence a single consistent offset is `ambiguous` (AR-01);
  * with exclusion evidence the result is `conditional` while any bound is unvalidated, `valid` only when every input
    is marked validated.
Regression tests for the independent findings are in test_alignment_regressions.py."""
import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'capture_ng'))
from alignment import align, offset_at, freshness

E = lambda v=10, ok=False: {'value': v, 'validated': ok, 'provenance': 'unit test'}
D = lambda v=200, ok=False: {'value': v, 'validated': ok, 'provenance': 'unit test'}
X = lambda c=500, hw=4000, ok=False: {'offset_us': c, 'half_width_us': hw, 'validated': ok,
                                     'provenance': 'unit test', 'basis': 'synthetic ground truth'}


def run(a, b, e=None, d=None, x=None, **kw):
    return align(a, b, timestamp_error_us=e or E(), drift_bound_ppm=d or D(), exclusion=x, **kw)


class AlignmentTest(unittest.TestCase):
    def rows(self, n=8, shift=500):
        a = [{'t_us': i * 10000, 'fingerprint': f'id-{i}'} for i in range(n)]
        b = [{'t_us': x['t_us'] + shift, 'fingerprint': x['fingerprint']} for x in a]
        return a, b

    def test_unique_offset_and_no_drift_claim(self):
        a, b = self.rows(); r = run(a, b, x=X())
        self.assertEqual(r['status'], 'conditional'); self.assertEqual(r['offset_us'], 500)
        self.assertIsNone(r['drift_ppm']); self.assertEqual(r['anchor_count'], 8)
        self.assertEqual(r['drift']['status'], 'unavailable')
        v = run(a, b, e=E(ok=True), d=D(ok=True), x=X(ok=True))
        self.assertEqual(v['status'], 'valid')
        self.assertEqual(run(a, b)['status'], 'ambiguous')          # AR-01: no exclusion evidence

    def test_repeated_payloads_are_ambiguous(self):
        a, b = self.rows()
        for x in a + b: x['fingerprint'] = 'periodic'
        self.assertEqual(run(a, b)['status'], 'ambiguous')
        self.assertEqual(run(a, b, x=X(hw=8000))['status'], 'ambiguous')   # repeat inside the window

    def test_loss_and_independent_tails(self):
        a, b = self.rows(); b.pop(2); a.pop(5)
        self.assertEqual(run(a, b, x=X())['offset_us'], 500)

    def test_too_few(self):
        a, b = self.rows(2); self.assertEqual(run(a, b, x=X())['status'], 'insufficient_evidence')

    def test_conflicting_offsets(self):
        a, b = self.rows(); b[4]['t_us'] += 500
        self.assertEqual(run(a, b, x=X())['status'], 'ambiguous')

    def test_no_overlap(self):
        a, b = self.rows(); b = [{**x, 'fingerprint': 'other-' + x['fingerprint']} for x in b]
        self.assertEqual(run(a, b, x=X())['status'], 'insufficient_evidence')

    def test_malformed(self):
        a, b = self.rows(); a[1]['t_us'] = a[0]['t_us']
        self.assertEqual(run(a, b, x=X())['status'], 'invalid')

    def test_competing_periodic_offset_overrides_unique_anchor_fit(self):
        a, b = self.rows(3)
        for i in range(4):
            a.append({'t_us': 100000 + i * 10000, 'fingerprint': 'repeat'})
            b.append({'t_us': 100500 + i * 10000, 'fingerprint': 'repeat'})
        r = run(a, b)
        self.assertEqual(r['status'], 'ambiguous'); self.assertGreater(len(r['competing_candidates']), 1)

    def test_bounded_validity_does_not_claim_long_extrapolation(self):
        a, b = self.rows(); r = run(a, b, x=X())
        lo, hi = r['validity_interval_us']
        self.assertEqual([lo, hi], [0, 70000]); self.assertIsNone(r['drift_ppm'])
        self.assertEqual(offset_at(r, 30_000_000)['status'], 'stale')
        self.assertEqual(offset_at(r, 35_000)['offset_us'], 500)

    def test_duplicate_fingerprint_without_unique_anchors(self):
        a, b = self.rows(6)
        for x in a + b: x['fingerprint'] = 'same'
        self.assertEqual(run(a, b)['status'], 'ambiguous')

    def test_positive_and_negative_drift_are_not_silently_fitted(self):
        for drift in (-200, 200):        # 200 us per 10 ms = 2 % relative rate, far beyond the declared bound
            a, b = self.rows()
            for i, x in enumerate(b): x['t_us'] += i * drift
            self.assertIn(run(a, b, x=X())['status'], ('invalid', 'ambiguous'))

    def test_burst_loss_and_partial_overlap(self):
        a, b = self.rows(12); a = a[3:]; b = b[:5] + b[9:]
        self.assertEqual(run(a, b, x=X())['offset_us'], 500)

    def test_clock_reset_and_wrap_are_invalid(self):
        a, b = self.rows(); b[4]['t_us'] = -1
        self.assertEqual(run(a, b, x=X())['status'], 'invalid')

    def test_quantization_bound(self):
        a, b = self.rows()
        for i, x in enumerate(b): x['t_us'] += (-1 if i % 2 else 1) * 3
        self.assertEqual(run(a, b, e=E(5), x=X())['status'], 'conditional')

    def test_freshness_marks_stale(self):
        a, b = self.rows(); r = run(a, b, x=X())
        self.assertEqual(freshness(r, 70_000 + 2_000_001, 2_000_000)['status'], 'stale')
        self.assertEqual(freshness(r, 70_000 + 10, 2_000_000)['status'], 'conditional')


if __name__ == '__main__':
    unittest.main()
