#!/usr/bin/env python3
"""Regression tests for the defects found in the operator's simulated report S02 (2026-12-19). SIMULATION ONLY.

  1. steering byte lost when frames of another length are mixed into a guided step; counter byte taken for a control
  2. a hop channel beside another one never tested; untested channels not reported
  3. per-channel revisit time reported as "period"; packet period and hop count not separated
  4. results of a simulated session labelled MEASURED without saying SIMULATED (including the A7105 check)
The runs use the Python hash seeds and capture durations with which the defects appeared."""
import json
import os
import subprocess
import sys
import tempfile

H = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(H, "..", "hdcoll"), os.path.join(H, "..", "passive"), os.path.join(H, "..", "..", "sim")]
fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


CHILD = r'''
import sys, json
sys.path[:0] = [%r, %r]
import runner as RN, store as ST, derive as AN
if len(sys.argv) > 3:
    import engine
    engine.Engine.ORDER_FRAME_TYPES = False
st = ST.Store(sys.argv[2]); c = st.create("x", controls=[["throttle", "oneway"], ["steering", "centred"]])
s = c.new_session("sim", {"kind": "sim", "world": "demo250k"}, {"seconds": float(sys.argv[1])})
r = RN.Runner(s, "sim", controls=[("throttle", "oneway"), ("steering", "centred")], seconds=float(sys.argv[1]), world="demo250k", auto_operator=True)
r.run()
RN.reanalyse(s, controls=[("throttle", "oneway"), ("steering", "centred")], seconds=float(sys.argv[1]))
d = s.latest_analysis()
print(json.dumps({"status": r.status, "result": s.load("result.json"), "inventory": s.load("inventory.json"),
                  "report": json.load(open(d + "/report.json")), "md": open(d + "/report.md").read(), "verify": c.verify(),
                  "analyses": len(s.analyses())}))
''' % (os.path.join(H, "..", "hdcoll"), os.path.join(H, "..", "..", "sim"))

import demo_worlds as dw  # noqa: E402
truth = dw.DemoWorld().truth
runs = []
# the last two runs switch off the frame-type ordering fix, so that frames of two lengths reach the guided steps as
# they did in the operator's report: the field analysis must cope with them on its own
for secs, seed, raw in ((2, 1, 0), (2, 3, 0), (4, 1, 0), (4, 2, 0), (2, 1, 1), (2, 3, 1)):
    T = tempfile.mkdtemp(prefix="hdng_def_")
    p = subprocess.run([sys.executable, "-c", CHILD, str(secs), T] + (["raw"] if raw else []), capture_output=True, text=True, timeout=900,
                       env=dict(os.environ, PYTHONHASHSEED=str(seed)))
    runs.append((secs, seed, json.loads(p.stdout.strip().splitlines()[-1])))

# ---------------------------------------------------------------- 1. fields
mixed = 0
for secs, seed, r in runs:
    F = {f["id"]: f for f in r["result"]["findings"]}
    v = F["fields"]["value"]
    mixed += bool(v.get("mixed_lengths"))
    check(v["assigned"] == {"throttle": [6], "steering": [7]}, "%d s, seed %d: throttle byte 6 and steering byte 7 (%s)%s" % (
        secs, seed, v["assigned"], "; frames of another length left out: %s" % v["mixed_lengths"]["left_out"] if v.get("mixed_lengths") else ""))
    check(5 not in [b for bs_ in v["assigned"].values() for b in bs_], "%d s, seed %d: the counter byte 5 is not taken for a control" % (secs, seed))
check(mixed >= 1, "at least one of these runs really had frames of two lengths in a guided step (%d of %d)" % (mixed, len(runs)))

# ---------------------------------------------------------------- 2. channel coverage
for secs, seed, r in runs:
    F = {f["id"]: f for f in r["result"]["findings"]}
    m = F["membership_link_rest"]["value"]
    check(sorted(m["hop_set"]) == truth["link_channels"], "%d s, seed %d: all %d hop channels found, including one beside another (%s)" % (
        secs, seed, len(truth["link_channels"]), sorted(m["hop_set"])))
    check("rose_not_tested" in m and "tested" in m and not set(m["rose_not_tested"]) & set(m["tested"]) and
          "NOT tested" in F["membership_link_rest"]["statement"], "%d s, seed %d: channels that rose but were not tested are listed (%s)" % (
              secs, seed, m["rose_not_tested"]))
    check(not set(truth["link_channels"]) & set(m["rose_not_tested"]), "%d s, seed %d: no true hop channel is among the untested ones" % (secs, seed))

