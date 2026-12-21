#!/usr/bin/env python3
"""Decision summary of one R2 contributor capture (reads usb.raw only; ignores the recorder's integrity label).

    py -3 p51_decide.py captures\\<run dir> [--json]

Reports, per experiment (EPOCH): RX preset, identity, acquisition (ACK_EMPTY), confirmation (A1 sends, A1 TX
completion, A1 replies with 50/51 code and echo), flight entry and operational reception (OP_REPLY count and rate).
Corrections relative to the recorder (r2-research/R2_CAUSAL_INVESTIGATION.md section 5):
  * records discarded at an EPOCH (RX change) are intentional, not loss;
  * A0_TX_TIMEOUT occurs on about every second attempt by this firmware's (and V13's) A0 code path, so it is not
    counted against a capture; its effect on a receiver is not established (R2_CAUSAL_INVESTIGATION.md);
  * a lost scheduler compare (32,768 us extra) is detected from the event times and reported per phase; a loss
    inside the A1 burst breaks A1 grid timing, so that experiment must be repeated before it is interpreted.
"""
import argparse
import collections
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "r2-research")]
import r2_evidence as ev  # noqa: E402

BIND = 15910
WRAP = 32768
PRESETS = {0: "080014 stock id, V13 A1", 1: "090013 novel id, stock row, V13 A1", 2: "090013, 28 A1",
           3: "090013, 28 A1 + confirm listen", 4: "090013, stock grid (2 extra A0, A1 on grid) + listen",
           5: "41000F generated id, V13", 6: "41000F, stock grid + listen", 7: "090013 reconnect only (no bind)",
           8: "080014 reconnect only (no bind)", 9: "080014, power-down after each A1"}


def lost_revolutions(recs):
    """Event pairs whose spacing exceeds what the firmware scheduled by one timer revolution (+-3 us)."""
    out = []
    sends = [r for r in recs if r["event"] in ("A0_SEND", "A1_SEND")]
    for a, b in zip(sends, sends[1:]):
        if a["event"] == b["event"] == "A1_SEND":
            x = b["tick"] - a["tick"] - BIND
            if abs(x - WRAP) <= 3 or abs(x - 2 * WRAP) <= 6:
                out.append({"phase": "A1_burst", "at_seq": b["seq"], "excess_us": x})
    for a, b in zip(recs, recs[1:]):
        if a["event"] in ("A0_SEND", "A1_SEND") and b["event"] in ("A0_TX_DONE", "A1_TX_DONE") and \
                abs(b["tick"] - a["tick"] - b["b"] - WRAP) <= 20:
            out.append({"phase": "A0_poll" if a["event"] == "A0_SEND" else "A1_poll", "at_seq": b["seq"],
                        "excess_us": b["tick"] - a["tick"] - b["b"]})
    return out


def experiments(recs):
    exps, cur = [], None
    for r in recs:
        if r["event"] == "EPOCH":
            cur = {"rx": r["b"], "epoch": r["a"], "records": []}
            exps.append(cur)
        elif cur is not None:
            cur["records"].append(r)
    return exps


def summarise(e):
    rs = e["records"]
    c = collections.Counter(r["event"] for r in rs)
    replies = [r for r in rs if r["event"] == "A1_REPLY"]
    codes = collections.Counter(r["raw"][:2] for r in replies if r["raw"])
    op = [r for r in rs if r["event"] == "OP_REPLY"]
    fs = next((r for r in rs if r["event"] == "FLIGHT_START"), None)
    span = (rs[-1]["tick"] - fs["tick"]) / 1e6 if fs and rs else 0
    ident = next((f"{r['a']:06X}" for r in rs if r["event"] == "IDENT"), None)
    a1 = [r for r in rs if r["event"] == "A1_SEND"]
    a1_grid = [b["tick"] - a["tick"] for a, b in zip(a1, a1[1:])]
    losses = lost_revolutions(rs)
    out = {
        "rx": e["rx"], "preset": PRESETS.get(e["rx"]), "identity": ident,
        "acquisition": {"a0_sent": c["A0_SEND"], "ack_empty": c["ACK_EMPTY"]},
        "confirmation": {"a1_sent": c["A1_SEND"], "a1_tx_done": c["A1_TX_DONE"], "a1_tx_timeout": c["A1_TX_TIMEOUT"],
                         "a1_latched_ok": sum(1 for r in rs if r["event"] == "A1_TX_LATCHED" and r["b"] == 1),
                         "a1_latched_not": sum(1 for r in rs if r["event"] == "A1_TX_LATCHED" and r["b"] == 0),
                         "a1_replies": len(replies), "reply_codes": dict(codes),
                         "echo_ok": c["A1_ECHO_OK"], "echo_bad": c["A1_ECHO_BAD"],
                         "a1_interval_us": sorted(set(a1_grid)) if len(set(a1_grid)) <= 6 else
                         [min(a1_grid), max(a1_grid)] if a1_grid else []},
        "flight": {"entered": fs is not None, "reconnect": c["RECONNECT"] > 0,
                   "op_replies": len(op), "op_replies_per_s": round(len(op) / span, 1) if span else 0,
                   "op_reply_lengths": dict(collections.Counter(r["a"] for r in op))},
        "lost_timer_revolutions": losses,
    }
    a1_broken = any(l["phase"] in ("A1_burst", "A1_poll") for l in losses)
    if e["rx"] in (7, 8) or (not c["A0_SEND"] and fs):        # reconnect preset, or Bind not pressed
        verdict = ("RECONNECT_" if e["rx"] in (7, 8) else "NO_BIND_FLIGHT_") + ("REPLIES" if op else "NO_REPLIES")
    elif not c["A0_SEND"]:
        verdict = "NO_ACTIVITY"
    elif not c["ACK_EMPTY"]:
        verdict = "NO_ACK"
    elif a1_broken:
        verdict = "REPEAT_A1_TIMING_BROKEN"
    elif op:
        verdict = "OPERATIONAL_REPLIES_AFTER_BIND"
    elif fs:
        verdict = "NO_OPERATIONAL_REPLIES_AFTER_CONFIRMATION"
    else:
        verdict = "ACK_BIND_NOT_FINISHED"
    out["verdict"] = verdict
    out["cannot_conclude"] = CAVEATS.get(verdict, []) + (CODE_CAVEAT if replies else NO_CODE_CAVEAT if e["rx"] in (3, 4, 6) else [])
    return out


