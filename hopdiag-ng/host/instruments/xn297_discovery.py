#!/usr/bin/env python3
"""Address discovery for XN297-family links from raw captures (mpm-v2 bench `rxraw` after the XN297 preamble),
with nothing about the protocol supplied: no address, no payload layout, no channel plan.

  1. each @raw capture -> xn297probe.probe(): every (address length, standard/enhanced, scrambled) hypothesis whose
     own CRC-16 checks; CRC failures produce no hypothesis at all
  2. hypotheses aggregated across captures: an address seen in >= min_frames independent CRC-valid frames is a
     DISCOVERED address (it was read from the bits, not configured)
  3. standard (non-enhanced) mode cannot separate address from payload in one frame (the CRC covers both): the
     longest address length whose value stays constant across frames is kept, the alternatives are reported
Output keeps the capture line numbers behind every hypothesis (raw evidence), and the channel each was heard on.
"""
from __future__ import annotations

import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "xn297probe"))
import xn297probe  # noqa: E402


def raw_setup(channel: int, air_len: int = 48) -> list[str]:
    """Bench setup for preamble-synchronised raw capture (1 Mbit/s NRF-compatible PHY, sync on 0C 71 0F 55)."""
    return ["preset nrf1m", "sync 0c710f55", "ch %d" % channel, "rxraw %d" % air_len]


def discover(raw_records, min_frames: int = 3) -> dict:
    """raw_records: iterable of (line_no, t_us, channel, air_bytes)."""
    hyp = defaultdict(lambda: {"frames": 0, "lines": [], "channels": set(), "payload_lengths": set(), "pids": set()})
    total = valid = 0
    for line_no, t, ch, air in raw_records:
        total += 1
        ms = xn297probe.probe(air)
        if not ms:
            continue
        valid += 1
        for m in ms:
            k = (m["addr"], m["enhanced"], m["scramble"])
            h = hyp[k]
            h["frames"] += 1
            if len(h["lines"]) < 50:
                h["lines"].append(line_no)
            h["channels"].add(ch)
            h["payload_lengths"].add(len(m["payload"]) // 2)
            if m["pid"] is not None:
                h["pids"].add(m["pid"])
    # chance level: a 16-bit CRC passes by accident with p = 2^-16 per hypothesis tried. Per capture the probe tries
    # 6 enhanced hypotheses and 192 standard ones (3 address lengths x 2 scrambling x 32 lengths)
    chance = {True: total * 6 / 65536.0, False: total * 192 / 65536.0}
    # standard mode: among nested hypotheses (same air bytes, different splits) keep the longest constant address
    out = []
    for (addr, enh, scr), h in hyp.items():
        if h["frames"] < min_frames:
            continue
        nested = [a for (a, e, s), hh in hyp.items() if not e and not enh and s == scr and a != addr
                  and (a.endswith(addr) or addr.endswith(a)) and hh["frames"] >= min_frames]
        longer_constant = [a for a in nested if len(a) > len(addr) and a.endswith(addr)]
        below = h["frames"] <= max(3.0, 5.0 * chance[enh])
        out.append({"address": addr, "enhanced": enh, "scrambled": scr, "frames": h["frames"],
                    "chance_level_frames": round(chance[enh], 2),
                    "channels": sorted(h["channels"]), "payload_lengths": sorted(h["payload_lengths"]),
                    "pids_seen": sorted(h["pids"]), "evidence_lines": h["lines"],
                    "status": ("below chance level (CRC coincidences expected)" if below else
                               "discovered" if (enh or not longer_constant) else "subsumed by a longer constant address"),
                    "ambiguous_with": nested if not enh else []})
    out.sort(key=lambda x: (-x["frames"], x["address"]))
    return {"captures": total, "captures_with_valid_frame": valid, "addresses": out,
            "method": "blind XN297 recovery: preamble sync, every framing hypothesis, CRC-16 must check; "
                      "no address, channel or layout supplied"}
