#!/usr/bin/env python3
"""Statistical review of the four HOPDIAG 3.3 one-revolution events, correcting for post-hoc window choice.
H0 (independence): an event's occurrence does not depend on the preceding slot's lateness.
 T1  Do all events follow a logged late SEND (an O record in the immediately preceding slot)?  Exact binomial.
 T2  Given they do, is the clustering of those 4 preceding values tighter than chance? Scan statistic by Monte Carlo:
     the observed statistic is the smallest window containing all 4 values (here 3 us, chosen AFTER seeing data);
     the null draws 4 values from all logged positive late-SEND deviations and measures the same statistic.
    python3 iv_stats_33.py --tar <f35bridge_tree tar> --out r.json"""
import argparse, json, random, re, tarfile
from math import comb
from pathlib import Path
ap = argparse.ArgumentParser(); ap.add_argument("--tar", required=True); ap.add_argument("--out", required=True); a = ap.parse_args()
with tarfile.open(a.tar) as t:
    m = [x for x in t.getmembers() if x.name.endswith("raw_20261217_123617.log")][0]
    L = t.extractfile(m).read().decode("latin-1").splitlines()
O = []; W = []
for l in L:
    x = re.search(r" O,\d+,(\d+),(-?\d+)\*", l)
    if x: O.append((int(x.group(1)), int(x.group(2))))
    y = re.search(r" W,\d+,(\d+),", l)
    if y: W.append(int(y.group(1)))
dev = dict(O)
ev = [(s, d) for s, d in O if d > 30000]
slots = (max(W) - min(W) + 1) * 8                           # tours x 8 slots covered by the log
pool = [d for s, d in O if 50 < d < 30000]                  # positive late SENDs (O threshold 50 us)
p_prev = len(O) / slots                                     # chance a given slot carries an O record
k = sum(1 for s, _ in ev if (s - 1) in dev)
t1 = sum(comb(len(ev), i) * p_prev ** i * (1 - p_prev) ** (len(ev) - i) for i in range(k, len(ev) + 1))
prev = sorted(dev[s - 1] for s, _ in ev if (s - 1) in dev)
obs = prev[-1] - prev[0]
rng = random.Random(1); N = 200000
hits = sum(1 for _ in range(N) if (lambda v: v[-1] - v[0])(sorted(rng.sample(pool, len(prev)))) <= obs)
pool7 = [d for s, d in O if 50 < d < 30000 and s % 8 == 7]
hits7 = sum(1 for _ in range(N) if (lambda v: v[-1] - v[0])(sorted(rng.sample(pool7, len(prev)))) <= obs)
pos = [s % 8 for s, _ in ev]
res = {"event_slot_mod8": pos, "T2b_pool_prev_slot_mod8_eq7": len(pool7), "T2b_p_value": hits7 / N,
       "late_323_328_by_slot_mod8": {str(k): sum(1 for s, d in O if 323 <= d <= 328 and s % 8 == k) for k in range(8)},
       "slots_covered": slots, "O_records": len(O), "events": len(ev), "events_with_logged_late_previous_SEND": k,
       "T1_p_value_exact": t1, "previous_values": prev, "observed_spread_us": obs,
       "T2_pool_size": len(pool), "T2_p_value_monte_carlo": hits / N, "T2_draws": N,
       "notes": ["T1 is not post hoc: 'previous slot late' was not used to select the events",
                 "T2 uses the spread of the four values, so no window was chosen; the earlier 323-328 band (p 7e-4) was post hoc",
                 "Both tests assume independent events; 4 events is a small sample",
                 "T2b conditions on the deterministic structure: ~325 us late SENDs cluster at slot_abs%8==7, so the tight band partly reflects a deterministic per-tour lateness, not only the race window"]}
Path(a.out).write_text(json.dumps(res, indent=1) + "\n"); print(json.dumps(res, indent=1))