# What a verdict does NOT establish (P51_FIRMWARE_SELECTION.md section 3).  Printed with every result.
CAVEATS = {
    "OPERATIONAL_REPLIES_AFTER_BIND": [
        "shows that THIS identity was accepted for operation; not that the earlier failure had one single cause",
        "for RX04: does not show which of its changes (extra A0, A1 grid, listening, 28 A1) is necessary",
        "replies are the receiver's short status frames; also record whether surfaces and motor respond"],
    "NO_OPERATIONAL_REPLIES_AFTER_CONFIRMATION": [
        "acquisition and confirmation transmission happened; the failure may be identity commitment, hopping/"
        "operational-link setup, or control initialisation: none is excluded by this result",
        "does not eliminate hopping-related hypotheses (only the channel set is held equal to stock)"],
    "RECONNECT_NO_REPLIES": [
        "the stock transmitter always performs A0/ACK/A1 at power-on (C1 P51 sessions); a receiver that requires "
        "this handshake would fail reconnect-only even with the identity stored: NOT evidence that it is not stored"],
    "NO_BIND_FLIGHT_NO_REPLIES": ["same limitation as RECONNECT_NO_REPLIES"],
    "REPEAT_A1_TIMING_BROKEN": ["a lost scheduler compare moved an A1 off the grid: repeat before interpreting"],
}
CODE_CAVEAT = ["a 50/51 reply shows the receiver answered the A1; it does not by itself prove identity commitment"]
NO_CODE_CAVEAT = ["no 50/51 captured: replies can be missed (700 us window, single listen per A1); not proof of rejection"]


def analyse(capdir):
    d = ev.analyse(capdir)
    recs = d["_records"]
    epochs = {e["seq"]: e["discarded"] for e in d["epochs"]}
    real_gaps = [g for g in d["sequence_issues"] if not (g.get("event") == "EPOCH" and g["missing"] == epochs.get(g["got"]))]
    return {"capture": Path(capdir).name, "records": d["records"], "invalid_lines": len(d["rejected_lines"]),
            "unexplained_sequence_gaps": real_gaps, "session_marker": bool(d["sessions"]),
            "trailing_bytes": len(d["trailing_bytes"]),
            "capture_usable": bool(d["sessions"]) and not real_gaps and not d["rejected_lines"] and not d["trailing_bytes"],
            "timer_loss_coverage": "A0/A1 event pairs only; no operational TX timestamp is logged, so flight-period timer revolutions are not ruled out",
            "experiments": [summarise(e) for e in experiments(recs)]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("capture")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    r = analyse(a.capture)
    if a.json:
        print(json.dumps(r, indent=1))
        return
    print(f"{r['capture']}: usable={r['capture_usable']} session_marker={r['session_marker']} "
          f"unexplained_gaps={len(r['unexplained_sequence_gaps'])}")
    for e in r["experiments"]:
        print(f"  RX{e['rx']:02d} {e['preset']}  identity={e['identity']}  VERDICT={e['verdict']}")
        print(f"     ACK={e['acquisition']['ack_empty']}  A1 sent={e['confirmation']['a1_sent']} "
              f"replies={e['confirmation']['a1_replies']} codes={e['confirmation']['reply_codes']} "
              f"echo_ok={e['confirmation']['echo_ok']}  flight={e['flight']['entered']} "
              f"OP_REPLY={e['flight']['op_replies']} ({e['flight']['op_replies_per_s']}/s)  "
              f"timer_losses={len(e['lost_timer_revolutions'])}")
        for c in e["cannot_conclude"]:
            print(f"     cannot conclude: {c}")
    with open(Path(a.capture) / "p51_decide.json", "w") as f:
        json.dump(r, f, indent=1)


if __name__ == "__main__":
    main()
