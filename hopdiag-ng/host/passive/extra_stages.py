"""Stages that run after the blind engine, on the same instrument, for what the blind steps cannot reach.

  fast_family   when no bit rate was established (typically a 1 Mbit/s link, where the IRX4 has no short correlator):
                capture with the XN297 chip-family preamble 71 0F 55 as a 24-bit sync at 1 Mbit/s and 250 kbit/s on
                the channels where the transmitter's energy was found, and test every capture with the XN297 frame
                check (scrambled or not, 3 to 5 address bytes, plain or enhanced). This is a CHIP-FAMILY hypothesis:
                every XN297 transmitter sends that preamble, whatever its protocol. It is not a protocol lookup.
                A capture count alone proves nothing (noise matches 24 bits now and then); the family is asserted
                only when the 16-bit frame check validates on at least 3 distinct frames and on half of them.
  a7105_check   when the engine ends with a 32-bit sync at a rate the A7105 supports: one capture with the A7105,
                the sync as its 32-bit ID code, and the same check applied. A second, independent receiver chip
                with an exact 32-bit correlator and a 64-byte buffer.

Both add findings with their own labels and evidence, and never change a finding of the blind engine."""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "xn297probe"), os.path.join(HERE, "..", "blindrf")]
import analysis as an  # noqa: E402
import xn297_py  # noqa: E402

