"""Unit tests for the deterministic MultiProtocol fingerprint extractor."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

from hopdiag_fingerprints.api import load_database, regenerate_database
from hopdiag_fingerprints.schema import VALID_FEATURE_STATUSES

UPSTREAM_DIR = Path(os.environ.get("MPM_UPSTREAM_DIR", "")) if os.environ.get("MPM_UPSTREAM_DIR") else None


class TestExtractor(unittest.TestCase):
    def test_loaded_database_covers_all_four_chipsets_and_provenance(self) -> None:
        db = load_database()
        meta = db["metadata"]
        self.assertGreaterEqual(meta["protocol_count"], 100)
        self.assertGreaterEqual(meta["subtype_record_count"], 250)
        chips = meta["protocols_by_rf_chipset"]
        for expected in ("NRF24L01", "CC2500", "A7105", "CYRF6936"):
            self.assertIn(expected, chips)
            self.assertGreater(chips[expected], 0)

        for proto in db["protocols"]:
            for fname, fobj in proto["features"].items():
                self.assertIn(fobj["status"], VALID_FEATURE_STATUSES, f"{proto['protocol_macro']}.{fname}")
                self.assertTrue(len(fobj["provenance"]) >= 1, f"{proto['protocol_macro']}.{fname} missing provenance")
                p0 = fobj["provenance"][0]
                self.assertEqual(len(p0["commit"]), 40)
                self.assertTrue(p0["file"].startswith("Multiprotocol/"))
                self.assertIsInstance(p0["line"], int)

    def test_fq777_and_sgf22_spot_checks(self) -> None:
        db = load_database()
        by_macro = {p["protocol_macro"]: p for p in db["protocols"]}
        fq = by_macro["PROTO_FQ777"]
        self.assertIn("SSV7241", fq["features"]["emulated_chipset"]["value"])
        self.assertIn(250.0, fq["features"]["modulation_phy"]["value"]["bitrates_kbps"])
        self.assertIn(2452, fq["features"]["frequency_hopping"]["value"]["freqs_mhz"])
        self.assertEqual(fq["subtype_names"], ["124", "XBM37"])

        sgf = by_macro["PROTO_SGF22"]
        self.assertIn("XN297L_ENHANCED", sgf["features"]["emulated_chipset"]["value"])

    @unittest.skipUnless(UPSTREAM_DIR is not None and UPSTREAM_DIR.is_dir(), "MPM_UPSTREAM_DIR not set")
    def test_deterministic_regeneration_byte_identical(self) -> None:
        db_disk = load_database()
        with tempfile.TemporaryDirectory() as td:
            db_regen = regenerate_database(UPSTREAM_DIR, out_dir=Path(td))
            self.assertEqual(
                json.dumps(db_disk, sort_keys=True),
                json.dumps(db_regen, sort_keys=True),
            )


if __name__ == "__main__":
    unittest.main()
