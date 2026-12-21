"""SGF22 bind phase-order alias exclusion (bind_alignment.py) and the live-experiment glue (dual_alignment.py).

Two-receiver streams are SIMULATED from the preserved A048 capture: one hardware stream, re-sampled with independent
loss and timestamp noise per receiver and a known offset. This tests the logic; it is not a two-receiver measurement.
The historical negative control is kept: A048 A0 frames alone never align (AR-10)."""
import random, sys, unittest
from pathlib import Path
HOST = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HOST / 'capture_ng'))
from frames import decode_line                    # noqa: E402
from bind_alignment import resolve                 # noqa: E402
import dual_alignment as DA                         # noqa: E402

A048 = HOST.parent / 'tests/fixtures/c1_hw_20261219/P51-R2-20261220-105630/captures/A048.lines'
RECS = [decode_line(l) for l in A048.read_text().splitlines() if l.startswith('@raw')]
ACCEPTED = ('valid', 'conditional')


def receiver(rng, truth=0, loss=.29, keep=(), drop=(), noise=5):
    out = []
    for i, r in enumerate(RECS):
        if i in drop or (i not in keep and rng.random() < loss):
            continue
        out.append({**r, 't_us': r['t_us'] + truth + rng.randint(-noise, noise)})
    return out


IDX_A1 = [i for i, r in enumerate(RECS) if r['class'] == 'bind_a1']
IDX_A0 = [i for i, r in enumerate(RECS) if r['class'] == 'bind_a0']
LAST_A0, FIRST_A1 = max(i for i in IDX_A0 if i < IDX_A1[0]), IDX_A1[0]


class PhaseOrder(unittest.TestCase):
    def test_A048_A0_only_never_aligns(self):
        """historical negative control: the repeated A0 stream alone (Codex's 900/900/870 replay) stays ambiguous"""
        a0 = [r for r in RECS if r['class'] == 'bind_a0']
        res = DA.compute(a0, [dict(r) for r in a0])
        self.assertEqual(res['status'], 'ambiguous'); self.assertIsNone(res['offset_us'])
        self.assertFalse(res['authorises_automatic_action'])
        self.assertEqual(res['alias_exclusion']['status'], 'insufficient_evidence')

    def test_boundary_on_adjacent_slots_resolves_slot_shift(self):
        rng = random.Random(3)
        for truth in (0, 123_456, -987_654, 7_959):
            r1 = receiver(rng, 0, keep=(LAST_A0, FIRST_A1)); r2 = receiver(rng, truth, keep=(LAST_A0, FIRST_A1))
            b = resolve(r1, r2, timestamp_error_us=DA.TIMESTAMP_ERROR['value'])
            self.assertEqual(b['status'], 'resolved', b.get('reason'))
            res = DA.compute(r1, r2)
            self.assertEqual(res['status'], 'conditional', res['reason'])
            self.assertLessEqual(abs(res['offset_us'] - truth), res['offset_uncertainty_us'])
            self.assertFalse(res['authorises_automatic_action'])
            self.assertTrue(res['transmission_identity']['established'])
            self.assertIn('phase order', res['transmission_identity']['basis'])

    def test_lost_boundary_frame_leaves_feasible_set(self):
        rng = random.Random(4)
        r1 = receiver(rng, 0, keep=(FIRST_A1,), drop=(LAST_A0,)); r2 = receiver(rng, 5_000, keep=(LAST_A0, FIRST_A1))
        b = resolve(r1, r2, timestamp_error_us=100)
        self.assertEqual(b['status'], 'ambiguous'); self.assertGreaterEqual(len(b['feasible_slot_shifts']), 2)
        self.assertNotIn(DA.compute(r1, r2)['status'], ACCEPTED)

    def test_no_transition_observed(self):
        rng = random.Random(5)
        r1 = [r for r in receiver(rng) if r['class'] == 'bind_a0']; r2 = receiver(rng, 100)
        self.assertEqual(resolve(r1, r2, timestamp_error_us=100)['status'], 'insufficient_evidence')

    def test_A0_after_A1_is_refused(self):
        rng = random.Random(6)
        r1 = receiver(rng, keep=(LAST_A0, FIRST_A1)); r2 = receiver(rng, 100, keep=(LAST_A0, FIRST_A1))
        r2 = sorted(r2 + [{**r2[-1], 't_us': r2[-1]['t_us'] + 15_919, 'class': 'bind_a0'}], key=lambda r: r['t_us'])
        b = resolve(r1, r2, timestamp_error_us=100)
        self.assertEqual(b['status'], 'insufficient_evidence'); self.assertIn('follows an A1', b['reason'])

    def test_property_never_wrong_under_random_loss(self):
        """over many independent-loss replays: accepted results always contain the truth; how often each status
        occurs is reported, not asserted (it depends on loss at the boundary)"""
        rng = random.Random(7); seen = {}
        for _ in range(150):
            truth = rng.randint(-2_000_000, 2_000_000)
            r1, r2 = receiver(rng), receiver(rng, truth)
            res = DA.compute(r1, r2)
            seen[res['status']] = seen.get(res['status'], 0) + 1
            if res['status'] in ACCEPTED:
                self.assertLessEqual(abs(res['offset_us'] - truth), res['offset_uncertainty_us'])
        self.assertIn('conditional', seen); self.assertIn('ambiguous', seen)
        self.assertNotIn('valid', seen)                   # no validated bound exists

    def test_receiver_side_wander_is_covered_by_the_declared_bound(self):
        """H-RX: each receiver adds its own +-90 us slow wander; the 100 us declared error still contains the truth"""
        rng = random.Random(8)
        r1 = receiver(rng, keep=(LAST_A0, FIRST_A1)); r2 = receiver(rng, 40_000, keep=(LAST_A0, FIRST_A1))
        import math
        r2 = [{**r, 't_us': r['t_us'] + int(90 * math.sin(r['t_us'] / 1e6))} for r in r2]
        res = DA.compute(r1, r2)
        if res['status'] in ACCEPTED:
            self.assertLessEqual(abs(res['offset_us'] - 40_000), res['offset_uncertainty_us'] + 90)
        self.assertNotEqual(res['status'], 'valid')


class Glue(unittest.TestCase):
    def test_from_segment_refuses_epoch_change(self):
        fr = [{'epoch': 1, 'dev_us': 1, 'text': '@raw 1 28 00'}, {'epoch': 2, 'dev_us': 2, 'text': '@raw 2 28 00'}]
        res = DA.post_hoc(fr, fr[:1])
        self.assertEqual(res['status'], 'invalid'); self.assertIn('epoch', res['reason'])

    def test_host_diagnostic_never_feeds_alignment(self):
        src = (HOST / 'capture_ng/dual_alignment.py').read_text()
        self.assertNotIn('exclusion=host', src)
        lines = [l for l in A048.read_text().splitlines() if l.startswith('@raw')][:200]
        fr = [{'epoch': 1, 'dev_us': int(l.split()[1]), 'host_t': int(l.split()[1]) / 1e6 + .03, 'text': l} for l in lines]
        d = DA.host_coarse_diagnostic(fr, fr)
        self.assertEqual(d['status'], 'diagnostic'); self.assertIn('diagnostic only', d['use'])
        self.assertIn('required_differential_min_delay_us', d)


if __name__ == '__main__':
    unittest.main()
