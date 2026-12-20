#!/usr/bin/env python3
"""Contributor recorder gate (simulated module, generic XN297 aircraft; no real product modelled):
  - the built-in profile runs end to end through the discovery engine: bind, link, every profile step in order;
  - every guided step is armed before its action (the NOW prompt comes while the capture runs);
  - a step whose recording receives nothing triggers a channel re-check, ONE corrective instruction and a repeat
    option; every attempt is kept as a raw capture; the best attempt is used;
  - optional controls can be skipped;
  - the page's step view (host/hdcoll/contrib.py) maps prompts and captures onto the profile's steps;
  - the profile names switches and buttons physically (no function assumed)."""
import json
import os
import re
import sys
import tempfile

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


class DeadRudderLeft(DW.Xn297Aircraft):
    """the link goes silent while the rudder is held left (as a capture on the wrong channel would look)"""

    def frames_between(self, t0, t1):
        return [] if self.phase == "link_rudder_left" else super().frames_between(t0, t1)


DW.WORLDS["xn297_aircraft_deadrudder"] = DeadRudderLeft

prof = RN.load_profile("sayzon_aircraft")
ctl = RN.profile_controls(prof)

# profile: physical names, no assumed functions for switches / buttons
labels = " ".join(c["label"] for c in prof["controls"] if c["kind"] in ("switch3", "press", "hold", "free"))
check(not re.search(r"(?i)hover|circl|x-?pilot|stabili|flip|rate|mode switch|lights?\b", labels),
      "switches and buttons are named physically: %s" % labels)
check([c["id"] for c in prof["controls"] if not c.get("optional")] == ["throttle", "elevator", "rudder", "aileron"],
      "the four primary controls are mandatory, everything else optional")
check({c["kind"] for c in prof["controls"] if c["id"] in ("elevator", "rudder", "aileron")} == {"centred"} and
      prof["controls"][0]["kind"] == "oneway", "throttle one-way; elevator, rudder, aileron self-centring")

answers = []


class Op:
    """the page: armed prompts are acknowledged, every offer accepted except 'other' (skipped), retries repeated"""


st = ST.Store(tempfile.mkdtemp())
c = st.create("contrib-test", controls=[list(x) for x in ctl])
s = c.new_session("sim", {"kind": "irx4-sim", "world": "xn297_aircraft_deadrudder"},
                  {"seconds": 2.0, "autonomous": False, "profile": "sayzon_aircraft"})
r = RN.Runner(s, "sim", controls=ctl, seconds=2.0, world="xn297_aircraft_deadrudder", auto_operator=False, autonomous=False,
              budget=260, profile=prof)


def hook(phase, prompt, controls):
    answers.append((phase, prompt))
    ans = "skip" if phase == "offer_other" else "done"
    import threading  # noqa: PLC0415
    threading.Timer(0.05, lambda: r.answer(ans)).start()


r._op_hook = hook
r.run()
check(r.status == "finished" and not r.error, "session finished (%s %s)" % (r.status, r.error))
eng = r.engine
F = {f["id"]: f for f in eng.findings}
check(F.get("bind_transition", {}).get("label") == "MEASURED", "bind and operational link distinguished")
check(F.get("fields", {}).get("label") in ("MEASURED", "INFERRED"), "fields: %s" % F.get("fields", {}).get("statement", "")[:150])
asg = F.get("fields", {}).get("value", {}).get("assigned", {})
check(all(k in asg for k in ("throttle", "elevator", "aileron")), "primary controls attributed: %s" % sorted(asg))
check(F["fields"]["value"].get("skipped_by_operator") == ["other"], "skipped optional control recorded")

ph = [p for p, _ in answers]
# armed: every NOW prompt says the capture is already running
now = [(p, t) for p, t in answers if t.startswith("NOW:")]
steps_acq = [a for a in eng.acq if a["question"] == "Q9 fields"]
check(now and steps_acq and all("operator action during the capture" in a["reason"] or "armed before the operator action" in a["reason"]
                                for a in steps_acq), "%d step actions asked while armed (%d step captures)" % (len(now), len(steps_acq)))
check(all(CV.prompt_kind(p, t) == "armed" for p, t in now), "the page treats every NOW prompt as armed (no button)")
# retry path on rudder=left
rl = [a for a in eng.acq if (a.get("link_quality") or {}).get("step") == "rudder=left"]
check(len(rl) == 3 and all(a["link_quality"]["verdict"] == "empty" for a in rl), "rudder=left: 3 attempts kept, all empty")
rc = [a for a in eng.acq if (a.get("link_quality") or {}).get("step") == "channel re-check"]
check(len(rc) >= 2, "channel re-check after an empty recording (%d short captures)" % len(rc))
retry = [t for p, t in answers if p.startswith("retry_rudder_left")]
check(len(retry) == 2 and all("record this step again" in t for t in retry) and len({t.split("[")[0] for t in retry}) == 1,
      "one corrective instruction, repeat offered twice")
others = [a for a in eng.acq if (a.get("link_quality") or {}).get("verdict") == "useful"]
check(len(others) >= 20, "other steps useful (%d)" % len(others))
# order of the profile
order = [p.split("_")[1] for p in ph if p.startswith("ready_")]
seen = list(dict.fromkeys(order))
check(seen == ["throttle", "elevator", "rudder", "aileron", "switch3", "shoulder", "shoulderlong", "trimthr", "trimele",
               "trimrud", "trimail"], "steps in profile order: %s" % seen)
check(ph[-1] == "final_off" and eng.acq[-1]["request"]["kind"] in ("rssiscan", "survey") or eng.acq[-1]["question"] == "Q1 energy",
      "final baseline last (%s, %s)" % (ph[-1], eng.acq[-1]["question"]))
# every acquisition stored
check(len(s.index()) == len(eng.acq), "every attempt stored as a raw capture (%d)" % len(eng.acq))

# the page's view
v = CV.view(r, prof)
S = {x["id"]: x for x in v["steps"]}
check(S["rudder"]["status"] == "done" and any(not a["good"] for a in S["rudder"]["attempts"]),
      "rudder: failed attempts shown, step done after the right-hand position")
check(S["other"]["status"] == "skipped", "other: skipped")
check(all(S[k]["status"] == "done" for k in ("baseline", "tx_alone", "bind", "link", "throttle", "elevator", "aileron", "final")),
      "required steps done: %s" % {k: S[k]["status"] for k in S})
check(any(a["verdict"] == "bind_seen" for a in S["bind"]["attempts"]), "bind capture judged")
json.dumps(v, default=str)
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
