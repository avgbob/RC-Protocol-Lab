#!/usr/bin/env python3
"""Frame classes of one XN297 identity (physical session P051: the link address carried 0- and 1-byte frames by the
thousand and the 9-byte control frames by the hundred; the channel with the most short frames was chosen for the
guided steps, captures full of short frames were called good, and the movement check compared 0-1 byte payloads).
  1. unit: the operational class is the payload length with the most distinct payloads (not the longest, not a fixed
     size); quality, step frames and movement use that class only;
  2. simulated session (generic XN297 aircraft, no real product): one hop channel carries abundant 1-byte frames of
     the link identity and few control frames; the full-channel hop inventory runs, the guided steps do NOT use that
     channel, and the controls are attributed."""
import os
import sys
import tempfile
import threading

H = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
ROOT = os.path.join(H, "..")
for d in ("hdcoll", "passive", "irx4", "instruments", "imports", "hypotheses"):
    sys.path.insert(0, os.path.join(H, d))
sys.path.insert(0, os.path.join(ROOT, "sim"))
import demo_worlds as DW  # noqa: E402
import engine as E  # noqa: E402
import runner as RN  # noqa: E402
import store as ST  # noqa: E402

fails = 0


def check(ok, msg):
    global fails
    print(("PASS " if ok else "FAIL ") + msg, flush=True)
    fails += not ok


# 1. unit
ctl = [bytes([0x90 + i % 7, 0x01, 0x80, 0x80, 0x7F, 0x14, 0, 0x10, i]) for i in range(20)]
acks = [b""] * 300 + [bytes([i % 3]) for i in range(400)]
pts = acks + ctl
check(E.operational_class(pts) == 9, "operational class among 700 short and 20 control frames: 9-byte (%s)" % E.frame_classes(pts))
longer_status = [bytes(12)] * 50                      # a longer but constant class does not win
check(E.operational_class(pts + longer_status) == 9, "a longer constant class does not win")
check(E.operational_class([b"\x01"] * 2) is None, "too few frames: no class")
cell = {"kind": "xn297", "address": "x", "address_bytes": 5, "op_len": 9}
eng = E.Engine(None, lambda *a: True)
eng.k["cell"] = cell
out = [{"plaintext": p} for p in pts]
check(len(eng.step_frames(out, None)) == 20, "step frames: the operational class only")
q = E.link_quality([0] * 720, {"valid": 720, "op_frames": 20, "by_len": {"0": 300, "1": 400, "9": 20}})
check(q["identity_frames"] == 20 and q["verdict"] == "useful" and q["all_identity_frames"] == 720,
      "quality counts the operational class (20), the 700 short frames are reported apart")
q = E.link_quality([0] * 700, {"valid": 700, "op_frames": 6})
check(q["verdict"] == "weak", "a capture of 700 short frames and 6 control frames is weak, not good (%s)" % q["verdict"])
moved = [bytes([0x90, 0xFF, 0x80, 0x80, 0x7F, 0x14, 0, 0x10, 0x42])] * 10
check(E.Engine.movement(eng.step_frames([{"plaintext": p} for p in moved + acks[:50]], None) and
      [o["plaintext"] for o in eng.step_frames([{"plaintext": p} for p in moved + acks[:50]], None)], ctl) == [1],
      "movement compares operational frames: byte 1 moved")


# 2. simulated session
class Acks(DW.Xn297World):
    def __init__(self):
        super().__init__(name="xn297_acks", seed=43)
        DW.DemoWorld.__init__(self, name="xn297_acks", rate=1_000_000, seed=43, hop=4, period_us=4000,
                              controls=(("throttle", "oneway"), ("elevator", "centred")))
        # the channel with the short frames is a hop channel with no other hop channel within 2 MHz: the simulator
        # receives a 1 Mbit/s link fully 1 MHz off its channel, so next to another hop the two cannot be told apart
        # (a separate question from short frames against control frames, which this test is about)
        self.ack_ch = next(c for c in self.hops if all(abs(c - h) > 2 for h in self.hops if h != c))

    def frames_between(self, t0, t1):
        out = super().frames_between(t0, t1)
        if not (self.phase or "").startswith("link"):
            return out
        # on one hop channel: 1-byte frames of the link identity every 1.5 ms, and 9 of 10 control frames lost there
        out = [f for f in out if not (f[1] == self.ack_ch and f[6] == "tx" and (f[0] // self.period) % 10)]
        for k in range(t0 // 1500 + 1, t1 // 1500 + 1):
            key = ("ack", k % 2)
            self.air.setdefault(key, b"\x55\x71\x0f\x55" + DW.xn297_air(self.addr, bytes([k % 2]), self.scramble))
            out.append((k * 1500, self.ack_ch, None, key, None, -40, "rx"))
        return out


DW.WORLDS["xn297_acks"] = Acks
prof = RN.load_profile("sayzon_aircraft")
CTL = [("throttle", "oneway"), ("elevator", "centred")]
st = ST.Store(tempfile.mkdtemp())
c = st.create("acks", controls=[list(x) for x in CTL])
s = c.new_session("sim", {"kind": "irx4-sim", "world": "xn297_acks"}, {"seconds": 2.0, "profile": "sayzon_aircraft"})
r = RN.Runner(s, "sim", controls=CTL, seconds=2.0, world="xn297_acks", autonomous=False, budget=900, profile=prof)
r._op_hook = lambda phase, prompt, controls: threading.Timer(0.05, lambda: r.answer("done")).start()
r.run()
F = {f["id"]: f for f in r.engine.findings}
ack_ch = Acks().ack_ch
check(r.status == "finished" and not r.error, "session finished (%s %s)" % (r.status, r.error))
fc = F.get("frame_classes", {}).get("value", {})
check(fc.get("op_len") == 10 and "1" in fc.get("classes", {}), "frame classes: operational 10-byte, 1-byte frames kept apart: %s" % fc.get("classes"))
check("hop_inventory" in F and F["hop_inventory"]["label"] == "MEASURED", "hop inventory over every channel: %s" % F.get("hop_inventory", {}).get("statement", "")[:160])
used = [a["request"]["ch"] for a in r.engine.acq if a["question"] == "Q9 fields"]
check(used and ack_ch not in used, "guided steps not on the channel full of short frames (ch %d): %s" % (ack_ch, sorted(set(used))))
lq = [a["link_quality"] for a in r.engine.acq if (a.get("link_quality") or {}).get("step", "").startswith(("throttle=", "elevator="))]
check(lq and all(q["verdict"] == "useful" and q["changed_bytes"] for q in lq), "every position useful and moved: %s" % [(q["step"], q["verdict"]) for q in lq])
check(set((F.get("fields", {}).get("value", {}).get("assigned") or {})) >= {"throttle", "elevator"}, "controls attributed: %s" % F.get("fields", {}).get("statement", "")[:120])
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
