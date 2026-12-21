#!/usr/bin/env python3
"""Scan the historical HOPDIAG bench logs for SEND-to-SEND deviations (O records) and TIMER2-revolution events.

    python3 historical_overrun_scan.py --tar research/F35_SGF22_FINAL_20261217/raw/f35bridge_tree_20261217.tar.xz --out results/historical_overruns.json

An O record is "O,<log seq>,<slot>,<deviation us>". The core queues at most 4 O records per service call, so its
counts are lower bounds. A revolution event: two adjacent slots whose deviations sum to 32,768 +/- 8 us
(one TIMER2 period, 65,536 ticks at 0.5 us)."""
import argparse, datetime, json, re, tarfile
from pathlib import Path

P = re.compile(r"^(\S+) O,\d+,(\d+),(-?\d+)\*")
T = re.compile(r"^(\d{4}-\d\d-\d\dT[\d:.]+) ")


def scan(lines):
    fw, ts, prev, o, rev, big, final = "", [], None, 0, [], [], {}
    for ln in lines:
        m = T.match(ln)
        if m:
            ts.append(m.group(1))
        if not fw:
            f = re.search(r"fw=([^,*]+)", ln)
            if f:
                fw = f.group(1)
        j = re.search(r"ovr_total=(\d+),txto_total=(\d+)", ln)
        if j:
            final = {"ovr_total": int(j.group(1)), "txto_total": int(j.group(2))}
        m = P.match(ln)
        if not m:
            continue
        s, d = int(m.group(2)), int(m.group(3))
        o += 1
        if abs(d) >= 3000:
            big.append([s, d])
        if prev and prev[0] == s - 1 and abs(prev[1] + d - 32768) <= 8:
            rev.append({"slot": s, "dev_prev": prev[1], "dev": d, "sum": prev[1] + d})
        prev = (s, d)
    f = datetime.datetime.fromisoformat
    mins = round((f(ts[-1]) - f(ts[0])).total_seconds() / 60, 1) if len(ts) > 1 else 0
    return {"fw": fw or "unknown", "minutes": mins, "O_records": o, "abs_dev_ge_3000": big, "timer2_revolution_events": rev, "last_status": final}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--tar", required=True); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    res = {}
    with tarfile.open(a.tar) as t:
        for m in sorted(t.getmembers(), key=lambda m: m.name):
            if re.search(r"raw_\d{8}_\d{6}\.log$", m.name):
                res[m.name] = scan(t.extractfile(m).read().decode("latin-1").splitlines())
    Path(a.out).write_text(json.dumps(res, indent=1) + "\n")
    for k, v in res.items():
        print(f"{Path(k).name} {v['fw']:18} {v['minutes']:6} min  O={v['O_records']:5}  rev={len(v['timer2_revolution_events'])}  {v['last_status']}")


if __name__ == "__main__":
    main()
