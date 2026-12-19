"""Focused QA contract edge cases, without hardware or a compiler."""
import copy
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch
R = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(R / "host/tx"))
import protocol_spec as spec
import bridge
assert spec.same_request({"n": 2}, {"n": 2.0})
assert not spec.same_request({"n": True}, {"n": 1})
assert not spec.same_request({"nested": [False]}, {"nested": [0]})
previous = json.loads((R / "schema/examples/f35_v13.example.json").read_text(encoding="utf-8"))
current = copy.deepcopy(previous)
reasons = [{"resolves": m["property"], "reason": "No supported passive observation"} for m in previous["missing_information"]]
frozen = {"findings": [{"id": "followup_evidence", "value": {"abstained": reasons}}]}
session = SimpleNamespace(coll=SimpleNamespace(id=previous["source"]["collection"]))
with patch.object(spec, "assess", return_value=current), patch.object(spec, "frozen_observations", return_value=(None, None, frozen, None)):
    result = spec.reassess(previous, session, "002")
for item in result["reassessment"]["property_dispositions"]:
    assert item["abstentions"] == [r for r in reasons if r["resolves"] == item["property"]]
    assert not item["evidence_obtained"] and not item["resolution_confirmed"]
bad = copy.deepcopy(result)
bad["reassessment"]["property_dispositions"][0]["abstentions"][0]["reason"] = ""
try:
    spec.validate(bad)
except bridge.Rejected:
    pass
else:
    raise AssertionError("missing abstention reason accepted")
print("PASS: canonical comparisons, all-abstained reassessment, reason validation")

ancestor = SimpleNamespace(meta=lambda: {"settings": {"followup_of": "grandparent"}})
child = SimpleNamespace(coll=SimpleNamespace(session=lambda sid: ancestor))
try:
    spec.evidence_index(child, {"session": {"followup_of": "parent"}})
except bridge.Rejected as exc:
    assert "lineage support" in str(exc)
else:
    raise AssertionError("unsupported ancestry accepted")
print("PASS: chained ancestry fails closed pending RX lineage contract")
