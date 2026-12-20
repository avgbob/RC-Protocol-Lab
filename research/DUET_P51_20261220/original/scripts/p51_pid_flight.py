#!/usr/bin/env python3
"""Step 3: PID continuity in the bind phase (does the stock TX advance its XN297 PID every 15.9 ms slot, so that
unobserved slots can be inferred as transmitted?), bind-capture coverage, and first operational frames.

usage: python3 -I p51_pid_flight.py DATA_DIR SESSION [SESSION ...]
Writes DATA_DIR/bind/pid_coverage.json and DATA_DIR/flight/<session>.ctrl_bytes.json.
"""
import json
import os
import sys
from collections import Counter

DATA = sys.argv[1]
SESS = sys.argv[2:]
os.makedirs(os.path.join(DATA, "flight"), exist_ok=True)
P = 15913.0
out = {}
for s in SESS:
    ev = [json.loads(l) for l in open(os.path.join(DATA, "timelines", s + ".events.jsonl"))]
    bycap = {}
    for e in ev:
        bycap.setdefault(e["cap"], []).append(e)
    res = {"pairs": 0, "pid_matches_slot_delta": 0, "pairs_adjacent": 0, "adjacent_match": 0,
           "per_capture_coverage": {}, "reply_pid_vs_prev_tx": []}
    for cap, es in sorted(bycap.items()):
        tx = sorted((e for e in es if e["cls"] in ("A0", "A1")), key=lambda e: e["t_us"])
        if len(tx) < 2:
            continue
        for a, b in zip(tx, tx[1:]):
            n = round((b["t_us"] - a["t_us"]) / P)
            if n <= 0 or n > 64:   # keep short gaps where a local slot count is unambiguous
                continue
            res["pairs"] += 1
            ok = (b["pid"] - a["pid"]) % 4 == n % 4
            res["pid_matches_slot_delta"] += ok
            if n == 1:
                res["pairs_adjacent"] += 1
                res["adjacent_match"] += ok
        span = round((tx[-1]["t_us"] - tx[0]["t_us"]) / P) + 1
        res["per_capture_coverage"][cap] = {"tx_frames": len(tx), "slots_spanned": span,
                                            "coverage": round(len(tx) / span, 3)}
        for r in (e for e in es if e["cls"] in ("BIND_EMPTY", "CONFIRM_5X")):
            prev = max((e for e in tx if e["t_us"] < r["t_us"]), key=lambda e: e["t_us"], default=None)
            if prev:
                n = int((r["t_us"] - prev["t_us"]) // P)
                res["reply_pid_vs_prev_tx"].append({
                    "cap": cap, "reply": r["cls"], "payload": r["payload"], "reply_pid": r["pid"],
                    "prev_tx": prev["cls"], "prev_tx_pid": prev["pid"], "slots_after_prev_tx": n,
                    "inferred_tx_pid_in_reply_slot": (prev["pid"] + n) % 4,
                    "offset_us_after_inferred_slot": round(r["t_us"] - prev["t_us"] - n * P, 1)})
    out[s] = res
    ctrl = [e for e in ev if e["cls"] == "CTRL"]
    fb = {}
    for i in range(9):
        c = Counter(bytes.fromhex(e["payload"])[i] for e in ctrl)
        fb["b%d" % i] = {"%02x" % k: v for k, v in c.most_common(8)}
    st = Counter(e["payload"] for e in ev if e["cls"] in ("STATUS1", "FLIGHT_EMPTY"))
    b0 = Counter(bytes.fromhex(e["payload"])[0] & 0x80 for e in ctrl)
    first = []
    for cap, es in sorted(bycap.items()):
        c = [e for e in es if e["cls"] == "CTRL"]
        if c and not first:
            first = [{"cap": cap, "ch": e["ch"], "payload": e["payload"]} for e in c[:6]]
    json.dump({"ctrl_frames": len(ctrl), "byte_top_values": fb, "status_payloads": dict(st),
               "byte0_bit7": {"set": b0.get(0x80, 0), "clear": b0.get(0, 0)}, "first_ctrl_frames": first},
              open(os.path.join(DATA, "flight", s + ".ctrl_bytes.json"), "w"), indent=1)
    print(s, "pid pairs", res["pairs"], "match", res["pid_matches_slot_delta"], "adjacent", res["pairs_adjacent"],
          res["adjacent_match"], "| ctrl", len(ctrl), "b7", fb["b7"], "b8", fb["b8"], "b5", fb["b5"], "status", dict(st))
    for r in res["reply_pid_vs_prev_tx"]:
        print("  reply", r)
json.dump(out, open(os.path.join(DATA, "bind", "pid_coverage.json"), "w"), indent=1)
