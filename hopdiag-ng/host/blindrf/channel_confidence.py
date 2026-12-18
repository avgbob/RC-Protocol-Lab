"""Channel confidence: separates 'frames were DECODED while tuned to channel N' from 'the transmitter is CONFIRMED to
transmit on channel N'. A receiver tuned to N can decode a strong transmission on another frequency (limited
selectivity, image/spurious responses, intermodulation with nearby interferers such as Wi-Fi), so decoding alone is
evidence of reception, not of the transmitting frequency.

Evidence per channel, all from measurements already taken (nothing protocol-specific):
  decode          CRC-valid (or structure-matched) frames of the family on N                 -> RECEIVED
  rssi_margin     family RSSI on N relative to the strongest channel carrying the same family
  content         same content as the strongest channel (duplicate) vs content unique to N
  timing          frames on N arrive in time slots the strongest channel leaves empty (independent schedule) vs in
                  the same slots (one transmission seen twice) vs no common clock
  interference    arrivals locked to an interferer period (e.g. Wi-Fi beacons, 102.4 ms) in the baseline
  negative_ctrl   the same measurement on control frequencies where no transmission is expected decodes nothing
  selectivity     the receiver's measured rejection at this frequency offset (if a calibration is available)

Labels (most specific that the evidence supports, never stronger):
  CONFIRMED_TRANSMITTING  decoded, no stronger duplicate, and either independent timing or unique content
  LIKELY_TRANSMITTING     decoded, plausible level, but timing/content checks not possible
  RECEIVED_DUPLICATE      decoded, same content as a much stronger channel and same slots or no timing: a
                          spurious / leakage reception candidate
  INTERFERENCE_LOCKED     decoded only in arrivals locked to an interferer period
  UNRESOLVED              conflicting or insufficient evidence
  NOT_OBSERVED            nothing decoded (absence is not proof: dwell / coverage stated)
The result keeps every number used, so a later hardware experiment (e.g. interferer off/on) can change the label."""
from __future__ import annotations

import statistics

LEAK_DB = 15.0          # duplicate content this much weaker than the strongest channel: leakage candidate
LOCK_TOL_US = 2000.0    # arrival within this of an interferer-period grid counts as locked


def periodicity_lock(times_us, period_us, tol_us=LOCK_TOL_US):
    """share of arrivals whose phase modulo period_us falls in one +-tol window (1.0 = fully locked)"""
    if not times_us or not period_us or len(times_us) < 4:
        return None
    ph = sorted((t % period_us) for t in times_us)
    best = 0
    j = 0
    for i in range(len(ph)):
        while ph[i] - ph[j] > 2 * tol_us:
            j += 1
        best = max(best, i - j + 1)
    # wrap-around window
    ext = ph + [p + period_us for p in ph]
    j = 0
    for i in range(len(ext)):
        while ext[i] - ext[j] > 2 * tol_us:
            j += 1
        best = max(best, min(i - j + 1, len(ph)))
    return best / len(ph)


def slot_overlap(times_a, times_b, slot_us, frac=0.15):
    """share of B's arrivals within frac x slot of an A arrival on the common clock (same transmission seen twice);
    arrivals in A's gaps (e.g. half a slot away) do not count"""
    import bisect
    if not times_a or not times_b or not slot_us:
        return None
    a = sorted(times_a)
    hit = 0
    for t in times_b:
        i = bisect.bisect_left(a, t)
        d = min(abs(t - a[j]) for j in (i - 1, i) if 0 <= j < len(a))
        hit += d <= frac * slot_us
    return hit / len(times_b)


def score(channels, interferer_periods_us=(102400.0,), negative_controls=None, selectivity_db=None):
    """channels: {ch: {"decoded": int, "rssi_median": dBm or None, "content": hashable or None, "times_us": [...] or
    None, "same_clock": instrument id or None, "slot_us": float or None, "dwell_s": float}}.
    negative_controls: {freq: decoded_count}. selectivity_db: {offset_mhz: rejection_db} (optional calibration)."""
    dec = {c: v for c, v in channels.items() if v.get("decoded", 0) > 0}
    out = {}
    neg_clean = None if negative_controls is None else all(n == 0 for n in negative_controls.values())
    top = max(dec, key=lambda c: (dec[c].get("rssi_median") if dec[c].get("rssi_median") is not None else -127)) if dec else None
    for c, v in channels.items():
        ev = {"decoded": v.get("decoded", 0), "dwell_s": v.get("dwell_s"), "rssi_median": v.get("rssi_median")}
        if not v.get("decoded"):
            out[c] = {"label": "NOT_OBSERVED", "evidence": ev,
                      "note": "absence after %s s on this channel is not proof of no transmission" % v.get("dwell_s")}
            continue
        ev["strongest_channel"] = top
        margin = None
        if top is not None and c != top and v.get("rssi_median") is not None and dec[top].get("rssi_median") is not None:
            margin = dec[top]["rssi_median"] - v["rssi_median"]
        ev["db_below_strongest"] = margin
        same_content = (c != top and v.get("content") is not None and v.get("content") == dec[top].get("content"))
        ev["same_content_as_strongest"] = same_content
        overlap = None
        if c != top and v.get("times_us") and dec[top].get("times_us") and v.get("same_clock") \
                and v.get("same_clock") == dec[top].get("same_clock"):
            overlap = slot_overlap(dec[top]["times_us"], v["times_us"], v.get("slot_us") or dec[top].get("slot_us"))
        ev["slot_overlap_with_strongest"] = overlap
        locks = {p: periodicity_lock(v.get("times_us") or [], p) for p in interferer_periods_us}
        ev["interferer_lock"] = locks
        ev["negative_controls_clean"] = neg_clean
        if selectivity_db and top is not None and c != top:
            off = abs(c - top)
            rej = selectivity_db.get(off)
            ev["receiver_rejection_db_at_offset"] = rej
            if rej is not None and margin is not None:
                ev["level_consistent_with_leakage"] = abs(margin - rej) <= 6
        locked = any(x is not None and x >= 0.8 for x in locks.values())
        if c == top:
            label = "CONFIRMED_TRANSMITTING" if neg_clean is not False else "LIKELY_TRANSMITTING"
        elif locked and (margin is None or margin >= LEAK_DB):
            label = "INTERFERENCE_LOCKED"
        elif same_content and margin is not None and margin >= LEAK_DB and overlap is not None and overlap >= 0.8:
            # same content alone is NOT leakage evidence: a hop channel carries the same packets; the duplicate
            # verdict needs the frames to coincide in time with the strongest channel's
            label = "RECEIVED_DUPLICATE"
        elif overlap is not None and overlap <= 0.2 and not locked:
            label = "CONFIRMED_TRANSMITTING"
        elif not same_content and not locked:
            label = "LIKELY_TRANSMITTING"
        else:
            label = "UNRESOLVED"
        out[c] = {"label": label, "evidence": ev}
    return {"channels": out, "strongest": top,
            "rule": "decoding on a channel shows reception there; transmission on it needs independent timing or "
                    "unique content, and no stronger duplicate or interferer lock",
            "open_questions": [c for c, v in out.items() if v["label"] in ("UNRESOLVED", "RECEIVED_DUPLICATE",
                                                                          "INTERFERENCE_LOCKED", "LIKELY_TRANSMITTING")]}
