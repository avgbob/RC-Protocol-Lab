"""Offline multi-device passive RF analyzer, EIG/decision-tree recommender, and held-out validator.

Consumes mpm_bench_capture.py logs and capture_manifest.json, reuses the independently verified
CC2500 K=3 (7,5) FEC + 4x4 interleaver + TI PN9 + dual-CRC decoder, and produces:
  - Role-separated (TX vs RX) per-capture & per-device comparison reports
  - Generalized multi-metric channel-confidence classifications (no hardcoded 102.4 ms)
  - Operational ID competing-formula evaluation
  - Timing / oscillator-variation separation
  - Deterministic non-AI next-experiment recommendations with stopping & abstention rules
  - Cryptographically frozen held-out predictions and blind scoring
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
import sys
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

# Ensure parent HOPDIAG_PROTOCOL_FINGERPRINT_DB package root is importable when run as a script
_DB_ROOT = Path(__file__).resolve().parents[2]
if str(_DB_ROOT) not in sys.path:
    sys.path.insert(0, str(_DB_ROOT))

from hopdiag_fingerprints.decoders.cc2500_fec import (  # noqa: E402
    decode_cc2500_fec_interleaved,
    encode_cc2500_fec_interleaved,
)
from hopdiag_fingerprints.mpm_bench_parser import parse_mpm_bench_log  # noqa: E402

SYNC_5B = bytes.fromhex("E6E7E7E7E7")

UNIT1_BASELINE: Dict[str, Any] = {
    "tx_label": "TX1",
    "rx_label": "RX1",
    "tx_id_hex": "22E456",
    "rx_id_hex": "63E1E7",
    "op_id_hex": "85C53D",
    "hop_table": [52, 55, 77, 81],
    "tx_bind_ch": 50,
    "rx_bind_ch": 51,
    "primary_op_ch": 52,
    "timings_us": {
        "tx_bind_period_us": 5359.0,
        "rx_beacon_period_us": 6386.0,
        "rx_superframe_period_us": 109665.0,
        "rx_superframe_gap_us": 38765.0,
        "op_slot_period_us": 5006.0,
        "op_dup_spacing_us": 1312.0,
    },
}


def crc16_modbus(data: bytes) -> int:
    """Standard CRC-16/MODBUS (reflected poly 0xA001, init 0xFFFF)."""
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if (crc & 1) else (crc >> 1)
    return crc & 0xFFFF


def cf_aligned_to_e7_coded(cf_bytes: bytes) -> bytes:
    """Convert 1-bit-early cfcfcfcf-aligned raw bytes into 30-byte E7-aligned coded payload.

    On-air E6 E7 E7 E7 E7 + 99 C7 ... shifted left by 1 bit produces CF CF CF CF + 33 8F ...,
    so prepending a single '1' bit restores the 240-bit (30-byte) E7-aligned coded block.
    """
    if len(cf_bytes) < 30:
        raise ValueError(f"Expected >= 30 raw bytes, got {len(cf_bytes)}")
    raw_30 = cf_bytes[:30]
    val = int.from_bytes(raw_30, "big")
    e7_val = (1 << 239) | (val >> 1)
    return e7_val.to_bytes(30, "big")


def e7_coded_to_cf_aligned(e7_coded: bytes, tail_bytes: bytes = b"") -> bytes:
    """Inverse helper: convert 30-byte E7-aligned coded bytes (+ optional tail) into cfcfcfcf-aligned bytes."""
    if len(e7_coded) != 30:
        raise ValueError("e7_coded must be 30 bytes")
    full = e7_coded + tail_bytes
    bits = "".join(f"{b:08b}" for b in full)
    shifted = bits[1:] + "0"
    n_bytes = len(shifted) // 8
    return bytes(int(shifted[i * 8 : (i + 1) * 8], 2) for i in range(n_bytes))


def has_bit_tolerant_dup_tail(raw_bytes: bytes) -> bool:
    """Check bytes 35..39 of a 40-byte cf-aligned capture for back-to-back duplicate preamble/sync."""
    if len(raw_bytes) < 40:
        return False
    tail = raw_bytes[35:40]
    # Look for E6/E7/CF-like sync signature within <= 2 bit errors across 3 consecutive bytes
    targets = (bytes.fromhex("AAE6E7E7"), bytes.fromhex("55CDCFCF"), bytes.fromhex("E6E7E7E7"), bytes.fromhex("CDCFCFCF"))
    for start in range(0, len(tail) - 2):
        window = tail[start : start + 4]
        if len(window) < 4:
            continue
        for tgt in targets:
            bit_errs = sum(bin(a ^ b).count("1") for a, b in zip(window, tgt))
            if bit_errs <= 3:
                return True
    return False


@dataclass(frozen=True)
class DecodedPacketRecord:
    """Single decoded packet with role and family classification."""

    timestamp_us: int
    rssi_dbm: int
    channel: Optional[int]
    outer_crc_ok: bool
    inner_crc_ok: bool
    viterbi_errors: int
    plaintext_hex: str
    origin: str  # "TX_ORIGIN" | "RX_ORIGIN" | "CRC_FAIL" | "UNKNOWN_VALID"
    family: str  # "BIND_UNPAIRED" | "BIND_PAIRED" | "BIND_ACK_RX" | "OP_CONTROL" | "UNKNOWN_VALID" | "CRC_FAIL"
    tx_id_hex: Optional[str] = None
    rx_id_hex: Optional[str] = None
    op_id_hex: Optional[str] = None
    hop_table: Optional[Tuple[int, int, int, int]] = None
    has_dup_tail: bool = False


def decode_and_classify_raw_packet(
    hex_data: str,
    timestamp_us: int,
    rssi_dbm: int,
    channel: Optional[int],
    sync_cmd: Optional[str] = "cfcfcfcf",
) -> DecodedPacketRecord:
    """Decode one @raw hex payload using verified CC2500 FEC + dual-CRC pipeline."""
    raw = bytes.fromhex(hex_data)
    if len(raw) < 30:
        return DecodedPacketRecord(
            timestamp_us=timestamp_us,
            rssi_dbm=rssi_dbm,
            channel=channel,
            outer_crc_ok=False,
            inner_crc_ok=False,
            viterbi_errors=999,
            plaintext_hex="",
            origin="CRC_FAIL",
            family="CRC_FAIL",
        )

    use_cf = (sync_cmd is None) or ("cf" in sync_cmd.lower())
    coded = cf_aligned_to_e7_coded(raw) if use_cf else raw[:30]
    dec = decode_cc2500_fec_interleaved(coded, sync_prefix=SYNC_5B)
    if dec is None or not dec.crc_ok:
        # Fallback: try direct E7 alignment if CF failed
        if use_cf:
            dec_alt = decode_cc2500_fec_interleaved(raw[:30], sync_prefix=SYNC_5B)
            if dec_alt is not None and dec_alt.crc_ok:
                dec = dec_alt
    if dec is None or not dec.crc_ok:
        return DecodedPacketRecord(
            timestamp_us=timestamp_us,
            rssi_dbm=rssi_dbm,
            channel=channel,
            outer_crc_ok=False,
            inner_crc_ok=False,
            viterbi_errors=dec.viterbi_errors if dec else 999,
            plaintext_hex=dec.plaintext.hex().upper() if dec else "",
            origin="CRC_FAIL",
            family="CRC_FAIL",
        )

    pt = dec.plaintext
    pt_hex = pt.hex().upper()
    inner_calc = crc16_modbus(pt[5:12])
    inner_rx = (pt[1] << 8) | pt[12]
    inner_ok = (inner_calc == inner_rx)
    dup_tail = has_bit_tolerant_dup_tail(raw)

    # RX-originated autonomous bind beacon: 20 CA DE <RX_ID[3]> D3 00 00 00 00 00 00 <CCITT[2]>
    if (
        not inner_ok
        and len(pt) == 15
        and pt[0] == 0x20
        and pt[1] == 0xCA
        and pt[2] == 0xDE
        and pt[6] == 0xD3
        and pt[7:13] == bytes(6)
    ):
        return DecodedPacketRecord(
            timestamp_us=timestamp_us,
            rssi_dbm=rssi_dbm,
            channel=channel,
            outer_crc_ok=True,
            inner_crc_ok=False,
            viterbi_errors=dec.viterbi_errors,
            plaintext_hex=pt_hex,
            origin="RX_ORIGIN",
            family="BIND_ACK_RX",
            rx_id_hex=pt[3:6].hex().upper(),
            has_dup_tail=dup_tail,
        )

    # TX-originated dual-CRC frames
    if inner_ok and len(pt) == 15 and pt[0] == 0x20:
        id_hex = pt[2:5].hex().upper()
        tail3 = pt[9:12].hex().upper()
        # Distinguish bind vs operational:
        # Operational neutral/active control has pt[6..8] centered around 0x80 (controls) or dup tail present
        # Bind frames have 4 valid RF channels in pt[5..8] (0..83) and no dup tail; unpaired has EDEDED
        chs = (pt[5], pt[6], pt[7], pt[8])
        looks_like_bind_channels = all(0 <= c <= 83 for c in chs) and len(set(chs)) >= 2
        if tail3 == "EDEDED" and looks_like_bind_channels:
            return DecodedPacketRecord(
                timestamp_us=timestamp_us,
                rssi_dbm=rssi_dbm,
                channel=channel,
                outer_crc_ok=True,
                inner_crc_ok=True,
                viterbi_errors=dec.viterbi_errors,
                plaintext_hex=pt_hex,
                origin="TX_ORIGIN",
                family="BIND_UNPAIRED",
                tx_id_hex=id_hex,
                rx_id_hex="EDEDED",
                hop_table=chs,
                has_dup_tail=dup_tail,
            )
        if looks_like_bind_channels and not dup_tail and (channel == 50 or pt[9] != 0x00):
            return DecodedPacketRecord(
                timestamp_us=timestamp_us,
                rssi_dbm=rssi_dbm,
                channel=channel,
                outer_crc_ok=True,
                inner_crc_ok=True,
                viterbi_errors=dec.viterbi_errors,
                plaintext_hex=pt_hex,
                origin="TX_ORIGIN",
                family="BIND_PAIRED",
                tx_id_hex=id_hex,
                rx_id_hex=tail3,
                hop_table=chs,
                has_dup_tail=dup_tail,
            )
        return DecodedPacketRecord(
            timestamp_us=timestamp_us,
            rssi_dbm=rssi_dbm,
            channel=channel,
            outer_crc_ok=True,
            inner_crc_ok=True,
            viterbi_errors=dec.viterbi_errors,
            plaintext_hex=pt_hex,
            origin="TX_ORIGIN",
            family="OP_CONTROL",
            op_id_hex=id_hex,
            has_dup_tail=dup_tail,
        )

    return DecodedPacketRecord(
        timestamp_us=timestamp_us,
        rssi_dbm=rssi_dbm,
        channel=channel,
        outer_crc_ok=True,
        inner_crc_ok=inner_ok,
        viterbi_errors=dec.viterbi_errors,
        plaintext_hex=pt_hex,
        origin="UNKNOWN_VALID",
        family="UNKNOWN_VALID",
        has_dup_tail=dup_tail,
    )


def rayleigh_r(timestamps_s: Sequence[float], period_s: float) -> float:
    """Compute Rayleigh resultant vector length R in [0, 1] at period_s."""
    n = len(timestamps_s)
    if n < 2 or period_s <= 0:
        return 0.0
    two_pi_over_t = (2.0 * math.pi) / period_s
    t0 = timestamps_s[0]
    cx = 0.0
    cy = 0.0
    for t in timestamps_s:
        ang = (t - t0) * two_pi_over_t
        cx += math.cos(ang)
        cy += math.sin(ang)
    return math.hypot(cx, cy) / n


def scan_rayleigh_periodicity(
    timestamps_us: Sequence[int],
    *,
    min_period_ms: float = 20.0,
    max_period_ms: float = 500.0,
) -> Dict[str, Any]:
    """Generalized Rayleigh periodogram over [min_period_ms, max_period_ms] (no hardcoded period).

    Scans uniformly in frequency (f = 1/T) so narrow spectral peaks across the full band are
    captured without missing aliased or arbitrary environmental gating periods.
    """
    if len(timestamps_us) < 10:
        return {"r_max": None, "peak_period_ms": None, "n_samples": len(timestamps_us)}

    ts_s = [t * 1e-6 for t in sorted(timestamps_us)]
    span_s = ts_s[-1] - ts_s[0]
    if span_s < 0.2:
        return {"r_max": None, "peak_period_ms": None, "n_samples": len(ts_s)}

    # Subsample evenly for fast coarse scan, then refine top peaks on full sample set
    max_coarse = 250
    if len(ts_s) > max_coarse:
        step = len(ts_s) / max_coarse
        coarse_ts = [ts_s[int(i * step)] for i in range(max_coarse)]
    else:
        coarse_ts = ts_s

    f_min = 1000.0 / max_period_ms
    f_max = 1000.0 / min_period_ms
    df = min(0.05, 1.0 / (4.0 * max(span_s, 1.0)))
    n_steps = max(200, min(2500, int((f_max - f_min) / df) + 1))
    df_actual = (f_max - f_min) / n_steps

    top_candidates: List[Tuple[float, float]] = []
    for i in range(n_steps + 1):
        f = f_min + i * df_actual
        r = rayleigh_r(coarse_ts, 1.0 / f)
        if len(top_candidates) < 6:
            top_candidates.append((r, f))
            top_candidates.sort(reverse=True)
        elif r > top_candidates[-1][0]:
            top_candidates[-1] = (r, f)
            top_candidates.sort(reverse=True)

    # Fine refinement on full timestamp set around top coarse peaks
    best_r = -1.0
    best_f = f_min
    for _, f_center in top_candidates:
        lo = max(f_min, f_center - 2.0 * df_actual)
        hi = min(f_max, f_center + 2.0 * df_actual)
        for k in range(25):
            f = lo + (hi - lo) * (k / 24.0)
            r = rayleigh_r(ts_s, 1.0 / f)
            if r > best_r:
                best_r = r
                best_f = f

    return {
        "r_max": round(best_r, 4),
        "peak_period_ms": round(1000.0 / best_f, 4),
        "n_samples": len(ts_s),
        "scan_band_ms": [min_period_ms, max_period_ms],
    }


def analyze_timing_and_superframe(timestamps_us: Sequence[int]) -> Dict[str, Any]:
    """Compute short-slot cadence and detect periodic superframe silent gaps."""
    if len(timestamps_us) < 5:
        return {
            "short_dt_median_us": None,
            "short_dt_p10_us": None,
            "short_dt_p90_us": None,
            "gap_count": 0,
            "gap_median_us": None,
            "superframe_period_ms": None,
            "superframe_r_gap": None,
            "superframe_slots_est": None,
        }

    ts = sorted(timestamps_us)
    dts = [ts[i + 1] - ts[i] for i in range(len(ts) - 1) if ts[i + 1] > ts[i]]
    if not dts:
        return {
            "short_dt_median_us": None,
            "short_dt_p10_us": None,
            "short_dt_p90_us": None,
            "gap_count": 0,
            "gap_median_us": None,
            "superframe_period_ms": None,
            "superframe_r_gap": None,
            "superframe_slots_est": None,
        }

    # Short intervals: filter to plausible single-slot range (2,000..9,500 us)
    short_dts = sorted(dt for dt in dts if 2000 <= dt <= 9500)
    if not short_dts:
        short_dts = sorted(dts)
    med_short = statistics.median(short_dts)
    p10 = short_dts[max(0, int(0.10 * (len(short_dts) - 1)))]
    p90 = short_dts[min(len(short_dts) - 1, int(0.90 * (len(short_dts) - 1)))]

    # Superframe silent gaps: > 2.5x short slot and < 200 ms
    gap_thresh = 2.5 * med_short
    gap_dts: List[int] = []
    gap_onsets_us: List[int] = []
    for i in range(len(ts) - 1):
        dt = ts[i + 1] - ts[i]
        if gap_thresh < dt < 200_000:
            gap_dts.append(dt)
            gap_onsets_us.append(ts[i])

    sf_period_ms: Optional[float] = None
    sf_r_gap: Optional[float] = None
    sf_slots: Optional[int] = None
    if len(gap_onsets_us) >= 5:
        gap_intervals = [
            gap_onsets_us[i + 1] - gap_onsets_us[i]
            for i in range(len(gap_onsets_us) - 1)
            if 20_000 <= (gap_onsets_us[i + 1] - gap_onsets_us[i]) <= 500_000
        ]
        if gap_intervals:
            sf_us = statistics.median(gap_intervals)
            sf_period_ms = round(sf_us / 1000.0, 3)
            sf_r_gap = round(rayleigh_r([g * 1e-6 for g in gap_onsets_us], sf_us * 1e-6), 4)
            sf_slots = int(round(sf_us / med_short))

    return {
        "short_dt_median_us": round(float(med_short), 2),
        "short_dt_p10_us": round(float(p10), 2),
        "short_dt_p90_us": round(float(p90), 2),
        "gap_count": len(gap_dts),
        "gap_median_us": round(float(statistics.median(gap_dts)), 2) if gap_dts else None,
        "superframe_period_ms": sf_period_ms,
        "superframe_r_gap": sf_r_gap,
        "superframe_slots_est": sf_slots,
    }


def classify_channel_confidence(
    *,
    raw_packets: int,
    valid_packets: int,
    zero_err_pct: Optional[float],
    delta_rssi_db: Optional[float],
    r_max: Optional[float],
) -> str:
    """Generalized multi-metric channel confidence classifier (no hardcoded interference period)."""
    if raw_packets == 0 and valid_packets == 0:
        return "zero_packet_control"
    if (
        valid_packets >= 50
        and zero_err_pct is not None
        and zero_err_pct >= 95.0
        and (delta_rssi_db is None or delta_rssi_db >= -8.0)
        and (r_max is None or r_max <= 0.30)
    ):
        return "true_tx_continuous"
    if valid_packets > 0 and (
        (r_max is not None and r_max >= 0.65)
        or (delta_rssi_db is not None and delta_rssi_db <= -15.0)
        or (zero_err_pct is not None and zero_err_pct < 85.0)
    ):
        return "gated_off_channel_bleedthrough"
    return "ambiguous_insufficient"


def evaluate_op_id_hypotheses(
    pairs: Sequence[Dict[str, str]],
    *,
    include_unit1_baseline: bool = True,
) -> Dict[str, Any]:
    """Evaluate competing operational-ID mathematical models across observed (TX, RX, OP) tuples."""
    all_pairs = list(pairs)
    if include_unit1_baseline:
        has_u1 = any(
            p.get("tx_label") == "TX1" and p.get("rx_label") == "RX1" for p in all_pairs
        )
        if not has_u1:
            all_pairs.insert(
                0,
                {
                    "tx_label": UNIT1_BASELINE["tx_label"],
                    "rx_label": UNIT1_BASELINE["rx_label"],
                    "tx_id_hex": UNIT1_BASELINE["tx_id_hex"],
                    "rx_id_hex": UNIT1_BASELINE["rx_id_hex"],
                    "op_id_hex": UNIT1_BASELINE["op_id_hex"],
                },
            )

    def check_formula(fn) -> Tuple[int, int]:
        matches = 0
        for p in all_pairs:
            tx = bytes.fromhex(p["tx_id_hex"])
            rx = bytes.fromhex(p["rx_id_hex"])
            op = bytes.fromhex(p["op_id_hex"])
            if fn(tx, rx) == op:
                matches += 1
        return matches, len(all_pairs)

    formulas = {
        "bytewise_add_mod256": lambda t, r: bytes((a + b) & 0xFF for a, b in zip(t, r)),
        "carry24_be_add": lambda t, r: ((int.from_bytes(t, "big") + int.from_bytes(r, "big")) & 0xFFFFFF).to_bytes(3, "big"),
        "carry24_le_add": lambda t, r: ((int.from_bytes(t, "little") + int.from_bytes(r, "little")) & 0xFFFFFF).to_bytes(3, "little"),
        "bytewise_xor": lambda t, r: bytes(a ^ b for a, b in zip(t, r)),
        "bytewise_sub_tx_rx": lambda t, r: bytes((a - b) & 0xFF for a, b in zip(t, r)),
    }

    results: Dict[str, Any] = {}
    for name, fn in formulas.items():
        m, tot = check_formula(fn)
        results[name] = {
            "matches": m,
            "total": tot,
            "status": "CONSISTENT" if tot > 0 and m == tot else "FALSIFIED",
        }

    # Check TX-only / RX-only invariance and session-randomness
    by_tx: Dict[str, set] = defaultdict(set)
    by_rx: Dict[str, set] = defaultdict(set)
    by_pair: Dict[Tuple[str, str], set] = defaultdict(set)
    carry_positions = [0, 0, 0]
    distinct_pairs = set()

    for p in all_pairs:
        by_tx[p["tx_id_hex"]].add(p["op_id_hex"])
        by_rx[p["rx_id_hex"]].add(p["op_id_hex"])
        by_pair[(p["tx_id_hex"], p["rx_id_hex"])].add(p["op_id_hex"])
        distinct_pairs.add((p["tx_id_hex"], p["rx_id_hex"]))
        t = bytes.fromhex(p["tx_id_hex"])
        r = bytes.fromhex(p["rx_id_hex"])
        for i in range(3):
            if t[i] + r[i] >= 256:
                carry_positions[i] += 1

    tx_only_falsified = any(len(ops) > 1 for ops in by_tx.values())
    rx_only_falsified = any(len(ops) > 1 for ops in by_rx.values())
    session_random_observed = any(len(ops) > 1 for ops in by_pair.values())

    results["tx_only_derived"] = {
        "status": "FALSIFIED" if tx_only_falsified else "UNTESTED_OR_CONSISTENT",
        "multi_rx_tx_tested": any(len(ops) > 0 for ops in by_tx.values()) and tx_only_falsified,
    }
    results["rx_only_derived"] = {
        "status": "FALSIFIED" if rx_only_falsified else "UNTESTED_OR_CONSISTENT",
        "multi_tx_rx_tested": any(len(ops) > 0 for ops in by_rx.values()) and rx_only_falsified,
    }
    results["session_random"] = {
        "status": "SUPPORTED" if session_random_observed else "UNSUPPORTED",
    }

    surviving = [
        k for k in ("bytewise_add_mod256", "carry24_be_add", "carry24_le_add", "bytewise_xor", "bytewise_sub_tx_rx")
        if results[k]["status"] == "CONSISTENT"
    ]

    abstention: Optional[str] = None
    if len(distinct_pairs) < 3:
        abstention = "INSUFFICIENT_EVIDENCE: fewer than 3 distinct (TX, RX) pairings observed."
    elif sum(1 for c in carry_positions if c > 0) < 2 and "bytewise_add_mod256" in surviving:
        abstention = "ABSTAIN_CARRY_AMBIGUOUS: fewer than 2 byte positions exercised tx[i]+rx[i]>=256."
    elif not surviving and not session_random_observed:
        abstention = "INSUFFICIENT_EVIDENCE: deterministic non-additive OP_ID; do not overfit formula on N<5."

    return {
        "distinct_pair_count": len(distinct_pairs),
        "carry_positions_exercised": carry_positions,
        "models": results,
        "surviving_closed_form_models": surviving,
        "abstention": abstention,
    }


def classify_oscillator_vs_protocol(observed_us: float, reference_us: float) -> Dict[str, Any]:
    """Separate crystal/RC oscillator drift from genuine protocol timing differences."""
    if reference_us <= 0:
        return {"delta_pct": None, "delta_ppm": None, "classification": "INSUFFICIENT_EVIDENCE"}
    delta_pct = 100.0 * (observed_us - reference_us) / reference_us
    delta_ppm = delta_pct * 10_000.0
    abs_pct = abs(delta_pct)
    if abs_pct <= 0.05:
        cls = "crystal_oscillator_band"
    elif abs_pct <= 1.50:
        cls = "rc_ceramic_oscillator_band"
    elif abs_pct <= 2.00:
        cls = "borderline_recheck"
    else:
        cls = "protocol_or_revision_variant"
    return {
        "observed_us": round(observed_us, 2),
        "reference_us": round(reference_us, 2),
        "delta_pct": round(delta_pct, 4),
        "delta_ppm": round(delta_ppm, 1),
        "classification": cls,
    }


def analyze_log_file(log_path: Path, channel_hint: Optional[int] = None) -> Dict[str, Any]:
    """Parse and decode one mpm_bench_capture.py log file with TX vs RX separation."""
    lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
    parsed = parse_mpm_bench_log(lines, deduplicate_sessions=True)
    decoded: List[DecodedPacketRecord] = []
    for pkt in parsed.raw_packets:
        ch = pkt.channel if pkt.channel is not None else channel_hint
        decoded.append(
            decode_and_classify_raw_packet(
                pkt.hex_data,
                timestamp_us=pkt.seq,
                rssi_dbm=pkt.rssi_dbm,
                channel=ch,
                sync_cmd=pkt.sync_cmd,
            )
        )

    def summarize_role(role_pkts: List[DecodedPacketRecord]) -> Dict[str, Any]:
        if not role_pkts:
            return {
                "valid_packets": 0,
                "zero_err_packets": 0,
                "zero_err_pct": None,
                "median_rssi_dbm": None,
                "dup_tail_pct": None,
                "families": {},
                "tx_ids": [],
                "rx_ids": [],
                "op_ids": [],
                "hop_tables": [],
                "timing": analyze_timing_and_superframe([]),
                "periodicity": scan_rayleigh_periodicity([]),
            }
        zero_err = sum(1 for p in role_pkts if p.viterbi_errors == 0)
        rssis = [p.rssi_dbm for p in role_pkts]
        dups = sum(1 for p in role_pkts if p.has_dup_tail)
        ts = [p.timestamp_us for p in role_pkts]
        return {
            "valid_packets": len(role_pkts),
            "zero_err_packets": zero_err,
            "zero_err_pct": round(100.0 * zero_err / len(role_pkts), 2),
            "median_rssi_dbm": round(float(statistics.median(rssis)), 1),
            "dup_tail_pct": round(100.0 * dups / len(role_pkts), 2),
            "families": dict(Counter(p.family for p in role_pkts)),
            "tx_ids": sorted({p.tx_id_hex for p in role_pkts if p.tx_id_hex}),
            "rx_ids": sorted({p.rx_id_hex for p in role_pkts if p.rx_id_hex and p.rx_id_hex != "EDEDED"}),
            "op_ids": sorted({p.op_id_hex for p in role_pkts if p.op_id_hex}),
            "hop_tables": [list(t) for t in sorted({p.hop_table for p in role_pkts if p.hop_table})],
            "timing": analyze_timing_and_superframe(ts),
            "periodicity": scan_rayleigh_periodicity(ts),
        }

    tx_pkts = [p for p in decoded if p.origin == "TX_ORIGIN"]
    rx_pkts = [p for p in decoded if p.origin == "RX_ORIGIN"]
    unk_pkts = [p for p in decoded if p.origin == "UNKNOWN_VALID"]
    fail_pkts = [p for p in decoded if p.origin == "CRC_FAIL"]

    return {
        "raw_packets": len(decoded),
        "outer_crc_valid": len(tx_pkts) + len(rx_pkts) + len(unk_pkts),
        "crc_fail": len(fail_pkts),
        "unknown_valid": len(unk_pkts),
        "tx_origin": summarize_role(tx_pkts),
        "rx_origin": summarize_role(rx_pkts),
    }


def analyze_manifest(
    manifest_path: Path,
    *,
    exclude_held_out: bool = False,
    held_out_devices: Sequence[str] = ("TX4", "RX4"),
) -> Dict[str, Any]:
    """Analyze all captures in capture_manifest.json and produce cross-device comparisons."""
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    base = manifest_path.parent
    held_set = set(held_out_devices)

    captures_out: List[Dict[str, Any]] = []
    # Group by experiment_id to compute relative RSSI within each fixed-geometry sweep
    by_exp: Dict[str, List[Dict[str, Any]]] = defaultdict(list)

    for rec in manifest.get("captures", []):
        if exclude_held_out and (
            rec.get("active_tx") in held_set
            or rec.get("active_rx") in held_set
            or rec.get("pairing_context") == "held_out"
        ):
            continue
        log_file = base / rec["log_path"]
        stats = analyze_log_file(log_file, channel_hint=rec.get("channel"))
        entry = {**rec, "stats": stats}
        captures_out.append(entry)
        by_exp[rec["experiment_id"]].append(entry)

    # Compute relative RSSI and channel confidence per experiment sweep
    for exp_id, entries in by_exp.items():
        for role_key in ("tx_origin", "rx_origin"):
            peak_rssi = None
            for e in entries:
                med = e["stats"][role_key]["median_rssi_dbm"]
                if med is not None and (peak_rssi is None or med > peak_rssi):
                    peak_rssi = med
            for e in entries:
                rs = e["stats"][role_key]
                med = rs["median_rssi_dbm"]
                delta = round(med - peak_rssi, 1) if (med is not None and peak_rssi is not None) else None
                rs["delta_rssi_db"] = delta
                rs["channel_confidence"] = classify_channel_confidence(
                    raw_packets=e["stats"]["raw_packets"],
                    valid_packets=rs["valid_packets"],
                    zero_err_pct=rs["zero_err_pct"],
                    delta_rssi_db=delta,
                    r_max=rs["periodicity"]["r_max"],
                )

    # Aggregate per-device discoveries (starting with Unit 1 baseline)
    tx_devices: Dict[str, Dict[str, Any]] = {
        "TX1": {
            "ids_observed": [UNIT1_BASELINE["tx_id_hex"]],
            "hop_tables": [UNIT1_BASELINE["hop_table"]],
            "bind_channels_true_tx": [UNIT1_BASELINE["tx_bind_ch"]],
            "restart_stable": True,
            "revision_anomaly": False,
        }
    }
    rx_devices: Dict[str, Dict[str, Any]] = {
        "RX1": {
            "ids_observed": [UNIT1_BASELINE["rx_id_hex"]],
            "bind_channels_true_tx": [UNIT1_BASELINE["rx_bind_ch"]],
            "powercycle_stable": True,
            "revision_anomaly": False,
        }
    }
    observed_pairs: List[Dict[str, str]] = []
    pair_primary_channels: Dict[Tuple[str, str], List[int]] = defaultdict(list)
    neg_ctrl_contaminated = False
    completed_experiments = sorted({e["experiment_id"] for e in captures_out})

    for e in captures_out:
        tx_lbl = e.get("active_tx", "NONE")
        rx_lbl = e.get("active_rx", "NONE")
        ch = e.get("channel")
        st = e["stats"]

        if e.get("is_negative_control"):
            for rk in ("tx_origin", "rx_origin"):
                if st[rk]["valid_packets"] > 0 and (
                    (st[rk]["delta_rssi_db"] is not None and st[rk]["delta_rssi_db"] > -15.0)
                    or (st[rk]["periodicity"]["r_max"] is not None and st[rk]["periodicity"]["r_max"] < 0.50)
                ):
                    neg_ctrl_contaminated = True

        if rx_lbl != "NONE" and st["rx_origin"]["valid_packets"] > 0:
            d = rx_devices.setdefault(
                rx_lbl,
                {"ids_observed": [], "bind_channels_true_tx": [], "powercycle_stable": None, "revision_anomaly": False},
            )
            for rid in st["rx_origin"]["rx_ids"]:
                if rid not in d["ids_observed"]:
                    d["ids_observed"].append(rid)
            if st["rx_origin"]["channel_confidence"] == "true_tx_continuous" and ch is not None:
                if ch not in d["bind_channels_true_tx"]:
                    d["bind_channels_true_tx"].append(ch)
            if e.get("pairing_context") == "restart_check":
                d["powercycle_stable"] = (len(d["ids_observed"]) == 1)

        if tx_lbl != "NONE" and st["tx_origin"]["valid_packets"] > 0:
            d = tx_devices.setdefault(
                tx_lbl,
                {"ids_observed": [], "hop_tables": [], "bind_channels_true_tx": [], "restart_stable": None, "revision_anomaly": False},
            )
            for tid in st["tx_origin"]["tx_ids"]:
                if tid not in d["ids_observed"]:
                    d["ids_observed"].append(tid)
            for ht in st["tx_origin"]["hop_tables"]:
                if ht not in d["hop_tables"]:
                    d["hop_tables"].append(ht)
            if (
                st["tx_origin"]["channel_confidence"] == "true_tx_continuous"
                and ch is not None
                and ("BIND_PAIRED" in st["tx_origin"]["families"] or "BIND_UNPAIRED" in st["tx_origin"]["families"])
            ):
                if ch not in d["bind_channels_true_tx"]:
                    d["bind_channels_true_tx"].append(ch)
            if e.get("pairing_context") == "restart_check":
                d["restart_stable"] = (len(d["ids_observed"]) == 1)

            if rx_lbl != "NONE" and st["tx_origin"]["op_ids"] and st["tx_origin"]["channel_confidence"] == "true_tx_continuous":
                if ch is not None and ch not in pair_primary_channels[(tx_lbl, rx_lbl)]:
                    pair_primary_channels[(tx_lbl, rx_lbl)].append(ch)
                tx_id = tx_devices.get(tx_lbl, {}).get("ids_observed", [None])[0]
                rx_id = rx_devices.get(rx_lbl, {}).get("ids_observed", [None])[0]
                if tx_id and rx_id:
                    for oid in st["tx_origin"]["op_ids"]:
                        observed_pairs.append(
                            {
                                "tx_label": tx_lbl,
                                "rx_label": rx_lbl,
                                "tx_id_hex": tx_id,
                                "rx_id_hex": rx_id,
                                "op_id_hex": oid,
                            }
                        )

        if st["unknown_valid"] > 10:
            if tx_lbl != "NONE" and tx_lbl in tx_devices:
                tx_devices[tx_lbl]["revision_anomaly"] = True
            if rx_lbl != "NONE" and rx_lbl in rx_devices:
                rx_devices[rx_lbl]["revision_anomaly"] = True

    op_eval = evaluate_op_id_hypotheses(observed_pairs, include_unit1_baseline=True)

    # Determine hop-table scope
    all_tables = {tuple(ht) for d in tx_devices.values() for ht in d["hop_tables"]}
    if len(tx_devices) < 3 or not all_tables:
        freq_scope = "INSUFFICIENT_EVIDENCE"
    elif len(all_tables) == 1:
        freq_scope = "universal"
    else:
        freq_scope = "tx_specific"

    # Determine split-bind universality
    rx_bind_chs = {c for d in rx_devices.values() for c in d["bind_channels_true_tx"]}
    tx_bind_chs = {c for d in tx_devices.values() for c in d["bind_channels_true_tx"]}
    if len(rx_devices) >= 3 and len(tx_devices) >= 3 and rx_bind_chs == {51} and tx_bind_chs == {50}:
        split_bind_scope = "universal"
    elif rx_bind_chs and tx_bind_chs and (rx_bind_chs != {51} or tx_bind_chs != {50}):
        split_bind_scope = "shifted_or_variant"
    else:
        split_bind_scope = "INSUFFICIENT_EVIDENCE"

    return {
        "completed_experiments": completed_experiments,
        "negative_control_contaminated": neg_ctrl_contaminated,
        "tx_devices": tx_devices,
        "rx_devices": rx_devices,
        "observed_pairs": observed_pairs,
        "pair_primary_channels": {f"{k[0]}+{k[1]}": v for k, v in pair_primary_channels.items()},
        "op_id_evaluation": op_eval,
        "scope_summary": {
            "freq_table_scope": freq_scope,
            "split_bind_scope": split_bind_scope,
        },
        "captures": captures_out,
    }


def recommend_next_experiment(analysis: Dict[str, Any]) -> Dict[str, Any]:
    """Deterministic, non-AI adaptive decision tree implementing ADAPTIVE_EXPERIMENT_DECISION_TREE.md."""
    done = set(analysis.get("completed_experiments", []))
    tx_devs = analysis.get("tx_devices", {})
    rx_devs = analysis.get("rx_devices", {})
    op_eval = analysis.get("op_id_evaluation", {})
    abstentions: List[str] = []

    if analysis.get("negative_control_contaminated"):
        return {
            "action": "ABSTAIN",
            "next_experiment_id": None,
            "reason": "Negative-control channel contaminated (unexpected strong/continuous traffic on CH49). Recalibrate geometry before proceeding.",
            "abstentions": ["NEGATIVE_CONTROL_CONTAMINATED"],
        }

    # Check for silent HW/FW revision anomalies
    for lbl, d in {**tx_devs, **rx_devs}.items():
        if d.get("revision_anomaly"):
            return {
                "action": "STOP_REVISION_DETECTED",
                "next_experiment_id": "C1_WIDE_BIND_SCAN",
                "reason": f"Device {lbl} produced anomalous/unclassified frames suggesting a hardware/firmware revision.",
                "abstentions": [f"REVISION_ANOMALY:{lbl}"],
            }

    # Phase 1: Solo RX Beacons
    for exp_id in ("E1_RX2_SOLO", "E2_RX3_SOLO", "E3_RX2_POWERCYCLE"):
        if exp_id not in done:
            return {
                "action": "RUN_NEXT",
                "next_experiment_id": exp_id,
                "reason": "Essential Phase 1 solo receiver beacon capture required.",
                "abstentions": abstentions,
            }

    # Verify RX2/RX3 achieved true_tx_continuous on CH51
    for rx_lbl in ("RX2", "RX3"):
        if 51 not in rx_devs.get(rx_lbl, {}).get("bind_channels_true_tx", []):
            if f"C1_WIDE_BIND_SCAN_{rx_lbl}" not in done and "C1_WIDE_BIND_SCAN" not in done:
                return {
                    "action": "RUN_CONDITIONAL",
                    "next_experiment_id": "C1_WIDE_BIND_SCAN",
                    "reason": f"{rx_lbl} did not verify true_tx_continuous on CH51; sweep CH45..CH56.",
                    "abstentions": [f"CH51_UNVERIFIED:{rx_lbl}"],
                }

    # Phase 2: Solo TX Bind
    for exp_id in ("E4_TX2_SOLO", "E5_TX3_SOLO", "E6_TX2_RESTART"):
        if exp_id not in done:
            return {
                "action": "RUN_NEXT",
                "next_experiment_id": exp_id,
                "reason": "Essential Phase 2 solo transmitter bind & restart capture required.",
                "abstentions": abstentions,
            }

    for tx_lbl in ("TX2", "TX3"):
        if 50 not in tx_devs.get(tx_lbl, {}).get("bind_channels_true_tx", []):
            if f"C1_WIDE_BIND_SCAN_{tx_lbl}" not in done and "C1_WIDE_BIND_SCAN" not in done:
                return {
                    "action": "RUN_CONDITIONAL",
                    "next_experiment_id": "C1_WIDE_BIND_SCAN",
                    "reason": f"{tx_lbl} did not verify true_tx_continuous on CH50; sweep CH45..CH56.",
                    "abstentions": [f"CH50_UNVERIFIED:{tx_lbl}"],
                }

    # Phase 3: Factory Pairs
    for exp_id in ("E7_PAIR_TX2_RX2", "E8_PAIR_TX3_RX3"):
        if exp_id not in done:
            return {
                "action": "RUN_NEXT",
                "next_experiment_id": exp_id,
                "reason": "Essential Phase 3 factory-pair operational capture required.",
                "abstentions": abstentions,
            }

    # Phase 4: Minimal Cross-Pair
    if "E9_CROSSPAIR_TX2_RX3" not in done:
        return {
            "action": "RUN_NEXT",
            "next_experiment_id": "E9_CROSSPAIR_TX2_RX3",
            "reason": "Essential Phase 4 minimal cross-pair required to separate OP_ID and FREQ_TABLE scope.",
            "abstentions": abstentions,
        }

    # Conditional checks after E9
    surviving = op_eval.get("surviving_closed_form_models", [])
    if "bytewise_add_mod256" not in surviving and "C2_REBIND_REPEAT" not in done:
        return {
            "action": "RUN_CONDITIONAL",
            "next_experiment_id": "C2_REBIND_REPEAT",
            "reason": "OP_ID disagreed with bytewise_add_mod256; repeat TX2+RX3 bind to separate random vs deterministic hash.",
            "abstentions": ["OP_ID_UNRESOLVED"],
        }

    if op_eval.get("abstention") and "CARRY_AMBIGUOUS" in op_eval["abstention"] and "C3_SECOND_CROSSPAIR_TX3_RX2" not in done:
        return {
            "action": "RUN_CONDITIONAL",
            "next_experiment_id": "C3_SECOND_CROSSPAIR_TX3_RX2",
            "reason": "Insufficient carry-triggering byte positions across E7-E9; run reciprocal cross-pair TX3+RX2.",
            "abstentions": [op_eval["abstention"]],
        }

    # Phase 5: Held-Out Gate
    held_done = any(e.startswith("E10_HELDOUT") for e in done)
    if not held_done:
        if op_eval.get("abstention"):
            abstentions.append(op_eval["abstention"])
        return {
            "action": "FREEZE_PREDICTIONS",
            "next_experiment_id": "E10_HELDOUT_TX4_RX4",
            "reason": "Phases 1-4 complete. Freeze predictions_tx4_rx4.json with SHA-256 and commit BEFORE running Phase 5.",
            "abstentions": abstentions,
        }

    return {
        "action": "STOP_COMPLETE",
        "next_experiment_id": None,
        "reason": "All essential discovery phases and held-out validation complete.",
        "abstentions": [op_eval["abstention"]] if op_eval.get("abstention") else [],
    }


def _canonical_sha256(obj: Dict[str, Any]) -> str:
    payload = json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def freeze_predictions(
    analysis: Dict[str, Any],
    *,
    held_out_tx: str = "TX4",
    held_out_rx: str = "RX4",
    training_manifest_sha256: str = "",
) -> Dict[str, Any]:
    """Generate a cryptographically frozen held-out prediction artifact."""
    op_eval = analysis["op_id_evaluation"]
    surviving = op_eval["surviving_closed_form_models"]
    tx_devs = analysis["tx_devices"]
    rx_devs = analysis["rx_devices"]
    scope = analysis["scope_summary"]

    op_pred = (
        {"prediction_mode": "FORMULA", "formula": surviving[0]}
        if len(surviving) == 1 and not op_eval.get("abstention")
        else {"prediction_mode": "ABSTAIN", "reason": op_eval.get("abstention") or "multiple_or_zero_models"}
    )

    split_pred = (
        {"prediction_mode": "EXACT", "tx_bind_ch": 50, "rx_bind_ch": 51}
        if scope["split_bind_scope"] == "universal"
        else {"prediction_mode": "ABSTAIN", "reason": f"split_bind_scope={scope['split_bind_scope']}"}
    )

    if scope["freq_table_scope"] == "universal":
        first_table = next(iter(tx_devs.values()))["hop_tables"][0]
        freq_pred: Dict[str, Any] = {
            "prediction_mode": "EXACT",
            "scope": "universal",
            "hop_table": first_table,
            "primary_op_ch": first_table[0],
        }
    elif scope["freq_table_scope"] == "tx_specific":
        freq_pred = {
            "prediction_mode": "FORMULA",
            "scope": "tx_specific",
            "rule": "primary_op_ch == advertised_hop_table[0]",
        }
    else:
        freq_pred = {"prediction_mode": "ABSTAIN", "reason": "insufficient_tx_units"}

    known_tx_ids = sorted({i for d in tx_devs.values() for i in d["ids_observed"]})
    known_rx_ids = sorted({i for d in rx_devs.values() for i in d["ids_observed"]})

    body: Dict[str, Any] = {
        "schema_version": "1.0.0",
        "held_out_tx": held_out_tx,
        "held_out_rx": held_out_rx,
        "training_manifest_sha256": training_manifest_sha256,
        "domains": {
            "ENCODING": {
                "prediction_mode": "EXACT",
                "min_zero_err_pct": 95.0,
                "tx_dual_crc": True,
                "rx_outer_crc_only": True,
            },
            "SPLIT_BIND": split_pred,
            "IDENTITY_UNIQUENESS": {
                "prediction_mode": "EXACT",
                "excluded_training_tx_ids": known_tx_ids,
                "excluded_training_rx_ids": known_rx_ids,
            },
            "OP_ID": op_pred,
            "FREQ_TABLE": freq_pred,
            "TIMING": {
                "prediction_mode": "RANGE",
                "tolerance_pct": 1.5,
                "reference_us": UNIT1_BASELINE["timings_us"],
                "min_op_dup_tail_pct": 90.0,
            },
            "BIND_BEHAVIOR": {
                "prediction_mode": "EXACT",
                "rx_autonomous_beacon": True,
                "pair_transitions_to_op": True,
            },
        },
    }
    body["freeze_sha256"] = _canonical_sha256(body)
    return body


def score_held_out(
    frozen_predictions: Dict[str, Any],
    held_out_observations: Dict[str, Any],
) -> Dict[str, Any]:
    """Verify cryptographic freeze integrity and blindly score held-out TX4/RX4 observations."""
    expected_sha = frozen_predictions.get("freeze_sha256")
    copy_no_sha = {k: v for k, v in frozen_predictions.items() if k != "freeze_sha256"}
    actual_sha = _canonical_sha256(copy_no_sha)
    if not expected_sha or actual_sha != expected_sha:
        raise ValueError("TAMPER_DETECTED: frozen_predictions freeze_sha256 mismatch!")

    domains = frozen_predictions["domains"]
    scores: Dict[str, str] = {}
    details: Dict[str, Any] = {}

    if held_out_observations.get("negative_control_contaminated"):
        for d in domains:
            scores[d] = "ABSTAIN_CAPTURE_QUALITY"
        return {
            "freeze_sha256_verified": True,
            "domain_scores": scores,
            "overall_verdict": "INCONCLUSIVE_ABSTAINED",
            "details": {"reason": "negative_control_contaminated"},
        }

    # 1. ENCODING
    enc_p = domains["ENCODING"]
    z_tx = held_out_observations.get("tx_zero_err_pct")
    z_rx = held_out_observations.get("rx_zero_err_pct")
    if z_tx is None or z_rx is None or held_out_observations.get("min_valid_packets", 0) < 50:
        scores["ENCODING"] = "ABSTAIN_CAPTURE_QUALITY"
    elif z_tx >= enc_p["min_zero_err_pct"] and z_rx >= enc_p["min_zero_err_pct"]:
        scores["ENCODING"] = "PASS"
    else:
        scores["ENCODING"] = "FAIL"

    # 2. SPLIT_BIND
    sb_p = domains["SPLIT_BIND"]
    if sb_p["prediction_mode"] == "ABSTAIN":
        scores["SPLIT_BIND"] = "ABSTAIN_PREREGISTERED"
    elif (
        held_out_observations.get("tx_bind_ch") == sb_p["tx_bind_ch"]
        and held_out_observations.get("rx_bind_ch") == sb_p["rx_bind_ch"]
    ):
        scores["SPLIT_BIND"] = "PASS"
    else:
        scores["SPLIT_BIND"] = "FAIL"

    # 3. IDENTITY_UNIQUENESS
    id_p = domains["IDENTITY_UNIQUENESS"]
    tx4_id = held_out_observations.get("tx_id_hex")
    rx4_id = held_out_observations.get("rx_id_hex")
    if not tx4_id or not rx4_id:
        scores["IDENTITY_UNIQUENESS"] = "ABSTAIN_CAPTURE_QUALITY"
    elif (
        tx4_id not in id_p["excluded_training_tx_ids"]
        and rx4_id not in id_p["excluded_training_rx_ids"]
    ):
        scores["IDENTITY_UNIQUENESS"] = "PASS"
    else:
        scores["IDENTITY_UNIQUENESS"] = "FAIL"

    # 4. OP_ID
    op_p = domains["OP_ID"]
    op4_id = held_out_observations.get("op_id_hex")
    if op_p["prediction_mode"] == "ABSTAIN":
        scores["OP_ID"] = "ABSTAIN_PREREGISTERED"
    elif not tx4_id or not rx4_id or not op4_id:
        scores["OP_ID"] = "ABSTAIN_CAPTURE_QUALITY"
    else:
        t = bytes.fromhex(tx4_id)
        r = bytes.fromhex(rx4_id)
        if op_p["formula"] == "bytewise_add_mod256":
            pred_op = bytes((a + b) & 0xFF for a, b in zip(t, r)).hex().upper()
        elif op_p["formula"] == "bytewise_xor":
            pred_op = bytes(a ^ b for a, b in zip(t, r)).hex().upper()
        else:
            pred_op = ""
        details["op_id_predicted"] = pred_op
        details["op_id_observed"] = op4_id
        scores["OP_ID"] = "PASS" if pred_op == op4_id.upper() else "FAIL"

    # 5. FREQ_TABLE
    ft_p = domains["FREQ_TABLE"]
    obs_table = held_out_observations.get("hop_table")
    obs_primary = held_out_observations.get("primary_op_ch")
    if ft_p["prediction_mode"] == "ABSTAIN":
        scores["FREQ_TABLE"] = "ABSTAIN_PREREGISTERED"
    elif not obs_table or obs_primary is None:
        scores["FREQ_TABLE"] = "ABSTAIN_CAPTURE_QUALITY"
    elif ft_p["scope"] == "universal":
        scores["FREQ_TABLE"] = (
            "PASS" if (list(obs_table) == ft_p["hop_table"] and obs_primary == ft_p["primary_op_ch"]) else "FAIL"
        )
    else:
        scores["FREQ_TABLE"] = "PASS" if (obs_primary == obs_table[0]) else "FAIL"

    # 6. TIMING
    tm_p = domains["TIMING"]
    obs_t = held_out_observations.get("timings_us", {})
    tol = tm_p["tolerance_pct"]
    checked = 0
    all_ok = True
    for key, ref_val in tm_p["reference_us"].items():
        if key in obs_t and obs_t[key] is not None:
            checked += 1
            if abs(100.0 * (obs_t[key] - ref_val) / ref_val) > tol:
                all_ok = False
    dup_pct = held_out_observations.get("op_dup_tail_pct")
    if dup_pct is not None and dup_pct < tm_p["min_op_dup_tail_pct"]:
        all_ok = False
    scores["TIMING"] = "ABSTAIN_CAPTURE_QUALITY" if checked < 3 else ("PASS" if all_ok else "FAIL")

    # 7. BIND_BEHAVIOR
    bb_p = domains["BIND_BEHAVIOR"]
    if (
        held_out_observations.get("rx_autonomous_beacon") == bb_p["rx_autonomous_beacon"]
        and held_out_observations.get("pair_transitions_to_op") == bb_p["pair_transitions_to_op"]
    ):
        scores["BIND_BEHAVIOR"] = "PASS"
    else:
        scores["BIND_BEHAVIOR"] = "FAIL"

    n_pass = sum(1 for v in scores.values() if v == "PASS")
    n_fail = sum(1 for v in scores.values() if v == "FAIL")
    scorable = n_pass + n_fail

    if scorable < 5:
        verdict = "INCONCLUSIVE_ABSTAINED"
    elif n_fail == 0:
        verdict = "VALIDATED_GENERALIZATION"
    elif n_fail >= 3 or scores.get("ENCODING") == "FAIL":
        verdict = "FALSIFIED_OR_REVISION"
    else:
        verdict = "PARTIAL_GENERALIZATION"

    return {
        "freeze_sha256_verified": True,
        "domain_scores": scores,
        "pass_count": n_pass,
        "fail_count": n_fail,
        "overall_verdict": verdict,
        "details": details,
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Multi-device HOPDIAG offline discovery analyzer.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_an = sub.add_parser("analyze", help="Decode manifest captures and output cross-device comparison JSON.")
    p_an.add_argument("--manifest", required=True, type=Path)
    p_an.add_argument("--out", type=Path, default=None)
    p_an.add_argument("--exclude-held-out", action="store_true")

    p_rec = sub.add_parser("recommend", help="Run deterministic decision tree to select next passive capture.")
    p_rec.add_argument("--manifest", required=True, type=Path)

    p_frz = sub.add_parser("freeze-predictions", help="Freeze held-out predictions with cryptographic SHA-256.")
    p_frz.add_argument("--manifest", required=True, type=Path)
    p_frz.add_argument("--held-out-tx", default="TX4")
    p_frz.add_argument("--held-out-rx", default="RX4")
    p_frz.add_argument("--out", required=True, type=Path)

    p_scr = sub.add_parser("score-held-out", help="Verify freeze SHA-256 and score held-out captures.")
    p_scr.add_argument("--predictions", required=True, type=Path)
    p_scr.add_argument("--observations", required=True, type=Path)

    args = ap.parse_args(argv)

    if args.cmd == "analyze":
        res = analyze_manifest(args.manifest, exclude_held_out=args.exclude_held_out)
        text = json.dumps(res, indent=2)
        if args.out:
            args.out.write_text(text + "\n", encoding="utf-8")
        else:
            print(text)
        return 0

    if args.cmd == "recommend":
        res = analyze_manifest(args.manifest)
        rec = recommend_next_experiment(res)
        print(json.dumps(rec, indent=2))
        return 0

    if args.cmd == "freeze-predictions":
        if args.out.exists():
            raise SystemExit(f"REFUSING OVERWRITE: frozen prediction file already exists at {args.out}")
        manifest_sha = hashlib.sha256(args.manifest.read_bytes()).hexdigest()
        res = analyze_manifest(
            args.manifest,
            exclude_held_out=True,
            held_out_devices=(args.held_out_tx, args.held_out_rx),
        )
        frozen = freeze_predictions(
            res,
            held_out_tx=args.held_out_tx,
            held_out_rx=args.held_out_rx,
            training_manifest_sha256=manifest_sha,
        )
        args.out.write_text(json.dumps(frozen, indent=2) + "\n", encoding="utf-8")
        print(f"Frozen predictions written to {args.out} (freeze_sha256={frozen['freeze_sha256']})")
        return 0

    if args.cmd == "score-held-out":
        preds = json.loads(args.predictions.read_text(encoding="utf-8"))
        obs = json.loads(args.observations.read_text(encoding="utf-8"))
        scored = score_held_out(preds, obs)
        print(json.dumps(scored, indent=2))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
