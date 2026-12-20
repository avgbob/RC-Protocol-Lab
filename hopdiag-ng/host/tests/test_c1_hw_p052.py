#!/usr/bin/env python3
"""Frozen physical regression: contributor-recorder session P052-20261220-071813 (app 0.5.2-candidate, IRX4 Plus with
hdng-rx 0.3.1, SAYZON F-35 stock transmitter; aircraft field left at its default). Offline checks of what this session
recorded and of the re-analysis of it:
  - recordings intact (session index; every export-manifest entry);
  - the session's own findings: link identity 550800b1fd, sgf22-v13-identity prediction confirmed, guided steps on ch 12;
  - the family model (host/hypotheses/family_models.py) predicts, from the measured address alone, channels that this
    session measured carrying control frames;
  - frame classes of the identity (9-byte control, 1- and 0-byte short); short frames only on ch 27 and, far fewer, ch 12;
  - re-analysis: ch 12 carries more than 40 control frames per second; aileron byte 4, elevator byte 3, rudder byte 2
    MEASURED; throttle on byte 1."""
import hashlib
import json
import os
import sys

H = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
F = os.path.join(H, "..", "tests", "fixtures", "c1_hw_20261219")
S = os.path.join(F, "P052-20261220-071813")
sys.path[:0] = [os.path.join(H, d) for d in ("xn297probe", "passive", "blindrf", "hypotheses")] + [os.path.join(H, "..", "tools")]
import engine as E  # noqa: E402,F401
import family_models as FM  # noqa: E402
import reanalyse_xn297_session as R  # noqa: E402

fails = 0


def check(ok, msg):
    global fails
    print(("PASS " if ok else "FAIL ") + msg, flush=True)
    fails += not ok


C = os.path.join(S, "captures")
idx = [json.loads(l) for l in open(os.path.join(C, "index.jsonl"))]
bad = [r["id"] for r in idx if hashlib.sha256(open(os.path.join(C, r["id"] + ".lines"), "rb").read()).hexdigest() != r["lines_sha256"]]
check(len(idx) == 107 and not bad, "107 recordings intact against the session index (%s)" % bad[:3])
man = [l.split("  ", 1) for l in open(os.path.join(S, "SHA256SUMS.txt")).read().splitlines() if l]
mbad = [f for h, f in man if hashlib.sha256(open(os.path.join(S, f.split("/", 2)[-1] if f.startswith("sessions/") else f), "rb").read()).hexdigest() != h]
check(len(man) == 231 and not mbad, "export manifest: 231 entries verify (%s)" % mbad[:3])

res = json.load(open(os.path.join(S, "analysis", "001", "result.json")))
fd = {f["id"]: f for f in res["findings"]}
check("550800b1fd" in fd["link_channel"]["statement"] and "ch 12" in fd["link_channel"]["statement"],
      "session finding: %s" % fd["link_channel"]["statement"])
check("CONFIRMED" in fd["family_model"]["statement"], "session finding: %s" % fd["family_model"]["statement"][:140])
q9 = [d for d in res["decisions"] if d.get("question") == "Q9 step quality"]
check(len(q9) == 8 and all("on ch 12" in d["reason"] for d in q9), "all 8 guided positions recorded on ch 12")

r = R.analyse(S)
check(r["address"] == "550800b1fd" and r["op_len"] == 9, "link identity %s, operational class %s-byte" % (r["address"], r["op_len"]))
fc = {int(k): v["frames"] for k, v in r["frame_classes"].items()}
check(fc.get(9, 0) > 10000 and fc.get(1) == 142 and fc.get(0) == 112, "frame classes: %s" % fc)
short = {c: v["short_per_s"] for c, v in r["channels"].items() if v.get("short_frames")}
check(set(short) <= {"12", "27"} and short.get("27", 0) > 10 * short.get("12", 0),
      "short frames only on ch 12 and 27, per second %s (ch 27 far more)" % short)

pred = FM.predict(address="550800b1fd")
pch = [set(p["channels"]) for p in pred if p.get("model") == "sgf22-v13-identity"]
seen = {int(c) for c, v in r["channels"].items() if v["op_frames"] >= 10}
check(pch and {12, 27, 42} <= pch[0] and seen & pch[0] == {12, 27, 42},
      "family model from the address alone: %s; measured with >= 10 control frames among them: %s" % (sorted(pch[0]) if pch else None, sorted(seen & (pch[0] if pch else set()))))
check(r["channels"]["12"]["op_per_s"] > 40, "ch 12: %.1f control frames per second" % r["channels"]["12"]["op_per_s"])

a = r["assignments"]
for ctl, b in (("aileron", 4), ("elevator", 3), ("rudder", 2)):
    check(any(x["byte"] == b and x["label"] == "MEASURED" for x in a.get(ctl, [])), "%s -> byte %d MEASURED: %s" % (ctl, b, a.get(ctl)))
check(any(x["byte"] == 1 for x in a.get("throttle", [])), "throttle -> byte 1: %s" % a.get("throttle"))
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
