"""Evidence-qualified offline protocol compilation assessment.

Source profiles are explicit regression candidates, never selected by a label or
fingerprint. An incomplete discovery produces structured passive capture requests.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import bridge
import sys
sys.path.insert(0, str(bridge.HOST / "hypotheses"))
import hyp
sys.path.insert(0, str(bridge.HOST / "hdcoll"))
from runner import _same as same_request

PROFILE_FILES = {name: bridge.ROOT / "profiles" / (name + ".json") for name in
                 ("f35_v13", "sgf22_f22", "sgf22_j20")}
PROFILES = (bridge.TEMPLATE, *PROFILE_FILES)


def evidence_index(session, result):
    """Resolve engine acquisition IDs to immutable parent/new captures, in recorded order.

    Runner.Stored consumes the next matching parent request; Recording stores
    unmatched acquisitions in the child. IDs in the two stores can collide.
    Refuse a nonmatching sequence instead of guessing which capture was used.
    """
    parent_id = result.get("session", {}).get("followup_of")
    if not parent_id:
        index = {e["id"]: e for e in session.index()}
        return {aid: (session, aid, index) for aid in index}
    parent = session.coll.session(parent_id)
    bridge.require(not (parent.meta().get("config", {}).get("followup_of") or
        parent.meta().get("settings", {}).get("followup_of")), "chained follow-up ancestry requires RX lineage support")
    old, new = parent.index(), session.index()
    old_index, new_index = ({e["id"]: e for e in entries} for entries in (old, new))
    i = j = 0
    mapped = {}
    for acquisition in result.get("acquisitions", []):
        aid, request = acquisition["id"], acquisition["request"]
        if i < len(old) and same_request(parent.capture(old[i]["id"])[0].get("request"), request):
            owner, entry, index = parent, old[i], old_index
            i += 1
        else:
            bridge.require(j < len(new), "unresolved follow-up acquisition: " + aid)
            owner, entry, index = session, new[j], new_index
            j += 1
        record, lines = owner.capture(entry["id"])
        bridge.require(same_request(record.get("request"), request) and record.get("outcome") == acquisition.get("outcome") and
                       len(lines) == acquisition.get("lines"), "follow-up evidence sequence mismatch: " + aid)
        mapped[aid] = (owner, entry["id"], index)
    bridge.require(j == len(new), "unmapped follow-up captures")
    return mapped


def evidence_refs(mapping, ids):
    refs = []
    for aid in ids:
        bridge.require(aid in mapping, "missing capture evidence: " + str(aid))
        owner, cid, index = mapping[aid]
        refs.append(dict(bridge.capture_ref(owner, cid, index), session=owner.id, acquisition_id=aid))
    return refs


def frozen_observations(session, analysis):
    bridge.require(isinstance(analysis, str) and re.fullmatch(r"\d{3,}", analysis), "explicit analysis number required")
    directory = Path(session.dir) / "analysis" / analysis
    try:
        raw = (directory / "result.json").read_bytes()
        seal = (directory / "result.sha256").read_text(encoding="utf-8").split()
    except OSError as exc:
        raise bridge.Rejected("analysis is not frozen") from exc
    bridge.require(seal == [bridge.sha(raw), "result.json"], "analysis hash mismatch")
    result = json.loads(raw)
    origin = result.get("session", {})
    bridge.require(origin.get("session") == session.id and origin.get("collection") == session.coll.id and
                   origin.get("mode") == session.meta().get("mode") and origin.get("receive_only") is True,
                   "analysis source mismatch")
    mapping = evidence_index(session, result)
    observations = {}
    for finding in result.get("findings", []):
        fid = finding["id"]
        bridge.require(fid not in observations, "ambiguous duplicate finding ID")
        label = finding.get("label")
        status = bridge.observation_status(label)
        refs = evidence_refs(mapping, finding.get("evidence", []))
        if not refs:
            status = "unresolved"
        observations[fid] = {"status": status, "source_label": label, "finding_id": fid, "captures": refs,
                             "provenance": finding.get("provenance", result.get("provenance", {}).get("tag")),
                             "value": finding.get("value") if status != "unresolved" else None}
    level = ((observations.get("import_parse", {}).get("value") or {}).get("level"))
    source = {"collection": session.coll.id, "session": session.id, "analysis": analysis,
              "result_sha256": bridge.sha(raw), "mode": origin["mode"],
              "provenance": result.get("provenance", {}).get("tag"), "evidence_level": level or "engine observations"}
    contradictions = []
    for conflict in result.get("contradictions", []):
        contradictions.append(dict(conflict, captures=evidence_refs(mapping, conflict.get("evidence", [])),
                                   provenance=source["provenance"]))
    return source, observations, result, contradictions


def source_profile(name):
    path = PROFILE_FILES[name]
    raw = path.read_bytes()
    profile = json.loads(raw)
    blob, _ = bridge.hdprof.compile_profile(profile)
    lengths = sorted({s["len"] for s in profile["states"] if s["kind"] == "send"})
    return {"origin": "source-derived", "path": str(path.relative_to(bridge.ROOT)), "sha256": bridge.sha(raw),
            "backend": profile["backend"], "send_payload_lengths": lengths, "vm_binary_sha256": bridge.sha(blob),
            "implementation_provenance": profile.get("provenance")}, blob


REQUIREMENTS = {
    "rate": ("rssi_occupancy", "Survey and compare raw receive rate candidates on a transmitting channel."),
    "framing": ("address_from_bits", "Collect raw bits after candidate sync at sufficient capture length, including diverse frames."),
    "check_coverage": ("address_from_bits", "Resolve address, frame check, coding and whitening from diverse raw frames."),
    "inner_check": ("address_from_bits", "Collect diverse raw frames and test the inner check coverage."),
    "membership_link_rest": ("packets_on_channel", "Compare tuned channels with independent signal evidence to resolve primary membership."),
    "byte_roles": ("packets_on_channel", "Record diverse frame families with neutral and held controls."),
    "link_channel": ("packets_on_channel", "Locate the primary operational channel from recorded RF evidence."),
    "control_fields": ("packets_on_channel", "Capture independent repeated control positions and resolve the control encoding."),
    "fields": ("packets_on_channel", "Record neutral and individually held control positions with explicit operator markers."),
    "identities": ("packets_on_channel", "Record transmit-only, startup and established link across known device states."),
    "timing": ("slot_period", "Collect a long timed dwell with sufficient re-arm time to resolve packet and revisit intervals."),
    "duplicates": ("slot_period", "Use a capture length and re-arm interval that resolve duplicate arrivals."),
    "hop_timing": ("packets_on_channel", "Measure time-aligned per-channel arrivals and distinguish off-channel copies."),
    "bind_transition": ("rssi_occupancy", "Survey bind-stage activity as a prerequisite to a timed bind/link transition capture."),
    "failsafe": ("packets_on_channel", "Observe stock link-loss and recovery under operator-supervised safe conditions; record receiver behavior separately.")
}



# The observation IDs are from planner_interface.py. The acquisition shape is
# the proposed independent-audit v3 interface. RX chooses all actual parameters.
REQUEST_KIND = {"rssi_occupancy": "rssiscan", "address_from_bits": "rxraw",
                "packets_on_channel": "rxraw", "slot_period": "rxraw"}


def missing(property_name, observation, reason=None, offline_blocker=False):
    kind, purpose = REQUIREMENTS[property_name]
    phase = {"rate": "tx_on", "bind_transition": "startup", "failsafe": "link_loss"}.get(property_name, "link_rest")
    return {"property": property_name, "status": "contradicted" if (observation or {}).get("status") == "contradicted" else "unresolved",
            "finding_id": (observation or {}).get("finding_id"), "captures": (observation or {}).get("captures", []),
            "provenance": (observation or {}).get("provenance"),
            "blocks": (["offline-candidate"] if offline_blocker else []) + ["live-protocol"],
            "reason": reason or "required property has no sufficient observed evidence",
            "capture_request": {"id": kind, "active": False, "purpose": purpose, "requires_operator_review": True,
                                "acquisition": {"format": "hdng-acquisition-request/3", "request_id": "tx-evidence-" + property_name,
                                                "kind": REQUEST_KIND[kind], "operator_phase": phase, "resolves": property_name, "params": {}}}}


def assess(session, analysis, selected):
    """Compile known profile syntax and check feasibility against frozen evidence.

    Only the reviewed neutral raw-replay slice can yield an observation-supported
    candidate. Other profiles have source-only compiled regression artifacts.
    """
    bridge.require(selected in PROFILES, "explicit supported profile required")
    source, obs, result, contradictions = frozen_observations(session, analysis)
    ranking = hyp.rank(hyp.observation(result))
    report = {"format": "hdng-protocol-spec/1", "source": source, "selected_profile": selected,
              "observations": obs, "contradictions": contradictions, "comparisons": [], "missing_information": [], "hardware_tx_enabled": False,
              "armed": False, "candidate": None, "decision": "blocked",
              "identification": {"frozen_result_sha256": source["result_sha256"], "database": ranking["database"],
                  "leading": ranking["leading"], "abstain": ranking["abstain"], "unknown_alternative": ranking["unknown_alternative"],
                  "consistent": ranking["consistent"], "contradicted": ranking["contradicted"], "untestable": ranking["untestable"],
                  "observations": ranking["observations"], "confidence_statement": ranking["confidence_statement"]},
              "hardware_capability": {"backend": "nrf24" if selected == bridge.TEMPLATE else "xn297",
                  "status": "unsupported" if selected == bridge.TEMPLATE else "unvalidated",
                  "reason": "native nRF24 TX backend reserved" if selected == bridge.TEMPLATE else "source backend exists; no reviewed live integration"}}
    if selected == bridge.TEMPLATE:
        try:
            doc = bridge.handoff(session, analysis)
            profile, frame, evidence = bridge._construct_profile(session, analysis, doc, {
                "template_sha256": bridge.sha(Path(bridge.default_profile_path()).read_bytes())})
        except bridge.Rejected as exc:
            reason = str(exc)
            affected = next((name for prefix, name in (("bit rate", "rate"), ("framing/check", "framing"),
                ("address/check", "check_coverage"), ("inner check", "inner_check"), ("control mapping", "fields"),
                ("unsupported operational identity", "identities"), ("operational constant", "byte_roles"),
                ("primary channel", "membership_link_rest"), ("observed revisit", "timing"),
                ("neutral reference", "framing"), ("neutral coded block", "check_coverage")) if reason.startswith(prefix)), None)
            if reason.startswith("required observation unknown: "):
                affected = reason.rsplit(": ", 1)[1]
            contradiction = "mismatch" in reason or "contradictory" in reason or "unsupported operational identity" in reason
            report["comparisons"].append({"property": affected or "neutral_slice", "status": "contradicted" if contradiction else "unresolved",
                                          "reason": reason, "evidence": [obs[affected]] if affected in obs else []})
            if "doc" in locals():
                template = json.loads(Path(bridge.default_profile_path()).read_bytes())
                properties = {"bit rate mismatch": "rate", "framing/check mismatch": "framing",
                    "address/check coverage mismatch": "check_coverage", "inner check mismatch": "inner_check",
                    "control mapping mismatch": "fields", "control overlaps embedded check": "control_fields",
                    "unsupported operational identity": "identities", "primary channel mismatch": "membership_link_rest",
                    "observed revisit unresolved or contradictory": "timing"}
                for mismatch in bridge.profile_mismatches(doc, template):
                    prop = properties.get(mismatch, "byte_roles")
                    if obs.get(prop, {}).get("status") in ("unresolved", None):
                        continue
                    if not any(c["property"] == prop and c["reason"] == mismatch for c in report["comparisons"]):
                        report["comparisons"].append({"property": prop, "status": "contradicted",
                            "reason": mismatch, "evidence": [obs[prop]] if prop in obs else []})

        else:
            vm = bridge.vm_profile(profile, frame)
            blob, _ = bridge.hdprof.compile_profile(vm)
            report["candidate"] = {"scope": bridge.SCOPE, "profile": profile.raw, "profile_sha256": bridge.digest(profile.raw),
                                   "reference_evidence": evidence, "vm_binary_sha256": bridge.sha(blob), "backend": "sim_raw", "review_required": True}
            report["decision"] = "offline-candidate-requires-review"
    else:
        expected, _ = source_profile(selected)
        report["source_profile"] = expected
        lengths = [o for name, o in obs.items() if re.fullmatch(r"family_\d+", name) and o["status"] == "measured"]
        for o in lengths:
            length = (o["value"] or {}).get("bytes")
            if length in expected["send_payload_lengths"]:
                status, reason = "measured", "observed payload length matches a source-profile send length"
            else:
                status, reason = "contradicted", "length incompatible with this source send family if the observed frame is from its transmitter; emitter assignment unresolved"
            report["comparisons"].append({"property": "payload_length", "status": status, "source_expected": expected["send_payload_lengths"],
                                          "observed": length, "reason": reason, "evidence": [o]})
        report["decision"] = "source-regression-only"
    for name in REQUIREMENTS:
        observation = obs.get(name)
        if source["evidence_level"] == "payload" or not observation or observation["status"] in ("unresolved", "contradicted"):
            report["missing_information"].append(missing(name, observation,
                "decoded payload log cannot establish physical protocol or complete state machine" if source["evidence_level"] == "payload" else None,
                offline_blocker=report["candidate"] is None and name not in ("duplicates", "hop_timing", "bind_transition", "failsafe")))
    controls = obs.get("control_fields", {})
    if (controls.get("value") or {}).get("unresolved_encodings") and not any(m["property"] == "control_fields" for m in report["missing_information"]):
        report["missing_information"].append(missing("control_fields", controls, "control encoding unresolved; neutral-only candidate does not exercise it"))
    # Full physical protocol behavior remains unresolved even within the neutral slice.
    if selected == bridge.TEMPLATE and report["candidate"]:
        if not any(m["property"] == "hop_timing" for m in report["missing_information"]):
            report["missing_information"].append(missing("hop_timing", obs.get("hop_timing"), "hop tour not fully accounted for"))
    # Contradictory required facts may block an otherwise well-populated profile.
    for conflict in report["comparisons"]:
        affected = conflict["property"]
        if report["decision"] == "blocked" and affected in REQUIREMENTS:
            observation = dict(obs.get(affected, {}), status=conflict["status"])
            report["missing_information"] = [m for m in report["missing_information"] if m["property"] != affected]
            report["missing_information"].append(missing(affected, observation, conflict["reason"], True))
    validate(report)
    return report


def reassess(previous, session, analysis):
    """Recompute from additional frozen evidence; never carry an old candidate approval forward."""
    validate(previous)
    bridge.require(previous["source"]["collection"] == session.coll.id, "reassessment must refer to the same collection")
    current = assess(session, analysis, previous["selected_profile"])
    old, new = previous["observations"], current["observations"]
    current["reassessment"] = {"previous_spec_sha256": bridge.digest(previous),
        "previous_result_sha256": previous["source"]["result_sha256"],
        "changed_properties": sorted(k for k in set(old) | set(new) if old.get(k) != new.get(k)),
        "previous_candidate_invalidated": previous["candidate"] is not None and
            (current["candidate"] is None or previous["source"]["result_sha256"] != current["source"]["result_sha256"]),
        "fresh_review_required": True}
    # Acquisition success is not resolution. Compare the actual frozen findings
    # and remaining requirements, never promote a survey or observation count.
    pending = {m["property"] for m in current["missing_information"]}
    _, _, frozen, _ = frozen_observations(session, analysis)
    evidence = next((f.get("value") or {} for f in frozen.get("findings", []) if f["id"] == "followup_evidence"), {})
    outcomes = evidence.get("results", [])
    refused = evidence.get("refused", [])
    abstained = evidence.get("abstained", [])
    dispositions = []
    for item in previous["missing_information"]:
        name = item["property"]
        got = [r for r in outcomes if r.get("resolves") == name]
        blocked = [r for r in refused if r.get("resolves") == name]
        finding = new.get(name, {})
        disposition = "still_missing" if name in pending else "no_longer_requested_unconfirmed"
        if name not in pending and finding.get("status") == "measured" and old.get(name, {}).get("value") != finding.get("value"):
            disposition = "new_finding_requires_review"
        dispositions.append({"property": name, "disposition": disposition,
                             "evidence_obtained": any(r.get("evidence_obtained") is True for r in got),
                             "acquisition_results": got, "refusals": blocked,
                             "abstentions": [r for r in abstained if r.get("resolves") == name],
                             "finding_status": finding.get("status", "unresolved"),
                             "resolution_confirmed": False})
    current["reassessment"]["property_dispositions"] = dispositions
    validate(current)
    return current


def validate(report):
    """Runtime semantic gate for this contract (no optional schema library needed)."""
    bridge.require(isinstance(report, dict) and report.get("format") == "hdng-protocol-spec/1", "protocol spec format")
    bridge.require(report.get("hardware_tx_enabled") is False and report.get("armed") is False, "unsafe spec flags")
    source = report.get("source", {})
    bridge.require(re.fullmatch(r"[0-9a-f]{64}", source.get("result_sha256", "")), "missing frozen result hash")
    bridge.require(report.get("selected_profile") in PROFILES and report.get("decision") in
                   ("blocked", "source-regression-only", "offline-candidate-requires-review"), "invalid decision/profile")
    bridge.require(report.get("identification", {}).get("frozen_result_sha256") == source["result_sha256"] and
                   report["identification"].get("unknown_alternative") is not None, "identification must preserve frozen alternative evidence")
    for property_name, observation in report.get("observations", {}).items():
        status = observation.get("status")
        bridge.require(status in ("measured", "inferred", "contradicted", "unresolved") and observation.get("finding_id") == property_name,
                       "invalid observation status or identity")
        bridge.require(status == "unresolved" and observation.get("value") is None or
                       status != "unresolved" and bool(observation.get("captures")) and observation.get("provenance"), "uncited observation")
        for ref in observation.get("captures", []):
            bridge.require(all(re.fullmatch(r"[0-9a-f]{64}", ref.get(key, "")) for key in ("record_sha256", "lines_sha256")),
                           "invalid capture hash")
    bridge.require(report.get("hardware_capability", {}).get("status") in ("unsupported", "unvalidated"), "invalid hardware capability")
    for item in report.get("missing_information", []):
        request = item.get("capture_request", {})
        bridge.require(item.get("property") in REQUIREMENTS and item.get("blocks") and request.get("active") is False and
                       request.get("acquisition", {}).get("params") == {} and
                       request["acquisition"].get("resolves") == item["property"], "invalid or parameter-hardcoded passive request")
    if "reassessment" in report:
        reevaluation = report["reassessment"]
        bridge.require(reevaluation.get("fresh_review_required") is True and isinstance(reevaluation.get("property_dispositions"), list), "invalid reassessment")
        remaining = {item["property"] for item in report["missing_information"]}
        for item in reevaluation["property_dispositions"]:
            bridge.require(isinstance(item.get("abstentions", []), list) and
                all(isinstance(a, dict) and a.get("resolves") == item["property"] and
                    isinstance(a.get("reason"), str) and a["reason"] for a in item.get("abstentions", [])),
                "invalid abstention reason")
            bridge.require(item.get("resolution_confirmed") is False and
                           item.get("disposition") in ("still_missing", "no_longer_requested_unconfirmed", "new_finding_requires_review") and
                           (item["disposition"] == "still_missing") == (item["property"] in remaining) and
                           item.get("evidence_obtained") == any(r.get("evidence_obtained") is True for r in item.get("acquisition_results", [])),
                           "invalid acquisition/resolution disposition")
    candidate = report.get("candidate")
    bridge.require((candidate is not None) == (report["decision"] == "offline-candidate-requires-review"), "candidate/decision mismatch")
    if candidate:
        bridge.require(candidate.get("scope") == bridge.SCOPE and candidate.get("backend") == "sim_raw" and
                       candidate.get("review_required") is True and candidate.get("profile_sha256") == bridge.digest(candidate["profile"]), "invalid candidate")
        bridge.require(all("offline-candidate" not in i["blocks"] for i in report["missing_information"]), "candidate has unresolved implementation blocker")
    return True
