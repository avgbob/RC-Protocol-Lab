"""Generic, evidence-driven repetition planner for receive-only guided captures.

This module decides what to capture next. It never sends instrument commands.
A run is valid only when the capture's coverage and loss checks are supplied by
GuidedStep/Timeline and the requested observable has been decoded.
"""
from __future__ import annotations

import copy


def validate(definition, check_command):
    if definition.get("format") != "hdng-experiment-definition/1":
        raise ValueError("unsupported experiment definition")
    if not definition.get("safety", {}).get("receive_only") or definition["safety"].get("transmit_commands"):
        raise ValueError("experiment is not receive-only")
    for cmd in definition["instrument_commands_used"]:
        check_command(cmd)
    orders = definition["factors"]["power_on_order"]
    if len(orders) != len(set(orders)) or not orders:
        raise ValueError("invalid order factor")
    ids = set()
    for step in definition["steps"]:
        if step["id"] in ids:
            raise ValueError("duplicate step")
        ids.add(step["id"])
        rep = step["repetitions"]
        if not (len(orders) * rep["min_per_power_on_order"] <= rep["initial_total"] <= rep["max_total"]):
            raise ValueError("invalid repetition bounds")
        if not step["instruments"] or any(not 0 <= x["ch"] <= 125 for x in step["instruments"]):
            raise ValueError("invalid channel")
    return definition


def _step(definition, step_id):
    by_id = {s["id"]: s for s in definition["steps"]}
    s = copy.deepcopy(by_id[step_id])
    if "copy_of" in s:
        base = copy.deepcopy(by_id[s["copy_of"]])
        base.update(s)
        s = base
    return s


def next_run(definition, step_id, runs, *, opt_in=False):
    """Return assignment or stop/blocked decision. Repetitions are TOTAL, not per order.

    A run has order, valid (coverage/loss/observable), signature, and optionally
    new_evidence. Two matching valid signatures per order are needed for B21;
    one per order suffices for other steps only when explicit repeatability is
    reported via a second valid observation. Optional steps require opt_in.
    """
    s = _step(definition, step_id)
    rep = s["repetitions"]
    orders = definition["factors"]["power_on_order"]
    relevant = [r for r in runs if r.get("step") == step_id]
    if len(relevant) >= rep["max_total"]:
        return {"state": "max_reached", "reason": "cap reached; unresolved evidence remains"}
    if s.get("optional") and not opt_in:
        return {"state": "optional", "reason": "operator must opt in"}
    counts = {o: [r for r in relevant if r.get("order") == o and r.get("valid") is True] for o in orders}
    minimum = rep["min_per_power_on_order"]
    for o in orders:
        if len(counts[o]) < minimum:
            return {"state": "capture", "order": o, "step": step_id, "channel": s["instruments"][0]["ch"],
                    "reason": "minimum valid coverage"}
    if len(relevant) < rep["initial_total"]:
        o = min(orders, key=lambda x: len(counts[x]))
        return {"state": "capture", "order": o, "step": step_id, "channel": s["instruments"][0]["ch"],
                "reason": "initial total not reached"}
    # A's initial plan is one valid run per order. Repeat only if its measured
    # confirmation summary conflicts or coverage is inadequate. B21 requires two
    # valid observations per order before claiming repeatability.
    need = 2 if step_id == "B21" else 1
    stable = all(len(counts[o]) >= need and len({str(r.get("signature")) for r in counts[o]}) == 1 and
                 all(not r.get("new_evidence") for r in counts[o][1:]) for o in orders)
    if step_id == "A" and stable:
        stable = len({str(counts[o][0].get("signature")) for o in orders}) == 1
    if stable:
        return {"state": "sufficient", "reason": "repeatable valid captures in both orders"}
    o = min(orders, key=lambda x: len(counts[x]))
    return {"state": "capture", "order": o, "step": step_id, "channel": s["instruments"][0]["ch"],
            "reason": "coverage or repeatability not yet established"}


def recommend_next(definition, current_step, runs):
    """Advance only after adequate evidence. Optional channels need operator opt-in."""
    decision = next_run(definition, current_step, runs, opt_in=True)
    if decision['state'] == 'sufficient' and current_step == 'A':
        return {'state': 'capture', 'step': 'B21', 'reason': 'A confirmation evidence is repeatable; observe the first operational channel next'}
    if decision['state'] == 'sufficient' and current_step == 'B21':
        return {'state': 'optional', 'step': 'B52', 'reason': 'B21 is repeatable; another channel may test traversal, with a new operator choice'}
    return decision
