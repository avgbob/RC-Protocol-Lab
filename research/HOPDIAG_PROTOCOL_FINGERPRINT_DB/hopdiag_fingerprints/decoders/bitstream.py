"""Offline bitstream manipulation: arbitrary bit shifts (0..7), bit reversal, inversion, and alignment search."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

BIT_REV_TABLE = bytes(
    int(f"{b:08b}"[::-1], 2) for b in range(256)
)


def bit_reverse_byte(b: int) -> int:
    return BIT_REV_TABLE[b & 0xFF]


def bit_reverse_bytes(data: bytes) -> bytes:
    return bytes(BIT_REV_TABLE[b] for b in data)


def invert_bytes(data: bytes) -> bytes:
    return bytes((~b) & 0xFF for b in data)


def bytes_to_bits(data: bytes) -> str:
    return "".join(f"{b:08b}" for b in data)


def bits_to_bytes(bits: str) -> bytes:
    n = (len(bits) // 8) * 8
    return bytes(int(bits[i : i + 8], 2) for i in range(0, n, 8))


def shift_left_bits(data: bytes, shift: int) -> bytes:
    """Shift a byte stream left by shift bits (0..7), discarding the leading shift bits.

    Returns len(data) - 1 bytes when shift > 0 (or len(data) when shift == 0) so every output
    byte is 100% composed of measured bits with zero zero-padding artifacts.
    """
    shift = shift % 8
    if shift == 0:
        return bytes(data)
    if len(data) < 2:
        return b""
    out = bytearray(len(data) - 1)
    inv = 8 - shift
    for i in range(len(data) - 1):
        out[i] = ((data[i] << shift) | (data[i + 1] >> inv)) & 0xFF
    return bytes(out)


def shift_left_bits_padded(data: bytes, shift: int, pad_bit: int = 0) -> bytes:
    """Shift left by shift bits, padding trailing bits with pad_bit (0 or 1)."""
    shift = shift % 8
    if shift == 0:
        return bytes(data)
    pad_byte = 0xFF if pad_bit else 0x00
    return shift_left_bits(data + bytes([pad_byte]), shift)


@dataclass
class AlignmentView:
    shift: int
    bit_reversed: bool
    inverted: bool
    data: bytes

    @property
    def hex(self) -> str:
        return self.data.hex().upper()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "shift": self.shift,
            "bit_reversed": self.bit_reversed,
            "inverted": self.inverted,
            "hex": self.hex,
            "length": len(self.data),
        }


def enumerate_alignments(data: bytes, include_reversed: bool = True, include_inverted: bool = True) -> List[AlignmentView]:
    """Generate all 8 bit-shift alignments x optional bit-reversal x optional bit-inversion."""
    views: List[AlignmentView] = []
    for inv in ([False, True] if include_inverted else [False]):
        base = invert_bytes(data) if inv else bytes(data)
        for sh in range(8):
            shifted = shift_left_bits(base, sh)
            if not shifted:
                continue
            views.append(AlignmentView(shift=sh, bit_reversed=False, inverted=inv, data=shifted))
            if include_reversed:
                views.append(
                    AlignmentView(
                        shift=sh,
                        bit_reversed=True,
                        inverted=inv,
                        data=bit_reverse_bytes(shifted),
                    )
                )
    return views


def find_repeating_byte_alignments(data: bytes, min_run: int = 3) -> List[Dict[str, Any]]:
    """Find all bit alignments (shift 0..7, normal/reversed/inverted) that produce a repeating byte run."""
    hits: List[Dict[str, Any]] = []
    for v in enumerate_alignments(data):
        b = v.data
        best_val = None
        best_run = 0
        best_pos = 0
        i = 0
        while i < len(b):
            j = i + 1
            while j < len(b) and b[j] == b[i]:
                j += 1
            run_len = j - i
            if run_len > best_run:
                best_run = run_len
                best_val = b[i]
                best_pos = i
            i = j
        if best_run >= min_run and best_val is not None:
            hits.append(
                {
                    "shift": v.shift,
                    "bit_reversed": v.bit_reversed,
                    "inverted": v.inverted,
                    "repeating_byte_hex": f"{best_val:02X}",
                    "run_length": best_run,
                    "start_offset": best_pos,
                    "aligned_hex": v.hex,
                }
            )
    return hits


def search_pattern_all_alignments(data: bytes, pattern: bytes) -> List[Tuple[int, int]]:
    """Search for pattern across all 8 bit shifts. Returns list of (bit_shift, byte_offset)."""
    matches: List[Tuple[int, int]] = []
    for sh in range(8):
        shifted = shift_left_bits(data, sh)
        start = 0
        while True:
            idx = shifted.find(pattern, start)
            if idx == -1:
                break
            matches.append((sh, idx))
            start = idx + 1
    return matches
