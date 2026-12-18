"""Validate the cumulative RF-schedule results and confirm implementation vectors are intact."""

import hashlib
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "validation" / "cumulative_rf_schedule_results.json"
VECTORS = ROOT / "validation" / "implementation_test_vectors.json"
VECTORS_SHA256 = "f97d0a22898fd263e0406dec98b9622583c9dafd51d36997857af524fce52d1d"


class TestCumulativeRfSchedule(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.data = json.loads(RESULTS.read_text(encoding="utf-8"))

    def test_implementation_vectors_byte_identical(self) -> None:
        self.assertEqual(hashlib.sha256(VECTORS.read_bytes()).hexdigest(), VECTORS_SHA256)
        vectors = json.loads(VECTORS.read_text(encoding="utf-8"))
        self.assertEqual(len(vectors["test_vectors"]), 8)

    def test_dedup_totals(self) -> None:
        d = self.data["deduplicated_totals"]
        self.assertEqual(d["rxraw_segments"], 17)
        self.assertEqual(d["raw_packets"], 28999)
        self.assertEqual(d["dual_crc_valid"], 25933)
        segs = self.data["segments"]
        self.assertEqual(len(segs), 17)
        self.assertEqual(sum(s["raw_packets"] for s in segs), 28999)
        self.assertEqual(sum(s["dual_crc_valid"] for s in segs), 25933)

    def test_class_counts_consistent(self) -> None:
        for s in self.data["segments"]:
            if s["dual_crc_valid"]:
                total = s["class_A_dup_present"] + s["class_B_dup_absent"] + s["class_marginal"]
                self.assertEqual(total, s["dual_crc_valid"], s["segment"])

    def test_timing_origin_unresolved_and_configurable(self) -> None:
        tu = self.data["timing_uncertainty"]
        self.assertEqual(tu["status"], "UNRESOLVED")
        self.assertTrue(tu["candidate_receiver_artifact_explanations"])
        self.assertTrue(tu["candidate_transmitter_explanations"])
        self.assertIn("host-configurable", tu["implementation_guidance"])
        self.assertTrue(self.data["hypothesis_assessment"]["mode_A_mode_B_origin"].startswith("UNRESOLVED"))

    def test_plan_and_predictions(self) -> None:
        self.assertIn("ON / OFF / ON", self.data["controlled_measurement_plan"]["priority_1"]["name"])
        self.assertIn("CH50", self.data["controlled_measurement_plan"]["priority_2"]["procedure"])
        mechs = {p["mechanism"] for p in self.data["preregistered_predictions"]}
        self.assertEqual(len(mechs), 4)
        for prefix in ("M1_", "M2_", "M3_", "M4_"):
            self.assertTrue(any(m.startswith(prefix) for m in mechs), prefix)


if __name__ == "__main__":
    unittest.main()
