#!/usr/bin/env python3
"""Label-agnostic import and the hypothesis layer on REAL dumps: the XN297Dump text files recovered from the upstream
project's public history (held-out: none was used to develop the parsers' callers or the engine). RECORDED data,
payload level. Needs the git checkout (the research folder is not in the package).

Scoring uses the census grouping of those files (in-family = SGF22 family) ONLY here, after each blind result is
frozen. Reports parse coverage, abstentions, conflicts and false leads."""
import hashlib
import json
import os
import shutil
import sys
import tempfile

H = os.path.dirname(os.path.abspath(__file__))
R = os.path.abspath(os.path.join(H, "..", "..", ".."))
D = os.path.join(R, "research", "UPSTREAM_MOD4_CENSUS", "NEWLY_RECOVERED_PRIMARY_CAPTURES")
if not os.path.isdir(D):
    print("SKIPPED: needs the git checkout with the research folder")
    sys.exit(0)
sys.path[:0] = [os.path.join(H, "..", "imports"), os.path.join(H, "..", "hdcoll"), os.path.join(H, "..", "hypotheses")]
import flow  # noqa: E402
import formats as FM  # noqa: E402
import hyp as HY  # noqa: E402
import store as ST  # noqa: E402

fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


def load(s, name):
    return json.load(open(os.path.join(s.latest_analysis(), name), encoding="utf-8"))


m = json.load(open(os.path.join(R, "hopdiag-ng", "corpus", "REAL_CAPTURE_MANIFEST.json"), encoding="utf-8"))
dumps = {}
for i in m["items"]:
    if "xn297dump text" in i["format"] and i["group"] in ("upstream_recovered", "hdng_fixtures_other"):
        dumps.setdefault(i["sha256"], i)
T = tempfile.mkdtemp(prefix="hdng_imp_")
c = ST.Store(T).create("real dumps")
rows, tot, parsed = [], 0, 0
for sha, i in sorted(dumps.items(), key=lambda kv: kv[1]["path"]):
    p = os.path.join(R, i["path"])
    before = hashlib.sha256(open(p, "rb").read()).hexdigest()
    s = flow.import_dump(c, p)
    r, h = load(s, "result.json"), load(s, "hypotheses.json")
    q = next(f for f in r["findings"] if f["id"] == "import_parse")["value"]["quality"]
    tot += q["record_lines"]
    parsed += q["parsed"]
    rows.append((i, s, r, h, q, before == hashlib.sha256(open(p, "rb").read()).hexdigest() and (before == sha or hashlib.sha256(open(p, "rb").read().replace(b"\r\n", b"\n")).hexdigest() == sha)))
check(len(rows) == 19, "%d distinct real dumps imported (23 files, 4 are byte-identical copies)" % len(rows))
check(all(x[5] for x in rows), "every original file is unchanged and matches its manifest hash")
check(parsed == tot - 1 and tot > 30000, "packet lines parsed: %d of %d (malformed: %d)" % (parsed, tot, tot - parsed))
check(all(f["provenance"] == "RECORDED" for x in rows for f in x[2]["findings"]), "every finding from an imported file is labelled RECORDED")
check(all("not_possible" in next(f for f in x[2]["findings"] if f["id"] == "import_parse")["value"] for x in rows),
      "each import states which analyses the file cannot support (payload-level dump: no sync, scrambling or frame-check discovery)")

# ---------------------------------------------------------------- scoring against the census grouping (after the freeze)
inf = [x for x in rows if "/in_family_stock/" in x[0]["path"]]
big = [x for x in inf if x[4]["parsed"] >= 30]
lead = {os.path.basename(x[0]["path"])[:28]: [c["protocol"] for c in x[3]["consistent"][:1]] for x in big}   # hypotheses/3: first listed
hit = [k for k, v in lead.items() if "SGF22" in v]
print("     in-family dumps with >= 30 packets: %d; SGF22 among the leading candidates in %d; unique leader in %d" % (
    len(big), len(hit), sum(v == ["SGF22"] for v in lead.values())))
for k, v in lead.items():
    if "SGF22" not in v:
        print("     MISS  %s -> leading %s" % (k, v[:6]))
