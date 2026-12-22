#!/usr/bin/env python3
"""Step 6: comparative binding-state table (stock observed vs V13 source-derived) and ranked hypotheses, built only
from the outputs of steps 1-5 plus constants read from the V13 source file.

usage: python3 -I p51_compare.py DATA_DIR V13_SGF22_SOURCE
Writes DATA_DIR/comparison/state_machine_comparison.csv, v13_source_timeline.json, hypotheses.json,
log_discrimination_table.csv. Evidence labels: OBSERVED, SOURCE, INFERENCE, SPECULATION.
"""
import csv
import json
import os
import re
import sys

DATA, SRC = sys.argv[1:3]
os.makedirs(os.path.join(DATA, "comparison"), exist_ok=True)
src = open(SRC).read()
C = {n: int(re.search(r"#define\s+%s\s+(\d+)" % n, src).group(1)) for n in (
    "SGF22_F35_BIND_PERIOD", "SGF22_F35_DATA_PERIOD", "SGF22_F35_A1_COUNT", "F35_FIRST_POLL_US", "F35_POLL_US",
    "F35_TX_TIMEOUT_US", "F35_RX_WINDOW_US", "F35_FLIGHT_FIRST_POLL_US", "SGF22_F35_BIND_RF_CHANNEL")}
a1_ret = int(re.search(r"bind_counter = SGF22_F35_A1_COUNT;\s*\n\s*return (\d+);", src).group(1))
eps = json.load(open(os.path.join(DATA, "bind", "episodes.json")))
cad = json.load(open(os.path.join(DATA, "bind", "cadence.json")))
pid = json.load(open(os.path.join(DATA, "bind", "pid_coverage.json")))
inv = json.load(open(os.path.join(DATA, "integrity", "inventory.json")))

replies = [r for s in pid.values() for r in s["reply_pid_vs_prev_tx"]]
offs = sorted(r["offset_us_after_inferred_slot"] for r in replies)
pairs = sum(s["pairs"] for s in pid.values())
pmatch = sum(s["pid_matches_slot_delta"] for s in pid.values())

# V13 nominal schedule (source-derived). TX completion time is not in the source; the range is the source's own
# polling bounds: first check at F35_FIRST_POLL_US, last at F35_TX_TIMEOUT_US.
tx_done_lo, tx_done_hi = C["F35_FIRST_POLL_US"], C["F35_TX_TIMEOUT_US"]
listen_end = (tx_done_lo + C["F35_RX_WINDOW_US"], tx_done_hi + C["F35_RX_WINDOW_US"])
first_a1 = (listen_end[0] + a1_ret, listen_end[1] + a1_ret)
v13 = {
    "source": "avgbob/DIY-Multiprotocol-TX-Module @0030585a Multiprotocol/SGF22_nrf24l01.ino (V13; same blob as V11 candidate)",
    "constants": C, "a1_after_ack_return_us": a1_ret,
    "schedule_relative_to_acked_A0_write_us": {
        "tx_done_detected": [tx_done_lo, tx_done_hi],
        "rx_window": "from tx_done to tx_done + %d" % C["F35_RX_WINDOW_US"],
        "listen_end": list(listen_end),
        "first_A1": list(first_a1),
        "A1_k": "first_A1 + k * %d, k = 0..%d" % (C["SGF22_F35_BIND_PERIOD"], C["SGF22_F35_A1_COUNT"] - 1),
        "first_flight_packet": "with the last A1 (F35_start_flight is called in the same callback); "
                               "flight callback follows %d us later" % C["SGF22_F35_BIND_PERIOD"]},
    "a1_grid_offset_from_a0_grid_us": list(first_a1),
    "listens_during_A1": False,
    "ack_rule": "zero-length enhanced payload with valid CRC on c7953cbba5 inside the RX window",
}
json.dump(v13, open(os.path.join(DATA, "comparison", "v13_source_timeline.json"), "w"), indent=1)

