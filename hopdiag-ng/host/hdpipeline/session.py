"""Acquisition-to-discovery session: 15 stages, each a separate function with a labelled result.

Labels on every finding (Grok engine CertaintyLabel + HOPDIAG-NG provenance):
  MEASURED   - read from instrument records (which capture, which lines)
  DERIVED    - computed from measured values under a stated assumption
  INFERRED   - a hypothesis that survived, not yet independently confirmed
  SUPPLIED   - prior knowledge given by the operator (configuration), never counted as discovered
  UNRESOLVED - not determined; the required capture or experiment is named
Stage status: done | partial | needs_capture | needs_approval | not_applicable.
Nothing here transmits; active experiments are only proposed, and are refused without approval."""
from __future__ import annotations

import hashlib
import itertools
import json
import os

from hopdiag_discovery import clustering, fsm, identity, rf_fingerprint, sequence, timing
from hopdiag_discovery.models import ExperimentCost, ExperimentOutcome, ExperimentSpec, Hypothesis
from hopdiag_discovery.planner import MinimaxSeparationPlanner, is_experiment_safe_and_supported

import capture_analysis as ca
from . import controls
from .ingest import records_to_packets


def F(label, text, **evidence):
    return {"label": label, "text": text, **({"evidence": evidence} if evidence else {})}


# ---------------------------------------------------------------- inputs
def load_capture(fixture_dir):
    meta = json.load(open(os.path.join(fixture_dir, "META.json")))
    path = os.path.join(fixture_dir, "capture_sanitized.txt")
    text = open(path, newline="").read() if os.path.exists(path) else None
    labels_path = os.path.join(fixture_dir, "LABELS.json")
    labels = json.load(open(labels_path)) if os.path.exists(labels_path) else {}
    return {"dir": os.path.basename(fixture_dir), "meta": meta, "text": text, "labels": labels,
            "sha256": hashlib.sha256(text.encode()).hexdigest() if text else None}


# ---------------------------------------------------------------- stages
def s1_instruments(instruments):
    caps, defic = [], []
    for inst in instruments:
        for c in inst["caps"]["capabilities"]:
            caps.append({"instrument": inst["id"], "capability": c["id"], "evidence": c.get("evidence"),
                         "available": c.get("available", True)})
            if c.get("available") is False:
                defic.append("%s: no %s" % (inst["id"], c["id"]))
            if c.get("evidence") == "unverified":
                defic.append("%s: %s unverified (%s)" % (inst["id"], c["id"], c.get("limit", "")))
    return {"status": "done", "source": [i["source"] for i in instruments], "capabilities": caps,
            "deficiencies": defic}


def s2_survey(captures):
    surveys = [c for c in captures if c["text"] and "@rssi " in c["text"]]
    if not surveys:
        return {"status": "needs_capture", "findings": [F("UNRESOLVED", "no RSSI survey recorded: channel occupancy "
                "and the other hop channels are unknown", experiment="survey_rssiscan")]}
    return {"status": "done", "findings": [F("MEASURED", "survey present", capture=s["dir"]) for s in surveys]}


def s3_bind(bind):
    m = bind["meta"]
    pk = m["prior_knowledge"]
    if bind["text"] is None:
        oa = m["operator_analysis"]
        return {"status": "partial", "evidence_class": "operator-reported summary; raw capture pending",
                "findings": [
                    F("SUPPLIED", "bind address %s on channel %s (configured before the capture)" % (pk["address"], pk["channel"])),
                    F("MEASURED", "repeated bind payload %s, %d of %d CRC-valid, median interval %d us" % (
                        oa["valid_payload"], oa["crc_valid"], oa["packets"], oa["median_interval_us"]),
                      source="operator summary (raw file not yet in the workspace)"),
                    F("MEASURED", "%d CRC-invalid packets with apparent identity changes excluded from inference" %
                      oa["invalid_with_apparent_identity_change"], source="operator summary")],
                "bind_payload": bytes.fromhex(oa["valid_payload"])}
    r = ca.analyse(bind["text"])
    payload = bytes.fromhex(r["clusters"][0]["payload"]) if r["clusters"] else None
    return {"status": "done", "analysis": r, "bind_payload": payload,
            "findings": [F("MEASURED", "bind payload %s x%d" % (r["clusters"][0]["payload"], r["clusters"][0]["count"]),
                           capture=bind["dir"])]}


