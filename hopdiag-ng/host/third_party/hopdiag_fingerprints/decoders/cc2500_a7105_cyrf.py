"""Offline decoders for CC2500 (PN9 + CRC-16/0x8005), A7105 (ID + whitening + CRC-16), and CYRF6936 (DSSS PN + CRC-16)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Tuple

from .bitstream import shift_left_bits
from .checksums import crc16


def cc2500_pn9_stream(num_bytes: int) -> bytes:
    """TI CC2500 hardware PN9 whitening sequence: x^9 + x^5 + 1, init 0x1FF, LSB-first per byte."""
    lfsr = 0x1FF
    out = bytearray()
    for _ in range(num_bytes):
        out.append(lfsr & 0xFF)
        for _bit in range(8):
            fb = ((lfsr >> 0) ^ (lfsr >> 5)) & 1
            lfsr = ((lfsr >> 1) | (fb << 8)) & 0x1FF
    return bytes(out)


@dataclass
class Cc2500DecodedFrame:
    bit_shift: int
    byte_offset: int
    sync_word: bytes
    payload: bytes
    whitened: bool
    crc_ok: bool


def encode_cc2500(
    payload: bytes,
    sync_word: bytes = b"\xD3\x91",
    whitened: bool = True,
    variable_length: bool = True,
    crc_en: bool = True,
) -> bytes:
    body = (bytes([len(payload)]) + payload) if variable_length else bytes(payload)
    if crc_en:
        c = crc16(body, poly=0x8005, init=0xFFFF)
        body += bytes([(c >> 8) & 0xFF, c & 0xFF])
    if whitened:
        pn9 = cc2500_pn9_stream(len(body))
        body = bytes(a ^ b for a, b in zip(body, pn9))
    return b"\xAA\xAA\xAA\xAA" + sync_word + body


def decode_cc2500(
    raw: bytes,
    sync_word: bytes = b"\xD3\x91",
    whitened: bool = True,
    variable_length: bool = True,
    fixed_len: int = 0,
    crc_en: bool = True,
) -> List[Cc2500DecodedFrame]:
    hits: List[Cc2500DecodedFrame] = []
    for sh in range(8):
        shifted = shift_left_bits(raw, sh)
        start = 0
        while True:
            idx = shifted.find(sync_word, start)
            if idx == -1:
                break
            bstart = idx + len(sync_word)
            if bstart + 2 <= len(shifted):
                rem = shifted[bstart:]
                pn9 = cc2500_pn9_stream(len(rem)) if whitened else bytes(len(rem))
                plain = bytes(a ^ b for a, b in zip(rem, pn9))
                plen = plain[0] if variable_length else fixed_len
                total = (1 if variable_length else 0) + plen + (2 if crc_en else 0)
                if 1 <= plen <= 64 and total <= len(plain):
                    seg = plain[:total]
                    data_part = seg[:-2] if crc_en else seg
                    ok = True
                    if crc_en:
                        rx_crc = (seg[-2] << 8) | seg[-1]
                        ok = rx_crc == crc16(data_part, poly=0x8005, init=0xFFFF)
                    if ok:
                        hits.append(
                            Cc2500DecodedFrame(
                                bit_shift=sh,
                                byte_offset=idx,
                                sync_word=sync_word,
                                payload=data_part[1:] if variable_length else data_part,
                                whitened=whitened,
                                crc_ok=True,
                            )
                        )
            start = idx + 1
    return hits


def a7105_whiten_stream(num_bytes: int, seed: int = 0x7F) -> bytes:
    """A7105 7-bit whitening LFSR (x^7 + x^4 + 1)."""
    lfsr = seed & 0x7F
    if lfsr == 0:
        lfsr = 0x7F
    out = bytearray()
    for _ in range(num_bytes):
        byte = 0
        for _bit in range(8):
            bit = lfsr & 1
            byte = (byte << 1) | bit
            fb = ((lfsr >> 0) ^ (lfsr >> 3)) & 1
            lfsr = ((lfsr >> 1) | (fb << 6)) & 0x7F
        out.append(byte)
    return bytes(out)


@dataclass
class A7105DecodedFrame:
    bit_shift: int
    byte_offset: int
    id_code: bytes
    payload: bytes
    crc_ok: bool


def encode_a7105(id_code: bytes, payload: bytes, whitened: bool = False, crc_en: bool = True) -> bytes:
    body = bytes(payload)
    if crc_en:
        c = crc16(body, poly=0x1021, init=0xFFFF)
        body += bytes([(c >> 8) & 0xFF, c & 0xFF])
    if whitened:
        w = a7105_whiten_stream(len(body))
        body = bytes(a ^ b for a, b in zip(body, w))
    return b"\x55\x55\x55\x55" + id_code + body


def decode_a7105(
    raw: bytes,
    id_code: bytes,
    payload_len: int,
    whitened: bool = False,
    crc_en: bool = True,
) -> List[A7105DecodedFrame]:
    hits: List[A7105DecodedFrame] = []
    total = payload_len + (2 if crc_en else 0)
    for sh in range(8):
        shifted = shift_left_bits(raw, sh)
        start = 0
        while True:
            idx = shifted.find(id_code, start)
            if idx == -1:
                break
            bstart = idx + len(id_code)
            if bstart + total <= len(shifted):
                seg = shifted[bstart : bstart + total]
                if whitened:
                    w = a7105_whiten_stream(total)
                    seg = bytes(a ^ b for a, b in zip(seg, w))
                pay = seg[:-2] if crc_en else seg
                ok = True
                if crc_en:
                    rx_crc = (seg[-2] << 8) | seg[-1]
                    ok = rx_crc == crc16(pay, poly=0x1021, init=0xFFFF)
                if ok:
                    hits.append(
                        A7105DecodedFrame(
                            bit_shift=sh,
                            byte_offset=idx,
                            id_code=id_code,
                            payload=pay,
                            crc_ok=True,
                        )
                    )
            start = idx + 1
    return hits


CYRF_DEFAULT_PN_CODE = bytes([0x83, 0xF7, 0xA8, 0x2D, 0x7A, 0x44, 0x64, 0xD3])


def _hamming_distance_64(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def encode_cyrf6936_8dr(payload: bytes, pn_code: bytes = CYRF_DEFAULT_PN_CODE, crc_seed: int = 0x0000) -> bytes:
    """Encode payload + CYRF CRC-16 (poly 0x8005) using 8DR 64-chip PN spreading (1 byte -> 8 chip-bytes)."""
    c = crc16(payload, poly=0x8005, init=crc_seed)
    full = payload + bytes([(c >> 8) & 0xFF, c & 0xFF])
    pn_int = int.from_bytes(pn_code, "big")
    out = bytearray()
    for b in full:
        rot = b & 0x3F
        inv = bool((b >> 6) & 1)
        sym = ((pn_int << rot) | (pn_int >> (64 - rot))) & ((1 << 64) - 1)
        if inv:
            sym ^= (1 << 64) - 1
        if (b >> 7) & 1:
            sym ^= 1
        out.extend(sym.to_bytes(8, "big"))
    return bytes(out)


def decode_cyrf6936_8dr(
    chips: bytes,
    pn_code: bytes = CYRF_DEFAULT_PN_CODE,
    crc_seed: int = 0x0000,
    max_chip_errors: int = 4,
) -> Tuple[bytes, bool]:
    """Correlate 64-chip symbols against PN code and verify CYRF CRC-16."""
    if len(chips) < 24 or len(chips) % 8 != 0:
        return b"", False
    pn_int = int.from_bytes(pn_code, "big")
    mask64 = (1 << 64) - 1
    codebook = []
    for b in range(256):
        rot = b & 0x3F
        inv = bool((b >> 6) & 1)
        sym = ((pn_int << rot) | (pn_int >> (64 - rot))) & mask64
        if inv:
            sym ^= mask64
        if (b >> 7) & 1:
            sym ^= 1
        codebook.append(sym)

    decoded = bytearray()
    for off in range(0, len(chips), 8):
        sym = int.from_bytes(chips[off : off + 8], "big")
        best_b = 0
        best_d = 65
        for b, ref in enumerate(codebook):
            d = _hamming_distance_64(sym, ref)
            if d < best_d:
                best_d = d
                best_b = b
                if d == 0:
                    break
        if best_d > max_chip_errors:
            return b"", False
        decoded.append(best_b)

    pay = bytes(decoded[:-2])
    rx_crc = (decoded[-2] << 8) | decoded[-1]
    ok = rx_crc == crc16(pay, poly=0x8005, init=crc_seed)
    return pay, ok
