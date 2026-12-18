"""Validate CH51 aircraft-only bind sweep and the 41-observation channel-confidence corpus."""

import hashlib
import json
import unittest
from pathlib import Path

from hopdiag_fingerprints.decoders.cc2500_fec import (
    decode_cc2500_fec_interleaved,
    encode_cc2500_fec_interleaved,
)

ROOT = Path(__file__).resolve().parents[1]
SWEEP = ROOT / "validation" / "ch51_aircraft_bind_sweep_results.json"
CORPUS = ROOT / "validation" / "channel_confidence_corpus.json"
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


def classify_channel_observation(obs: dict) -> str:
    """Objective channel-confidence classifier using verified corpus thresholds."""
    if obs["raw_packets"] == 0 and obs["valid_packets"] == 0:
        return "zero_packet_control"
    r102 = obs["rayleigh_r_102_4ms"]
    zrate = obs["zero_err_rate_pct"]
    if (
        obs["valid_packets"] >= 50
        and r102 is not None
        and r102 <= 0.25
        and zrate is not None
        and zrate >= 95.0
    ):
        return "true_tx_continuous"
    return "gated_off_channel_bleedthrough"


class TestCh51AndChannelConfidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.sweep = json.loads(SWEEP.read_text(encoding="utf-8"))
        cls.corpus = json.loads(CORPUS.read_text(encoding="utf-8"))

    def test_implementation_vectors_byte_identical(self) -> None:
        self.assertEqual(hashlib.sha256(VECTORS.read_bytes()).hexdigest(), VECTORS_SHA256)
        self.assertEqual(self.sweep["preserved_implementation_vectors_sha256"], VECTORS_SHA256)
        self.assertEqual(self.corpus["preserved_implementation_vectors_sha256"], VECTORS_SHA256)
        vectors = json.loads(VECTORS.read_text(encoding="utf-8"))
        self.assertEqual(len(vectors["test_vectors"]), 8)

    def test_archive_and_nested_zip_deduplication(self) -> None:
        dedup = self.sweep["archive_deduplication"]
        self.assertEqual(dedup["outer_archive_bytes"], 122248)
        self.assertEqual(dedup["outer_member_count"], 9)
        self.assertEqual(dedup["nested_member_count"], 8)
        self.assertTrue(dedup["nested_archive_all_exact_duplicates"])
        outer_hashes = {m["filename"]: m["sha256"] for m in dedup["outer_members"]}
        for nm in dedup["nested_members"]:
            self.assertEqual(nm["exact_duplicate_of_outer_member"], nm["filename"])
            self.assertEqual(nm["sha256"], outer_hashes[nm["filename"]])
        self.assertEqual(dedup["active_rxraw_segments"], 7)

    def test_sweep_totals_and_ch51_verification(self) -> None:
        s = self.sweep["session_summary"]
        segs = self.sweep["segments"]
        self.assertEqual(len(segs), 7)
        self.assertEqual(s["total_raw_packets"], 2180)
        self.assertEqual(s["outer_crc_valid"], 2080)
        self.assertEqual(s["dual_crc_valid"], 0)
        self.assertEqual(s["zero_viterbi_error"], 1941)
        self.assertEqual(s["viterbi_recovered"], 139)
        self.assertEqual(s["crc_fail"], 100)
        self.assertEqual(s["distinct_valid_plaintexts"], ["20CADE63E1E7D30000000000003EA0"])
        self.assertEqual(sum(x["raw_packets"] for x in segs), s["total_raw_packets"])
        self.assertEqual(sum(x["outer_crc_valid"] for x in segs), s["outer_crc_valid"])

        ch51 = next(x for x in segs if x["channel"] == 51)
        self.assertEqual(ch51["raw_packets"], 1467)
        self.assertEqual(ch51["outer_crc_valid"], 1467)
        self.assertEqual(ch51["zero_viterbi_error"], 1467)
        self.assertEqual(ch51["exact_e7_30b_matches"], 1467)
        self.assertEqual(ch51["valid_rssi_dbm"]["median"], -31.0)
        self.assertEqual(ch51["short_dt_5000_7500_us"]["median"], 6386.0)
        self.assertAlmostEqual(ch51["rayleigh_102_4ms"]["r_valid_mcu"], 0.0221, delta=0.001)
        self.assertEqual(ch51["dup_tail_hits_hd_le_5"], 0)

        sf = ch51["aircraft_bind_superframe"]
        self.assertEqual(sf["n_silent_gaps_gt_25ms"], 137)
        self.assertAlmostEqual(sf["silent_gap_us"]["median"], 38765.0, delta=50.0)
        self.assertAlmostEqual(sf["superframe_period_us"]["mean"], 109664.7, delta=10.0)
        self.assertGreater(sf["gap_start_rayleigh_at_superframe_period"], 0.98)
        self.assertLess(sf["gap_start_rayleigh_at_102_4ms"], 0.05)

        for off in (x for x in segs if x["channel"] in (48, 50, 52)):
            self.assertGreater(off["rayleigh_102_4ms"]["r_valid_mcu"], 0.93)
            self.assertLessEqual(off["valid_rssi_dbm"]["median"], -57.0)
        for notch in (x for x in segs if x["channel"] in (49, 53)):
            self.assertEqual(notch["raw_packets"], 0)

    def test_newly_verified_aircraft_bind_ack_ch51_vector(self) -> None:
        vecs = self.sweep["newly_verified_vectors"]
        self.assertEqual(len(vecs), 1)
        v = vecs[0]
        self.assertEqual(v["name"], "aircraft_bind_ack_ch51")
        pt = bytes.fromhex(v["plaintext_15b_hex"])
        self.assertEqual(len(pt), 15)
        coded = encode_cc2500_fec_interleaved(
            pt[:-2], pn9_bit_reversed=True, sync_prefix=SYNC_5B, append_crc=True
        )
        self.assertEqual(coded.hex().upper(), v["whitened_coded_e7_30b_hex"])
        dec = decode_cc2500_fec_interleaved(coded, pn9_bit_reversed=True, sync_prefix=SYNC_5B)
        self.assertIsNotNone(dec)
        self.assertTrue(dec.crc_ok)
        self.assertEqual(dec.viterbi_errors, 0)
        self.assertEqual(dec.plaintext, pt)
        self.assertFalse(crc16_modbus(pt[5:12]) == ((pt[1] << 8) | pt[12]))

        bits = "".join(f"{b:08b}" for b in coded)
        cf_29 = bytes(int(bits[1 + i * 8 : 1 + (i + 1) * 8], 2) for i in range(29))
        self.assertEqual(cf_29.hex().upper(), v["cf_aligned_first_29b_hex"])
        self.assertTrue(v["cf_aligned_first_30b_observed_hex"].startswith(v["cf_aligned_first_29b_hex"]))
        self.assertEqual(v["exact_byte_for_byte_matches_on_ch51"], 1467)

    def test_channel_confidence_corpus_100pct_separation(self) -> None:
        obs = self.corpus["observations"]
        counts = self.corpus["summary_counts"]
        self.assertEqual(len(obs), 41)
        self.assertEqual(counts["total_observations"], 41)
        self.assertEqual(counts["true_tx_continuous"], 9)
        self.assertEqual(counts["gated_off_channel_bleedthrough"], 24)
        self.assertEqual(counts["zero_packet_control"], 8)
        self.assertEqual(counts["distinct_true_tx_channels"], [50, 51, 52])

        for o in obs:
            self.assertEqual(classify_channel_observation(o), o["ground_truth_class"], o["observation_id"])

        true_tx = [o for o in obs if o["ground_truth_class"] == "true_tx_continuous"]
        bleed = [o for o in obs if o["ground_truth_class"] == "gated_off_channel_bleedthrough"]
        self.assertLess(max(o["rayleigh_r_102_4ms"] for o in true_tx), 0.10)
        self.assertGreater(
            min(o["rayleigh_r_102_4ms"] for o in bleed if o["rayleigh_r_102_4ms"] is not None), 0.85
        )
        self.assertGreater(min(o["zero_err_rate_pct"] for o in true_tx), 97.0)
        self.assertLess(max(o["zero_err_rate_pct"] for o in bleed), 82.0)


if __name__ == "__main__":
    unittest.main()
