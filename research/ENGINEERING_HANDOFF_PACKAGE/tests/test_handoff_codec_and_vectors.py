"""Comprehensive host-side regression suite for the standalone engineering handoff package.

Runs cleanly with either `python3 -m unittest` (zero external dependencies) or `pytest`.
"""

from __future__ import annotations

import csv
import hashlib
import json
import sys
import unittest
from pathlib import Path

PKG_ROOT = Path(__file__).resolve().parents[1]
HOPDIAG_ROOT = PKG_ROOT.parent / "HOPDIAG_PROTOCOL_FINGERPRINT_DB"

if str(PKG_ROOT) not in sys.path:
    sys.path.insert(0, str(PKG_ROOT))
if str(HOPDIAG_ROOT) not in sys.path:
    sys.path.insert(0, str(HOPDIAG_ROOT))

from codec.reference_codec import (
    PN9_BIT_REVERSED_30B,
    SYNC_5B,
    align_cfcfcfcf_to_e7,
    align_e7_to_cfcfcfcf_29b,
    compute_rx_byte6_checksum,
    decode_coded_30b,
    derive_op_id_bytewise_mod256,
    encode_frame_15b,
    encode_payload_13b,
    pn9_whitening_table,
    verify_inner_modbus_crc,
    verify_outer_ccitt_crc,
    verify_rx_byte6_checksum,
)
from hopdiag_fingerprints.decoders.cc2500_fec import (
    decode_cc2500_fec_interleaved,
    encode_cc2500_fec_interleaved,
)

EXPECTED_IMPL_VECTORS_SHA256 = (
    "f97d0a22898fd263e0406dec98b9622583c9dafd51d36997857af524fce52d1d"
)


