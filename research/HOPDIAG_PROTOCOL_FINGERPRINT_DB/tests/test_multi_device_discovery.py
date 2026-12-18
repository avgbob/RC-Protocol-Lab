"""Comprehensive tests for the multi-device HOPDIAG passive discovery campaign and offline analyzer."""

from __future__ import annotations

import csv
import hashlib
import json
import math
import tempfile
import unittest
from pathlib import Path

from hopdiag_fingerprints.decoders.cc2500_fec import encode_cc2500_fec_interleaved
from multi_device_discovery.tools.multi_device_analyzer import (
    SYNC_5B,
    analyze_manifest,
    analyze_timing_and_superframe,
    cf_aligned_to_e7_coded,
    classify_channel_confidence,
    classify_oscillator_vs_protocol,
    crc16_modbus,
    decode_and_classify_raw_packet,
    e7_coded_to_cf_aligned,
    evaluate_op_id_hypotheses,
    freeze_predictions,
    recommend_next_experiment,
    scan_rayleigh_periodicity,
    score_held_out,
)

ROOT = Path(__file__).resolve().parents[1]
MD_DIR = ROOT / "multi_device_discovery"
VECTORS = ROOT / "validation" / "implementation_test_vectors.json"
VECTORS_SHA256 = "f97d0a22898fd263e0406dec98b9622583c9dafd51d36997857af524fce52d1d"


def _make_tx_bind_cf_hex(tx_id_hex: str, hop_table: list[int], rx_id_hex: str) -> str:
    tx_b = bytes.fromhex(tx_id_hex)
    rx_b = bytes.fromhex(rx_id_hex)
    body = bytes(hop_table) + rx_b  # 7 bytes: pt[5..11]
    inner = crc16_modbus(body)
    payload13 = bytes([0x20, (inner >> 8) & 0xFF]) + tx_b + body + bytes([inner & 0xFF])
    e7 = encode_cc2500_fec_interleaved(payload13, sync_prefix=SYNC_5B, append_crc=True)
    cf = e7_coded_to_cf_aligned(e7, tail_bytes=bytes(10))
    return cf[:40].hex().upper()


def _make_tx_op_cf_hex(op_id_hex: str, thr: int = 2) -> str:
    op_b = bytes.fromhex(op_id_hex)
    body = bytes([thr, 0x80, 0x80, 0x80, 0x00, 0x20, 0x60])
    inner = crc16_modbus(body)
    payload13 = bytes([0x20, (inner >> 8) & 0xFF]) + op_b + body + bytes([inner & 0xFF])
    e7 = encode_cc2500_fec_interleaved(payload13, sync_prefix=SYNC_5B, append_crc=True)
    # Include AA E6 E7 E7 duplicate tail in bytes 35..39
    tail = bytes.fromhex("0000000000AAE6E7E7E7")
    cf = e7_coded_to_cf_aligned(e7, tail_bytes=tail)
    return cf[:40].hex().upper()


def _make_rx_beacon_cf_hex(rx_id_hex: str) -> str:
    rx_b = bytes.fromhex(rx_id_hex)
    payload13 = bytes([0x20, 0xCA, 0xDE]) + rx_b + bytes([0xD3, 0, 0, 0, 0, 0, 0])
    e7 = encode_cc2500_fec_interleaved(payload13, sync_prefix=SYNC_5B, append_crc=True)
    cf = e7_coded_to_cf_aligned(e7, tail_bytes=bytes(10))
    return cf[:40].hex().upper()


