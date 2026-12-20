"""Evidence-ranked bind to operational transition measurements.

Inputs are classified observed frames; packet gaps may suggest slots but never
turn into observed transmissions. A1 totals remain lower bounds if any loss
or capture boundary uncertainty affects the confirmation interval.
"""
from __future__ import annotations

import statistics
import json
import os
import re


def _median_step(frames):
    gaps = [b["t_us"] - a["t_us"] for a, b in zip(frames, frames[1:]) if 0 < b["t_us"] - a["t_us"] < 100_000]
    if not gaps:
        return None
    med = statistics.median(gaps)
    # Missing records produce multiples of the normal cadence. Prefer the
    # lower half so that a lossy capture does not inflate the slot estimate.
    short = [g for g in gaps if g <= med]
    return statistics.median(short or gaps)


def analyse(frames, loss=None, hop_order=None):
    """Summarize one transition; times are device microseconds in one epoch."""
    loss = loss or {}
    ordered = sorted((f for f in frames if "t_us" in f), key=lambda f: f["t_us"])
    classes = {c: [f for f in ordered if f.get("class") == c] for c in
               ("bind_a0", "bind_ack_empty", "bind_a1", "confirmation_50", "confirmation_51",
                "control_candidate", "operational_reply_short")}
    a0, a1, ack, control = (classes[k] for k in ("bind_a0", "bind_a1", "bind_ack_empty", "control_candidate"))
    first_ack = ack[0] if ack else None
    first_a1 = a1[0] if a1 else None
    preceding_a0 = max((f for f in a0 if first_ack and f["t_us"] < first_ack["t_us"]),
                       key=lambda f: f["t_us"], default=None)
    ack_delay = first_ack["t_us"] - preceding_a0["t_us"] if preceding_a0 else None
    post_ack_a0 = [f for f in a0 if first_ack and first_ack["t_us"] < f["t_us"] <
                   (first_a1["t_us"] if first_a1 else float("inf"))]
    responses = classes["confirmation_50"] + classes["confirmation_51"]
    replies = []
    a1_period = _median_step(a1)
    for f in sorted(responses, key=lambda x: x["t_us"]):
        preceding_a1 = max((x for x in a1 if x["t_us"] < f["t_us"]), key=lambda x: x["t_us"], default=None)
        gap = f["t_us"] - preceding_a1["t_us"] if preceding_a1 else None
        missing_slot = bool(gap and a1_period and ack_delay and abs(gap - a1_period - ack_delay) < 1000)
        replies.append({"class": f["class"], "observed_t_us": f["t_us"],
                        "delay_from_last_observed_a1_us": gap,
                        "candidate_unobserved_a1_slot": missing_slot,
                        "candidate_delay_us": gap - a1_period if missing_slot else None,
                        "direction": "inferred"})
    first = control[0] if control else None
    previous = a1[-1] if a1 else None
    op_gaps = [b["t_us"] - a["t_us"] for a, b in zip(control, control[1:])
               if a.get("ch") == b.get("ch") and 0 < b["t_us"] - a["t_us"] < 100_000]
    short_gaps = [g for g in op_gaps if 1_000 <= g <= 10_000]
    long_gaps = [g for g in op_gaps if 15_000 <= g <= 45_000]
    cycle = (statistics.median(short_gaps) + statistics.median(long_gaps)) if short_gaps and long_gaps else None
    a0_period = _median_step(a0)
    op_slot = cycle / (2 * len(hop_order)) if cycle and hop_order else None
    # This is a descriptive comparison of separately measured schedules. The module clock may have drifted between
    # them; a small delta does not prove the transmitter used the same scheduling path in both phases.
    four_slots = 4 * op_slot if op_slot else None
    unresolved = any((loss.get(k) or 0) > 0 for k in ("usbdrop", "drop", "ovf", "host_drops",
                                                       "malformed_records", "timestamp_discontinuities")) or \
                 not loss.get("complete", False)
    span_slots = round((a1[-1]["t_us"] - a1[0]["t_us"]) / a1_period) + 1 if len(a1) > 1 and a1_period else len(a1)
    inferred_slots = sum(1 for r in replies if r["candidate_unobserved_a1_slot"])
    unobserved_slots = max(0, span_slots - len(a1))
    return {
        "evidence": "observed frames; inferred timing hypotheses labelled separately",
        "a0_observed": len(a0), "a0_cadence_us": a0_period,
        "empty_ack_observed": len(ack),
        "first_ack_delay_from_a0_us": ack_delay,
        "post_first_ack_a0_observed": len(post_ack_a0),
        "a1_observed": len(a1), "a1_count": {"lower_bound": len(a1),
                                              "exact": len(a1) if not unresolved else None},
        "confirmation_slots": {"observed_frames": len(a1), "nominal_slots_within_observed_span": span_slots,
                               "response_aligned_missing_slot_candidates": min(inferred_slots, unobserved_slots),
                               "other_unknown_slots_within_span": max(0, unobserved_slots - inferred_slots),
                               "slots_outside_observed_span": "unknown"},
        "a1_cadence_us": a1_period, "confirmation_responses": replies,
        "first_control": None if first is None else {
            "observed_t_us": first["t_us"], "ch": first.get("ch"),
            "hop_position": hop_order.index(first.get("ch")) if hop_order and first.get("ch") in hop_order else None,
            "from_last_observed_a1_us": first["t_us"] - previous["t_us"] if previous else None,
            "start_delay_is_upper_bound": bool(unresolved or not previous),
        },
        "operational_replies_observed": len(classes["operational_reply_short"]),
        "operational_timing": {"same_channel_short_gap_us": statistics.median(short_gaps) if short_gaps else None,
                               "same_channel_long_gap_us": statistics.median(long_gaps) if long_gaps else None,
                               "cycle_candidate_us": cycle,
                               "slot_candidate_us": op_slot,
                               "basis": "paired gaps over a complete same-channel revisit, separate from bind cadence"},
        "bind_vs_operational": {"a0_cadence_us": a0_period, "four_operational_slots_us": four_slots,
                                "difference_us": a0_period - four_slots if a0_period and four_slots else None,
                                "interpretation": "descriptive only; separate capture intervals and scheduling paths"},
        "integrity": loss,
    }


