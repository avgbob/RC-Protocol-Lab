"""Modules 19 & 20: Binding state-machine inference and telemetry interpretation."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from .models import PacketRecord


@dataclass(frozen=True)
class FSMTransition:
    from_state: str
    event: str
    to_state: str
    count: int
    median_dt_us: float


@dataclass(frozen=True)
class BindingFSM:
    states: Tuple[str, ...]
    initial_state: str
    transitions: Tuple[FSMTransition, ...]
    notes: Tuple[str, ...]


@dataclass(frozen=True)
class TelemetryReport:
    rx_packet_count: int
    payload_lengths: Tuple[int, ...]
    constant_bytes: Dict[int, int]
    variable_bit_masks: Dict[int, int]
    low_battery_bit_candidates: Tuple[Tuple[int, int], ...]
    level_nibble_candidates: Tuple[Tuple[int, str], ...]
    reply_rate_per_tx: float


def _event_label(pkt: PacketRecord) -> str:
    if pkt.direction == "RX":
        return "RX_ACK_EMPTY" if len(pkt.payload) == 0 else f"RX_DATA_{len(pkt.payload)}B"
    if pkt.phase_tag:
        return f"TX_{pkt.phase_tag.upper()}"
    if len(pkt.payload) > 0:
        return f"TX_{len(pkt.payload)}B_0x{pkt.payload[0]:02X}"
    return "TX_0B"


def infer_binding_fsm(packets: Sequence[PacketRecord]) -> BindingFSM:
    """Deterministic phase-segmented FSM inference from timestamped TX+RX traces."""
    if not packets:
        return BindingFSM((), "EMPTY", (), ("No packets supplied.",))

    ordered = sorted(packets, key=lambda p: p.timestamp_us)
    # Collapse consecutive identical events into state episodes while tracking transitions
    trans_counts: Dict[Tuple[str, str, str], List[int]] = defaultdict(list)
    states_seen: List[str] = []

    def state_of(pkt: PacketRecord) -> str:
        if pkt.phase_tag:
            return pkt.phase_tag.upper()
        if pkt.direction == "RX":
            return "RX_REPLY"
        return f"CH{pkt.channel}_LEN{len(pkt.payload)}"

    prev_state = state_of(ordered[0])
    prev_ts = ordered[0].timestamp_us
    states_seen.append(prev_state)

    for pkt in ordered[1:]:
        ev = _event_label(pkt)
        nxt_state = state_of(pkt)
        # Keep RX replies as transition events into the next TX phase or self-loop
        if pkt.direction == "RX":
            trans_counts[(prev_state, ev, prev_state)].append(pkt.timestamp_us - prev_ts)
        else:
            trans_counts[(prev_state, ev, nxt_state)].append(pkt.timestamp_us - prev_ts)
            if nxt_state not in states_seen:
                states_seen.append(nxt_state)
            prev_state = nxt_state
        prev_ts = pkt.timestamp_us

    transitions: List[FSMTransition] = []
    for (s0, ev, s1), dts in sorted(trans_counts.items()):
        dts_sorted = sorted(dts)
        med = float(dts_sorted[len(dts_sorted) // 2])
        transitions.append(FSMTransition(s0, ev, s1, len(dts), round(med, 2)))

    notes: List[str] = []
    if not any(p.direction == "RX" for p in ordered):
        notes.append("No RX packets observed; ACK/confirmation transitions are UNOBSERVABLE.")

    return BindingFSM(
        states=tuple(states_seen),
        initial_state=states_seen[0],
        transitions=tuple(transitions),
        notes=tuple(notes),
    )


def interpret_telemetry(
    packets: Sequence[PacketRecord],
    battery_voltage_series: Optional[Sequence[float]] = None,
) -> TelemetryReport:
    """Cluster RX telemetry frames and identify status bits / monotonic battery nibbles."""
    tx_count = sum(1 for p in packets if p.direction == "TX")
    rx = [p for p in packets if p.direction == "RX"]
    if not rx:
        return TelemetryReport(0, (), {}, {}, (), (), 0.0)

    pay_lens = tuple(sorted({len(p.payload) for p in rx}))
    non_empty = [p.payload for p in rx if len(p.payload) > 0]
    const_bytes: Dict[int, int] = {}
    var_masks: Dict[int, int] = {}
    low_batt_bits: List[Tuple[int, int]] = []
    level_nibbles: List[Tuple[int, str]] = []

    if non_empty:
        nbytes = min(len(p) for p in non_empty)
        for idx in range(nbytes):
            vals = [p[idx] for p in non_empty]
            if len(set(vals)) == 1:
                const_bytes[idx] = vals[0]
            else:
                mask = 0
                for v in vals[1:]:
                    mask |= v ^ vals[0]
                var_masks[idx] = mask
                # Single-bit toggles are candidate binary status flags
                for bit in range(8):
                    if (mask >> bit) & 1:
                        bit_vals = [(v >> bit) & 1 for v in vals]
                        if len(set(bit_vals)) == 2 and bit_vals.count(1) < len(bit_vals):
                            low_batt_bits.append((idx, bit))
                # Nibble range checks for relative level indicators
                for nib_name, shift in (("low_nibble", 0), ("high_nibble", 4)):
                    nvals = [(v >> shift) & 0x0F for v in vals]
                    if len(set(nvals)) >= 3:
                        level_nibbles.append((idx, nib_name))

    reply_rate = len(rx) / tx_count if tx_count > 0 else 0.0
    return TelemetryReport(
        rx_packet_count=len(rx),
        payload_lengths=pay_lens,
        constant_bytes=const_bytes,
        variable_bit_masks=var_masks,
        low_battery_bit_candidates=tuple(low_batt_bits),
        level_nibble_candidates=tuple(level_nibbles),
        reply_rate_per_tx=round(reply_rate, 6),
    )
