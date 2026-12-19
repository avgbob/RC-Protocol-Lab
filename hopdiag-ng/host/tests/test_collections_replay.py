#!/usr/bin/env python3
"""Historical captures inside a collection: the 18 Dec 2026 acceptance corpus (two-motor toy aircraft link, captured
with the earlier instrument) replayed as a collection session; every answered request is stored as an immutable
capture; findings are checked against values established manually on that day."""
import os
import shutil
import sys
import tempfile

H = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(H, "..", "hdcoll")]
import runner as RN  # noqa: E402
import store as ST  # noqa: E402

fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


T = tempfile.mkdtemp(prefix="hdcoll_replay_")
c = ST.Store(T).create("Replay 20261218", controls=[("throttle", "oneway"), ("steering", "centred")])
s = c.new_session("replay", {"kind": "replay", "corpus": "20261218"}, {"seconds": 4.0})
r = RN.Runner(s, "replay", controls=[("throttle", "oneway"), ("steering", "centred")], seconds=4.0,
              corpus=os.path.join(H, "..", "..", "tests", "acceptance_corpus", "20261218"), auto_operator=True)
r.run()
check(r.status == "finished", "replay session finished (%s %s)" % (r.status, r.error))
F = {f["id"]: f for f in (s.load("result.json") or {}).get("findings", [])}
check(F.get("rate", {}).get("value", {}).get("rate") == 250000, "bit rate 250000")
fr = F.get("framing", {}).get("value", {})
check(fr.get("coded_bytes") == 30 and fr.get("plaintext_bytes") == 15, "FEC framing: 30 coded bytes, 15 plaintext bytes")
fl = F.get("fields", {}).get("value", {}).get("assigned", {})
check(fl.get("throttle") == [5] and fl.get("steering") == [8], "throttle at byte 5, steering at byte 8 (%s)" % fl)
inv = s.load("inventory.json")
check(inv["captures"]["total"] == len(s.index()) > 40 and inv["captures"]["classes"].get("not recorded", 0) > 0,
      "%d requests stored; corpus gaps kept as their own class (%s)" % (len(s.index()), inv["captures"]["classes"]))
check(c.verify()["ok"], "capture hashes verify")
shutil.rmtree(T, ignore_errors=True)
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
