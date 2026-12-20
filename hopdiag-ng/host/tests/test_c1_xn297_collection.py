#!/usr/bin/env python3
"""C1 offline gate: a guided collection of an XN297-family transmitter on the IRX4 path (simulated module) continues
past the chip-family framing into the link: start-up frames, link channel, bind transition, check coverage, hop
membership, guided control steps (attribution), byte roles and timing. Every capture is kept as an immutable raw
record. The general engine holds no F35 / SAYZON protocol values (the F35 recordings are regression references only)."""
import os
import re
import sys
import tempfile

H = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
ROOT = os.path.join(H, "..")
for d in ("hdcoll", "passive", "irx4", "instruments", "imports", "hypotheses"):
    sys.path.insert(0, os.path.join(H, d))
sys.path.insert(0, os.path.join(ROOT, "sim"))
import runner as RN  # noqa: E402
import store as ST  # noqa: E402

fails = 0


def check(ok, msg):
    global fails
    print(("PASS " if ok else "FAIL ") + msg)
    fails += not ok


CTL = [("throttle", "oneway"), ("steering", "centred")]
st = ST.Store(tempfile.mkdtemp())
c = st.create("c1-xn297", controls=[list(x) for x in CTL])
s = c.new_session("sim", {"kind": "irx4-sim", "world": "xn297_1m"}, {"seconds": 2.0, "autonomous": True, "loop_budget": 16})
r = RN.Runner(s, "sim", controls=CTL, seconds=2.0, world="xn297_1m", auto_operator=True, autonomous=True, loop_budget=16)
r.run()
check(r.status == "finished" and not r.error, "session finished (%s, %s)" % (r.status, r.error))
F = {f["id"]: f for f in r.engine.findings}
for fid in ("fast_framing", "frames_tx_on", "frames_startup", "link_channel", "bind_transition", "check_coverage",
            "membership_link_rest", "fields", "byte_roles", "timing"):
    check(fid in F and F[fid]["label"] in ("MEASURED", "DERIVED"), "%s established (%s)" % (fid, F.get(fid, {}).get("label")))
fl = F.get("fields", {}).get("value", {}).get("assigned", {})
check(set(fl) == {"throttle", "steering"} and all(fl.values()), "each declared control attributed to payload bytes: %s" % fl)
hop = F.get("membership_link_rest", {}).get("value", {}).get("hop_set", [])
check(len(hop) >= 2, "hop channels found without a level reading (nRF24): %s" % hop)
roles = F.get("membership_link_rest", {}).get("value", {}).get("roles", [])
check(all(x["label"] == "INFERRED" for x in roles if x["role"] == "hop_channel" and x.get("delta_db") is None and "no level" in x.get("why", "")),
      "level-less hop roles are labelled INFERRED")
caps = len(s.index())
check(caps == len(r.engine.acq) and caps > 0, "every acquisition stored as an immutable raw capture (%d)" % caps)
ver = s.verify() if hasattr(s, "verify") else None
check(ver is None or not ver.get("problems"), "stored captures verify against their SHA-256: %s" % (ver and ver.get("problems")))

# no F35 / SAYZON protocol values in the general engine
src = ""
for p in ("passive/engine.py", "passive/extra_stages.py", "passive/emitters.py", "hdcoll/autoloop.py", "hdcoll/runner.py"):
    src += open(os.path.join(H, p), encoding="utf-8").read()
check(not re.search(r"(?i)\b(f35|sgf22|sayzon)\b", src), "no F35 / SGF22 / SAYZON names in the general engine")
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
