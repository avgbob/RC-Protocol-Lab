#!/usr/bin/env python3
"""Staged blind validation (hdng_blind.py --staged, unchanged CLI) against a SIMULATED unfamiliar transmitter with
power states (bind beacons alone, receiver binding, hopping link, controls). Ground truth is read only after the run
is frozen. SIMULATION ONLY.   MPMV2_DIR=<mpm-v2> test_blind_staged_sim.py"""
import builtins
import json
import os
import sys
import tempfile

H = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(H, ".."))
sys.path.insert(0, os.path.join(H, "..", "instruments"))
sys.path.insert(0, os.path.join(H, "..", "..", "sim"))
sys.path.insert(0, os.path.join(os.environ["MPMV2_DIR"], "lib", "pyserial"))
import bench_emulator as be  # noqa: E402
import synthetic_tx as stx  # noqa: E402
import hdng_blind  # noqa: E402

SPEED = 25.0
world = stx.StagedWorld(bind_s=30.0)
emu = be.Emulator(world, speed=SPEED, seed=11)
STICK = {"right_h_low": ("ail", 0x00), "right_h_high": ("ail", 0xFF), "right_v_high": ("ele", 0xFF),
         "right_v_low": ("ele", 0x00), "left_h_low": ("rud", 0x00), "left_h_high": ("rud", 0xFF),
         "left_v_high": ("thr", 0xFF), "left_v_low": ("thr", 0x00)}


def fake_input(prompt=""):
    p = prompt.upper()
    if "BASELINE" in p:
        world.tx_on = False
    elif "TRANSMITTER ON NOW" in p:
        world.tx_on = True
    elif "POWER THE RECEIVER" in p:
        world.rx_on_us = emu.now_us() + int(1.0 * 1e6 * SPEED)
    elif "GUIDED" in p:
        step = prompt.split("GUIDED ", 1)[1].split(":", 1)[0]
        c = world.controls
        c.update(ail=0x80, ele=0x80, rud=0x80)
        if step in ("rest", "rest_end"):
            c.update(thr=0x00, sw=0x00, trim=0x40)
        elif step in STICK:
            k, v = STICK[step]
            c[k] = v
        elif step == "switch_a":
            c["sw"] = 0x01
            return "SA"
        elif step == "switch_b":
            c["sw"] = 0x03
            return "SB"
        elif step == "trim":
            c["trim"] = 0x43
            return "aileron trim right"
    return ""


builtins.input = fake_input
out = tempfile.mkdtemp()
sys.argv = ["hdng_blind.py", "--mpmv2", os.environ["MPMV2_DIR"], "--port", emu.port, "--out", out, "--budget", "300",
            "--staged"]
hdng_blind.main()
run = os.path.join(out, os.listdir(out)[0])
fails = 0


def check(ok, what):
    global fails
    print("ok  " if ok else "FAIL", what)
    fails += not ok


import report as rp  # noqa: E402
fz = open(os.path.join(run, "FREEZE.txt")).read().splitlines()[3:]
check(fz and all(rp.sha256(os.path.join(run, l.split("  ", 1)[1])) == l.split()[0] for l in fz if l.strip()),
      "frozen before comparison; hashes verify")
r = json.load(open(os.path.join(run, "blind_result.json")))
st = r["states"]
t = world.truth
b1, b3 = st["B1_tx_only"], st["B3_link"]
check(all(a.get("readback") for a in r["acquisitions"] if a["outcome"] == "completed"), "every acquisition has a readback")
print("B1 outcome:", b1.get("outcome"))
check(b1["stages"].get("S6_membership", {}).get("members") == [t["bind_channel"]], "B1 channel = bind channel")
b2 = st["B2_binding"]
check(bool((b2.get("new_structure_on_watched_channel") or {}).get("structured")), "B2 saw new structure (replies)")
check(any("same start, new content" in sg["per_s"] for sg in b2.get("timeline_segments", [])), "B2 timeline shows new content")
check("identical" in b1["stages"]["S5_framing"]["label"], "B1 reports identical frames (validation impossible), not a decoding failure")
check(str(b3.get("outcome", "")).startswith("DECODED"), "B3 decoded (link)")
check(b3["stages"].get("S6_membership", {}).get("members") == t["link_channels"], "B3 channels = link channels")
o = (b3["stages"].get("S7_timing", {}).get("order_decoded") or {}).get("order_cyclic")
if o:
    k = o.index(t["hop_order"][0])
    check(o[k:] + o[:k] == t["hop_order"], "B3 order cyclically correct")
g = {x["step"]: x for x in st["B4_guided"].get("steps", [])}
want = {"right_h_low": 5, "right_h_high": 5, "right_v_high": 6, "left_h_high": 8, "left_v_high": 7, "switch_a": 9, "trim": 10}
for step, byte in want.items():
    got = g.get(step, {}).get("new_changes_in_this_step")
    check(got == [byte], "B4 %s -> byte %s (got %s)" % (step, byte, got))
check(not g.get("rest_end", {}).get("observed_changed_bytes"), "B4 back at rest: no byte changed")
print(json.dumps(r["metrics"]))
print("FAILURES:", fails)
sys.exit(1 if fails else 0)
