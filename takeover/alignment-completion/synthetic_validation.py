#!/usr/bin/env python3
"""Synthetic validation of the corrected candidate on two-receiver streams re-sampled from A048.

    python3 takeover/alignment-completion/synthetic_validation.py [--trials N] [--json OUT]

Each trial: two receivers re-sample the preserved A048 frames (A0 run, ACK, A0, A1 run, confirmation) with
independent loss, +-5 us white noise, optional receiver-side slow wander (H-RX: +-90 us sinusoid per receiver with a
random phase) and a random true offset of up to +-2 s. Reported per loss rate: status counts, accepted results whose
interval misses the truth (must be 0), and the median stated uncertainty. Software ground truth only."""
import argparse, json, math, random, statistics as st, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'hopdiag-ng/host/capture_ng'))
from frames import decode_line   # noqa: E402
import dual_alignment as DA       # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument('--trials', type=int, default=500); ap.add_argument('--json')
A = ap.parse_args()
recs = [decode_line(l) for l in (ROOT / 'hopdiag-ng/tests/fixtures/c1_hw_20261219/P51-R2-20261220-105630/captures/'
                                        'A048.lines').read_text().splitlines() if l.startswith('@raw')]
rows = []
for wander in (False, True):
    for loss in (0.0, 0.1, 0.29, 0.5):
        rng = random.Random(int(loss * 100) + (1000 if wander else 0))
        stat, miss, unc = {}, 0, []
        for _ in range(A.trials):
            truth = rng.randint(-2_000_000, 2_000_000)
            def rx(off):
                ph = rng.random() * 6.3
                return [{**r, 't_us': r['t_us'] + off + rng.randint(-5, 5) +
                         (int(90 * math.sin(r['t_us'] / 1e6 + ph)) if wander else 0)}
                        for r in recs if rng.random() >= loss]
            res = DA.compute(rx(0), rx(truth))
            stat[res['status']] = stat.get(res['status'], 0) + 1
            if res['status'] in ('valid', 'conditional'):
                unc.append(res['offset_uncertainty_us'])
                if abs(res['offset_us'] - truth) > res['offset_uncertainty_us']: miss += 1
        rows.append(dict(receiver_side_wander_us=90 if wander else 0, loss=loss, trials=A.trials, statuses=stat,
                         accepted_intervals_missing_truth=miss,
                         median_uncertainty_us=round(st.median(unc), 1) if unc else None))
        print(rows[-1])
out = dict(source='A048 re-sampled into two simulated receivers', bounds={'timestamp_error_us': DA.TIMESTAMP_ERROR,
           'drift_bound_ppm': DA.DRIFT_BOUND}, rows=rows,
           note='software ground truth; no status can be valid because no bound is validated')
if A.json: Path(A.json).write_text(json.dumps(out, indent=1))
