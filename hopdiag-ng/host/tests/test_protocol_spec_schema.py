#!/usr/bin/env python3
"""Validate the published examples against JSON Schema and the semantic gate.
Requires jsonschema==4.23.0 (isolated test dependency).
"""
import copy
import json
from pathlib import Path
import sys

import jsonschema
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