named_ok = [x for x in big if x[3]["named"] and x[3]["leading"] == ["SGF22"]]
check(len(hit) >= 4 and len(named_ok) >= 4 and all(x[3]["leading"] in ([], ["SGF22"]) for x in big),
      "in-family dumps: SGF22 listed first in %d of %d and named in %d (period corroborated by the channel table); nothing else named"
      % (len(hit), len(big), len(named_ok)))
out = [x for x in rows if "/out_of_family_stock/" in x[0]["path"]]
fp = [os.path.basename(x[0]["path"])[:24] for x in out if x[3]["leading"] == ["SGF22"]]
own_named = [x[3]["leading"] for x in rows if "user_own_f35" in x[0]["path"] and x[3]["named"]]
check(not own_named, "the operator's F35 dumps (form not in the database) are not named as any protocol (%s)" % own_named)
check(not fp, "no out-of-family dump gets SGF22 as its only leading candidate (false positives: %s)" % fp)
own = [x for x in rows if "user_own_f35" in x[0]["path"]]
print("     the operator's own F35 dumps: leading %s. The F35 form is not in the database commit, so these are FALSE LEADS that the layer"
      " cannot detect; it calls them 'consistent', never confirmed" % [x[3]["leading"][:4] for x in own])
check(all("confirm" not in json.dumps(x[3]["confidence_statement"]).lower() and "probability" in x[3]["confidence_statement"] for x in rows),
      "no ranking is called a confirmation and none carries a probability")
check(all(all(s_["source"]["commit"] and s_["source"]["file"] for c_ in x[3]["consistent"][:3] for s_ in c_["supports"]) for x in rows),
      "every supporting statement cites the database commit and source file")

# ---------------------------------------------------------------- labels: correct, wrong, partial, none
src = os.path.join(R, big[0][0]["path"])
base = big[0][2]


def blind_of(s):
    return [(f["id"], f["label"], f["statement"]) for f in load(s, "result.json")["findings"]]


cases = {}
for tag, fname, lab in (("correct", "capture_a.txt", "SGF22"), ("wrong", "Bayang_capture.txt", "Bayang"), ("partial", "J20_plane.txt", "J20"), ("none", "x.txt", "")):
    p = os.path.join(T, fname)
    shutil.copyfile(src, p)
    cases[tag] = flow.import_dump(c, p, user_labels=lab)
ref = blind_of(cases["none"])
check(all(blind_of(s) == ref for s in cases.values()) and ref == [(f["id"], f["label"], f["statement"]) for f in base["findings"]],
      "the blind result is identical whatever the file is called or labelled (4 imports of the same bytes)")
lc = {k: load(s, "label_comparison.json") for k, s in cases.items()}
v = [o for o in lc["correct"]["comparison"] if o["label"] == "SGF22"][0]["verdict"]
check(v.startswith("consistent") and "not a confirmation" in v, "correct label: %s" % v)
w = [o for o in lc["wrong"]["comparison"] if o["label"] == "Bayang" and o["source"] == "from_user"][0]
check("CONFLICT" in w["verdict"] and any(x["feature"] == "payload_bytes" for x in w["contradictions"]),
      "wrong label: %s (%s)" % (w["verdict"], ["%s: observed %s, source says %s" % (x["feature"], x["observed"], x["source_says"]) for x in w["contradictions"]][:2]))
check(any(o["label"] == "Bayang" and o["source"] == "from_file_name" and "CONFLICT" in o["verdict"] for o in lc["wrong"]["comparison"]), "a wrong protocol name in the FILE NAME is flagged the same way")
pz = [o for o in lc["partial"]["comparison"] if o["label"] == "J20" and o["source"] == "from_user"][0]["verdict"]
check("cannot be checked" in pz, "label that is not a protocol name: %s" % pz)
check(lc["none"]["comparison"] == [] or all("not a protocol" in o["verdict"] for o in lc["none"]["comparison"]), "no label: nothing to compare, blind result stands alone")
check(all(l["result_sha256"] == open(os.path.join(s.latest_analysis(), "result.sha256")).read().split()[0] for l, s in zip(lc.values(), cases.values())),
      "label comparisons were made against the frozen result hash")

