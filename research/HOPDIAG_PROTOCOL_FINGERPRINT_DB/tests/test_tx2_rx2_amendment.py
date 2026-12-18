"""Unit tests for AMENDMENT_20261218_TX2_RX2_BEACON verification, posteriors, and conditional EIG."""

from __future__ import annotations

import csv
import hashlib
import json
import math
import unittest
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MD_DIR = ROOT / "multi_device_discovery"
AMEND_MD = MD_DIR / "AMENDMENT_20261218_TX2_RX2_BEACON.md"
AMEND_CSV = MD_DIR / "AMENDMENT_20261218_POSTERIOR_AND_EIG.csv"
VERIFY_JSON = ROOT / "validation" / "tx2_rx2_beacon_verification.json"
VECTORS = ROOT / "validation" / "implementation_test_vectors.json"
VECTORS_SHA256 = "f97d0a22898fd263e0406dec98b9622583c9dafd51d36997857af524fce52d1d"

ORIGINAL_PREREG_FILES = (
    MD_DIR / "MULTI_DEVICE_DISCOVERY_PLAN.md",
    MD_DIR / "COMPETING_HYPOTHESES.csv",
    MD_DIR / "MINIMUM_CAPTURE_SEQUENCE.md",
    MD_DIR / "ADAPTIVE_EXPERIMENT_DECISION_TREE.md",
    MD_DIR / "EXPECTED_INFORMATION_GAIN.csv",
    MD_DIR / "HELD_OUT_VALIDATION_PREREGISTRATION.md",
    MD_DIR / "MULTI_DEVICE_HOPDIAG_SPEC.md",
    MD_DIR / "OPERATOR_QUICK_START.md",
)


def _shannon_h(probs: list[float]) -> float:
    return -sum(p * math.log2(p) for p in probs if p > 0)


