#!/usr/bin/env python3
"""Step 2: reconstruct every recorded stock bind episode from the decoded timelines and measure it against the
V13 source-derived state machine (SGF22_nrf24l01.ino @ 0030585a).

usage: python3 -I p51_bind_state.py DATA_DIR SESSION [SESSION ...]
Reads DATA_DIR/timelines/<session>.events.jsonl and DATA_DIR/integrity/<session>.captures.csv.
Writes DATA_DIR/bind/episodes.json, DATA_DIR/bind/bind_state_table.csv, DATA_DIR/bind/<session>.<cap>.bind_timeline.csv
Times are the receiver's microsecond counter within one capture (relative timing only; uncalibrated).
"""
import csv
import json
import os
import statistics as st
import sys

DATA = sys.argv[1]
SESS = sys.argv[2:]
os.makedirs(os.path.join(DATA, "bind"), exist_ok=True)
BIND = ("A0", "A1", "BIND_EMPTY", "CONFIRM_5X")
NOM = 15910.0  # V13 SGF22_F35_BIND_PERIOD; only a starting value, the period is fitted per episode


def fit_grid(tx):
    """least-squares t = t0 + k*P over A0/A1 times (k from rounding against a provisional period)"""
    t0 = tx[0]
    P = NOM
    for _ in range(3):
        ks = [round((t - t0) / P) for t in tx]
        if len(set(ks)) < 2:
            return t0, P, ks
        mk, mt = st.mean(ks), st.mean(tx)
        P = sum((k - mk) * (t - mt) for k, t in zip(ks, tx)) / sum((k - mk) ** 2 for k in ks)
        t0 = mt - P * mk
    return t0, P, [round((t - t0) / P) for t in tx]


episodes, table = [], []
for s in SESS:
    ev = [json.loads(l) for l in open(os.path.join(DATA, "timelines", s + ".events.jsonl"))]
    integ = {r["cap"]: r for r in csv.DictReader(open(os.path.join(DATA, "integrity", s + ".captures.csv")))}
    bycap = {}
    for e in ev:
        bycap.setdefault(e["cap"], []).append(e)
    for cap, es in sorted(bycap.items()):
        b = [e for e in es if e["cls"] in BIND]
        if not b:
            continue
        b.sort(key=lambda e: e["t_us"])
        tx = [e["t_us"] for e in b if e["cls"] in ("A0", "A1")]
        if len(tx) < 2:
            continue
        t0, P, _ = fit_grid(tx)
        rows = []
        for e in b:
            x = (e["t_us"] - t0) / P
            k = round(x) if e["cls"] in ("A0", "A1") else int(x // 1)
            off = e["t_us"] - (t0 + k * P)
            rows.append({"t_us": e["t_us"], "slot": k, "offset_us": round(off, 1), "cls": e["cls"],
                         "payload": e["payload"], "pid": e["pid"], "line": e["line"]})
        a0 = [r for r in rows if r["cls"] == "A0"]
        a1 = [r for r in rows if r["cls"] == "A1"]
        rep = [r for r in rows if r["cls"] in ("BIND_EMPTY", "CONFIRM_5X")]
        tx_res = [r["offset_us"] for r in rows if r["cls"] in ("A0", "A1")]
        slots_tx = sorted({r["slot"] for r in rows if r["cls"] in ("A0", "A1")})
        span = slots_tx[-1] - slots_tx[0] + 1
        ep = {"session": s, "cap": cap, "segment": es[0]["segment"], "phase": es[0]["phase"],
              "usbdrop_bytes": int(integ[cap]["usbdrop_bytes"] or 0), "lines_lost": integ[cap]["lines_lost"],
              "fitted_period_us": round(P, 2), "tx_residual_max_abs_us": round(max(abs(x) for x in tx_res), 1),
              "n_A0": len(a0), "n_A1": len(a1), "n_bind_empty": sum(r["cls"] == "BIND_EMPTY" for r in rows),
              "n_confirm_5x": sum(r["cls"] == "CONFIRM_5X" for r in rows),
              "tx_slots_spanned": span, "tx_slots_observed": len(slots_tx), "tx_slots_missing": span - len(slots_tx),
              "first_slot": slots_tx[0], "last_slot": slots_tx[-1]}
        if a0 and a1:
            ep["last_A0_slot"] = max(r["slot"] for r in a0)
            ep["first_A1_slot"] = min(r["slot"] for r in a1)
            ep["A0_A1_overlap"] = ep["last_A0_slot"] >= ep["first_A1_slot"]
            ep["A1_on_A0_grid"] = all(abs(r["offset_us"]) < 200 for r in a1)
            ep["slots_between_last_A0_and_first_A1"] = ep["first_A1_slot"] - ep["last_A0_slot"]
        for r in rep:
            r["after_slot_cls"] = next((q["cls"] for q in rows if q["slot"] == r["slot"] and q["cls"] in ("A0", "A1")), "unobserved")
        ep["replies"] = [{"cls": r["cls"], "payload": r["payload"], "pid": r["pid"], "slot": r["slot"],
                          "offset_after_slot_us": r["offset_us"], "slot_tx_observed": r["after_slot_cls"],
                          "A0_slots_observed_after": sum(1 for q in a0 if q["slot"] > r["slot"]),
                          "A1_slots_observed_after": sum(1 for q in a1 if q["slot"] > r["slot"]),
                          "A1_slots_observed_before": sum(1 for q in a1 if q["slot"] < r["slot"])} for r in rep]
        # first frames on the flight address in the same capture after the last bind transmission
        last = max(tx)
        fl = [e for e in es if e["cls"] in ("CTRL", "STATUS1", "FLIGHT_EMPTY") and e["t_us"] > last][:3]
        ep["first_flight_after_bind"] = [{"dt_us": e["t_us"] - last, "cls": e["cls"], "payload": e["payload"],
                                          "ch": e["ch"]} for e in fl]
        episodes.append(ep)
        with open(os.path.join(DATA, "bind", "%s.%s.bind_timeline.csv" % (s, cap)), "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) + ["after_slot_cls"], restval="")
            w.writeheader()
            w.writerows(rows)
        table.append({k: ep.get(k) for k in ("session", "cap", "segment", "phase", "n_A0", "n_A1", "n_bind_empty",
                                             "n_confirm_5x", "tx_slots_spanned", "tx_slots_missing", "usbdrop_bytes",
                                             "fitted_period_us", "tx_residual_max_abs_us", "last_A0_slot",
                                             "first_A1_slot", "A1_on_A0_grid")}
                     | {"replies": ";".join("%s%s@slot%d+%dus" % (r["cls"], ":" + r["payload"] if r["payload"] else "",
                                                                   r["slot"], r["offset_after_slot_us"]) for r in ep["replies"])})
json.dump(episodes, open(os.path.join(DATA, "bind", "episodes.json"), "w"), indent=1)
with open(os.path.join(DATA, "bind", "bind_state_table.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(table[0].keys()))
    w.writeheader()
    w.writerows(table)
# summary of A0 cadence across all episodes
gaps = []
for ep in episodes:
    pass
for t in table:
    print(json.dumps(t))
allP = [e["fitted_period_us"] for e in episodes if e["tx_slots_observed"] >= 10]
print("fitted bind period over %d episodes with >=10 slots: median %.2f min %.2f max %.2f" %
      (len(allP), st.median(allP), min(allP), max(allP)))
offs = [r["offset_after_slot_us"] for e in episodes for r in e["replies"]]
print("reply offsets after slot (us):", sorted(offs))
