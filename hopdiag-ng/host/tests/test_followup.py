#!/usr/bin/env python3
"""Missing-evidence follow-up (RX-TX commitment C5). SIMULATION ONLY.

A parent session runs on the simulated IRX4; acquisition requests in the passive hdng-acquisition-request/3 shape (as
the TX side would state them for missing observations) are planned, refused where the instrument cannot honour them,
and run in a new follow-up session of the same collection. Checks: the parent is unchanged, the parent's captures are
replayed (not re-acquired), the requested captures are new immutable captures, the new result is frozen with its own
hash and names which observation each request resolved."""
import hashlib
import json
import os
import shutil
import sys
import tempfile

H = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(H, "..", "hdcoll")]
import followup as FU  # noqa: E402
import runner as RN  # noqa: E402
import store as ST  # noqa: E402

fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


def tree_hash(d):
    h = hashlib.sha256()
    for root, _, files in sorted(os.walk(d)):
        for f in sorted(files):
            p = os.path.join(root, f)
            h.update(p[len(d):].encode())
            h.update(open(p, "rb").read())
    return h.hexdigest()


# ---------------------------------------------------------------- pure planning
REQ = lambda rid, kind, obs, **p: {"format": "hdng-acquisition-request/3", "request_id": rid, "kind": kind,  # noqa: E731
                                   "params": p, "resolves": obs}
spec = {"format": "hdng-protocol-spec/1 (draft shape)", "properties": {
    "check_coverage": {"status": "unresolved", "missing": {"observation_id": "OBS-check",
                                                           "request": REQ("R1", "rxraw", None, ch=52, seconds=3)}},
    "hop_timing": {"status": "unresolved", "missing": [{"observation_id": "OBS-hop",
                                                        "request": REQ("R2", "rssitrace", None, ch=52, seconds=2)}]},
    "fields": {"status": "unresolved", "request": REQ("R3", "rx_protocol_decode", "OBS-fields", ch=52)},
    "rate": {"status": "unresolved", "request": REQ("R4", "rxraw", "OBS-125k", ch=40, rate_bps=125_000, sync_hex="aabbccdd")},
    "long": {"status": "unresolved", "request": REQ("R5", "rxraw", "OBS-long", ch=52, len_bytes=2000, seconds=90)},
}}
reqs = FU.read_requests(spec)
check(len(reqs) == 5 and {r["resolves"] for r in reqs} == {"OBS-check", "OBS-hop", "OBS-fields", "OBS-125k", "OBS-long"},
      "requests read from a nested protocol-spec draft with their observation ids (%s)" % sorted(str(r["resolves"]) for r in reqs))
pm = FU.plan(reqs, "mpmv2", {"rate": 250_000, "sync": "5b6e01df", "len": 16})
why = {r["request_id"]: r["reason"] for r in pm["refused"]}
check(set(why) == {"R3", "R4"} and "receive-only" in why["R3"] and "not receivable" in why["R4"] and "2000 kbit/s" in why["R4"],
      "MPM-v2 plan refuses on-instrument decoding and a rate outside its presets (125 kbit/s), naming what it can receive (%s)" % why)
act = {a["request_id"]: a for a in pm["actions"]}
check(act["R1"]["action"]["sync"] == "5b6e01df" and act["R1"]["action"]["rate"] == 250_000,
      "open parameters are filled from what the parent derived (sync, rate)")
check(act["R5"]["action"]["len"] == 1400 and act["R5"]["action"]["seconds"] == 30 and len(act["R5"]["changed"]) == 2,
      "limits are applied and recorded, not silently (%s)" % act["R5"]["changed"])
import caps3  # noqa: E402
pi = FU.plan(reqs, "irx4", {"rate": 250_000, "sync": "5b6e01df", "len": 16})
ai = {a["request_id"]: a for a in pi["actions"]}
check(ai["R5"]["action"]["len"] == 61 and ai["R4"]["action"]["rate"] == 125_000 and caps3.max_capture_bytes("irx4", 2_000_000) == 32,
      "the same requests on the IRX4: 125 kbit/s receivable (CC2500), 61 bytes at 250 kbit/s, 32 at 2 Mbit/s (nRF24) - one capability source")
# DEF-05: malformed lines and a signal level alone are not evidence; a partial RSSI list does not crash the summary
sm = FU._summ([{"data": None, "rssi": None} for _ in range(5)])
check(not FU._obtained("rxraw", sm) and FU._obtained("rxraw", FU._summ([{"data": b"\x01", "rssi": None}])),
      "DEF-05: 5 malformed lines are not evidence_obtained; one valid frame is (%s)" % sm)
sm2 = FU._summ([{"data": b"\x01", "rssi": -40}] + [{"data": b"\x02", "rssi": None}] * 5)
check(sm2["rssi_dbm_median"] == -40 and sm2["frames_with_rssi"] == 1, "DEF-05: median over the frames that carry RSSI (%s)" % sm2)
pr = FU.plan(reqs, "replay")
check(not pr["actions"] and len(pr["refused"]) == 5, "a recorded corpus cannot answer new requests: all refused")

