"""Stable offline TX service interface for the collection UI (no GUI imports).

Caller supplies an existing Session and explicit frozen analysis number. The
server supplies its trusted locally built recording harness path. No live mode.
"""
import bridge
import protocol_spec

FORMAT = "hdng-tx-service/1"


def assess(session, analysis, selected_profile, previous=None):
    if previous is None:
        return protocol_spec.assess(session, analysis, selected_profile)
    bridge.require(previous.get("selected_profile") == selected_profile, "previous report profile mismatch")
    return protocol_spec.reassess(previous, session, analysis)


def prepare_review(session, analysis):
    handoff = bridge.handoff(session, analysis)
    return {"format": FORMAT, "handoff": handoff, "handoff_sha256": bridge.digest(handoff),
            "profile": bridge.TEMPLATE, "scope": bridge.SCOPE, "hardware_tx_enabled": False, "armed": False}


def approve_review(session, analysis, handoff, expected_hash, reviewer, selected_profile, scope):
    return bridge.review(session, analysis, handoff, expected_hash, reviewer, selected_profile, scope)


def simulate_reviewed(session, analysis, handoff, review, trusted_unit_host, slots=8):
    tx_session, events = bridge.simulate(session, analysis, handoff, review, trusted_unit_host, slots)
    return {"format": FORMAT, "collection": tx_session.coll.id, "session": tx_session.id,
            "provenance": "SIMULATED", "frames": len(events), "hardware_tx_enabled": False, "armed": False}