# ---------------------------------------------------------------- not enough information: the limit is reported
thin = next(x for x in rows if "wiilover22_inline" in x[0]["path"])
fam = [f for f in thin[2]["findings"] if f["id"].startswith("family_") and f["id"].count("_") == 1]
check(all(f["label"] == "UNRESOLVED" and "too few" in f["statement"] for f in fam) and thin[4]["parsed"] <= 8,
      "a dump with %d packet lines: families left unresolved as too few to analyse" % thin[4]["parsed"])
code = os.path.join(D, "contributor_code", sorted(os.listdir(os.path.join(D, "contributor_code")))[0])
s = flow.import_dump(c, code, user_labels="SGF22")
r = load(s, "result.json")
check(len(r["findings"]) == 1 and r["findings"][0]["label"] == "UNRESOLVED" and "no packet could be parsed" in r["findings"][0]["statement"]
      and load(s, "hypotheses.json")["abstain"], "a file that is not a capture (source code): nothing parsed, nothing claimed, hypotheses abstain")
check(load(s, "label_comparison.json")["comparison"][0]["verdict"].startswith("unresolved"), "its label SGF22 stays unresolved: nothing comparable")

# ---------------------------------------------------------------- experiment selection
h = big[0][3]
ne = h["next_experiment"]
# hypotheses/2: a single named candidate is still tested against the not-in-database alternative
check(ne["abstain"] or ne["alternative"] and ne["choice"]["if_none_match"],
      "the experiment (if any) is chosen against the not-in-database alternative (%s)" % (ne.get("reason") or ne["choice"]["experiment"]))
amb = next(x for x in out if len(x[3]["consistent"]) >= 3)
ne = amb[3]["next_experiment"]
check(not ne["abstain"] and ne["choice"]["separates"] and len(ne["choice"]["predictions"]) >= 2 and ne["choice"]["expected_survivors"] < len(ne["candidates"])
      and ne["choice"]["inconclusive_if"] and ne["choice"]["feasibility"],
      "ambiguous real dump (%d candidates %s): proposes '%s', expected survivors %.2f, with predictions, feasibility and the inconclusive case" % (
          len(ne["candidates"]), ne["candidates"][:4], ne["choice"]["experiment"], ne["choice"]["expected_survivors"]))
same = [t for t in ne["considered"] if not t["separates"]]
check(all(t.get("reason") for t in same), "experiments that cannot separate the candidates are listed with the reason (%d)" % len(same))
# candidates that predict the same for everything -> abstain
obs = {"bitrate": {"values": [1_000_000], "from": "tool", "evidence": ["A001"], "note": None}}
rk = HY.rank(obs)
two = [c_ for c_ in rk["consistent"] if c_["protocol"] in ("MT99XX", "MT99XX2")]
rk2 = dict(rk, consistent=two, leading=[c_["protocol"] for c_ in two])
P = [HY.predictions(p) for p in HY.protocols() if p["protocol_name"] in rk2["leading"]]
ident = len(P) == 2 and all(json.dumps(P[0].get(k, [None])[0]) == json.dumps(P[1].get(k, [None])[0]) for k in ("payload_bytes", "packet_period_us", "channels", "bind_channels"))
ne2 = HY.next_experiment(rk2)
# hypotheses/2: identical predictions cannot separate the two, but can still eliminate both against the not-in-database alternative
check(all(len(p["predicted_by"]) == 2 for p in ne2["choice"]["predictions"]) if ident and not ne2["abstain"] else True,
      "two candidates with identical cited predictions: no outcome separates them; only the not-in-database alternative is tested (%s)" % ("tested" if ident else "these two differ in the database: case not available, not tested"))
# refusal / missing data: an experiment whose answer already exists in a recording is taken from the recording
ne3 = HY.next_experiment(amb[3], available=[ne["choice"]["experiment"]])
check(ne3["choice"]["from_existing_recording"] and "existing recording" in ne3["why"], "when a recording can answer the chosen experiment, the operator is not asked")
shutil.rmtree(T, ignore_errors=True)
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