# ---------------------------------------------------------------- end to end on the simulator
T = tempfile.mkdtemp(prefix="hdfu_")
try:
    st = ST.Store(T)
    CTL = [("throttle", "oneway"), ("steering", "centred")]
    c = st.create("Follow-up test", "simulated", controls=CTL)
    s1 = c.new_session("sim", {"kind": "irx4-sim", "world": "demo250k"}, {"seconds": 2.0})
    r1 = RN.Runner(s1, "sim", controls=CTL, seconds=2.0, world="demo250k", auto_operator=True)
    r1.start()
    r1.join(900)
    check(r1.status == "finished", "parent session finished (%s %s)" % (r1.status, r1.error))
    before = tree_hash(s1.dir)
    n_parent = len(s1.index())
    pres = json.load(open(os.path.join(s1.latest_analysis(), "result.json")))
    link = next((f["value"] for f in pres["findings"] if f["id"] == "link_channel"), None)
    ch = link.get("channel") if isinstance(link, dict) else link
    ch = int(ch) if isinstance(ch, (int, float)) else 52
    live = [REQ("R1", "rxraw", "OBS-check", ch=ch, seconds=2), REQ("R2", "rssitrace", "OBS-hop", ch=ch, seconds=1),
            REQ("R3", "rx_protocol_decode", "OBS-fields", ch=ch)]
    s2 = c.new_session("sim", {"kind": "irx4-sim", "world": "demo250k"}, {"seconds": 2.0, "followup_of": s1.id})
    r2 = RN.Runner(s2, "sim", controls=CTL, seconds=2.0, world="demo250k", auto_operator=True, parent=s1,
                   followup=FU.read_requests(live))
    r2.start()
    r2.join(900)
    check(r2.status == "finished", "follow-up session finished (%s %s)" % (r2.status, r2.error))
    check(tree_hash(s1.dir) == before, "the parent session is byte-for-byte unchanged")
    idx2 = s2.index()
    res = json.load(open(os.path.join(s2.latest_analysis(), "result.json")))
    fu = next((f for f in res["findings"] if f["id"] == "followup_evidence"), None)
    check(fu is not None and fu["label"] == "MEASURED", "follow-up finding written (%s)" % (fu and fu["statement"]))
    got = {x["request_id"]: x for x in fu["value"]["results"]} if fu else {}
    check(got.get("R1", {}).get("evidence_obtained") and got["R1"]["resolves"] == "OBS-check" and got["R1"]["summary"]["frames"] > 0,
          "the raw capture for OBS-check obtained frames (%s)" % got.get("R1", {}).get("summary"))
    check(got.get("R2", {}).get("outcome") == "completed", "the RSSI trace for OBS-hop ran")
    check([r["request_id"] for r in fu["value"]["refused"]] == ["R3"], "decoding request refused with its reason, not run")
    new_caps = len(idx2)
    check(new_caps == 2, "only the 2 requested acquisitions are new captures in the follow-up session (%d; parent has %d, replayed not re-acquired)"
          % (new_caps, n_parent))
    check(res["session"]["followup_of"] == s1.id, "the result names the parent session")
    sha = open(os.path.join(s2.latest_analysis(), "result.sha256")).read().split()[0]
    check(sha == hashlib.sha256(open(os.path.join(s2.latest_analysis(), "result.json"), "rb").read()).hexdigest()
          and sha != open(os.path.join(s1.latest_analysis(), "result.sha256")).read().split()[0],
          "the follow-up result is frozen with its own hash")
    check(os.path.isfile(os.path.join(s2.dir, "followup_plan.json")), "the plan is kept with the session")

    # ------------------------------------------------------------ the application route (what the GUI calls)
    sys.path.insert(0, os.path.join(H, "..", "..", "app"))
    import hdng_app as APPM  # noqa: E402
    APPM.APP["store"] = st
    base = "/api/collections/%s/sessions/%s/followup" % (c.id, s1.id)
    pv = APPM.api("POST", base, {}, {"requests": live, "preview": True})
    check(len(pv["actions"]) == 2 and len(pv["refused"]) == 1, "the GUI preview lists 2 collectable and 1 refused request")
    try:
        APPM.api("POST", base, {}, {"requests": {"nothing": 1}})
        check(False, "a file without requests is refused")
    except APPM.ApiError as e:
        check("no acquisition requests" in str(e), "a file without requests is refused (%s)" % e)
    out = APPM.api("POST", base, {}, {"requests": live, "auto_operator": True})
    APPM.APP["runner"].join(900)
    s3 = c.session(out["session"])
    check(APPM.APP["runner"].status == "finished" and s3.meta()["settings"].get("followup_of") == s1.id and len(s3.index()) == 2,
          "the GUI route starts a follow-up session that records its parent (%s, %d new captures)" % (s3.id, len(s3.index())))
    check(tree_hash(s1.dir) == before, "the parent session is still unchanged")
finally:
    shutil.rmtree(T, ignore_errors=True)
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
