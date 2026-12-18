"""Module 7: Deterministic CRC-8, CRC-16, and modular checksum recovery."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple


STANDARD_CRC8_POLYS = (0x07, 0x31, 0x9B, 0xD5, 0x1D, 0x2F, 0x8C, 0xA7)
STANDARD_CRC16_POLYS = (0x1021, 0x8005, 0xA001, 0x8408, 0x3D65)


def _reflect8(b: int) -> int:
    out = 0
    for i in range(8):
        if (b >> i) & 1:
            out |= 1 << (7 - i)
    return out


def _reflect16(w: int) -> int:
    out = 0
    for i in range(16):
        if (w >> i) & 1:
            out |= 1 << (15 - i)
    return out


def crc8_compute(
    data: bytes,
    poly: int,
    init: int = 0x00,
    xorout: int = 0x00,
    refin: bool = False,
    refout: bool = False,
) -> int:
    crc = init & 0xFF
    for byte in data:
        b = _reflect8(byte) if refin else byte
        crc ^= b
        for _ in range(8):
            if crc & 0x80:
                crc = ((crc << 1) ^ poly) & 0xFF
            else:
                crc = (crc << 1) & 0xFF
    if refout:
        crc = _reflect8(crc)
    return (crc ^ xorout) & 0xFF


def crc16_compute(
    data: bytes,
    poly: int,
    init: int = 0xFFFF,
    xorout: int = 0x0000,
    refin: bool = False,
    refout: bool = False,
) -> int:
    crc = init & 0xFFFF
    for byte in data:
        b = _reflect8(byte) if refin else byte
        crc ^= b << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ poly) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    if refout:
        crc = _reflect16(crc)
    return (crc ^ xorout) & 0xFFFF


@dataclass(frozen=True)
class CRC8Candidate:
    poly: int
    init: int
    xorout: int
    refin: bool
    refout: bool


@dataclass(frozen=True)
class CRC16Candidate:
    poly: int
    init: int
    xorout: int
    refin: bool
    refout: bool
    endianness: str


@dataclass(frozen=True)
class ModularChecksumCandidate:
    kind: str  # "sum8", "xor8", "neg_sum8", "inv_sum8"
    start_index: int
    end_index: int
    target_index: int
    offset: int


def recover_crc8(
    messages: Sequence[bytes],
    targets: Sequence[int],
    polys: Sequence[int] = STANDARD_CRC8_POLYS,
    inits: Sequence[int] = (0x00, 0xFF),
    xorouts: Sequence[int] = (0x00, 0xFF),
) -> List[CRC8Candidate]:
    """Bounded deterministic search over standard CRC-8 parameter sets.
    Falls back to exhaustive 256-poly search (init=0x00/0xFF, xor=0x00) if none match."""
    if not messages or len(messages) != len(targets):
        return []

    matches: List[CRC8Candidate] = []
    for poly in polys:
        for init in inits:
            for xorout in xorouts:
                for refin, refout in ((False, False), (True, True)):
                    if all(
                        crc8_compute(m, poly, init, xorout, refin, refout) == t
                        for m, t in zip(messages, targets)
                    ):
                        matches.append(CRC8Candidate(poly, init, xorout, refin, refout))

    if not matches:
        for poly in range(1, 256):
            for init in (0x00, 0xFF):
                if all(crc8_compute(m, poly, init, 0x00, False, False) == t for m, t in zip(messages, targets)):
                    matches.append(CRC8Candidate(poly, init, 0x00, False, False))
    return matches


def recover_crc16(
    messages: Sequence[bytes],
    target_bytes: Sequence[bytes],
    polys: Sequence[int] = STANDARD_CRC16_POLYS,
) -> List[CRC16Candidate]:
    """Bounded deterministic search over standard CRC-16 parameter sets."""
    if not messages or len(messages) != len(target_bytes):
        return []

    matches: List[CRC16Candidate] = []
    for endian in ("big", "little"):
        targets = [int.from_bytes(tb, endian) for tb in target_bytes]
        for poly in polys:
            for init in (0x0000, 0xFFFF):
                for xorout in (0x0000, 0xFFFF):
                    for refin, refout in ((False, False), (True, True)):
                        if all(
                            crc16_compute(m, poly, init, xorout, refin, refout) == t
                            for m, t in zip(messages, targets)
                        ):
                            matches.append(CRC16Candidate(poly, init, xorout, refin, refout, endian))
    return matches


def recover_modular_checksum(payloads: Sequence[bytes]) -> List[ModularChecksumCandidate]:
    """Search for 8-bit sum, XOR, two's-complement, or bitwise-complement checksums
    at any byte position over contiguous slices."""
    if len(payloads) < 3:
        return []
    nbytes = min(len(p) for p in payloads)
    found: List[ModularChecksumCandidate] = []

    for tgt in range(nbytes):
        tgt_vals = [p[tgt] for p in payloads]
        if len(set(tgt_vals)) < 2:
            continue  # Constant byte is not an informative checksum
        for start in range(nbytes):
            for end in range(start + 2, nbytes + 1):
                if start <= tgt < end:
                    continue
                sums = [sum(p[start:end]) & 0xFF for p in payloads]
                xors = []
                for p in payloads:
                    acc = 0
                    for b in p[start:end]:
                        acc ^= b
                    xors.append(acc)

                # sum8 + offset
                offs = {(t - s) & 0xFF for s, t in zip(sums, tgt_vals)}
                if len(offs) == 1:
                    found.append(ModularChecksumCandidate("sum8", start, end, tgt, next(iter(offs))))
                # neg_sum8 + offset
                negs = {(t + s) & 0xFF for s, t in zip(sums, tgt_vals)}
                if len(negs) == 1:
                    found.append(ModularChecksumCandidate("neg_sum8", start, end, tgt, next(iter(negs))))
                # xor8 ^ offset
                xoffs = {t ^ x for x, t in zip(xors, tgt_vals)}
                if len(xoffs) == 1:
                    found.append(ModularChecksumCandidate("xor8", start, end, tgt, next(iter(xoffs))))
    return found
