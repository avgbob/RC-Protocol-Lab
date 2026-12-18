"""Module 2: Deterministic packet clustering by message type."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Sequence, Tuple

from .models import PacketRecord


@dataclass(frozen=True)
class PacketCluster:
    cluster_id: str
    direction: str
    payload_length: int
    address_hex: str
    packet_count: int
    channels: Tuple[int, ...]
    constant_bytes: Dict[int, int]
    variable_indices: Tuple[int, ...]
    inferred_role: str  # "BIND", "FLIGHT_CONTROL", "TELEMETRY_RX", "ACK_EMPTY", "UNKNOWN"
    member_indices: Tuple[int, ...]


def _mean_pairwise_hamming(payloads: Sequence[bytes]) -> float:
    if len(payloads) < 2:
        return 0.0
    sample = payloads[: min(len(payloads), 32)]
    total = 0
    pairs = 0
    for i in range(len(sample)):
        a = sample[i]
        for j in range(i + 1, len(sample)):
            b = sample[j]
            total += sum(x != y for x, y in zip(a, b))
            pairs += 1
    return total / pairs if pairs else 0.0


def cluster_packets(packets: Sequence[PacketRecord]) -> List[PacketCluster]:
    """Deterministically group packets by (direction, payload_len, address) and refine by header."""
    if not packets:
        return []

    buckets: Dict[Tuple[str, int, str], List[int]] = {}
    for idx, pkt in enumerate(packets):
        key = (pkt.direction, len(pkt.payload), pkt.address.hex().upper())
        buckets.setdefault(key, []).append(idx)

    clusters: List[PacketCluster] = []
    cid = 0
    for (direction, plen, addr_hex), idxs in sorted(buckets.items()):
        # Sub-split if byte 0 partitions into a small set of discrete message types
        # (e.g. A0 vs A1 bind frames) while keeping sequence counters unsplit.
        subgroups: List[List[int]] = [idxs]
        if plen >= 2 and len(idxs) >= 4:
            b0_vals = sorted({packets[i].payload[0] for i in idxs})
            if 2 <= len(b0_vals) <= 3:
                # Check if byte 0 stays constant over contiguous runs (phase transition)
                # rather than cycling every 1-2 packets (sequence counter).
                transitions = sum(
                    1
                    for a, b in zip(idxs, idxs[1:])
                    if packets[a].payload[0] != packets[b].payload[0]
                )
                if transitions <= max(2, len(b0_vals)):
                    by_b0: Dict[int, List[int]] = {}
                    for i in idxs:
                        by_b0.setdefault(packets[i].payload[0], []).append(i)
                    subgroups = [by_b0[k] for k in sorted(by_b0)]

        for grp in subgroups:
            chans = tuple(sorted({packets[i].channel for i in grp}))
            const_bytes: Dict[int, int] = {}
            var_indices: List[int] = []
            for pos in range(plen):
                vals = {packets[i].payload[pos] for i in grp}
                if len(vals) == 1:
                    const_bytes[pos] = next(iter(vals))
                else:
                    var_indices.append(pos)

            tags = {packets[i].phase_tag.lower() for i in grp if packets[i].phase_tag}
            if direction == "RX":
                role = "ACK_EMPTY" if plen == 0 else "TELEMETRY_RX"
            elif "bind" in tags or (len(chans) == 1 and len(var_indices) <= 2):
                role = "BIND"
            elif len(chans) >= 2:
                role = "FLIGHT_CONTROL"
            else:
                ham = _mean_pairwise_hamming([packets[i].payload for i in grp])
                role = "FLIGHT_CONTROL" if ham >= 1.0 else "UNKNOWN"

            clusters.append(
                PacketCluster(
                    cluster_id=f"C{cid}",
                    direction=direction,
                    payload_length=plen,
                    address_hex=addr_hex,
                    packet_count=len(grp),
                    channels=chans,
                    constant_bytes=const_bytes,
                    variable_indices=tuple(var_indices),
                    inferred_role=role,
                    member_indices=tuple(grp),
                )
            )
            cid += 1

    return clusters
