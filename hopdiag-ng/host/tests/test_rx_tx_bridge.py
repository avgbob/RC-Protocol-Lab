#!/usr/bin/env python3
"""Offline vertical slice from the real acceptance corpus and existing recording VM.

Usage: test_rx_tx_bridge.py UNIT_HOST_BINARY [COLLECTION_ROOT]
"""
import copy
import json
import os
import stat
from pathlib import Path
import subprocess
import sys
import tempfile

if len(sys.argv) < 2:
    raise SystemExit(f"Usage: {Path(__file__).name} UNIT_HOST_BINARY; see docs/TX_OFFLINE_API.md")

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "host/hdcoll"), str(ROOT / "host/tx")]
import bridge
import runner
import store

unit = Path(sys.argv[1]).resolve()
root = sys.argv[2] if len(sys.argv) > 2 else tempfile.mkdtemp(prefix="hdng_tx_bridge_test_")
collection = store.Store(root).create("TX bridge regression", controls=[("throttle", "oneway"), ("steering", "centred")])
rx = collection.new_session("replay", {"kind": "replay", "corpus": "20261218"}, {"seconds": 4.0})
run = runner.Runner(rx, "replay", controls=[("throttle", "oneway"), ("steering", "centred")], seconds=4.0,
                    corpus=str(ROOT / "tests/acceptance_corpus/20261218"), auto_operator=True)
run.run()
assert run.status == "finished", run.error
analysis = Path(rx.latest_analysis())
result_path, seal_path = analysis / "result.json", analysis / "result.sha256"
original, seal = result_path.read_bytes(), seal_path.read_bytes()
doc = bridge.handoff(rx, analysis.name)
assert doc["observations"]["duplicates"]["status"] == "unresolved"
assert doc["observations"]["duplicates"]["value"] is None
assert doc["observations"]["framing"]["status"] == bridge.observation_status(doc["observations"]["framing"]["source_label"])
assert doc["observations"]["rate"]["status"] == "measured"
# Claude's P0-1 fix keeps failed experiments separate from positive evidence.
for observation in doc["observations"].values():
    if observation["status"] != "unresolved":
        assert observation["captures"] and all(ref["outcome"] == "completed" for ref in observation["captures"])
gaps = {entry["id"] for entry in rx.index() if entry["outcome"] == "corpus_gap"}
failed = doc["observations"]["control_fields"]["value"]["experiments_not_completed"]
assert any(item["capture"] in gaps and item["outcome"] == "corpus_gap" for item in failed)
import jsonschema
jsonschema.Draft202012Validator(json.loads((ROOT / "schema/hdng-rx-tx-2.schema.json").read_text(encoding="utf-8"))).validate(doc)


def approved(d):
    return bridge.review(rx, analysis.name, d, bridge.digest(d), "offline regression reviewer", bridge.TEMPLATE, bridge.SCOPE)


def refused(fn, reason):
    try:
        fn()
    except bridge.Rejected as exc:
        assert reason in str(exc), (reason, str(exc))
    else:
        raise AssertionError("unexpected acceptance: " + reason)


legacy = copy.deepcopy(doc)
legacy["format"] = "hdng-rx-tx/1"
for observation in legacy["observations"].values():
    if observation["status"] == "unresolved":
        observation["status"] = "unknown"
    elif observation["source_label"] == "DERIVED":
        observation["status"] = "inferred"
jsonschema.Draft202012Validator(json.loads((ROOT / "schema/hdng-rx-tx-1.schema.json").read_text(encoding="utf-8"))).validate(legacy)
refused(lambda: approved(legacy), "handoff hash mismatch")
approval = approved(doc)
old_review = dict(approval, handoff_sha256=bridge.digest(legacy))
refused(lambda: bridge.reviewed_profile(rx, analysis.name, legacy, old_review), "handoff hash mismatch")
profile, frame, evidence = bridge.reviewed_profile(rx, analysis.name, doc, approval)
assert evidence["raw_coded_block_matches"] and frame["plaintext"][5] == 0 and frame["plaintext"][8] == 128
assert profile.frame("operational", {"throttle": 255}, init_window=False)["plaintext"][5] == 0
assert profile.frame("operational", {"throttle": 255, "steering": 0}, init_window=True)["plaintext"][5:9] == bytes([0, 128, 128, 128])
first, events = bridge.simulate(rx, analysis.name, doc, approval, unit)
second, again = bridge.simulate(rx, analysis.name, doc, approval, unit)
assert events == again and len(events) == 8 and {e["channel"] for e in events} == {52}
assert [e["at_us"] for e in events] == [i * profile.raw["schedule"]["operational"]["period_us"] for i in range(8)]
rec, lines = first.capture(first.index()[0]["id"])
assert rec["provenance"] == "SIMULATED" and rec["armed"] is False and rec["hardware_tx_enabled"] is False
assert rec["handoff"] == doc and rec["review"] == approval and [json.loads(l) for l in lines] == events
assert approval["profile_sha256"] == rec["profile_sha256"]
assert approval["reference_evidence_sha256"] == bridge.digest(rec["reference_evidence"])
assert rec["vm_profile"]["backend"]["family"] == "sim_raw"
assert collection.verify()["ok"]
# The compiler's backend-family check prevents loading the recording profile into XN297/nRF24 backends.
blob, _ = bridge.hdprof.compile_profile(rec["vm_profile"])
with tempfile.TemporaryDirectory() as directory:
    compiled = Path(directory) / "sim.hdp"
    compiled.write_bytes(blob)
    for family in (1, 2):
        result = subprocess.run([str(unit), str(compiled), str(family), "255", "1"], capture_output=True, text=True)
        assert result.returncode == 3 and "E 15" in result.stdout
