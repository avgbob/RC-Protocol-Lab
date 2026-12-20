#!/usr/bin/env python3
"""IRX4 host path over a NON-VIRTUAL serial transport (the way a real COM port behaves: no device clock reports, lines
arrive after the command reply, wall-clock waits). Regression for Grok's SIM-01 (d497ed3): energy surveys and airtime
traces returned outcome=completed with zero lines on a real port. Also SIM-02 (capture integrity): the firmware's
usbdrop counter is read after every acquisition, and lost lines are recorded with the capture."""
import os
import sys
import tempfile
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
    print(("PASS " if ok else "FAIL ") + msg)
    fails += not ok


class NonVirtual:
    """the simulator behind a real-port-like transport: no #tick clock lines, virtual=False, and the event lines of a
    scan arrive a little later in wall time (hardware: command->reply 60-100 ms, scan lines after the reply)"""
    virtual = False

    def __init__(self, sim, delay=0.15, swallow_end=False):
        self.sim, self.delay, self.swallow_end = sim, delay, swallow_end
        self.q, self.lock = [], threading.Lock()

    def write(self, b):
        self.sim.write(b)

    @property
    def phase(self):                     # the simulated air follows the operator's declared state (test plumbing only)
        return self.sim.phase

    @phase.setter
    def phase(self, p):
        self.sim.phase = p

    def readline(self, timeout):
        end = time.monotonic() + timeout
        while True:
            with self.lock:
                if self.q and self.q[0][0] <= time.monotonic():
                    return self.q.pop(0)[1]
            l = self.sim.readline(0.0)
            if l is not None and not l.startswith("#tick"):
                if self.swallow_end and l.startswith("@end"):
                    continue
                when = time.monotonic() + (0 if l.startswith(("@ok", "@err", "#")) else self.delay)
                with self.lock:
                    self.q.append((when, l))
                continue
            if time.monotonic() >= end:
                return None
            time.sleep(0.005)

    def close(self):
        pass


REQ = [{"first": 0, "kind": "rssiscan", "last": 3, "min_dbm": -90, "ms": 20, "rate": 250000},
       {"ch": 10, "gap": 30, "kind": "rssitrace", "min_dbm": -90, "ms": 200, "rate": 250000}]

# 1. SIM-01: the same requests on a virtual and a non-virtual transport give the same event lines
for label, wrap in (("virtual", False), ("non-virtual", True)):
    sim = pysim.PySim(dw.DemoWorld(name="v", seed=11))
    inst = IN.Irx4Instrument(L.Link(NonVirtual(sim) if wrap else sim))
    a = inst.acquire(dict(REQ[0]))
    n = sum(1 for l in a["lines"] if l.startswith("@rssi"))
    check(a["outcome"] == "completed" and n == 4 and a["lines"][-1].startswith("@end"),
          "%s rssiscan 0..3: %s, %d @rssi lines and @end" % (label, a["outcome"], n))
    b = inst.acquire(dict(REQ[1]))
    check(b["outcome"] == "completed" and any(l.startswith("@end") for l in b["lines"]),
          "%s rssitrace 200 ms: %s, @end present (%d lines)" % (label, b["outcome"], len(b["lines"])))

# 2. a command that never ends is not an empty 'completed' result
sim = pysim.PySim(dw.DemoWorld(name="v", seed=11))
inst = IN.Irx4Instrument(L.Link(NonVirtual(sim, swallow_end=True)))
t0 = time.monotonic()
a = inst.acquire(dict(REQ[0], ms=5))
check(a["outcome"] == "no_response" and not a["lines"], "missing @end -> no_response, no lines (%s, %.1f s)" % (
    a["outcome"], time.monotonic() - t0))

# 3. raw capture over the non-virtual transport returns the transmitter's frames, as on the virtual one
W = dw.DemoWorld(name="v", seed=11)
RAW = {"kind": "rxraw", "rate": W.rate, "ch": W.bind_ch, "sync": W.bind_sync.hex(), "len": 32, "seconds": 1.0, "min_dbm": -90}
got = {}
for label, wrap in (("virtual", False), ("non-virtual", True)):
    sim = pysim.PySim(dw.DemoWorld(name="v", seed=11))
    inst = IN.Irx4Instrument(L.Link(NonVirtual(sim) if wrap else sim))
    inst.phase = "tx_on"
    r = inst.acquire(dict(RAW))
    got[label] = sum(1 for l in r["lines"] if l.startswith("@raw"))
    check(r["outcome"] == "completed" and got[label] > 0 and r.get("integrity", {}).get("checked"),
          "%s rxraw on the transmitter's channel: %s, %d @raw frames, integrity checked" % (label, r["outcome"], got[label]))

# 4. SIM-02: a USB drop during an acquisition is detected and recorded (not silently counted as absence)
sim = pysim.PySim(dw.DemoWorld(name="v", seed=11))
inst = IN.Irx4Instrument(L.Link(sim))
a = inst.acquire(dict(REQ[0]))
check(a["integrity"]["checked"] and a["integrity"]["usbdrop_bytes"] == 0 and not a["integrity"]["lines_lost"],
      "no drop: integrity clean %s" % a["integrity"])
sim.usb_drop_bytes += 120
a = inst.acquire(dict(REQ[0]))
check(a["integrity"]["lines_lost"] and a["integrity"]["usbdrop_bytes"] == 120 and "dropped 120 bytes" in (a["note"] or ""),
      "injected 120-byte USB drop: lines_lost recorded with a note")
a = inst.acquire(dict(REQ[0]))
check(not a["integrity"]["lines_lost"], "the next acquisition is judged on its own delta (clean again)")

# 5. the session store keeps the integrity record and the capture quality names the loss
import runner as RN  # noqa: E402
import store as ST  # noqa: E402
st = ST.Store(tempfile.mkdtemp())
c = st.create("nv", controls=[["throttle", "oneway"]])
s = c.new_session("sim", {"kind": "irx4-sim", "world": "demo250k"}, {"seconds": 1.0})
r = RN.Runner(s, "sim", controls=[("throttle", "oneway")], seconds=1.0, world="demo250k", auto_operator=True)


class Rec:
    def __init__(self, inner):
        self.inner, self.id = inner, "irx4-0"

    def acquire(self, req):
        return self.inner.acquire(req)


sim = pysim.PySim(dw.DemoWorld(name="v", seed=11))
inner = IN.Irx4Instrument(L.Link(sim))
sim.usb_drop_bytes += 64          # counted between the identity check and the first acquisition
rec = RN.Recording(r, inner, None)
res = rec.acquire({"kind": "rxraw", "rate": 250000, "ch": 10, "sync": "aaaa", "alt": "5555", "len": 32, "seconds": 1.0,
                   "min_dbm": -90})
q = res.get("quality") or {}
stored = s.index()[-1] if s.index() else {}
check("usb_lines_lost" in q.get("reasons", []) and q.get("verdict") != "useful-candidate",
      "capture quality names the USB loss: %s %s" % (q.get("verdict"), q.get("reasons")))
check(bool(stored), "the capture is stored with its record")
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
