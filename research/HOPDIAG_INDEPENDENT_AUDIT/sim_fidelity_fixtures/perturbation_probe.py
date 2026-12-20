#!/usr/bin/env python3
"""Hardware-parameterised perturbation probe (stdlib only; imports the audited checkout READ-ONLY).

Runs the HOPDIAG-NG passive engine through the IRX4 back end (link.Link + instrument.Irx4Instrument + host/irx4/pysim.py)
on DemoWorld transmitters, once clean (what the repository's tests do) and once per perturbation. Each perturbation is
parameterised from a recorded hardware measurement in the same repository (named in PERTURBATIONS). Nothing in the
checkout is modified: the perturbations wrap the simulator's transport and world objects from outside.

Epistemic status of every result: emulator/simulated (with hardware-derived parameters). It shows how sensitive the
simulator-validated behaviour is to effects the simulator omits; it does not predict hardware yield.

Usage: python3 perturbation_probe.py <RC-Protocol-Lab checkout> [--quick]
"""
from __future__ import annotations

import json
import os
import random
import re
import sys

R_RAW = re.compile(r"^@raw (\d+) (\d+) ([0-9a-f]+)(.*)$")

# measured on hardware (see measure_corpora.py): Sonoff tx_off baseline survey of the operator's bench, 84 channels
# (busy fraction, max dBm) from hopdiag-ng/results/live_blind1_20261218/frozen_PASSIVE_LIVE_20261218_152948/transcript_dongle0.log
PERTURBATIONS = {
    "clean": "the repository's own simulator configuration",
    "ambient_replay": "per-channel ambient energy replayed from the recorded tx_off survey (busy fraction and max level per channel)",
    "false_sync_25pct": "random-content captures added so that 25% of captured lines are noise (AUTO_SCAN_01: 25.0% of 71,743 @raw at <= -90 dBm; live run A022: 795 of 798 random)",
    "false_sync_heavy": "random-content captures added so that 95% of captured lines are noise (live run A022: 795 of 798 captures random, 99.6%)",
    "operator_late_capture": "the operator acts 5 s before the capture starts (the 20261218 live run, A018: 0 captures, bind already over)",
    "poll_timestamps": "timestamps of poll time, not air time: +0..400 us poll latency, FIFO-queued frames share one timestamp (hdrx.c nrf_poll)",
    "usb_burst_loss": "bursts of 20 consecutive lost lines (one 2 KB ring of ~100-byte lines) at 1% of lines (irx4_rx.ino hal_write drop rule)",
}


def baseline_from_hw(root):
    path = os.path.join(root, "hopdiag-ng/results/live_blind1_20261218/frozen_PASSIVE_LIVE_20261218_152948/transcript_dongle0.log")
    seen, out = False, {}
    for l in open(path, encoding="utf-8", errors="replace"):
        p = l.rstrip("\n").split(" ", 3)
        if len(p) < 4:
            continue
        if p[2] == "M" and "[tx_off]" in p[3]:
            seen = True
            continue
        if seen and p[2] == "<":
            m = re.match(r"@rssi (\d+) \d+ busy=(\d+)/(\d+) max=(-?\d+)", p[3])
            if m:
                out[int(m.group(1))] = (int(m.group(2)) / int(m.group(3)), int(m.group(4)))
            elif p[3].startswith("@end rssiscan") and out:
                break
    return out


def setup(root):
    h = os.path.join(root, "hopdiag-ng")
    for p in (os.path.join(h, "host", "irx4"), os.path.join(h, "host", "passive"), os.path.join(h, "sim")):
        if p not in sys.path:
            sys.path.insert(0, p)


