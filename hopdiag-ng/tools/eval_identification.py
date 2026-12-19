#!/usr/bin/env python3
"""Corpus-wide evaluation of protocol naming (hypothesis layer) on every capture available to the RX side.

Sets (truth used ONLY here, after each blind result is frozen):
  upstream XN297Dump dumps (17 distinct): SGF22-family per the census grouping; the operator's own F35 dumps; others
    of unknown protocol (named results are counted, not scored)
  issue #1196 recovery archive members (SAYZON F35 per the archive name: an UNVERIFIED label; the F35 form is not in
    the database commit, so any named protocol counts as a false identification under that label)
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
seen = {}
for i in m["items"]:
    if "xn297dump text" in i["format"]:
        seen.setdefault(i["sha256"], i)
for sha, i in sorted(seen.items(), key=lambda kv: kv[1]["path"]):
    p = os.path.join(ROOT, i["path"])
    truth = "SGF22" if "/in_family_stock/" in p else "not-in-database" if "user_own_f35" in p else "unknown-protocol"
    s = flow.import_dump(c, p)
    h = s.load("hypotheses.json")
    rows.append({"set": "upstream dumps", "item": os.path.basename(p), "truth": truth, "named": h["leading"] if h.get("named") else [],
                 "uncontradicted": len(h["consistent"]), "verdict": judge(h, truth)})
z = os.path.join(ROOT, "research", "UPSTREAM_MOD4_CENSUS", "NEWLY_RECOVERED_PRIMARY_CAPTURES", "user_own_f35_public_attachments",
                 "1196_33471553_SAYZON_F35_REDISCOVERED_XN297DUMP_LOGS_20261002-03.zip")
if os.path.isfile(z):
    known = set(seen)
    import hashlib
    with zipfile.ZipFile(z) as zf:
        for n in sorted(zf.namelist()):
            if not n.startswith("original_uploads/") or not n.endswith(".txt"):
                continue
            b = zf.read(n)
            if hashlib.sha256(b).hexdigest() in known:
                continue                       # the one member already counted above
            d = tempfile.mkdtemp(dir=T)
            p = os.path.join(d, os.path.basename(n).replace("(", "_").replace(")", "_"))
            open(p, "wb").write(b)
            try:
                s = flow.import_dump(c, p)
            except Exception as e:  # noqa: BLE001
                rows.append({"set": "issue 1196 archive (label: SAYZON F35, unverified)", "item": n, "truth": "not-in-database",
                             "verdict": "import failed: %s" % e})
                continue
            h = s.load("hypotheses.json")
            r = s.load("result.json")
            pk = next((f["value"]["quality"]["parsed"] for f in r["findings"] if f["id"] == "import_parse"), 0)
            if not pk:
                continue
            rows.append({"set": "issue 1196 archive (label: SAYZON F35, unverified)", "item": n, "truth": "not-in-database",
                         "named": h["leading"] if h.get("named") else [], "uncontradicted": len(h["consistent"]),
                         "verdict": judge(h, "not-in-database"), "packets": pk})
for name, path in (("18 Dec link (S04 result, RECORDED)", None), ("S06 demo250k (SIMULATED)",
                   os.path.join(R, "host", "tests", "data", "hypotheses", "S06_demo250k_result_SIMULATED.json"))):
    if path:
        rk = hyp.rank(hyp.observation(json.load(open(path, encoding="utf-8"))))
        rows.append({"set": "sessions", "item": name, "truth": "not-in-database", "named": rk["leading"] if rk["named"] else [],
                     "uncontradicted": len(rk["consistent"]), "verdict": judge(rk, "not-in-database")})
out["rule"] = hyp.rank({})["naming_rule"]
from collections import Counter  # noqa: E402
for r in rows:
    out["sets"].setdefault(r["set"], []).append(r)
summary = {k: dict(Counter(x["verdict"].split(" (")[0] if x["verdict"].startswith(("abstained", "named")) else x["verdict"] for x in v))
           for k, v in out["sets"].items()}
out["summary"] = summary
print(json.dumps(summary, indent=1))
for r in rows:
    if r["verdict"].startswith(("FALSE", "correct", "ambiguous", "abstained (missed", "named")):
        print("%-44s %-48s %-28s %s" % (r["set"][:44], r["item"][-48:], r["verdict"], r.get("named")))
if "--out" in sys.argv:
    json.dump(out, open(sys.argv[sys.argv.index("--out") + 1], "w"), indent=1)
