#!/usr/bin/env python3
"""Short receive-only reception diagnostic for an XN297 link on the IRX4 Plus (hdng-rx 0.3.1, unchanged).

  py -3 tools\\rx_diag.py COM4 [--channels 12 27 42 57] [--seconds 5] [--out rx_diag.jsonl]

Nothing is transmitted: the port is opened through the receive-only link (the firmware must identify as hdng-rx with
tx=never, or the tool stops). The bound transmitter and aircraft (motors disconnected) stay ON and untouched.

Steps (the console says what to do and waits for Enter before each part):
  A. inventory: every channel 0..84 for 0.5 s at 1 Mbit/s with the XN297 preamble; frames of each identity counted
     by payload-length class (the operational class = most distinct payloads); the channels to compare are the
     --channels given plus the inventory's best ones (at most 6 in all)
  B. per chosen channel, transmitter at about 1 m: a conventional capture (set up, SECONDS, stop)
  C. the same channels, same distance: continuous reception (one capture left running, read in 1 s pieces)
  D. per chosen channel again, transmitter at about 30 cm (only the distance changes)
For each capture: raw receptions, operational frames and short frames (per second), other identities, and the
module's counters (usbdrop / discards / overflows). Every line received is written to --out with the step it belongs to."""
import argparse
import json
import os
import sys
import time
from collections import Counter

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(H, "host", d) for d in ("irx4", "xn297probe", "passive", "blindrf")]
sys.path.append(os.path.join(H, "host", "third_party", "mpmv2_cb6da60", "lib", "pyserial"))
import engine as E  # noqa: E402
import instrument as IN  # noqa: E402
import link as L  # noqa: E402
import xn297_py  # noqa: E402


def classify(lines, pays=None):
    ids = Counter()
    for l in lines:
        w = l.split()
        if not w or w[0] != "@raw" or len(w) < 4:
            continue
        try:
            r = next(iter(xn297_py.probe(bytes.fromhex(w[3]), max_out=4)), None)
        except ValueError:
            r = None
        ids[(r["addr"], len(r["payload"]) // 2) if r else (None, None)] += 1
        if r and pays is not None:
            pays.setdefault(r["addr"], []).append(bytes.fromhex(r["payload"]))
    return ids


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("port")
    ap.add_argument("--channels", nargs="*", type=int, default=[])
    ap.add_argument("--seconds", type=float, default=5.0)
    ap.add_argument("--out", default="rx_diag.jsonl")
    a = ap.parse_args()
    log = open(a.out, "a", encoding="utf-8")
    lk = L.Link(L.SerialTransport(a.port))
    inst = IN.Irx4Instrument(lk)                     # raises unless the receive-only firmware answers
    print("Module: %s" % {k: inst.identity.get(k) for k in ("hdng-rx", "fw", "tx", "guard")})
    base = {"kind": "rxraw", "rate": 1_000_000, "sync": "710f55", "len": 32, "min_dbm": -75}

    def cap(step, ch, seconds, **extra):
        res = inst.acquire(dict(base, ch=ch, seconds=seconds, **extra))
        log.write(json.dumps({"step": step, "ch": ch, "seconds": seconds, "extra": extra, "t": time.time(),
                              "outcome": res["outcome"], "integrity": res.get("integrity"), "lines": res["lines"]}) + "\n")
        log.flush()
        return res

    input("\nTransmitter and aircraft ON and bound (motors disconnected), transmitter about 1 m from the module, "
          "sticks centred. Press Enter to start the inventory (about 2 minutes)...")
    inv, pays = {}, {}
    for ch in range(85):
        inv[ch] = classify(cap("A-inventory", ch, 0.5)["lines"], pays)
    allid = Counter()
    for c in inv.values():
        for (ad, _), n in c.items():
            if ad:
                allid[ad] += n
    addr = allid.most_common(1)[0][0] if allid else None
    tot = Counter()
    for c in inv.values():
        tot.update({k: v for k, v in c.items() if k[0] == addr})
    op = E.operational_class(pays.get(addr, []))       # the engine's rule: most distinct payloads
    print("\nIdentity %s; frame classes %s; operational class: %s-byte payloads" % (addr, E.frame_classes(pays.get(addr, [])), op))
    per = {ch: c.get((addr, op), 0) for ch, c in inv.items()}
    best = [ch for ch in sorted(per, key=lambda c: -per[c]) if per[ch]][:6]
    chans = (a.channels + [c for c in best if c not in a.channels])[:6]
    print("Inventory (operational frames per 0.5 s): %s" % {c: per[c] for c in best})
    print("Channels compared: %s" % chans)

    def report(step, ch, res, seconds):
        ids = classify(res["lines"])
        o, s = ids.get((addr, op), 0), sum(n for (ad, L_), n in ids.items() if ad == addr and L_ is not None and op is not None and L_ < op)
        oth = sum(n for (ad, _), n in ids.items() if ad and ad != addr)
        raw = sum(ids.values())
        print("  %-14s ch %2d  %4.1f s  raw %4d  operational %4d (%5.1f/s)  short %4d (%5.1f/s)  other ids %3d  integrity %s" % (
            step, ch, seconds, raw, o, o / seconds, s, s / seconds, oth, {k: v for k, v in (res.get("integrity") or {}).items() if k != "checked"}))

    input("\nB: conventional captures, transmitter about 1 m. Press Enter...")
    for ch in chans:
        report("B-conventional", ch, cap("B-conventional", ch, a.seconds), a.seconds)
    input("\nC: continuous reception, same position. Press Enter...")
    for ch in chans:
        lines, n = [], int(round(a.seconds))
        for i in range(n):
            r = cap("C-continuous", ch, 1.0, keep_running=i < n - 1, continue_previous=i > 0)
            lines += r["lines"]
        report("C-continuous", ch, dict(r, lines=lines), float(n))
    input("\nD: move ONLY the transmitter to about 30 cm from the module (same orientation), then press Enter...")
    for ch in chans:
        report("D-30cm", ch, cap("D-30cm", ch, a.seconds), a.seconds)
    lk.close()
    print("\nDone. Every line is in %s; send that file." % os.path.abspath(a.out))


if __name__ == "__main__":
    main()
