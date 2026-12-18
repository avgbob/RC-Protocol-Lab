"""Unit tests for AMENDMENT_20261218_RX_ISOLATION_AND_CHECKSUM verification, posteriors, and EIG."""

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
AMEND2_MD = MD_DIR / "AMENDMENT_20261218_RX_ISOLATION_AND_CHECKSUM.md"
AMEND2_CSV = MD_DIR / "AMENDMENT_20261218_V2_POSTERIOR_AND_EIG.csv"
VERIFY2_JSON = ROOT / "validation" / "rx_id_isolation_verification.json"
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
    ROOT / "validation" / "tx2_rx2_beacon_verification.json",
)


def _shannon_h(probs: list[float]) -> float:
    return -sum(p * math.log2(p) for p in probs if p > 0)


class TestRxIsolationAmendment(unittest.TestCase):
    def test_prior_preregistrations_and_vectors_preserved(self) -> None:
        self.assertEqual(hashlib.sha256(VECTORS.read_bytes()).hexdigest(), VECTORS_SHA256)
        for p in PRESERVED_FILES:
            self.assertTrue(p.is_file(), f"Missing preserved file: {p}")
        self.assertTrue(AMEND2_MD.is_file())
        self.assertTrue(AMEND2_CSV.is_file())
        self.assertTrue(VERIFY2_JSON.is_file())

    def test_isolation_verification_json_consistency_and_seals(self) -> None:
        data = json.loads(VERIFY2_JSON.read_text(encoding="utf-8"))
        self.assertEqual(data["amendment_id"], "AMENDMENT_20261218_RX_ISOLATION_AND_CHECKSUM")
        self.assertEqual(data["capture_archive"]["nested_zip_count"], 0)
        self.assertEqual(data["capture_archive"]["duplicate_entry_groups"], [])
        self.assertEqual(data["totals"]["raw_packets"], 7775)
        self.assertEqual(data["totals"]["outer_crc_valid"], 7775)
        self.assertEqual(data["totals"]["outer_crc_invalid"], 0)
        self.assertEqual(data["totals"]["inner_modbus_valid"], 0)

        a = data["verified_isolated_aircraft"]["aircraft_a_rx1"]
        b = data["verified_isolated_aircraft"]["aircraft_b_rx2"]
        neg = data["verified_isolated_aircraft"]["negative_control_baseline"]
        self.assertEqual(neg["raw_packets"], 0)
        self.assertEqual(a["rx_id_hex"], "63E1E7")
        self.assertEqual(a["byte6_hex"], "D3")
        self.assertEqual(a["outer_crc16_ccitt_hex"], "3EA0")
        self.assertTrue(a["power_cycle_persistent"])
        self.assertEqual(b["rx_id_hex"], "7825AB")
        self.assertEqual(b["byte6_hex"], "F0")
        self.assertEqual(b["outer_crc16_ccitt_hex"], "7C25")
        self.assertTrue(b["power_cycle_persistent"])

        self.assertFalse(data["held_out_status"]["tx4_rx4_inspected"])
        self.assertFalse(data["held_out_status"]["predictions_frozen_for_tx4_rx4"])
        self.assertFalse(data["held_out_status"]["rx3_inspected"])

    def test_byte6_additive_checksum_exact(self) -> None:
        pt_a = bytes.fromhex("20CADE63E1E7D30000000000003EA0")
        pt_b = bytes.fromhex("20CADE7825ABF00000000000007C25")
        self.assertEqual(sum(pt_a[1:6]) & 0xFF, pt_a[6])
        self.assertEqual(pt_a[6], 0xD3)
        self.assertEqual(sum(pt_b[1:6]) & 0xFF, pt_b[6])
        self.assertEqual(pt_b[6], 0xF0)
        self.assertNotEqual(sum(pt_a[0:6]) & 0xFF, pt_a[6])
        self.assertNotEqual(sum(pt_b[0:6]) & 0xFF, pt_b[6])
        self.assertNotEqual(sum(pt_a[3:6]) & 0xFF, pt_a[6])
        self.assertNotEqual(sum(pt_b[3:6]) & 0xFF, pt_b[6])

    def test_frozen_op_id_predictions_exact_and_distinct(self) -> None:
        data = json.loads(VERIFY2_JSON.read_text(encoding="utf-8"))
        p_b = data["frozen_predictions_next_acquisition_e7_pair_tx2_rx2"]["op_id_predictions"]
        p_a = data["frozen_predictions_next_acquisition_e7_pair_tx2_rx2"]["cross_pair_reference_tx2_rx1"]["op_id_predictions"]

        self.assertEqual(p_b["bytewise_add_mod256"], "BB6916")
        self.assertEqual(p_b["tx_plus_const_63E1E7_mod256"], "A62552")
        self.assertEqual(p_b["carry24_big_endian"], "BB6A16")
        self.assertEqual(p_b["bytewise_xor"], "3B61C0")
        self.assertEqual(p_b["tx_only_identity"], "43446B")
        self.assertEqual(p_b["rx_only_identity"], "7825AB")
        self.assertEqual(p_b["rx_only_unit1_constant"], "85C53D")
        self.assertEqual(
            len({
                p_b["bytewise_add_mod256"],
                p_b["tx_plus_const_63E1E7_mod256"],
                p_b["carry24_big_endian"],
                p_b["bytewise_xor"],
                p_b["tx_only_identity"],
                p_b["rx_only_identity"],
                p_b["rx_only_unit1_constant"],
            }),
            7,
        )

        self.assertEqual(p_a["bytewise_add_mod256"], "A62552")
        self.assertEqual(p_a["carry24_big_endian"], "A72652")
        self.assertEqual(p_a["carry24_little_endian"], "A62553")
        self.assertEqual(p_a["bytewise_xor"], "20A58C")

    def test_amendment2_posteriors_and_eig_math_exact(self) -> None:
        post_by_domain: dict[str, dict[str, float]] = defaultdict(dict)
        eig_rows: dict[str, dict[str, str]] = {}

        with AMEND2_CSV.open(newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if row["record_type"] == "POSTERIOR":
                    post_by_domain[row["domain_or_status"]][row["id"]] = float(row["posterior_or_cond_eig_bits"])
                elif row["record_type"] == "EIG":
                    eig_rows[row["id"]] = row

        self.assertEqual(len(post_by_domain), 8)
        for dom, hyps in post_by_domain.items():
            self.assertAlmostEqual(sum(hyps.values()), 1.0, places=5, msg=f"Domain {dom} posteriors do not sum to 1")

        self.assertEqual(post_by_domain["RX_ID"]["H_RXID_FIXED_GLOBAL"], 0.0)
        self.assertEqual(post_by_domain["RX_ID"]["H_RXID_DYNAMIC_SESSION"], 0.0)
        self.assertAlmostEqual(post_by_domain["RX_ID"]["H_RXID_UNIQUE_STABLE"], 0.65 / 0.75, places=5)

        e7 = eig_rows["E7_PAIR_TX2_RX2"]
        self.assertEqual(e7["domain_or_status"], "ESSENTIAL_NEXT")
        e7_op = _shannon_h([
            post_by_domain["OP_ID"]["H_OPID_BYTEWISE_ADD"],
            post_by_domain["OP_ID"]["H_OPID_TX_ONLY_DERIVED"],
            post_by_domain["OP_ID"]["H_OPID_CARRY24_VARIANT"],
            post_by_domain["OP_ID"]["H_OPID_RX_ONLY_DERIVED"],
            post_by_domain["OP_ID"]["H_OPID_NONLINEAR_HASH_OR_LUT"] + post_by_domain["OP_ID"]["H_OPID_RANDOM_PER_BIND"],
        ])
        e7_freq = _shannon_h(list(post_by_domain["FREQ_TABLE"].values()))
        e7_bind = _shannon_h([
            post_by_domain["BIND_BEHAVIOR"]["H_BIND_OPEN_CROSSPAIR_VOLATILE"]
            + post_by_domain["BIND_BEHAVIOR"]["H_BIND_RETAINED_WITH_FALLBACK"],
            post_by_domain["BIND_BEHAVIOR"]["H_BIND_FACTORY_LOCKED"],
        ])
        e7_time = _shannon_h(list(post_by_domain["TIMING"].values()))
        e7_enc = _shannon_h(list(post_by_domain["ENCODING"].values()))
        self.assertAlmostEqual(float(e7["posterior_or_cond_eig_bits"]), e7_op + e7_freq + e7_bind + e7_time + e7_enc, places=3)

        e9 = eig_rows["E9_CROSSPAIR_TX2_RX3"]
        self.assertEqual(e9["domain_or_status"], "RESTORED_ESSENTIAL")
        self.assertAlmostEqual(float(e9["posterior_or_cond_eig_bits"]), e7_op + e7_freq + e7_bind, places=3)
        self.assertGreater(float(e9["posterior_or_cond_eig_bits"]), 2.4)

        for sat_id in ("E1_RX2_SOLO", "E3_RX2_POWERCYCLE", "E4_TX2_SOLO"):
            self.assertEqual(eig_rows[sat_id]["domain_or_status"], "SATISFIED")
            self.assertEqual(float(eig_rows[sat_id]["posterior_or_cond_eig_bits"]), 0.0)


if __name__ == "__main__":
    unittest.main()
