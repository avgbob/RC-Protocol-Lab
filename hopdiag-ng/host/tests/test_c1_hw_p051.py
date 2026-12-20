#!/usr/bin/env python3
"""Frozen physical regression: contributor-recorder session P051-20261220-053251 (app 0.5.1-candidate, IRX4 Plus with
hdng-rx 0.3.1, SAYZON F-35 stock transmitter). Offline checks of the corrected frame-class handling against what this
session recorded; it cannot show what the corrected hop inventory would receive on the air.
  - recordings intact (session index; all 341 export-manifest entries);
  - frame classes of the link identity 550800b1fd: 9-byte 518, 1-byte 2166, 0-byte 1801; operational class = 9 by the
    engine's rule (most distinct payloads);
  - channel ranking over the membership captures: by all identity frames ch 57 wins (the session's choice); by the
    operational class ch 26 wins (12 control frames against 1 on ch 57);
  - the re-analysis (tools/reanalyse_xn297_session.py) attributes aileron to byte 4 (MEASURED, both endpoints), keeps
    byte 5 out as a session-wide change, and lists channels 12, 27 and 42 as never captured in the link phases;
  - S03 comparison on the same settings: ch 57 gave about 1 control frame per second in both sessions, ch 12 gave
    52.5 per second in S03 (never captured here)."""
import hashlib
import json
import os
import sys
from collections import Counter

H = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
F = os.path.join(H, "..", "tests", "fixtures", "c1_hw_20261219")
S = os.path.join(F, "P051-20261220-053251")
sys.path[:0] = [os.path.join(H, d) for d in ("xn297probe", "passive", "blindrf")] + [os.path.join(H, "..", "tools")]
import engine as E  # noqa: E402
import reanalyse_xn297_session as R  # noqa: E402

fails = 0


def check(ok, msg):
    global fails
    print(("PASS " if ok else "FAIL ") + msg, flush=True)
    fails += not ok


C = os.path.join(S, "captures")
idx = [json.loads(l) for l in open(os.path.join(C, "index.jsonl"))]
bad = [r["id"] for r in idx if hashlib.sha256(open(os.path.join(C, r["id"] + ".lines"), "rb").read()).hexdigest() != r["lines_sha256"]]
check(len(idx) == 162 and not bad, "162 recordings intact against the session index (%s)" % bad[:3])
man = [l.split("  ", 1) for l in open(os.path.join(S, "SHA256SUMS.txt")).read().splitlines() if l]
mbad = [f for h, f in man if hashlib.sha256(open(os.path.join(S, f.split("/", 2)[-1] if f.startswith("sessions/") else f), "rb").read()).hexdigest() != h]
check(len(man) == 341 and not mbad, "export manifest: 341 entries verify (%s)" % mbad[:3])

r = R.analyse(S)
check(r["address"] == "550800b1fd" and r["op_len"] == 9, "link identity %s, operational class %s-byte" % (r["address"], r["op_len"]))
fc = {int(k): v["frames"] for k, v in r["frame_classes"].items()}
check(fc.get(9) == 518 and fc.get(1) == 2166 and fc.get(0) == 1801, "frame classes: %s" % fc)

caps = R.load_captures(S)
mem = [c for c in caps if c["meta"].get("phase") == "link_rest" and c["meta"]["request"].get("seconds") == 2
       and c["meta"]["request"].get("kind") == "rxraw" and "Q6" in (c["meta"].get("question") or "Q6")]
mf = [f for c in mem for f in R.frames(c["lines"]) if f["addr"] == "550800b1fd"]
op = E.operational_class([f["payload"] for f in mf])
alln, opn = Counter(f["ch"] for f in mf), Counter(f["ch"] for f in mf if len(f["payload"]) == op)
check(alln.most_common(1)[0][0] == 57 and opn.most_common(1)[0][0] == 26 and opn[57] == 1 and opn[26] == 12,
      "membership ranking: all frames -> ch 57 (%d), operational class -> ch 26 (%d vs %d on ch 57)" % (alln[57], opn[26], opn[57]))

a = r["assignments"]
check(any(x["byte"] == 4 and x["label"] == "MEASURED" for x in a.get("aileron", [])), "aileron -> byte 4 MEASURED: %s" % a.get("aileron"))
check("5" in r["drift_bytes"] and all(x["byte"] != 5 for v in a.values() for x in v), "byte 5 kept out (changed over the session)")
check({12, 27, 42} <= set(r["untested_link_channels"]), "channels 12, 27, 42 never captured in the link phases")
s03 = R.analyse(os.path.join(F, "S03-20261220-021920"), "550800b1fd")
c57 = (r["channels"]["57"]["op_per_s"], s03["channels"]["57"]["op_per_s"])
check(c57[0] < 2 and c57[1] < 2 and s03["channels"]["12"]["op_per_s"] > 40,
      "ch 57: %.2f / %.2f control frames per second (P051 / S03); S03 ch 12: %.1f per second" % (c57 + (s03["channels"]["12"]["op_per_s"],)))
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
