"""Evidence-ranked bind to operational transition measurements.

Inputs are classified observed frames; packet gaps may suggest slots but never
turn into observed transmissions. A1 totals remain lower bounds if any loss
or capture boundary uncertainty affects the confirmation interval.
"""
from __future__ import annotations

import statistics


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
    unresolved = any((loss.get(k) or 0) > 0 for k in ("usbdrop", "drop", "ovf", "host_drops",
                                                       "malformed_records", "timestamp_discontinuities")) or \
                 not loss.get("complete", False)
    return {
        "evidence": "observed frames; inferred timing hypotheses labelled separately",
        "a0_observed": len(a0), "a0_cadence_us": _median_step(a0),
        "empty_ack_observed": len(ack),
        "first_ack_delay_from_a0_us": ack_delay,
        "post_first_ack_a0_observed": len(post_ack_a0),
        "a1_observed": len(a1), "a1_count": {"lower_bound": len(a1),
                                              "exact": len(a1) if not unresolved else None},
        "a1_cadence_us": a1_period, "confirmation_responses": replies,
        "first_control": None if first is None else {
            "observed_t_us": first["t_us"], "ch": first.get("ch"),
            "hop_position": hop_order.index(first.get("ch")) if hop_order and first.get("ch") in hop_order else None,
            "from_last_observed_a1_us": first["t_us"] - previous["t_us"] if previous else None,
            "start_delay_is_upper_bound": bool(unresolved or not previous),
        },
        "operational_replies_observed": len(classes["operational_reply_short"]),
        "integrity": loss,
    }
