#!/usr/bin/env python3
"""Regression on the FIRST REAL BLIND HARDWARE RUN (PASSIVE_LIVE_20261218_152948, frozen; replayed from its own
transcript): the corrective rules must resolve offline what the recordings allow, and state the rest as open.

  1 the frozen originals are unchanged (FREEZE.sha256)
  2 the ch52 capture sets are recognised as mixtures and framing runs on the structural family
  3 the check is validated by POOLING the distinct frames of the acquisitions taken after the same sync
  4 discovery does not stop at a framing failure: the receiver-alone question is reached
  5 the empty start-up capture is UNRESOLVED (not 'no frames' as a fact about the link)
  6 no 'no clean decode' statement for a family that decodes cleanly"""
import hashlib
import json
import os
import sys

H = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(H, "..", "..")
sys.path.insert(0, os.path.join(H, "..", "passive"))
import replay_run as RR  # noqa: E402

fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


fz = os.path.join(ROOT, "results", "live_blind1_20261218")
bad = []
for l in open(os.path.join(fz, "FREEZE.sha256")).read().split("\n"):
    if l.strip():
        h, n = l.split(None, 1)
        p = os.path.join(fz, "frozen_PASSIVE_LIVE_20261218_152948", n.strip())
        if hashlib.sha256(open(p, "rb").read()).hexdigest() != h:
            bad.append(n)
check(not bad, "frozen originals unchanged %s" % bad)
res = RR.run(os.path.join(ROOT, "tests", "acceptance_corpus", "20261218_live_blind1"),
             [("throttle", "oneway"), ("steering", "centred")])
F = {f["id"]: f for f in res["findings"]}
check(any("isolate the dominant family" in d["choice"] for d in res["decisions"]), "mixture recognised; family isolated")
check(any(d["choice"] == "pooled validation" for d in res["decisions"]) and F.get("framing", {}).get("label") == "DERIVED",
      "check validated by pooling: %s" % F.get("framing", {}).get("statement", "")[:120])
fv = F.get("framing", {}).get("value", {})
check(fv.get("coded_bytes") == 30 and fv.get("effective_init") == "0x130F", "configuration 30 B, init 0x130F")
check("receiver_emission" in F or "receiver_emission_structural" in F, "receiver-alone question reached")
check(F.get("frames_startup", {}).get("label") == "UNRESOLVED", "empty start-up capture stated as UNRESOLVED")
check(not any("no clean decode" in f["statement"] for f in res["findings"]
              if "decodes cleanly" in json.dumps(f.get("value", {}))), "no contradictory clean/no-clean statements")
if "--json" in sys.argv:
    json.dump(res, open(sys.argv[sys.argv.index("--json") + 1], "w"), indent=1,
              default=lambda o: o.hex() if isinstance(o, bytes) else str(o))
print("FAIL" if fails else "PASS", fails)
sys.exit(1 if fails else 0)
