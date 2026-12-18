#!/usr/bin/env python3
"""Receiver-identity captures of 2026-12-18 (tests/acceptance_corpus/20261218_rx_identity): two aircraft, each alone,
both together, each after a restart, and two receiver-alone channel sweeps. Checks the emitter analysis on REAL data
of two independent devices; the expected values are regression expectations for this corpus, not rules.

  - each single-aircraft capture: one device, one receiver identity, persistent across a restart
  - both aircraft on one channel: two devices with the SAME base interval but no phase locking (independent clocks)
  - single-aircraft window period ~109.6-109.8 ms with ~38.8 ms silence (derived)
  - repeated captures of one channel are merged (not reported as a hop channel of itself)"""
import json
import os
import sys
from collections import defaultdict

H = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(H, "..", "passive")]
import corpus as cp  # noqa: E402
import emitters as EM  # noqa: E402
import obs_from_logs as OL  # noqa: E402

CELL = {"coded_bytes": 30, "pn9_bit_reversed": True, "crc_poly": "0x1021", "crc_reflected": False, "crc_field": "big",
        "effective_init": "0x130F", "anchor_bits": "111001111110011111100111"}
fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


man, segs = cp.load_corpus(os.path.join(H, "..", "..", "tests", "acceptance_corpus", "20261218_rx_identity"))
by = defaultdict(list)
for s in segs:
    if s.kind == "rxraw":
        by[s.config["state"]].append(s)
out = {}
for st, ss in sorted(by.items()):
    out[st] = EM.analyse_session(OL.observations(ss, CELL))
ids = {}
for st in ("rx_only_A", "rx_only_B"):
    r = out[st]
    fams = list(r["families"])
    ids[st] = {k[6:12] for k in fams}
    w = list(r["families"].values())[0]["windows"]
    wp = (w.get("window_period") or {}).get("period_us", 0)
    check(len(r["devices"]["devices"]) == 1, "%s: one device, identity %s" % (st, sorted(ids[st])))
    check(109300 <= wp <= 110000 and 37500 <= (w.get("silent_us_median") or 0) <= 40000,
          "%s: windows every %.1f us, silence %s us" % (st, wp, w.get("silent_us_median")))
check(ids["rx_only_A"] != ids["rx_only_B"], "two different receiver identities: %s vs %s" % (ids["rx_only_A"], ids["rx_only_B"]))
b = out["rx_only_both"]
pair = b["devices"]["pairwise"][0] if b["devices"]["pairwise"] else {}
check(len(b["devices"]["devices"]) == 2 and pair.get("same_base_interval") and not pair.get("same_clock"),
      "both aircraft: 2 devices, same base interval, not phase-locked (R %.3f / %.3f)" % (pair.get("R_b_on_a") or 0,
                                                                                      pair.get("R_a_on_b") or 0))
r3 = out["rx_only_3"]
id3 = {k[6:12] for k in r3["families"]}
check(id3 == {"fdb451"} and len(r3["devices"]["devices"]) == 1, "third aircraft alone: one device, identity %s" % sorted(id3))
op = bytes((a + b) & 255 for a, b in zip(bytes.fromhex("1afd28"), bytes.fromhex(sorted(id3)[0]))).hex()
check(op == "17b179", "live run pairing: 1AFD28 + %s = %s (observed operational ID 17B179)" % (sorted(id3)[0].upper(), op.upper()))
sw = out["sweep_144641"]
roles = [(r["channel"], r["role"]) for f in sw["families"].values() for r in f["roles"]]
check(not any(r == "hop_channel" for _, r in roles), "repeated captures of ch 50 merged (no self-hop): %s" % roles)
if "--json" in sys.argv:
    json.dump(out, open(sys.argv[sys.argv.index("--json") + 1], "w"), indent=1, default=str)
print("FAIL" if fails else "PASS", fails)
sys.exit(1 if fails else 0)
