#!/usr/bin/env python3
"""Step 1: integrity inventory + machine-readable event timelines for every recorded session.

usage: python3 -I p51_decode_corpus.py HOPDIAG_NG_DIR FIXTURES_DIR OUT_DIR SESSION [SESSION ...]
Writes, per session: OUT_DIR/timelines/<session>.events.jsonl (one decoded frame per line, wrap-unwrapped instrument
time), OUT_DIR/integrity/<session>.captures.csv; plus OUT_DIR/integrity/inventory.json and decoder_validation.json.
Instrument timestamps are the receiver's microsecond counter (not calibrated, not RF-precise). Host times are USB
arrival times and are not used for RF timing.
"""
import csv
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import p51lib as L  # noqa: E402

HD, FX, OUT = sys.argv[1:4]
SESSIONS = sys.argv[4:]
X, XSHA = L.load_xn297(HD)
os.makedirs(os.path.join(OUT, "timelines"), exist_ok=True)
os.makedirs(os.path.join(OUT, "integrity"), exist_ok=True)


def flight_addr_from_bind(evs):
    for e in evs:
        p = bytes.fromhex(e["payload"])
        if e["addr"] == L.BIND_ADDR and len(p) == 8 and p[0] in (0xA0, 0xA1):
            return L.v13_identity(p[5], p[7]), p[5:8].hex()
    return None, None


inv = {"decoder": {"file": "hopdiag-ng/host/xn297probe/xn297_py.py", "sha256": XSHA,
                   "restriction": "enhanced, scrambled, 5-byte address"}, "sessions": {}}
val = {"compared": 0, "agree": 0, "restricted_only": 0, "probe_only_enh5": 0, "probe_other_framing": 0}
for sname in SESSIONS:
    sd = os.path.join(FX, sname)
    caps = L.load_session(sd)
    man_ok = man_n = None
    mp = os.path.join(sd, "SHA256SUMS.txt")
    if os.path.isfile(mp):
        man = [l.split("  ", 1) for l in open(mp).read().splitlines() if l]
        bad = []
        for h, f in man:
            p = os.path.join(sd, f.split("/", 2)[-1] if f.startswith("sessions/") else f)
            if not os.path.isfile(p) or hashlib.sha256(open(p, "rb").read()).hexdigest() != h:
                bad.append(f)
        man_n, man_ok = len(man), not bad
    events, rows = [], []
    for c in caps:
        m = c["meta"]
        integ = m.get("integrity") or {}
        stop = " ".join(r[1] for r in (m.get("replies") or []) if isinstance(r, list) and len(r) > 1)
        dm = re.search(r"raw=(\d+) drop=(\d+) ovf=(\d+)", stop)
        req = m.get("request") or {}
        lines = list(L.raw_lines(c["raw"]))
        ts = L.unwrap([t for t, _, _, _ in lines])
        n_dec = 0
        for i, ((t, ch, air, raw), tu) in enumerate(zip(lines, ts)):
            r = L.decode_enh5(air)
            # decoder validation on a deterministic sample: every 25th line of each capture
            if i % 25 == 0:
                full = X.probe(air, max_out=4)
                f5 = [x for x in full if x["addr_len"] == 5 and x["enhanced"] and x["scramble"]]
                val["compared"] += 1
                if r and f5 and f5[0]["addr"] == r[0] and f5[0]["payload"] == r[1].hex():
                    val["agree"] += 1
                elif r and not f5:
                    val["restricted_only"] += 1
                elif f5 and not r:
                    val["probe_only_enh5"] += 1
                elif full and not r:
                    val["probe_other_framing"] += 1
                elif not full and not r:
                    val["agree"] += 1
            if not r:
                continue
            n_dec += 1
            events.append({"session": sname, "cap": c["id"], "line": i, "t_dev": t, "t_us": tu, "ch": ch,
                           "addr": r[0], "len": len(r[1]), "payload": r[1].hex(), "pid": r[2],
                           "phase": m.get("phase"), "segment": req.get("segment")})
        rows.append({"cap": c["id"], "phase": m.get("phase"), "segment": req.get("segment"), "kind": req.get("kind"),
                     "ch": req.get("ch"), "requested_s": req.get("seconds"),
                     "continue_previous": req.get("continue_previous"), "lines": len(lines), "decoded_enh5": n_dec,
                     "sha_ok": c["sha_ok"], "lines_lost": integ.get("lines_lost"),
                     "usbdrop_bytes": integ.get("usbdrop_bytes"), "fifo_overflows": integ.get("fifo_overflows"),
                     "firmware_discards": integ.get("firmware_discards"),
                     "dev_raw": dm and int(dm.group(1)), "dev_drop": dm and int(dm.group(2)),
                     "dev_ovf": dm and int(dm.group(3)),
                     "span_s": round((ts[-1] - ts[0]) / 1e6, 3) if len(ts) > 1 else 0,
                     "utc": m.get("utc")})
    fa, ident = flight_addr_from_bind([e for e in events if e["addr"] == L.BIND_ADDR and e["len"] == 8])
    for e in events:
        e["cls"] = L.classify(e["addr"], bytes.fromhex(e["payload"]), fa)
    with open(os.path.join(OUT, "timelines", sname + ".events.jsonl"), "w") as f:
        for e in events:
            f.write(json.dumps(e, separators=(",", ":")) + "\n")
    with open(os.path.join(OUT, "integrity", sname + ".captures.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    cls = {}
    for e in events:
        cls[e["cls"]] = cls.get(e["cls"], 0) + 1
    inv["sessions"][sname] = {
        "captures": len(caps), "captures_sha_ok": sum(c["sha_ok"] for c in caps),
        "manifest_entries": man_n, "manifest_ok": man_ok,
        "raw_lines": sum(r["lines"] for r in rows), "decoded_enh5": len(events),
        "identity_bytes_from_bind": ident, "flight_addr_v13_rule": fa,
        "flight_addr_observed_frames": sum(1 for e in events if e["addr"] == fa) if fa else 0,
        "class_counts": dict(sorted(cls.items())),
        "captures_lines_lost": sum(1 for r in rows if r["lines_lost"]),
        "usbdrop_bytes_total": sum(r["usbdrop_bytes"] or 0 for r in rows),
        "fifo_overflows_total": sum(r["fifo_overflows"] or 0 for r in rows),
        "firmware_discards_total": sum(r["firmware_discards"] or 0 for r in rows),
        "distinct_bind_payloads": sorted({e["payload"] for e in events if e["addr"] == L.BIND_ADDR}),
    }
    print(sname, json.dumps({k: v for k, v in inv["sessions"][sname].items() if k != "distinct_bind_payloads"}), flush=True)
inv["decoder_validation"] = val
json.dump(inv, open(os.path.join(OUT, "integrity", "inventory.json"), "w"), indent=1)
print("decoder validation:", val)
