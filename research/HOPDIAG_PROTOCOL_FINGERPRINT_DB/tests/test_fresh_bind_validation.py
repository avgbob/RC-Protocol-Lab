"""Validate FRESH_BIND_VALIDATION analysis results and verify implementation vectors remain intact."""

import hashlib
import json
import unittest
from pathlib import Path

from hopdiag_fingerprints.decoders.cc2500_fec import (
    decode_cc2500_fec_interleaved,
    encode_cc2500_fec_interleaved,
)

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "validation" / "fresh_bind_validation_results.json"
VECTORS = ROOT / "validation" / "implementation_test_vectors.json"
VECTORS_SHA256 = "f97d0a22898fd263e0406dec98b9622583c9dafd51d36997857af524fce52d1d"
SYNC_5B = bytes.fromhex("E6E7E7E7E7")


def crc16_modbus(data: bytes) -> int:
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if (crc & 1) else (crc >> 1)
    return crc & 0xFFFF


class TestFreshBindValidation(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.data = json.loads(RESULTS.read_text(encoding="utf-8"))

    def test_implementation_vectors_byte_identical(self) -> None:
        self.assertEqual(hashlib.sha256(VECTORS.read_bytes()).hexdigest(), VECTORS_SHA256)
        self.assertEqual(self.data["preserved_implementation_vectors_sha256"], VECTORS_SHA256)
        vectors = json.loads(VECTORS.read_text(encoding="utf-8"))
        self.assertEqual(len(vectors["test_vectors"]), 8)

    def test_session_totals_and_segment_sums(self) -> None:
        s = self.data["session_summary"]
        segs = self.data["segments"]
        self.assertEqual(s["rxraw_segments"], 14)
        self.assertEqual(len(segs), 14)
        self.assertEqual(s["total_raw_packets"], 13043)
        self.assertEqual(s["outer_crc_valid"], 11812)
        self.assertEqual(s["dual_crc_valid"], 10977)
        self.assertEqual(s["crc_fail"], 1231)
        self.assertEqual(s["distinct_valid_plaintexts"], 4)
        self.assertEqual(s["unpaired_ededed_bind_beacons_observed"], 0)
        self.assertEqual(sum(seg["raw_packets"] for seg in segs), s["total_raw_packets"])
        self.assertEqual(sum(seg["outer_crc_valid"] for seg in segs), s["outer_crc_valid"])
        self.assertEqual(sum(seg["dual_crc_valid"] for seg in segs), s["dual_crc_valid"])

    def test_all_four_families_encode_decode_roundtrip(self) -> None:
        fams = self.data["packet_families"]
        self.assertEqual(set(fams.keys()), {"BIND_PAIRED", "BIND_ACK_RX", "OP_THR2", "OP_THR0"})
        total_valid = 0
        for name, info in fams.items():
            total_valid += info["total_valid"]
            pt = bytes.fromhex(info["plaintext_15b_hex"])
            self.assertEqual(len(pt), 15)
            coded = encode_cc2500_fec_interleaved(
                pt[:-2], pn9_bit_reversed=True, sync_prefix=SYNC_5B, append_crc=True
            )
            dec = decode_cc2500_fec_interleaved(
                coded, pn9_bit_reversed=True, sync_prefix=SYNC_5B
            )
            self.assertIsNotNone(dec)
            self.assertTrue(dec.crc_ok)
            self.assertEqual(dec.viterbi_errors, 0)
            self.assertEqual(dec.plaintext, pt)
            inner_ok = crc16_modbus(pt[5:12]) == ((pt[1] << 8) | pt[12])
            self.assertEqual(inner_ok, info["inner_crc16_modbus_ok"])
        self.assertEqual(total_valid, self.data["session_summary"]["outer_crc_valid"])

    def test_newly_verified_op_thr2_vector(self) -> None:
        vecs = self.data["newly_verified_vectors"]
        self.assertEqual(len(vecs), 1)
        v = vecs[0]
        self.assertEqual(v["name"], "op_neutral_thr2_ch52")
        pt = bytes.fromhex(v["plaintext_15b_hex"])
        coded = encode_cc2500_fec_interleaved(
            pt[:-2], pn9_bit_reversed=True, sync_prefix=SYNC_5B, append_crc=True
        )
        self.assertEqual(coded.hex().upper(), v["whitened_coded_e7_30b_hex"])
        bits = "".join(f"{b:08b}" for b in coded)
        cf_29 = bytes(int(bits[1 + i * 8 : 1 + (i + 1) * 8], 2) for i in range(29))
        self.assertEqual(cf_29.hex().upper(), v["cf_aligned_first_29b_hex"])
        self.assertTrue(v["cf_aligned_first_29b_hex"].startswith("338EE621C607A185"))
        self.assertGreater(v["exact_byte_for_byte_matches_in_fresh_bind_log"], 5000)

    def test_identity_derivation_and_timing_families(self) -> None:
        ident = self.data["identity_and_hop_comparison"]
        tx = bytes.fromhex(ident["tx_id_hex"])
        rx = bytes.fromhex(ident["rx_id_hex"])
        op = bytes((a + b) & 0xFF for a, b in zip(tx, rx))
        self.assertEqual(op.hex().upper(), ident["op_id_hex"])
        self.assertEqual(ident["advertised_hop_table_channels"], [52, 55, 77, 81])

        fams = self.data["packet_families"]
        self.assertAlmostEqual(fams["BIND_PAIRED"]["timing"]["single_slot_median_us"], 5359.0, delta=20.0)
        self.assertAlmostEqual(fams["BIND_ACK_RX"]["timing"]["single_slot_median_us"], 6385.0, delta=20.0)
        self.assertAlmostEqual(fams["OP_THR2"]["timing"]["single_slot_median_us"], 5010.0, delta=20.0)
        self.assertLess(fams["BIND_PAIRED"]["dup_tail_pct"], 1.0)
        self.assertGreater(fams["OP_THR2"]["dup_tail_pct"], 98.0)


if __name__ == "__main__":
    unittest.main()
