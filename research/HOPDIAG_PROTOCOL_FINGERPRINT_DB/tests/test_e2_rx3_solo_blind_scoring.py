"""Unit tests for E2_RX3_SOLO blind scoring, Amendment 4 posteriors/EIG, and prior file preservation."""

from __future__ import annotations

import csv
import hashlib
import json
import math
import sys
import unittest
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from hopdiag_fingerprints.decoders.cc2500_fec import (
    decode_cc2500_fec_interleaved,
    encode_cc2500_fec_interleaved,
)

SYNC_5B = bytes.fromhex("E6E7E7E7E7")
MD_DIR = ROOT / "multi_device_discovery"
AMEND4_MD = MD_DIR / "E2_RX3_SOLO_BLIND_SCORING_AND_AMENDMENT4.md"
AMEND4_CSV = MD_DIR / "AMENDMENT_20261218_V4_POSTERIOR_AND_EIG.csv"
VERIFY4_JSON = ROOT / "validation" / "e2_rx3_solo_blind_verification.json"
FROZEN3_JSON = ROOT / "validation" / "tx3_opid_and_frozen_rx3_prediction.json"
VECTORS = ROOT / "validation" / "implementation_test_vectors.json"

VECTORS_SHA256 = "f97d0a22898fd263e0406dec98b9622583c9dafd51d36997857af524fce52d1d"
FROZEN_BUNDLE_SHA256 = "9902f33b593209fa49bfba7d228eb579fc31300d9b8c94597cb52c5d677bf0a1"
FROZEN3_FILE_SHA256 = "fabd1b17c2a41713f04285f0c72157af534c2a4353a389b102051c592e5b3de6"

PRESERVED_FILES = (
    MD_DIR / "MULTI_DEVICE_DISCOVERY_PLAN.md",
    MD_DIR / "COMPETING_HYPOTHESES.csv",
    MD_DIR / "MINIMUM_CAPTURE_SEQUENCE.md",
    MD_DIR / "ADAPTIVE_EXPERIMENT_DECISION_TREE.md",
    MD_DIR / "EXPECTED_INFORMATION_GAIN.csv",
    MD_DIR / "HELD_OUT_VALIDATION_PREREGISTRATION.md",
    MD_DIR / "MULTI_DEVICE_HOPDIAG_SPEC.md",
    MD_DIR / "OPERATOR_QUICK_START.md",
    MD_DIR / "AMENDMENT_20261218_TX2_RX2_BEACON.md",
    MD_DIR / "AMENDMENT_20261218_POSTERIOR_AND_EIG.csv",
    MD_DIR / "AMENDMENT_20261218_RX_ISOLATION_AND_CHECKSUM.md",
    MD_DIR / "AMENDMENT_20261218_V2_POSTERIOR_AND_EIG.csv",
    MD_DIR / "AMENDMENT_20261218_TX3_OPID_AND_FROZEN_RX3.md",
    MD_DIR / "AMENDMENT_20261218_V3_POSTERIOR_AND_EIG.csv",
    ROOT / "validation" / "tx2_rx2_beacon_verification.json",
    ROOT / "validation" / "rx_id_isolation_verification.json",
    FROZEN3_JSON,
)


def _shannon_h(probs: list[float]) -> float:
    return -sum(p * math.log2(p) for p in probs if p > 0)


