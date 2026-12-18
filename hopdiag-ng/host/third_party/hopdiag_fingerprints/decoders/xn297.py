"""Offline XN297 and XN297L (normal & enhanced) bitstream encoder/decoder.

Faithfully matches MultiProtocol's XN297_EMU.ino (pinned commit 85810ab2):
- Preamble: 0x71 0x0F 0x55
- Whitening LFSR: x^7 + x^3 + 1, seed 0x71, MSB first (E3 B1 4B EA 85 ...)
- CRC-16/CCITT (poly 0x1021, init 0xFFFF, xorout 0xFFFF) over unscrambled address (+ PCF) + payload,
  sent scrambled (XORed with following whitening bytes) and bit-reversed per byte on the air.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from .bitstream import bit_reverse_bytes, bits_to_bytes, bytes_to_bits, shift_left_bits
from .checksums import crc16_update_bits

XN297_PREAMBLE = bytes([0x71, 0x0F, 0x55])


def xn297_scramble_stream(num_bytes: int) -> bytes:
    """Generate exact XN297 whitening byte stream: x^7 + x^3 + 1, seed 0x71, MSB first."""
    lfsr = 0x71
    out = bytearray()
    for _ in range(num_bytes):
        byte = 0
        for _bit in range(8):
            s = (lfsr >> 6) & 1
            byte = (byte << 1) | s
            fb = ((lfsr >> 6) ^ (lfsr >> 2)) & 1
            lfsr = ((lfsr << 1) | fb) & 0x7F
        out.append(byte)
    return bytes(out)


def xn297_crc_xorout(scrambled: bool, num_bits: int) -> int:
    """Exact port of XN297_crc_xorout(bool scramble, uint16_t bits) from XN297_EMU.ino."""
    xorout = 0xFFFF ^ 0xB5D2
    lfsr = 0x71
    for i in range(num_bits + 16):
        s = ((lfsr >> 6) & 1) if scrambled else 0
        lfsr = ((lfsr << 1) | (((lfsr >> 6) ^ (lfsr >> 2)) & 1)) & 0x7F
        if i < num_bits:
            if ((xorout >> 15) ^ s) & 1:
                xorout = ((xorout << 1) ^ 0x1021) & 0xFFFF
            else:
                xorout = (xorout << 1) & 0xFFFF
        else:
            xorout ^= s << (num_bits + 15 - i)
    return (~xorout) & 0xFFFF


@dataclass
class Xn297DecodedFrame:
    enhanced: bool
    scrambled: bool
    bit_shift: int
    byte_offset: int
    address: bytes
    payload: bytes
    pid: Optional[int]
    no_ack: Optional[bool]
    crc_ok: bool


def encode_xn297_normal(
    address: bytes,
    payload: bytes,
    scrambled: bool = True,
    crc_en: bool = True,
) -> bytes:
    """Encode an on-air XN297 normal packet: [71 0F 55][on-air scrambled & bit-reversed addr+payload+crc]."""
    addr_air = bytes(reversed(address))
    plain = addr_air + payload
    scr = xn297_scramble_stream(len(plain) + 2) if scrambled else bytes(len(plain) + 2)

    crc = 0xFFFF
    body = bytearray()
    for i, b in enumerate(plain):
        crc = crc16_update_bits(crc, b, 8, 0x1021)
        body.append(b ^ scr[i])
    if crc_en:
        crc ^= 0xFFFF
        body.append(((crc >> 8) & 0xFF) ^ scr[len(plain)])
        body.append((crc & 0xFF) ^ scr[len(plain) + 1])

    on_air_body = bit_reverse_bytes(bytes(body))
    return XN297_PREAMBLE + on_air_body


def decode_xn297_normal(
    raw: bytes,
    addr_len: int = 5,
    payload_len: int = 9,
    scrambled: bool = True,
) -> List[Xn297DecodedFrame]:
    """Offline bit-sliding decoder for XN297 normal packets (locates 71 0F 55 preamble and verifies CRC)."""
    hits: List[Xn297DecodedFrame] = []
    scr = xn297_scramble_stream(addr_len + payload_len + 2) if scrambled else bytes(addr_len + payload_len + 2)
    frame_body_len = addr_len + payload_len + 2

    for sh in range(8):
        shifted = shift_left_bits(raw, sh)
        start = 0
        while True:
            idx = shifted.find(XN297_PREAMBLE, start)
            if idx == -1:
                break
            bstart = idx + 3
            bend = bstart + frame_body_len
            if bend <= len(shifted):
                unrev = bit_reverse_bytes(shifted[bstart:bend])
                plain = bytes(unrev[i] ^ scr[i] for i in range(addr_len + payload_len))
                rx_crc_hi = unrev[addr_len + payload_len] ^ scr[addr_len + payload_len]
                rx_crc_lo = unrev[addr_len + payload_len + 1] ^ scr[addr_len + payload_len + 1]
                rx_crc = (rx_crc_hi << 8) | rx_crc_lo

                crc = 0xFFFF
                for b in plain:
                    crc = crc16_update_bits(crc, b, 8, 0x1021)
                crc ^= 0xFFFF
                if rx_crc == crc:
                    hits.append(
                        Xn297DecodedFrame(
                            enhanced=False,
                            scrambled=scrambled,
                            bit_shift=sh,
                            byte_offset=idx,
                            address=bytes(reversed(plain[:addr_len])),
                            payload=plain[addr_len:],
                            pid=None,
                            no_ack=None,
                            crc_ok=True,
                        )
                    )
            start = idx + 1
    return hits


def encode_xn297_enhanced(
    address: bytes,
    payload: bytes,
    pid: int = 0,
    no_ack: bool = False,
    scrambled: bool = True,
) -> bytes:
    """Encode an on-air XN297L Enhanced packet (9-bit PCF after address, scrambled + bit-reversed)."""
    addr_air = bytes(reversed(address))
    pcf = ((len(payload) & 0x3F) << 3) | ((pid & 0x03) << 1) | (1 if no_ack else 0)
    plain_bits = bytes_to_bits(addr_air) + f"{pcf:09b}" + bytes_to_bits(payload)

    crc = 0xFFFF
    for ch in plain_bits:
        bit = 1 if ch == "1" else 0
        msb = (crc >> 15) & 1
        crc = (crc << 1) & 0xFFFF
        if msb ^ bit:
            crc ^= 0x1021
    crc ^= 0xFFFF
    full_plain_bits = plain_bits + f"{crc:016b}"

    scr_bytes = xn297_scramble_stream((len(full_plain_bits) + 7) // 8) if scrambled else bytes((len(full_plain_bits) + 7) // 8)
    scr_bits = bytes_to_bits(scr_bytes)[: len(full_plain_bits)]
    scr_out_bits = "".join("1" if a != b else "0" for a, b in zip(full_plain_bits, scr_bits))

    rem = len(scr_out_bits) % 8
    if rem:
        scr_out_bits += "0" * (8 - rem)
    on_air_body = bit_reverse_bytes(bits_to_bytes(scr_out_bits))
    return XN297_PREAMBLE + on_air_body


def decode_xn297_enhanced(
    raw: bytes,
    addr_len: int = 5,
    scrambled: bool = True,
) -> List[Xn297DecodedFrame]:
    """Offline bit-sliding decoder for XN297L Enhanced packets."""
    hits: List[Xn297DecodedFrame] = []
    for sh in range(8):
        shifted = shift_left_bits(raw, sh)
        start = 0
        while True:
            idx = shifted.find(XN297_PREAMBLE, start)
            if idx == -1:
                break
            bstart = idx + 3
            if bstart + addr_len + 4 <= len(shifted):
                rem_bytes = bit_reverse_bytes(shifted[bstart:])
                scr_bytes = xn297_scramble_stream(len(rem_bytes)) if scrambled else bytes(len(rem_bytes))
                plain_bytes = bytes(a ^ b for a, b in zip(rem_bytes, scr_bytes))
                pbits = bytes_to_bits(plain_bytes)
                abits_len = addr_len * 8
                pcf = int(pbits[abits_len : abits_len + 9], 2)
                plen = (pcf >> 3) & 0x3F
                pid = (pcf >> 1) & 0x03
                no_ack = bool(pcf & 1)
                pay_start = abits_len + 9
                pay_end = pay_start + plen * 8
                crc_end = pay_end + 16
                if 0 <= plen <= 32 and crc_end <= len(pbits):
                    crc = 0xFFFF
                    for ch in pbits[:pay_end]:
                        bit = 1 if ch == "1" else 0
                        msb = (crc >> 15) & 1
                        crc = (crc << 1) & 0xFFFF
                        if msb ^ bit:
                            crc ^= 0x1021
                    crc ^= 0xFFFF
                    rx_crc = int(pbits[pay_end:crc_end], 2)
                    if rx_crc == crc:
                        addr_air = bits_to_bytes(pbits[:abits_len])
                        payload = bits_to_bytes(pbits[pay_start:pay_end])
                        hits.append(
                            Xn297DecodedFrame(
                                enhanced=True,
                                scrambled=scrambled,
                                bit_shift=sh,
                                byte_offset=idx,
                                address=bytes(reversed(addr_air)),
                                payload=payload,
                                pid=pid,
                                no_ack=no_ack,
                                crc_ok=True,
                            )
                        )
            start = idx + 1
    return hits
