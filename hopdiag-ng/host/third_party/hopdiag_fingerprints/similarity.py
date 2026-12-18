"""Deterministic RF protocol and framing/encoding similarity engine.

Design invariants:
1. Missing observations are NEVER scored as contradictions (zero penalty).
2. Never forces a match: explicitly supports KNOWN_PROTOCOL_MATCH, KNOWN_FAMILY_VARIANT,
   KNOWN_PHY_UNKNOWN_PROTOCOL, and UNKNOWN_PHYSICAL_LAYER.
3. Ranks RF framing/encoding families independently of specific protocol matches.
4. Proposes the highest-separation next acquisition for HOPDIAG's deterministic planner.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from .decoders.bitstream import enumerate_alignments
from .schema import UnknownCaptureObservation


def _clean_hex(s: Optional[str]) -> bytes:
    if not s:
        return b""
    cleaned = "".join(ch for ch in s if ch in "0123456789abcdefABCDEF")
    if len(cleaned) % 2 == 1:
        cleaned = cleaned[:-1]
    return bytes.fromhex(cleaned) if cleaned else b""


def _prefix_matches_address_any_alignment(
    obs_prefix: bytes,
    alt_pattern: bytes,
    static_addrs_hex: List[str],
) -> Tuple[bool, str]:
    """Check whether observed raw prefix or alternate alignment matches a protocol's static address."""
    if not static_addrs_hex or (not obs_prefix and not alt_pattern):
        return False, ""
    obs_views = enumerate_alignments(obs_prefix) if obs_prefix else []
    for ahex in static_addrs_hex:
        ab = _clean_hex(ahex)
        if len(ab) < 3:
            continue
        # Test both register order and air (reversed byte) order
        for order_label, target in (("reg_order", ab), ("air_order", bytes(reversed(ab)))):
            for v in obs_views:
                if len(v.data) >= 3 and (v.data in target or target[: len(v.data)] == v.data or v.data[:3] in target):
                    return (
                        True,
                        f"prefix aligned (shift={v.shift}, rev={v.bit_reversed}, inv={v.inverted}, {order_label}) "
                        f"matches static addr {ahex}",
                    )
            if alt_pattern and len(alt_pattern) >= 1:
                # Check if repeating alt_pattern byte makes up >= 3 bytes of target
                rep_byte = alt_pattern[0]
                if target.count(rep_byte) >= 3:
                    return (
                        True,
                        f"repeating alt-alignment byte 0x{rep_byte:02X} appears {target.count(rep_byte)}x in static addr {ahex}",
                    )
    return False, ""


