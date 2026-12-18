#!/usr/bin/env python3
"""Blind discovery (hdng_blind.py, unchanged CLI) against SIMULATED unfamiliar transmitters on the emulated bench.
Ground truth is read only AFTER the run is frozen, and the comparison is written outside the frozen folder.
SIMULATION ONLY.

  MPMV2_DIR=<mpm-v2> test_blind_sim.py <world> [world_host]
     world: gfsk250k | esb2m | dsss1m | xn297f35 (needs world_host)"""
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

name = sys.argv[1]
if name == "xn297f35":
    world = be.World(sys.argv[2], ident="000008B1", bind=0, callbacks=6000)
    import f35_observe as fo
    addr, hops = fo.flight_from_identity(0x08, 0x00, 0xB1)
    truth = {"rate": 1000000, "channels": sorted(hops), "hop_order": list(hops), "address": addr.hex() if isinstance(addr, bytes) else addr}
else:
    world = stx.WORLDS[name]()
    truth = world.truth
emu = be.Emulator(world, speed=25.0, seed=5)


def fake_input(prompt=""):
    world.tx_on = "OFF" not in prompt.upper().split(".")[0]
    return ""


builtins.input = fake_input
out = tempfile.mkdtemp()
sys.argv = ["hdng_blind.py", "--mpmv2", os.environ["MPMV2_DIR"], "--port", emu.port, "--out", out, "--budget", "400"]
hdng_blind.main()
run = os.path.join(out, os.listdir(out)[0])
fails = 0


def check(ok, what):
    global fails
    print("ok  " if ok else "FAIL", what)
    fails += not ok


# ---- frozen before any comparison
fz = open(os.path.join(run, "FREEZE.txt")).read()
check("blind_result.json" in fz and "transcript_dongle0.log" in fz and "acquisitions/A001.txt" in fz, "run frozen with hashes")
import report as rp  # noqa: E402
bad = [l for l in fz.splitlines()[3:] if l.strip() and rp.sha256(os.path.join(run, l.split("  ", 1)[1])) != l.split()[0]]
check(not bad, "frozen hashes verify")
r = json.load(open(os.path.join(run, "blind_result.json")))
txt = open(os.path.join(run, "blind_summary.txt")).read()
check(all(k not in json.dumps(r).lower() for k in ("sgf22", "f35", "multiprotocol")), "no known-protocol names in the blind result")
# ---- comparison with ground truth (written outside the frozen run)
st = r["stages"]
cmp_ = {"world": name, "outcome": r["outcome"], "truth": truth}
s5 = st.get("S5_framing", {})
rate = {"2M": 2000000, "1M": 1000000, "500k": 500000, "250k": 250000}.get(s5.get("rate_hypothesis"))
cmp_["rate_found"] = rate
members = st.get("S6_membership", {}).get("members")
cmp_["members_found"] = members
order = (st.get("S7_timing", {}).get("order_decoded") or {}).get("order_cyclic")
cmp_["order_found"] = order
per = (st.get("S7_timing", {}).get("repeat_period_decoded") or {}).get("period_us")
cmp_["period_found"] = per
json.dump(cmp_, open(os.path.join(out, "comparison_%s.json" % name), "x"), indent=1, default=str)
print(json.dumps(cmp_, indent=1, default=str)[:1500])


def cyc_eq(a, b):
    if not a or len(a) != len(b):
        return False
    k = a.index(b[0]) if b[0] in a else -1
    return k >= 0 and a[k:] + a[:k] == list(b)


if name == "dsss1m":
    check(not r["outcome"].startswith("DECODED"), "no false decode of a spread-spectrum link")
    check("SPREAD" in r["outcome"] or "NOT DEMODULATED" in r["outcome"], "outcome states what was and was not recovered")
    check(sorted(st["S2_traces"]["confirmed"]) == sorted(truth["channels"]), "energy channels = truth channels")
    check(any("capability_needed" in n for n in st["S9_next"]), "missing capability named")
else:
    check(r["outcome"].startswith("DECODED"), "decoded")
    check(rate == truth["rate"], "bit rate %s" % rate)
    check(members == truth["channels"], "channels %s" % members)
    if name == "xn297f35":
        got = s5.get("address") or (s5.get("family_interpretation") or {}).get("address")
        check(got == truth["address"], "XN297 address recovered from bits (%s)" % got)
        if truth.get("hop_order") and per:
            check(abs(per - 31760) < 5, "repeat period %.1f vs the emulated driver's 31760" % per)
    else:
        crc = s5.get("cell", {}).get("crc")
        check(crc == ("crc16_0x8005" if name == "gfsk250k" else "crc16_0x1021"), "CRC polynomial %s" % crc)
        if truth.get("tour_us") and per:
            check(abs(per - truth["tour_us"]) < 0.01 * truth["tour_us"], "repeat period %.1f vs %d" % (per, truth["tour_us"]))
    if order:
        check(cyc_eq(order, truth["hop_order"]), "order (if reported) cyclically correct %s" % order)
    else:
        print("info order not reported:", (st.get("S7_timing", {}).get("order_decoded") or {}).get("label"))
print("FAILURES:", fails)
sys.exit(1 if fails else 0)