assert result_path.read_bytes() == original and seal_path.read_bytes() == seal

refused(lambda: bridge.review(rx, analysis.name, doc, "0" * 64, "reviewer", bridge.TEMPLATE, bridge.SCOPE), "hash mismatch")
refused(lambda: bridge.review(rx, analysis.name, doc, bridge.digest(doc), "", bridge.TEMPLATE, bridge.SCOPE), "reviewer")
refused(lambda: bridge.review(rx, analysis.name, doc, bridge.digest(doc), "reviewer", "SGF22", bridge.SCOPE), "unsupported profile")
refused(lambda: bridge.reviewed_profile(rx, analysis.name, doc, dict(approval, armed=True)), "unsafe setting")
refused(lambda: bridge.reviewed_profile(rx, analysis.name, doc, dict(approval, hardware_tx_enabled=True)), "unsafe setting")
refused(lambda: bridge.reviewed_profile(rx, analysis.name, doc, dict(approval, template_sha256="0" * 64)), "invalid review")
refused(lambda: bridge.reviewed_profile(rx, analysis.name, doc, dict(approval, profile_sha256="0" * 64)), "profile or reference evidence changed")
refused(lambda: bridge.simulate(rx, analysis.name, doc, approval, unit, slots=0), "slot count")
changed = copy.deepcopy(doc)
changed["observations"]["rate"]["value"]["rate"] = 1000000
refused(lambda: bridge.reviewed_profile(rx, analysis.name, changed, approved(changed)), "no longer matches")

# Exercise genuinely frozen but incomplete/contradictory inputs, rather than only corrupting a handoff hash.
def freeze_mutation(fn):
    value = json.loads(original)
    findings = {f["id"]: f for f in value["findings"]}
    fn(findings)
    raw = json.dumps(value, sort_keys=True).encode()
    result_path.write_bytes(raw)
    seal_path.write_text(bridge.sha(raw) + "  result.json\n", encoding="utf-8")
    return bridge.handoff(rx, analysis.name)


try:
    result_path.write_bytes(original + b" ")
    refused(lambda: bridge.handoff(rx, analysis.name), "analysis hash mismatch")
    mutations = [
        (lambda f: f["framing"].update(label="UNRESOLVED"), "required observation unknown"),
        (lambda f: f["framing"].update(label="CONTRADICTED"), "required observation unknown"),
        (lambda f: f["rate"]["value"].update(rate=1000000), "bit rate mismatch"),
        (lambda f: f["framing"]["value"].update(coded_bytes=28), "framing/check mismatch"),
        (lambda f: f["check_coverage"]["value"].update(covered_hex="0000000000"), "address/check coverage mismatch"),
        (lambda f: f["fields"]["value"].update(assigned={"throttle": [8], "steering": [5]}), "control mapping mismatch"),
        (lambda f: f["identities"]["value"]["candidates"].update({"link@2": "000000"}), "operational identity"),
        (lambda f: f["byte_roles"]["value"]["roles"]["9"].update(value=255), "constant/identity mismatch"),
        (lambda f: f["timing"]["value"].update(revisit_us=0), "revisit unresolved or contradictory"),
    ]
    for mutate, message in mutations:
        fresh = freeze_mutation(mutate)
        refused(lambda: bridge.reviewed_profile(rx, analysis.name, fresh, approved(fresh)), message)
    refused(lambda: freeze_mutation(lambda f: f["rate"].update(evidence=["A999"])), "missing capture evidence")
    gap = next(item["capture"] for item in failed if item["outcome"] == "corpus_gap")
    for name in ("fields", "byte_roles", "control_fields"):
        refused(lambda: freeze_mutation(lambda f: f[name]["evidence"].append(gap)), "incomplete evidence: " + name)
    fresh = freeze_mutation(lambda f: f["rate"].update(statement="new frozen analysis statement"))
    refused(lambda: bridge.reviewed_profile(rx, analysis.name, fresh, approval), "handoff hash mismatch")
finally:
    result_path.write_bytes(original)
    seal_path.write_bytes(seal)
# Hypothesis output is deliberately ignored by the bridge.
hyp = analysis / "hypotheses.json"
old = hyp.read_bytes()
try:
    hyp.write_text(json.dumps({"leading": ["Bayang"], "confidence": "pretend"}), encoding="utf-8")
    assert bridge.handoff(rx, analysis.name) == doc
finally:
    hyp.write_bytes(old)
# A missing seal, imported result, or damaged evidence cannot yield an approved profile.
refused(lambda: bridge.handoff(rx, "999"), "analysis is not frozen")
other = store.Store(root).create("TX import refusal")
imp = other.new_session("import", {"kind": "file"}, {})
imp.set_status("finished")
_, folder = imp.new_analysis()
(Path(folder) / "result.json").write_bytes(original)
(Path(folder) / "result.sha256").write_bytes(seal)
refused(lambda: bridge.handoff(imp, "001"), "completed recorded raw replay")
cap = Path(rx.dir) / "captures" / (doc["observations"]["check_coverage"]["captures"][0]["id"] + ".lines")
original_capture = cap.read_bytes()
os.chmod(cap, stat.S_IWRITE | stat.S_IREAD)
try:
    cap.write_bytes(original_capture + b"\n")
    refused(lambda: bridge.handoff(rx, analysis.name), "capture hash mismatch")
finally:
    cap.write_bytes(original_capture)
    os.chmod(cap, stat.S_IREAD | stat.S_IRGRP | stat.S_IROTH)
assert len(collection.sessions()) == 3, "invalid inputs created a TX session"
assert collection.verify()["ok"]
print("PASS: frozen handoff, explicit review, reference and captured block, deterministic VM schedule, fail-closed cases")
print("Collection:", collection.dir)