class TestE2Rx3SoloBlindScoring(unittest.TestCase):
    def test_prior_preregistrations_amendments_and_frozen_bundle_preserved(self) -> None:
        self.assertEqual(hashlib.sha256(VECTORS.read_bytes()).hexdigest(), VECTORS_SHA256)
        self.assertEqual(hashlib.sha256(FROZEN3_JSON.read_bytes()).hexdigest(), FROZEN3_FILE_SHA256)
        for p in PRESERVED_FILES:
            self.assertTrue(p.is_file(), f"Missing preserved file: {p}")
        self.assertTrue(AMEND4_MD.is_file())
        self.assertTrue(AMEND4_CSV.is_file())
        self.assertTrue(VERIFY4_JSON.is_file())

    def test_frozen_bundle_sha256_and_blind_scorecard_pass(self) -> None:
        frozen = json.loads(FROZEN3_JSON.read_text(encoding="utf-8"))
        canonical = json.dumps(
            frozen["frozen_rx3_prediction_bundle"], sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        self.assertEqual(hashlib.sha256(canonical).hexdigest(), FROZEN_BUNDLE_SHA256)

        v4 = json.loads(VERIFY4_JSON.read_text(encoding="utf-8"))
        self.assertEqual(v4["frozen_prediction_reference"]["prediction_bundle_sha256_verified"], FROZEN_BUNDLE_SHA256)
        self.assertTrue(v4["frozen_prediction_reference"]["sha256_match"])
        self.assertEqual(v4["blind_scorecard"]["headline_result"], "PASS")
        self.assertEqual(v4["blind_scorecard"]["winning_model"], "bytewise_add_mod256")
        for crit, outcome in v4["blind_scorecard"]["primary_criteria"].items():
            self.assertEqual(outcome, "PASS", f"Criterion failed: {crit}")

        scores = v4["blind_scorecard"]["all_model_scores"]
        self.assertEqual(scores["bytewise_add_mod256"]["overall_result"], "PASS")
        for loser in ("carry24_big_endian", "carry24_little_endian", "bytewise_xor", "rx_only_identity"):
            self.assertEqual(scores[loser]["overall_result"], "FAIL")

        self.assertTrue(v4["held_out_status"]["rx3_inspected"])
        self.assertFalse(v4["held_out_status"]["tx4_rx4_inspected"])
        self.assertFalse(v4["held_out_status"]["predictions_frozen_for_tx4_rx4"])

    def test_verified_rx3_vector_reencodes_bit_exact_and_matches_op_id(self) -> None:
        v4 = json.loads(VERIFY4_JSON.read_text(encoding="utf-8"))
        vec = v4["decode_summary"]["verified_rx3_vector"]
        pt = bytes.fromhex(vec["plaintext_15b_hex"])
        self.assertEqual(len(pt), 15)
        self.assertEqual(pt[:3], bytes.fromhex("20CADE"))
        self.assertEqual(pt[3:6].hex().upper(), "FDB451")
        self.assertEqual(pt[6], sum(pt[1:6]) & 0xFF)
        self.assertEqual(pt[6], 0xAA)
        self.assertEqual(pt[13:15].hex().upper(), "9826")

        coded = encode_cc2500_fec_interleaved(pt[:13], sync_prefix=SYNC_5B)
        self.assertEqual(coded.hex().upper(), vec["coded_30b_e7_aligned_hex"])
        dec = decode_cc2500_fec_interleaved(coded, sync_prefix=SYNC_5B)
        self.assertIsNotNone(dec)
        self.assertTrue(dec.crc_ok)
        self.assertEqual(dec.viterbi_errors, 0)
        self.assertEqual(dec.plaintext, pt)

        tx3 = bytes.fromhex("1AFD28")
        rx3 = bytes.fromhex("FDB451")
        op3 = bytes.fromhex("17B179")
        self.assertEqual(bytes((a + b) & 0xFF for a, b in zip(tx3, rx3)), op3)

    def test_amendment4_posteriors_and_eig_math_exact(self) -> None:
        post_by_domain: dict[str, dict[str, float]] = defaultdict(dict)
        eig_rows: dict[str, dict[str, str]] = {}

        with AMEND4_CSV.open(newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if row["record_type"] == "POSTERIOR":
                    post_by_domain[row["domain_or_status"]][row["id"]] = float(row["posterior_or_cond_eig_bits"])
                elif row["record_type"] == "EIG":
                    eig_rows[row["id"]] = row

        self.assertEqual(len(post_by_domain), 8)
        for dom, hyps in post_by_domain.items():
            self.assertAlmostEqual(sum(hyps.values()), 1.0, places=5, msg=f"Domain {dom} sum != 1")

        op = post_by_domain["OP_ID"]
        self.assertGreater(op["H_OPID_BYTEWISE_ADD"], 0.998)
        for falsified_h in (
            "H_OPID_TX_ONLY_DERIVED",
            "H_OPID_RX_ONLY_DERIVED",
            "H_OPID_RANDOM_PER_BIND",
            "H_OPID_CARRY24_VARIANT",
        ):
            self.assertEqual(op[falsified_h], 0.0)

        tx = post_by_domain["TX_ID"]
        bb = post_by_domain["BIND_BEHAVIOR"]
        e6_expected = _shannon_h([
            tx["H_TXID_DYNAMIC_SESSION"],
            tx["H_TXID_UNIQUE_STABLE"] + tx["H_TXID_SEQUENTIAL_LOT"],
        ]) + _shannon_h([
            bb["H_BIND_OPEN_CROSSPAIR_VOLATILE"],
            bb["H_BIND_RETAINED_WITH_FALLBACK"] + bb["H_BIND_FACTORY_LOCKED"],
        ])
        e6 = eig_rows["E6_TX2_RESTART"]
        self.assertEqual(e6["domain_or_status"], "ESSENTIAL_NEXT")
        self.assertAlmostEqual(float(e6["posterior_or_cond_eig_bits"]), e6_expected, places=3)

        e7_expected = (
            _shannon_h(list(post_by_domain["OP_ID"].values()))
            + _shannon_h(list(post_by_domain["FREQ_TABLE"].values()))
            + _shannon_h([
                bb["H_BIND_FACTORY_LOCKED"],
                bb["H_BIND_OPEN_CROSSPAIR_VOLATILE"] + bb["H_BIND_RETAINED_WITH_FALLBACK"],
            ])
            + _shannon_h(list(post_by_domain["TIMING"].values()))
            + _shannon_h(list(post_by_domain["ENCODING"].values()))
        )
        e7 = eig_rows["E7_PAIR_TX2_RX2"]
        self.assertAlmostEqual(float(e7["posterior_or_cond_eig_bits"]), e7_expected, places=3)
        self.assertGreater(float(e6["cond_eig_per_min"]), float(e7["cond_eig_per_min"]))

        for sat_id in (
            "E1_RX2_SOLO",
            "E2_RX3_SOLO",
            "E3_RX2_POWERCYCLE",
            "E4_TX2_SOLO",
            "E5_TX3_SOLO",
            "E8_PAIR_TX3_RX3",
        ):
            self.assertEqual(eig_rows[sat_id]["domain_or_status"], "SATISFIED")
            self.assertEqual(float(eig_rows[sat_id]["posterior_or_cond_eig_bits"]), 0.0)


if __name__ == "__main__":
    unittest.main()
