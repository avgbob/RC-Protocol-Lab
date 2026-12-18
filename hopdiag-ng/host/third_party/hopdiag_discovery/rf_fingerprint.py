"""Module 1: Deterministic RF protocol fingerprinting."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from .models import PacketRecord


@dataclass(frozen=True)
class RFFingerprint:
    bitrate_kbps: Optional[int]
    address_lengths: Tuple[int, ...]
    payload_lengths: Tuple[int, ...]
    enhanced_mode: Optional[bool]
    crc_pass_rate: float
    bind_channels: Tuple[int, ...]
    flight_channels: Tuple[int, ...]
    bind_addresses: Tuple[str, ...]
    flight_addresses: Tuple[str, ...]
    framing_guess: str
    notes: Tuple[str, ...]


def fingerprint_rf(packets: Sequence[PacketRecord]) -> RFFingerprint:
    """Deterministically infer RF PHY and framing characteristics from observed packets."""
    if not packets:
        return RFFingerprint(
            bitrate_kbps=None,
            address_lengths=(),
            payload_lengths=(),
            enhanced_mode=None,
            crc_pass_rate=0.0,
            bind_channels=(),
            flight_channels=(),
            bind_addresses=(),
            flight_addresses=(),
            framing_guess="INSUFFICIENT_DATA",
            notes=("No packets supplied.",),
        )

    bitrates = Counter(p.bitrate_kbps for p in packets if p.bitrate_kbps is not None)
    bitrate = bitrates.most_common(1)[0][0] if bitrates else None

    addr_lens = tuple(sorted({len(p.address) for p in packets}))
    pay_lens = tuple(sorted({len(p.payload) for p in packets}))

    enh_vals = {p.enhanced for p in packets}
    enhanced_mode: Optional[bool] = next(iter(enh_vals)) if len(enh_vals) == 1 else None

    crc_pass_rate = sum(1 for p in packets if p.crc_ok) / len(packets)

    # Separate bind vs flight heuristically using explicit phase_tag first,
    # then channel/address cardinality (bind typically stays on 1 fixed channel + 1 fixed address).
    by_addr: Dict[str, List[PacketRecord]] = {}
    for p in packets:
        by_addr.setdefault(p.address.hex().upper(), []).append(p)

    bind_ch_set = set()
    flight_ch_set = set()
    bind_addr_set = set()
    flight_addr_set = set()

    for addr_hex, grp in by_addr.items():
        chans = {p.channel for p in grp}
        tags = {p.phase_tag.lower() for p in grp if p.phase_tag}
        if "bind" in tags or (not tags and len(chans) == 1 and len(by_addr) > 1):
            bind_addr_set.add(addr_hex)
            bind_ch_set.update(chans)
        else:
            flight_addr_set.add(addr_hex)
            flight_ch_set.update(chans)

    has_pids = any(p.pid is not None for p in packets)
    notes: List[str] = []
    if enhanced_mode is True and has_pids:
        framing = "XN297_OR_NRF24_ENHANCED_WITH_PID"
    elif enhanced_mode is True:
        framing = "XN297_OR_NRF24_ENHANCED"
    elif enhanced_mode is False:
        framing = "XN297_OR_NRF24_STANDARD"
    else:
        framing = "MIXED_STANDARD_AND_ENHANCED"
        notes.append("Mixed enhanced/standard flags observed across frames.")

    if len(addr_lens) > 1:
        notes.append(f"Multiple address lengths observed: {addr_lens}")
    if crc_pass_rate < 0.95:
        notes.append(f"Elevated CRC failure rate ({1.0 - crc_pass_rate:.1%}).")

    return RFFingerprint(
        bitrate_kbps=bitrate,
        address_lengths=addr_lens,
        payload_lengths=pay_lens,
        enhanced_mode=enhanced_mode,
        crc_pass_rate=round(crc_pass_rate, 6),
        bind_channels=tuple(sorted(bind_ch_set)),
        flight_channels=tuple(sorted(flight_ch_set)),
        bind_addresses=tuple(sorted(bind_addr_set)),
        flight_addresses=tuple(sorted(flight_addr_set)),
        framing_guess=framing,
        notes=tuple(notes),
    )
