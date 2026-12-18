#!/usr/bin/env python3
"""Stage 3: channel-confidence scoring. Synthetic cases cover each label; the real HOP_CHANNEL_VALIDATION windows
(sealed manual log, bundled subset) are scored without any knowledge of the expected answer, and the test only
checks properties that must hold whatever the truth is (the strongest channel is not downgraded; decoded-but-weaker
channels are not promoted to CONFIRMED without independent timing evidence)."""
import os
import random
import sys

H = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(H, "..", "blindrf")]
import channel_confidence as cc  # noqa: E402

fails = 0


def check(ok, what):
    global fails
    print("ok  " if ok else "FAIL", what)
    fails += not ok


rnd = random.Random(5)
T = 5000.0
main = [k * T + rnd.uniform(-20, 20) for k in range(800)]
# duplicate: same slots, same content, 26 dB weaker
dup = [t + 1.0 for t in main[::9]]
# independent channel: its own slots in the gaps (half-slot offset)
ind = [k * T + 2500 + rnd.uniform(-20, 20) for k in range(0, 800, 3)]
# interference-locked: arrivals on a 102.4 ms grid
lock = [k * 102400.0 + rnd.uniform(-300, 300) for k in range(40)]
chs = {
    52: {"decoded": 800, "rssi_median": -25, "content": "A", "times_us": main, "same_clock": "d0", "slot_us": T, "dwell_s": 4},
    63: {"decoded": len(dup), "rssi_median": -51, "content": "A", "times_us": dup, "same_clock": "d0", "slot_us": T, "dwell_s": 4},
    55: {"decoded": len(ind), "rssi_median": -45, "content": "B", "times_us": ind, "same_clock": "d0", "slot_us": T, "dwell_s": 4},
    70: {"decoded": len(lock), "rssi_median": -60, "content": "A", "times_us": lock, "same_clock": None, "slot_us": T, "dwell_s": 4},
    81: {"decoded": 0, "rssi_median": None, "dwell_s": 4},
    40: {"decoded": 30, "rssi_median": -40, "content": "C", "times_us": None, "same_clock": None, "dwell_s": 4},
}
r = cc.score(chs, negative_controls={2420: 0, 2470: 0})
lab = {c: v["label"] for c, v in r["channels"].items()}
print("     labels:", lab)
check(lab[52] == "CONFIRMED_TRANSMITTING", "strongest channel with clean negative controls: CONFIRMED")
check(lab[63] == "RECEIVED_DUPLICATE", "same content, 26 dB weaker, same slots: RECEIVED_DUPLICATE (not a hop channel)")
check(lab[55] == "CONFIRMED_TRANSMITTING", "frames in the strongest channel's empty slots: independently CONFIRMED")
check(lab[70] == "INTERFERENCE_LOCKED", "arrivals locked to 102.4 ms: INTERFERENCE_LOCKED")
check(lab[81] == "NOT_OBSERVED" and "not proof" in r["channels"][81]["note"], "nothing decoded: NOT_OBSERVED, stated as not proof")
check(lab[40] == "LIKELY_TRANSMITTING", "unique content, no timing available: only LIKELY")
r2 = cc.score(chs, negative_controls={2420: 3})
check(r2["channels"][52]["label"] == "LIKELY_TRANSMITTING", "a decoding negative control downgrades even the strongest channel")
check(set(r["open_questions"]) == {63, 70, 40}, "open questions listed: %s" % r["open_questions"])
chs2 = dict(chs)
chs2[63] = dict(chs[63], same_clock=None)
check(cc.score(chs2)["channels"][63]["label"] == "UNRESOLVED",
      "same content + 26 dB weaker but NO timing evidence: UNRESOLVED (a hop channel also carries the same content)")

# real: HOP_CHANNEL_VALIDATION-style windows were taken one channel at a time (separate dwells, one dongle), so no
# slot overlap can be computed across channels; the scorer must then not CONFIRM the weaker channels
import json  # noqa: E402
real = json.load(open(os.path.join(H, "..", "..", "tests", "fixtures", "channel_confidence", "hop_channel_validation_summary.json")))
chs = {int(k): dict(v, same_clock=None) for k, v in real["channels"].items()}
rr = cc.score(chs)
lab = {c: v["label"] for c, v in rr["channels"].items()}
print("     real labels (sequential single-channel dwells):", lab)
top = rr["strongest"]
check(lab[top] in ("CONFIRMED_TRANSMITTING", "LIKELY_TRANSMITTING"), "real: strongest channel %s not downgraded" % top)
check(all(lab[c] != "CONFIRMED_TRANSMITTING" for c in lab if c != top),
      "real: no weaker channel CONFIRMED from sequential dwells alone (needs simultaneous / slot evidence)")
check(all(lab[c] != "RECEIVED_DUPLICATE" for c in lab if c != top),
      "real: no weaker channel DISMISSED as leakage from same content + level alone")
print("FAILURES:", fails)
sys.exit(1 if fails else 0)
