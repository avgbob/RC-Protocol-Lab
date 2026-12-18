#!/usr/bin/env python3
"""BLIND AUTO discovery of the F35 in SIMULATION (emulated mpm-v2 bench instruments, simulated RF world driven by the
production driver). The discovery session is given nothing about the target. Ground truth is computed only after the
session, here in the test, to score it.
  MPMV2_DIR=<pinned mpm-v2> python3 host/tests/test_auto_blind_sim.py WORLD_HOST_BINARY [N_DONGLES] [scenario]
scenario: flight (transmitter + bound aircraft) or bind (transmitter on, aircraft off)"""
import io
import json
import os
import sys
import time

H = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(H, ".."))
sys.path.insert(0, os.path.join(H, "..", "..", "sim"))
sys.path.insert(0, os.path.join(os.environ["MPMV2_DIR"], "lib", "pyserial"))
import hdpipeline  # noqa: E402,F401
from hdpipeline import auto  # noqa: E402
import mpmv2_bench_adapter as ad  # noqa: E402
import bench_emulator as be  # noqa: E402

world_bin = sys.argv[1]
n = int(sys.argv[2]) if len(sys.argv) > 2 else 1
scenario = sys.argv[3] if len(sys.argv) > 3 else "flight"
world = be.World(world_bin, ident="000008B1", bind=1 if scenario == "bind" else 0, callbacks=6000)
if scenario == "bind":
    world = be.World(world_bin, ident="000008B1", bind=1, callbacks=6000)
    world.frames = [f for f in world.frames if f[6] == "tx" and f[4][:1] == b"\xa0"]   # aircraft off: A0 beacons only
    world.period = 15910 * 300
    world.frames = [(k * 15910,) + world.frames[0][1:] for k in range(300)]
emus = [be.Emulator(world, speed=25.0, seed=10 + k) for k in range(n)]
transcripts = [io.StringIO() for _ in emus]
insts = []
for k, e in enumerate(emus):
    b = ad.open_bench(e.port, transcripts[k])
    i = ad.Mpmv2Bench(b, "sim-dongle-%d" % k)
    i.identify()
    insts.append(i)
prompts = []


def operator(text):
    prompts.append(text)
    world.tx_on = "ON" in text.split(".")[0]


t0 = time.monotonic()
res = auto.Session(insts, operator).run()
elapsed = time.monotonic() - t0
# ---- scoring against ground truth (only here)
sys.path.insert(0, os.path.join(H, "..", "instruments"))
import f35_observe as fo  # noqa: E402
truth_addr, truth_hops = fo.flight_from_identity(0x08, 0x00, 0xB1)
cands = res["steps"]["B_timing"].get("candidates_confirmed", [])
print("prompts:", prompts)
print("A candidates:", cands)
print("B timing:", {c: (v.get("bursts"), v.get("length_us_median"), v.get("interval_us_min")) for c, v in res["steps"]["B_timing"]["per_channel"].items()})
print("C tried:", [(t["family"], t.get("tested"), t.get("captures"), t.get("captures_with_crc_valid_frame"),
                    [a["address"] for a in t.get("addresses", [])]) for t in res["steps"]["C_framing"]["tried"]])
fails = 0


def check(c, w):
    global fails
    print(("ok   " if c else "FAIL ") + w)
    fails += not c


if scenario == "flight":
    check(sorted(cands) == sorted(truth_hops), "frequency detection: candidates %s == hop channels %s" % (sorted(cands), sorted(truth_hops)))
    d = res["steps"].get("D_address", {})
    check([a["address"] for a in d.get("addresses", [])] == [truth_addr.hex()] and d["addresses"][0]["enhanced"],
          "address recovered from the bits: %s" % [a["address"] for a in d.get("addresses", [])])
    m = res["steps"].get("E_membership", {})
    check(m.get("members") == sorted(truth_hops), "membership by decoding: %s" % m.get("members"))
    f = res["steps"].get("F_structure", {})
    order = (f.get("channel_order") or {}).get("order")
    def cyc(a, b):
        return any(a[i:] + a[:i] == b for i in range(len(a))) if a and len(a) == len(b) else False
    co = f.get("channel_order") or {}
    if n == 1:
        check(co.get("valid") and cyc(order, truth_hops), "chronological order (cyclic) from slot phases: %s vs %s" % (order, truth_hops))
    else:
        check(not co.get("valid") and "UNRESOLVED" in co.get("label", ""),
              "several instruments without a clock map: order reported UNRESOLVED (computed %s, not claimed)" % order)
    per = f.get("per_channel", {})
    check(all(abs(v["slot_period_us"] - 3970) < 2 for v in per.values()), "slot period per channel ~3970 us (simulated V13 timing)")
else:
    check(cands == [28], "bind scenario: one active channel %s" % cands)
    d = res["steps"].get("D_address", {})
    check([a["address"] for a in d.get("addresses", [])] == ["c7953cbba5"], "bind address recovered from the bits")
print("elapsed %.1f s wall (emulator x25), instruments %d" % (elapsed, n))
os.makedirs(os.path.join(H, "..", "..", "build"), exist_ok=True)
sys.path.insert(0, os.path.join(H, ".."))
from autodiscover import report as rp  # noqa: E402
rep = rp.build(res, ["%s (emulated mpm-v2 bench, SIMULATION)" % i.id for i in insts])
print(rep["text"])
check(any(m["signature"] == "SGF22/F35" and m["level"] in ("exact_known", "consistent_known_incomplete", "related_variant") for m in rep["multiprotocol_matches"][:2]),
      "MultiProtocol signature: SGF22/F35 among the top matches (prioritisation, not proof)")
json.dump(rep, open(os.path.join(H, "..", "..", "build", "auto_report_%s_%d.json" % (scenario, n)), "w"), indent=1, default=str)
open(os.path.join(H, "..", "..", "build", "auto_report_%s_%d.txt" % (scenario, n)), "w").write(rep["text"] + "\n")
res.pop("_member_lines", None)
json.dump(res, open(os.path.join(H, "..", "..", "build", "auto_sim_%s_%d.json" % (scenario, n)), "w"), indent=1, default=str)
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