def report_store(path, operational_address=None, hop_order=None, post_a1_limit=3000):
    """Analyze a completed raw store; bound decoding to the bind phase and early link.

    This preserves the full store. A first control found after retuning is an
    observed upper bound on when control began, never a proved first TX slot.
    """
    from frames import decode_line  # noqa: PLC0415
    from clock import ClockMap, unwrap  # noqa: PLC0415
    selected = []
    after_a1 = 0
    counters = []
    with open(path, encoding="utf-8") as stream:
        for line in stream:
            rec = json.loads(line)
            if rec.get("kind") == "line" and rec.get("lk") == "reply_ok":
                values = {k: int(v) for k, v in re.findall(r"\b(usbdrop|drop|ovf)=(\d+)", rec.get("text", ""))}
                if values:
                    counters.append((rec["host_t"], rec["epoch"], values))
            if rec.get("kind") != "line" or rec.get("lk") != "raw":
                continue
            raw = rec.get("text", "")
            words = raw.split()
            if len(words) < 3:
                continue
            if after_a1 == 0 and words[2] != "28":
                continue
            if after_a1 > post_a1_limit:
                continue
            if after_a1 and operational_address is None and words[2] != "28":
                after_a1 += 1
                continue
            f = decode_line(raw, operational_address)
            if f["class"] not in ("unknown", "invalid_crc_or_framing", "ambiguous", "other_identity"):
                f["host_t"] = rec["host_t"]
                f["epoch"] = rec["epoch"]
                selected.append(f)
            if f["class"] == "bind_a1" and not after_a1:
                after_a1 = 1
            elif after_a1:
                after_a1 += 1
    for ep in {f["epoch"] for f in selected}:
        same = [f for f in selected if f["epoch"] == ep]
        for f, t in zip(same, unwrap([(f["t_us"], f["host_t"]) for f in same])):
            f["t_us"] = t
    epochs = {f["epoch"] for f in selected}
    if len(epochs) > 1:
        first_epoch = selected[0]["epoch"]
        selected = [f for f in selected if f["epoch"] == first_epoch]
    loss = {"complete": False, "source": "raw_store; module loss bracket not established here",
            "epoch_changed": len(epochs) > 1, "host_drops": None}
    bind = [f for f in selected if f["class"].startswith("bind_") or f["class"].startswith("confirmation_")]
    if bind and len(epochs) == 1:
        start, end = min(f["host_t"] for f in bind), max(f["host_t"] for f in bind)
        before = [c for c in counters if c[1] in epochs and c[0] <= start]
        after = [c for c in counters if c[1] in epochs and c[0] >= end]
        if before and after:
            loss.update({k: after[0][2][k] - before[-1][2][k] for k in ("usbdrop", "drop", "ovf")
                         if k in before[-1][2] and k in after[0][2]})
            loss["counter_bracket_s"] = round(after[0][0] - before[-1][0], 3)
            loss["source"] = "module counter reports bracketing the observed bind interval"
    result = analyse(selected, loss, hop_order)
    clock = ClockMap([(f["t_us"], f["host_t"]) for f in selected]) if selected else None
    result["clock_calibration"] = clock.summary() if clock else None
    result["clock_note"] = "host-relative fit with uncertainty; no external RF clock calibration"
    result["source"] = os.path.basename(path)
    result["scope"] = "bind channel and first %d post-A1 raw records" % post_a1_limit
    return result
