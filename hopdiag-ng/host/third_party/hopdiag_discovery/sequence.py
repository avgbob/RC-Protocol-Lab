"""Modules 14 & 15: Sequence-counter recovery and NRF24/XN297 PID relationship analysis."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from .models import PacketRecord


@dataclass(frozen=True)
class SequenceCandidate:
    byte_index: int
    kind: str  # "linear_mod", "bitfield_mod", "split_bit_slot_counter"
    modulus: int
    step: int
    mask: int
    bit_shift: int
    extra_flag_mask: int
    exact_match_rate: float
    description: str


@dataclass(frozen=True)
class PIDRelationship:
    total_transitions: int
    increment_mod4_rate: float
    same_pid_on_identical_payload_rate: Optional[float]
    same_pid_on_new_payload_rate: Optional[float]
    inferred_rule: str


def recover_sequence_counters(payloads: Sequence[bytes]) -> List[SequenceCandidate]:
    """Deterministically discover linear, bitfield, and split-bit sequence counters."""
    if len(payloads) < 6:
        return []
    nbytes = min(len(p) for p in payloads)
    found: List[SequenceCandidate] = []

    for idx in range(nbytes):
        vals = [p[idx] for p in payloads]
        if len(set(vals)) < 3:
            continue

        # 1. Standard linear counter (v[t+1] == (v[t] + step) % mod)
        best_lin: Optional[SequenceCandidate] = None
        for mod in (4, 8, 16, 32, 60, 64, 120, 128, 256):
            for step in (1, 2, 4):
                hits = sum(
                    1
                    for a, b in zip(vals, vals[1:])
                    if ((a % mod) + step) % mod == (b % mod)
                )
                rate = hits / (len(vals) - 1)
                if rate >= 0.90:
                    cand = SequenceCandidate(
                        byte_index=idx,
                        kind="linear_mod",
                        modulus=mod,
                        step=step,
                        mask=0xFF,
                        bit_shift=0,
                        extra_flag_mask=0,
                        exact_match_rate=round(rate, 6),
                        description=f"byte[{idx}] = (prev + {step}) mod {mod}",
                    )
                    if best_lin is None or (cand.exact_match_rate, -cand.modulus) > (
                        best_lin.exact_match_rate,
                        -best_lin.modulus,
                    ):
                        best_lin = cand
        if best_lin is not None:
            found.append(best_lin)
            continue

        # 2. Split-bit dwell/slot counter: e.g. bit 0 = sub-slot (0/1), bits [5:2] = dwell/slot index
        # Generalized over bit-pair (low_bit, high_shift, high_width, modulus)
        best_split: Optional[SequenceCandidate] = None
        for high_shift in (1, 2, 3, 4):
            for high_width in (3, 4, 5):
                high_mask = ((1 << high_width) - 1) << high_shift
                if high_mask > 0xFF:
                    continue
                used_mask = 0x01 | high_mask
                extra_mask = 0xFF ^ used_mask
                low_bits = [v & 1 for v in vals]
                high_vals = [(v & high_mask) >> high_shift for v in vals]
                # Check if bit 0 toggles regularly every packet
                toggle_rate = sum(1 for a, b in zip(low_bits, low_bits[1:]) if (a ^ b) == 1) / (len(low_bits) - 1)
                if toggle_rate < 0.90:
                    continue
                # Check if high_vals increments by +1 (mod h_mod) every stride packets (stride in 2,4,8)
                h_mod = 1 << high_width
                for stride in (2, 4, 8):
                    # Find best phase offset in 0..stride-1
                    best_phase_rate = 0.0
                    for phase in range(stride):
                        hits = 0
                        total_t = len(high_vals) - 1
                        for t in range(total_t):
                            expected = (high_vals[t] + 1) % h_mod if ((t + phase + 1) % stride == 0) else high_vals[t]
                            # Also allow wrap-around to 0 at common cycle lengths (e.g. 15 tours)
                            if high_vals[t + 1] == expected or (expected == 15 and high_vals[t + 1] == 0):
                                hits += 1
                        best_phase_rate = max(best_phase_rate, hits / total_t)
                    rate = min(toggle_rate, best_phase_rate)
                    mod = stride * h_mod
                    if rate >= 0.90:
                        cand = SequenceCandidate(
                            byte_index=idx,
                            kind="split_bit_slot_counter",
                            modulus=mod,
                            step=1,
                            mask=used_mask,
                            bit_shift=high_shift,
                            extra_flag_mask=extra_mask,
                            exact_match_rate=round(rate, 6),
                            description=(
                                f"byte[{idx}] split-bit counter: bit0=subslot, "
                                f"bits[{high_shift+high_width-1}:{high_shift}]=slot (mod {mod}), "
                                f"aux_mask=0x{extra_mask:02X}"
                            ),
                        )
                        if best_split is None or cand.exact_match_rate > best_split.exact_match_rate:
                            best_split = cand
        if best_split is not None:
            found.append(best_split)

    return found


def analyze_pid_relationships(packets: Sequence[PacketRecord]) -> Optional[PIDRelationship]:
    """Infer NRF24/XN297 2-bit PID transition rules across consecutive TX frames."""
    tx_pids = [p for p in packets if p.direction == "TX" and p.pid is not None]
    if len(tx_pids) < 3:
        return None

    total = len(tx_pids) - 1
    inc_hits = 0
    same_on_same = 0
    cnt_same = 0
    same_on_new = 0
    cnt_new = 0

    for a, b in zip(tx_pids, tx_pids[1:]):
        assert a.pid is not None and b.pid is not None
        if ((a.pid + 1) & 0x03) == (b.pid & 0x03):
            inc_hits += 1
        if a.payload == b.payload:
            cnt_same += 1
            if a.pid == b.pid:
                same_on_same += 1
        else:
            cnt_new += 1
            if a.pid == b.pid:
                same_on_new += 1

    inc_rate = inc_hits / total
    rate_same = (same_on_same / cnt_same) if cnt_same else None
    rate_new = (same_on_new / cnt_new) if cnt_new else None

    if inc_rate >= 0.90:
        rule = "STRICT_INCREMENT_MOD4_EVERY_TX"
    elif rate_same is not None and rate_same >= 0.85 and (rate_new is None or rate_new <= 0.25):
        rule = "HOLD_PID_ON_RETRANSMIT_INCREMENT_ON_NEW_PAYLOAD"
    else:
        rule = "NON_STANDARD_OR_DROPPED_FRAMES"

    return PIDRelationship(
        total_transitions=total,
        increment_mod4_rate=round(inc_rate, 6),
        same_pid_on_identical_payload_rate=round(rate_same, 6) if rate_same is not None else None,
        same_pid_on_new_payload_rate=round(rate_new, 6) if rate_new is not None else None,
        inferred_rule=rule,
    )
