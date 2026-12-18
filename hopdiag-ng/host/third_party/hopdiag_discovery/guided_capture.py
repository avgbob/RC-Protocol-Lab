"""Guided capture analysis for operator-instructed bench capture sessions.
Handles all 11 operator instructions, all 10 anomaly/field detectors, and enforces
the strict distinction between TX output changes and confirmed RX acceptance."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from .checksum import recover_modular_checksum
from .fields import detect_conditional_fields
from .models import PacketRecord
from .sequence import recover_sequence_counters
from .timing import detect_change_point


SUPPORTED_INSTRUCTIONS = (
    "center_all_sticks",
    "move_aileron_lr",
    "move_elevator_ud",
    "move_rudder_lr",
    "move_throttle_positions",
    "trim_step",
    "change_flight_mode",
    "change_rates",
    "button_press_hold_release",
    "power_cycle_tx_or_rx",
    "begin_binding",
)


@dataclass(frozen=True)
class GuidedCaptureSegment:
    """One labeled operator-instruction capture segment."""

    instruction: str
    packets: Tuple[PacketRecord, ...]
    repeat_index: int = 0
    rx_servo_or_output_confirmed: bool = False
    rx_confirmation_note: str = ""


@dataclass(frozen=True)
class GuidedCaptureFinding:
    instruction: str
    valid_movement: bool
    primary_bytes: Tuple[int, ...]
    endpoint_min: Dict[int, int]
    endpoint_max: Dict[int, int]
    stable_endpoints_detected: bool
    extraneous_movement_bytes: Tuple[int, ...]
    multi_field_change: bool
    derived_checksum_bytes: Tuple[int, ...]
    unrelated_counter_bytes: Tuple[int, ...]
    conditional_bytes: Tuple[int, ...]
    quality_ok: bool
    quality_issues: Tuple[str, ...]
    inconsistent_repeat: bool
    tx_output_changed: bool
    rx_acceptance_confirmed: bool
    verdict: str  # "TX_FIELD_MAPPED_RX_UNCONFIRMED", "CONFIRMED_TX_AND_RX", "REPEAT_REQUIRED", "INSUFFICIENT_QUALITY"


def _stable_plateau_endpoints(series: Sequence[int], min_plateau: int = 3) -> Tuple[bool, int, int]:
    """Check whether both min and max endpoints occur in stable plateaus of >= min_plateau frames."""
    if len(series) < min_plateau * 2:
        return False, min(series), max(series)
    lo, hi = min(series), max(series)
    if hi - lo < 2:
        return False, lo, hi

    def has_plateau(target: int, tol: int = 2) -> bool:
        run = 0
        for v in series:
            if abs(v - target) <= tol:
                run += 1
                if run >= min_plateau:
                    return True
            else:
                run = 0
        return False

    return (has_plateau(lo) and has_plateau(hi)), lo, hi


def analyze_guided_capture(
    baseline: GuidedCaptureSegment,
    segments: Sequence[GuidedCaptureSegment],
    min_packets: int = 12,
    max_jitter_ratio: float = 0.35,
) -> List[GuidedCaptureFinding]:
    """Deterministically analyze operator-instructed capture segments against a centered baseline."""
    base_tx = [p for p in baseline.packets if p.direction == "TX" and p.crc_ok]
    base_payloads = [p.payload for p in base_tx]
    if not base_payloads:
        return []

    nbytes = min(len(p) for p in base_payloads)
    # Identify counters and derived checksums already active during static baseline
    base_counters = {c.byte_index for c in recover_sequence_counters(base_payloads)}
    base_checksums = {c.target_index for c in recover_modular_checksum(base_payloads)}
    base_medians = [
        sorted(p[i] for p in base_payloads)[len(base_payloads) // 2]
        for i in range(nbytes)
    ]

    # Group segments by instruction to check repeat consistency
    by_instr: Dict[str, List[GuidedCaptureSegment]] = {}
    for seg in segments:
        by_instr.setdefault(seg.instruction, []).append(seg)

    findings: List[GuidedCaptureFinding] = []
    for instr, seg_list in by_instr.items():
        repeat_primary_sets: List[Tuple[int, ...]] = []
        per_seg_results = []

        for seg in seg_list:
            tx = [p for p in seg.packets if p.direction == "TX"]
            good_tx = [p for p in tx if p.crc_ok]
            quality_issues: List[str] = []

            if len(good_tx) < min_packets:
                quality_issues.append(f"Too few valid TX packets ({len(good_tx)} < {min_packets}).")
            if tx and (len(good_tx) / len(tx)) < 0.85:
                quality_issues.append(f"High CRC/drop rate ({1.0 - len(good_tx)/len(tx):.1%}).")

            # Timing jitter check
            if len(good_tx) >= 4:
                dts = [b.timestamp_us - a.timestamp_us for a, b in zip(good_tx, good_tx[1:]) if b.timestamp_us > a.timestamp_us]
                if dts:
                    dts_s = sorted(dts)
                    med = dts_s[len(dts_s) // 2]
                    if med > 0:
                        iqr = dts_s[(3 * len(dts_s)) // 4] - dts_s[len(dts_s) // 4]
                        if (iqr / med) > max_jitter_ratio:
                            quality_issues.append(f"Excessive timing jitter (IQR/med={iqr/med:.2f}).")

            payloads = [p.payload for p in good_tx]
            if not payloads:
                findings.append(
                    GuidedCaptureFinding(
                        instruction=instr,
                        valid_movement=False,
                        primary_bytes=(),
                        endpoint_min={},
                        endpoint_max={},
                        stable_endpoints_detected=False,
                        extraneous_movement_bytes=(),
                        multi_field_change=False,
                        derived_checksum_bytes=(),
                        unrelated_counter_bytes=(),
                        conditional_bytes=(),
                        quality_ok=False,
                        quality_issues=tuple(quality_issues),
                        inconsistent_repeat=False,
                        tx_output_changed=False,
                        rx_acceptance_confirmed=False,
                        verdict="INSUFFICIENT_QUALITY",
                    )
                )
                continue

            seg_counters = base_counters | {c.byte_index for c in recover_sequence_counters(payloads)}
            seg_checksums = base_checksums | {c.target_index for c in recover_modular_checksum(payloads)}
            cond_rules = detect_conditional_fields(payloads)
            cond_bytes = tuple(sorted({r.target_byte for r in cond_rules}))

            # Measure per-byte excursion excluding counters and derived checksums
            excursions: Dict[int, int] = {}
            ep_min: Dict[int, int] = {}
            ep_max: Dict[int, int] = {}
            for idx in range(min(nbytes, min(len(p) for p in payloads))):
                if idx in seg_counters or idx in seg_checksums:
                    continue
                vals = [p[idx] for p in payloads]
                span = max(vals) - min(vals)
                delta_from_base = max(abs(v - base_medians[idx]) for v in vals)
                if span > 0 or delta_from_base > 0:
                    excursions[idx] = max(span, delta_from_base)
                    ep_min[idx] = min(vals)
                    ep_max[idx] = max(vals)

            # Separate primary moving bytes vs extraneous low-amplitude cross-axis movement
            primary: List[int] = []
            extraneous: List[int] = []
            if excursions:
                top_exc = max(excursions.values())
                for idx, exc in sorted(excursions.items()):
                    if exc >= max(1, int(0.35 * top_exc)):
                        primary.append(idx)
                    else:
                        extraneous.append(idx)

            stable_ok = False
            if primary:
                # Check endpoint stability and change-point on primary byte(s)
                p0 = primary[0]
                series = [p[p0] for p in payloads]
                stable_ok, _, _ = _stable_plateau_endpoints(series)
                cp = detect_change_point([float(x) for x in series])
                valid_move = stable_ok or cp.detected or (len(set(series)) >= 2 and instr in ("change_flight_mode", "change_rates", "button_press_hold_release", "trim_step"))
            else:
                valid_move = False

            repeat_primary_sets.append(tuple(primary))
            per_seg_results.append(
                (seg, quality_issues, tuple(primary), ep_min, ep_max, stable_ok, tuple(extraneous), tuple(sorted(seg_checksums)), tuple(sorted(seg_counters)), cond_bytes, valid_move)
            )

        inconsistent = len(set(repeat_primary_sets)) > 1
        for (
            seg,
            quality_issues,
            primary,
            ep_min,
            ep_max,
            stable_ok,
            extraneous,
            d_chk,
            u_cnt,
            c_bytes,
            valid_move,
        ) in per_seg_results:
            quality_ok = len(quality_issues) == 0
            tx_changed = len(primary) > 0 and valid_move
            # CRITICAL RULE: RX telemetry alone is NOT control-surface acceptance; require explicit RX output confirmation
            rx_confirmed = bool(seg.rx_servo_or_output_confirmed) and tx_changed
            if not quality_ok:
                verdict = "INSUFFICIENT_QUALITY"
            elif inconsistent or not valid_move:
                verdict = "REPEAT_REQUIRED"
            elif rx_confirmed:
                verdict = "CONFIRMED_TX_AND_RX"
            else:
                verdict = "TX_FIELD_MAPPED_RX_UNCONFIRMED"

            findings.append(
                GuidedCaptureFinding(
                    instruction=instr,
                    valid_movement=valid_move,
                    primary_bytes=primary,
                    endpoint_min={k: ep_min[k] for k in primary if k in ep_min},
                    endpoint_max={k: ep_max[k] for k in primary if k in ep_max},
                    stable_endpoints_detected=stable_ok,
                    extraneous_movement_bytes=extraneous,
                    multi_field_change=(len(primary) > 1),
                    derived_checksum_bytes=d_chk,
                    unrelated_counter_bytes=u_cnt,
                    conditional_bytes=c_bytes,
                    quality_ok=quality_ok,
                    quality_issues=tuple(quality_issues),
                    inconsistent_repeat=inconsistent,
                    tx_output_changed=tx_changed,
                    rx_acceptance_confirmed=rx_confirmed,
                    verdict=verdict,
                )
            )

    return findings
