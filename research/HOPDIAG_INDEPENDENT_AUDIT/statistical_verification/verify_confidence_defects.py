#!/usr/bin/env python3
"""Independent verification of the HOPDIAG-NG identification / confidence rules (DEF-02, DEF-21, DEF-22 and the
statistical model behind them).

Read-only: imports hyp.py, flow.py and blindrf/session.py from a hopdiag-ng checkout given with --hopdiag-dir and
never writes into it (bytecode writing is disabled). Python 3 standard library only. Deterministic: every random
draw comes from a seeded random.Random; the report contains no clock time.

Provenance of every fixture here: emulator/simulated (hand-built or generated observations, synthetic dump records,
scripted planner outcomes). Nothing here is hardware-validated or recorded-data replay.

Usage:
  python3 verify_confidence_defects.py --hopdiag-dir PATH/TO/hopdiag-ng [--commit SHA] [--out-dir results]
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import importlib.util
import json
import math
import os
import random
import subprocess
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
VERSION = "hdng-confidence-verification/1"

# ----------------------------------------------------------------------------------------------------- statistics
def _logbinom_pmf(k, n, p):
    if p <= 0.0:
        return 0.0 if k == 0 else -math.inf
    if p >= 1.0:
        return 0.0 if k == n else -math.inf
    return math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1) + k * math.log(p) + (n - k) * math.log1p(-p)


def _cdf(x, n, p):          # P(X <= x)
    if x < 0:
        return 0.0
    if x >= n:
        return 1.0
    return min(1.0, sum(math.exp(_logbinom_pmf(k, n, p)) for k in range(0, x + 1)))


def _bisect(f, lo=0.0, hi=1.0, it=200):
    for _ in range(it):
        mid = (lo + hi) / 2
        if f(mid):
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2


def clopper_pearson(x, n, conf=0.95):
    """exact two-sided interval for a binomial proportion"""
    if n == 0:
        return [0.0, 1.0]
    a = (1 - conf) / 2
    lo = 0.0 if x == 0 else _bisect(lambda p: 1 - _cdf(x - 1, n, p) >= a)
    hi = 1.0 if x == n else _bisect(lambda p: _cdf(x, n, p) <= a)
    return [round(lo, 6), round(hi, 6)]


def wilson(x, n, z=1.959964):
    if n == 0:
        return [0.0, 1.0]
    ph = x / n
    d = 1 + z * z / n
    c = (ph + z * z / (2 * n)) / d
    h = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / d
    return [round(max(0.0, c - h), 6), round(min(1.0, c + h), 6)]


def rate(x, n):
    return {"count": x, "n": n, "rate": round(x / n, 6) if n else None, "clopper_pearson_95": clopper_pearson(x, n), "wilson_95": wilson(x, n)}


def r6(v):
    return float("%.6g" % v) if isinstance(v, float) else v

# ----------------------------------------------------------------------------------------------------- loading
def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


def load_modules(hd):
    host = os.path.join(hd, "host")
    for sub in ("blindrf", "hdcoll", "hypotheses", "imports"):
        p = os.path.join(host, sub)
        if p not in sys.path:
            sys.path.insert(0, p)
    import hyp as HY  # noqa: E402
    import flow as FL  # noqa: E402
    spec = importlib.util.spec_from_file_location("hdng_blindrf_session", os.path.join(host, "blindrf", "session.py"))
    BS = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(BS)
    return HY, FL, BS


def rel(path, base):
    return os.path.relpath(path, base).replace(os.sep, "/")

# ----------------------------------------------------------------------------------------------------- variants of the hyp.py decision
@contextlib.contextmanager
def patched(HY, protos=None, compare=None):
    old_p, old_c = HY.protocols, HY._compare
    try:
        if protos is not None:
            HY.protocols = lambda: protos
        if compare is not None:
            HY._compare = compare
        yield
    finally:
        HY.protocols, HY._compare = old_p, old_c


def summ(r):
    return {"named": bool(r["named"]), "leading": list(r["leading"]), "abstain": bool(r["abstain"]), "consistent": len(r["consistent"])}


def relead(HY, r, clamp=False, m_bonferroni=False):
    """re-applies hyp.rank()'s eligibility rule (hyp.py L299-L320) to a rank() result, optionally with the DEF-22
    clamp and the DEF-02 'm-adjusted' corroboration bound. With both False it must reproduce rank() exactly."""
    S = HY.STRUCTURAL
    key = lambda c: (-len([x for x in c["supports"] if x["feature"] in S]), -len(c["distinctive_supports"]), -len(c["supports"]), c["protocol"])
    elig = []
    for c in r["consistent"]:
        struct = [x["feature"] for x in c["supports"] if x["feature"] in S]
        tool_only = [x for x in c["supports"] if x["feature"] in S and x.get("observed_from") == "tool-interval"]
        if tool_only and len(tool_only) == len(struct):
            ch = next((x for x in c["supports"] if x["feature"] == "channels"), None)
            chance = (len(ch["source_says"]) / 84.0) ** len(ch["observed"]) if ch else 1.0
            if clamp:
                chance = min(1.0, chance)
            if m_bonferroni:
                chance *= max(1, len(tool_only[0]["source_says"]))
            if chance > HY.CHANCE_MAX:
                struct = []
        if len(c["supports"]) >= 2 and c["distinctive_supports"] and struct:
            elig.append(c)
    lead = [c["protocol"] for c in elig if key(c)[:3] == key(elig[0])[:3]] if elig else []
    return {"named": bool(lead), "leading": lead, "abstain": not lead, "consistent": len(r["consistent"])}


def ag_compare_factory(HY):
    orig = HY._compare

    def ag_compare(feature, obs, pred):
        if feature == "sync_word":       # Antigravity DEF-02 fix: exact length required, suffix match -> neutral
            o = next(iter(obs["values"]))
            for q in pred:
                if len(q) == len(o):
                    return "support" if o == q else "contradiction"
            return None
        return orig(feature, obs, pred)
    return ag_compare

# ----------------------------------------------------------------------------------------------------- recommended prototype
BLOCKS = {"bitrate": "PHY", "rf_chip": "PHY", "framing_family": "PHY", "check": "PHY", "whitening": "PHY", "fec": "PHY",
          "payload_bytes": "LEN", "frame_bytes": "LEN", "sync_word": "SYNC", "packet_period_us": "TC", "channels": "TC",
          "bind_channels": "BIND"}
PERIOD_TOL = 0.03
PERIOD_RANGE = (300.0, 30000.0)
W_PERIOD = math.log((1 + PERIOD_TOL) / (1 - PERIOD_TOL)) / math.log(PERIOD_RANGE[1] / PERIOD_RANGE[0])
PARAMS = {"alpha": 0.01, "margin_bans": 2.0, "f_reuse": 1e-3, "period_window_log_uniform": W_PERIOD, "channels_total": 84,
          "channel_tolerance_mhz": 0.6}


def bits_of(hexs):
    return "".join("{:04b}".format(int(c, 16)) for c in hexs)


def min_period_bits(hexs):
    b = bits_of(hexs)
    for p in range(1, len(b) + 1):
        if len(b) % p == 0 and b == b[:p] * (len(b) // p):
            return p
    return len(b)


def rec_sync(o, q):
    """recommended sync comparison: the bits in front of a shorter database word must be what the source predicts
    there (CC2500 preamble 0xAA.. / 0x55.., or the word repeated in 30/32 mode); otherwise not a support"""
    if len(q) > len(o):
        return None
    if not o.endswith(q):
        return "contradiction"
    pre = o[:len(o) - len(q)]
    if pre == "" or set(pre) <= {"a"} or set(pre) <= {"5"} or (q * 8).endswith(o):
        return "support"
    return None


def p_sync(q, f_reuse):
    L = 4 * len(q)
    Leff = min_period_bits(q)
    return max(2.0 ** -Leff, f_reuse), {"bits": L, "effective_bits": Leff}


def recommended(HY, obs, protos, scan="all_84", P=PARAMS):
    obs = norm_obs(obs)
    preds = {p["protocol_name"]: HY.predictions(p) for p in protos}
    names = sorted(preds)

    def cmp(n, k, o):
        pr = preds[n]
        if k not in pr:
            return None
        if k == "sync_word":
            return rec_sync(next(iter(o["values"])), pr[k][0][0])
        return HY._compare(k, o, pr[k][0])
    table = {n: {k: cmp(n, k, o) for k, o in obs.items()} for n in names}
    has = {k: {n for n in names if k in preds[n]} for k in obs}
    sup = {k: {n for n in names if table[n][k] == "support"} for k in obs}
    keff = sum(1 for n in names if any(v is not None for v in table[n].values()))
    rows = []
    for n in names:
        res = table[n]
        if "contradiction" in res.values():
            continue
        s = [k for k, v in res.items() if v == "support"]
        if not s:
            continue
        blocks = {}
        detail = {}
        for k in s:
            emp = (1 + len(sup[k] - {n})) / (1 + len(has[k] - {n}))
            if k == "sync_word":
                p0, extra = p_sync(preds[n][k][0][0], P["f_reuse"])
            elif k == "packet_period_us":
                m = len(preds[n][k][0])
                p0, extra = max(1 - (1 - P["period_window_log_uniform"]) ** m, emp), {"m": m}
            elif k == "channels":
                if scan == "tool_fixed":
                    p0, extra = 1.0, {"scan": scan}
                else:
                    tab = preds[n][k][0]
                    cov = sum(1 for c in range(P["channels_total"]) if any(abs(2400 + c - f) <= P["channel_tolerance_mhz"] for f in tab))
                    kk = len(obs[k]["values"])
                    pan = math.comb(cov, kk) / math.comb(P["channels_total"], kk) if kk <= cov else 0.0
                    p0, extra = max(pan, emp), {"covered": cov, "k": kk}
            else:
                p0, extra = emp, {}
            detail[k] = dict(extra, p0=r6(p0), empirical=r6(emp))
            b = BLOCKS[k]
            blocks[b] = min(blocks.get(b, 1.0), p0)          # Frechet: P(A and B) <= min(P(A), P(B))
        p0c = 1.0
        for v in blocks.values():
            p0c *= v
        rows.append({"protocol": n, "p0": p0c, "bans": -math.log10(p0c) if p0c > 0 else 99.0, "blocks": {b: r6(v) for b, v in sorted(blocks.items())},
                     "features": detail})
    rows.sort(key=lambda r: (r["p0"], r["protocol"]))
    out = {"k_eff": keff, "candidates": len(rows)}
    if not rows:
        return dict(out, decision="ABSTAIN", named=False, leading=[], abstain=True, tie_group=[], why="no supported, uncontradicted entry")
    top = rows[0]
    bound = keff * top["p0"]
    group = [r["protocol"] for r in rows if r["bans"] > top["bans"] - P["margin_bans"]]
    out.update(top=top["protocol"], top_bans=round(top["bans"], 3), bonferroni_bound=r6(bound),
               runner_up=(rows[1]["protocol"] if len(rows) > 1 else None),
               margin_bans=(round(top["bans"] - rows[1]["bans"], 3) if len(rows) > 1 else None), top_blocks=top["blocks"])
    if bound > P["alpha"]:
        return dict(out, decision="ABSTAIN", named=False, leading=[], abstain=True, tie_group=[],
                    why="K_eff * p0 = %.3g > alpha = %g" % (bound, P["alpha"]))
    if len(group) > 1:
        return dict(out, decision="TIE_GROUP", named=False, leading=[], abstain=True, tie_group=group,
                    why="evidence clears alpha but %d entries are within %.1f bans" % (len(group), P["margin_bans"]))
    return dict(out, decision="NAMED", named=True, leading=[top["protocol"]], abstain=False, tie_group=[], why=None)


def norm_obs(obs):
    return {k: dict({"evidence": ["fixture"], "note": None}, **v) for k, v in obs.items()}


def all_variants(HY, obs, protos, scan="all_84"):
    obs = norm_obs(obs)
    with patched(HY, protos=protos):
        r = HY.rank(obs)
        cur = summ(r)
        same = relead(HY, r)
        assert same["leading"] == cur["leading"], "relead() does not reproduce rank()"
        cl = relead(HY, r, clamp=True)
        with patched(HY, compare=ag_compare_factory(HY)):
            r2 = HY.rank(obs)
        ag = relead(HY, r2, clamp=True, m_bonferroni=True)
        rec = recommended(HY, obs, protos, scan)
    return {"current": cur, "clamp": cl, "antigravity_patch": ag, "recommended": rec}


def outcome(v, truth):
    named, lead = v["named"], v["leading"]
    if truth == "OPEN_SET":
        return "FALSE_ID" if named else ("TIE_GROUP" if v.get("tie_group") else "ABSTAIN")
    if named and lead == [truth]:
        return "CORRECT"
    if named and truth in lead:
        return "CORRECT_IN_TIE"
    if named:
        return "FALSE_ID"
    if v.get("tie_group") and truth in v["tie_group"]:
        return "TIE_GROUP_CONTAINS_TRUTH"
    return "ABSTAIN"

# ----------------------------------------------------------------------------------------------------- observation generators
def cap(v):
    return {"values": v, "from": "capture"}


def gen_obs(HY, p, profile):
    pr = HY.predictions(p)
    first = lambda k: pr[k][0][0]
    chip = first("rf_chip") if "rf_chip" in pr else None
    o, scan = {}, "all_84"
    if profile == "full_capture":
        if "payload_bytes" in pr:
            o["payload_bytes"] = cap([first("payload_bytes")])
            o["frame_bytes"] = cap([first("frame_bytes")])
        if "bitrate" in pr:
            o["bitrate"] = cap([first("bitrate")])
        if chip == "CC2500":
            o["rf_chip"] = cap(["CC2500"])
        if "framing_family" in pr:
            ff = first("framing_family")
            if ff.startswith("XN297"):
                o["framing_family"] = cap(["XN297"])
            elif ff == "CC2500_NATIVE":
                o["framing_family"] = cap(["CC2500_NATIVE"])
        if "check" in pr:
            for oname in sorted(HY.CHECK_MAP):
                if HY.CHECK_MAP[oname] & set(pr["check"][0]):
                    o["check"] = cap([oname])
                    break
        if "whitening" in pr and "XN297_UNSCRAMBLED" in pr["whitening"][0]:
            o["whitening"] = cap(["NONE"])
        if "sync_word" in pr:
            q = first("sync_word")
            o["sync_word"] = cap(["aaaa" + q if len(q) == 4 else q])
        if "channels" in pr:
            o["channels"] = cap(list(pr["channels"][0]))
        if "packet_period_us" in pr:
            o["packet_period_us"] = cap([first("packet_period_us")])
    else:                                            # dump_tool: an XN297Dump-style import (nRF24 / XN297 links only)
        if chip not in ("NRF24L01", "NRF24L01_OR_CC2500") or "payload_bytes" not in pr:
            return None, None
        scan = "tool_fixed"
        o["payload_bytes"] = cap([first("payload_bytes")])
        if "bitrate" in pr:
            o["bitrate"] = {"values": [first("bitrate")], "from": "tool"}
        o["framing_family"] = {"values": ["XN297"], "from": "tool"}
        if "channels" in pr:
            o["channels"] = cap(list(pr["channels"][0])[:2])
        if "packet_period_us" in pr:
            o["packet_period_us"] = {"values": [first("packet_period_us")], "from": "tool-interval"}
    return o, scan


def dump_norm(records, bitrate=None):
    return {"format": "xn297dump-text", "level": "payload",
            "quality": {"lines": len(records), "parsed": len(records), "malformed": 0, "other": 0, "timing": "abs", "level": "payload"},
            "possible": [], "not_possible": [], "segments": [{"seg": 0, "line": 1, "reported": ({"bitrate": bitrate} if bitrate else {})}],
            "records": records}


def flow_run(FL, HY, records, bitrate=None):
    res = FL.blind(dump_norm(records, bitrate), {0: "cap0"})
    obs = HY.observation(res)
    F = {f["id"]: f for f in res["findings"]}
    return res, obs, F


def payload(rng, n):
    return "".join("%02x" % rng.randrange(256) for _ in range(n))


def period_candidate(dts, min_frames=8):
    """re-statement of flow.blind() L149-L167 (interval classes, shortest recurring class) used to emulate the DEF-21
    'filter dt > 0' fix without modifying flow.py; checked against flow.blind() on the unfiltered intervals"""
    if len(dts) < min_frames:
        return None
    cls = {}
    for d in dts:
        cls[round(d / 50) * 50] = cls.get(round(d / 50) * 50, 0) + 1
    rec = [(d, n) for d, n in sorted(cls.items()) if 300 <= d <= 30000 and n >= min_frames and n >= 0.15 * len(dts)]
    return rec[0][0] if rec else None


def flow_dts(records):
    dts = [r["dt_us"] for r in records if r.get("dt_us")]
    if not dts:
        ts = [(r["seg"], r["ch"], r["t_us"]) for r in records if r.get("t_us") is not None]
        dts = [(b[2] - a[2]) & 0xFFFFFFFF for a, b in zip(ts, ts[1:]) if a[0] == b[0] and a[1] == b[1]]
    return dts

# ----------------------------------------------------------------------------------------------------- sections
def sec_sync(HY, fx):
    protos = HY.protocols()
    db = []
    words = {}
    for p in protos:
        pr = HY.predictions(p)
        if "sync_word" in pr:
            words.setdefault(pr["sync_word"][0][0], []).append(p["protocol_name"])
    for w, ns in sorted(words.items()):
        p0, ex = p_sync(w, PARAMS["f_reuse"])
        db.append({"word": w, "protocols": ns, "multiplicity": len(ns), "bits": ex["bits"], "min_period_bits": ex["effective_bits"],
                   "p_uniform_null": r6(2.0 ** -ex["bits"]), "p0_recommended": r6(p0),
                   "log10_bayes_factor_upper_uniform": round(ex["bits"] * math.log10(2), 3),
                   "log10_bayes_factor_upper_recommended": round(-math.log10(p0), 3)})
    cases = []
    for c in fx["cases"]:
        v = all_variants(HY, c["obs"], protos)
        cmpres = {}
        for n in sorted(({c["truth"]} | {"Skyartc", "HoTT", "JOYSWAY"}) - {"OPEN_SET"}):
            p = next(x for x in protos if x["protocol_name"] == n)
            q = HY.predictions(p).get("sync_word")
            if q and "sync_word" in c["obs"]:
                cmpres[n] = {"current": HY._compare("sync_word", c["obs"]["sync_word"], q[0]),
                             "antigravity_patch": ag_compare_factory(HY)("sync_word", c["obs"]["sync_word"], q[0]),
                             "recommended": rec_sync(c["obs"]["sync_word"]["values"][0], q[0][0])}
        cases.append({"id": c["id"], "truth": c["truth"], "sync_compare": cmpres,
                      "outcomes": {k: outcome(x, c["truth"]) for k, x in v.items()},
                      "leading": {k: x["leading"] or x.get("tie_group") for k, x in v.items()},
                      "recommended_detail": {k: v["recommended"].get(k) for k in ("top", "top_bans", "bonferroni_bound", "k_eff", "why")}})
    mc = fx["monte_carlo"]
    rng = random.Random(mc["seed"])
    cnt = {"current": 0, "clamp": 0, "antigravity_patch": 0, "recommended": 0}
    tail_hits = 0
    tails = {w[-4:] for w in words if len(w) == 4}
    for _ in range(mc["draws"]):
        w = "%08x" % rng.getrandbits(32)
        tail_hits += w[-4:] in tails
        obs = dict(mc["obs_template"], sync_word=cap([w]))
        if w[-4:] not in tails and w not in words:   # no DB word can match: rank() result is provably 'not named'
            continue
        v = all_variants(HY, obs, protos)
        for k in cnt:
            cnt[k] += bool(v[k]["named"])
    return {"database_sync_words": db, "sync_bearing_protocols": sum(len(x["protocols"]) for x in db), "protocols": len(protos),
            "cases": cases,
            "monte_carlo": {"id": mc["id"], "draws": mc["draws"], "seed": mc["seed"], "tail_matches": tail_hits,
                            "expected_tail_matches": r6(mc["draws"] * len(tails) * 2.0 ** -16),
                            "named": {k: rate(v, mc["draws"]) for k, v in cnt.items()}}}


def sec_period(HY, FL, fx):
    protos = HY.protocols()
    cases = []
    for c in fx["cases"]:
        v = all_variants(HY, c["obs"], protos, c.get("channel_scan", "all_84"))
        fxc = None
        with patched(HY, protos=protos):
            r = HY.rank(norm_obs(c["obs"]))
        for x in r["consistent"]:
            if x["protocol"] == "FX":
                fxc = {"supports": [s["feature"] for s in x["supports"]], "corroboration": x.get("corroboration"),
                       "structural_supports": x.get("structural_supports")}
        cases.append({"id": c["id"], "truth": c["truth"], "outcomes": {k: outcome(x, c["truth"]) for k, x in v.items()},
                      "leading": {k: x["leading"] or x.get("tie_group") for k, x in v.items()}, "fx_in_current_rank": fxc,
                      "recommended_detail": {k: v["recommended"].get(k) for k in ("top", "top_bans", "bonferroni_bound", "k_eff", "top_blocks", "why")}})
    per = {p["protocol_name"]: HY.predictions(p)["packet_period_us"][0] for p in protos if "packet_period_us" in HY.predictions(p)}
    tiobs = lambda d: {"values": [d], "from": "tool-interval"}
    sup = lambda d: sorted(n for n, ps in per.items() if HY._compare("packet_period_us", tiobs(d), ps) == "support")
    hs = fx["harmonic_sweep"]
    harm = {}
    for m in hs["multipliers"]:
        hits, tot = 0, 0
        for n, ps in sorted(per.items()):
            d = round(ps[0] * m)
            others = [x for x in sup(d) if x != n]
            hits += bool(others)
            tot += len(others)
        harm[str(m)] = {"source_protocols": len(per), "with_other_protocol_supported": hits, "mean_other_supported": round(tot / len(per), 3),
                        "self_supported": sum(1 for n, ps in per.items() if n in sup(round(ps[0] * m)))}
    g = fx["grid"]
    lo, hi, N = g["lo_us"], g["hi_us"], g["points"]
    counts = [len(sup(lo * (hi / lo) ** (i / (N - 1)))) for i in range(N)]
    expected = sum(1 - (1 - W_PERIOD) ** len(ps) for ps in per.values())
    grid = {"points": N, "mean_supported": round(sum(counts) / N, 3), "expected_supported_analytic": round(expected, 3),
            "fraction_ge1": round(sum(c >= 1 for c in counts) / N, 4), "fraction_ge3": round(sum(c >= 3 for c in counts) / N, 4),
            "fraction_ge5": round(sum(c >= 5 for c in counts) / N, 4), "max_supported": max(counts),
            "window_per_period": r6(W_PERIOD), "protocols_with_periods": len(per),
            "m_distribution": {str(k): sum(1 for ps in per.values() if len(ps) == k) for k in sorted({len(ps) for ps in per.values()})},
            "fx_periods": per.get("FX"), "fx_null_any_period_log_uniform": r6(1 - (1 - W_PERIOD) ** len(per.get("FX", [])))}
    fa = fx["flow_aperiodic"]
    rng = random.Random(fa["seed"])
    recs, t, i = [], 0, 0
    while len(recs) < fa["packets"]:
        for ch in fa["channels"]:
            for _ in range(4):
                t += max(1, int(rng.expovariate(1.0 / fa["mean_us"])))
                recs.append({"seg": 0, "line": len(recs) + 1, "ch": ch, "t_us": t, "dt_us": None, "data": payload(rng, fa["payload_len"])})
    recs = recs[:fa["packets"]]
    res, obs, F = flow_run(FL, HY, recs, 1000000)
    v = all_variants(HY, obs, protos, "tool_fixed")
    aper = {"period_candidate": (F.get("packet_period_candidate") or {}).get("value"), "observation_features": sorted(obs),
            "outcomes": {k: outcome(x, "OPEN_SET") for k, x in v.items()}, "leading": {k: x["leading"] for k, x in v.items()}}
    mc = fx["monte_carlo"]
    rng = random.Random(mc["seed"])
    cnt = {k: 0 for k in ("current", "clamp", "antigravity_patch", "recommended")}
    who = {}
    for _ in range(mc["draws"]):
        n = rng.randint(3, 32)
        c1, c2 = rng.sample(range(84), 2)
        d = int(round(math.exp(rng.uniform(math.log(300), math.log(30000)))))
        obs = {"payload_bytes": cap([n]), "channels": cap(sorted([2400 + c1, 2400 + c2])), "packet_period_us": tiobs(d),
               "bitrate": {"values": [1000000], "from": "tool"}, "framing_family": {"values": ["XN297"], "from": "tool"}}
        v = all_variants(HY, obs, protos, "tool_fixed")
        for k in cnt:
            if v[k]["named"]:
                cnt[k] += 1
                if k == "current":
                    for x in v[k]["leading"]:
                        who[x] = who.get(x, 0) + 1
    ms = fx["monte_carlo_structured"]
    rng = random.Random(ms["seed"])
    tables = sorted((p["protocol_name"], HY.predictions(p)["channels"][0]) for p in protos if "channels" in HY.predictions(p))
    cnt2 = {k: 0 for k in cnt}
    who2 = {}
    for _ in range(ms["draws"]):
        tn, tab = rng.choice(tables)
        chs = sorted(rng.sample(list(tab), 2))
        n = rng.randint(3, 32)
        d = int(round(math.exp(rng.uniform(math.log(300), math.log(30000)))))
        obs = {"payload_bytes": cap([n]), "channels": cap([int(round(c)) for c in chs]), "packet_period_us": tiobs(d),
               "bitrate": {"values": [1000000], "from": "tool"}, "framing_family": {"values": ["XN297"], "from": "tool"}}
        v = all_variants(HY, obs, protos, "tool_fixed")
        for k in cnt2:
            if v[k]["named"]:
                cnt2[k] += 1
                if k == "current":
                    for x in v[k]["leading"]:
                        who2[x] = who2.get(x, 0) + 1
    return {"cases": cases, "harmonic_sweep": harm, "dense_grid": grid, "flow_aperiodic": aper,
            "monte_carlo": {"id": mc["id"], "draws": mc["draws"], "seed": mc["seed"], "named": {k: rate(v, mc["draws"]) for k, v in cnt.items()},
                            "current_named_protocols": dict(sorted(who.items()))},
            "monte_carlo_structured": {"id": ms["id"], "draws": ms["draws"], "seed": ms["seed"], "named": {k: rate(v, ms["draws"]) for k, v in cnt2.items()},
                                       "current_named_protocols": dict(sorted(who2.items()))}}


def run_planner(BS, scen, transform=None, block=False):
    pl = BS.RatePlanner(BS.airtime_prior([]), max_tries=scen.get("max_tries", 1))
    found, trace = None, []
    tf = transform or (lambda post: post)
    for _ in range(14):
        c = pl.choose() or pl.coverage_next()
        if not c:
            break
        kind, rid = c["test"]
        if kind == "xn297":
            pl.refused(c["test"], "family test not offered by this engine (generic framing only)")
            continue
        y = scen["structured_yield"].get(rid, 0)
        pos = y >= 5
        pl.observe(c["test"], pos)
        trace.append("%s@%s:%s" % (kind, rid, "+" if pos else "-"))
        if pos and (found is None or y > found[1]):
            found = (rid, y)
        post = tf(dict(pl.post))
        top = max(post.items(), key=lambda kv: kv[1])
        if found and top[0] == found[0] and top[1] >= 0.95:
            break
    post = dict(pl.post)
    if block:                                   # one likelihood ratio per rate block (comonotone / shared-structure model)
        prior = BS.airtime_prior([])
        z = sum(prior.values())
        bp = {k: 0.85 * v / z for k, v in prior.items()}
        bp[BS.OTHER] = 0.15
        byrate = {}
        for h in pl.history:
            kind, r = h["test"]
            byrate.setdefault(r, []).append((kind, h["positive"]))
        for r, tests in byrate.items():
            pos = [k for k, p in tests if p]
            if pos:
                hit, fa = max((pl.LIK[k] for k in pos), key=lambda hf: hf[0] / hf[1])
                lik = {h: (hit if h == r else fa) for h in bp}
            else:
                hit, fa = max((pl.LIK[k] for k, _ in tests), key=lambda hf: (1 - hf[1]) / (1 - hf[0]))
                lik = {h: ((1 - hit) if h == r else (1 - fa)) for h in bp}
            bp = {h: bp[h] * lik[h] for h in bp}
            s = sum(bp.values())
            bp = {h: v / s for h, v in bp.items()}
        post = bp
    post = tf(post)
    top = max(post.items(), key=lambda kv: kv[1])
    return {"tests": trace, "reported_rate": found[0] if found else None, "label": "MEASURED" if found else "UNRESOLVED",
            "top": top[0], "top_p": round(top[1], 6), "p_other": round(post.get(BS.OTHER, 0.0), 6), "steps": len(trace)}


def sec_dependence(HY, FL, BS, fx):
    protos = HY.protocols()
    rc = fx["repeat_cycle"]
    rng = random.Random(11)
    one = []
    t = 0
    for ch in rc["channels"]:
        for _ in range(rc["dwell_packets"]):
            t += rc["period_us"]
            one.append((ch, t, payload(rng, rc["payload_len"])))
    cyc = one[-1][1]
    rep = []
    for r in rc["repeats"]:
        recs = [{"seg": 0, "line": i + 1, "ch": ch, "t_us": tt + k * cyc, "dt_us": None, "data": d}
                for k in range(r) for i, (ch, tt, d) in enumerate(one)]
        for i, x in enumerate(recs):
            x["line"] = i + 1
        res, obs, F = flow_run(FL, HY, recs, rc["bitrate"])
        v = all_variants(HY, obs, protos, "tool_fixed")
        fam = F.get("family_1", {})
        rep.append({"repeats": r, "records": len(recs), "distinct_frames": len({x["data"] for x in recs}), "family_1_label": fam.get("label"),
                    "intervals": len(flow_dts(recs)), "period_candidate": (F.get("packet_period_candidate") or {}).get("value", {}).get("period_us"),
                    "observation_features": sorted(obs), "outcomes": {k: outcome(x, "OPEN_SET") for k, x in v.items()},
                    "leading": {k: x["leading"] for k, x in v.items()}})
    dup = []
    for c in fx["duplicate_timestamps"]:
        rng = random.Random(5)
        if c["id"].startswith("D2a"):
            recs = [{"seg": 0, "line": i + 1, "ch": 20, "t_us": 1000, "dt_us": None, "data": "010203040506"} for i in range(c["records"])]
        elif c["id"].startswith("D2d"):
            ts = [1000 + 4000 * i for i in range(12)]
            ts[6], ts[7] = ts[7], ts[6]
            recs = [{"seg": 0, "line": i + 1, "ch": 20, "t_us": x, "dt_us": None, "data": payload(rng, 6)} for i, x in enumerate(ts)]
        else:
            recs = []
            for i in range(c["real_packets"]):
                d = payload(rng, 6)
                for _ in range(c["dup_factor"]):
                    recs.append({"seg": 0, "line": len(recs) + 1, "ch": 20, "t_us": 1000 + c["period_us"] * i, "dt_us": None, "data": d})
        res, obs, F = flow_run(FL, HY, recs, 1000000)
        dts = flow_dts(recs)
        seen, dd = set(), []
        for x in recs:
            k = (x["seg"], x["ch"], x["t_us"], x["data"])
            if k not in seen:
                seen.add(k)
                dd.append(x)
        res2, obs2, F2 = flow_run(FL, HY, dd, 1000000)
        pc = (F.get("packet_period_candidate") or {}).get("value", {}).get("period_us")
        assert period_candidate(dts) == pc, "period_candidate() re-statement diverges from flow.blind()"
        dup.append({"id": c["id"], "records": len(recs), "zero_intervals": sum(1 for d in dts if d == 0),
                    "max_interval": max(dts) if dts else None,
                    "as_is": {"intervals_finding": (F.get("intervals") or {}).get("value"), "period_candidate": pc,
                              "family_1_label": (F.get("family_1") or {}).get("label"), "family_1_frames": (F.get("family_1") or {}).get("value", {}).get("frames")},
                    "antigravity_fix_dt_gt_0": {"period_candidate": period_candidate([d for d in dts if d > 0]), "intervals_n": len([d for d in dts if d > 0]),
                                                "family_1_frames_unchanged": (F.get("family_1") or {}).get("value", {}).get("frames")},
                    "recommended_record_dedup": {"records": len(dd), "intervals_finding": (F2.get("intervals") or {}).get("value"),
                                                 "period_candidate": (F2.get("packet_period_candidate") or {}).get("value", {}).get("period_us"),
                                                 "family_1_label": (F2.get("family_1") or {}).get("label")}})
    dc = fx["double_count"]
    with patched(HY, protos=protos):
        r = HY.rank(norm_obs(dc["obs"]))
    sk = next(x for x in r["consistent"] if x["protocol"] == dc["truth"])
    pr = HY.predictions(next(p for p in protos if p["protocol_name"] == dc["truth"]))
    double = {"supports_counted": [x["feature"] for x in sk["supports"]], "database_fields": sorted({(x["source"] or {}).get("function") or "" for x in sk["supports"]}),
              "payload_and_frame_same_citation": pr["payload_bytes"][1] == pr["frame_bytes"][1],
              "protocols_with_both_from_one_field": sum(1 for p in protos if "payload_bytes" in HY.predictions(p)),
              "current": summ(r), "recommended": {k: v for k, v in recommended(HY, dc["obs"], protos).items() if k in ("decision", "leading", "top_blocks", "top_bans")}}
    pv = {"naive": None, "clamp_095": lambda p: {k: min(v, 0.95) for k, v in p.items()},
          "multiplier_090": lambda p: {k: 0.9 * v for k, v in p.items()},
          "temperature_2": lambda p: (lambda q: {k: v / sum(q.values()) for k, v in q.items()})({k: v ** 0.5 for k, v in p.items()})}
    plan = []
    for s in fx["planner"]["scenarios"]:
        row = {"id": s["id"], "truth": s["truth"]}
        for k, tf in pv.items():
            row[k] = run_planner(BS, s, tf)
        row["block_dependence"] = run_planner(BS, s, None, block=True)
        for k in list(pv) + ["block_dependence"]:
            row[k]["reported_correct"] = (row[k]["reported_rate"] == s["truth"]) if s["truth"] != BS.OTHER else row[k]["reported_rate"] is None
        plan.append(row)
    sat = []
    for n in (1, 2, 5, 20):                      # the same deterministic positive read n times (n_eff = 1)
        post = {"r": 1 / 8, "rest": 7 / 8}
        lr = 0.9 / 0.03
        naive = (post["r"] * lr ** n) / (post["r"] * lr ** n + post["rest"])
        dep = (post["r"] * lr) / (post["r"] * lr + post["rest"])
        sat.append({"n": n, "naive_posterior": r6(naive), "n_eff_1_posterior": r6(dep), "naive_log10_odds": round(n * math.log10(lr) + math.log10(1 / 7), 3)})
    return {"repeat_cycle": rep, "duplicate_timestamps": dup, "double_count": double, "rate_planner": plan, "repetition_saturation_analytic": sat}


def sec_open(HY, fx):
    protos = HY.protocols()
    names = [p["protocol_name"] for p in protos]
    variants = ("current", "clamp", "antigravity_patch", "recommended")
    loo = {}
    gens = {}
    for prof in fx["leave_one_out"]["profiles"]:
        closed = {k: {} for k in variants}
        opened = {k: {} for k in variants}
        n_app = 0
        fid_examples = []
        recs_c, recs_o = [], []
        for p in protos:
            o, scan = gen_obs(HY, p, prof)
            if not o:
                continue
            n_app += 1
            gens.setdefault(prof, {})[p["protocol_name"]] = o
            vc = all_variants(HY, o, protos, scan)
            rest = [q for q in protos if q is not p]
            vo = all_variants(HY, o, rest, scan)
            recs_c.append((p["protocol_name"], vc["recommended"]))
            recs_o.append(vo["recommended"])
            for k in variants:
                a = outcome(vc[k], p["protocol_name"])
                b = outcome(vo[k], "OPEN_SET")
                closed[k][a] = closed[k].get(a, 0) + 1
                opened[k][b] = opened[k].get(b, 0) + 1
                if k == "current" and b == "FALSE_ID" and len(fid_examples) < 12:
                    fid_examples.append({"unlisted": p["protocol_name"], "named_instead": vo[k]["leading"]})
        loo[prof] = {"applicable": n_app,
                     "closed_set": {k: {"outcomes": dict(sorted(closed[k].items())), "correct_unique": rate(closed[k].get("CORRECT", 0), n_app),
                                        "false_id": rate(closed[k].get("FALSE_ID", 0), n_app)} for k in variants},
                     "open_set": {k: {"outcomes": dict(sorted(opened[k].items())), "false_id": rate(opened[k].get("FALSE_ID", 0), n_app)} for k in variants},
                     "current_open_set_false_id_examples": fid_examples,
                     "recommended_operating_curve": op_curve(recs_c, recs_o)}
    cases = []
    for c in fx["cases"]:
        v = all_variants(HY, c["obs"], protos, c.get("channel_scan", "all_84"))
        cases.append({"id": c["id"], "truth": c["truth"], "outcomes": {k: outcome(x, c["truth"]) for k, x in v.items()},
                      "leading": {k: x["leading"] or x.get("tie_group") for k, x in v.items()},
                      "recommended_detail": {k: v["recommended"].get(k) for k in ("top", "top_bans", "bonferroni_bound", "k_eff", "why")}})
    groups = {}
    for n, o in gens.get("full_capture", {}).items():
        groups.setdefault(json.dumps(o, sort_keys=True), []).append(n)
    twins = []
    for key, ns in sorted(groups.items(), key=lambda kv: kv[1]):
        if len(ns) < 2:
            continue
        o = json.loads(key)
        v = all_variants(HY, o, protos)
        twins.append({"group": sorted(ns), "observed_features": sorted(o), "current_leading": v["current"]["leading"],
                      "current_names_single_member": v["current"]["named"] and len(v["current"]["leading"]) == 1,
                      "recommended": v["recommended"]["decision"], "recommended_group": v["recommended"]["tie_group"] or v["recommended"]["leading"]})
    return {"leave_one_out": loo, "cases": cases, "twin_groups": twins}


def dec_at(r, alpha, margin=PARAMS["margin_bans"]):
    if "top" not in r or r["bonferroni_bound"] > alpha:
        return "ABSTAIN", []
    if r["margin_bans"] is not None and r["margin_bans"] < margin:
        return "TIE_GROUP", None
    return "NAMED", [r["top"]]


def op_curve(recs_c, recs_o, alphas=(1.0, 0.5, 0.2, 0.1, 0.05, 0.01, 0.001)):
    out = []
    n = len(recs_c)
    for a in alphas:
        cu = sum(1 for name, r in recs_c if dec_at(r, a) == ("NAMED", [name]))
        cw = sum(1 for name, r in recs_c if dec_at(r, a)[0] == "NAMED" and dec_at(r, a)[1] != [name])
        tie = sum(1 for name, r in recs_c if dec_at(r, a)[0] == "TIE_GROUP")
        of = sum(1 for r in recs_o if dec_at(r, a)[0] == "NAMED")
        out.append({"alpha": a, "closed_correct_unique": rate(cu, n), "closed_false_id": cw, "closed_tie_group": tie, "open_false_id": rate(of, n)})
    return out


def sec_clamp(HY, collected):
    changed = [x for x in collected if x["current"] != x["clamp"]]
    return {"decisions_compared": len(collected), "decisions_changed_by_def22_clamp": len(changed),
            "proof": "(n/84)^k > 1 implies (n/84)^k > CHANCE_MAX = 0.02, so min(1, .) never changes the comparison 'chance > CHANCE_MAX' (hyp.py L314)"}

# ----------------------------------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--hopdiag-dir", required=True, help="path to a hopdiag-ng checkout (the folder containing host/)")
    ap.add_argument("--fixtures", default=os.path.join(HERE, "fixtures"))
    ap.add_argument("--out-dir", default=os.path.join(HERE, "results"))
    ap.add_argument("--commit", default=None, help="commit SHA of the checkout (read with git when omitted and available)")
    a = ap.parse_args()
    hd = os.path.abspath(a.hopdiag_dir)
    commit = a.commit
    if not commit:
        try:
            commit = subprocess.run(["git", "-C", hd, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        except Exception:
            commit = "unknown (not a git checkout; pass --commit)"
    HY, FL, BS = load_modules(hd)
    fx = {}
    for n in sorted(os.listdir(a.fixtures)):
        if n.endswith(".json"):
            with open(os.path.join(a.fixtures, n), encoding="utf-8") as f:
                fx[n] = json.load(f)
    files = ["host/hypotheses/hyp.py", "host/imports/flow.py", "host/blindrf/session.py", "host/passive/engine.py",
             "host/third_party/hopdiag_fingerprints_db/protocol_fingerprints.json"]
    meta = {"format": VERSION, "hopdiag_commit": commit, "inputs_sha256": {f: sha256(os.path.join(hd, f)) for f in files},
            "fixtures_sha256": {n: sha256(os.path.join(a.fixtures, n)) for n in sorted(fx)},
            "database": {k: HY.db()["metadata"].get(k) for k in ("upstream_repository", "upstream_commit", "protocol_count")},
            "parameters": {k: r6(v) for k, v in PARAMS.items()},
            "provenance": "emulator/simulated only; no hardware-validated or recorded-data replay result is produced by this script"}
    out = {"meta": meta}
    out["A_sync_specificity"] = sec_sync(HY, fx["01_sync_specificity.json"])
    out["B_period_multiplicity"] = sec_period(HY, FL, fx["02_period_multiplicity.json"])
    out["C_dependence"] = sec_dependence(HY, FL, BS, fx["03_dependence_saturation.json"])
    out["D_open_set"] = sec_open(HY, fx["04_open_set.json"])
    collected = []
    for sec in ("A_sync_specificity", "B_period_multiplicity", "D_open_set"):
        for c in out[sec]["cases"]:
            collected.append(c["outcomes"])
    for r in out["C_dependence"]["repeat_cycle"]:
        collected.append(r["outcomes"])
    out["E_clamp_multiplier"] = sec_clamp(HY, collected)
    os.makedirs(a.out_dir, exist_ok=True)
    js = json.dumps(out, indent=1, sort_keys=True)
    with open(os.path.join(a.out_dir, "verification_results.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(js + "\n")
    md = render_md(out)
    with open(os.path.join(a.out_dir, "verification_summary.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(md)
    print("results sha256:", hashlib.sha256((js + "\n").encode()).hexdigest())
    print(md)


def render_md(o):
    L = ["# HOPDIAG-NG confidence-rule verification", "", "Generated by verify_confidence_defects.py (%s). Provenance: emulator/simulated." % o["meta"]["format"], "",
         "- hopdiag-ng commit: %s" % o["meta"]["hopdiag_commit"],
         "- fingerprint DB: %s @ %s (%s protocols)" % (o["meta"]["database"]["upstream_repository"], o["meta"]["database"]["upstream_commit"], o["meta"]["database"]["protocol_count"]), ""]
    def outrow(c):
        return "| %s | %s | %s |" % (c["id"], c["truth"], " | ".join("%s %s" % (c["outcomes"][k], c["leading"][k] or "") for k in ("current", "clamp", "antigravity_patch", "recommended")))
    hdr = ["| case | truth | current | clamp (DEF-22) | Antigravity patch | recommended |", "|---|---|---|---|---|---|"]
    A = o["A_sync_specificity"]
    L += ["## A. Sync specificity", ""] + hdr + [outrow(c) for c in A["cases"]] + [""]
    L += ["| DB word | protocols | bits | min period bits | uniform null | recommended p0 |", "|---|---|---|---|---|---|"]
    L += ["| %s | %s | %d | %d | %g | %g |" % (w["word"], ",".join(w["protocols"]), w["bits"], w["min_period_bits"], w["p_uniform_null"], w["p0_recommended"]) for w in A["database_sync_words"]]
    m = A["monte_carlo"]
    L += ["", "Random 32-bit sync + CC2500 (%d draws): tail matches %d (expected %g); named: %s" % (
        m["draws"], m["tail_matches"], m["expected_tail_matches"], ", ".join("%s %d %s" % (k, v["count"], v["clopper_pearson_95"]) for k, v in m["named"].items())), ""]
    B = o["B_period_multiplicity"]
    L += ["## B. Candidate periods and multiplicity", ""] + hdr + [outrow(c) for c in B["cases"]] + [""]
    g = B["dense_grid"]
    L += ["Dense log grid %d points: mean protocols with tool-interval support %.3f (analytic %.3f); >=1: %.4f, >=3: %.4f, >=5: %.4f; max %d. FX null P(any of %d periods) = %g." % (
        g["points"], g["mean_supported"], g["expected_supported_analytic"], g["fraction_ge1"], g["fraction_ge3"], g["fraction_ge5"], g["max_supported"], len(g["fx_periods"] or []), g["fx_null_any_period_log_uniform"]), ""]
    L += ["Harmonic sweep (k*T of each protocol's first period): " + "; ".join("x%s: %d/%d sources give another protocol support (mean %.3f)" % (k, v["with_other_protocol_supported"], v["source_protocols"], v["mean_other_supported"]) for k, v in B["harmonic_sweep"].items()), ""]
    m = B["monte_carlo"]
    L += ["Random dump noise (%d draws): named %s" % (m["draws"], ", ".join("%s %d %s" % (k, v["count"], v["clopper_pearson_95"]) for k, v in m["named"].items())), ""]
    m = B["monte_carlo_structured"]
    L += ["Operator-tuned dump (channels from a DB table, %d draws): named %s; current names %s" % (m["draws"], ", ".join("%s %d %s" % (k, v["count"], v["clopper_pearson_95"]) for k, v in m["named"].items()), m["current_named_protocols"]), ""]
    C = o["C_dependence"]
    L += ["## C. Dependence and repetition", "", "| repeats | records | distinct frames | period candidate | current | recommended |", "|---|---|---|---|---|---|"]
    L += ["| %d | %d | %d | %s | %s %s | %s |" % (r["repeats"], r["records"], r["distinct_frames"], r["period_candidate"], r["outcomes"]["current"], r["leading"]["current"], r["outcomes"]["recommended"]) for r in C["repeat_cycle"]]
    L += ["", "| duplicate case | records | zero intervals | max interval | as-is candidate | dt>0 fix candidate | dedup candidate | as-is family (frames) | dedup family |", "|---|---|---|---|---|---|---|---|---|"]
    L += ["| %s | %d | %d | %s | %s | %s | %s | %s (%s) | %s |" % (d["id"], d["records"], d["zero_intervals"], d["max_interval"], d["as_is"]["period_candidate"], d["antigravity_fix_dt_gt_0"]["period_candidate"],
                                                   d["recommended_record_dedup"]["period_candidate"], d["as_is"]["family_1_label"], d["as_is"]["family_1_frames"], d["recommended_record_dedup"]["family_1_label"]) for d in C["duplicate_timestamps"]]
    L += ["", "| planner scenario | truth | reported | tests (naive) | naive top p | clamp .95 | x0.9 (tests) | T=2 | block-dependence top p |", "|---|---|---|---|---|---|---|---|---|"]
    L += ["| %s | %s | %s | %d | %s %.4f | %.4f | %.4f (%d) | %.4f | %s %.4f |" % (r["id"], r["truth"], r["naive"]["reported_rate"], r["naive"]["steps"], r["naive"]["top"], r["naive"]["top_p"], r["clamp_095"]["top_p"],
                                                                       r["multiplier_090"]["top_p"], r["multiplier_090"]["steps"], r["temperature_2"]["top_p"], r["block_dependence"]["top"], r["block_dependence"]["top_p"]) for r in C["rate_planner"]]
    D = o["D_open_set"]
    L += ["", "## D. Open set (leave-one-out)", "", "| profile | n | variant | closed-set correct unique | closed-set false ID | open-set false ID (95% CP) |", "|---|---|---|---|---|---|"]
    for prof, v in D["leave_one_out"].items():
        for k in ("current", "clamp", "antigravity_patch", "recommended"):
            L.append("| %s | %d | %s | %d | %d | %d %s |" % (prof, v["applicable"], k, v["closed_set"][k]["correct_unique"]["count"], v["closed_set"][k]["false_id"]["count"],
                                                         v["open_set"][k]["false_id"]["count"], v["open_set"][k]["false_id"]["clopper_pearson_95"]))
    for prof, v in D["leave_one_out"].items():
        L += ["", "Recommended operating curve (%s): " % prof + "; ".join("alpha %g: closed correct %d, closed wrong %d, tie %d, open false ID %d %s" % (
            x["alpha"], x["closed_correct_unique"]["count"], x["closed_false_id"], x["closed_tie_group"], x["open_false_id"]["count"], x["open_false_id"]["clopper_pearson_95"]) for x in v["recommended_operating_curve"])]
        L += ["Closed-set outcome breakdown (%s): " % prof + "; ".join("%s %s" % (k, v["closed_set"][k]["outcomes"]) for k in ("current", "recommended"))]
    L += [""] + hdr + [outrow(c) for c in D["cases"]] + ["", "Twin groups (identical generated observations): %d; named as a single member by current rule: %d" % (
        len(D["twin_groups"]), sum(t["current_names_single_member"] for t in D["twin_groups"])), ""]
    E = o["E_clamp_multiplier"]
    L += ["## E. Clamp / multiplier", "", "DEF-22 clamp changed %d of %d decisions. %s" % (E["decisions_changed_by_def22_clamp"], E["decisions_compared"], E["proof"]), ""]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
