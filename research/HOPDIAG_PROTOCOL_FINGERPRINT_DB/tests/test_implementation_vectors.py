"""Unit tests verifying all 8 implementation-ready test vectors and CC2500 hardware non-equivalence."""

import json
import unittest
from pathlib import Path

from hopdiag_fingerprints.decoders import (
    bit_reverse_bytes,
    bits_to_bytes,
    cc2500_pn9_stream,
    conv_encode_k3,
    crc16,
    crc16_reflected,
    decode_cc2500_fec_interleaved,
    encode_cc2500_fec_interleaved,
    interleave_4x4,
)

VECTORS_PATH = Path(__file__).resolve().parent.parent / "validation" / "implementation_test_vectors.json"


class TestImplementationVectors(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.data = json.loads(VECTORS_PATH.read_text(encoding="utf-8"))
        cls.sync5 = bytes.fromhex(cls.data["phy_specification"]["sync_5b_hex"])

    def test_all_eight_vectors_encode_decode_and_match_real_log(self) -> None:
        vectors = self.data["test_vectors"]
        self.assertEqual(len(vectors), 8)
        for v in vectors:
            self.assertTrue(v["exact_byte_for_byte_match_in_real_164213_log"], v["name"])
            pt = bytes.fromhex(v["plaintext_15b_hex"])
            self.assertEqual(len(pt), 15)

            # Verify outer CRC-16/CCITT
            outer = crc16(self.sync5 + pt[:13], poly=0x1021, init=0xFFFF)
            self.assertEqual(f"{outer:04X}", v["outer_crc16_ccitt_hex"])
            self.assertEqual(outer, (pt[13] << 8) | pt[14])

            # Verify inner CRC-16/MODBUS where applicable
            if v["inner_crc16_modbus_applicable"]:
                inner = crc16_reflected(pt[5:12], poly=0xA001, init=0xFFFF)
                self.assertEqual(f"{inner:04X}", v["inner_crc16_modbus_hex"])
                self.assertEqual(inner, (pt[1] << 8) | pt[12])

            # Verify forward encode matches stored whitened 30B and full 36B on-air frame
            coded = encode_cc2500_fec_interleaved(pt[:13], pn9_bit_reversed=True, sync_prefix=self.sync5)
            self.assertEqual(coded.hex().upper(), v["whitened_coded_e7_30b_hex"])
            self.assertEqual((b"\xAA" + self.sync5 + coded).hex().upper(), v["full_on_air_36b_hex"])

            # Verify reverse decode recovers exact plaintext with 0 Viterbi errors
            fr = decode_cc2500_fec_interleaved(coded, pn9_bit_reversed=True, sync_prefix=self.sync5)
            self.assertIsNotNone(fr)
            assert fr is not None
            self.assertTrue(fr.crc_ok)
            self.assertEqual(fr.viterbi_errors, 0)
            self.assertEqual(fr.plaintext, pt)

    def test_operational_id_bytewise_sum_derivation(self) -> None:
        tx_id = bytes.fromhex("22E456")
        rx_id = bytes.fromhex("63E1E7")
        op_id = bytes((a + b) & 0xFF for a, b in zip(tx_id, rx_id))
        self.assertEqual(op_id, bytes.fromhex("85C53D"))

    def test_cc2500_hardware_whitening_before_fec_differs_from_discovered_pipeline(self) -> None:
        """Prove TI CC2500 hardware order (whiten BEFORE FEC) does NOT reproduce the discovered wire bytes."""
        pt = bytes.fromhex(self.data["test_vectors"][3]["plaintext_15b_hex"])
        expected_wire = bytes.fromhex(self.data["test_vectors"][3]["whitened_coded_e7_30b_hex"])
        # CC2500 hardware order: whiten plaintext with standard MSB-first PN9, THEN K=3 FEC + 4x4 interleave
        pn9_std = cc2500_pn9_stream(len(pt))
        pt_whitened = bytes(a ^ b for a, b in zip(pt, pn9_std))
        cc2500_hw_wire = bits_to_bytes(interleave_4x4(conv_encode_k3(pt_whitened)))
        self.assertNotEqual(cc2500_hw_wire, expected_wire)


if __name__ == "__main__":
    unittest.main()