def _evaluate_protocol(proto: Dict[str, Any], obs: UnknownCaptureObservation) -> Dict[str, Any]:
    feats = proto["features"]
    phy = feats["modulation_phy"]["value"] or {}
    timing = feats["packet_timing"]["value"] or {}
    binding = feats["binding"]["value"] or {}
    freq = feats["frequency_hopping"]["value"] or {}
    addrs = feats["addresses"]["value"] or {}
    emu = feats["emulated_chipset"]["value"] or []
    whitening = feats["whitening_scrambling"]["value"] or {}
    crc = feats["crc_checksum"]["value"] or {}
    burst = feats["burst_dwell"]["value"] or {}

    supporting: List[str] = []
    contradicting: List[str] = []
    missing: List[str] = []
    predicted: List[str] = []

    score = 0.0
    max_evaluated = 0.0

    # 1. Bitrate (weight 3.0)
    proto_rates = phy.get("bitrates_kbps") or []
    if obs.bitrate_kbps is not None:
        if proto_rates:
            max_evaluated += 3.0
            if any(abs(r - obs.bitrate_kbps) / max(r, 1.0) <= 0.05 for r in proto_rates):
                score += 3.0
                supporting.append(f"bitrate {obs.bitrate_kbps:g} kbps matches {proto_rates}")
            else:
                contradicting.append(f"bitrate {obs.bitrate_kbps:g} kbps != protocol {proto_rates}")
        else:
            missing.append("protocol bitrate unknown in database")
    else:
        missing.append("capture bitrate not measured")
        if proto_rates:
            predicted.append(f"expected bitrate_kbps in {proto_rates}")

    # 2. Modulation (weight 1.5)
    proto_mod = phy.get("modulation")
    if obs.modulation is not None:
        if proto_mod:
            max_evaluated += 1.5
            if obs.modulation.upper() in proto_mod.upper() or proto_mod.upper() in obs.modulation.upper():
                score += 1.5
                supporting.append(f"modulation {obs.modulation} matches {proto_mod}")
            else:
                contradicting.append(f"modulation {obs.modulation} != {proto_mod}")
    else:
        missing.append("capture modulation not explicitly measured")
        if proto_mod:
            predicted.append(f"expected modulation {proto_mod}")

    # 3. Frequencies (startup/bind + operational) (weight 2.5)
    proto_freqs = set(freq.get("freqs_mhz") or []) | set(binding.get("bind_freqs_mhz") or [])
    obs_freqs = set(int(round(f)) for f in (obs.startup_freqs_mhz + obs.operational_freqs_mhz))
    if obs_freqs:
        if proto_freqs:
            max_evaluated += 2.5
            overlap = sorted(obs_freqs & proto_freqs)
            if overlap:
                frac = len(overlap) / len(obs_freqs)
                score += 2.5 * frac
                supporting.append(f"observed frequencies {overlap} MHz present in protocol channel set")
                unmatched_f = sorted(obs_freqs - proto_freqs)
                if unmatched_f and freq.get("hopping_algorithm") != "PER_ID_DERIVED_TABLE":
                    contradicting.append(
                        f"observed frequencies {unmatched_f} MHz absent from protocol static channel set {sorted(proto_freqs)[:12]}"
                    )
            else:
                # Only a hard contradiction if protocol uses a confirmed static table (not per-ID derived)
                if freq.get("hopping_algorithm") == "PER_ID_DERIVED_TABLE":
                    missing.append(
                        f"observed freqs {sorted(obs_freqs)} MHz not in static subset, but protocol derives channels per TX ID"
                    )
                else:
                    contradicting.append(
                        f"observed freqs {sorted(obs_freqs)} MHz absent from protocol static channel set {sorted(proto_freqs)[:12]}"
                    )
        else:
            missing.append("protocol frequency table is runtime-derived or not statically tabulated")
    else:
        missing.append("capture RF frequencies not measured")
        if proto_freqs:
            predicted.append(f"expected RF activity on channels {sorted(proto_freqs)[:8]} MHz")

    # 4. Operational timing period (weight 2.5)
    proto_periods = timing.get("periods_us") or []
    if obs.operational_period_us is not None:
        if proto_periods:
            max_evaluated += 2.5
            tol = obs.operational_period_tolerance_pct / 100.0
            direct = [p for p in proto_periods if abs(p - obs.operational_period_us) / max(p, 1.0) <= tol]
            # Also check integer harmonic/sub-harmonic (e.g. burst repeat or per-channel dwell on a single monitored freq)
            harmonic = [
                p
                for p in proto_periods
                if any(
                    abs(p * k - obs.operational_period_us) / max(obs.operational_period_us, 1.0) <= tol
                    for k in (2, 3, 4)
                )
            ]
            if direct:
                score += 2.5
                supporting.append(f"operational period {obs.operational_period_us:g} us matches {direct} us")
            elif harmonic:
                score += 1.0
                supporting.append(
                    f"operational period {obs.operational_period_us:g} us is a 2x-4x multiple of base period {harmonic} us (possible single-channel dwell view)"
                )
            else:
                contradicting.append(
                    f"operational period {obs.operational_period_us:g} us inconsistent with protocol periods {proto_periods} us"
                )
        else:
            missing.append("protocol transmission period not statically extracted")
    else:
        missing.append("capture operational period not measured")
        if proto_periods:
            predicted.append(f"expected TX period in {proto_periods} us")

    # 5. Prefix / alternate alignment vs static addresses (weight 3.5)
    obs_prefix = _clean_hex(obs.raw_prefix_hex)
    alt_pat = _clean_hex(obs.alt_alignment_pattern_hex)
    static_hex = [a["hex"] for a in (addrs.get("static_addresses") or [])]
    if obs_prefix or alt_pat:
        if static_hex:
            max_evaluated += 3.5
            matched, detail = _prefix_matches_address_any_alignment(obs_prefix, alt_pat, static_hex)
            if matched:
                score += 3.5
                supporting.append(detail)
            else:
                if addrs.get("uses_rx_tx_addr"):
                    missing.append(
                        "raw prefix did not match static bind address (protocol also uses runtime flight addresses)"
                    )
                else:
                    contradicting.append(f"raw prefix/alignment does not match static addresses {static_hex[:4]}")
        else:
            missing.append("protocol has no static address table in database")
    else:
        missing.append("raw prefix / sync pattern not measured")
        if static_hex:
            predicted.append(f"expected static bind/sync address among {static_hex[:3]}")

    # 6. Packet / stable raw byte length (weight 2.0)
    proto_lens = timing.get("packet_lengths_bytes") or []
    if obs.packet_len_bytes is not None:
        if proto_lens:
            max_evaluated += 2.0
            if obs.packet_len_bytes in proto_lens:
                score += 2.0
                supporting.append(f"packet length {obs.packet_len_bytes} B matches {proto_lens}")
            else:
                contradicting.append(f"packet length {obs.packet_len_bytes} B != {proto_lens}")
    elif obs.stable_raw_bytes_min is not None and obs.stable_raw_bytes_max is not None:
        if proto_lens:
            max_evaluated += 2.0
            # On-air raw frame includes preamble(1-3) + addr(3-5) + PCF(0-2) + payload + CRC(2) + optional burst/repeat
            # If raw bytes are ~34-35, check if single frame OR 2x-3x burst/repeat fits
            single_min = min(proto_lens) + 6
            single_max = max(proto_lens) + 12
            burst_n = burst.get("consecutive_payload_writes") or 1
            if single_min <= obs.stable_raw_bytes_max and obs.stable_raw_bytes_min <= single_max:
                score += 2.0
                supporting.append(
                    f"stable raw length {obs.stable_raw_bytes_min}-{obs.stable_raw_bytes_max} B matches single-frame envelope for payload {proto_lens} B"
                )
            elif (
                burst_n >= 2
                and obs.single_structured_packet is not True
                and (obs.observed_burst_repeat_count is None or obs.observed_burst_repeat_count >= 2)
                and (single_min * 2 <= obs.stable_raw_bytes_max <= single_max * burst_n + 6)
            ):
                score += 1.0
                supporting.append(
                    f"stable raw length {obs.stable_raw_bytes_min}-{obs.stable_raw_bytes_max} B compatible with {burst_n}x back-to-back burst of {proto_lens} B payload (unverified sub-frame repetition)"
                )
            else:
                contradicting.append(
                    f"stable raw length {obs.stable_raw_bytes_min}-{obs.stable_raw_bytes_max} B inconsistent with payload lengths {proto_lens} B (single frame ~{single_min}-{single_max} B)"
                )
    else:
        missing.append("packet length not measured")
        if proto_lens:
            predicted.append(f"expected payload length in {proto_lens} B")

    # 7. Explicit framing / scrambling / CRC observations (weight 2.0 each if measured)
    if obs.detected_framing:
        max_evaluated += 2.0
        if any(obs.detected_framing.upper() in e.upper() for e in emu):
            score += 2.0
            supporting.append(f"framing {obs.detected_framing} matches {emu}")
        else:
            contradicting.append(f"framing {obs.detected_framing} != {emu}")
    else:
        missing.append("exact framing/CRC not yet verified on decoded frames")
        predicted.append(f"predicted emulated chipset/framing: {emu}")
        if whitening.get("algorithms"):
            predicted.append(f"predicted whitening/scrambling: {whitening['algorithms']}")
        if crc.get("mechanisms"):
            predicted.append(f"predicted CRC/checksum: {crc['mechanisms']}")

    if obs.detected_scrambling:
        max_evaluated += 2.0
        algs = whitening.get("algorithms") or []
        if any(obs.detected_scrambling.upper() in a.upper() for a in algs):
            score += 2.0
            supporting.append(f"scrambling {obs.detected_scrambling} matches {algs}")
        else:
            contradicting.append(f"scrambling {obs.detected_scrambling} != {algs}")

    if obs.detected_fec:
        max_evaluated += 2.5
        # Upstream MultiProtocol currently does not implement CC2500 K=3 FEC + 4x4 interleaving on any protocol
        fec_hints = " ".join(str(x) for x in (phy.get("fec") or [])) + " " + " ".join(emu)
        if obs.detected_fec.upper() in fec_hints.upper():
            score += 2.5
            supporting.append(f"FEC {obs.detected_fec} matches protocol PHY")
        else:
            contradicting.append(f"observed FEC ({obs.detected_fec}) absent from protocol PHY/framing")

    if obs.decoder_rejected_families and emu:
        rej = [r.upper() for r in obs.decoder_rejected_families]
        emu_up = [e.upper() for e in emu]
        if all(any(r in e or e in r for r in rej) for e in emu_up):
            max_evaluated += 3.0
            contradicting.append(
                f"raw-packet decoder rejected all protocol framing families {emu} (0 CRC-valid decodes)"
            )

    # 8. Multi-region change on single control movement (informational / structural)
    if obs.changing_regions_on_single_control is not None and obs.changing_regions_on_single_control >= 2:
        crc_mechs = crc.get("mechanisms") or []
        if any("CRC" in m or "SUM" in m or "XOR" in m for m in crc_mechs) or (burst.get("consecutive_payload_writes") or 1) >= 2:
            supporting.append(
                f"multiple ({obs.changing_regions_on_single_control}) changing regions on single control move consistent with control + checksum/CRC and/or repeated frame"
            )

    normalized = round(score / max_evaluated, 4) if max_evaluated > 0 else 0.0
    # Evidence-weighted score: missing fields incur ZERO contradiction penalty, while
    # multi-dimension corroboration naturally outranks sparse 1-field coincidences.
    coverage_score = score / (max_evaluated + 4.5) if max_evaluated > 0 else 0.0
    rank_score = round(coverage_score - 0.15 * len(contradicting), 4)

    return {
        "protocol_macro": proto["protocol_macro"],
        "protocol_name": proto["protocol_name"],
        "protocol_id": proto["protocol_id"],
        "source_file": proto["source_file"],
        "rf_chipset": feats["rf_chipset"]["value"],
        "emulated_chipset": emu,
        "subtypes": proto["subtype_names"],
        "support_ratio": normalized,
        "rank_score": rank_score,
        "support_count": len(supporting),
        "contradiction_count": len(contradicting),
        "missing_count": len(missing),
        "supporting_observations": supporting,
        "contradictory_observations": contradicting,
        "missing_evidence": missing,
        "predicted_unmeasured_characteristics": predicted,
    }


