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
CHECK = sys.argv[1] if len(sys.argv) > 1 else "crc"
world = stx.StagedWorld(bind_s=30.0, check=CHECK, startup_s=150.0)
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
        world.tx_on_us = emu.now_us()
    elif "RESTART" in p:
        world.tx_on = False
    elif "SWITCH THE TRANSMITTER ON WITHIN" in p:
        world.tx_on = True
        world.tx_on_us = emu.now_us() + int(1.0 * 1e6 * SPEED)
    elif "POWER THE RECEIVER" in p:
        world.rx_on_us = emu.now_us() + int(1.0 * 1e6 * SPEED)
    elif "GUIDED" in p and CTL:
        step = prompt.split("GUIDED ", 1)[1].split(":", 1)[0]
        c = world.controls
        thr = {"low": 0x00, "half": 0x80, "high": 0xFF}
        rud = {"a": 0x00, "centre": 0x80, "b": 0xFF}
        if step in ("rest", "rest_end"):
            c.update(thr=0x00, rud=0x80)
        elif step.startswith("throttle_"):
            c["thr"] = thr[step.split("_")[1]]
        elif step.startswith("steering_"):
            c["rud"] = rud[step.split("_")[1]]
            return "left" if step.endswith("_a") else ""
        elif step.startswith("m_"):
            w = step.split("_")
            c.update(thr=thr[w[2]], rud=rud[w[4]])
        return ""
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
CTL = len(sys.argv) > 2 and sys.argv[2] == "controls"
sys.argv = ["hdng_blind.py", "--mpmv2", os.environ["MPMV2_DIR"], "--port", emu.port, "--out", out, "--budget", "300",
            "--staged"] + (["--controls", "throttle:oneway,steering:centred"] if CTL else [])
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
b1r = st.get("B1r_restart", {})
check(b1r.get("decision", {}).get("restart") is True, "planner requested a targeted restart")
w = b1r.get("watch", {})
check(any("same start, new content" in sg["per_s"] for sg in w.get("timeline_segments", [])),
      "restart captured startup packets that discovery had missed")
b2 = st["B2_binding"]
check(any("same start, new content" in sg["per_s"] for sg in b2.get("timeline_segments", [])), "B2 timeline shows new content")
check(b3["stages"].get("S6_membership", {}).get("members") == t["link_channels"], "B3 channels = link channels")
sc = (b3["stages"].get("S4_phy_search") or {}).get("sync_comparison")
check(bool(sc), "sync types compared by structured yield: %s" % sc)
g = {x["step"]: x for x in st["B4_guided"].get("steps", [])}
check(bool(g), "guided capture ran (B3 outcome: %s)" % b3.get("outcome"))
if CHECK == "crc" and CTL:
    check(set(g) == {n for n, _ in __import__("staged").build_steps([("throttle", "oneway"), ("steering", "centred")])},
          "guided asked only for the declared controls (+ matrix)")
    for step, byte in {"throttle_half": 7, "throttle_high": 7, "steering_a": 8, "steering_b": 8,
                       "m_throttle_high_steering_b": 8}.items():
        got = (g.get(step, {}).get("bytes") or {}).get("new_in_this_step")
        check(got == [byte], "B4 %s -> new byte %s (got %s)" % (step, byte, got))
    got = (g.get("m_throttle_half_steering_a", {}).get("bytes") or {}).get("new_in_this_step")
    check(got == [7, 8], "matrix step changing both controls -> bytes 7 and 8 (got %s)" % got)
elif CHECK == "crc":
    check(str(b3.get("outcome", "")).startswith("DECODED"), "B3 decoded (link)")
    want = {"right_h_low": 5, "right_h_high": 5, "right_v_high": 6, "left_h_high": 8, "left_v_high": 7, "switch_a": 9, "trim": 10}
    for step, byte in want.items():
        got = (g.get(step, {}).get("bytes") or {}).get("new_in_this_step")
        check(got == [byte], "B4 %s -> byte %s (got %s)" % (step, byte, got))
else:
    check(not str(b3.get("outcome", "")).startswith("DECODED"), "B3 not CRC-decoded (additive checksum): %s" % b3.get("outcome"))
    # payload byte k sits at bits 40 + 8k after the 32-bit sync and the length byte
    want = {"right_h_low": 4, "right_v_high": 5, "left_h_high": 7, "left_v_high": 6, "switch_a": 8, "trim": 9}
    for step, k in want.items():
        rngs = (g.get(step, {}).get("bits") or {}).get("new_in_this_step") or []
        lo, hi = 40 + 8 * k - 2, 48 + 8 * k     # boundary uncertainty of the reference alignment
        inside = any(a < hi and b > lo for a, b in rngs)
        check(inside, "B4 %s changes bits inside [%d,%d) (got %s)" % (step, lo, hi, rngs))
    fh = st["B4_guided"].get("framing_hypotheses_with_guided_frames", {})
    check("accepted" in fh and not fh["accepted"], "no CRC falsely validated on an additive checksum")
    print("every-control bits:", st["B4_guided"].get("bits_changing_with_every_control"))
print(json.dumps(r["metrics"]))
print("FAILURES:", fails)
sys.exit(1 if fails else 0)
