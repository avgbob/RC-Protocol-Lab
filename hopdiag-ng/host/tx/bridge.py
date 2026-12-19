"""Frozen discovery -> reviewed neutral operational profile -> recording TX backend.

This module has no radio transport, device selection or live arming operation.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path

import sys
HOST = Path(__file__).resolve().parents[1]
ROOT = HOST.parent
sys.path.insert(0, str(HOST))
from encoding.profile import Profile, default_profile_path
from encoding import primitives, verify_ota
import hdprof

CONTRACT = "hdng-rx-tx/2"
REVIEW = "hdng-tx-review/1"
SCOPE = "neutral-operational-simulator"
TEMPLATE = "two_motor_toy_aircraft"
VECTOR_PATH = ROOT / "tests/fixtures/encoding_vectors/implementation_test_vectors.json"
FINDINGS = ("rate", "framing", "check_coverage", "inner_check", "link_channel",
            "membership_link_rest", "fields", "byte_roles", "identities", "timing",
            "duplicates", "hop_timing", "frames_startup", "frames_tx_on", "control_fields", "link_transition")
REQUIRED = FINDINGS[:10]


class Rejected(ValueError):
    """An invalid or insufficient handoff, review or offline profile."""


def require(condition, explanation):
    if not condition:
        raise Rejected(explanation)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(value):
    return sha(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode())


def observation_status(label):
    """C4 status mapping shared by both TX contracts; retain the RX source label."""
    return {"MEASURED": "measured", "DERIVED": "measured", "INFERRED": "inferred",
            "CONTRADICTED": "contradicted"}.get(label, "unresolved")


def capture_ref(session, capture_id, index):
    require(isinstance(capture_id, str) and re.fullmatch(r"A\d{3,5}", capture_id) and capture_id in index,
            "missing capture evidence: %r" % capture_id)
    entry = index[capture_id]
    for suffix, key in ((".json", "record_sha256"), (".lines", "lines_sha256")):
        path = Path(session.dir) / "captures" / (capture_id + suffix)
        require(path.is_file() and sha(path.read_bytes()) == entry.get(key), "capture hash mismatch: " + capture_id)
    return {"id": capture_id, "record_sha256": entry["record_sha256"], "lines_sha256": entry["lines_sha256"], "outcome": entry.get("outcome")}


def handoff(session, analysis):
    """Read the immutable RX contract, without consulting names or hypothesis rankings."""
    require(isinstance(analysis, str) and re.fullmatch(r"\d{3,}", analysis), "explicit analysis number required")
    path = Path(session.dir) / "analysis" / analysis
    try:
        raw = (path / "result.json").read_bytes()
        seal = (path / "result.sha256").read_text(encoding="utf-8").split()
    except OSError as exc:
        raise Rejected("analysis is not frozen") from exc
    require(seal == [sha(raw), "result.json"], "analysis hash mismatch")
    result = json.loads(raw)
    origin = result.get("session", {})
    require(result.get("format") == "hdng-passive/1" and origin.get("mode") == "replay" and
            result.get("provenance", {}).get("tag") == "RECORDED" and session.meta().get("mode") == "replay" and
            session.meta().get("status") == "finished" and origin.get("receive_only") is True,
            "this offline slice requires a completed recorded raw replay")
    require(origin.get("collection") == session.coll.id and origin.get("session") == session.id,
            "frozen analysis belongs to a different collection/session")
    require(not any(c.get("subject") == "operator_phase" for c in result.get("contradictions", [])),
            "contradictory operator state evidence")
    findings = result.get("findings", [])
    by_id = {f["id"]: f for f in findings}
    require(len(by_id) == len(findings), "ambiguous duplicate finding ID")
    entries = session.index()
    index = {e["id"]: e for e in entries}
    require(len(index) == len(entries), "ambiguous duplicate capture ID")
    observations = {}
    for name in FINDINGS:
        finding = by_id.get(name, {})
        label = finding.get("label")
        status = observation_status(label)
        refs = [capture_ref(session, aid, index) for aid in finding.get("evidence", [])]
        if name not in REQUIRED and not refs:
            status = "unresolved"
        if status != "unresolved":
            require(finding.get("provenance") == "RECORDED" and refs, "uncited observation: " + name)
            completed = [ref for ref in refs if ref["outcome"] == "completed"]
            require(len(completed) == len(refs), "incomplete evidence: " + name)
        observations[name] = {"status": status, "source_label": label, "finding_id": name if finding else None,
                              "value": finding.get("value") if status != "unresolved" else None, "captures": refs}
    return {"format": CONTRACT, "source": {"collection": session.coll.id, "session": session.id,
            "analysis": analysis, "result_sha256": sha(raw), "provenance": "RECORDED"}, "observations": observations}


def _review_selection(handoff_doc, expected_hash, reviewer, selected_profile, scope):
    """Explicit human review assertion, bound to source and selected template bytes."""
    require(isinstance(handoff_doc, dict) and handoff_doc.get("format") == CONTRACT and
            digest(handoff_doc) == expected_hash, "handoff hash mismatch")
    require(isinstance(reviewer, str) and reviewer.strip(), "reviewer identity required")
    require(selected_profile == TEMPLATE and scope == SCOPE, "unsupported profile or review scope")
    return {"format": REVIEW, "handoff_sha256": expected_hash, "reviewer": reviewer.strip(),
            "selected_profile": selected_profile, "template_sha256": sha(Path(default_profile_path()).read_bytes()),
            "scope": scope, "hardware_tx_enabled": False, "armed": False}


def _value(doc, name):
    observation = doc["observations"][name]
    require(observation["status"] in ("measured", "inferred") and isinstance(observation["value"], dict),
            "required observation unknown: " + name)
    return observation["value"]


def review(session, analysis, doc, expected_hash, reviewer, selected_profile, scope):
    """Approve the exact derived profile and reference evidence for an explicit offline scope."""
    approval = _review_selection(doc, expected_hash, reviewer, selected_profile, scope)
    profile, _, evidence = _construct_profile(session, analysis, doc, approval)
    return dict(approval, profile_sha256=digest(profile.raw), reference_evidence_sha256=digest(evidence))


def reviewed_profile(session, analysis, doc, approval):
    """Reconstruct and verify the exact approved profile before offline execution."""
    require(isinstance(doc, dict) and isinstance(approval, dict), "handoff and review must be objects")
    selection = _review_selection(doc, approval.get("handoff_sha256"), approval.get("reviewer"),
                                  approval.get("selected_profile"), approval.get("scope"))
    require({k: v for k, v in approval.items() if k not in ("profile_sha256", "reference_evidence_sha256")} == selection,
            "invalid review or unsafe setting")
    profile, frame, evidence = _construct_profile(session, analysis, doc, selection)
    require(approval.get("profile_sha256") == digest(profile.raw) and
            approval.get("reference_evidence_sha256") == digest(evidence), "reviewed profile or reference evidence changed")
    return profile, frame, evidence


def profile_mismatches(doc, raw):
    """All independent template checks, shared by assessment and compilation."""
    failures = []
    def require(condition, reason):
        if not condition:
            failures.append(reason)
    values = {name: (doc["observations"].get(name, {}).get("value") or {}) for name in REQUIRED}
    phy, framing = raw["phy"], raw["framing"]
    f, coverage, inner = values["framing"], values["check_coverage"], values["inner_check"]
    require(values["rate"].get("rate") == phy["rate_bps"] == 250000, "bit rate mismatch")
    require(f.get("family") == "ti_fec_pn9_interleaved" and f.get("coded_bytes") == 30 and
            f.get("plaintext_bytes") == framing["plaintext_bytes"] + 2 and f.get("crc_poly") == framing["outer_crc"]["poly"] and
            f.get("crc_reflected") is False and f.get("crc_field") == "big" and f.get("pn9_bit_reversed") is True,
            "framing/check mismatch")
    require(coverage.get("covered_hex", "").lower() == phy["address_hex"].lower() and
            coverage.get("standard_init") == framing["outer_crc"]["init"], "address/check coverage mismatch")
    ic = framing["inner_crc"]
    require(inner.get("poly") == int(ic["poly"], 0) and inner.get("refl") is True and
            inner.get("hi") == ic["hi_pos"] and inner.get("lo") == ic["lo_pos"] and
            inner.get("standard_form") == {"cover": [ic["cover_from"], ic["cover_to"]], "init": ic["init"]}, "inner check mismatch")
    roles = values["byte_roles"].get("roles", {})
    assignments = values["fields"].get("assigned")
    require(assignments == {"throttle": [5], "steering": [8]}, "control mapping mismatch")
    control_detail = doc["observations"].get("control_fields", {}).get("value") or {}
    for field in control_detail.get("fields", []):
        if field.get("control") == "steering":
            require(field.get("bytes") == [8] and field.get("width_bits") == 8 and
                    field.get("values_by_position", {}).get("0.0") == 128, "control mapping mismatch")
        require(not set(field.get("bytes", [])) & {1, 12}, "control overlaps embedded check")
    # Every literal and identity byte used by the operational encoder must be observed.
    identity = values["identities"].get("candidates", {}).get("link@2")
    require(identity == raw["identities"]["operational_id_hex"].lower(), "unsupported operational identity")
    for pos, kind, *args in raw["frames"]["operational"]["fields"]:
        if kind in ("const", "id"):
            expected = args[0] if kind == "const" else bytes.fromhex(raw["identities"]["operational_id_hex"])[args[1]]
            require(roles.get(str(pos), {}).get("role") == "constant" and roles[str(pos)].get("value") == expected,
                    "operational constant/identity mismatch at byte %d" % pos)
    channel = values["link_channel"].get("ch")
    require(channel == 52 and any(r.get("channel") == channel and r.get("role") == "primary" for r in
                                  values["membership_link_rest"].get("roles", [])), "primary channel mismatch")
    revisit = values["timing"].get("revisit_us")
    require(type(revisit) in (int, float) and 4900 <= revisit <= 5100, "observed revisit unresolved or contradictory")
    return list(dict.fromkeys(failures))


def _construct_profile(session, analysis, doc, approval):
    """Match the selected template to raw-capture facts; construct only the supported slice."""
    require(doc == handoff(session, analysis), "handoff no longer matches frozen evidence")
    values = {name: _value(doc, name) for name in REQUIRED}
    template_bytes = Path(default_profile_path()).read_bytes()
    require(sha(template_bytes) == approval["template_sha256"], "reviewed template changed")
    raw = json.loads(template_bytes)
    phy, framing = raw["phy"], raw["framing"]
    f, coverage, inner = values["framing"], values["check_coverage"], values["inner_check"]
    failures = profile_mismatches(doc, raw)
    require(not failures, failures[0] if failures else "profile mismatch")
    identity = values["identities"].get("candidates", {}).get("link@2")
    channel = values["link_channel"].get("ch")
    revisit = values["timing"].get("revisit_us")
    period = round(revisit)
    # The full protocol duplicate policy and hopping remain unknown. This is an
    # explicit single-copy recording experiment on the observed primary channel.
    spec = {"format": raw["format"], "name": TEMPLATE, "phy": phy, "framing": framing,
            "identities": {"operational_id_hex": identity}, "frames": {"operational": raw["frames"]["operational"]},
            "advertised_channel_table": {"values": []},
            # A reviewed neutral-only profile cannot be repurposed to produce a moving control.
            "controls": {"throttle": {"kind": "oneway", "min": 0, "max": 0, "rest": 0},
                         "steering": {"kind": "centred", "min": 128, "max": 128, "centre": 128}},
            "schedule": {"operational": {"mode": "fixed_channel", "channels": [channel], "period_us": period,
                                          "duplicates": 1, "duplicate_spacing_us": 0}},
            "evidence": {"unresolved": raw["evidence"]["unresolved"] + ["actual duplicate policy and hop tour unresolved in frozen result",
                          "full bind/startup state machine and live backend outside reviewed scope"],
                         "field_sources": {
                             "phy.rate_bps": {"status": "measured", "observations": ["rate"]},
                             "phy.address_hex": {"status": "inferred", "observations": ["check_coverage"]},
                             "phy.preamble_hex/modulation/nrf24_note": {"status": "inferred", "observations": ["check_coverage"],
                                 "references": ["reviewed template", "reference vector"]},
                             "framing": {"status": "inferred", "observations": ["framing", "check_coverage", "inner_check"],
                                 "references": ["reviewed template", "reference vector"]},
                             "identities.operational_id_hex": {"status": "inferred", "observations": ["identities", "byte_roles"]},
                             "frames.operational": {"status": "inferred", "observations": ["byte_roles", "fields"],
                                 "references": ["reviewed template", "reference vector"]},
                             "controls": {"status": "offline-policy", "observations": ["fields"],
                                 "references": ["reviewed template", "neutral reference vector", "fixed neutral-only scope"]},
                             "schedule.operational.channels": {"status": "measured", "observations": ["link_channel", "membership_link_rest"]},
                             "schedule.operational.period_us": {"status": "inferred", "observations": ["timing"],
                                 "references": ["rounded observed revisit; transmitter cadence remains unresolved"]},
                             "schedule.operational.duplicates/mode/duplicate_spacing_us": {"status": "offline-policy",
                                 "observations": ["duplicates", "hop_timing"], "references": ["single-copy recording experiment"]},
                             "advertised_channel_table": {"status": "offline-policy", "references": ["unused in operational-only slice"]}
                         }}}

    profile = Profile(spec)
    frame = profile.frame("operational", {"throttle": 0, "steering": 128}, init_window=False)
    require(frame["plaintext"][5] == 0 and frame["plaintext"][8] == 128, "unsafe neutral frame")
    vector_bytes = VECTOR_PATH.read_bytes()
    vector = next(v for v in json.loads(vector_bytes)["test_vectors"] if v["name"] == "op_neutral_baseline_ch52")
    require(frame["on_air"].hex().upper() == vector["full_on_air_36b_hex"] and
            primitives.decode_block(frame["whitened"], profile.spec())["ok"], "neutral reference vector mismatch")
    # Require a real coded-block match in cited raw captures, independent of the vector's reconstructed full air bytes.
    matches = []
    for ref in doc["observations"]["check_coverage"]["captures"]:
        record, lines = session.capture(ref["id"])
        request = record.get("request", {})
        require(request.get("kind") == "rxraw" and request.get("ch") == channel and request.get("rate") == 250000,
                "raw capture configuration mismatch")
        for line_number, line in enumerate(lines, 1):
            words = line.split()
            if len(words) >= 4 and words[0] == "@raw" and int(words[2]) == channel:
                coded = verify_ota.coded_block(request["sync"], words[3], profile.spec().address)
                if coded == frame["whitened"]:
                    matches.append(dict(ref, line=line_number))
                    break
    require(matches, "neutral coded block has no actual capture match")
    evidence = {"template_sha256": approval["template_sha256"], "reference_vector_file_sha256": sha(vector_bytes),
                "reference_vector": vector["name"], "raw_coded_block_matches": matches}
    return profile, frame, evidence


def vm_profile(profile, frame):
    """Existing VM compiler consumes a static coded block on its simulator-only family."""
    schedule = profile.raw["schedule"]["operational"]
    return {"format": "hdng-profile/1", "id": "txneutral", "backend": {"family": "sim_raw", "capabilities": ["tx"]},
            "nhops": 1, "safe_value": 0, "motor_controls": ["thr"], "init_prog": "init",
            "registers": [{"name": "address", "at": 8, "init": list(profile.spec().address)}],
            "programs": {"init": ["ldi r13, %d" % schedule["channels"][0], "rfch r13", "addrtx address, 5", "mode off", "goto S0"],
                         "neutral": ["stbi %d, %d" % (i, b) for i, b in enumerate(frame["whitened"])]},
            "states": [{"name": "S0", "kind": "send", "prog": "neutral", "len": len(frame["whitened"]),
                        "d1": schedule["period_us"], "next": "S0"}]}


def simulate(session, analysis, doc, approval, unit_host, slots=8):
    """Record verified offline output in a new collection session; no live mode exists."""
    require(type(slots) is int and 1 <= slots <= 64, "bounded simulator slot count required")
    profile, frame, evidence = reviewed_profile(session, analysis, doc, approval)
    source = vm_profile(profile, frame)
    blob, _ = hdprof.compile_profile(source)
    schedule = profile.raw["schedule"]["operational"]
    expected = [{"at_us": int(t), "channel": ch, "coded_hex": f["whitened"].hex(), "on_air_model_hex": f["on_air"].hex()}
                for t, ch, f in profile.schedule("operational", slots * schedule["period_us"], lambda _: frame)]
    simulator = Path(unit_host).resolve()
    simulator_sha = sha(simulator.read_bytes())
    with tempfile.TemporaryDirectory(prefix="hdng_tx_vm_") as directory:
        path = Path(directory) / "sim-only.hdp"
        path.write_bytes(blob)
        run = subprocess.run([str(simulator), str(path), "0", "1", str(slots)],
                             capture_output=True, text=True, timeout=30, check=True)
    require(sha(simulator.read_bytes()) == simulator_sha, "recording simulator changed during run")
    trace = run.stdout.splitlines()
    channel = None
    actual = []
    for line in trace:
        words = line.split()
        if len(words) >= 3 and words[1] == "CH":
            channel = int(words[2])
        elif len(words) >= 4 and words[1] == "SEND":
            require(words[2] == "0", "unexpected simulator variant")
            actual.append({"at_us": int(words[0]), "channel": channel, "coded_hex": "".join(words[3:]).lower()})
    require(actual == [{k: v for k, v in f.items() if k != "on_air_model_hex"} for f in expected], "TX VM event mismatch")
    require(any(l.startswith("0 ADDRTX ") and "".join(l.split()[2:]).lower() == profile.spec().address.hex() for l in trace),
            "simulator address mismatch")
    require(any(l.startswith("S ") and "faults=0" in l and "clamps=0" in l for l in trace) and
            any(l.startswith("X ") and "motor_nonsafe=0" in l for l in trace), "simulator fault/safety failure")
    require(doc == handoff(session, analysis), "frozen evidence changed during simulation")
    tx = session.coll.new_session("tx-sim", {"kind": "recording-backend", "family": "sim_raw"},
                                 {"hardware_tx_enabled": False, "armed": False, "slots": slots, "review_sha256": digest(approval)})
    entry = tx.add_capture({"request": {"kind": "tx-preview"}, "outcome": "completed", "phase": SCOPE,
                           "provenance": "SIMULATED", "handoff": doc, "review": approval, "profile": profile.raw,
                           "profile_sha256": digest(profile.raw), "vm_profile": source, "vm_binary_sha256": sha(blob),
                           "reference_evidence": evidence, "simulator_sha256": simulator_sha,
                           "simulator_trace": trace, "hardware_tx_enabled": False, "armed": False},
                          [json.dumps(f, sort_keys=True) for f in expected])
    tx.set_status("finished", generated_capture=entry["id"], hardware_validated_path=False)
    return tx, expected