XN297_PREAMBLE = "710f55"
A7105_RATES = {500_000 // n for n in range(1, 257) if 500_000 % n == 0}


def _energy_channels(eng, limit=4):
    out = []
    for f in eng.findings:
        if f["id"].startswith("energy_") and f["label"] != "UNRESOLVED":
            for c in (f.get("value") or {}).get("candidates", []):
                if c["channel"] not in out:
                    out.append(c["channel"])
    return out[:limit]


def _acq(eng, q, req, reason):
    try:
        return eng.acquire(q, req, reason)
    except Exception as e:  # budget exhausted or stopped
        if type(e).__name__ == "BudgetExhausted":
            return None, [], {"outcome": "budget"}
        raise


def fast_family(eng):
    F = {f["id"]: f for f in eng.findings}
    known = F["rate"]["value"].get("rate") if "rate" in F and F["rate"]["label"] != "UNRESOLVED" else None
    if known and (eng.k.get("cell") or known not in (1_000_000, 250_000)):
        return                               # the blind engine validated a framing, or the rate is not an XN297 rate
    chans = _energy_channels(eng)
    if not chans:
        return
    if eng.phase in (None, "tx_off", "rx_only"):
        eng.set_phase("tx_on", "Switch the TRANSMITTER ON (receiver off)")
    tried, refused, hits = [], [], {}
    for rate in ((known,) if known else (1_000_000, 250_000)):
        for ch in chans:
            req = {"kind": "rxraw", "rate": rate, "ch": ch, "sync": XN297_PREAMBLE, "len": 32, "min_dbm": -85, "seconds": eng.secs}
            aid, lines, res = _acq(eng, "X1 chip-family preamble", req, "XN297 preamble as sync at %d bit/s on ch %d: the blind steps found energy "
                                   "here but no bit rate; this module has no short correlator above 500 kbit/s" % (rate, ch))
            if res.get("outcome") == "budget":
                break
            if res.get("outcome") != "completed":
                refused.append({"capture": aid, "rate": rate, "channel": ch, "note": res.get("note")})
                continue
            caps = [c for c in an.parse_raw(lines) if "data" in c]
            tried.append({"capture": aid, "rate": rate, "channel": ch, "captures": len(caps)})
            distinct = {bytes(c["data"]) for c in caps}
            for d in distinct:
                for r in xn297_py.probe(d, max_out=4):
                    key = (rate, r["addr"], r["addr_len"], r["scramble"], r["enhanced"], len(r["payload"]) // 2)
                    h = hits.setdefault(key, {"payloads": set(), "channels": {}, "captures": set(), "distinct": {}})
                    h["payloads"].add(r["payload"])
                    h["channels"][ch] = h["channels"].get(ch, 0) + 1
                    h["captures"].add(aid)
            for h in hits.values():
                h["distinct"][aid] = len(distinct)
    ev = [t["capture"] for t in tried]
    best = max(hits.items(), key=lambda kv: len(kv[1]["payloads"]), default=None)
    total = sum(best[1]["distinct"].get(a, 0) for a in best[1]["captures"]) if best else 0
    if best and len(best[1]["payloads"]) >= 3 and 2 * len(best[1]["payloads"]) >= total:
        (rate, addr, alen, scr, enh, plen), h = best
        # the check covers address + payload as one block: where the address ends cannot be told while the first payload
        # bytes are constant. Every split that validated is listed.
        splits = sorted({(k[2], k[1]) for k, x in hits.items() if k[0] == rate and k[3] == scr and k[4] == enh
                         and k[2] + k[5] == alen + plen and len(x["payloads"]) == len(h["payloads"])})
        pl = sorted(h["payloads"])
        const = [i for i in range(plen) if len({p[2 * i:2 * i + 2] for p in pl}) == 1]
        eng.find("fast_family", "MEASURED", "frames that follow the XN297 preamble 71 0F 55 at %d bit/s pass the XN297 16-bit frame check: "
                 "%d distinct payloads of %d distinct captures on channel(s) %s" % (rate, len(pl), total, sorted(h["channels"])),
                 {"rate": rate, "channels": h["channels"], "valid_distinct": len(pl), "distinct_captures": total, "tried": tried}, sorted(h["captures"]))
        eng.find("fast_framing", "DERIVED", "XN297 framing: %s, %s, address plus payload %d bytes. Address/payload split not decidable from "
                 "these captures: %s. With the longest address: %d-byte address %s, %d payload bytes; constant payload bytes: %s"
                 % ("scrambled" if scr else "not scrambled", "enhanced (with packet control field)" if enh else "plain", alen + plen,
                    ", ".join("%d-byte address %s" % x for x in splits), alen, addr, plen, const),
                 {"address": addr, "address_bytes": alen, "scrambled": scr, "enhanced": enh, "payload_bytes": plen,
                  "block_bytes": alen + plen, "address_candidates": [{"bytes": a_, "address": ad} for a_, ad in splits],
                                            "constant_payload_bytes": const, "example_payloads": pl[:6],
                                            "rule": "accepted: frame check valid on >= 3 distinct frames and on at least half of the distinct captures"},
                 sorted(h["captures"]))
        if not known:
            eng.find("rate", "MEASURED", "bit rate %d bit/s (frames validated after the XN297 preamble; not found by the blind rate search, "
                 "which this module cannot run above 500 kbit/s)" % rate, {"rate": rate, "method": "chip-family preamble"}, sorted(h["captures"]))
    else:
        n_caps = sum(t["captures"] for t in tried)
        eng.find("fast_family", "UNRESOLVED", "no XN297 link established: %d captures after the preamble 71 0F 55 on channel(s) %s, %s. "
                 "Not excluded: nRF24-native framing (8-bit preamble, needs the address), 2 Mbit/s, or a modulation these chips do not "
                 "demodulate" % (n_caps, chans, "none passed the frame check" if not best else
                                 "%d passed the frame check, below the acceptance rule" % len(best[1]["payloads"])),
                 {"tried": tried, "refused": refused}, ev)


def a7105_check(eng):
    k = eng.k
    cell, sync, rate = k.get("cell"), k.get("sync"), k.get("rate")
    F = {f["id"]: f for f in eng.findings}
    link = ((F.get("link_channel") or {}).get("value") or {}).get("ch")
    if link is None:
        return
    if not (eng.phase or "").startswith("link"):
        if not eng.set_phase("link_rest", "Switch the TRANSMITTER and the RECEIVER ON again (link running, controls at rest)"):
            return
    if not cell or not sync or len(sync) != 8 or rate not in A7105_RATES or link is None:
        return
    n = min(61, max(16, eng.block_capture_bytes(cell) + 1))
    base = {"kind": "rxraw", "rate": rate, "ch": link, "sync": sync, "len": n, "min_dbm": -85, "seconds": eng.secs}
    # control on the CC2500 (which correlates the last 16 bits), then the A7105 (all 32 bits as its ID code), same state
    c_aid, c_lines, c_res = _acq(eng, "X2 second receiver chip", dict(base), "control capture for the A7105 comparison")
    aid, lines, res = _acq(eng, "X2 second receiver chip", dict(base, chip="a7105"), "the same sync as the A7105's 32-bit ID code: "
                           "exact 32-bit correlation on an independent chip")
    if "budget" in (c_res.get("outcome"), res.get("outcome")):
        return
    ev = [x for x in (c_aid, aid) if x]
    if res.get("outcome") != "completed" or c_res.get("outcome") != "completed":
        eng.find("a7105_check", "UNRESOLVED", "A7105 comparison not made: %s" % (res.get("note") or c_res.get("note")),
                 {"outcome": res.get("outcome"), "control_outcome": c_res.get("outcome")}, ev)
        return

    def heads(ls):
        d = [c["data"][:4].hex() for c in an.parse_raw(ls) if "data" in c and len(c["data"]) >= 4]
        top = max(set(d), key=d.count) if d else None
        return len(d), top, d.count(top) if top else 0

    cn, ctop, cc = heads(c_lines)
    an_, atop, ac = heads(lines)
    val = {"channel": link, "control": {"captures": cn, "common_header": ctop, "with_it": cc},
           "a7105": {"captures": an_, "common_header": atop, "with_it": ac}}
    if cn >= 6 and 2 * cc >= cn and an_ >= 6 and atop == ctop and 2 * ac >= an_:
        eng.find("a7105_check", "MEASURED", "second chip: the A7105 with the sync %s as its 32-bit ID code received %d captures on channel "
                 "%d and %d begin with the same four bytes (%s) as the CC2500 control (%d of %d): the sync matches over all 32 bits on a second chip"
                 % (sync, an_, link, ac, atop, cc, cn), val, ev)
    else:
        eng.find("a7105_check", "UNRESOLVED", "second chip: A7105 %d captures (%d with header %s), CC2500 control %d (%d with header %s): not "
                 "established. This is neutral: the A7105 modem settings (FLYSKY set) may not suit this transmitter"
                 % (an_, ac, atop, cn, cc, ctop), val, ev)


def run(eng):
    """called by the session runner after Engine.run(); returns the updated result dict"""
    for stage in (fast_family, a7105_check):
        try:
            stage(eng)
        except Exception as e:  # noqa: BLE001  a failing extra stage must not lose the blind result
            if type(e).__name__ == "BudgetExhausted":
                break
            eng.find("stage_error_%s" % stage.__name__, "UNRESOLVED", "extra stage %s failed: %r" % (stage.__name__, e), {}, [])
    return eng
