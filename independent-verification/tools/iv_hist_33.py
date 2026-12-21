#!/usr/bin/env python3
"""Discriminating reanalysis of the HOPDIAG 3.3 one-revolution events (raw_20261217_123617.log).
Tests three predictions that separate a lost TIMER2 compare in MULTI's 16-bit deadline scheduler from alternatives:
  P1  timeline: after a lost revolution the 16-bit schedule continues shifted by 65,536 ticks (no catch-up burst),
      so the tour containing the event is ~32.4 ms long and the following tours are normal (W-record tour starts);
  P2  precondition: the race needs the deadline to land within ~1 tick of the compare update, a precise timing
      coincidence, so events should follow a narrow band of preceding lateness, not be spread like random stalls;
  P3  rate: events / opportunities in that band.
    python3 iv_hist_33.py --tar research/F35_SGF22_FINAL_20261217/raw/f35bridge_tree_20261217.tar.xz --out r.json"""
import argparse, collections, json, re, tarfile
from pathlib import Path
ap = argparse.ArgumentParser(); ap.add_argument("--tar", required=True); ap.add_argument("--out", required=True); a = ap.parse_args()
with tarfile.open(a.tar) as t:
    m = [x for x in t.getmembers() if x.name.endswith("raw_20261217_123617.log")][0]
    lines = t.extractfile(m).read().decode("latin-1").splitlines()
O, W = [], []
for l in lines:
    x = re.search(r" O,\d+,(\d+),(-?\d+)\*", l)
    if x: O.append((int(x.group(1)), int(x.group(2))))
    y = re.search(r" W,\d+,(\d+),(?:[^,]*,){7}(\d+),", l)
    if y: W.append((int(y.group(1)), int(y.group(2))))
nxt = dict(O)
events = [(s, d) for s, d in O if d > 30000]
tours = dict(W)
ts = sorted(W); dur = [(ts[i][0], ts[i + 1][1] - ts[i][1]) for i in range(len(ts) - 1)]
p1 = [(k, du) for k, du in dur if 60000 < du < 70000]
band = collections.Counter()
def bucket(d): return 6 * (d // 6)
prev = {s: nxt.get(s - 1) for s, _ in events}
cands = [(s, d) for s, d in O if 300 <= d <= 350]
res = {"events": [{"slot": s, "dev": d, "prev_dev": prev[s]} for s, d in events],
       "P1_long_tours_us": [du for _, du in p1], "P1_normal_tour_us": collections.Counter(du for _, du in dur).most_common(2),
       "P1_short_tours_after_events (catch-up would show tours < 20 ms)": sum(1 for k, du in dur if du < 20000),
       "P2_late_sends_300_350": len(cands), "P2_late_sends_323_328": sum(1 for _, d in O if 323 <= d <= 328),
       "P2_events_preceded_by_323_328": sum(1 for s, _ in events if prev[s] is not None and 323 <= prev[s] <= 328),
       "P2_chance_all_in_band_if_independent": (sum(1 for _, d in O if 323 <= d <= 328) / max(1, len(cands))) ** len(events),
       "P3_rate_in_band": len(events) / max(1, sum(1 for _, d in O if 323 <= d <= 328))}
Path(a.out).write_text(json.dumps(res, indent=1) + "\n"); print(json.dumps(res, indent=1))
