#!/usr/bin/env python3
"""Continuous reception between guided steps, host-only (hdng-rx 0.3.1 unchanged: rxraw runs until "stop"), over a
real-port-like transport (wall clock, lines after the reply):
  - a capture asked with keep_running is left running (no stop sent); the next capture with continue_previous and
    the same settings goes on reading it: no stop, no retune, no new setup command between the two;
  - stop_when ends a wall-clock capture early (the operator answered) without stopping the module;
  - a continue_previous request with other settings (retune) is not continuous: it says so and sets up again;
  - any other request ends the running capture first."""
import os
import sys
import threading
import time

H = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
ROOT = os.path.join(H, "..")
for d in ("irx4", "passive", "hdcoll", "instruments", "imports", "hypotheses", ""):
    sys.path.insert(0, os.path.join(H, d))
sys.path.insert(0, os.path.join(ROOT, "sim"))
import demo_worlds as dw  # noqa: E402
import instrument as IN  # noqa: E402
import link as L  # noqa: E402
import pysim  # noqa: E402

fails = 0


def check(ok, msg):
    global fails
    print(("PASS " if ok else "FAIL ") + msg, flush=True)
    fails += not ok


class Port:
    """the simulator behind a real-port-like transport: no clock lines, virtual=False; every command written is logged"""
    virtual = False

    def __init__(self, sim):
        self.sim, self.sent = sim, []

    def write(self, b):
        self.sent.append(b.decode().strip())
        self.sim.write(b)

    def readline(self, timeout):
        # paced (the simulator's own clock runs far ahead of wall time; a real port delivers lines as they happen)
        time.sleep(0.003)
        end = time.monotonic() + timeout
        while True:
            l = self.sim.readline(0.0)
            if l is not None and not l.startswith("#tick"):
                return l
            if time.monotonic() >= end:
                return None
            time.sleep(0.005)

    def close(self):
        pass


W = dw.Xn297World()
sim = pysim.PySim(dw.Xn297World())
sim.phase = "tx_on"
port = Port(sim)
inst = IN.Irx4Instrument(L.Link(port))
RAW = {"kind": "rxraw", "rate": 1_000_000, "ch": W.bind_ch, "sync": "710f55", "len": 32, "min_dbm": -90}   # nRF24 path
ev = threading.Event()
inst.stop_when = ev.is_set
threading.Timer(0.8, ev.set).start()
t0 = time.monotonic()
n0 = len(port.sent)
a = inst.acquire(dict(RAW, seconds=30, keep_running=True, segment="pre-action"))
dt = time.monotonic() - t0
inst.stop_when = None
cmds_a = port.sent[n0:]
check(a["outcome"] == "completed" and dt < 5, "pre-action capture ended by the host after %.1f s (bound 30 s)" % dt)
check("stop" not in cmds_a and inst._open is not None and a.get("continuous", {}).get("left_running"),
      "left running: no stop sent (commands %s)" % [c for c in cmds_a if not c.startswith("info")])
n1 = len(port.sent)
b = inst.acquire(dict(RAW, seconds=1.0, continue_previous=True, segment="action"))
cmds_b = [c for c in port.sent[n1:] if not c.startswith("info")]
check(b["outcome"] == "completed" and b.get("continuous", {}).get("continued_previous"),
      "action capture continues the running one")
check(cmds_b and set(cmds_b) == {"stop"}, "no setup, no retune between the two captures; only the stop at the end (%s)" % cmds_b)
n_raw = sum(1 for l in a["lines"] + b["lines"] if l.startswith("@raw"))
check(n_raw > 0, "frames in the joined recording: %d" % n_raw)
# a retune is not continuous
c = inst.acquire(dict(RAW, seconds=0.5, keep_running=True))
n2 = len(port.sent)
d = inst.acquire(dict(RAW, ch=(RAW["ch"] + 5) % 80, seconds=0.5, continue_previous=True))
check(not d.get("continuous", {}).get("continued_previous") and "not continuous" in (d.get("note") or "") and
      any(x.startswith("ch ") for x in port.sent[n2:]), "a retune is recorded as not continuous (new setup)")
