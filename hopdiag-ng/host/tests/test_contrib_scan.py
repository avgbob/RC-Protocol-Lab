#!/usr/bin/env python3
"""Contributor recorder, RF discovery when the energy ranking misses the transmitter (simulated module; generic XN297
aircraft, no real product modelled):
  1. ambient traffic on the bind channel in every phase (as in physical session P050), so the energy ranking leaves the
     transmitter's channel out and the energy-ranked channels hold no XN297 frame; the XN297Dump-AUTO style scan (every channel 0..84, energy-ranked first) finds it and the normal
     decoded workflow follows (bind, link, guided steps);
  2. silent transmitter alone: nothing is decodable before the bind; the general blind search is skipped, the bind is
     attempted and the bound link is found by the scan; the guided steps then run decoded (no evidence-only fallback).
Both runs end with the final baseline."""
import os
import sys
import tempfile
import threading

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
    print(("PASS " if ok else "FAIL ") + msg, flush=True)
    fails += not ok


CTL = (("throttle", "oneway"), ("elevator", "centred"))


class WeakBind(DW.Xn297World):
    def __init__(self, silent=False):
        super().__init__(name="xn297_weakbind", seed=41)
        DW.DemoWorld.__init__(self, name="xn297_weakbind", rate=1_000_000, seed=41, hop=4, period_us=4000, controls=CTL)
        self.silent = silent

    def frames_between(self, t0, t1):
        out = super().frames_between(t0, t1)
        # ambient traffic ON the transmitter's own bind channel in every phase, baseline included (physical session
        # P050: the bind channel was busy with everything off), stronger than the transmitter: the on-minus-off energy
        # ranking cannot see the transmitter there
        for k in range(t0 // 1500 + 1, t1 // 1500 + 1):
            key = ("amb", k % 64)
            self.air.setdefault(key, bytes((k * 37 + i * 11) & 0xFF for i in range(40)))
            out.append((k * 1500, self.bind_ch, None, key, None, -35, "wifi"))
        linked = (self.phase or "").startswith("link") or (self.phase == "startup" and t0 > self.phase_t0 + 1_500_000)
        if linked or not self.silent:
            return out
        return [f for f in out if f[6] != "tx"]


DW.WORLDS["xn297_weakbind"] = lambda: WeakBind()
DW.WORLDS["xn297_silenttx"] = lambda: WeakBind(silent=True)
prof = RN.load_profile("sayzon_aircraft")


def run(world):
    st = ST.Store(tempfile.mkdtemp())
    c = st.create(world, controls=[list(x) for x in CTL])
    s = c.new_session("sim", {"kind": "irx4-sim", "world": world}, {"seconds": 2.0, "profile": "sayzon_aircraft"})
    r = RN.Runner(s, "sim", controls=list(CTL), seconds=2.0, world=world, autonomous=False, budget=900, profile=prof)
    r._op_hook = lambda phase, prompt, controls: threading.Timer(0.05, lambda: r.answer("done")).start()
    r.run()
    return r, {f["id"]: f for f in r.engine.findings}


r, F = run("xn297_weakbind")
eng = r.engine
check(r.status == "finished" and not r.error, "1: session finished (%s %s)" % (r.status, r.error))
scan = [a for a in eng.acq if a["question"] == "X1 chip-family scan"]
check(scan and F.get("fast_framing", {}).get("label") == "DERIVED", "1: the scan found the transmitter alone after %d scan captures" % len(scan))
bind_ch = DW.WORLDS["xn297_weakbind"]().bind_ch
ch_used = eng.k["caps_tx"][0]             # the channel the transmitter-alone and bind captures used
nb_ = sorted(int(c) for c in F["fast_family"]["value"]["channels"])
check(abs(int(ch_used) - bind_ch) <= 1 and bind_ch in nb_,
      "1: neighbours of the first hit were captured (%s) and the channel used is the bind channel or its 1 MHz neighbour (%s; bind %d). "
      "The simulator receives a 1 Mbit/s link fully at 1-2 MHz offset, so the counts tie here; the module's counts decide on air"
      % (nb_, ch_used, bind_ch))
check(not any(a["question"].startswith("Q2") or a["question"].startswith("Q3") for a in eng.acq), "1: no blind rate search")
check(F.get("bind_transition", {}).get("label") == "MEASURED" and F.get("fields", {}).get("label") in ("MEASURED", "INFERRED"),
      "1: bind, link and decoded guided steps: %s" % F.get("fields", {}).get("statement", "")[:100])
check(eng.phases_visited[-1]["phase"] == "final_off", "1: final baseline")

r, F = run("xn297_silenttx")
eng = r.engine
check(r.status == "finished" and not r.error, "2: session finished (%s %s)" % (r.status, r.error))
ld = [a for a in eng.acq if a["question"] == "X4 link discovery"]
check(F.get("fast_framing", {}).get("value", {}).get("found_on") == "bound link" and ld,
      "2: the bound link found by the scan after the bind (%d scan captures)" % len(ld))
check(F.get("fields", {}).get("label") in ("MEASURED", "INFERRED") and "evidence_only" not in F,
      "2: guided steps decoded, no evidence-only fallback: %s" % F.get("fields", {}).get("statement", "")[:100])
check(not any(a["question"].startswith("Q2") or a["question"].startswith("Q3") for a in eng.acq), "2: no blind rate search")
v = CV.view(r, prof)
S = {x["id"]: x for x in v["steps"]}
check(S["throttle"]["readiness"] == "complete" and S["elevator"]["readiness"] == "complete",
      "2: throttle and elevator complete: %s" % {k: S[k]["readiness"] for k in ("throttle", "elevator", "bind", "link")})
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