def _rank_framing_candidates(obs: UnknownCaptureObservation) -> List[Dict[str, Any]]:
    """Rank RF framing/encoding families independent of whether any specific protocol matches."""
    families = [
        {
            "family": "SSV7241_DPL_XOR",
            "bitrates": [250.0],
            "typical_sync_hint": "E7",
            "description": "SSV7241 250 kbps NRF24-compatible 9-bit PCF + 30B ssv_xor[] + CRC-16 (init 0x3C18)",
        },
        {
            "family": "NRF24_ESB_NATIVE",
            "bitrates": [250.0, 1000.0, 2000.0],
            "typical_sync_hint": "E7",
            "description": "Native NRF24L01 / BK2425 Enhanced ShockBurst (1B preamble + 3-5B addr + 9-bit PCF + payload + CRC-8/16)",
        },
        {
            "family": "NRF24_SB_NATIVE",
            "bitrates": [250.0, 1000.0, 2000.0],
            "typical_sync_hint": "AA",
            "description": "Native NRF24L01 / BK2425 ShockBurst (fixed payload length, no 9-bit PCF, CRC-8/16)",
        },
        {
            "family": "XN297_OR_XN297L",
            "bitrates": [250.0, 1000.0],
            "typical_sync_hint": "710F55",
            "description": "XN297/XN297L (3B preamble 71 0F 55 + bit-reversed scrambled addr/payload + CRC-16)",
        },
        {
            "family": "LT8900_FAMILY",
            "bitrates": [1000.0],
            "typical_sync_hint": "55",
            "description": "LT8900/LT8910/LT8920 (1 Mbps GFSK, preamble + bit-reversed sync + 4-18b trailer + CRC-16)",
        },
        {
            "family": "HS6200_FAMILY",
            "bitrates": [1000.0],
            "typical_sync_hint": "55",
            "description": "HS6200 (1 Mbps GFSK, addr + 2 guard bytes + 9-bit PCF + HS6200_scramble + CRC-16)",
        },
        {
            "family": "FEC_INTERLEAVED_WHITENED_GFSK",
            "bitrates": [250.0, 500.0, 38.4, 76.8, 100.0],
            "typical_sync_hint": "E6E7E7E7E7",
            "description": "TI CC2500/CC1101-style rate-1/2 K=3 FEC + 4x4 bit interleaving + PN9 whitening + CRC-16",
        },
        {
            "family": "CC2500_NATIVE",
            "bitrates": [250.0, 500.0, 38.4, 70.0, 76.8, 100.0],
            "typical_sync_hint": "D391",
            "description": "CC2500 native FSK/GFSK (sync word + optional TI PN9 whitening + CRC-16 0x8005)",
        },
        {
            "family": "A7105_NATIVE",
            "bitrates": [500.0],
            "typical_sync_hint": "55",
            "description": "A7105 500 kbps GFSK (4-byte ID code + optional whitening + CRC-16)",
        },
        {
            "family": "CYRF6936_DSSS",
            "bitrates": [1000.0],
            "typical_sync_hint": "PN",
            "description": "CYRF6936 1 Mbps DSSS 8DR/DDR PN chip codes + CRC-16",
        },
        {
            "family": "PROPRIETARY_OR_RATE_MISMATCH_GFSK",
            "bitrates": [250.0, 125.0, 500.0, 1000.0],
            "typical_sync_hint": "",
            "description": "Unknown/proprietary GFSK framing or 2x-oversampled / Manchester / non-standard 250 kbps PHY",
        },
    ]

    obs_prefix = _clean_hex(obs.raw_prefix_hex)
    alt_pat = _clean_hex(obs.alt_alignment_pattern_hex)
    views = enumerate_alignments(obs_prefix) if obs_prefix else []

    ranked: List[Dict[str, Any]] = []
    for fam in families:
        sup: List[str] = []
        con: List[str] = []
        mis: List[str] = []
        sc = 0.0

        if obs.bitrate_kbps is not None:
            if any(abs(r - obs.bitrate_kbps) / max(r, 1.0) <= 0.05 for r in fam["bitrates"]):
                sc += 2.0
                sup.append(f"supports observed bitrate {obs.bitrate_kbps:g} kbps")
            else:
                con.append(f"typical bitrates {fam['bitrates']} kbps exclude {obs.bitrate_kbps:g} kbps")
        else:
            mis.append("bitrate not measured")

        if fam["family"] == "XN297_OR_XN297L" and obs_prefix:
            if any(b"\x71\x0f\x55" in v.data for v in views) or obs.unstripped_preamble_710f55_present is True:
                sc += 3.0
                sup.append("observed prefix contains XN297 preamble 71 0F 55")
            elif obs.sync_word_strips_preamble and obs.unstripped_preamble_710f55_present is None:
                mis.append("configured sync word strips earlier preamble bits; XN297 preamble 71 0F 55 indeterminate without unstripped capture")
            else:
                con.append("unstripped raw prefix does not contain XN297 preamble 71 0F 55 in any bit alignment")

        if fam["family"] == "FEC_INTERLEAVED_WHITENED_GFSK":
            if obs.detected_fec:
                sc += 5.0
                sup.append(f"confirmed FEC/interleaved decoding ({obs.detected_fec}) with verified CRC")
            if obs.detected_scrambling and "PN9" in obs.detected_scrambling.upper():
                sc += 2.0
                sup.append(f"confirmed whitening ({obs.detected_scrambling})")

        if obs.decoder_rejected_families:
            fam_u = fam["family"].upper()
            if any(r.upper() in fam_u or fam_u in r.upper() for r in obs.decoder_rejected_families):
                con.append(f"raw-packet decoder for {fam['family']} returned 0 CRC-valid frames on real high-RSSI packets")

        if fam["family"] in ("SSV7241_DPL_XOR", "NRF24_ESB_NATIVE"):
            has_e7 = (alt_pat == b"\xE7") or any(v.data.count(0xE7) >= 3 for v in views)
            if has_e7:
                sc += 2.5
                sup.append("repeating 0xE7 pattern in bit-shifted alignment matches NRF24/BK2425/SSV7241 default/bind address byte 0xE7")
            if obs.changing_regions_on_single_control and obs.changing_regions_on_single_control >= 2:
                sc += 0.5
                sup.append("multiple changing byte regions consistent with control byte + checksum/CRC (or burst repeat)")

        if fam["family"] == "PROPRIETARY_OR_RATE_MISMATCH_GFSK":
            if obs.stable_raw_bytes_min and obs.stable_raw_bytes_min >= 33:
                sc += 2.0
                sup.append(
                    f"stable raw length {obs.stable_raw_bytes_min}-{obs.stable_raw_bytes_max} B exceeds single NRF24 32B FIFO payload (could be full on-air frame, 2x oversampled 125 kbps, or repeated burst)"
                )

        if not obs.raw_packets_hex:
            mis.append("full raw packet hex bytes not provided for CRC verification")

        ranked.append(
            {
                "family": fam["family"],
                "description": fam["description"],
                "score": round(sc - 1.5 * len(con), 3),
                "supporting_observations": sup,
                "contradictory_observations": con,
                "missing_evidence": mis,
            }
        )

    ranked.sort(key=lambda r: (-r["score"], len(r["contradictory_observations"]), r["family"]))
    return ranked


