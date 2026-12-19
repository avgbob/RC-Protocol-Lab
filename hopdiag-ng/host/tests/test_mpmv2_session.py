#!/usr/bin/env python3
"""The optional MPM-v2 bench as a collection instrument, end to end against the bench EMULATOR (sim/mpmv2_emulator.py:
a pseudo-terminal speaking the bench line protocol over a simulated transmitter). Uses the real adapter over mpm-v2's
own unmodified tools/bench/mpm_bench.py and the engine's existing LiveInstrument. SIMULATED: no bench, no radio.

Checks: the session names the instrument and is labelled SIMULATED (emulator), every capture record carries the
instrument and its provenance, only receive commands reached the "device", the IRX4 chip stages are not run on the
bench, the hypothesis layer proposes only experiments this instrument can run, a missing mpm-v2 checkout or a dead port
fails the session without falling back to another instrument.
  MPMV2_DIR=<pinned checkout> python3 host/tests/test_mpmv2_session.py"""
import json
import os
import shutil
import sys
import tempfile

if not os.environ.get("MPMV2_DIR"):
    print("SKIPPED: needs MPMV2_DIR (pinned mpm-v2 checkout)")
    sys.exit(0)
H = os.path.dirname(os.path.abspath(__file__))
R = os.path.abspath(os.path.join(H, "..", ".."))
sys.path[:0] = [os.path.join(R, "host", "hdcoll"), os.path.join(R, "sim")]
import demo_worlds as dw  # noqa: E402
import mpmv2_emulator as EM  # noqa: E402
import runner as RN  # noqa: E402
import store as ST  # noqa: E402

fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


T = tempfile.mkdtemp(prefix="hdng_mpmv2_")
c = ST.Store(T).create("bench", controls=[["throttle", "oneway"], ["steering", "centred"]])
emu = EM.BenchEmulator(dw.DemoWorld())
ctl = [("throttle", "oneway"), ("steering", "centred")]
s = c.new_session("mpmv2", {"kind": "mpmv2", "port": emu.port}, {"seconds": 2.0, "mode": "mpmv2"})
r = RN.Runner(s, "mpmv2", controls=ctl, seconds=2.0, port=emu.port, auto_operator=True, budget=60)
r._op_hook = lambda phase, prompt, controls: setattr(emu, "phase", phase)       # the simulated operator moves the simulated transmitter
r.run()
emu.close()
check(r.status == "finished", "MPM-v2 (emulator) session finished (%s %s)" % (r.status, r.error))
m = s.meta()
ident = m.get("instrument_identity") or {}
check(ident.get("instrument") == "MPM-v2 bench EMULATOR" and ident.get("provenance") == "SIMULATED" and ident.get("simulated"),
      "session names the instrument: %s, %s" % (ident.get("instrument"), ident.get("provenance")))
idx = s.index()
check(idx and all(e.get("instrument_kind") == "mpmv2" and e.get("provenance") == "SIMULATED" and "MPM-v2" in e.get("instrument_name", "")
                  for e in (s.capture(x["id"])[0] for x in idx)),
      "every one of %d capture records carries instrument and provenance" % len(idx))
res = s.load("result.json")
check(res and {f.get("provenance") for f in res["findings"]} == {"SIMULATED"} and res["session"]["instrument"].startswith("MPM-v2")
      and not res["session"]["hardware"], "findings SIMULATED; result names the MPM-v2 bench; not hardware")
F = {f["id"]: f for f in res["findings"]}
check(F.get("rate", {}).get("value", {}).get("rate") == 250000, "the engine works through the bench path: rate 250000 (%s)" % F.get("rate", {}).get("statement", "")[:80])
check("fast_family" not in F and "a7105_check" not in F, "IRX4 chip stages (XN297 preamble, A7105 cross-check) not run on the bench")
check(not emu.transmit_seen and all(l.split()[0] in ("stop", "info", "preset", "phy", "ch", "sync", "rxraw", "rssiscan", "rssitrace", "chplan")
                                    for l in emu.received if l.split()), "only receive commands reached the emulated bench (%d lines)" % len(emu.received))
h = s.load("hypotheses.json")
ne = h["next_experiment"]
check(ne["instrument"].startswith("MPM-v2") and (ne["abstain"] or "rssi" in ne["choice"]["feasibility"] or "rxraw" in ne["choice"]["feasibility"] or "channel" in ne["choice"]["feasibility"]),
      "the hypothesis layer plans for the MPM-v2 bench (%s)" % ne["instrument"])
tr = open(s.transcript_path(), encoding="utf-8").read()
check("emulator=hdrx-pysim" in tr, "the transcript holds the emulator's own identification")

# no silent fallback
s2 = c.new_session("mpmv2", {"kind": "mpmv2", "port": "/dev/nonexistent-bench"}, {"seconds": 2.0, "mode": "mpmv2"})
r2 = RN.Runner(s2, "mpmv2", controls=ctl, seconds=2.0, port="/dev/nonexistent-bench", auto_operator=True)
r2.run()
check(r2.status in ("error", "failed") and not s2.index() and not (s2.meta().get("instrument_identity") or {}).get("instrument"),
      "dead bench port: the session fails (%s), no captures, no other instrument used" % (r2.error or "")[:90])
old = os.environ.pop("MPMV2_DIR")
s3 = c.new_session("mpmv2", {"kind": "mpmv2", "port": "x"}, {"seconds": 2.0, "mode": "mpmv2"})
r3 = RN.Runner(s3, "mpmv2", controls=ctl, seconds=2.0, port="x", auto_operator=True)
r3.run()
os.environ["MPMV2_DIR"] = old
check(r3.status in ("error", "failed") and "mpm-v2 checkout" in (r3.error or ""), "no mpm-v2 checkout: refused with the reason (%s)" % (r3.error or "")[:90])
check(c.verify()["ok"], "capture hashes verify")
shutil.rmtree(T, ignore_errors=True) if not os.environ.get("KEEP") else print(T)
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
