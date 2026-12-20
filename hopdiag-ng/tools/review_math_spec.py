#!/usr/bin/env python3
"""Runs the inputs of Grok's mathematical-specification reference tests (research/hopdiag-independent-audit @ 0c3a311,
math_spec_reference/test_math_spec_reference.py) against the CURRENT HOPDIAG-NG implementation, where our interfaces
allow, and records what our code does. It changes nothing and integrates nothing: a review aid.

  python3 tools/review_math_spec.py <path to math_spec_reference> [--out results.json]

Every input is emulator/simulated (Grok's generators). No sealed acceptance material is read."""
import json
import os
import random
import sys

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REF = sys.argv[1]
sys.path.insert(0, REF)
for d in ("passive", "hypotheses", "instruments"):
    sys.path.insert(0, os.path.join(H, "host", d))
import period_inference as P  # noqa: E402  (reference, for its input generators only)
import test_math_spec_reference as RT  # noqa: E402
import engine as EN  # noqa: E402
import hyp  # noqa: E402

out = {}


def rec(tid, ours, spec, verdict, note=""):
    out[tid] = {"ours": ours, "spec": spec, "verdict": verdict, "note": note}


def period(times):
    est, runs = EN.Engine.period_runs(times)
    return round(est["period_us"], 1) if est else None


# 01 duplicates
base = [10_000 + i * 6000 for i in range(4)]
p = period(sorted(base + base))
rec("01", "period estimate %s from 4 packets printed twice (exact duplicate times are removed first: 4 distinct)" % p,
    "n_distinct 4 < MIN_FRAMES -> UNRESOLVED", "DISCREPANCY" if p is not None else "consistent",
    "blindrf/analysis.period_estimate removes exact duplicates (sorted(set(times))) but has no MIN_FRAMES gate on the distinct count")
# 03 genuine wrap
W = P.WRAP_US
t = W - 3000
p = period([t - 6000, t, 3000])
rec("03", "estimate %s (the wrap starts a new run; 2 intervals lost)" % p, "wrap accepted, intervals 6000/6000",
    "PARTIAL (conservative)", "no interval is invented, but a genuine wrap discards data")
# 04 backward jump: engine path vs import path
p = period([1_000_000, 1_006_000, 1_002_000, 1_008_000])
rec("04", "engine: backward step starts a new run (estimate %s); import path (flow.blind L148) masks dt with & 0xFFFFFFFF "
          "and can put 4,294,963,296 us into the MEASURED 'intervals' finding" % p,
    "no interval across a backward jump; none >= 2^31 us (AC-M2)", "DISCREPANCY (import path)")
# 05, 06 lattice
for tid, args, truth in (("05", (6000, [9], 9, 300, 0.4, 8, 80, 5), 6000), ("06", (3000, [4], 4, 400, 0.3, 5, 0, 9), 3000)):
    t_pkt, hop, dw, n, miss, jit, ppm, seed = args
    rs = RT.hop_dwell_records(t_pkt, hop, dw, n, miss=miss, jitter=jit, ppm=ppm, seed=seed)
    times = [r.t_raw_us for r in rs]
    est, _ = EN.Engine.period_runs(times)
    pe = est and est["period_us"]
    se = est and est.get("se_us")
    ok = bool(est) and abs(pe - truth) <= 0.01 * truth
    rec(tid, "period %s us, standard error %s" % (pe and round(pe, 2), se and round(se, 2)), "lattice interval contains %d" % truth,
        "consistent (point estimate)" if ok else "DISCREPANCY", "no interval or significance is reported")
# 07 Poisson
rng = random.Random(11)
ivs = [300 + int(rng.expovariate(1 / 9000.0)) for _ in range(80)]
times = [1000]
for d in ivs:
    times.append(times[-1] + d)
est, _ = EN.Engine.period_runs(times)
rec("07", "estimate returned: %s us" % (round(est["period_us"]) if est else None), "UNRESOLVED (no significant lattice)",
    "DISCREPANCY" if est else "consistent", "no significance test: random arrivals still yield a 'period'")


def O(v, frm="capture"):
    return {"values": v, "from": frm, "evidence": ["x"], "note": None}


# 13 plain nRF24 CRC vs XN297 entries
xn = [p for p in hyp.protocols() if "XN297" in json.dumps(hyp.predictions(p).get("check", ([], None))[0])]
r13 = {}
for p in xn:
    r13.setdefault(str(hyp._compare("check", O(["crc16_0x1021@0xFFFF"]), hyp.predictions(p)["check"][0])), []).append(p["protocol_name"])
rec("13", "plain nRF24 CRC (0x1021, init 0xFFFF) against %d XN297-check entries: %s" % (
    len(xn), {k: (len(v) if len(v) > 3 else v) for k, v in r13.items()}),
    "XN297 families excluded (contradiction)", "DISCREPANCY (never excluded)" if "contradiction" not in r13 else "check",
    "an entry that also cites the nRF24 hardware CRC is supported; the rest stay neutral")
