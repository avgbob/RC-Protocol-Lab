#!/usr/bin/env python3
"""Independent parser and analysis of R2 consolidated captures (usb.raw only).

Does not import the recorder, contributor-kit or analyze_capture.  The line format is taken from
the firmware (SGF22_nrf24l01.ino, p51_service_body):

    ['\\n'] P,<seq>,<tick_us>,<EVENT>,<a>,<b>,<c>,<RAWHEX>*<XX>\\n

XX = XOR of every byte from 'P' up to (not including) '*'.  Marker events (SESSION, OFF_TIMING,
OFF_COUNTS, LOG_METRICS, LOG_TIMING, LOG_COUNTS) carry the NEXT ordinary sequence number and do not
consume one; LOG_OVERFLOW and every other event consume one.

    python3 r2_evidence.py <capture dir> [--json out.json]
"""
import argparse
import collections
import json
import sys
from pathlib import Path

MARKERS = {"SESSION", "OFF_TIMING", "OFF_COUNTS", "LOG_METRICS", "LOG_TIMING", "LOG_COUNTS"}
BIND_PERIOD = 15910          # SGF22_F35_BIND_PERIOD
WRAP_US = 32768              # 65536 TIMER2 ticks of 0.5 us


def parse_raw(data):
    """Return (records, rejects, trailing).  A record keeps its byte offset in usb.raw."""
    records, rejects = [], []
    pos = 0
    while True:
        nl = data.find(b"\n", pos)
        if nl < 0:
            return records, rejects, data[pos:]
        line = data[pos:nl]
        start = pos
        pos = nl + 1
        if not line:
            continue                                  # SESSION lead newline or blank
        text = line.decode("latin-1")
        rec = {"offset": start, "text": text}
        try:
            body, star, cks = text.rpartition("*")
            if not star or len(cks) != 2 or not body.startswith("P,"):
                raise ValueError("framing")
            x = 0
            for ch in body.encode("latin-1"):
                x ^= ch
            if x != int(cks, 16):
                raise ValueError("checksum")
            f = body.split(",")
            if len(f) != 8:
                raise ValueError("fields")
            rec.update(seq=int(f[1]), tick=int(f[2]), event=f[3], a=int(f[4]), b=int(f[5]), c=int(f[6]), raw=f[7])
            records.append(rec)
        except ValueError as e:
            rec["reject"] = str(e)
            rejects.append(rec)


def check_sequence(records):
    """Ordinary records must be consecutive; markers must carry the next ordinary sequence number."""
    issues = []
    expect = None
    for r in records:
        if r["event"] == "SESSION":
            expect = r["seq"]                          # new session: re-anchor
            continue
        if expect is None:
            expect = r["seq"]
        if r["event"] in MARKERS:
            if r["seq"] != expect:
                issues.append({"offset": r["offset"], "kind": "marker_seq", "got": r["seq"], "expected": expect})
            continue
        if r["seq"] != expect:
            issues.append({"offset": r["offset"], "kind": "gap", "got": r["seq"], "expected": expect,
                           "event": r["event"], "missing": (r["seq"] - expect) & 0xFFFF})
        expect = (r["seq"] + 1) & 0xFFFF
    return issues


def build_attempts(records):
    seq = []
    cur = None
    for r in records:
        e = r["event"]
        if e == "EPOCH":
            if cur:
                seq.append(cur)
            cur = None
        elif e == "A0_SEND":
            if cur:
                seq.append(cur)
            cur = {"n": r["a"], "send_tick": r["tick"], "send_seq": r["seq"], "terminal": None}
        elif e in ("A0_TX_DONE", "A0_TX_TIMEOUT") and cur:
            cur.update(terminal="DONE" if e == "A0_TX_DONE" else "TIMEOUT", elapsed=r["b"], term_tick=r["tick"],
                       term_n=r["a"])
        elif e == "A0_LISTEN" and cur:
            cur.update(listen_tick=r["tick"], listen_b=r["b"], listen_c=r["c"])
    if cur:
        seq.append(cur)
    return seq


def label(a):
    if a.get("terminal") is None:
        return None
    return f"{a['terminal']}-{a['elapsed']}"


def analyse(capdir):
    capdir = Path(capdir)
    data = (capdir / "usb.raw").read_bytes()
    records, rejects, trailing = parse_raw(data)
    seq_issues = check_sequence(records)
    counts = collections.Counter(r["event"] for r in records)
    sessions = [r for r in records if r["event"] == "SESSION"]
    epochs = [r for r in records if r["event"] == "EPOCH"]
    att = build_attempts(records)
    labelled = [a for a in att if label(a)]
    lab = [label(a) for a in labelled]
    trans = collections.Counter(zip(lab, lab[1:]))
    # excess interval between consecutive terminal events (spec definition)
    excess = []
    for p, a in zip(labelled, labelled[1:]):
        expected = BIND_PERIOD + a["elapsed"] - p["elapsed"]
        observed = a["term_tick"] - p["term_tick"]
        excess.append({"prev": label(p), "cur": label(a), "n": a["n"], "excess": observed - expected,
                       "observed": observed, "send_to_term": a["term_tick"] - a["send_tick"]})
    send_to_term = collections.defaultdict(collections.Counter)
    for a in labelled:
        send_to_term[label(a)][a["term_tick"] - a["send_tick"]] += 1
    send_intervals = collections.Counter()
    for p, a in zip(att, att[1:]):
        send_intervals[(label(p), a["send_tick"] - p["send_tick"])] += 1
    metrics = [r for r in records if r["event"] in ("LOG_METRICS", "LOG_TIMING", "LOG_COUNTS")]
    return {
        "capture": capdir.name,
        "usb_raw_bytes": len(data),
        "records": len(records),
        "rejected_lines": [{"offset": r["offset"], "reason": r["reject"], "text": r["text"][:80]} for r in rejects],
        "trailing_bytes": trailing.decode("latin-1"),
        "event_counts": dict(counts),
        "sequence_issues": seq_issues,
        "first_seq": records[0]["seq"] if records else None,
        "last_seq": records[-1]["seq"] if records else None,
        "sessions": [{"offset": s["offset"], "seq": s["seq"], "session": s["a"], "backlog": s["b"],
                      "pre_drops": s["c"], "raw": s["raw"]} for s in sessions],
        "epochs": [{"offset": e["offset"], "seq": e["seq"], "epoch": e["a"], "rx": e["b"], "discarded": e["c"]}
                   for e in epochs],
        "attempts": len(att),
        "attempts_with_terminal": len(labelled),
        "outcomes": dict(collections.Counter(lab)),
        "transitions": {f"{a}->{b}": n for (a, b), n in sorted(trans.items())},
        "alternating_transitions": sum(n for (a, b), n in trans.items() if a.split("-")[0] != b.split("-")[0]),
        "excess_by_cur": {k: dict(collections.Counter(e["excess"] for e in excess if e["cur"] == k))
                          for k in sorted(set(lab))},
        "send_to_terminal_us": {k: dict(v) for k, v in send_to_term.items()},
        "send_interval_us": {f"{k[0]}|{k[1]}": n for k, n in sorted(send_intervals.items(), key=lambda x: (str(x[0][0]), x[0][1]))},
        "metric_records": len(metrics),
        "_attempt_list": att,
        "_records": records,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("capture")
    ap.add_argument("--json")
    a = ap.parse_args()
    res = analyse(a.capture)
    public = {k: v for k, v in res.items() if not k.startswith("_")}
    text = json.dumps(public, indent=1, default=str)
    if a.json:
        Path(a.json).write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
