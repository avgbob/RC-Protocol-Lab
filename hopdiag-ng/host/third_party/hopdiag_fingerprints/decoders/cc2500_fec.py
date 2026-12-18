"""TI CC2500/CC1101-style FEC (rate-1/2 K=3 convolutional) + 4x4 bit interleaving + PN9 whitening decoder.

Implements the standard TI DN504 / CC1101 / CC2500 hardware FEC + 4x4 interleaver + PN9 whitening
pipeline (MDMCFG1.FEC_EN=1, PKTCTRL0.WHITE_DATA=1) as a reusable, protocol-agnostic PHY decoder.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

from .bitstream import bit_reverse_bytes, bits_to_bytes, bytes_to_bits
from .cc2500_a7105_cyrf import cc2500_pn9_stream
from .checksums import crc16


@dataclass(frozen=True)
class Cc2500FecDecodedFrame:
    """Decoded frame from TI-style PN9 + 4x4 interleaved + K=3 (7,5) FEC bitstream."""

    plaintext: bytes
    payload: bytes
    viterbi_errors: int
    crc_ok: bool
    crc_received: int
    crc_computed: int
    pn9_bit_reversed: bool
    sync_prefix_hex: str


def interleave_4x4(bits: str) -> str:
    """Apply 4x4 bit-matrix interleaving over 16-bit blocks (transpose write-row, read-col)."""
    n_blocks = len(bits) // 16
    out = []
    for blk in range(n_blocks):
        chunk = bits[blk * 16 : (blk + 1) * 16]
        for c in range(4):
            for r in range(4):
                out.append(chunk[r * 4 + c])
    return "".join(out)


def deinterleave_4x4(bits: str) -> str:
    """Invert 4x4 bit-matrix interleaving over 16-bit blocks."""
    n_blocks = len(bits) // 16
    out = []
    for blk in range(n_blocks):
        chunk = bits[blk * 16 : (blk + 1) * 16]
        for r in range(4):
            for c in range(4):
                out.append(chunk[c * 4 + r])
    return "".join(out)


def conv_encode_k3(data: bytes, g0: int = 0b111, g1: int = 0b101) -> str:
    """Rate-1/2 K=3 convolutional encoder with generator polynomials (g0, g1) = (7, 5)."""
    bits = bytes_to_bits(data)
    state = 0
    out = []
    for ch in bits:
        in_bit = 1 if ch == "1" else 0
        reg = (in_bit << 2) | state
        o0 = bin(reg & g0).count("1") & 1
        o1 = bin(reg & g1).count("1") & 1
        out.append("1" if o0 else "0")
        out.append("1" if o1 else "0")
        state = (in_bit << 1) | (state >> 1)
    return "".join(out)


def viterbi_decode_k3(
    coded_bits: str,
    g0: int = 0b111,
    g1: int = 0b101,
    zero_init: bool = True,
) -> Tuple[int, bytes]:
    """Hard-decision Viterbi decoder for rate-1/2 K=3 convolutional code (g0=7, g1=5)."""
    n_pairs = len(coded_bits) // 2
    dp = {0: (0, [])} if zero_init else {s: (0, []) for s in range(4)}
    for i in range(n_pairs):
        rx0 = 1 if coded_bits[2 * i] == "1" else 0
        rx1 = 1 if coded_bits[2 * i + 1] == "1" else 0
        ndp = {}
        for st, (cost, path) in dp.items():
            for in_bit in (0, 1):
                reg = (in_bit << 2) | st
                o0 = bin(reg & g0).count("1") & 1
                o1 = bin(reg & g1).count("1") & 1
                nc = cost + (o0 ^ rx0) + (o1 ^ rx1)
                nst = (in_bit << 1) | (st >> 1)
                if nst not in ndp or nc < ndp[nst][0]:
                    ndp[nst] = (nc, path + [in_bit])
        dp = ndp
    best_cost, best_path = min(dp.values(), key=lambda x: x[0])
    bit_str = "".join("1" if b else "0" for b in best_path)
    n_bytes = len(bit_str) // 8
    return best_cost, bits_to_bytes(bit_str[: n_bytes * 8])


def encode_cc2500_fec_interleaved(
    payload: bytes,
    *,
    pn9_bit_reversed: bool = True,
    sync_prefix: bytes = b"",
    crc_poly: int = 0x1021,
    crc_init: int = 0xFFFF,
    crc_xorout: int = 0x0000,
    append_crc: bool = True,
) -> bytes:
    """Encode payload with optional CRC-16, K=3 (7,5) FEC, 4x4 bit interleaving, and TI PN9 whitening."""
    pt = payload
    if append_crc:
        c = crc16(sync_prefix + payload, poly=crc_poly, init=crc_init, xorout=crc_xorout)
        pt = payload + bytes([(c >> 8) & 0xFF, c & 0xFF])
    coded_bits = conv_encode_k3(pt)
    interleaved_bits = interleave_4x4(coded_bits)
    interleaved_bytes = bits_to_bytes(interleaved_bits)
    pn9 = cc2500_pn9_stream(len(interleaved_bytes))
    if pn9_bit_reversed:
        pn9 = bit_reverse_bytes(pn9)
    return bytes(a ^ b for a, b in zip(interleaved_bytes, pn9))


def decode_cc2500_fec_interleaved(
    raw_coded: bytes,
    *,
    pn9_bit_reversed: bool = True,
    pn9_offset: int = 0,
    sync_prefix: bytes = b"",
    crc_poly: int = 0x1021,
    crc_init: int = 0xFFFF,
    crc_xorout: int = 0x0000,
    g0: int = 0b111,
    g1: int = 0b101,
    zero_init: bool = True,
) -> Optional[Cc2500FecDecodedFrame]:
    """Decode TI-style PN9 + 4x4 interleaved + K=3 (7,5) FEC coded bytes and verify trailing CRC-16."""
    n_coded = (len(raw_coded) // 2) * 2
    if n_coded < 6:
        return None
    pn9 = cc2500_pn9_stream(pn9_offset + n_coded)
    if pn9_bit_reversed:
        pn9 = bit_reverse_bytes(pn9)
    unw = bytes(raw_coded[i] ^ pn9[pn9_offset + i] for i in range(n_coded))
    deint_bits = deinterleave_4x4(bytes_to_bits(unw))
    v_err, pt = viterbi_decode_k3(deint_bits, g0=g0, g1=g1, zero_init=zero_init)
    if len(pt) < 3:
        return None
    payload = pt[:-2]
    crc_rx = (pt[-2] << 8) | pt[-1]
    crc_calc = crc16(sync_prefix + payload, poly=crc_poly, init=crc_init, xorout=crc_xorout)
    return Cc2500FecDecodedFrame(
        plaintext=pt,
        payload=payload,
        viterbi_errors=v_err,
        crc_ok=(crc_rx == crc_calc),
        crc_received=crc_rx,
        crc_computed=crc_calc,
        pn9_bit_reversed=pn9_bit_reversed,
        sync_prefix_hex=sync_prefix.hex().upper(),
    )
