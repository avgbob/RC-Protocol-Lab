"""Offline LT8900 / LT8910 / LT8920 bitstream encoder/decoder matching NRF24l01_SPI.ino."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List

from .bitstream import bit_reverse_byte, bit_reverse_bytes, bits_to_bytes, bytes_to_bits
from .checksums import crc16_update_bits


@dataclass
class Lt8900DecodedFrame:
    bit_shift: int
    byte_offset: int
    sync_word: bytes
    payload: bytes
    crc_ok: bool


def encode_lt8900(
    sync_word: bytes,
    payload: bytes,
    preamble_len: int = 3,
    trailer_bits: int = 4,
    length_en: bool = True,
    crc_en: bool = True,
    crc_init: int = 0x00,
) -> bytes:
    """Encode an on-air LT8900 frame (preamble + bit-reversed sync word + trailer + [len] + payload + [crc16])."""
    addr_rev_order = bytes(reversed(sync_word))
    pre_byte = 0xAA if (addr_rev_order[0] & 0x01) else 0x55
    preamble = bytes([pre_byte] * max(1, preamble_len))
    sync_air = bit_reverse_bytes(addr_rev_order)
    tr_byte = 0xAA if ((sync_air[-1] & 0x01) == 0) else 0x55
    trailer_str = f"{tr_byte:08b}" * 3
    trailer_str = trailer_str[:trailer_bits]

    body = (bytes([len(payload)]) + payload) if length_en else bytes(payload)
    if crc_en:
        crc = crc_init & 0xFF
        for b in body:
            crc = crc16_update_bits(crc, b, 8, 0x1021)
        body += bytes([(crc >> 8) & 0xFF, crc & 0xFF])
    body_air = bit_reverse_bytes(body)

    full_bits = bytes_to_bits(preamble + sync_air) + trailer_str + bytes_to_bits(body_air)
    rem = len(full_bits) % 8
    if rem:
        full_bits += "0" * (8 - rem)
    return bits_to_bytes(full_bits)


def decode_lt8900(
    raw: bytes,
    sync_word: bytes,
    trailer_bits: int = 4,
    length_en: bool = True,
    fixed_len: int = 0,
    crc_en: bool = True,
    crc_init: int = 0x00,
) -> List[Lt8900DecodedFrame]:
    """Offline bit-sliding decoder for LT8900 frames."""
    addr_rev_order = bytes(reversed(sync_word))
    sync_air_bits = bytes_to_bits(bit_reverse_bytes(addr_rev_order))
    raw_bits = bytes_to_bits(raw)
    hits: List[Lt8900DecodedFrame] = []

    start = 0
    while True:
        pos = raw_bits.find(sync_air_bits, start)
        if pos == -1:
            break
        body_start = pos + len(sync_air_bits) + trailer_bits
        if body_start + 8 <= len(raw_bits):
            if length_en:
                plen = bit_reverse_byte(int(raw_bits[body_start : body_start + 8], 2))
                total_bytes = 1 + plen + (2 if crc_en else 0)
            else:
                plen = fixed_len
                total_bytes = plen + (2 if crc_en else 0)
            body_end = body_start + total_bytes * 8
            if 1 <= plen <= 64 and body_end <= len(raw_bits):
                body = bit_reverse_bytes(bits_to_bytes(raw_bits[body_start:body_end]))
                data_part = body[:-2] if crc_en else body
                ok = True
                if crc_en:
                    rx_crc = (body[-2] << 8) | body[-1]
                    comp = crc_init & 0xFF
                    for b in data_part:
                        comp = crc16_update_bits(comp, b, 8, 0x1021)
                    ok = rx_crc == comp
                if ok:
                    pay = data_part[1:] if length_en else data_part
                    hits.append(
                        Lt8900DecodedFrame(
                            bit_shift=pos % 8,
                            byte_offset=pos // 8,
                            sync_word=sync_word,
                            payload=pay,
                            crc_ok=True,
                        )
                    )
        start = pos + 1
    return hits
