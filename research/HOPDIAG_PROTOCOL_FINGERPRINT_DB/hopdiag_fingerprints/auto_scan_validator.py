"""Validation pipeline for the real unknown transmitter (AUTO_SCAN_01 through AUTO_SCAN_01(10).log).

Strictly separates MEASURED facts from DERIVED mathematical properties, INFERRED hypotheses,
and UNRESOLVED gaps. Never fabricates log lines if raw AUTO_SCAN_01*.log files are absent.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from .decoders.bitstream import (
    bit_reverse_bytes,
    bytes_to_bits,
    enumerate_alignments,
    find_repeating_byte_alignments,
    invert_bytes,
    shift_left_bits,
)
from .decoders.ssv7241_bk2425 import FQ777_BIND_ADDR_AIR, FQ777_BIND_ADDR_REG
from .schema import DERIVED, INFERRED, MEASURED, UNRESOLVED, UnknownCaptureObservation
from .similarity import query_similarity

# Exact stated observations from the prompt (no fabricated packets)
STATED_AUTO_SCAN_OBSERVATIONS = UnknownCaptureObservation(
    capture_id="AUTO_SCAN_01_CUMULATIVE_1_TO_10",
    startup_freqs_mhz=[2450.0],
    operational_freqs_mhz=[2452.0],
    bitrate_kbps=250.0,
    modulation=None,  # Not directly measured by SDR demodulator in stated observations
    operational_period_us=5000.0,
    operational_period_tolerance_pct=20.0,
    raw_prefix_hex="CD CF CF CF CF",
    alt_alignment_pattern_hex="E7",
    stable_raw_bytes_min=34,
    stable_raw_bytes_max=35,
    changing_regions_on_single_control=2,  # "Multiple separated regions change with aileron movement"
    repeatable_center_packets=True,
    signal_disappears_on_tx_off=True,
    notes=[
        "Startup activity at 2450 MHz (ch 50)",
        "Operational activity at 2452 MHz (ch 52)",
        "Structured captures at 250 kbps",
        "Approximately 5 ms operational timing",
        "Stable raw prefix CD CF CF CF CF",
        "Alternative bit alignment containing a repeating E7 pattern",
        "Approximately 34-35 stable raw bytes",
        "Multiple separated regions change with aileron movement",
        "Repeatable return-to-center packets",
        "Signal disappears when the transmitter is switched off",
    ],
)


def parse_auto_scan_log_dir(log_dir: Path) -> Dict[str, Any]:
    """Ingest any AUTO_SCAN_01*.log files present in log_dir without fabricating missing files."""
    log_dir = Path(log_dir)
    if not log_dir.is_dir():
        return {"raw_logs_present": False, "files_found": [], "parsed_packets_hex": []}

    files = sorted(
        [p for p in log_dir.glob("*.log") if "auto_scan" in p.name.lower()],
        key=lambda p: p.name,
    )
    if not files:
        return {"raw_logs_present": False, "files_found": [], "parsed_packets_hex": []}

    hex_line_re = re.compile(r"\b(?:[0-9A-Fa-f]{2}[\s:]+){7,}[0-9A-Fa-f]{2}\b")
    packets: List[str] = []
    for f in files:
        txt = f.read_text(errors="replace")
        for m in hex_line_re.finditer(txt):
            cleaned = "".join(ch for ch in m.group(0) if ch in "0123456789abcdefABCDEF").upper()
            if len(cleaned) >= 16:
                packets.append(cleaned)
    return {
        "raw_logs_present": True,
        "files_found": [f.name for f in files],
        "parsed_packets_hex": packets,
    }


def analyze_prefix_bit_alignments(prefix_hex: str = "CD CF CF CF CF") -> Dict[str, Any]:
    """Exact mathematical analysis of CD CF CF CF CF across all 8 bit shifts, reversal, and inversion."""
    raw = bytes.fromhex(prefix_hex.replace(" ", ""))
    raw_bits = bytes_to_bits(raw)
    all_views = [v.to_dict() for v in enumerate_alignments(raw)]
    repeating = find_repeating_byte_alignments(raw, min_run=3)

    # Check exact relationship to FQ777_bind_addr = {E7, E7, E7, E7, 67} (air order: 67 E7 E7 E7 E7)
    # Shift CD CF CF CF CF right by 1 bit (equivalently shift left by 7 bits, or prepend leading 0/1 bit):
    prepend_0 = shift_left_bits(bytes([0x00]) + raw, 7)  # 0 + 1100110 1|1100111 1|... = 66 E7 E7 E7 E7
    prepend_1 = shift_left_bits(bytes([0x01]) + raw, 7)  # 1 + 1100110 1|1100111 1|... = E6 E7 E7 E7 E7

    # Also check 2x oversampling hypothesis (if actual TX bitrate were 125 kbps sampled at 250 kbps)
    # In 2x oversampling, every bit doubles: 0 -> 00, 1 -> 11.
    # 0xCF = 11001111 = (11)(00)(11)(11) -> 1011 = 0xB!! Repeating 0xBB -> 1011 1011!
    # 0xE7 = 11100111 -> shifted by 1 bit from 0xCF: (1)(11)(00)(11)(1) -> still 2-bit runs (00, 111111? No: 11001111 repeated is 11 00 1111 11 00 1111 = 6 ones, 2 zeros!)
    # Wait: let's compute exact run-length spectrum of repeated 0xCF!
    run_lengths: List[int] = []
    cur = raw_bits[0]
    cnt = 1
    for ch in raw_bits[1:]:
        if ch == cur:
            cnt += 1
        else:
            run_lengths.append(cnt)
            cur = ch
            cnt = 1
    run_lengths.append(cnt)

    return {
        "input_hex": raw.hex().upper(),
        "input_bits": raw_bits,
        "bit_run_lengths": run_lengths,
        "prepend_0_shift_right_1_hex": prepend_0.hex().upper(),
        "prepend_1_shift_right_1_hex": prepend_1.hex().upper(),
        "fq777_bind_addr_air_hex": FQ777_BIND_ADDR_AIR.hex().upper(),
        "fq777_bind_addr_reg_hex": FQ777_BIND_ADDR_REG.hex().upper(),
        "hamming_dist_prepend0_vs_fq777_air": sum(
            (a ^ b).bit_count() for a, b in zip(prepend_0, FQ777_BIND_ADDR_AIR)
        ),
        "repeating_alignments": repeating,
        "all_32_alignment_views": all_views,
    }


def validate_auto_scan(
    db: Dict[str, Any],
    log_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Run full deterministic validation against AUTO_SCAN_01 observations (and raw logs if present)."""
    log_info = parse_auto_scan_log_dir(log_dir) if log_dir else {
        "raw_logs_present": False,
        "files_found": [],
        "parsed_packets_hex": [],
    }

    obs = UnknownCaptureObservation(**STATED_AUTO_SCAN_OBSERVATIONS.to_dict())
    if log_info["parsed_packets_hex"]:
        obs.raw_packets_hex = log_info["parsed_packets_hex"]

    prefix_analysis = analyze_prefix_bit_alignments("CD CF CF CF CF")
    sim_report = query_similarity(db, obs, top_k=12)

    # Extract all 250 kbps protocols from the database for transparent comparison
    all_250k = [
        {
            "protocol_macro": p["protocol_macro"],
            "protocol_name": p["protocol_name"],
            "source_file": p["source_file"],
            "emulated_chipset": p["features"]["emulated_chipset"]["value"],
            "periods_us": p["features"]["packet_timing"]["value"].get("periods_us", []),
            "packet_lengths_bytes": p["features"]["packet_timing"]["value"].get("packet_lengths_bytes", []),
            "freqs_mhz": p["features"]["frequency_hopping"]["value"].get("freqs_mhz", [])[:12],
            "static_addresses": [a["hex"] for a in p["features"]["addresses"]["value"].get("static_addresses", [])][:4],
        }
        for p in db["protocols"]
        if 250.0 in ((p["features"]["modulation_phy"]["value"] or {}).get("bitrates_kbps") or [])
    ]

    # Explicit epistemic ledger
    epistemic_ledger = [
        {
            "statement": "Startup RF activity observed at 2450 MHz (ch 50) and operational activity at 2452 MHz (ch 52).",
            "status": MEASURED,
        },
        {
            "statement": "Structured captures obtained at 250 kbps with ~5 ms operational period, ~34-35 stable raw bytes, repeatable return-to-center packets, multiple separated aileron-changing regions, and disappearance on TX power-off.",
            "status": MEASURED,
        },
        {
            "statement": "Raw prefix CD CF CF CF CF is bit-identical to 66 E7 E7 E7 E7 (or E6 E7 E7 E7 E7) shifted left by 1 bit; 0xCF rotated right by 1 bit is exactly 0xE7 (11001111 -> 11100111).",
            "status": DERIVED,
        },
        {
            "statement": "66 E7 E7 E7 E7 differs from FQ777/XBM-37 on-air bind address 67 E7 E7 E7 E7 (register order E7 E7 E7 E7 67) by exactly 1 bit (LSB of byte 0: 0x66 vs 0x67).",
            "status": DERIVED,
        },
        {
            "statement": "In upstream FQ777_nrf24l01.ino, FQ777/XBM-37 uses 250 kbps, 2000 us callback period, 3x consecutive 12-byte packed NRF24L01 writes (36 bytes total per burst!), and hop channels {77, 67, 39, 7} (FQ777) or {73, 52, 38, 7} (XBM-37) — note 2452 MHz (ch 52 = 0x34) is literally hop_ch[XBM37][1]!",
            "status": DERIVED,
        },
        {
            "statement": "Possible SSV7241 / BK2425 / NRF24L01-250k family relationship (e.g. an XBM-37/FQ777-related or SSV7241-derived protocol, or a 250 kbps NRF24/BK2425 protocol sharing the default 0xE7 address prefix).",
            "status": INFERRED,
        },
        {
            "statement": "Contradictions/gaps preventing an exact FQ777/XBM-37 match: (a) 2450 MHz (ch 50) is NOT in FQ777 {77,67,39,7} or XBM-37 {73,52,38,7}; (b) 5 ms operational timing differs from FQ777's 2 ms callback (unless monitoring 1 of 4 channels every 8 ms or a modified 5 ms variant); (c) 66 E7 E7 E7 E7 vs 67 E7 E7 E7 E7 has a 1-bit difference; (d) raw AUTO_SCAN_01(1..10).log files were not present in the repository or box filesystem, so SSV7241 CRC-16 (init 0x3C18) and ssv_xor[] could not yet be verified against actual captured payload bytes.",
            "status": UNRESOLVED,
        },
    ]

    return {
        "raw_log_ingestion": log_info,
        "prefix_bit_alignment_analysis": prefix_analysis,
        "all_250kbps_upstream_protocols_count": len(all_250k),
        "all_250kbps_upstream_protocols": all_250k,
        "similarity_report": sim_report,
        "epistemic_ledger": epistemic_ledger,
    }