def make(root, kind, world_kw):
    setup(root)
    import demo_worlds as dw  # noqa: PLC0415
    import pysim  # noqa: PLC0415
    w = dw.DemoWorld(**world_kw)
    rnd = random.Random(1234)

    if kind == "ambient_replay":
        amb = baseline_from_hw(root)
        base_fb = w.frames_between

        def frames_between(t0, t1, _b=base_fb):
            out = list(_b(t0, t1))
            for ch, (busy, mx) in amb.items():
                if busy <= 0:
                    continue
                dur = 400
                rate = busy / dur                       # bursts per us giving this occupancy
                k0, k1 = int(t0 * rate) + 1, int(t1 * rate) + 1
                for k in range(k0, k1):
                    t = int(k / rate) + ((ch * 7919 + k * 104729) % 97)
                    if t0 <= t < t1:
                        key = ("amb", ch, k % 64)
                        if key not in w.air:
                            r2 = random.Random(ch * 1000 + k % 64)
                            w.air[key] = bytes(r2.randrange(256) for _ in range(50))
                        out.append((t, ch, None, key, None, mx - (k % 11), "amb"))
            out.sort(key=lambda f: f[0])
            return out
        w.frames_between = frames_between

    class P(pysim.PySim):
        def __init__(self, world):
            super().__init__(world)
            self._drop = 0
            self.cmds = []

        def write(self, b):
            self.cmds.extend(x.strip() for x in b.decode("ascii", "replace").split("\n") if x.strip())
            return super().write(b)

        def readline(self, timeout):
            l = super().readline(timeout)
            if l is None or not l.startswith("@raw"):
                return l
            if kind == "usb_burst_loss":
                if self._drop:
                    self._drop -= 1
                    return "#tick %d" % self.now
                if rnd.random() < 0.01:
                    self._drop = 19
                    return "#tick %d" % self.now
            if kind == "poll_timestamps":
                m = R_RAW.match(l)
                if m:
                    t = int(m.group(1))
                    if getattr(self, "_lastq", None) and t - self._lastq[0] < 1200:
                        t2 = self._lastq[1]                      # queued: same timestamp as the previous read
                    else:
                        t2 = t + rnd.randint(0, 400)
                    self._lastq = (t, t2)
                    l = "@raw %d %s %s%s" % (t2 & 0xFFFFFFFF, m.group(2), m.group(3), m.group(4))
            reps = 1 if (kind == "false_sync_25pct" and rnd.random() < 1 / 3) else (19 if kind == "false_sync_heavy" else 0)
            for _ in range(reps):
                m = R_RAW.match(l)
                if m:
                    n = len(m.group(3)) // 2
                    noise = "@raw %d %s %s%s" % ((int(m.group(1)) + rnd.randint(200, 3000)) & 0xFFFFFFFF, m.group(2),
                                                 "".join("%02x" % rnd.randrange(256) for _ in range(n)), m.group(4))
                    self.out.appendleft(noise)
            return l

    sim = P(w)
    if kind == "operator_late_capture":
        orig_apply = sim._apply_phase

        def apply_early():
            if getattr(sim, "_pending_phase", False) and hasattr(sim.w, "set_phase"):
                sim.w.set_phase(sim._phase, sim.now - 5_000_000)
            sim._pending_phase = False
        sim._apply_phase = apply_early
        _ = orig_apply
    return w, sim


def run_one(root, kind, world_kw, controls):
    setup(root)
    import engine as E  # noqa: PLC0415
    import instrument as IN  # noqa: PLC0415
    import link as L  # noqa: PLC0415
    w, sim = make(root, kind, world_kw)
    inst = IN.Irx4Instrument(L.Link(sim))
    eng = E.Engine(inst, lambda phase, prompt, controls=None: True, controls=controls, seconds=2.0, budget_acq=110)
    res = eng.run()
    t = w.truth
    F = {f["id"]: f for f in res["findings"]}
    rate = (F.get("rate") or {}).get("value", {}).get("rate") if F.get("rate", {}).get("label") != "UNRESOLVED" else None
    fr = F.get("framing")
    crc = (fr or {}).get("value", {}).get("crc") if fr and fr.get("label") != "UNRESOLVED" else None
    want_crc = "%04x" % int(t["crc"].split("0x")[1][:4], 16)
    mem = [f for f in res["findings"] if f["id"].startswith("membership")]
    found = sorted(int(c) for c, n in (mem[-1]["value"].get("per_channel", {}).items() if mem else []) if n)
    hops = set(t["link_channels"])
    ctl = [f for f in res["findings"] if f["id"].startswith(("control", "field")) and f.get("label") != "UNRESOLVED"]
    unresolved = sorted(f["id"] for f in res["findings"] if f.get("label") == "UNRESOLVED")
    return {"rate": rate, "rate_ok": rate == t["rate"], "check": crc, "check_ok": bool(crc) and want_crc in str(crc).lower(),
            "link_channels_found": len(set(found) & hops), "link_channels_true": len(hops),
            "false_channels": len(set(found) - hops - {t["bind_channel"], t.get("receiver_channel")}),
            "control_findings": len(ctl), "unresolved": len(unresolved), "acquisitions": res["effort"]["acquisitions"],
            "findings": len(res["findings"]),
            "close_range_survey_used": any(c.split()[0] == "rssiscan" and c.split()[3:4] == ["300"] for c in sim.cmds),
            "commands_sent": len(sim.cmds), "capture_seconds_requested": res["effort"].get("instrument_seconds")}


WORLDS = [("W1 250k 6 hops (DemoWorld default)", {"name": "p1", "seed": 11}),
          ("W2 250k 4 hops, different bind word", {"name": "p2", "seed": 77, "hop": 4, "same_sync": False, "period_us": 9000})]
CTL = [("throttle", "oneway"), ("steering", "centred")]


def main(root, quick=False):
    out = {"status": "emulator/simulated (hardware-parameterised perturbations)", "perturbations": PERTURBATIONS, "runs": {}}
    worlds = WORLDS[:1] if quick else WORLDS
    for title, kw in worlds:
        row = {}
        for kind in PERTURBATIONS:
            row[kind] = run_one(root, kind, kw, CTL)
        out["runs"][title] = row
    return out


if __name__ == "__main__":
    print(json.dumps(main(sys.argv[1], "--quick" in sys.argv), indent=1, sort_keys=True))
