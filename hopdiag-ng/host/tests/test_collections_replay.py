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
cf = F.get("control_fields", {}).get("value", {})
check(not F.get("link_transition", {}).get("value", {}).get("changed"), "no false bind/link transition on the recorded link")
check({c["byte"] for c in cf.get("checks", [])} >= {1, 12} and not any(set(f["bytes"]) & {1, 12} for f in cf.get("fields", [])),
      "the embedded CRC bytes 1 and 12 are a check, never a control field (%s)" % [(f["control"], f["bytes"]) for f in cf.get("fields", [])])
check([(f["control"], f["bytes"], f["width_bits"]) for f in cf.get("fields", [])] == [("steering", [8], 8)],
      "steering: 8-bit value at byte 8 (16 / 128 / 244 at left / rest / right)")
check([(u["control"], u["bytes"]) for u in cf.get("unresolved_encodings", [])] == [("throttle", [5])],
      "throttle: byte 5 follows it but its encoding is reported unexplained, not replaced by another byte")
check(cf.get("repeats_not_independent") and all(f["status"] != "REPRODUCED" for f in cf.get("fields", [])),
      "a repeat served from the same recording is not counted as an independent repetition")
check(F["control_fields"]["label"] != "MEASURED", "control_fields is not MEASURED while an encoding is open (%s)" % F["control_fields"]["label"])
# P0-1 (Grok roadmap delta audit 8ddbc95): an unsuccessful acquisition is never cited as positive evidence
outc = {e["id"]: e.get("outcome") for e in s.index()}
bad = {fid: [a for a in F[fid]["evidence"] if outc.get(a) != "completed"] for fid in ("fields", "byte_roles", "control_fields") if fid in F}
check(not any(bad.values()), "fields, byte_roles and control_fields cite only completed acquisitions (%s)" % bad)
gaps = cf.get("experiments_not_completed", []) + F["fields"]["value"].get("steps_not_completed", [])
check(any(g["outcome"] == "corpus_gap" for g in gaps), "the corpus-gap experiment is recorded separately (%s)" % [(g.get("position") or g.get("step"), g["outcome"], g["capture"]) for g in gaps])
inv = s.load("inventory.json")
check(inv["captures"]["total"] == len(s.index()) > 40 and inv["captures"]["classes"].get("not recorded", 0) > 0,
      "%d requests stored; corpus gaps kept as their own class (%s)" % (len(s.index()), inv["captures"]["classes"]))
check(c.verify()["ok"], "capture hashes verify")
shutil.rmtree(T, ignore_errors=True)
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