class TestTx2Rx2Amendment(unittest.TestCase):
    def test_original_preregistration_and_vectors_preserved(self) -> None:
        self.assertEqual(hashlib.sha256(VECTORS.read_bytes()).hexdigest(), VECTORS_SHA256)
        for p in ORIGINAL_PREREG_FILES:
            self.assertTrue(p.is_file(), f"Missing original preregistration file: {p}")
        self.assertTrue(AMEND_MD.is_file())
        self.assertTrue(AMEND_CSV.is_file())
        self.assertTrue(VERIFY_JSON.is_file())

    def test_verification_json_internal_consistency_and_heldout_seal(self) -> None:
        data = json.loads(VERIFY_JSON.read_text(encoding="utf-8"))
        self.assertEqual(data["amendment_id"], "AMENDMENT_20261218_TX2_RX2_BEACON")
        self.assertEqual(data["capture_archive"]["nested_zip_count"], 0)
        self.assertEqual(data["capture_archive"]["duplicate_entry_groups"], [])
        self.assertEqual(data["totals"]["raw_packets"], 7490)
        self.assertEqual(data["totals"]["outer_crc_valid"], 7242)
        self.assertEqual(data["totals"]["operational_packets_measured"], 0)
        self.assertEqual(
            data["totals"]["tx_origin_valid"] + data["totals"]["rx_origin_valid"],
            data["totals"]["outer_crc_valid"],
        )

        # Verify TX2 / RX2 decoded identities and relative offsets
        tx2 = data["verified_identities_and_frames"]["tx2"]
        rx2 = data["verified_identities_and_frames"]["rx2"]
        self.assertEqual(tx2["tx_id_hex"], "43446B")
        self.assertEqual(tx2["advertised_channels"], [51, 54, 76, 80])
        self.assertEqual(tx2["relative_offsets"], [0, 3, 25, 29])
        self.assertEqual(tx2["true_channel"], 50)
        self.assertTrue(tx2["inner_modbus_crc_ok_all"])
        self.assertEqual(rx2["rx_id_hex"], "63E1E7")
        self.assertTrue(rx2["byte_identical_to_rx1"])
        self.assertEqual(rx2["true_channel"], 51)
        self.assertFalse(rx2["inner_modbus_crc_present"])

        # Held-out TX4/RX4 must remain strictly uninspected
        self.assertFalse(data["held_out_status"]["tx4_rx4_inspected"])
        self.assertFalse(data["held_out_status"]["predictions_frozen_for_tx4_rx4"])

    def test_frozen_tx2_rx2_op_id_predictions_distinct_and_exact(self) -> None:
        data = json.loads(VERIFY_JSON.read_text(encoding="utf-8"))
        preds = data["frozen_predictions_tx2_rx2_operational"]["op_id_predictions"]
        tx = bytes.fromhex("43446B")
        rx = bytes.fromhex("63E1E7")

        # Byte 1 (0x44+0xE1=0x125) and Byte 2 (0x6B+0xE7=0x152) both carry
        self.assertGreater(tx[1] + rx[1], 0xFF)
        self.assertGreater(tx[2] + rx[2], 0xFF)

        self.assertEqual(preds["bytewise_add_mod256"], "A62552")
        self.assertEqual(preds["tx_plus_const_63E1E7_mod256"], "A62552")
        self.assertEqual(preds["carry24_big_endian"], "A72652")
        self.assertEqual(preds["carry24_little_endian"], "A62553")
        self.assertEqual(preds["bytewise_xor"], "20A58C")
        self.assertEqual(preds["tx_only_identity"], "43446B")
        self.assertEqual(preds["rx_only_identity"], "63E1E7")
        self.assertEqual(preds["rx_only_unit1_constant"], "85C53D")

        # All 7 distinct structural classes produce 7 distinct 24-bit IDs
        distinct_models = [
            preds["bytewise_add_mod256"],
            preds["carry24_big_endian"],
            preds["carry24_little_endian"],
            preds["bytewise_xor"],
            preds["tx_only_identity"],
            preds["rx_only_identity"],
            preds["rx_only_unit1_constant"],
        ]
        self.assertEqual(len(set(distinct_models)), 7)

    def test_conditional_posteriors_and_eig_math_exact(self) -> None:
        post_by_domain: dict[str, dict[str, float]] = defaultdict(dict)
        eig_rows: dict[str, dict[str, str]] = {}

        with AMEND_CSV.open(newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if row["record_type"] == "POSTERIOR":
                    post_by_domain[row["domain_or_status"]][row["id"]] = float(row["posterior_or_cond_eig_bits"])
                elif row["record_type"] == "EIG":
                    eig_rows[row["id"]] = row

        # All 8 domains present and normalized to 1.0000
        self.assertEqual(len(post_by_domain), 8)
        for dom, hyps in post_by_domain.items():
            self.assertAlmostEqual(sum(hyps.values()), 1.0, places=5, msg=f"Domain {dom} posteriors do not sum to 1")

        # Falsified hypotheses must have exact 0.0 posterior
        for falsified in (
            ("TX_ID", "H_TXID_FIXED_GLOBAL"),
            ("RX_ID", "H_RXID_UNIQUE_STABLE"),
            ("RX_ID", "H_RXID_DYNAMIC_SESSION"),
            ("FREQ_TABLE", "H_FREQ_UNIVERSAL_TABLE"),
            ("FREQ_TABLE", "H_FREQ_PRIMARY_VARIES_TABLE_FIXED"),
            ("SPLIT_BIND", "H_SPLIT_UNIT1_ANOMALY"),
            ("BIND_BEHAVIOR", "H_BIND_TX_INITIATED_ONLY"),
            ("ENCODING", "H_ENC_UNIT_SPECIFIC_SYNC_OR_WHITENING"),
        ):
            self.assertEqual(post_by_domain[falsified[0]][falsified[1]], 0.0)

        # Verify E7_PAIR_TX2_RX2 is ESSENTIAL_NEXT with highest total EIG and exact Shannon sum
        e7 = eig_rows["E7_PAIR_TX2_RX2"]
        self.assertEqual(e7["domain_or_status"], "ESSENTIAL_NEXT")
        e7_op = _shannon_h([
            post_by_domain["OP_ID"]["H_OPID_BYTEWISE_ADD"] + post_by_domain["OP_ID"]["H_OPID_TX_ONLY_DERIVED"],
            post_by_domain["OP_ID"]["H_OPID_CARRY24_VARIANT"],
            post_by_domain["OP_ID"]["H_OPID_RX_ONLY_DERIVED"],
            post_by_domain["OP_ID"]["H_OPID_NONLINEAR_HASH_OR_LUT"] + post_by_domain["OP_ID"]["H_OPID_RANDOM_PER_BIND"],
        ])
        e7_freq = _shannon_h(list(post_by_domain["FREQ_TABLE"].values()))
        e7_time = _shannon_h(list(post_by_domain["TIMING"].values()))
        e7_enc = _shannon_h(list(post_by_domain["ENCODING"].values()))
        self.assertAlmostEqual(float(e7["posterior_or_cond_eig_bits"]), e7_op + e7_freq + e7_time + e7_enc, places=3)

        # Verify E9_CROSSPAIR_TX2_RX3 downgraded and EIG collapsed > 80%
        e9 = eig_rows["E9_CROSSPAIR_TX2_RX3"]
        self.assertEqual(e9["domain_or_status"], "DOWNGRADED_CONDITIONAL")
        self.assertLess(float(e9["posterior_or_cond_eig_bits"]), 0.20 * float(e9["prior_or_orig_eig_bits"]))

        # Verify E3_RX2_POWERCYCLE eliminated with 0.0 EIG
        self.assertEqual(eig_rows["E3_RX2_POWERCYCLE"]["domain_or_status"], "ELIMINATED")
        self.assertEqual(float(eig_rows["E3_RX2_POWERCYCLE"]["posterior_or_cond_eig_bits"]), 0.0)


if __name__ == "__main__":
    unittest.main()