# 14 no whitening
unscr = [p for p in hyp.protocols() if "XN297_UNSCRAMBLED" in hyp.predictions(p).get("whitening", ([], None))[0]]
r14 = {hyp._compare("whitening", O(["NONE"]), hyp.predictions(p)["whitening"][0]) for p in unscr}
rec("14", "observed NONE against %d entries citing XN297_UNSCRAMBLED: %s" % (len(unscr), sorted(map(str, r14))),
    "never a support", "DISCREPANCY" if "support" in r14 else "consistent")
# 15 polynomial only
r15 = {hyp._compare("check", O(["crc16_0x1021"]), hyp.predictions(p)["check"][0]) for p in xn}
rec("15", "polynomial only: %s" % sorted(map(str, r15)), "family ambiguous", "consistent" if r15 <= {None} else "DISCREPANCY")
# 19 Redpine bit rate
rp = next(p for p in hyp.protocols() if p["protocol_name"] == "Redpine")
cited = hyp.predictions(rp)["bitrate"][0]
r19a = hyp._compare("bitrate", O([250000]), cited)
r19b = hyp._compare("bitrate", O([250800]), cited)
rec("19", "Redpine cites %s; observed 250000 -> %s; observed 250800 -> %s" % (cited, r19a, r19b),
    "249940 vs ~250000 supports (tolerance max(0.15 %, 150 bit/s)); 0.3 % off contradicts",
    "DISCREPANCY (exact equality)" if r19a != "support" else "consistent")
# 22 / 23 sync words
r22 = hyp._compare("sync_word", O(["dead7d7d"]), ["7d7d"])
r23 = hyp._compare("sync_word", O(["d391d391"]), ["d391"])
rec("22", "dead7d7d vs cited 7d7d -> %s" % r22, "SUFFIX_COLLISION: contradiction", "DISCREPANCY (neutral)" if r22 is None else "check")
rec("23", "d391d391 vs cited d391 -> %s" % r23, "MATCH_REPEATED_SYNC: support (effective bits counted)",
    "DISCREPANCY (neutral)" if r23 is None else "check")
# 24 KF606 channels
kf = next(p for p in hyp.protocols() if p["protocol_name"] == "KF606")
kch = hyp.predictions(kf).get("channels")
r24 = hyp._compare("channels", O([2423, 2426]), kch[0]) if kch else "no channel prediction"
rec("24", "KF606 cites channels %s; observed 2423/2426 MHz -> %s" % (kch and kch[0], r24),
    "per-TX-ID channels: not contradicted", "DISCREPANCY" if r24 == "contradiction" else "consistent")
# 25 leave-one-out with best-case observations built from each entry's own cited values
FRAMING = hyp.FRAMING_BLOCK
allp = hyp.protocols()
false_open, named_closed, names, opennames = 0, 0, [], []
orig = hyp.protocols
for e in allp:
    pr = hyp.predictions(e)
    obs = {}
    for k, (vals, _src) in pr.items():
        if not vals:
            continue
        o = O([vals[0]])
        o["block"] = "framing" if k in FRAMING else k
        if k == "check":
            mech = vals[0]
            poly = next((pp for pp, ms in hyp.CHECK_MAP.items() if mech in ms), None)
            init = hyp.CHECK_INIT.get(mech)
            if not poly:
                continue
            o["values"] = [poly + ("@" + init if init else "")]
        obs[k] = o
    r = hyp.rank(obs)
    if r["named"]:
        named_closed += 1
        names.append((e["protocol_name"], r["leading"]))
    hyp.protocols = lambda e=e: [x for x in allp if x is not e]
    r2 = hyp.rank(obs)
    hyp.protocols = orig
    false_open += bool(r2["named"])
    if r2["named"]:
        opennames.append((e["protocol_name"], r2["leading"]))
rec("25", "best-case observations from each of %d entries: named with the entry in the database %d; with the entry "
          "removed (open set) a protocol was still named %d times" % (len(allp), named_closed, false_open),
    "0 false names in the open set at alpha 0.01, M 10", "DISCREPANCY" if false_open else "consistent",
    "false names in the open set (entry removed -> named instead): %s" % opennames)
for tid, (ours, spec, verdict) in {
    "40": ("undeclared import: RECORDED with the statement that the origin was not declared",
           "IMPORTED_UNVERIFIED + PROVENANCE_UNDECLARED", "DISCREPANCY (vocabulary; same intent)")}.items():
    rec(tid, ours, spec, verdict)

json.dump(out, sys.stdout if "--out" not in sys.argv else open(sys.argv[sys.argv.index("--out") + 1], "w"), indent=1)
print("\n" + "\n".join("%s %-34s %s" % (k, v["verdict"], v["ours"][:110]) for k, v in sorted(out.items())), file=sys.stderr)