# ---------------------------------------------------------------- 3. timing
for secs, seed, r in runs[:2]:
    F = {f["id"]: f for f in r["result"]["findings"]}
    h = F["hop_timing"]["value"]
    check(abs(h["packet_period_us"] - truth["period_us"]) < 5 and abs(h["revisit_us"] - 6 * truth["period_us"]) < 5 and h["tour_slots"] == 6
          and h["hop_count_lower_bound"] == 6 and h["slots_unaccounted"] == 0,
          "%d s, seed %d: packet period %.0f us, revisit %.0f us, tour of %d slots, %d channels: kept apart" % (
              secs, seed, h["packet_period_us"], h["revisit_us"], h["tour_slots"], h["hop_count_lower_bound"]))
    check("revisit time" in F["timing"]["statement"] and "not the packet period" in F["timing"]["statement"], "the one-channel interval is called revisit time")
import engine as E  # noqa: E402


class Fake:
    findings = [{"id": "membership_link_rest", "value": {"hop_set": [29, 43, 51, 54, 61]}, "evidence": ["A013"]},
                {"id": "airtime_ch69", "value": {"period": {"period_us": 8000.0}}, "evidence": ["A003"]}]
    out = None

    def find(self, fid, label, statement, value, evidence, **kw):
        Fake.out = (fid, label, statement, value)


E.Engine.hop_timing(Fake(), 51, 48000.0, "A023")
check(Fake.out[3]["slots_unaccounted"] == 1 and "NOT accounted for" in Fake.out[2], "five channels found in a six-slot tour: the missing slot is stated (%s)" % Fake.out[2][-95:])
Fake.findings = Fake.findings[:1]
E.Engine.hop_timing(Fake(), 51, 48000.0, "A023")
check(Fake.out[1] == "UNRESOLVED" and "packet_period_us" not in Fake.out[3], "no burst repetition measured: packet period left unresolved, not computed from the channel count")

# ---------------------------------------------------------------- 4. provenance
secs, seed, r = runs[0]
res, inv, rep = r["result"], r["inventory"], r["report"]
check(res["provenance"]["tag"] == "SIMULATED" and all(f["provenance"] == "SIMULATED" for f in res["findings"]), "every finding of the simulated session carries provenance SIMULATED")
check(all(f["label"] in ("MEASURED", "DERIVED", "INFERRED", "UNRESOLVED") for f in res["findings"]), "the evidence label is kept underneath (MEASURED / DERIVED / INFERRED / UNRESOLVED)")
a7 = [f for f in res["findings"] if f["id"] == "a7105_check"]
check(a7 and a7[0]["provenance"] == "SIMULATED", "the A7105 check is labelled SIMULATED")


def labels(o, out):
    if isinstance(o, dict):
        for k, v in o.items():
            out.append(v) if k == "label" and isinstance(v, str) else labels(v, out)
    elif isinstance(o, list):
        for v in o:
            labels(v, out)
    return out


ls = labels(rep, [])
check(len(ls) > 20 and all(x.startswith("SIMULATED") for x in ls), "report: all %d labels start with SIMULATED (e.g. %r)" % (len(ls), ls[0]))
body = [l for l in r["md"].splitlines() if "|" in l]
bare = [l for l in body if any(("| %s |" % w) in l or l.rstrip().endswith("| %s |" % w) for w in ("MEASURED", "DERIVED", "INFERRED"))]
check(r["md"].startswith("# SIMULATED") and not bare, "report text: title starts with SIMULATED; no table cell shows a bare MEASURED/DERIVED/INFERRED (%d)" % len(bare))
check(inv["provenance"]["tag"] == "SIMULATED" and all(i["provenance"] == "SIMULATED" for s_ in inv["sections"].values() for i in s_["items"]), "inventory items carry the provenance")
check(r["verify"]["ok"] and r["analyses"] == 2, "captures unchanged (hashes verify) after a re-analysis with the corrected engine")
import derive as AN  # noqa: E402
check(AN.PROVENANCE["replay"][0] == "RECORDED" and AN.PROVENANCE["irx4"][0] == "LIVE-UNVALIDATED", "replayed and live sessions get their own provenance tags")
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
