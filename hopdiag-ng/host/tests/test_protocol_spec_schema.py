#!/usr/bin/env python3
"""Validate the published examples against JSON Schema and the semantic gate.
Requires jsonschema==4.23.0 (isolated test dependency).
"""
import copy
import json
from pathlib import Path
import sys

try:
    import jsonschema
except ImportError:
    raise SystemExit("Required dependency missing: install requirements-test.txt with CPython 3.12")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "host/tx"))
import protocol_spec
import bridge

schema = json.loads((ROOT / "schema/hdng-protocol-spec-1.schema.json").read_text(encoding="utf-8"))
jsonschema.Draft202012Validator.check_schema(schema)
validator = jsonschema.Draft202012Validator(schema)
examples = {}
for path in sorted((ROOT / "schema/examples").glob("*.example.json")):
    document = json.loads(path.read_text(encoding="utf-8"))
    validator.validate(document)
    assert protocol_spec.validate(document)
    examples[path.stem] = document
    print("schema and semantic validation:", path.name)
assert len(examples) == 3
complete = examples["kf8xx.example"]
incomplete = examples["f35_v13.example"]
assert complete["candidate"] and incomplete["candidate"] is None
assert complete["hardware_capability"]["status"] == "unsupported"
assert incomplete["hardware_capability"]["status"] == "unvalidated"
for mutate in (lambda r: r.update(armed=True), lambda r: r["observations"]["rate"].update(status="guessed"),
               lambda r: r["observations"]["rate"].update(captures=[]),
               lambda r: r["missing_information"][0]["capture_request"]["acquisition"]["params"].update(ch=52),
               lambda r: r["source"].update(result_sha256="invalid")):
    bad = copy.deepcopy(complete)
    mutate(bad)
    assert not validator.is_valid(bad)
    try:
        protocol_spec.validate(bad)
    except bridge.Rejected:
        pass
    else:
        raise AssertionError("semantic validator accepted malformed report")
print("PASS: all examples and five invalid-contract cases")

# Both contracts share C4 labels and keep contradictory observations unusable.
handoff_schema = json.loads((ROOT / "schema/hdng-rx-tx-2.schema.json").read_text(encoding="utf-8"))
jsonschema.Draft202012Validator.check_schema(handoff_schema)
obs_validator = jsonschema.Draft202012Validator(handoff_schema).evolve(schema=handoff_schema["$defs"]["observation"])
for label, status in (("MEASURED", "measured"), ("DERIVED", "measured"),
                      ("INFERRED", "inferred"), ("CONTRADICTED", "contradicted"),
                      ("UNRESOLVED", "unresolved"), (None, "unresolved")):
    assert bridge.observation_status(label) == status
    obs = dict(status=status, source_label=label, finding_id="rate", value=None if status == "unresolved" else {},
               captures=[] if status == "unresolved" else [dict(id="A001", record_sha256="0" * 64, lines_sha256="1" * 64)])
    obs_validator.validate(obs)
    if status != "unresolved":
        assert not obs_validator.is_valid(dict(obs, captures=[]))
assert not obs_validator.is_valid(dict(obs, status="unknown"))
legacy_schema = json.loads((ROOT / "schema/hdng-rx-tx-1.schema.json").read_text(encoding="utf-8"))
legacy = jsonschema.Draft202012Validator(legacy_schema).evolve(schema=legacy_schema["$defs"]["observation"])
assert legacy.is_valid(dict(obs, status="unknown")) and not legacy.is_valid(obs)
assert obs_validator.is_valid(obs) and not obs_validator.is_valid(dict(obs, status="unknown"))
print("PASS: shared C4 evidence mapping and versioned handoff schemas")

# A successful follow-up acquisition cannot mark an unresolved property confirmed.
feedback = copy.deepcopy(complete)
prop = feedback['missing_information'][0]['property']
feedback['reassessment'] = {'previous_spec_sha256': '0' * 64, 'previous_result_sha256': '1' * 64,
    'changed_properties': [], 'previous_candidate_invalidated': True, 'fresh_review_required': True,
    'property_dispositions': [{'property': prop, 'disposition': 'still_missing', 'evidence_obtained': True,
        'acquisition_results': [{'evidence_obtained': True}], 'refusals': [], 'finding_status': 'unresolved', 'resolution_confirmed': False}]}
validator.validate(feedback)
assert protocol_spec.validate(feedback)
feedback['reassessment']['property_dispositions'][0]['resolution_confirmed'] = True
assert not validator.is_valid(feedback)
try:
    protocol_spec.validate(feedback)
except bridge.Rejected:
    pass
else:
    raise AssertionError('successful capture incorrectly resolved property')
print('PASS: acquisition versus resolution schema gate')
