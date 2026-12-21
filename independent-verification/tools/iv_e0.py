#!/usr/bin/env python3
"""E-0: TIMER2 wrap signature (one extra 32,768 us) in the V13 P-51 diagnostic export, per run and per phase.
Reads the exact usb.raw byte streams (checksums verified), never the summaries.
    python3 iv_e0.py --zip P51-Diagnostic-Export-20261221_093358.zip --out e0.json"""
import argparse, json, statistics, zipfile
from pathlib import Path


def lines(raw):
    out, bad = [], 0
    for l in raw.decode("latin-1").splitlines():
        l = l.strip()
        if not l.startswith("P,"): continue
        body, _, ck = l.rpartition("*"); x = 0
        for c in body.encode("latin-1"): x ^= c
        if ck.upper() != f"{x:02X}": bad += 1; continue
        f = body.split(","); out.append((int(f[1]), int(f[2]), f[3], f[4:]))
    return out, bad


def intervals(recs, events):
    t = [r[1] for r in recs if r[2] in events]
    return [(b - a) & 0xFFFFFFFF for a, b in zip(t, t[1:])]


def analyse(recs):
    res = {}
    # A1 burst: consecutive A1_SEND within one handoff (break on FLIGHT_START / ACK)
    bursts, cur = [], []
    for r in recs:
        if r[2] == "A1_SEND": cur.append(r[1])
        elif r[2] in ("FLIGHT_START", "ACK_EMPTY", "IDENT") and cur: bursts.append(cur); cur = []
    if cur: bursts.append(cur)
    a1 = [(b - a) & 0xFFFFFFFF for bb in bursts for a, b in zip(bb, bb[1:])]
    a0 = intervals(recs, {"A0_LISTEN"})
    for name, iv in (("A1_SEND", a1), ("A0_LISTEN", a0)):
        if not iv: res[name] = {"intervals": 0}; continue
        med = statistics.median(iv)
        res[name] = {"intervals": len(iv), "median_us": med, "min": min(iv), "max": max(iv),
                     "one_period_late": sum(1 for x in iv if abs(x - med - 32768) <= 300),
                     "other_outliers": sorted(x for x in iv if abs(x - med) > 300 and abs(x - med - 32768) > 300)[:10]}
    return res


ap = argparse.ArgumentParser(); ap.add_argument("--zip", required=True); ap.add_argument("--out", required=True); a = ap.parse_args()
z = zipfile.ZipFile(a.zip); out = {}
for n in sorted(x for x in z.namelist() if x.endswith("usb.raw")):
    d = n.rsplit("/", 2)[1]
    recs, bad = lines(z.read(n))
    summ = json.loads(z.read(n.replace("usb.raw", "summary.json")))
    obs = z.read(n.replace("usb.raw", "aircraft_observations.txt")).decode("latin-1").strip()
    out[d] = {"variant_logged": summ.get("variant"), "identity": summ.get("identity_hex"), "records": len(recs), "bad_lines": bad,
              "observation": obs, "op_replies": sum(1 for r in recs if r[2] == "OP_REPLY"), **analyse(recs)}
Path(a.out).write_text(json.dumps(out, indent=1) + "\n")
for k, v in out.items():
    print(k, v["variant_logged"], v["identity"], "rec", v["records"], "bad", v["bad_lines"], "OP", v["op_replies"],
          "A1", {x: v["A1_SEND"].get(x) for x in ("intervals", "median_us", "one_period_late", "other_outliers")},
          "A0", {x: v["A0_LISTEN"].get(x) for x in ("intervals", "median_us", "one_period_late", "other_outliers")})