r2 = next(e for e in eps if e["session"].startswith("P51-R2") and e["cap"] == "A048")
p051 = next(e for e in eps if e["session"].startswith("P051") and e["cap"] == "A051")
rows = [
    ("bind channel / address", "ch 28, c7953cbba5 (all sessions)", "OBSERVED",
     "ch %d, c7953cbba5" % C["SGF22_F35_BIND_RF_CHANNEL"], "SOURCE", "match"),
    ("A0 / A1 payload", "a0 09 0b 81 00 + identity; a1 00 00 00 00 + identity (P-51 08 00 14; F-35 08 00 b1)", "OBSERVED",
     "A0 09 0B 81 00 / A1 00 00 00 00 + rx_tx_addr[1..3]", "SOURCE", "match in layout (identity value differs)"),
    ("identity bytes", "08 00 14 (P-51), 08 00 b1 (F-35); first byte 0x08 in every stock TX seen", "OBSERVED",
     "id1 = MULTI rx_tx_addr[2], id2 = 00, id3 = rx_tx_addr[3]; id1 is not fixed to 0x08", "SOURCE", "value differs unless the identity is forced"),
    ("operational address", "550800148f (P-51), 550800b1fd (F-35) seen on the air", "OBSERVED",
     "55 id1 00 id3 crc8(poly 07, init 00) -> 550800148f for 08 00 14", "SOURCE", "match"),
    ("A0 period", "median adjacent %s us (R1) / %s us (R2); instrument clock uncalibrated" % (
        cad["P51-R1-20261220-100101"]["A0"]["median"], cad["P51-R2-20261220-105630"]["A0"]["median"]), "OBSERVED",
     "%d us" % C["SGF22_F35_BIND_PERIOD"], "SOURCE", "within 0.06 percent (not significant)"),
    ("PID per bind slot", "advances by 1 every slot: %d of %d observed pairs (gaps up to 64 slots)" % (pmatch, pairs), "OBSERVED",
     "XN297_WriteEnhancedPayload increments pid on every write", "SOURCE", "match"),
    ("ACK to A0", "empty enhanced frame %s us after the A0 slot (n=1, R2 A048)" % r2["replies"][0]["offset_after_slot_us"],
     "OBSERVED (direction inferred)", "accepted if zero-length + CRC inside %d us window after TX done" % C["F35_RX_WINDOW_US"],
     "SOURCE", "compatible in principle; margin depends on TX-done time (not measurable here)"),
    ("A0 after first ACK", "2 further A0s on the grid after the first observed ACK, then A1 (R2 A048)", "OBSERVED",
     "no further A0: first A1 %d-%d us after the acked A0" % first_a1, "SOURCE", "DIVERGES (earliest)"),
    ("A1 phase alignment", "A1 on the same 15.9 ms grid as A0 (A0->A1 interval 15878 us; A1 residuals < 50 us)", "OBSERVED",
     "A1 grid shifted by %d-%d us from the A0 grid" % first_a1, "SOURCE", "DIVERGES"),
    ("6-byte confirmation", "50 then 51 (F-35 P051: 50 at first-observed-A1 slot +10, 51 at +14); 51 at A1 index 6 (P-51 R2)", "OBSERVED",
     "not listened for; RX off during A1", "SOURCE", "DIVERGES (V13 cannot see it)"),
    ("A1 count / end condition", "stock still in bind >= 15 slots after first observed A1 (P051); >= 10 A1 slots in R2 (capture ended)", "OBSERVED + INFERENCE",
     "exactly %d A1 then flight, regardless of replies" % C["SGF22_F35_A1_COUNT"], "SOURCE", "differs in rule; the P-51 trace alone fits within 14"),
    ("reply offset after TX slot", "474-496 us (n=5, empty/50/51)", "OBSERVED", "n/a", "", ""),
    ("operational frame", "9 bytes; b7=10, b8=42 neutral; b5 10/14/18; idle throttle b1=01", "OBSERVED",
     "same layout; b7=0x10, b8=0x42; b5 0x10/0x14/0x18", "SOURCE", "match"),
    ("operational period / hops", "slot ~3979-3981 us; channels 21,52,36,68 in that order", "OBSERVED (prior report, re-verified counts)",
     "%d us; row 3 order 0 -> 21,52,36,68 for 08 00 14" % C["SGF22_F35_DATA_PERIOD"], "SOURCE", "match within 0.25 percent"),
    ("operational replies", "1-byte d0/e0 and empty ~489 us after control frames, mostly ch 21", "OBSERVED (direction inferred)",
     "1-byte status decoded; empty ignored", "SOURCE", "compatible"),
]
with open(os.path.join(DATA, "comparison", "state_machine_comparison.csv"), "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["item", "stock", "stock_evidence", "v13", "v13_evidence", "verdict"])
    w.writerows(rows)

hyp = [
    {"rank": 1, "id": "H-TRANSITION", "class": "acknowledgement + timing (A0->A1 transition)",
     "statement": "V13 leaves A0 about 1 ms after the first recognised ACK and runs its A1 burst on a grid shifted 0.9-1.4 ms from the A0 grid; stock keeps sending A0 for at least two more slots and keeps A1 on the A0 grid. If the P-51 receiver only listens near the A0 grid it learned, V13's A1s can fall outside its window.",
     "supporting": ["OBSERVED: R2 A048 two A0s after the first observed ACK, A1 on the same grid",
                    "SOURCE: V13 returns %d us after the ACK listen and then repeats every %d us" % (a1_ret, C["SGF22_F35_BIND_PERIOD"]),
                    "OBSERVED: every stock A1 sits within 50 us of the A0 grid"],
     "contradicting": ["The F-35 binds with the same V13 code, so the F-35 receiver tolerates the shift",
                       "Only one stock trace shows the ACK and the A0->A1 hand-over"],
     "evidence_level": "SOURCE vs OBSERVED divergence; effect on the P-51 is SPECULATION"},
    {"rank": 2, "id": "H-ACK-MISSED", "class": "acknowledgement recognition / RX window",
     "statement": "V13 does not recognise the P-51's empty ACK (late RX turn-around after TX done, or no ACK at all), so bind ends through End_Bind and V13 starts flight without any A1. The F-35 may tolerate a link without A1; the P-51 may not.",
     "supporting": ["SOURCE: RX opens only after TX-done is polled (first check %d us, up to %d us) plus radio settling" % (C["F35_FIRST_POLL_US"], C["F35_TX_TIMEOUT_US"]),
                    "SOURCE: bench note in V13 says TX can take up to ~502 us",
                    "OBSERVED: stock ACK arrives 474-496 us after the TX frame timestamp"],
     "contradicting": ["Reception-start semantics of the timestamps are unknown, so the real margin is not measurable here",
                       "No failed-run log shows whether the ACK was or was not detected"],
     "evidence_level": "SOURCE + INFERENCE"},
    {"rank": 3, "id": "H-CONFIRMATION", "class": "confirmation (50/51)",
     "statement": "Stock ends bind on the aircraft's 50/51 confirmation, V13 on a fixed count of 14 A1 without listening. If the P-51 needs its 51 to be followed by more A1 (or the TX to answer it), V13's count can end too early.",
     "supporting": ["OBSERVED: F-35 P051 51 arrived 14 slots after the first observed A1, at or past V13's last A1",
                    "OBSERVED: stock keeps A1 after the 51 (R2: 3 more A1)", "SOURCE: V13 RX is off during A1"],
     "contradicting": ["OBSERVED: in the only P-51 trace the 51 came at A1 index 6, well within 14",
                       "The F-35 binds with V13 although it confirms late"],
     "evidence_level": "OBSERVED + SOURCE; causal role SPECULATION"},
    {"rank": 4, "id": "H-IDENTITY", "class": "identity",
     "statement": "The P-51 receiver accepts only identities whose first byte is 0x08 (all three stock transmitters seen use 08 00 xx); V13 takes that byte from the MULTI ID.",
     "supporting": ["OBSERVED: 08 00 14, 08 00 b1, 08 00 92 (the last from earlier archived F-35 work)"],
     "contradicting": ["The F-35 accepts the V13 identity 2F 00 6A", "Three samples from one manufacturer is weak evidence for a fixed byte",
                       "A STOCK_HANDSHAKE run with 08 00 14 would settle this directly, but its log is not available"],
     "evidence_level": "OBSERVED pattern; requirement is SPECULATION"},
    {"rank": 5, "id": "H-OPERATIONAL", "class": "hopping / operational transition",
     "statement": "Bind succeeds but the operational link fails (hop order, period, payload).",
     "supporting": ["OBSERVED: P-51 slot ~3980 us vs V13 3970 us (0.25 percent, uncalibrated clock)"],
     "contradicting": ["OBSERVED: hop membership and order 21,52,36,68 match the V13 rule",
                       "OBSERVED: payload layout and neutral bytes match V13"],
     "evidence_level": "weakly supported"},
    {"rank": 6, "id": "H-INSTRUMENTATION", "class": "diagnostic instrumentation",
     "statement": "USB logging inside the experimental build delays the bind callbacks (for example a debug print before the 100 us A1 return).",
     "supporting": ["SOURCE: V13 prints 'F35 bind ACK detected' inside the time-critical path when debug is on"],
     "contradicting": ["The experimental diagnostic source is not available, so its logging cost cannot be read"],
     "evidence_level": "SPECULATION until the diagnostic source is read"},
]
json.dump({"replies": replies, "reply_offsets_us": offs, "pid_pairs": [pmatch, pairs], "hypotheses": hyp},
          open(os.path.join(DATA, "comparison", "hypotheses.json"), "w"), indent=1)

disc = [
    ("ACK recognised count per attempt = 0", "H-ACK-MISSED", "H-TRANSITION, H-CONFIRMATION (never reached)"),
    ("ACK recognised, then 14 A1 sent, no flight reply", "H-TRANSITION or H-CONFIRMATION", "H-ACK-MISSED"),
    ("ACK recognised, 50/51 seen by an RX-enabled A1 variant (STOCK_HANDSHAKE)", "aircraft accepted A1; look at operational phase", "H-TRANSITION"),
    ("STOCK_HANDSHAKE with identity 08 00 14 binds, generated identity does not", "H-IDENTITY", "H-TRANSITION, H-ACK-MISSED"),
    ("Flight status replies (1-byte d0/e0) present after bind", "link established; failure is arming/operational", "all bind hypotheses"),
    ("Time from ACK to first A1 ~1 ms in failing runs and ~2 slots in passing runs", "H-TRANSITION", "H-CONFIRMATION"),
    ("USB drop / lines_lost non-zero in the diagnostic log", "treat missing events as unknown", "nothing (not evidence of absence)"),
]
with open(os.path.join(DATA, "comparison", "log_discrimination_table.csv"), "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["observation in the V13 / STOCK_HANDSHAKE diagnostic log", "supports", "weakens"])
    w.writerows(disc)
print(json.dumps(v13, indent=1))
print("reply offsets", offs, "pid", pmatch, pairs)
for h in hyp:
    print(h["rank"], h["id"])
