"""Modules 4, 5, 6: TX/RX identity extraction, identity length determination,
and flight address derivation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from .checksum import crc8_compute, recover_crc8


@dataclass(frozen=True)
class IdentityObservation:
    """Bind payload + observed flight address for one transmitter unit."""

    unit_name: str
    bind_address: bytes
    bind_payload: bytes
    flight_address: bytes


@dataclass(frozen=True)
class IdentityModel:
    identity_length: int
    bind_payload_slice: Tuple[int, int]  # (start, end)
    flight_address_rule: str
    prefix_bytes: bytes
    suffix_crc8: Optional[Dict[str, object]]
    consistent_units: int
    total_units: int


def extract_identity_and_address_rule(
    observations: Sequence[IdentityObservation],
) -> Optional[IdentityModel]:
    """Deterministically infer TX identity length, bind-payload slice, and flight address rule
    across >= 2 transmitter identities without hardcoding any protocol constants."""
    if not observations:
        return None

    addr_len = len(observations[0].flight_address)
    if any(len(o.flight_address) != addr_len for o in observations):
        return None

    # 1. Determine which flight-address bytes are constant across all observed units
    const_positions = {
        i: observations[0].flight_address[i]
        for i in range(addr_len)
        if len({o.flight_address[i] for o in observations}) == 1
    }

    # 2. Try matching contiguous slices of bind_payload against contiguous slices of flight_address
    # for candidate identity lengths 2..5
    best_model: Optional[IdentityModel] = None
    for id_len in range(min(5, addr_len), 1, -1):
        for a_start in range(0, addr_len - id_len + 1):
            a_end = a_start + id_len
            # Search bind payload for exact copy or byte-reversed copy of flight_address[a_start:a_end]
            p_len = min(len(o.bind_payload) for o in observations)
            for p_start in range(0, p_len - id_len + 1):
                p_end = p_start + id_len
                direct_ok = all(
                    o.bind_payload[p_start:p_end] == o.flight_address[a_start:a_end]
                    for o in observations
                )
                rev_ok = all(
                    o.bind_payload[p_start:p_end][::-1] == o.flight_address[a_start:a_end]
                    for o in observations
                )
                if not (direct_ok or rev_ok):
                    continue

                # Check remaining address bytes: constant prefix/suffix or CRC-8
                prefix = bytes(
                    const_positions[i] for i in range(0, a_start) if i in const_positions
                )
                if len(prefix) != a_start:
                    continue

                suffix_positions = list(range(a_end, addr_len))
                suffix_crc: Optional[Dict[str, object]] = None
                rule_parts: List[str] = []
                if prefix:
                    rule_parts.append(f"prefix=0x{prefix.hex().upper()}")
                rule_parts.append(
                    f"id[{id_len}B]=bind[{p_start}:{p_end}]" + ("_rev" if (rev_ok and not direct_ok) else "")
                )

                if not suffix_positions:
                    rule_str = "+".join(rule_parts)
                elif all(i in const_positions for i in suffix_positions):
                    suf = bytes(const_positions[i] for i in suffix_positions)
                    rule_parts.append(f"suffix=0x{suf.hex().upper()}")
                    rule_str = "+".join(rule_parts)
                elif len(suffix_positions) == 1 and suffix_positions[0] == addr_len - 1:
                    # Test CRC-8 over either flight_address[0:a_end] or id bytes alone
                    crc_matches = recover_crc8(
                        [o.flight_address[:a_end] for o in observations],
                        [o.flight_address[-1] for o in observations],
                    )
                    crc_scope = f"addr[0:{a_end}]"
                    if not crc_matches:
                        crc_matches = recover_crc8(
                            [o.flight_address[a_start:a_end] for o in observations],
                            [o.flight_address[-1] for o in observations],
                        )
                        crc_scope = f"id[0:{id_len}]"
                    if crc_matches:
                        top = crc_matches[0]
                        suffix_crc = {
                            "scope": crc_scope,
                            "poly": top.poly,
                            "init": top.init,
                            "xorout": top.xorout,
                            "refin": top.refin,
                            "refout": top.refout,
                            "candidates_count": len(crc_matches),
                        }
                        rule_parts.append(
                            f"crc8({crc_scope},poly=0x{top.poly:02X},init=0x{top.init:02X},xor=0x{top.xorout:02X})"
                        )
                        rule_str = "+".join(rule_parts)
                    else:
                        continue
                else:
                    continue

                cand = IdentityModel(
                    identity_length=id_len,
                    bind_payload_slice=(p_start, p_end),
                    flight_address_rule=rule_str,
                    prefix_bytes=prefix,
                    suffix_crc8=suffix_crc,
                    consistent_units=len(observations),
                    total_units=len(observations),
                )
                # Prefer models whose identity bytes actually vary across units
                varying_id_bytes = sum(
                    1
                    for k in range(id_len)
                    if len({o.flight_address[a_start + k] for o in observations}) > 1
                )
                if best_model is None or (varying_id_bytes > 0 and cand.identity_length >= best_model.identity_length):
                    best_model = cand
    return best_model
