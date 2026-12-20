#!/usr/bin/env python3
"""Contributor recorder when the protocol is NOT identified (simulated module, a transmitter whose frames do not close
any XN297 check): the guided steps are still recorded (armed, raw evidence kept), the step view reports what was
recorded, the session ends with the final baseline and the collection exports as a (partial) contribution."""
import os
import sys
import tempfile
import threading
import zipfile

H = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
ROOT = os.path.join(H, "..")
for d in ("hdcoll", "passive", "irx4", "instruments", "imports", "hypotheses"):
    sys.path.insert(0, os.path.join(H, d))
sys.path.insert(0, os.path.join(ROOT, "sim"))
import contrib as CV  # noqa: E402
import demo_worlds as DW  # noqa: E402
import runner as RN  # noqa: E402
import store as ST  # noqa: E402

fails = 0


def check(ok, msg):
    global fails
    print(("PASS " if ok else "FAIL ") + msg)
    fails += not ok


DW.WORLDS["xn297_noise"] = lambda: DW.Xn297World(name="xn297_noise", noise_only=True)
prof = RN.load_profile("sayzon_aircraft")
ctl = [("throttle", "oneway"), ("elevator", "centred")]
st = ST.Store(tempfile.mkdtemp())
c = st.create("evidence-only", controls=[list(x) for x in ctl])
s = c.new_session("sim", {"kind": "irx4-sim", "world": "xn297_noise"}, {"seconds": 2.0, "profile": "sayzon_aircraft"})
r = RN.Runner(s, "sim", controls=ctl, seconds=2.0, world="xn297_noise", autonomous=False, budget=200, profile=prof)
r._op_hook = lambda phase, prompt, controls: threading.Timer(0.05, lambda: r.answer("done")).start()
r.run()
check(r.status == "finished" and not r.error, "session finished without an identified protocol (%s %s)" % (r.status, r.error))
F = {f["id"]: f for f in r.engine.findings}
check(F.get("fast_framing", {}).get("label") in (None, "UNRESOLVED") and "evidence_only" in F,
      "no framing; evidence-only recording: %s" % F.get("evidence_only", {}).get("statement"))
ev = [a for a in r.engine.acq if a["question"] == "X3 evidence"]
check(len(ev) == 4 and all("operator action during the capture" in a["reason"] for a in ev), "4 steps recorded, armed")
check(r.engine.phases_visited[-1]["phase"] == "final_off", "final baseline")
v = CV.view(r, prof)
S = {x["id"]: x for x in v["steps"]}
check(all(a["raw"] for a in S["throttle"]["attempts"] if a["position"]), "evidence captures hold receptions: %s" % [a["raw"] for a in S["throttle"]["attempts"]])
check(S["throttle"]["readiness"] == "unchecked" and S["elevator"]["readiness"] == "unchecked" and not v["complete"],
      "steps recorded but not checkable; contribution not complete: %s" % [(x["id"], x["readiness"]) for x in v["incomplete_required"]])
z = c.export()
names = zipfile.ZipFile(z).namelist()
check(sum(n.endswith(".lines") for n in names) == len(r.engine.acq), "export holds every capture (%d)" % len(r.engine.acq))
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
