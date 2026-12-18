"""Unit tests for AMENDMENT_20261218_TX3_OPID_AND_FROZEN_RX3 verification, frozen RX3 predictions, and EIG."""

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
from multi_device_discovery.tools.multi_device_analyzer import crc16_modbus

SYNC_5B = bytes.fromhex("E6E7E7E7E7")
MD_DIR = ROOT / "multi_device_discovery"
AMEND3_MD = MD_DIR / "AMENDMENT_20261218_TX3_OPID_AND_FROZEN_RX3.md"
AMEND3_CSV = MD_DIR / "AMENDMENT_20261218_V3_POSTERIOR_AND_EIG.csv"
VERIFY3_JSON = ROOT / "validation" / "tx3_opid_and_frozen_rx3_prediction.json"
VECTORS = ROOT / "validation" / "implementation_test_vectors.json"
VECTORS_SHA256 = "f97d0a22898fd263e0406dec98b9622583c9dafd51d36997857af524fce52d1d"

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
    ROOT / "validation" / "tx2_rx2_beacon_verification.json",
    ROOT / "validation" / "rx_id_isolation_verification.json",
)


def _shannon_h(probs: list[float]) -> float:
    return -sum(p * math.log2(p) for p in probs if p > 0)


class TestTx3OpIdAndFrozenRx3(unittest.TestCase):
    def test_prior_preregistrations_and_vectors_preserved(self) -> None:
        self.assertEqual(hashlib.sha256(VECTORS.read_bytes()).hexdigest(), VECTORS_SHA256)
        for p in PRESERVED_FILES:
            self.assertTrue(p.is_file(), f"Missing preserved file: {p}")
        self.assertTrue(AMEND3_MD.is_file())
        self.assertTrue(AMEND3_CSV.is_file())
        self.assertTrue(VERIFY3_JSON.is_file())

    def test_frozen_rx3_bundle_hash_and_seals(self) -> None:
        data = json.loads(VERIFY3_JSON.read_text(encoding="utf-8"))
        self.assertEqual(data["amendment_id"], "AMENDMENT_20261218_TX3_OPID_AND_FROZEN_RX3")
        self.assertEqual(data["capture_archive"]["nested_zip_count"], 0)
        self.assertEqual(data["capture_archive"]["duplicate_entry_groups"], [])
        self.assertFalse(data["held_out_status"]["rx3_inspected"])
        self.assertTrue(data["held_out_status"]["rx3_predictions_frozen"])
        self.assertFalse(data["held_out_status"]["tx4_rx4_inspected"])
        self.assertFalse(data["held_out_status"]["predictions_frozen_for_tx4_rx4"])

        canonical = json.dumps(
            data["frozen_rx3_prediction_bundle"], sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        self.assertEqual(hashlib.sha256(canonical).hexdigest(), data["prediction_bundle_sha256"])

    def test_frozen_rx3_predictions_math_checksum_and_cc2500_roundtrip(self) -> None:
        data = json.loads(VERIFY3_JSON.read_text(encoding="utf-8"))
        comp = data["frozen_rx3_prediction_bundle"]["competing_model_predictions"]
        tx3 = bytes.fromhex("1AFD28")
        op3 = bytes.fromhex("17B179")

        self.assertEqual(comp["bytewise_add_mod256"]["rx3_id_hex"], "FDB451")
        self.assertEqual(comp["bytewise_add_mod256"]["conditional_byte6_checksum_hex"], "AA")
        self.assertEqual(comp["bytewise_add_mod256"]["plaintext_15b_hex"], "20CADEFDB451AA0000000000009826")
        self.assertEqual(comp["carry24_big_endian"]["rx3_id_hex"], "FCB451")
        self.assertEqual(comp["carry24_big_endian"]["conditional_byte6_checksum_hex"], "A9")
        self.assertEqual(comp["carry24_little_endian"]["rx3_id_hex"], "FDB350")
        self.assertEqual(comp["carry24_little_endian"]["conditional_byte6_checksum_hex"], "A8")
        self.assertEqual(comp["bytewise_xor"]["rx3_id_hex"], "0D4C51")
        self.assertEqual(comp["bytewise_xor"]["conditional_byte6_checksum_hex"], "52")
        self.assertEqual(comp["rx_only_identity"]["rx3_id_hex"], "17B179")
        self.assertEqual(comp["rx_only_identity"]["conditional_byte6_checksum_hex"], "E9")

        self.assertEqual(len({v["rx3_id_hex"] for v in comp.values()}), 5)

        rx3_bw = bytes.fromhex(comp["bytewise_add_mod256"]["rx3_id_hex"])
        self.assertEqual(bytes((a + b) & 0xFF for a, b in zip(tx3, rx3_bw)), op3)

        for mname, pred in comp.items():
            pt = bytes.fromhex(pred["plaintext_15b_hex"])
            self.assertEqual(sum(pt[1:6]) & 0xFF, pt[6], f"b6 mismatch for {mname}")
            coded = encode_cc2500_fec_interleaved(pt[:13], sync_prefix=SYNC_5B)
            self.assertEqual(coded.hex().upper(), pred["coded_30b_e7_aligned_hex"])
            dec = decode_cc2500_fec_interleaved(coded, sync_prefix=SYNC_5B)
            self.assertIsNotNone(dec)
            self.assertTrue(dec.crc_ok)
            self.assertEqual(dec.viterbi_errors, 0)
            self.assertEqual(dec.plaintext, pt)

    def test_verified_a017_a022_a023_vectors_roundtrip(self) -> None:
        data = json.loads(VERIFY3_JSON.read_text(encoding="utf-8"))
        for key, rec in data["verified_acquisitions"].items():
            pt = bytes.fromhex(rec["plaintext_15b_hex"])
            self.assertEqual(crc16_modbus(pt[5:12]), (pt[1] << 8) | pt[12], f"inner CRC fail {key}")
            coded = encode_cc2500_fec_interleaved(pt[:13], sync_prefix=SYNC_5B)
            self.assertEqual(coded.hex().upper(), rec["coded_30b_e7_aligned_hex"])
            dec = decode_cc2500_fec_interleaved(coded, sync_prefix=SYNC_5B)
            self.assertIsNotNone(dec)
            self.assertTrue(dec.crc_ok)
            self.assertEqual(dec.viterbi_errors, 0)
            self.assertEqual(dec.plaintext, pt)

    def test_amendment3_posteriors_and_eig_math_exact(self) -> None:
        post_by_domain: dict[str, dict[str, float]] = defaultdict(dict)
        eig_rows: dict[str, dict[str, str]] = {}

        with AMEND3_CSV.open(newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if row["record_type"] == "POSTERIOR":
                    post_by_domain[row["domain_or_status"]][row["id"]] = float(row["posterior_or_cond_eig_bits"])
                elif row["record_type"] == "EIG":
                    eig_rows[row["id"]] = row

        self.assertEqual(len(post_by_domain), 8)
        for dom, hyps in post_by_domain.items():
            self.assertAlmostEqual(sum(hyps.values()), 1.0, places=5, msg=f"Domain {dom} sum != 1")

        op = post_by_domain["OP_ID"]
        e2_op = _shannon_h([
            op["H_OPID_BYTEWISE_ADD"],
            op["H_OPID_CARRY24_VARIANT"],
            op["H_OPID_RX_ONLY_DERIVED"],
            op["H_OPID_NONLINEAR_HASH_OR_LUT"] + op["H_OPID_TX_ONLY_DERIVED"] + op["H_OPID_RANDOM_PER_BIND"],
        ])
        e2_expected = (
            e2_op
            + _shannon_h(list(post_by_domain["RX_ID"].values()))
            + _shannon_h(list(post_by_domain["SPLIT_BIND"].values()))
            + _shannon_h(list(post_by_domain["ENCODING"].values()))
        )
        e2 = eig_rows["E2_RX3_SOLO"]
        self.assertEqual(e2["domain_or_status"], "ESSENTIAL_NEXT")
        self.assertAlmostEqual(float(e2["posterior_or_cond_eig_bits"]), e2_expected, places=3)
        self.assertGreater(float(e2["cond_eig_per_min"]), float(eig_rows["E7_PAIR_TX2_RX2"]["cond_eig_per_min"]))

        for sat_id in ("E1_RX2_SOLO", "E3_RX2_POWERCYCLE", "E4_TX2_SOLO", "E5_TX3_SOLO", "E8_PAIR_TX3_RX3"):
            self.assertEqual(eig_rows[sat_id]["domain_or_status"], "SATISFIED")
            self.assertEqual(float(eig_rows[sat_id]["posterior_or_cond_eig_bits"]), 0.0)


if __name__ == "__main__":
    unittest.main()