def propose_next_acquisition(
    obs: UnknownCaptureObservation,
    top_protocols: List[Dict[str, Any]],
    top_framings: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Deterministically select the highest-separation next acquisition for HOPDIAG's planner."""
    if not obs.raw_packets_hex:
        return {
            "action": "CAPTURE_FULL_RAW_BITSTREAM_CENTER_AND_SINGLE_AXIS_STEP",
            "priority": "HIGHEST",
            "rationale": (
                "No full raw packet hex payloads are present yet. Capturing >=10 back-to-back raw bitstreams "
                "at 250 kbps (and a 500 kbps / 125 kbps control check) on both startup and operational channels "
                "with sticks centered and with a single isolated aileron step will simultaneously resolve: "
                "(1) true symbol rate vs oversampling, (2) exact frame length and burst repetition, "
                "(3) SSV7241/NRF24-ESB/NRF24-SB/proprietary CRC verification, and (4) exact changing bit masks."
            ),
            "separates": [c["family"] for c in top_framings[:4]],
            "estimated_cost": {"power_cycles": 1, "operator_actions": 2},
        }
    if not obs.startup_freqs_mhz or not obs.operational_freqs_mhz:
        return {
            "action": "SWEPT_CHANNEL_SPECTRUM_AND_BIND_CAPTURE",
            "priority": "HIGH",
            "rationale": "Full startup/bind and operational hop-channel set is incomplete; sweeping 2400-2483 MHz separates static-table protocols from per-ID hopping.",
            "separates": [p["protocol_macro"] for p in top_protocols[:5]],
            "estimated_cost": {"power_cycles": 1, "operator_actions": 1},
        }
    if obs.changing_regions_on_single_control is None:
        return {
            "action": "GUIDED_SINGLE_AXIS_AILERON_SWEEP",
            "priority": "MEDIUM",
            "rationale": "Isolating a single control axis separates payload data bytes, checksum/CRC bytes, and repeated sub-frames.",
            "separates": [p["protocol_macro"] for p in top_protocols[:5]],
            "estimated_cost": {"power_cycles": 0, "operator_actions": 2},
        }
    return {
        "action": "MULTI_BITRATE_AND_SECOND_TX_IDENTITY_CHECK",
        "priority": "MEDIUM",
        "rationale": "Verify whether operational address and hop channels depend on transmitter identity and test adjacent bitrates (125/250/500 kbps) to rule out clock/rate aliasing.",
        "separates": [p["protocol_macro"] for p in top_protocols[:5]],
        "estimated_cost": {"power_cycles": 1, "operator_actions": 1},
    }


def query_similarity(
    db: Dict[str, Any],
    obs: UnknownCaptureObservation,
    top_k: int = 10,
) -> Dict[str, Any]:
    """Run deterministic similarity ranking against the entire fingerprint database without forcing a match."""
    evaluated = [_evaluate_protocol(p, obs) for p in db["protocols"]]
    evaluated.sort(
        key=lambda r: (
            -r["rank_score"],
            r["contradiction_count"],
            -r["support_count"],
            r["protocol_macro"],
        )
    )
    top_protocols = evaluated[:top_k]
    top_framings = _rank_framing_candidates(obs)

    # Conservative classification — NEVER force a match
    best = top_protocols[0] if top_protocols else None
    best_framing = top_framings[0] if top_framings else None

    if best and best["contradiction_count"] == 0 and best["support_ratio"] >= 0.85 and best["support_count"] >= 4:
        classification = "KNOWN_PROTOCOL_MATCH"
        classification_reason = (
            f"{best['protocol_macro']} matches {best['support_count']} measured dimensions with 0 contradictions."
        )
    elif best and best["contradiction_count"] <= 1 and best["support_ratio"] >= 0.55 and best["support_count"] >= 2:
        classification = "KNOWN_FAMILY_VARIANT"
        classification_reason = (
            f"Top protocol {best['protocol_macro']} shares key RF/framing traits "
            f"(support={best['support_ratio']}, contradictions={best['contradiction_count']}), "
            "but unverified or differing parameters prevent claiming an exact protocol match."
        )
    elif best_framing and best_framing["score"] > 0 and len(best_framing["contradictory_observations"]) == 0:
        classification = "KNOWN_PHY_UNKNOWN_PROTOCOL"
        classification_reason = (
            f"No existing MultiProtocol entry matches without contradictions; RF/framing evidence "
            f"points to {best_framing['family']} (or an undocumented variant/protocol on a known 2.4 GHz PHY)."
        )
    else:
        classification = "UNKNOWN_PHYSICAL_LAYER"
        classification_reason = (
            "Measured observations contradict all tabulated MultiProtocol entries and standard framing templates; "
            "abstaining from forcing a match."
        )

    next_acq = propose_next_acquisition(obs, top_protocols, top_framings)

    return {
        "capture_id": obs.capture_id,
        "database_commit": db["metadata"]["upstream_commit"],
        "database_schema_version": db["metadata"]["schema_version"],
        "classification": classification,
        "classification_reason": classification_reason,
        "ranked_protocol_candidates": top_protocols,
        "ranked_framing_encoding_candidates": top_framings,
        "next_distinguishing_acquisition": next_acq,
    }
