"""Unit tests for CC2500 FEC/interleaver decoder, mpm_bench_parser deduplication, and generalizable similarity fixes."""

import json
import unittest
from pathlib import Path

from hopdiag_fingerprints.decoders import (
    conv_encode_k3,
    crc16_reflected,
    decode_cc2500_fec_interleaved,
    deinterleave_4x4,
    encode_cc2500_fec_interleaved,
    interleave_4x4,
    shift_left_bits,
    viterbi_decode_k3,
)
from hopdiag_fingerprints.mpm_bench_parser import parse_mpm_bench_log
from hopdiag_fingerprints.schema import UnknownCaptureObservation
from hopdiag_fingerprints.similarity import query_similarity

DB_PATH = Path(__file__).resolve().parent.parent / "database" / "protocol_fingerprints.json"


class TestCc2500FecDecoder(unittest.TestCase):
    def test_4x4_interleave_roundtrip(self) -> None:
        bits = "1011001011100101" * 4
        self.assertEqual(deinterleave_4x4(interleave_4x4(bits)), bits)

    def test_k3_viterbi_roundtrip_and_single_bit_correction(self) -> None:
        payload = bytes.fromhex("203685C53D0080808000206035FD8C")
        coded = conv_encode_k3(payload)
        err0, dec0 = viterbi_decode_k3(coded)
        self.assertEqual(err0, 0)
        self.assertEqual(dec0, payload)

        # Flip 1 coded bit and confirm Viterbi recovers exact plaintext with err=1
        flipped = list(coded)
        flipped[42] = "0" if flipped[42] == "1" else "1"
        err1, dec1 = viterbi_decode_k3("".join(flipped))
        self.assertEqual(err1, 1)
        self.assertEqual(dec1, payload)

    def test_encode_decode_cc2500_fec_interleaved(self) -> None:
        sync5 = bytes.fromhex("E6E7E7E7E7")
        payload = bytes.fromhex("20F685C53D0180808000206025")
        coded = encode_cc2500_fec_interleaved(payload, pn9_bit_reversed=True, sync_prefix=sync5)
        self.assertEqual(len(coded), 30)
        fr = decode_cc2500_fec_interleaved(coded, pn9_bit_reversed=True, sync_prefix=sync5)
        self.assertIsNotNone(fr)
        assert fr is not None
        self.assertTrue(fr.crc_ok)
        self.assertEqual(fr.viterbi_errors, 0)
        self.assertEqual(fr.payload, payload)

    def test_crc16_reflected_modbus(self) -> None:
        # Standard Modbus check value for ASCII "123456789" is 0x4B37
        self.assertEqual(crc16_reflected(b"123456789", poly=0xA001, init=0xFFFF), 0x4B37)


class TestMpmBenchParserDeduplication(unittest.TestCase):
    def test_deduplicates_identical_concatenated_sessions(self) -> None:
        session = [
            "2026-12-18T15:00:00.000000Z 1000000000 # session start: mpm_bench_capture",
            "2026-12-18T15:00:01.000000Z 2000000000 > ch 52",
            "2026-12-18T15:00:02.000000Z 3000000000 > sync cfcfcfcf",
            "2026-12-18T15:00:03.000000Z 4000000000 M BASELINE",
            "2026-12-18T15:00:04.000000Z 5000000000 < @raw 1 52 338FFEB9C607A18565E5962984D24DA1CC7D6837A1E0F6FB613D154B246F rssi=-31",
        ]
        # Concatenate exact duplicate session + a distinct second session
        session2 = [
            "2026-12-18T15:10:00.000000Z 10000000000 # session start: mpm_bench_capture",
            "2026-12-18T15:10:01.000000Z 11000000000 > ch 52",
            "2026-12-18T15:10:02.000000Z 12000000000 < @raw 2 52 338EE621C607A18565E5960A85C24DA1CC7D6837A1E0F6FB21F1FBEA166C rssi=-30",
        ]
        parsed = parse_mpm_bench_log(session + session + session2, deduplicate_sessions=True)
        self.assertEqual(len(parsed.sessions), 3)
        self.assertEqual(len(parsed.unique_session_ids), 2)
        self.assertEqual(len(parsed.duplicate_session_ids), 1)
        self.assertEqual(len(parsed.raw_packets), 2)


class TestGeneralizableSimilarityFixes(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db = json.loads(DB_PATH.read_text(encoding="utf-8"))

    def test_single_structured_packet_not_conflated_with_3x_burst(self) -> None:
        obs_single = UnknownCaptureObservation(
            capture_id="UNIT_SINGLE_STRUCTURED",
            bitrate_kbps=250.0,
            stable_raw_bytes_min=34,
            stable_raw_bytes_max=36,
            single_structured_packet=True,
            observed_burst_repeat_count=1,
        )
        res = query_similarity(self.db, obs_single, top_k=107)
        fq = [p for p in res["ranked_protocol_candidates"] if p["protocol_macro"] == "PROTO_FQ777"][0]
        self.assertTrue(
            any("inconsistent with payload lengths" in c for c in fq["contradictory_observations"]),
            f"Expected single structured packet to contradict 3x burst length, got: {fq}",
        )

    def test_sync_word_preamble_stripping_avoids_false_xn297_contradiction(self) -> None:
        obs_stripped = UnknownCaptureObservation(
            capture_id="UNIT_SYNC_STRIPPED",
            bitrate_kbps=250.0,
            raw_prefix_hex="E7E7E7E7",
            sync_word_strips_preamble=True,
            unstripped_preamble_710f55_present=None,
        )
        res = query_similarity(self.db, obs_stripped, top_k=5)
        xn = [f for f in res["ranked_framing_encoding_candidates"] if f["family"] == "XN297_OR_XN297L"][0]
        self.assertEqual(len(xn["contradictory_observations"]), 0)
        self.assertTrue(any("indeterminate" in m for m in xn["missing_evidence"]))


if __name__ == "__main__":
    unittest.main()
