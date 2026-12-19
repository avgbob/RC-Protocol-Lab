#!/usr/bin/env python3
"""Corpus-wide evaluation of protocol naming (hypothesis layer) on every capture available to the RX side.

Sets (truth used ONLY here, after each blind result is frozen):
  every distinct payload-level dump in corpus/REAL_CAPTURE_MANIFEST.json (Codex's expanded inventory, archive members
    included): SGF22 for the census's in-family stock; "not SGF22" for its out-of-family stock (naming SGF22 there is
    incorrect, other names are unscored); SAYZON F35 (unverified label, form not in the database commit) for the
    operator's attachments and the issue #1196 archive members, where any name is incorrect; otherwise unknown
Verdicts are reported separately: correct, incorrect, ambiguous, named with unknown truth, abstained.
  18 Dec recorded link (not in the database) and simulated worlds (invented links, not in the database)
None of these is an independent held-out set for the naming rule: they were all examined while it was designed.
  python3 tools/eval_identification.py [--out results.json]"""
import glob
import io
import json
import os
import sys
import tempfile
import zipfile

H = os.path.dirname(os.path.abspath(__file__))
R = os.path.abspath(os.path.join(H, ".."))
ROOT = os.path.abspath(os.path.join(R, ".."))
sys.path[:0] = [os.path.join(R, "host", d) for d in ("imports", "hdcoll", "hypotheses", "passive")] + [os.path.join(R, "sim")]
import flow  # noqa: E402
import hyp  # noqa: E402
import store as ST  # noqa: E402

out = {"sets": {}, "rule": None}
T = tempfile.mkdtemp(prefix="hdng_eval_")
c = ST.Store(T).create("eval")


def judge(h, truth):
    named = h["leading"] if h.get("named") else []
    if truth == "unknown-protocol":
        return "not scored" if not named else "named (truth unknown)"
    if truth == "not-in-database":
        return "abstained (correct)" if not named else "FALSE IDENTIFICATION"
    if not named:
        order = [x["protocol"] for x in h["consistent"]]
        return "abstained (%s %s)" % (truth, "listed first of %d uncontradicted" % len(order) if order[:1] == [truth] else
                                       "listed at %d of %d" % (order.index(truth) + 1, len(order)) if truth in order else "contradicted")
    return "correct" if named == [truth] else "FALSE IDENTIFICATION" if truth not in named else "ambiguous (includes %s)" % truth


rows = []
m = json.load(open(os.path.join(R, "corpus", "REAL_CAPTURE_MANIFEST.json"), encoding="utf-8"))


def truth_of(i):
    """the label used for scoring, from the manifest's grouping (never read by the blind analysis)"""
    p = i["path"]
    if "/in_family_stock/" in p:
        return "SGF22", "census: SGF22 family (in-family stock firmware)"
    if "/out_of_family_stock/" in p:
        return "not-SGF22", "census: outside the SGF22 family; protocol otherwise unknown"
    if "user_own_f35" in p or i["group"] == "upstream_recovery_archive_members":
        return "not-in-database", "SAYZON F35 (archive/attachment label, unverified); its form is not in the database commit"
    return "unknown-protocol", "no protocol label"


def judge(h, truth):
    named = h["leading"] if h.get("named") else []
    order = [x["protocol"] for x in h["consistent"]]
    if named:
        if truth == "not-in-database" or (truth == "not-SGF22" and "SGF22" in named):
            return "incorrect", "named %s" % named
        if truth in ("unknown-protocol", "not-SGF22"):
            return "named, truth unknown", "named %s" % named
        return ("correct" if named == [truth] else "incorrect" if truth not in named else "ambiguous"), "named %s" % named
    if truth in ("SGF22",):
        where = "listed first of %d" % len(order) if order[:1] == [truth] else "listed at %d of %d" % (order.index(truth) + 1, len(order)) \
            if truth in order else "contradicted"
        return "abstained", "%s %s" % (truth, where)
    return "abstained", "%d uncontradicted listed" % len(order)


seen = {}
for i in m["items"]:
    if "xn297dump" in i["format"] and i.get("is_capture", True):
        seen.setdefault(i["sha256"], i)
import hashlib  # noqa: E402
for sha, i in sorted(seen.items(), key=lambda kv: kv[1]["path"]):
    truth, why = truth_of(i)
    if "::" in i["path"]:
        zpath, member = i["path"].split("::", 1)
        with zipfile.ZipFile(os.path.join(ROOT, zpath)) as zf:
            b = zf.read(member)
        d = tempfile.mkdtemp(dir=T)
        p = os.path.join(d, os.path.basename(member).replace("(", "_").replace(")", "_").replace(" ", "_"))
        open(p, "wb").write(b)
    else:
        p = os.path.join(ROOT, i["path"])
    try:
        s = flow.import_dump(c, p)
    except Exception as e:  # noqa: BLE001
        rows.append({"set": i["group"], "item": i["path"][-60:], "truth": truth, "verdict": "import failed", "detail": str(e)})
        continue
    h = s.load("hypotheses.json")
    v, det = judge(h, truth)
    rows.append({"set": i["group"], "item": i["path"][-60:], "truth": truth, "truth_basis": why, "verdict": v, "detail": det,
                 "named": h["leading"] if h.get("named") else [], "uncontradicted": len(h["consistent"]),
                 "structural_observed": sorted(k for k in h["observations"] if k in hyp.STRUCTURAL)})
for name, path in (("18 Dec link (S04 result, RECORDED)", None), ("S06 demo250k (SIMULATED)",
                   os.path.join(R, "host", "tests", "data", "hypotheses", "S06_demo250k_result_SIMULATED.json"))):
    if path:
        rk = hyp.rank(hyp.observation(json.load(open(path, encoding="utf-8"))))
        v, det = judge(rk, "not-in-database")
        rows.append({"set": "sessions", "item": name, "truth": "not-in-database", "named": rk["leading"] if rk["named"] else [],
                     "uncontradicted": len(rk["consistent"]), "verdict": v, "detail": det})
out["rule"] = hyp.rank({})["naming_rule"]
from collections import Counter  # noqa: E402
for r in rows:
    out["sets"].setdefault(r["set"], []).append(r)
summary = {k: dict(Counter(x["verdict"] for x in v)) for k, v in out["sets"].items()}
summary["ALL"] = dict(Counter(x["verdict"] for x in rows))
out["summary"] = summary
print(json.dumps(summary, indent=1))
for r in rows:
    if r["verdict"] != "abstained" or r["truth"] == "SGF22":
        print("%-34s %-46s %-10s %-22s %s %s" % (r["set"][:34], r["item"][-46:], r["truth"][:10], r["verdict"], r.get("detail"),
                                             r.get("structural_observed", "")))
if "--out" in sys.argv:
    json.dump(out, open(sys.argv[sys.argv.index("--out") + 1], "w"), indent=1)