def s4_startup_retention(captures):
    return {"status": "needs_capture", "findings": [F("UNRESOLVED",
            "startup and retained-binding behaviour of the stock system: needs labelled captures of TX on / RX off, "
            "RX on, aircraft power cycle and TX power cycle (guided binding capture steps 1-9)", experiment="guided_bind_sequence")]}


def s5_framing_identity(flight, bind_payload):
    pk = flight["meta"]["prior_knowledge"]
    addr = pk["address"].split()[0].lower()
    out = [F("SUPPLIED", "framing %s" % pk["framing"]),
           F("MEASURED", "CRC-valid reception with the supplied flight address %s: the address is verified, not discovered" % addr,
             capture=flight["dir"])]
    model = None
    if bind_payload:
        obs = identity.IdentityObservation("unit-1", b"", bind_payload, bytes.fromhex(addr))
        model = identity.extract_identity_and_address_rule([obs])
        if model:
            out.append(F("INFERRED", "single-unit relation: flight address bytes = bind payload slice %s (rule '%s'); "
                         "circular here, because the operator derived the supplied address from that same rule"
                         % (model.bind_payload_slice, model.flight_address_rule), units=model.total_units))
    out.append(F("UNRESOLVED", "independent address discovery: blind raw capture (preamble sync) on a flight channel "
                 "recovers the address from the bits; tested in simulation only", experiment="blind_raw_capture"))
    return {"status": "partial", "findings": out,
            "identity_model": model.__dict__ if model else None}


def s6_transition(captures):
    return {"status": "needs_capture", "findings": [F("UNRESOLVED",
            "bind-to-flight transition: the bind and flight captures were separate sessions. Needs one session spanning "
            "bind -> flight: a blind raw capture on the bind channel (sees the bind exchange and the end of it, any address) "
            "and a second receiver on a flight channel", experiment="blind_raw_capture")]}


