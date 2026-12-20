#!/usr/bin/env python3
"""Frozen physical regression: C1 session S03-20261220-021920 (IRX4 Plus, hdng-rx 0.3.1, SAYZON F35 stock transmitter).
The recordings are kept byte-exact (hashes checked against the session index). Checks the re-analysis rules:
  - channel choice: the original rule took ch 73 (first channel with >= 3 frames of the new address); the corrected
    rule takes the channel with the most link-identity frames in the membership survey (ch 12);
  - capture quality: the control/timing captures on ch 73 are judged off-channel / weak (raw receptions, almost no
    frames of the link identity, below the RPD level), not as useful packets;
  - bind: A056 holds the transmitter's bind frames, a different frame type before the link starts, and the first
    frame of the new link identity;
  - the follow-up planner accepts the XN297 chip preamble as a trustworthy sync.
No value from this session is used by the discovery code."""
import hashlib
import json
import os
import sys

H = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
S = os.path.join(H, "..", "tests", "fixtures", "c1_hw_20261219", "S03-20261220-021920")
for d in ("passive", "blindrf", "xn297probe", "hdcoll", "instruments"):
    sys.path.insert(0, os.path.join(H, d))
import extra_stages as X  # noqa: E402
import followup as FU  # noqa: E402

fails = 0


def check(ok, msg):
    global fails
    print(("PASS " if ok else "FAIL ") + msg)
    fails += not ok


C = os.path.join(S, "captures")
idx = [json.loads(l) for l in open(os.path.join(C, "index.jsonl"))]
bad = [r["id"] for r in idx if hashlib.sha256(open(os.path.join(C, r["id"] + ".lines"), "rb").read()).hexdigest()
       != r["lines_sha256"]]
check(not bad and len(idx) == 96, "96 recordings intact against the session index (%s)" % bad[:3])
orig = hashlib.sha256(open(os.path.join(S, "original_result.json"), "rb").read()).hexdigest()
check(orig == open(os.path.join(S, "original_result.sha256")).read().split()[0], "original result preserved")


def lines(a):
    return open(os.path.join(C, a + ".lines")).read().splitlines()


def req(a):
    return json.load(open(os.path.join(C, a + ".json"))).get("request", {})


R = json.load(open(os.path.join(S, "original_result.json")))
F = {f["id"]: f for f in R["findings"]}
link_addr = F["bind_transition"]["value"]["link_address"]
bind_addr = F["bind_transition"]["value"]["bind_address"]
check(F["link_channel"]["value"]["ch"] == 73, "original run chose ch 73 (the defect being regressed)")
# membership survey re-judged on identity frames
mem = {}
for r in idx:
    q = req(r["id"])
    if r["phase"] == "link_rest" and q.get("kind") == "rxraw" and q.get("seconds") == 2:
        mem[q["ch"]] = X.xn297_capture_quality(lines(r["id"]), link_addr)
best = max(mem, key=lambda c: mem[c]["identity_frames"])
check(best == 12 and mem[12]["identity_frames"] >= 100 and mem[27]["identity_frames"] >= 70,
      "corrected choice: ch %d (%d identity frames); ch 27: %d; ch 73: %d" % (
          best, mem[best]["identity_frames"], mem[27]["identity_frames"], mem[73]["identity_frames"]))
check(mem[73]["verdict"] in ("off_channel", "weak") and mem[73]["rpd_above"] == 0,
      "ch 73 membership capture judged %s (raw %d, identity %d, none above RPD)" % (
          mem[73]["verdict"], mem[73]["raw"], mem[73]["identity_frames"]))
ctl = [r["id"] for r in idx if r["phase"].startswith("link_") and r["phase"] != "link_rest"]
qs = [X.xn297_capture_quality(lines(a), link_addr) for a in ctl]
check(all(q["verdict"] != "useful" for q in qs),
      "all %d control captures on ch 73 judged not useful: %s" % (len(ctl), [q["verdict"] for q in qs]))
# bind capture
qb = X.xn297_capture_quality(lines("A056"), bind_addr)
ql = X.xn297_capture_quality(lines("A056"), link_addr)
check(qb["identity_frames"] >= 170 and qb["distinct_payloads"] >= 2 and ql["identity_frames"] >= 1,
      "A056: %d bind-identity frames, %d distinct payloads; %d frame(s) of the new link identity" % (
          qb["identity_frames"], qb["distinct_payloads"], ql["identity_frames"]))
# follow-up planner: the XN297 chip preamble is a trustworthy sync
ev = FU.evidence(R["findings"], {"sync": "710f55", "cell": {"kind": "xn297"}})
check(ev.get("sync", (None,))[0] == "710f55", "follow-up planner accepts the XN297 preamble sync: %s" % (ev.get("sync"),))
# first-byte filtering (independent review): A062 carries 105 validated frames of the link identity whose FIRST byte
# changes (sequence-like). The guided-step frame selection for an XN297 link keeps them all (identity + framing);
# the former rule (first byte equal to a reference frame's) kept 5.
import xn297_py  # noqa: E402
import engine as EN  # noqa: E402
_p = []
for _l in open(os.path.join(C, "A062.lines")):
    _w = _l.split()
    if _w and _w[0] == "@raw" and len(_w) >= 4:
        try:
            _x = next(iter(xn297_py.probe(bytes.fromhex(_w[3]), max_out=4)), None)
        except ValueError:
            continue
        if _x and _x["addr"] == "550800b1fd":
            _p.append({"plaintext": bytes.fromhex(_x["payload"])})
_fake = type("E", (), {"k": {"cell": {"kind": "xn297", "address": "550800b1fd"}}})()
_kept = EN.Engine.step_frames(_fake, _p, [_p[0]["plaintext"]])
_old = [o for o in _p if o["plaintext"][:1] == _p[0]["plaintext"][:1]]
check(len(_p) == 105 and len(_kept) == 105 and len(_old) <= 6,
      "A062: %d validated link frames, all kept by the XN297 step selection (first-byte rule kept %d)" % (len(_kept), len(_old)))
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
