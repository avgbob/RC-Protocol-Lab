"""Build clean, deterministic historical and synthetic fixtures under fixtures/."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List

from .checksum import crc8_compute


def build_all_fixtures(root_dir: Path) -> Dict[str, str]:
    hist_dir = root_dir / "fixtures" / "historical"
    synth_dir = root_dir / "fixtures" / "synthetic"
    hist_dir.mkdir(parents=True, exist_ok=True)
    synth_dir.mkdir(parents=True, exist_ok=True)

    written: Dict[str, str] = {}

    # 1. Historical F35 identity & row/traversal corpus (from EVIDENCE_MATRIX_FINAL_20261217.md)
    f35_corpus = {
        "source": "research/F35_SGF22_FINAL_20261217/EVIDENCE_MATRIX_FINAL_20261217.md",
        "evidence_kind": "HISTORICAL_REPLAY",
        "canonical_hop_table": [
            [12, 42, 27, 57],
            [15, 45, 30, 61],
            [18, 49, 33, 65],
            [21, 52, 36, 68],
            [24, 55, 39, 71],
        ],
        "stock_transmitters": [
            {
                "entry": "S1",
                "unit": "TX1",
                "id_hex": "080092",
                "id_bytes": [0x08, 0x00, 0x92],
                "flight_address_hex": "5508009214",
                "bind_address_hex": "5555555555",
                "bind_payload_hex": "A000000000080092",
                "observed_row": 4,
                "observed_channels_chronological": [24, 39, 55, 71],
                "observed_rank_perm": [1, 2, 3, 4],
                "status": "retrospective",
            },
            {
                "entry": "S2",
                "unit": "TX2",
                "id_hex": "0800B1",
                "id_bytes": [0x08, 0x00, 0xB1],
                "flight_address_hex": "550800B1FD",
                "bind_address_hex": "5555555555",
                "bind_payload_hex": "A0000000000800B1",
                "observed_row": 0,
                "observed_channels_chronological": [12, 57, 42, 27],
                "observed_rank_perm": [1, 4, 3, 2],
                "status": "retrospective",
            },
        ],
        "direct_row_tests": [
            {"entry": "B", "id_hex": "080292", "id_bytes": [0x08, 0x02, 0x92], "observed_row": 1, "status": "prospective_held_out"},
            {"entry": "C1", "id_hex": "080192", "id_bytes": [0x08, 0x01, 0x92], "observed_row": 0, "status": "prospective_held_out"},
            {"entry": "C2", "id_hex": "080191", "id_bytes": [0x08, 0x01, 0x91], "observed_row": 4, "status": "prospective_held_out"},
            {"entry": "D", "id_hex": "880092", "id_bytes": [0x88, 0x00, 0x92], "observed_row": 1, "status": "prospective_held_out"},
            {"entry": "F", "id_hex": "0802F7", "id_bytes": [0x08, 0x02, 0xF7], "observed_row": 1, "status": "prospective_held_out"},
        ],
        "receiver_recovery_tests": [
            {"entry": "R1", "id_bytes": [0x08, 0x00, 0xB1], "observed_row": 0, "observed_rank_perm": [1, 4, 3, 2], "split": "exploratory"},
            {"entry": "R2", "id_bytes": [0x08, 0x00, 0x92], "observed_row": 4, "observed_rank_perm": [1, 2, 3, 4], "split": "exploratory"},
            {"entry": "R3", "id_bytes": [0x08, 0x00, 0x97], "observed_row": 4, "observed_rank_perm": [1, 4, 2, 3], "split": "exploratory"},
            {"entry": "R4", "id_bytes": [0x08, 0x00, 0x8E], "observed_row": 0, "observed_rank_perm": [1, 2, 3, 4], "split": "exploratory"},
            {"entry": "R5", "id_bytes": [0x08, 0x00, 0x94], "observed_row": 1, "observed_rank_perm": [1, 3, 2, 4], "split": "exploratory"},
            {"entry": "R7", "id_bytes": [0x08, 0x00, 0x95], "observed_row": 2, "observed_rank_perm": [1, 4, 3, 2], "split": "exploratory"},
            {"entry": "R8", "id_bytes": [0x08, 0x00, 0x90], "observed_row": 2, "observed_rank_perm": [1, 3, 2, 4], "split": "exploratory"},
            {"entry": "R9", "id_bytes": [0x08, 0x00, 0x96], "observed_row": 3, "observed_rank_perm": [1, 2, 3, 4], "split": "exploratory"},
            {"entry": "R11", "id_bytes": [0x2F, 0x00, 0x3D], "observed_row": 3, "observed_rank_perm": [1, 3, 2, 4], "split": "prospective_held_out"},
            {"entry": "R12", "id_bytes": [0x08, 0x00, 0x93], "observed_row": 0, "observed_rank_perm": [1, 4, 2, 3], "split": "prospective_held_out"},
            {"entry": "R13", "id_bytes": [0x09, 0x00, 0x91], "observed_row": 4, "observed_rank_perm": [1, 2, 3, 4], "split": "prospective_held_out"},
            {"entry": "R14", "id_bytes": [0x08, 0x05, 0x92], "observed_row": 4, "observed_rank_perm": [1, 4, 2, 3], "split": "prospective_held_out"},
        ],
        "timing_reference": {
            "bind_period_us": 15910,
            "flight_period_us": 3970,
            "packets_per_dwell": 2,
            "channels_per_tour": 4,
            "tour_period_us": 31760,
            "bind_channel": 28,
            "rx_blackout_summary": [
                {"gap_ms": 20.0, "mode": "frozen", "recovery_steps": 0.0, "tx_observed_outage_ms": 48.0},
                {"gap_ms": 35.0, "mode": "frozen", "recovery_steps": 0.0, "tx_observed_outage_ms": 63.0},
                {"gap_ms": 45.0, "mode": "frozen", "recovery_steps": 1.0, "tx_observed_outage_ms": 74.0},
                {"gap_ms": 85.0, "mode": "frozen", "recovery_steps": 2.0, "tx_observed_outage_ms": 114.0},
                {"gap_ms": 45.0, "mode": "advancing", "recovery_steps": 1.0, "tx_observed_outage_ms": 75.0},
                {"gap_ms": 85.0, "mode": "advancing", "recovery_steps": 2.0, "tx_observed_outage_ms": 113.0},
            ],
        },
        "non_f35_sgf22_captures": [
            {"variant": "T28", "selector_class": 3, "status": "retrospective_correlated"},
            {"variant": "J20", "selector_class": 3, "status": "retrospective_correlated"},
            {"variant": "CX10", "selector_class": 3, "status": "retrospective_correlated"},
        ],
    }

    p_f35 = hist_dir / "f35_sgf22_corpus.json"
    p_f35.write_text(json.dumps(f35_corpus, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    written["f35_sgf22_corpus"] = str(p_f35)

    # 2. Synthetic non-SGF22 XN297 protocol fixture (4-byte ID, 6-row affine table, 10-bit packed sticks, sum8 checksum)
    synth_proto = {
        "protocol_name": "SYNTH_XN297_PROTO_ALPHA",
        "evidence_kind": "SYNTHETIC_SIMULATION",
        "id_length": 4,
        "row_rule": "uint8(id[0]+id[1]+id[3]) % 6",
        "hop_table": [
            [10 + 4 * r + off for off in (0, 14, 28, 42)]
            for r in range(6)
        ],
        "address_crc8_poly": "0x31",
        "checksum": "sum8(payload[0:9]) + 0x5A at payload[9]",
        "control_encoding": "10-bit little-endian packed channels",
        "sample_units": [
            {
                "unit": "U1",
                "id_bytes": [0x12, 0x34, 0x56, 0x78],
                "crc8": crc8_compute(bytes([0xAA, 0x12, 0x34, 0x56, 0x78]), 0x31, 0x00),
            },
            {
                "unit": "U2",
                "id_bytes": [0x90, 0xA0, 0x01, 0x80],
                "crc8": crc8_compute(bytes([0xAA, 0x90, 0xA0, 0x01, 0x80]), 0x31, 0x00),
            },
        ],
    }
    p_synth = synth_dir / "synth_non_sgf22_alpha.json"
    p_synth.write_text(json.dumps(synth_proto, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    written["synth_non_sgf22_alpha"] = str(p_synth)

    return written
