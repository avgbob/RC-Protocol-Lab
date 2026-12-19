#!/usr/bin/env python3
"""End-to-end workflow regression: collection -> TX assessment (hdng-tx-service/1) -> missing evidence -> RX passive
follow-up -> reassessment. SIMULATION ONLY.

It checks that the follow-up IMPROVES the assessment, not merely that requests are exchanged:
  positive (demo250k): properties move from missing to a new frozen finding that still requires review; the ones no
    receive-only observation can establish stay missing, each with an explicit RX abstention; nothing is confirmed;
    acquisition success is kept apart from resolution (reassessment.property_dispositions);
  negative (esb1m, a 1 Mbit/s link outside the blind envelope): the parent result has no trustworthy rate or sync, so
    the planner abstains for the requests that need them and guesses no setting; nothing improves and that is reported.
"""
import hashlib
import os
import sys
import tempfile
from pathlib import Path

H = os.path.dirname(os.path.abspath(__file__))
R = os.path.abspath(os.path.join(H, "..", ".."))
sys.path[:0] = [os.path.join(R, "host", "hdcoll"), os.path.join(R, "host", "tx")]
import api  # noqa: E402  Codex's offline TX service: the only assessment entry point used here
import followup  # noqa: E402
import runner  # noqa: E402
import store  # noqa: E402

fails = 0
PROFILE = "two_motor_toy_aircraft"
CTL = [("throttle", "oneway"), ("steering", "centred")]


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


def tree(path):
    return {str(p.relative_to(path)): hashlib.sha256(p.read_bytes()).hexdigest() for p in Path(path).rglob("*") if p.is_file()}


def workflow(world):
    c = store.Store(tempfile.mkdtemp(prefix="hdng_fu_")).create("follow-up " + world, controls=CTL)
    parent = c.new_session("sim", {"kind": "irx4-sim", "world": world}, {"seconds": 2.0})
    r = runner.Runner(parent, "sim", controls=CTL, seconds=2, world=world, auto_operator=True)
    r.run()
    before = tree(parent.dir)
    initial = api.assess(parent, Path(parent.latest_analysis()).name, PROFILE)
    reqs = followup.read_requests(initial)
    child = c.new_session("sim", {"kind": "irx4-sim", "world": world}, {"seconds": 2.0, "followup_of": parent.id})
    r2 = runner.Runner(child, "sim", controls=CTL, seconds=2, world=world, auto_operator=True, parent=parent, followup=reqs)
    r2.run()
    updated = api.assess(child, Path(child.latest_analysis()).name, PROFILE, previous=initial)
    return c, parent, child, r, r2, before, initial, reqs, updated


# ---------------------------------------------------------------- positive
c, parent, child, r, r2, before, initial, reqs, updated = workflow("demo250k")
check(r.status == "finished" and r2.status == "finished", "parent and follow-up sessions finished (%s / %s %s)" % (r.status, r2.status, r2.error))
miss0 = sorted(m["property"] for m in initial["missing_information"])
miss1 = sorted(m["property"] for m in updated["missing_information"])
disp = {d["property"]: d for d in updated["reassessment"]["property_dispositions"]}
fe = updated["observations"]["followup_evidence"]["value"]
abst = {a["resolves"]: a["reason"] for a in fe.get("abstained", [])}
print("     missing before: %s\n     missing after:  %s" % (miss0, miss1))
check(len(miss1) < len(miss0) and set(miss1) <= set(miss0), "the follow-up reduced the missing properties (%d -> %d)" % (len(miss0), len(miss1)))
improved = [p for p, d in disp.items() if d["disposition"] != "still_missing"]
check(len(improved) >= 3, "properties with a new frozen finding after the follow-up: %s" % improved)
check(all(not d["resolution_confirmed"] for d in disp.values()), "nothing is confirmed by the follow-up: every new finding requires review")
check(all(disp[p].get("abstentions") == [a for a in fe.get("abstained", []) if a["resolves"] == p] and disp[p].get("abstentions") for p in miss1), "every property still missing has an explicit RX abstention: %s" % {p: abst.get(p, "")[:60] for p in miss1})
check(any(d["evidence_obtained"] and d["finding_status"] != "measured" for d in disp.values()),
      "acquisition success is not resolution: data was obtained for a property whose finding is only inferred (%s)" % [
          (p, d["finding_status"]) for p, d in disp.items() if d["evidence_obtained"] and d["finding_status"] != "measured"])
