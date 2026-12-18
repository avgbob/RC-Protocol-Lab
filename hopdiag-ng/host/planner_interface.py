#!/usr/bin/env python3
"""HOPDIAG-NG side of the planner interface (schema/experiment-interface-1.schema.json). No inference here: this
module validates proposals from an external engine, assigns instruments deterministically, refuses what safety,
capability or approval rules forbid, and packages run results. The mathematics stays in the external engine."""
from __future__ import annotations

import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
EVIDENCE_RANK = {"hardware-verified": 0, "upstream-measured": 1, "source-only": 2, "simulated": 3, "unverified": 4}
OBSERVATIONS = {   # observation -> capabilities it needs (any one of the alternatives)
    "packets_on_channel": [["rx.xn297"], ["rx.raw"]],
    "address_from_bits": [["rx.raw.xn297_blind"]],
    "response_latency": [["rx.xn297"]],
    "slot_period": [["rx.xn297"], ["timing.tx_records"]],
    "rssi_occupancy": [["survey.rssiscan"], ["survey.rssitrace"]],
    "tx_slot_records": [["timing.tx_records"]],
    "active_profile_tx": [["tx.profile"]],
}


def validate(doc: dict) -> list[str]:
    try:
        import jsonschema
    except ImportError:
        return ["jsonschema not installed"]
    schema = json.load(open(os.path.join(HERE, "..", "schema", "experiment-interface-1.schema.json")))
    v = jsonschema.Draft202012Validator(schema)
    return [e.message for e in v.iter_errors(doc)]


def _ev(s: str) -> int:
    s = s.lower()
    if s.startswith(("hardware-verified", "ours-hardware")):
        return 0
    for k, v in EVIDENCE_RANK.items():
        if s.startswith(k):
            return v
    return 4


def _caps(inst):
    return {c["id"]: c for c in inst["capabilities"]}


def plan(proposal: dict, inventory: dict, approvals: set[str]) -> list[dict]:
    """One execution_plan per candidate. Deterministic: instruments ranked by evidence, independence of clock, id."""
    out = []
    insts = [i for i in inventory["instruments"] if i.get("available", True)]
    for c in proposal["candidates"]:
        refusals, assign, limits = [], [], []
        k = c.get("constraints", {})
        if c.get("active"):
            if not k.get("motors_disconnected_required", False):
                refusals.append("active candidate without motors_disconnected_required")
            if k.get("throttle_cap", 0) > 51:
                refusals.append("throttle cap above 51")
            if c["id"] not in approvals:
                refusals.append("active candidate not approved by the operator")
        for ob in c["observations"]:
            alts = OBSERVATIONS.get(ob["id"])
            if not alts:
                refusals.append("unknown observation %s" % ob["id"]); continue
            best = None
            for inst in insts:
                cp = _caps(inst)
                for alt in alts:
                    if all(a in cp for a in alt):
                        ev = max(_ev(cp[a]["evidence"]) for a in alt)
                        key = (ev, 0 if inst["clock"].get("independent_of_dut") else 1, inst["id"])
                        if c.get("active") is False and inst["tx_policy"] == "always":
                            continue
                        if best is None or key < best[0]:
                            best = (key, inst, alt)
            if best is None:
                refusals.append("no available instrument can observe %s" % ob["id"])
                continue
            (ev, indep, _), inst, alt = best
            assign.append({"observation": ob["id"], "instrument": inst["id"],
                           "selection_reason": "capabilities %s, evidence rank %d, %s clock" % (alt, ev, "independent" if indep == 0 else "DUT")})
            lim = _caps(inst)[alt[0]].get("limits", {})
            if lim.get("channels_simultaneous") == 1:
                limits.append("%s: one channel at a time; unobserved channels are not evidence of inactivity" % inst["id"])
        out.append({"type": "execution_plan", "proposal_id": proposal["proposal_id"], "candidate_id": c["id"],
                    "accepted": not refusals, "refusals": refusals, "assignments": assign, "coverage_limits": limits,
                    "operator_actions": c.get("operator_actions", [])})
    return out