class TestHandoffCodecAndVectors(unittest.TestCase):
    """Verify bit-exact codec behavior, vector roundtrips, error recovery, and package compliance."""

    @classmethod
    def setUpClass(cls) -> None:
        vec_path = PKG_ROOT / "vectors" / "reference_packet_vectors.json"
        cls.vec_doc = json.loads(vec_path.read_text(encoding="utf-8"))
        cls.vectors = cls.vec_doc["vectors"]

        impl_path = HOPDIAG_ROOT / "validation" / "implementation_test_vectors.json"
        cls.impl_bytes = impl_path.read_bytes()
        cls.impl_doc = json.loads(cls.impl_bytes.decode("utf-8"))

    def test_pn9_table_matches_lfsr(self) -> None:
        self.assertEqual(pn9_whitening_table(30, bit_reversed=True), PN9_BIT_REVERSED_30B)

    def test_preserved_implementation_vectors_sha256_untouched(self) -> None:
        actual = hashlib.sha256(self.impl_bytes).hexdigest()
        self.assertEqual(actual, EXPECTED_IMPL_VECTORS_SHA256)
        self.assertEqual(self.vec_doc["original_implementation_vectors_sha256"], EXPECTED_IMPL_VECTORS_SHA256)

    def test_all_14_reference_vectors_bit_exact_roundtrip(self) -> None:
        self.assertEqual(len(self.vectors), 14)
        for v in self.vectors:
            with self.subTest(vector_id=v["vector_id"]):
                pt = bytes.fromhex(v["plaintext_15b_hex"])
                expected_e7 = bytes.fromhex(v["coded_30b_e7_aligned_hex"])
                expected_cf29 = bytes.fromhex(v["cf_aligned_first_29b_hex"])

                encoded_15 = encode_frame_15b(pt)
                pt_rebuilt, encoded_13 = encode_payload_13b(pt[:13])
                self.assertEqual(pt_rebuilt, pt)
                self.assertEqual(encoded_15, expected_e7)
                self.assertEqual(encoded_13, expected_e7)
                self.assertEqual(align_e7_to_cfcfcfcf_29b(encoded_15), expected_cf29)
                self.assertEqual(
                    ("AA" + SYNC_5B.hex() + encoded_15.hex()).upper(),
                    v["full_on_air_36b_hex"],
                )

                dec = decode_coded_30b(expected_e7)
                self.assertEqual(dec.plaintext, pt)
                self.assertEqual(dec.viterbi_errors, 0)
                self.assertTrue(dec.outer_crc_ok)
                self.assertEqual(f"{dec.outer_crc_computed:04X}", v["outer_crc16_ccitt_hex"])
                self.assertEqual(dec.inner_modbus_ok, v["inner_crc16_modbus_applicable"])
                if v["inner_crc16_modbus_applicable"]:
                    self.assertEqual(f"{dec.inner_modbus_computed:04X}", v["inner_crc16_modbus_hex"])
                if v["rx_byte6_checksum_applicable"]:
                    self.assertTrue(dec.rx_byte6_checksum_ok)
                    self.assertEqual(f"{compute_rx_byte6_checksum(pt):02X}", v["rx_byte6_checksum_hex"])

    def test_cross_check_equivalence_with_hopdiag_cc2500_fec(self) -> None:
        for v in self.impl_doc["test_vectors"]:
            with self.subTest(name=v["name"]):
                pt = bytes.fromhex(v["plaintext_15b_hex"])
                e7_ref = encode_frame_15b(pt)
                e7_orig = encode_cc2500_fec_interleaved(
                    pt[:13], sync_prefix=SYNC_5B, append_crc=True
                )
                self.assertEqual(e7_ref, e7_orig)
                dec_orig = decode_cc2500_fec_interleaved(e7_ref, sync_prefix=SYNC_5B)
                self.assertIsNotNone(dec_orig)
                assert dec_orig is not None
                self.assertTrue(dec_orig.crc_ok)
                self.assertEqual(dec_orig.viterbi_errors, 0)
                self.assertEqual(dec_orig.plaintext, pt)

    def test_single_bit_error_injection_viterbi_recovery(self) -> None:
        sample_ids = {
            "u1_bind_beacon_paired_ch50",
            "u2_rx2_bind_ack_ch51",
            "u3_tx3_op_control_throttle_half_ch52",
            "u3_rx3_bind_ack_ch51_blind_pass",
        }
        for v in self.vectors:
            if v["vector_id"] not in sample_ids:
                continue
            pt = bytes.fromhex(v["plaintext_15b_hex"])
            e7 = bytes.fromhex(v["coded_30b_e7_aligned_hex"])
            for byte_idx in (4, 12, 20):
                corrupted = bytearray(e7)
                corrupted[byte_idx] ^= 0x10
                dec = decode_coded_30b(bytes(corrupted))
                self.assertEqual(dec.plaintext, pt)
                self.assertEqual(dec.viterbi_errors, 1)
                self.assertTrue(dec.outer_crc_ok)

    def test_corrupted_crc_rejection(self) -> None:
        pt = bytearray(bytes.fromhex("203185C53D7B808080002060FEFB43"))
        bad_outer = bytes(pt[:-1] + bytes([pt[-1] ^ 0x01]))
        ok_outer, _, _ = verify_outer_ccitt_crc(bad_outer)
        self.assertFalse(ok_outer)
        dec_outer = decode_coded_30b(encode_frame_15b(bad_outer))
        self.assertFalse(dec_outer.outer_crc_ok)

        bad_inner_body = bytearray(pt[:13])
        bad_inner_body[5] ^= 0x01
        bad_inner_pt, bad_inner_coded = encode_payload_13b(bytes(bad_inner_body))
        dec_inner = decode_coded_30b(bad_inner_coded)
        self.assertTrue(dec_inner.outer_crc_ok)
        self.assertFalse(dec_inner.inner_modbus_ok)
        ok_inner, _, _ = verify_inner_modbus_crc(bad_inner_pt)
        self.assertFalse(ok_inner)

    def test_cfcfcfcf_1bit_alignment_roundtrip(self) -> None:
        for v in self.vectors:
            e7 = bytes.fromhex(v["coded_30b_e7_aligned_hex"])
            bits = "".join(f"{b:08b}" for b in e7)
            self.assertEqual(bits[0], "1", "Coded byte 0 MSB must be 1 (0x99)")
            cf30_bits = bits[1:] + "0"
            cf30 = bytes(int(cf30_bits[i : i + 8], 2) for i in range(0, 240, 8))
            recovered = align_cfcfcfcf_to_e7(cf30)
            self.assertEqual(recovered, e7)
            self.assertEqual(cf30[:29], bytes.fromhex(v["cf_aligned_first_29b_hex"]))

    def test_op_id_bytewise_mod256_and_falsified_competitors(self) -> None:
        self.assertEqual(
            derive_op_id_bytewise_mod256(bytes.fromhex("22E456"), bytes.fromhex("63E1E7")),
            bytes.fromhex("85C53D"),
        )
        self.assertEqual(
            derive_op_id_bytewise_mod256(bytes.fromhex("1AFD28"), bytes.fromhex("FDB451")),
            bytes.fromhex("17B179"),
        )
        self.assertEqual(
            derive_op_id_bytewise_mod256(bytes.fromhex("43446B"), bytes.fromhex("7825AB")),
            bytes.fromhex("BB6916"),
        )
        self.assertEqual(
            derive_op_id_bytewise_mod256(bytes.fromhex("43446B"), bytes.fromhex("FDB451")),
            bytes.fromhex("40F8BC"),
        )
        tx3_int = int("1AFD28", 16)
        rx3_int = int("FDB451", 16)
        carry24_be = ((tx3_int + rx3_int) & 0xFFFFFF).to_bytes(3, "big")
        carry24_le = (
            (int.from_bytes(bytes.fromhex("1AFD28"), "little") + int.from_bytes(bytes.fromhex("FDB451"), "little"))
            & 0xFFFFFF
        ).to_bytes(3, "little")
        xor_id = bytes(a ^ b for a, b in zip(bytes.fromhex("1AFD28"), bytes.fromhex("FDB451")))
        true_op = bytes.fromhex("17B179")
        self.assertNotEqual(carry24_be, true_op)
        self.assertNotEqual(carry24_le, true_op)
        self.assertNotEqual(xor_id, true_op)
        self.assertNotEqual(bytes.fromhex("FDB451"), true_op)

    def test_rx_byte6_checksum_3_of_3_and_falsified_alternatives(self) -> None:
        rx_cases = [
            ("20CADE63E1E7D30000000000003EA0", 0xD3),
            ("20CADE7825ABF00000000000007C25", 0xF0),
            ("20CADEFDB451AA0000000000009826", 0xAA),
        ]
        for pt_hex, expected_b6 in rx_cases:
            pt = bytes.fromhex(pt_hex)
            self.assertEqual(compute_rx_byte6_checksum(pt), expected_b6)
            self.assertTrue(verify_rx_byte6_checksum(pt))
            self.assertNotEqual(sum(pt[0:6]) & 0xFF, expected_b6)
            self.assertNotEqual(sum(pt[3:6]) & 0xFF, expected_b6)
            xor_1_6 = 0
            for b in pt[1:6]:
                xor_1_6 ^= b
            self.assertNotEqual(xor_1_6, expected_b6)

    def test_provenance_epistemic_tags_and_zero_firmware_compliance(self) -> None:
        forbidden_suffixes = {".c", ".h", ".cpp", ".cc", ".cxx", ".hpp", ".ino", ".bin", ".hex", ".elf"}
        firmware_files = [
            str(p.relative_to(PKG_ROOT))
            for p in PKG_ROOT.rglob("*")
            if p.is_file() and p.suffix.lower() in forbidden_suffixes
        ]
        self.assertEqual(firmware_files, [], f"Forbidden firmware files found: {firmware_files}")

        expected_docs = [
            "README.md",
            "01_PROTOCOL_SPECIFICATION.md",
            "02_MATHEMATICAL_RELATIONSHIPS.md",
            "03_PROSPECTIVE_PREDICTIONS_AND_VALIDATIONS.md",
            "04_REFERENCE_PACKET_VECTORS.md",
            "05_MEASURED_TIMING_DISTRIBUTIONS.md",
            "06_UNCERTAINTIES_AND_COMPETING_EXPLANATIONS.md",
            "07_EVIDENCE_PROVENANCE_MATRIX.md",
            "08_HARDWARE_COMPATIBILITY_ASSESSMENT.md",
            "09_MOTOR_DISCONNECTED_VALIDATION_CHECKLIST.md",
        ]
        all_text = []
        for name in expected_docs:
            p = PKG_ROOT / name
            self.assertTrue(p.is_file(), f"Missing handoff document: {name}")
            txt = p.read_text(encoding="utf-8")
            self.assertTrue(
                any(tag in txt for tag in ("MEASURED", "DERIVED", "INFERRED", "UNRESOLVED")),
                f"Document missing epistemic tags: {name}",
            )
            all_text.append(txt)
        combined = "\n".join(all_text)
        for tag in ("MEASURED", "DERIVED", "INFERRED", "UNRESOLVED"):
            self.assertIn(tag, combined)

        prov_path = PKG_ROOT / "data" / "provenance_matrix.csv"
        with prov_path.open(encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        self.assertGreaterEqual(len(rows), 15)
        valid_statuses = {"MEASURED", "DERIVED", "INFERRED", "UNRESOLVED"}
        for row in rows:
            self.assertIn(row["epistemic_status"], valid_statuses)
            self.assertTrue(row["commit_sha"])
            self.assertTrue(row["verification_artifact"])


if __name__ == "__main__":
    unittest.main()