def _write_synthetic_log(path: Path, ch: int, hex_payload: str, timestamps_us: list[int], rssi: int) -> None:
    lines = [
        "2026-12-18T19:00:00.000000Z 1000000000 # session start: mpm_bench_capture (synthetic), port COMx, baud 921600, action exec",
        "2026-12-18T19:00:00.100000Z 1100000000 > preset nrf250k",
        f"2026-12-18T19:00:00.200000Z 1200000000 > ch {ch}",
        "2026-12-18T19:00:00.300000Z 1300000000 > sync cfcfcfcf",
        "2026-12-18T19:00:00.400000Z 1400000000 > rxraw 40 75",
    ]
    for i, ts in enumerate(timestamps_us):
        mono_ns = 1500000000 + ts * 1000
        lines.append(f"2026-12-18T19:00:01.{i:06d}Z {mono_ns} < @raw {ts} {ch} {hex_payload} rssi={rssi}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


class TestMultiDeviceDiscoveryCampaign(unittest.TestCase):
    def test_implementation_vectors_preserved_and_cf_roundtrip(self) -> None:
        self.assertEqual(hashlib.sha256(VECTORS.read_bytes()).hexdigest(), VECTORS_SHA256)
        vecs = json.loads(VECTORS.read_text(encoding="utf-8"))["test_vectors"]
        self.assertEqual(len(vecs), 8)
        for v in vecs:
            e7 = bytes.fromhex(v["whitened_coded_e7_30b_hex"])
            cf = e7_coded_to_cf_aligned(e7, tail_bytes=bytes(10))
            self.assertEqual(cf[:29].hex().upper(), v["cf_aligned_first_29b_hex"])
            self.assertEqual(cf_aligned_to_e7_coded(cf), e7)

    def test_hypotheses_and_eig_csv_mathematical_consistency(self) -> None:
        hyp_path = MD_DIR / "COMPETING_HYPOTHESES.csv"
        eig_path = MD_DIR / "EXPECTED_INFORMATION_GAIN.csv"
        with hyp_path.open(encoding="utf-8") as f:
            hyps = list(csv.DictReader(f))
        with eig_path.open(encoding="utf-8") as f:
            eigs = list(csv.DictReader(f))

        self.assertGreaterEqual(len(hyps), 25)
        self.assertGreaterEqual(len(eigs), 14)

        by_dom: dict[str, list[float]] = {}
        for h in hyps:
            by_dom.setdefault(h["domain"], []).append(float(h["prior_probability"]))
        self.assertEqual(len(by_dom), 8)
        for dom, probs in by_dom.items():
            self.assertAlmostEqual(sum(probs), 1.0, places=6, msg=f"Domain {dom} prior sum != 1.0")

        # Verify EIG table is monotonically sorted by eig_per_min and eig_per_min == eig_bits / bench_time_min
        prev_rate = float("inf")
        for idx, row in enumerate(eigs, 1):
            self.assertEqual(int(row["rank_by_eig_per_min"]), idx)
            eig_bits = float(row["eig_bits"])
            t_min = float(row["bench_time_min"])
            rate = float(row["eig_per_min"])
            self.assertGreater(eig_bits, 0.0)
            self.assertAlmostEqual(rate, eig_bits / t_min, places=3)
            self.assertLessEqual(rate, prev_rate + 1e-4)
            prev_rate = rate

    def test_generalized_periodicity_scanner_no_hardcoded_102_4ms(self) -> None:
        # Test arbitrary gating periods: 77.0 ms, 102.4 ms, and 150.0 ms
        for period_ms in (77.0, 102.4, 150.0):
            ts_us = []
            for k in range(60):
                base = int(k * period_ms * 1000)
                ts_us.extend([base, base + 5000, base + 10000])
            res = scan_rayleigh_periodicity(ts_us, min_period_ms=20.0, max_period_ms=500.0)
            self.assertIsNotNone(res["r_max"])
            self.assertGreater(res["r_max"], 0.85, msg=f"Failed to catch {period_ms} ms gating")
            self.assertAlmostEqual(res["peak_period_ms"], period_ms, delta=0.5)

    def test_rx_109_7ms_superframe_not_misclassified_as_bleedthrough(self) -> None:
        # Simulate RX1 CH51 continuous superframe: 11 active slots of 6,386 us + 38,765 us silent gap (~109.0 ms)
        ts_us = []
        t = 0
        for _ in range(90):
            for slot in range(11):
                ts_us.append(t)
                t += 6386
            t += 38765
        per = scan_rayleigh_periodicity(ts_us)
        tm = analyze_timing_and_superframe(ts_us)
        cls = classify_channel_confidence(
            raw_packets=len(ts_us),
            valid_packets=len(ts_us),
            zero_err_pct=100.0,
            delta_rssi_db=0.0,
            r_max=per["r_max"],
        )
        self.assertEqual(cls, "true_tx_continuous")
        self.assertIsNotNone(tm["superframe_r_gap"])
        self.assertGreater(tm["superframe_r_gap"], 0.90)
        self.assertAlmostEqual(tm["short_dt_median_us"], 6386.0, delta=5.0)

    def test_op_id_hypothesis_discrimination_and_abstention(self) -> None:
        # Case A: Clean bytewise mod-256 across 3 pairs with carry positions exercised
        pairs_add = [
            {"tx_label": "TX2", "rx_label": "RX2", "tx_id_hex": "A09080", "rx_id_hex": "708090", "op_id_hex": "101010"},
            {"tx_label": "TX3", "rx_label": "RX3", "tx_id_hex": "112233", "rx_id_hex": "445566", "op_id_hex": "557799"},
            {"tx_label": "TX2", "rx_label": "RX3", "tx_id_hex": "A09080", "rx_id_hex": "445566", "op_id_hex": "E4E5E6"},
        ]
        ev = evaluate_op_id_hypotheses(pairs_add, include_unit1_baseline=True)
        self.assertEqual(ev["surviving_closed_form_models"], ["bytewise_add_mod256"])
        self.assertEqual(ev["models"]["carry24_be_add"]["status"], "FALSIFIED")
        self.assertEqual(ev["models"]["bytewise_xor"]["status"], "FALSIFIED")
        self.assertEqual(ev["models"]["tx_only_derived"]["status"], "FALSIFIED")
        self.assertEqual(ev["models"]["rx_only_derived"]["status"], "FALSIFIED")
        self.assertIsNone(ev["abstention"])

        # Case B: XOR model instead of addition -> bytewise_add falsified
        pairs_xor = [
            {"tx_label": "TX2", "rx_label": "RX2", "tx_id_hex": "102030", "rx_id_hex": "010203", "op_id_hex": "112233"},
            {"tx_label": "TX3", "rx_label": "RX3", "tx_id_hex": "FF00AA", "rx_id_hex": "0F0F0F", "op_id_hex": "F00FA5"},
            {"tx_label": "TX2", "rx_label": "RX3", "tx_id_hex": "102030", "rx_id_hex": "0F0F0F", "op_id_hex": "1F2F3F"},
        ]
        ev_xor = evaluate_op_id_hypotheses(pairs_xor, include_unit1_baseline=False)
        self.assertEqual(ev_xor["surviving_closed_form_models"], ["bytewise_xor"])

        # Case C: Insufficient pairs (N < 3) -> explicit abstention
        ev_small = evaluate_op_id_hypotheses([], include_unit1_baseline=True)
        self.assertIsNotNone(ev_small["abstention"])
        self.assertIn("INSUFFICIENT_EVIDENCE", ev_small["abstention"])

    def test_oscillator_vs_protocol_timing_classifier(self) -> None:
        self.assertEqual(classify_oscillator_vs_protocol(5007.0, 5006.0)["classification"], "crystal_oscillator_band")
        self.assertEqual(classify_oscillator_vs_protocol(5050.0, 5006.0)["classification"], "rc_ceramic_oscillator_band")
        self.assertEqual(classify_oscillator_vs_protocol(5300.0, 5006.0)["classification"], "protocol_or_revision_variant")

    def test_end_to_end_synthetic_campaign_decision_tree_freeze_and_score(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            # Synthetic devices: TX2=A09080, RX2=708090 -> OP=101010; TX3=112233, RX3=445566 -> OP=557799
            # Cross-pair TX2+RX3 -> OP=E4E5E6
            rx2_ts = [i * 6386 for i in range(120)]
            tx2_ts = [i * 5359 for i in range(120)]
            op_ts = [i * 5006 for i in range(120)]

            captures = []

            def add_cap(exp_id, phase, tx, rx, ctx, ch, neg, hex_p, ts, rssi):
                rel = f"{phase}/{exp_id}_CH{ch}.log"
                _write_synthetic_log(tdir / rel, ch, hex_p, ts, rssi)
                captures.append(
                    {
                        "capture_id": f"{exp_id}_CH{ch}",
                        "experiment_id": exp_id,
                        "phase": phase,
                        "active_tx": tx,
                        "active_rx": rx,
                        "pairing_context": ctx,
                        "channel": ch,
                        "is_negative_control": neg,
                        "duration_s": 10,
                        "log_path": rel,
                    }
                )

            # Phase 1
            add_cap("E1_RX2_SOLO", "P1", "NONE", "RX2", "solo_rx", 51, False, _make_rx_beacon_cf_hex("708090"), rx2_ts, -32)
            add_cap("E1_RX2_SOLO", "P1", "NONE", "RX2", "solo_rx", 49, True, _make_rx_beacon_cf_hex("708090"), [], -99)
            add_cap("E2_RX3_SOLO", "P1", "NONE", "RX3", "solo_rx", 51, False, _make_rx_beacon_cf_hex("445566"), rx2_ts, -33)
            add_cap("E3_RX2_POWERCYCLE", "P1", "NONE", "RX2", "restart_check", 51, False, _make_rx_beacon_cf_hex("708090"), rx2_ts, -32)

            # Phase 2
            add_cap("E4_TX2_SOLO", "P2", "TX2", "NONE", "solo_tx", 50, False, _make_tx_bind_cf_hex("A09080", [52, 55, 77, 81], "EDEDED"), tx2_ts, -34)
            add_cap("E5_TX3_SOLO", "P2", "TX3", "NONE", "solo_tx", 50, False, _make_tx_bind_cf_hex("112233", [52, 55, 77, 81], "EDEDED"), tx2_ts, -35)
            add_cap("E6_TX2_RESTART", "P2", "TX2", "NONE", "restart_check", 50, False, _make_tx_bind_cf_hex("A09080", [52, 55, 77, 81], "EDEDED"), tx2_ts, -34)

            # Phase 3
            add_cap("E7_PAIR_TX2_RX2", "P3", "TX2", "RX2", "factory_pair", 52, False, _make_tx_op_cf_hex("101010"), op_ts, -35)
            add_cap("E8_PAIR_TX3_RX3", "P3", "TX3", "RX3", "factory_pair", 52, False, _make_tx_op_cf_hex("557799"), op_ts, -35)

            # Phase 4
            add_cap("E9_CROSSPAIR_TX2_RX3", "P4", "TX2", "RX3", "cross_pair_fresh", 52, False, _make_tx_op_cf_hex("E4E5E6"), op_ts, -35)

            mpath = tdir / "capture_manifest.json"
            mpath.write_text(json.dumps({"schema_version": "1.0.0", "captures": captures}), encoding="utf-8")

            analysis = analyze_manifest(mpath)
            self.assertFalse(analysis["negative_control_contaminated"])
            self.assertEqual(analysis["scope_summary"]["freq_table_scope"], "universal")
            self.assertEqual(analysis["scope_summary"]["split_bind_scope"], "universal")
            self.assertEqual(analysis["op_id_evaluation"]["surviving_closed_form_models"], ["bytewise_add_mod256"])

            rec = recommend_next_experiment(analysis)
            self.assertEqual(rec["action"], "FREEZE_PREDICTIONS")
            self.assertEqual(rec["next_experiment_id"], "E10_HELDOUT_TX4_RX4")

            # Freeze predictions and score a valid held-out TX4/RX4
            frozen = freeze_predictions(analysis, held_out_tx="TX4", held_out_rx="RX4", training_manifest_sha256="abc")
            held_obs = {
                "negative_control_contaminated": False,
                "min_valid_packets": 120,
                "tx_zero_err_pct": 99.2,
                "rx_zero_err_pct": 100.0,
                "tx_bind_ch": 50,
                "rx_bind_ch": 51,
                "tx_id_hex": "314159",
                "rx_id_hex": "265358",
                "op_id_hex": "5794B1",  # bytewise (31+26=57, 41+53=94, 59+58=B1)
                "hop_table": [52, 55, 77, 81],
                "primary_op_ch": 52,
                "timings_us": {
                    "tx_bind_period_us": 5361.0,
                    "rx_beacon_period_us": 6388.0,
                    "rx_superframe_period_us": 109700.0,
                    "op_slot_period_us": 5008.0,
                },
                "op_dup_tail_pct": 99.5,
                "rx_autonomous_beacon": True,
                "pair_transitions_to_op": True,
            }
            scored = score_held_out(frozen, held_obs)
            self.assertTrue(scored["freeze_sha256_verified"])
            self.assertEqual(scored["overall_verdict"], "VALIDATED_GENERALIZATION")
            self.assertEqual(scored["pass_count"], 7)
            self.assertEqual(scored["fail_count"], 0)

            # Tamper detection test
            tampered = json.loads(json.dumps(frozen))
            tampered["domains"]["SPLIT_BIND"]["rx_bind_ch"] = 52
            with self.assertRaises(ValueError):
                score_held_out(tampered, held_obs)

    def test_decision_tree_conditional_and_abstention_paths(self) -> None:
        # Negative control contaminated -> ABSTAIN
        rec_neg = recommend_next_experiment({"completed_experiments": [], "negative_control_contaminated": True})
        self.assertEqual(rec_neg["action"], "ABSTAIN")

        # Revision anomaly -> STOP_REVISION_DETECTED
        rec_rev = recommend_next_experiment(
            {
                "completed_experiments": ["E1_RX2_SOLO"],
                "negative_control_contaminated": False,
                "rx_devices": {"RX2": {"revision_anomaly": True}},
                "tx_devices": {},
            }
        )
        self.assertEqual(rec_rev["action"], "STOP_REVISION_DETECTED")

        # CH51 unverified after Phase 1 -> conditional C1_WIDE_BIND_SCAN
        rec_c1 = recommend_next_experiment(
            {
                "completed_experiments": ["E1_RX2_SOLO", "E2_RX3_SOLO", "E3_RX2_POWERCYCLE"],
                "negative_control_contaminated": False,
                "rx_devices": {
                    "RX2": {"bind_channels_true_tx": [], "revision_anomaly": False},
                    "RX3": {"bind_channels_true_tx": [51], "revision_anomaly": False},
                },
                "tx_devices": {},
            }
        )
        self.assertEqual(rec_c1["action"], "RUN_CONDITIONAL")
        self.assertEqual(rec_c1["next_experiment_id"], "C1_WIDE_BIND_SCAN")

    def test_powershell_scripts_cli_compatibility_and_safety(self) -> None:
        driver = (MD_DIR / "scripts" / "Invoke-MultiDeviceCapture.ps1").read_text(encoding="utf-8")
        preset = (MD_DIR / "scripts" / "Run-PhasePreset.ps1").read_text(encoding="utf-8")

        # Exact mpm_bench_capture.py CLI flags
        for token in ('"-p", $Port', '"-b", "$Baud"', '"--log", $logFullPath', '"exec"', '"--listen", "$sec"'):
            self.assertIn(token, driver)
        # Mandatory Port, safety switch, DryRun support, and no hardcoded personal COM ports (COM1..COM20)
        self.assertIn("[Parameter(Mandatory = $true)]", driver)
        self.assertIn("[switch]$PropellersRemoved", driver)
        self.assertIn("[switch]$DryRun", driver)
        self.assertIn("SAFETY STOP", driver)
        for p_num in range(1, 20):
            self.assertNotIn(f"COM{p_num}", driver)
            self.assertNotIn(f"COM{p_num}", preset)
        # All 5 essential phases + 4 conditional presets present
        for ph in (
            "Phase1_SoloBeacons",
            "Phase2_SoloTxBind",
            "Phase3_FactoryPairs",
            "Phase4_CrossPair",
            "Phase5_HeldOut",
            "Conditional_WideBindScan",
            "Conditional_RebindRepeat",
            "Conditional_SecondCrossPair",
            "Conditional_RetainedStartup",
        ):
            self.assertIn(ph, preset)


if __name__ == "__main__":
    unittest.main()
