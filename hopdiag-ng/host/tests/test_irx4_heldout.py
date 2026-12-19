#!/usr/bin/env python3
"""Held-out evaluation of the engine and its planner on the IRX4 back end (SIMULATION ONLY).

Six simulated transmitters whose parameters (seeds, rates, channel sets, checks, periods) were fixed on 2026-12-19
BEFORE the first run and were not used while developing the engine or the IRX4 back end. Rule: nothing in the engine
or planner is changed in response to these results; the result of the first run is what is reported (including
misses). The truth of each world is read only after its run.

Scored per world: what was found and correct, what was wrongly asserted (must be none), what was left unresolved,
and whether every planner decision carries a reason. Two worlds are outside the module's blind envelope on purpose:
the correct result there is energy found, content unresolved, instrument limit stated."""
import json
import os
import sys

H = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(H, "..", "irx4"), os.path.join(H, "..", "passive"), os.path.join(H, "..", "..", "sim")]
import demo_worlds as dw  # noqa: E402
import engine as E  # noqa: E402
import instrument as IN  # noqa: E402
import link as L  # noqa: E402
import pysim  # noqa: E402

CTL = [("throttle", "oneway"), ("steering", "centred")]
WORLDS = [
    ("H1 250k, 4 hops, PN9, CRC 0x8005", lambda: dw.DemoWorld(name="h1", seed=4101, hop=4, period_us=7000)),
    ("H2 125k, 8 hops, no whitening, CCITT", lambda: dw.DemoWorld(name="h2", rate=125_000, seed=4102, hop=8, whiten=False, crc_poly=0x1021, period_us=14000)),
    ("H3 500k, single channel, PN9", lambda: dw.DemoWorld(name="h3", rate=500_000, seed=4103, hop=1, period_us=5000)),
    ("H4 250k, bind and link use different sync words", lambda: dw.DemoWorld(name="h4", seed=4104, hop=5, same_sync=False, period_us=9000)),
    ("H5 1 Mbit/s (outside the blind envelope)", lambda: dw.fast_world("h5", seed=4105)),
    ("H6 undemodulable bursts (outside the envelope)", lambda: dw.EnergyOnlyWorld(name="h6", seed=4106, hop=3)),
]
rows, wrong_total, fails = [], 0, 0
for title, make in WORLDS:
    w = make()
    inst = IN.Irx4Instrument(L.Link(pysim.PySim(w)))
    eng = E.Engine(inst, lambda phase, prompt, controls=None: True, controls=CTL, seconds=2.0, budget_acq=110)
    res = eng.run()
    t = w.truth
    F = {f["id"]: f for f in res["findings"]}
    ok, wrong, open_ = [], [], []
    inside = t.get("rate") and t.get("blind_envelope", True)
    rate = (F.get("rate") or {}).get("value", {}).get("rate") if F.get("rate", {}).get("label") != "UNRESOLVED" else None
    if rate is None:
        open_.append("rate")
    elif rate == t.get("rate"):
        ok.append("rate")
    else:
        wrong.append("rate %s (truth %s)" % (rate, t.get("rate")))
    fr = F.get("framing")
    if fr and fr["label"] != "UNRESOLVED":
        v = fr["value"]
        good = inside and ("%04x" % int(t["crc"].split("0x")[1][:4], 16)) in str(v.get("crc", "")).lower() and \
            ((v.get("transform") == "pn9") == (t["whitening"] == "PN9"))
        (ok if good else wrong).append("check %s/%s" % (v.get("crc"), v.get("transform")))
    else:
        open_.append("check")
    mem = [f for f in res["findings"] if f["id"].startswith("membership")]
    found = sorted(int(c) for c, n in (mem[-1]["value"].get("per_channel", {}).items() if mem else []) if n)
    en = sorted({c for f in res["findings"] if f["id"].startswith("energy_") and f["label"] != "UNRESOLVED"
                 for c in [x["channel"] for x in f["value"].get("candidates", [])]})
    true_ch = set(t["link_channels"]) | {t.get("bind_channel"), t.get("receiver_channel")}
    if found:
        (ok if set(found) <= set(t["link_channels"]) else wrong).append("link channels %s of %s" % (found, t["link_channels"]))
    else:
        open_.append("link channels (decoded)")
    hits = [c for c in en if c in true_ch]
    (ok if hits else open_).append("energy on true channels %s" % hits)
    fl = F.get("fields")
    if fl and fl["label"] != "UNRESOLVED":
        a = fl["value"].get("assigned", {})
        # truth counts payload bytes from the type byte; the engine counts from the length byte
        good = all(a.get(c) == [i + 1] for c, i in t["control_bytes"].items())
        (ok if good else wrong).append("control bytes %s" % a)
    else:
        open_.append("control bytes")
    reasons = all(d.get("reason") for d in res["decisions"])
    refused = [a for a in res["acquisitions"] if a["outcome"] == "refused"]
    limit = any("instrument limit" in (a.get("note") or "") for a in refused)
    rows.append({"world": title, "inside_envelope": bool(inside), "correct": ok, "wrong": wrong, "unresolved": open_,
                 "decisions": len(res["decisions"]), "all_decisions_have_reasons": reasons, "acquisitions": len(res["acquisitions"]),
                 "instrument_limit_stated": limit})
    wrong_total += len(wrong)
    fails += (not reasons) + (not inside and not limit and "rate" in open_ and t.get("rate") is not None)
    print("%s\n   correct: %s\n   WRONG: %s\n   unresolved: %s\n   %d decisions (reasons: %s), %d acquisitions, instrument limit stated: %s" % (
        title, ok, wrong, open_, len(res["decisions"]), reasons, len(res["acquisitions"]), limit))
if "--json" in sys.argv:
    json.dump(rows, open(sys.argv[sys.argv.index("--json") + 1], "w"), indent=1)
inside_rate = sum(1 for r in rows if r["inside_envelope"] and "rate" in r["correct"])
print("SUMMARY: rate correct in %d of %d worlds inside the envelope; wrong assertions %d; outside the envelope: %s" % (
    inside_rate, sum(r["inside_envelope"] for r in rows), wrong_total,
    ["%s -> %s" % (r["world"][:2], "abstained" if "rate" in r["unresolved"] else "asserted") for r in rows if not r["inside_envelope"]]))
print("FAILURES: %d" % (fails + wrong_total))
sys.exit(1 if fails + wrong_total else 0)
