"""Unit tests for the deterministic similarity engine (including non-forcing and missing-evidence neutrality)."""

from __future__ import annotations

import unittest

from hopdiag_fingerprints.api import load_database, propose_next_acquisition, query_similarity
from hopdiag_fingerprints.schema import UnknownCaptureObservation


class TestSimilarityEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = load_database()

    def test_missing_evidence_is_never_a_contradiction(self) -> None:
        obs = UnknownCaptureObservation(capture_id="PARTIAL_ONLY", bitrate_kbps=250.0)
        rep = query_similarity(obs, db=self.db, top_k=5)
        top = rep["ranked_protocol_candidates"][0]
        self.assertEqual(top["contradiction_count"], 0)
        self.assertGreater(top["missing_count"], 0)

    def test_exact_known_protocol_match(self) -> None:
        obs = UnknownCaptureObservation(
            capture_id="KNOWN_FQ777_SYNTH",
            startup_freqs_mhz=[2452.0],
            operational_freqs_mhz=[2407.0, 2438.0],
            bitrate_kbps=250.0,
            modulation="GFSK",
            operational_period_us=2000.0,
            raw_prefix_hex="67 E7 E7 E7 E7",
            packet_len_bytes=8,
            detected_framing="SSV7241",
        )
        rep = query_similarity(obs, db=self.db, top_k=5)
        self.assertEqual(rep["classification"], "KNOWN_PROTOCOL_MATCH")
        self.assertEqual(rep["ranked_protocol_candidates"][0]["protocol_macro"], "PROTO_FQ777")
        self.assertEqual(rep["ranked_protocol_candidates"][0]["contradiction_count"], 0)

    def test_unknown_physical_layer_never_forces_match(self) -> None:
        obs = UnknownCaptureObservation(
            capture_id="ALIEN_PHY",
            startup_freqs_mhz=[2489.0],
            operational_freqs_mhz=[2491.0],
            bitrate_kbps=137.5,
            modulation="EXOTIC_OQPSK",
            operational_period_us=77777.0,
            packet_len_bytes=99,
            raw_prefix_hex="DE AD BE EF 01",
            detected_framing="UNKNOWN_CUSTOM_PHY",
        )
        rep = query_similarity(obs, db=self.db, top_k=5)
        self.assertEqual(rep["classification"], "UNKNOWN_PHYSICAL_LAYER")
        nxt = propose_next_acquisition(obs, db=self.db)
        self.assertIn("action", nxt)
        self.assertIn("rationale", nxt)


if __name__ == "__main__":
    unittest.main()
