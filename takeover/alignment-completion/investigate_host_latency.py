#!/usr/bin/env python3
"""What the preserved single-receiver transcripts say about host receipt timing (requirement 2 of the 15:42 brief).

    python3 takeover/alignment-completion/investigate_host_latency.py [--json OUT]

For every hardware transcript `<utc> <host_monotonic_s> < @raw <dev_us> <ch> <hex>` in hopdiag-ng/tests/fixtures/
c1_hw_20261219/*/transcript.log:
  * host clock resolution (distinct sub-second digits);
  * delay = host_receive - device time, after unwrapping and removing the relative clock rate (least squares through
    1-s window minima, capture_ng/clock.ClockMap); reported as excess over the lower envelope;
  * envelope stability: scatter of the 1-s window minima around the fitted line (this is what a coarse map relies on);
  * batching: lines sharing one host timestamp / host gaps much shorter than device gaps (USB/OS buffering);
  * stalls: largest excess delays.
What it cannot give (stated in every output): the constant minimum delay of each receiver, and therefore the
DIFFERENTIAL latency between two receivers. No two-receiver transcript exists in the repository."""
import argparse, json, statistics as st, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'hopdiag-ng/host/capture_ng'))
from clock import unwrap, ClockMap      # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument('--json'); A = ap.parse_args()


def q(v, p): v = sorted(v); return v[min(len(v) - 1, int(p * len(v)))]


out = []
for tr in sorted((ROOT / 'hopdiag-ng/tests/fixtures/c1_hw_20261219').glob('*/transcript.log')):
    pts = []
    for line in tr.read_text(errors='replace').splitlines():
        w = line.split()
        if len(w) >= 5 and w[2] == '<' and w[3] == '@raw':
            try: pts.append((int(w[4]), float(w[1])))
            except ValueError: pass
    if len(pts) < 100: continue
    dev = unwrap(pts)
    host = [h for _, h in pts]
    cm = ClockMap(list(zip(dev, host)), window_s=1.0)
    exc = [(h - cm.host_of(d)) * 1e6 for d, h in zip(dev, host)]           # us above the fitted envelope
    mins = [(y - (cm.a + cm.b * x)) * 1e6 for x, y in cm.minima]           # window minima around the line
    same = sum(1 for a, b in zip(host, host[1:]) if b == a)
    steps = sorted({round((b - a) * 1e6) for a, b in zip(host, host[1:]) if b > a})
    dgap = [b - a for a, b in zip(dev, dev[1:])]; hgap = [(b - a) * 1e6 for a, b in zip(host, host[1:])]
    batched = sum(1 for d, h in zip(dgap, hgap) if d > 2000 and h < d / 4)
    out.append(dict(
        transcript=str(tr.relative_to(ROOT)), raw_lines=len(pts), span_s=round((dev[-1] - dev[0]) / 1e6, 1),
        host_clock_smallest_positive_steps_us=steps[:6],
        rate_ppm_device_vs_host=round(cm.b * 1e6, 2),
        envelope_window_minima=len(mins),
        envelope_minima_scatter_us={'p5': round(q(mins, .05)), 'p50': round(q(mins, .5)), 'p95': round(q(mins, .95)),
                                    'min': round(min(mins)), 'max': round(max(mins))},
        excess_delay_us={'p50': round(q(exc, .5)), 'p90': round(q(exc, .9)), 'p99': round(q(exc, .99)),
                         'max': round(max(exc))},
        lines_sharing_previous_host_time=same,
        batched_lines=batched))
summary = {
    'question': 'host receipt timing as an independent coarse reference (differential USB latency, buffering, OS '
                'scheduling, firmware polling, correlated delays)',
    'transcripts': out,
    'cannot_establish': ['the constant minimum transport delay of any receiver (unobservable from one clock pair)',
                         'the DIFFERENTIAL minimum delay of two receivers (no simultaneous two-receiver transcript exists)',
                         'whether two readers on one host share stalls (correlation) - needs a two-receiver session'],
    'note': 'single-receiver evidence; bounds the VARIATION of the envelope, not its constant part'}
print(json.dumps(summary, indent=1))
if A.json: Path(A.json).write_text(json.dumps(summary, indent=1))
