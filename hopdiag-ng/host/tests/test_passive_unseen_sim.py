#!/usr/bin/env python3
"""Passive discovery engine on a transmitter it has never seen, through the LIVE code path: the real mpm-v2 host
library (mpm_bench.Bench, unmodified) and HOPDIAG-NG's adapter talk to the SIMULATED bench (sim/bench_emulator.py,
pseudo-terminal). The engine is told nothing about the transmitter; the truth is read only after the run.
SIMULATION ONLY.

  MPMV2_DIR=<mpm-v2> test_passive_unseen_sim.py [world] [--json OUT]
     world: gfsk250k (default; 12-channel hopping, uncoded, CRC-16 0x8005 + PN9) | esb2m"""
import json
import os
import sys

H = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(H, ".."), os.path.join(H, "..", "passive"), os.path.join(H, "..", "instruments"),
                os.path.join(H, "..", "..", "sim"), os.path.join(os.environ["MPMV2_DIR"], "lib", "pyserial")]
import bench_emulator as be  # noqa: E402
import engine as E  # noqa: E402
import instruments as I  # noqa: E402
import mpmv2_bench_adapter as ad  # noqa: E402
import synthetic_tx as stx  # noqa: E402

name = next((a for a in sys.argv[1:] if not a.startswith("--") and not a.endswith(".json")), "gfsk250k")
world = stx.WORLDS[name]()
truth = world.truth
emu = be.Emulator(world, speed=25.0, seed=5)
inst = I.LiveInstrument(ad.Mpmv2Bench(ad.open_bench(emu.port, None), "dongle0",
                                      os.path.join(H, "..", "instruments", "caps", "mpmv2-bench-zbdongle-p.json")))


def operator(phase, prompt, controls=None):
    world.tx_on = phase not in ("tx_off", "rx_only")   # the simulated operator switches the transmitter as asked
    return True


eng = E.Engine(inst, operator, controls=[], seconds=2.0, budget_acq=90,
               progress=lambda r: print("[%6.1fs] %-14s %s" % (r["t_s"], r["stage"], r["msg"])[:200], flush=True))
res = eng.run()
# ---------------------------------------------------------------- truth only now
F = {f["id"]: f for f in res["findings"]}
fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


check(F.get("rate", {}).get("value", {}).get("rate") == truth["rate"], "bit rate %s (truth %s)" % (
    F.get("rate", {}).get("value", {}).get("rate"), truth["rate"]))
fr = F.get("framing", {}).get("value", {})
if name == "gfsk250k":
    check(fr.get("crc") == "crc16_0x8005" and fr.get("transform") == "pn9" and fr.get("init") == "0xFFFF",
          "check: %s %s init %s (truth: %s, %s)" % (fr.get("crc"), fr.get("transform"), fr.get("init"), truth["crc"],
                                                   truth["whitening"]))
mem = [f for f in res["findings"] if f["id"].startswith("membership")]
found = sorted(c for c, n in (mem[-1]["value"]["per_channel"].items() if mem else []) if n)
found = sorted(int(c) for c in found)
check(bool(found) and set(found) <= set(truth["channels"]), "link channels found %s are all true channels %s" % (
    found, truth["channels"]))
hop = mem[-1]["value"]["hop_set"] if mem else []
check(len(hop) >= 2 and set(hop) <= set(truth["channels"]), "classified as a hopping set: %s" % hop)
check(not any(r["role"] == "off_channel_copy" for r in (mem[-1]["value"]["roles"] if mem else [])),
      "no true channel misclassified as an off-channel copy")
out = {"world": name, "truth": truth, "result": res, "fails": fails}
if "--json" in sys.argv:
    json.dump(out, open(sys.argv[sys.argv.index("--json") + 1], "w"), indent=1,
              default=lambda o: o.hex() if isinstance(o, bytes) else str(o))
print("FAIL" if fails else "PASS", fails)
sys.exit(1 if fails else 0)
