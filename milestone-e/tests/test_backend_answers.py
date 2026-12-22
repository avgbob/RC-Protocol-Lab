#!/usr/bin/env python3
"""What the workbench backend's answers carry for the GUI, and two record-keeping rules. Emulated, compiled image.

- the transaction's `expected` names row and order (with address, hops, digest, source, bind context);
- every listed candidate carries a `derived` view; `validate` adds `rule_defaults` and `ident_record`;
- a half-written run record is listed as unreadable and never breaks `GET runs`;
- a refused APPLY (BIND_ACTIVE) changes nothing, so an open run is not sealed as replaced.
    python3 test_backend_answers.py"""
import os, sys, tempfile, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "backend"))
os.environ["WORKBENCH_DIR"] = tempfile.mkdtemp(prefix="wb-ans-")
import workbench as W       # noqa: E402
import workbench_http as H  # noqa: E402

ALL = {"P": True, "M": True, "R": True, "F": True}
call = lambda m, p, b=None: H.handle(m, "/api/workbench/" + p, b or {})


def armed():
    H._WB["impl"] = None
    assert call("POST", "session/open", {"mode": "emulated"})["ok"]
    assert call("POST", "session/arm", {"confirmations": ALL, "lease_s": 110})["ok"]


class Answers(unittest.TestCase):
    def test_expected_names_row_and_order(self):
        armed(); tx = call("POST", "apply", {"candidate_id": "ref-RX04"})
        self.assertEqual(tx["final"], "effective")
        for k in ("src", "digest", "address", "hops", "row", "order", "bind_context"):
            self.assertIn(k, tx["expected"])
        d = W.C.derived(W.C.reference_candidate(4))
        self.assertEqual((tx["expected"]["row"], tx["expected"]["order"]), (d["row"], d["order"]))

    def test_listed_candidates_carry_a_derived_view(self):
        H._WB["impl"] = None
        r = call("GET", "candidates")
        for c in r["references"]:
            self.assertEqual(len(c["derived"]["hops"]), 4); self.assertIn("rule_defaults", c["derived"])

    def test_validate_adds_rule_defaults_and_ident_record(self):
        H._WB["impl"] = None
        c = W.C.reference_candidate(4); c.pop("candidate_id"); c["immutable"] = False; c["origin"] = {"kind": "new"}
        c["overrides"]["crc"] = "AA"
        v = call("POST", "validate", {"candidate": c})
        self.assertTrue(v["valid"], v)
        d = v["derived"]
        self.assertEqual(d["address"][-2:], "AA"); self.assertNotEqual(d["rule_defaults"]["crc"], "AA")
        self.assertEqual(d["ident_record"]["crc"], 0xAA)
        self.assertEqual(d["ident_record"]["id"], int(c["identity"]["id"], 16))


class Records(unittest.TestCase):
    def test_half_written_record_is_listed_unreadable(self):
        H._WB["impl"] = None
        runs = Path(os.environ["WORKBENCH_DIR"]) / "runs"; runs.mkdir(parents=True, exist_ok=True)
        (runs / "run-19700101T000000Z-broken.open.json").write_text('{"run_id": "run-19', encoding="utf-8")
        r = call("GET", "runs")
        self.assertTrue(r["ok"])
        bad = [x for x in r["runs"] if x.get("unreadable")]
        self.assertEqual(len(bad), 1); self.assertFalse(bad[0]["evidence_complete"])
        (runs / "run-19700101T000000Z-broken.open.json").unlink()

    def test_no_temporary_files_are_listed(self):
        H._WB["impl"] = None
        self.assertEqual([x for x in call("GET", "runs")["runs"] if ".tmp" in x["run_id"]], [])

    def test_refused_apply_does_not_seal_the_run_as_replaced(self):
        armed()
        self.assertEqual(call("POST", "apply", {"candidate_id": "ref-RX04", "bind_s": 10})["final"], "effective")
        rid = call("POST", "experiment/start", {"candidate_id": "ref-RX04", "authorization_text": W.PLACEHOLDER_SENTENCE.format(cid="ref-RX04")})["run_id"]
        tx = call("POST", "apply", {"candidate_id": "ref-RX01"})
        self.assertEqual(tx["error"]["code"], "BIND_ACTIVE")
        open_ = [x for x in call("GET", "runs")["runs"] if x["run_id"] == rid][0]
        self.assertFalse(open_["sealed"]); self.assertTrue(open_["open"])
        call("POST", "experiment/stop", {"run_id": rid})
        rec = call("GET", "evidence/" + rid)["run"]
        self.assertNotIn("REPLACED", rec["stop_reason"] or "")


if __name__ == "__main__":
    unittest.main()