def s7_frequency_timing(flight_analysis, grok_timing):
    sl = flight_analysis["slots"]
    op = sl["observation_pattern"]
    resp = flight_analysis["responses"]
    out = [F("MEASURED", "channels observed: %s (only the configured one)" % flight_analysis["channels"]),
           F("MEASURED", "slot period %.2f us (receiver clock), residual SD %.2f us" % (sl["slot_period_us"], sl["residual_sd_us"])),
           F("MEASURED", "this receiver sees %d of every %d slots (interval multiples %s)" % (
               op["observed_per_cycle"], op["slots_per_cycle"], sl["k_histogram"])),
           F("DERIVED", "%d channels per tour, if every channel gets the same dwell of %d packets" % (
               op["slots_per_cycle"] // op["observed_per_cycle"], op["observed_per_cycle"])),
           F("MEASURED", "replies %.1f %% of control packets, %d us after them (SD %.2f)" % (
               100 * resp["response_rate"], resp["latency_us"]["median"], resp["latency_us"]["sd"])),
           F("UNRESOLVED", "membership of the other channels and the traversal order", experiment="survey_rssiscan"),
           F("MEASURED", "discovery engine timing on this capture: period %s us, %s channel(s): single-channel coverage "
             "makes its per-channel dwell and tour estimates inapplicable (engine assumes full coverage)" % (
                 grok_timing.packet_period_us if grok_timing else None, grok_timing.unique_channels if grok_timing else None))]
    return {"status": "partial", "findings": out}


def s8_guided_controls(flight, payloads):
    req = flight["labels"].get("requested", [])
    cl = controls.classify_bytes(payloads)
    cond = controls.conditional_ranges(payloads, cl)
    mapping = controls.map_requests(req, cl)
    fb = controls.operator_feedback(req, cl, cond, mapping)
    return {"status": "partial", "requested": req, "requested_basis": flight["labels"].get("basis", ""),
            "classes": cl, "conditional": cond, "mapping": mapping, "feedback": fb,
            "unrequested_movement": controls.unrequested_movement(cl, mapping)}


def s9_quality(captures):
    q = []
    for c in captures:
        if c["text"] is None:
            q.append({"capture": c["dir"], "complete": None, "note": c["meta"].get("status")})
            continue
        r = ca.analyse(c["text"])
        q.append({"capture": c["dir"], "complete": r["completion"]["complete"], "criteria": r["completion"]["criteria"],
                  "malformed": r["counts"].get("malformed", 0), "crc_invalid": r["counts"]["crc_invalid"]})
    return {"status": "done", "captures": q}


# ---------------------------------------------------------------- hypotheses and the next experiment
def s10_11_hypotheses_and_selection(guided, framing, frequency, capabilities):
    """Open questions from the stages above -> joint hypotheses (product of yes/no answers) -> the engine's
    prior-free MinimaxSeparationPlanner picks the experiment with the best guaranteed separation per cost."""
    qs = []
    for r in guided["conditional"]:
        if r["verdict"] in ("not_swept_in_every_state", "insufficient_data"):
            qs.append(("byte%d_range_depends_on_byte%d" % (r["continuous_byte"], r["discrete_byte"]),
                       "guided_sweep_byte%d_all_states" % r["continuous_byte"]))
    qs.append(("flight_address_contains_bind_identity", "blind_raw_capture"))
    qs.append(("other_hop_channels_identified", "survey_rssiscan"))
    names = [q for q, _ in qs]
    hyps = []
    for bits in itertools.product((False, True), repeat=len(qs)):
        ans = dict(zip(names, bits))
        hid = "H_" + "".join("1" if b else "0" for b in bits)

        def pred(exp, ans=ans):
            q = exp.parameters.get("resolves")
            return (str(ans[q]),) if q in ans else ("no_information",)
        hyps.append(Hypothesis(hid, "joint", json.dumps(ans), ans, pred, complexity=1))
    costs = {"survey_rssiscan": ExperimentCost(30, 1, 0, 1, 0.5), "blind_raw_capture": ExperimentCost(60, 1, 0, 1, 1.0)}
    cands = []
    for q, e in qs:
        cost = costs.get(e, ExperimentCost(90, 4, 0, 1, 1.0))
        caps = {"survey_rssiscan": ("survey.rssiscan",), "blind_raw_capture": ("rx.raw",)}.get(e, ("rx.xn297",))
        cands.append(ExperimentSpec(e, "passive_capture", "passive: resolves %s" % q, {"resolves": q}, cost, caps,
                                    ("bench_only", "motors_disconnected")))
    # an active candidate: always proposed, never run without approval (and filtered when no TX capability)
    cands.append(ExperimentSpec("active_identity_probe", "identity_row_probe", "active: transmit a chosen identity",
                                {"resolves": "flight_address_contains_bind_identity"}, ExperimentCost(45, 2, 1, 1, 1.0),
                                ("controlled_tx_emulation",), ("bench_only", "motors_disconnected")))
    planner = MinimaxSeparationPlanner(hyps, cands, capabilities, require_confirmation=True)
    step = planner.propose_next()
    filtered = [n for n in planner.eligible_candidates()[1]]
    ex = step.explanation
    return {"status": "done", "questions": names, "hypotheses": len(hyps),
            "selected": step.selected_experiment.exp_id if step.selected_experiment else None,
            "planner": planner.name, "rationale": ex.rationale if ex else None,
            "runner_up": ex.runner_up_summary if ex else [], "filtered": filtered,
            "planner_status": step.status.value, "_planner": planner, "_candidates": cands}


OPERATOR_STEPS = {
    "survey_rssiscan": ["Motors disconnected. Stock transmitter bound and on, aircraft on.",
                        "Dongle: preset nrf1m, then rssiscan 0 83 200 70 (passive, no transmission).",
                        "Keep sticks still during the survey."],
    "blind_raw_capture": ["Motors disconnected. Stock transmitter and aircraft on (bound).",
                          "Dongle: preset nrf1m, sync 0c710f55, ch <channel>, rxraw 48 (passive).",
                          "Capture 60 s, then stop."],
}


def s12_instructions(selected):
    steps = OPERATOR_STEPS.get(selected, ["Follow the guided-capture screen for %s." % selected])
    return {"status": "done", "experiment": selected, "steps": steps,
            "markers": ["M %s step %d: %s" % (selected, i + 1, s) for i, s in enumerate(steps)],
            "note": "markers are written by the capture tool (mpm_bench_capture.py '!' lines or the adapter's mark())"}


def s13_active(capabilities, approvals, cand):
    ok, reason = is_experiment_safe_and_supported(cand, capabilities)
    approved = cand.exp_id in approvals
    return {"status": "needs_approval" if ok and not approved else "not_applicable" if not ok else "done",
            "candidate": cand.exp_id, "supported": ok, "reason": reason, "approved": approved,
            "rule": "active RF needs operator approval, motors disconnected, firmware throttle gate (cap 51)"}


def s14_profile(framing, bind, flight_analysis, guided):
    pk_b = bind["meta"]["prior_knowledge"]
    pk_f = guided_pk = None
    cl = {c["byte"]: c for c in guided["classes"]}
    fields = []
    for b, c in sorted(cl.items()):
        role = {"constant": "constant", "counter_like": "sequence/position field (not recoverable from one channel)",
                "discrete": "discrete field (%d states)" % len(c.get("states", [])),
                "continuous": "continuous control", "continuous_at_rest": "continuous control, not moved"}[c["kind"]]
        req = [k for k, v in guided["mapping"].items() if v == b]
        fields.append({"byte": b, "role": role, "values": "0x%02X..0x%02X" % (c["min"], c["max"]),
                       "request_mapped": req, "label": "MEASURED" if c["kind"] in ("constant", "discrete") else
                       "INFERRED" if req else "MEASURED"})
    sl = flight_analysis["slots"]
    return {"format": "hdng-candidate-profile/1", "status": "CANDIDATE - not executable, not validated",
            "framing": F("SUPPLIED", "XN297 enhanced, 1 Mbit/s, scrambled, CRC (verified by CRC-valid reception)"),
            "bind": F("SUPPLIED", "address %s, channel %s" % (pk_b["address"], pk_b["channel"])),
            "flight_address": F("SUPPLIED", "verified by reception; derivation not independently discovered"),
            "slot_period_us": F("MEASURED", "%.2f" % sl["slot_period_us"]),
            "dwell": F("MEASURED", "%d consecutive packets per channel visit" % sl["observation_pattern"]["observed_per_cycle"]),
            "channels_per_tour": F("DERIVED", str(sl["observation_pattern"]["slots_per_cycle"] // sl["observation_pattern"]["observed_per_cycle"])),
            "hop_channels": F("UNRESOLVED", "27 observed; others unknown"),
            "replies": F("MEASURED", "%s at %d us" % (flight_analysis["responses"]["response_payloads"],
                                                    flight_analysis["responses"]["latency_us"]["median"])),
            "control_packet_fields": fields,
            "blocking_for_executable_profile": ["hop channel set and traversal order", "position/counter field rule",
                                                "identity -> address rule from >= 2 units or blind capture",
                                                "bind exchange timing with the aircraft present"]}


def s15_confirmation(stages):
    unresolved = []
    for name, st in stages.items():
        for f in st.get("findings", []):
            if f["label"] == "UNRESOLVED":
                unresolved.append({"stage": name, "question": f["text"], "experiment": f.get("evidence", {}).get("experiment")})
    return {"status": "done", "unresolved": unresolved,
            "confirmation_rule": "a surviving hypothesis becomes VALIDATED only after a held-out confirming run "
                                 "(engine CONFIRMED) and, for controls, a motors-disconnected receiver-side check",
            "hardware_discovery_claimed": False}


def run(fixture_dirs, instruments, capabilities, approvals=frozenset()):
    caps_in = [load_capture(d) for d in fixture_dirs]
    bind = next(c for c in caps_in if "bind" in c["dir"])
    flight = next(c for c in caps_in if "flight" in c["dir"])
    st = {}
    st["01_instruments"] = s1_instruments(instruments)
    st["02_survey"] = s2_survey(caps_in)
    st["03_bind"] = s3_bind(bind)
    st["04_startup_retention"] = s4_startup_retention(caps_in)
    st["05_framing_identity"] = s5_framing_identity(flight, st["03_bind"].get("bind_payload"))
    st["06_transition"] = s6_transition(caps_in)
    fa = ca.analyse(flight["text"])
    pk_f = flight["meta"]["prior_knowledge"]
    pk, _ = records_to_packets(flight["text"], pk_f["address"].split()[0], "supplied", bitrate_kbps=1000, enhanced=True)
    good = [p for p in pk if p.crc_ok]
    st["07_frequency_timing"] = s7_frequency_timing(fa, timing.analyze_packet_timing(good))
    st["07_frequency_timing"]["engine_rf_fingerprint"] = rf_fingerprint.fingerprint_rf(good).__dict__
    st["07_frequency_timing"]["engine_clusters"] = [
        {"id": c.cluster_id, "direction": c.direction, "length": c.payload_length, "count": c.packet_count,
         "role": c.inferred_role} for c in clustering.cluster_packets(good)]
    tel = fsm.interpret_telemetry(good)
    st["07_frequency_timing"]["engine_telemetry"] = tel.__dict__
    prim = [p.payload for p in good if p.direction == "TX" and len(p.payload) == fa["classes"]["primary_length"]]
    seqc = sequence.recover_sequence_counters(prim)
    # integration finding: the engine also reports degenerate "counters" whose step is a multiple of the modulus
    # (no change at all); HOPDIAG-NG drops those here and reports them, the vendored engine is not modified
    keep = [s for s in seqc if s.kind != "linear_mod" or s.step % max(1, s.modulus) != 0]
    st["07_frequency_timing"]["engine_sequence_counters"] = [s.__dict__ for s in keep]
    st["07_frequency_timing"]["engine_degenerate_counters_dropped"] = [s.description for s in seqc if s not in keep]
    st["08_guided_controls"] = s8_guided_controls(flight, prim)
    st["09_quality"] = s9_quality(caps_in)
    sel = s10_11_hypotheses_and_selection(st["08_guided_controls"], st["05_framing_identity"], st["07_frequency_timing"], capabilities)
    planner, cands = sel.pop("_planner"), sel.pop("_candidates")
    st["10_11_hypotheses_selection"] = sel
    st["12_instructions"] = s12_instructions(sel["selected"])
    st["13_active"] = s13_active(capabilities, approvals, next(c for c in cands if c.exp_id == "active_identity_probe"))
    st["14_profile"] = s14_profile(st["05_framing_identity"], bind, fa, st["08_guided_controls"])
    st["15_confirmation"] = s15_confirmation(st)
    inputs = [{"capture": c["dir"], "sha256": c["sha256"], "status": c["meta"].get("status", "present")} for c in caps_in]
    return {"format": "hdng-session/1", "inputs": inputs, "stages": st}, planner, cands