res = {x["resolves"]: x for x in fe["results"]}
check(all(set(x.get("resolved_from") or {}) for x in res.values()), "every executed request records where its settings came from")
check(res.get("check_coverage", {}).get("acquisition") is None and res["check_coverage"]["produced"]["id"] == "check_coverage",
      "check coverage resolved from the parent's validated framing without a new acquisition")
bt = updated["observations"].get("bind_transition", {})
check(bt.get("status") == "measured" and res.get("bind_transition", {}).get("acquisition"),
      "bind transition observed in a guided re-bind capture (%s)" % (bt.get("value") or {}).get("startup_frame_types"))
check(tree(parent.dir) == before, "the parent session is unchanged")
check(updated["source"]["result_sha256"] != initial["source"]["result_sha256"] and updated["reassessment"]["fresh_review_required"],
      "the reassessment refers to the follow-up's own frozen result and requires a fresh review")
check(updated["candidate"] is None and not updated.get("hardware_tx_enabled") and not updated.get("armed"),
      "no candidate is produced or armed by a follow-up")
check(c.verify()["ok"], "collection hashes verify")

# ---------------------------------------------------------------- the same workflow through the application (what the GUI calls)
sys.path.insert(0, os.path.join(R, "app"))
import hdng_app as APPM  # noqa: E402
APPM.APP["store"] = store.Store(os.path.dirname(c.dir))
b = "/api/collections/%s/sessions/%%s/" % c.id
st0 = APPM.api("GET", b % parent.id + "tx/state", {}, {})
check(st0["service"] == "hdng-tx-service/1" and st0["hardware_tx_enabled"] is False and not st0["simulator_available"],
      "the GUI reports the TX service, no hardware TX, and no simulator unless one is configured")
a0 = APPM.api("POST", b % parent.id + "tx/assess", {}, {"profile": PROFILE})
pv = APPM.api("POST", b % parent.id + "followup", {}, {"requests": a0["assessment"], "preview": True})
check(len(pv["actions"]) == 3 and {x["resolves"] for x in pv["abstained"]} == {"duplicates", "failsafe"},
      "GUI preview from the parent's frozen findings: 3 collectable, duplicates and failsafe abstained")
out = APPM.api("POST", b % parent.id + "followup", {}, {"requests": a0["assessment"], "auto_operator": True})
APPM.APP["runner"].join(900)
a1 = APPM.api("POST", b % out["session"] + "tx/assess", {}, {"profile": PROFILE})
check(a1["reassessed_from"] == parent.id and len(a1["assessment"]["missing_information"]) == 2,
      "GUI: the follow-up session is reassessed against the parent's saved assessment (missing 5 -> %d)" % len(
          a1["assessment"]["missing_information"]))
try:
    APPM.api("POST", b % parent.id + "tx/simulate", {}, {})
    check(False, "simulation without a configured simulator is refused")
except APPM.ApiError as e:
    check("not available" in str(e), "simulation without a configured simulator is refused (%s)" % str(e)[:60])

# ---------------------------------------------------------------- negative: no trustworthy settings
c, parent, child, r, r2, before, initial, reqs, updated = workflow("esb1m")
# read from the RX frozen result: the TX projection hides the value of a finding without captures (here none was made)
fe = next(f for f in child.load("result.json")["findings"] if f["id"] == "followup_evidence")["value"]
abst = {a["resolves"]: a["reason"] for a in fe.get("abstained", [])}
needs = [a for a in abst.values() if "no trustworthy" in a]
print("     abstained: %s" % {k: v[:70] for k, v in abst.items()})
check(r.status == "finished" and r2.status == "finished", "parent (%s %s) and follow-up on a link outside the blind envelope finished (%s %s)" % (r.status, r.error, r2.status, r2.error))
check(needs and not any(x.get("acquisition") and (x.get("resolved_from") or {}).get("rate") for x in fe.get("results", [])),
      "no trustworthy rate/sync: the planner abstains for %d request(s) and runs no raw capture with a guessed setting" % len(needs))
disp = updated["reassessment"]["property_dispositions"]
check(all(d["disposition"] == "still_missing" or d["finding_status"] == "measured" for d in disp),
      "nothing is reported as improved without a frozen finding (%s)" % [(d["property"], d["disposition"]) for d in disp])
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
