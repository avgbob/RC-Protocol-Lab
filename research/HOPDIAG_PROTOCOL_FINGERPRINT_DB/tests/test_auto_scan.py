"""Unit tests for the AUTO_SCAN_01 validation pipeline and drop-in log parser."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from hopdiag_fingerprints.api import load_database
from hopdiag_fingerprints.auto_scan_validator import (
    analyze_prefix_bit_alignments,
    parse_auto_scan_log_dir,
    validate_auto_scan,
)
from hopdiag_fingerprints.schema import DERIVED, INFERRED, MEASURED, UNRESOLVED


class TestAutoScanValidation(unittest.TestCase):
    def test_prefix_cd_cf_cf_cf_cf_alignment_math(self) -> None:
        pa = analyze_prefix_bit_alignments("CD CF CF CF CF")
        self.assertEqual(pa["prepend_0_shift_right_1_hex"], "66E7E7E7E7")
        self.assertEqual(pa["prepend_1_shift_right_1_hex"], "E6E7E7E7E7")
        self.assertEqual(pa["fq777_bind_addr_air_hex"], "67E7E7E7E7")
        self.assertEqual(pa["hamming_dist_prepend0_vs_fq777_air"], 1)
        self.assertTrue(any(h["repeating_byte_hex"] == "CF" for h in pa["repeating_alignments"]))

    def test_validation_does_not_force_exact_match_and_separates_epistemic_levels(self) -> None:
        db = load_database()
        res = validate_auto_scan(db, log_dir=Path("/nonexistent/auto_scan_dir"))
        self.assertFalse(res["raw_log_ingestion"]["raw_logs_present"])
        self.assertEqual(res["raw_log_ingestion"]["parsed_packets_hex"], [])
        self.assertNotEqual(res["similarity_report"]["classification"], "KNOWN_PROTOCOL_MATCH")
        statuses = {item["status"] for item in res["epistemic_ledger"]}
        self.assertEqual(statuses, {MEASURED, DERIVED, INFERRED, UNRESOLVED})

    def test_drop_in_log_parser(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "AUTO_SCAN_01(10).log"
            p.write_text("CH=52 PKT: CD CF CF CF CF 11 22 33 44 55\n", encoding="utf-8")
            parsed = parse_auto_scan_log_dir(Path(td))
            self.assertTrue(parsed["raw_logs_present"])
            self.assertEqual(parsed["files_found"], ["AUTO_SCAN_01(10).log"])
            self.assertEqual(parsed["parsed_packets_hex"], ["CDCFCFCFCF1122334455"])


if __name__ == "__main__":
    unittest.main()