# another request ends a running capture
e = inst.acquire(dict(RAW, seconds=0.3, keep_running=True))
n3 = len(port.sent)
f = inst.acquire({"first": 0, "kind": "rssiscan", "last": 3, "min_dbm": -90, "ms": 20, "rate": 250000})
check(inst._open is None and f["outcome"] == "completed", "another request ends the running capture")
# --- the engine's guided step on the live-like transport: background while the instruction is read, the action
# capture continuing it, the step judged on the action capture only
import engine as E  # noqa: E402

sim2 = pysim.PySim(dw.Xn297World())
W2 = dw.Xn297World()
sim2.phase = "link_rest"
inst2 = IN.Irx4Instrument(L.Link(Port(sim2)))
prompts = []


def op(phase, prompt, controls):
    prompts.append((phase, prompt))
    if phase.startswith("ready_"):
        time.sleep(0.6)                     # the operator reads; the air stays at rest
    if phase.startswith("link_throttle"):
        sim2.phase = phase                  # the operator moves the stick when told NOW: applied to the simulated air
        sim2.w.set_phase(phase, sim2.now)   # at once, inside the running capture (test plumbing)
    return True


eng = E.Engine(inst2, op, controls=[("throttle", "oneway")], seconds=1.0)
cell = {"kind": "xn297", "address": W2.addr.hex(), "address_bytes": 5, "scrambled": True, "enhanced": False,
        "payload_bytes": 10, "crc_bits": 16, "crc": "XN297 CRC-16"}
eng.k.update(rate=1_000_000, sync="710f55", sync_alt=None, cell=cell, len_link=32)
eng.step_seconds = {"oneway": 3}     # the NOW prompt comes 1 s into the capture (as on the module)
ch = W2.hops[0]
_a, caps, _r = eng.raw("rest", ch, "710f55", 32, "rest frames", seconds=1.0)
eng.k["rest_ref"] = [o["plaintext"] for o in eng.transfer(caps)[0]]
check(len(eng.k["rest_ref"]) > 10, "rest frames: %d" % len(eng.k["rest_ref"]))
aid, caps, res, ch2 = eng.guided_step("throttle", "oneway", "full", "FULL", ch, 32)
pre = [a for a in eng.acq if a["question"] == "Q9 pre-action"]
act = next(a for a in eng.acq if a["id"] == aid)
check(len(pre) == 1 and pre[0]["link_quality"]["step"] == "pre-action" and pre[0]["link_quality"]["identity_frames"] > 0,
      "background recorded while the instruction was read (%d identity frames), labelled pre-action" % pre[0]["link_quality"]["identity_frames"])
check(act.get("continuous", {}).get("continued_previous") and act["request"].get("segment") == "action",
      "the action capture continues the background capture without a gap")
check(act["link_quality"]["verdict"] == "useful" and act["link_quality"]["changed_bytes"],
      "the step is judged on the action capture: %s, bytes changed %s" % (act["link_quality"]["verdict"], act["link_quality"]["changed_bytes"]))
check(all(a.get("host_start") and a.get("host_end") for a in eng.acq) and pre[0]["host_end"] <= act["host_end"],
      "host timestamps on every capture")
# background frames never stand in for the movement: an operator who does not move gets no_change
sim2.phase = "link_rest"
prompts.clear()


def op_still(phase, prompt, controls):
    prompts.append((phase, prompt))
    return not phase.startswith("retry_")    # decline the repeat after the corrective instruction


eng.op = op_still
aid, caps, res, ch2 = eng.guided_step("throttle", "oneway", "half", "HALF", ch, 32)
q = next(a for a in eng.acq if a["id"] == aid)["link_quality"]
check(q["verdict"] == "no_change", "stick not moved: background-like frames judged no_change (%s)" % q["verdict"])
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
