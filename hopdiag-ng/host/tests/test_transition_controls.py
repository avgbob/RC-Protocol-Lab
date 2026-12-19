#!/usr/bin/env python3
"""Link transition (bind -> operational) and sub-byte control attribution. SIMULATED worlds built for development
(dualsync_dev, packed_dev: not the held-out worlds of test_irx4_heldout) plus the regular demo world, and a pure
analysis case. Checks that a transition is detected and re-acquired only when the bind configuration does not explain
the link, that bind-stage findings are kept under bind_* ids, that missing bind frames are re-captured with a guided
operator action, and that packed / signed / inverted / mixed fields, flags, counters and checks are found, with the
next control experiments run automatically."""
import os
import random
import shutil
import sys
import tempfile

H = os.path.dirname(os.path.abspath(__file__))
R = os.path.abspath(os.path.join(H, "..", ".."))
sys.path[:0] = [os.path.join(R, "host", d) for d in ("hdcoll", "passive", "irx4")] + [os.path.join(R, "sim")]
import control_attrib as CA  # noqa: E402
import demo_worlds as dw  # noqa: E402
import runner as RN  # noqa: E402
import store as ST  # noqa: E402

fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


T = tempfile.mkdtemp(prefix="hdng_tc_")
c = ST.Store(T).create("tc", controls=[["throttle", "oneway"], ["steering", "centred"]])
ctl = [("throttle", "oneway"), ("steering", "centred")]


def run(world):
    s = c.new_session("sim", {"kind": "sim", "world": world}, {"seconds": 4.0})
    r = RN.Runner(s, "sim", controls=ctl, seconds=4.0, world=world, auto_operator=True)
    r.run()
    res = s.load("result.json") or {"findings": []}
    global CONTRA
    CONTRA = res.get("contradictions")
    return r, {f["id"]: f for f in res["findings"]}


r, F = run("dualsync_dev")
w = dw.WORLDS["dualsync_dev"]()
lt = F.get("link_transition", {})
check(r.status == "finished" and lt.get("label") == "DERIVED" and lt["value"]["changed"] and "sync" in lt["value"]["what"],
      "dual sync: transition detected and re-acquired (%s)" % lt.get("statement", "")[:140])
check(F["bind_sync"]["value"]["sync"] and F["sync"]["value"]["sync"] != F["bind_sync"]["value"]["sync"] and
      lt["value"]["bind"]["sync"] == w.bind_sync.hex(), "bind-stage sync kept as bind_sync (%s = true bind word); link sync %s" % (
          lt["value"]["bind"]["sync"], F["sync"]["value"]["sync"]))
check(F["framing"]["label"] == "DERIVED" and F["bind_framing"]["label"] == "DERIVED", "framing validated for both stages")
check(F["frames_startup"]["label"] == "DERIVED" and "re-captured" in F["frames_startup"]["statement"],
      "bind frames re-captured with a guided action and decoded (%s)" % F["frames_startup"]["statement"][:110])
check(F["fields"]["value"]["assigned"] == {"throttle": [6], "steering": [7]}, "link controls attributed after the transition")
check(sorted(F["membership_link_rest"]["value"]["hop_set"]) == sorted(w.hops), "all %d link hop channels found" % len(w.hops))
check(any(x["subject"] == "sync" and x["scope"] == "operational link" and x["by"] == "link_transition" for x in CONTRA or []),
      "the bind-stage sync is reported 'contradicted' for the operational link, still valid for the bind stage (%d entries)" % len(CONTRA or []))

r, F = run("demo250k")
check(F.get("link_transition", {}).get("value", {}).get("changed") is False and not any(k.startswith("bind_") for k in F),
      "single sync (demo250k): no transition, no bind_* findings (%s)" % F.get("link_transition", {}).get("statement", "")[:90])
check(CONTRA == [], "single sync: nothing contradicted")

r, F = run("packed_dev")
cf = F.get("control_fields", {}).get("value", {})
fld = {(f["control"], f["start_bit"], f["width_bits"], f["signed"], f["inverted"]) for f in cf.get("fields", [])}
check(("throttle", 48, 10, False, False) in fld, "packed: throttle 10-bit little-endian across bytes 6-7")
check(("steering", 64, 8, True, True) in fld, "packed: steering signed, inverted int8 at byte 8")
check([m["bytes"] for m in cf.get("mixes", [])] == [[9]], "packed: byte 9 is a mix of throttle and steering")
check([(x["control"], x["bit"]) for x in cf.get("flags", [])] == [("throttle", {"byte": 7, "bit": 7})], "packed: throttle-active flag byte 7 bit 7")
check([x["byte"] for x in cf.get("checks", [])] == [10] and "6..9" in cf["checks"][0]["check"], "packed: sum8 check at byte 10 over bytes 6..9")
check([x["byte"] for x in cf.get("counters", [])] == [5], "packed: frame counter at byte 5")
check(len(cf.get("experiments_run", [])) >= 4 and not cf.get("requests") and F["control_fields"]["label"] == "MEASURED",
      "the discriminating control experiments ran automatically (%d) and nothing is left open" % len(cf.get("experiments_run", [])))
check(all(f["status"] == "REPRODUCED" for f in cf.get("fields", [])), "every field reproduced at a repeated position")

# pure analysis: two positions only -> asks for the intermediate and repeated positions instead of guessing
rnd = random.Random(1)
mk = lambda v: [bytes([0x11, v + rnd.randint(-1, 1) & 0xFF, 0x22]) for _ in range(30)]
a = CA.analyse({"rest": mk(0x80), "steering=left": mk(0x20), "steering=right": mk(0xE0)}, [("steering", "centred")], 3)
check(a["fields"][0]["status"] == "FOLLOWS" and [q["action"] for q in a["requests"]] == ["repeat_position"],
      "left, rest, right once each: the byte follows steering but is not reproduced; a repeated position is requested")
a = CA.analyse({"rest": [bytes([1, rnd.randrange(256), 2]) for _ in range(30)], "steering=left": [bytes([1, rnd.randrange(256), 2]) for _ in range(30)],
                "steering=right": [bytes([1, rnd.randrange(256), 2]) for _ in range(30)]}, [("steering", "centred")], 3)
check(not a["fields"] and a["unexplained_varying_bytes"] == [1], "a random byte is not attributed to a control (unexplained)")
shutil.rmtree(T, ignore_errors=True)
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
