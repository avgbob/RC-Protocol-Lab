#!/usr/bin/env python3
"""Frozen physical regression: the two SAYZON P-51 contributor sessions (app 0.5.2-candidate, IRX4 Plus with hdng-rx
0.3.1, stock mode-1 transmitter). Physical protocol-family validation case, not a held-out set. Offline checks only:
  - recordings intact (session index; every export-manifest entry), both runs;
  - identity derivation: the family model gives link address 550800148f and channels {21, 52, 36, 68} from the A1 bind
    payload a100000000080014 alone and from the address alone; the session measured that same address;
  - channel membership: in both runs the four predicted channels each carry many control frames (re-analysis), the
    session's own family_model finding says CONFIRMED, and the guided steps ran on one of the four;
  - primary control attribution (run 2, every required step complete): throttle b1, rudder b2, elevator b3, aileron b4,
    3-position switch b5, all MEASURED; run 1: aileron b4 and rudder b2 MEASURED."""
import hashlib
import json
import os
import sys

H = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
F = os.path.join(H, "..", "tests", "fixtures", "c1_hw_20261219")
sys.path[:0] = [os.path.join(H, d) for d in ("xn297probe", "passive", "blindrf", "hypotheses")] + [os.path.join(H, "..", "tools")]
import family_models as FM  # noqa: E402
import reanalyse_xn297_session as R  # noqa: E402

fails = 0
HOPS = {21, 52, 36, 68}
RUNS = {"P51-R1-20261220-100101": (143, 303, 36), "P51-R2-20261220-105630": (114, 245, 21)}


def check(ok, msg):
    global fails
    print(("PASS " if ok else "FAIL ") + msg, flush=True)
    fails += not ok


for p in (FM.predict(bind_payloads=[bytes.fromhex("a100000000080014")]), FM.predict(address="550800148f")):
    v = [x for x in p if x["model"] == "sgf22-v13-identity"]
    check(len(v) == 1 and v[0]["operational_address"] == "550800148f" and set(v[0]["channels"]) == HOPS,
          "identity derivation (%s): %s" % (v[0]["from"] if v else None, [(x["operational_address"], x["channels"]) for x in v]))

res = {}
for name, (ncap, nman, guided) in RUNS.items():
    S = os.path.join(F, name)
    C = os.path.join(S, "captures")
    idx = [json.loads(l) for l in open(os.path.join(C, "index.jsonl"))]
    bad = [r["id"] for r in idx if hashlib.sha256(open(os.path.join(C, r["id"] + ".lines"), "rb").read()).hexdigest() != r["lines_sha256"]]
    check(len(idx) == ncap and not bad, "%s: %d recordings intact (%s)" % (name, ncap, bad[:3]))
    man = [l.split("  ", 1) for l in open(os.path.join(S, "SHA256SUMS.txt")).read().splitlines() if l]
    mbad = [f for h, f in man if hashlib.sha256(open(os.path.join(S, f.split("/", 2)[-1] if f.startswith("sessions/") else f), "rb").read()).hexdigest() != h]
    check(len(man) == nman and not mbad, "%s: export manifest, %d entries verify (%s)" % (name, nman, mbad[:3]))
    fd = {f["id"]: f for f in json.load(open(os.path.join(S, "analysis", "001", "result.json")))["findings"]}
    check("550800148f" in fd["bind_transition"]["statement"] and "CONFIRMED" in fd["family_model"]["statement"],
          "%s: measured address 550800148f, %s" % (name, fd["family_model"]["statement"][:110]))
    r = res[name] = R.analyse(S, "550800148f")
    per = {int(c): v["op_frames"] for c, v in r["channels"].items()}
    check(all(per.get(c, 0) >= 150 for c in HOPS), "%s: control frames on the predicted channels %s" % (name, {c: per.get(c, 0) for c in sorted(HOPS)}))
    top = sorted(per, key=per.get, reverse=True)[:4]
    check(set(top) == HOPS and per[guided] == max(per.values()), "%s: four busiest channels %s, guided steps on ch %d" % (name, top, guided))


def has(a, ctl, b):
    return any(x["byte"] == b and x["label"] == "MEASURED" for x in a.get(ctl, []))


a2 = res["P51-R2-20261220-105630"]["assignments"]
for ctl, b in (("throttle", 1), ("rudder", 2), ("elevator", 3), ("aileron", 4), ("switch3", 5)):
    check(has(a2, ctl, b), "run 2: %s -> byte %d MEASURED (%s)" % (ctl, b, [(x["byte"], x["label"]) for x in a2.get(ctl, [])]))
a1 = res["P51-R1-20261220-100101"]["assignments"]
for ctl, b in (("aileron", 4), ("rudder", 2)):
    check(has(a1, ctl, b), "run 1: %s -> byte %d MEASURED" % (ctl, b))
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
