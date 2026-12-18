"""Offline HS6200 bitstream encoder/decoder matching MultiProtocol's HS6200_EMU.ino."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List

from .bitstream import shift_left_bits
from .checksums import crc16_update_bits

HS6200_SCRAMBLE = bytes([
    0x80, 0xF5, 0x3B, 0x0D, 0x6D, 0x2A, 0xF9, 0xBC,
    0x51, 0x8E, 0x4C, 0xFD, 0xC1, 0x65, 0xD0,
])


@dataclass
class Hs6200DecodedFrame:
    bit_shift: int
    byte_offset: int
    address_reg: bytes
    payload: bytes
    pid: int
    no_ack: bool
    crc_ok: bool


def _hs6200_crc(addr_reg: bytes, pcf_and_scr: bytes, plen: int) -> int:
    crc = 0xFFFF
    for b in reversed(addr_reg):
        crc = crc16_update_bits(crc, b, 8, 0x1021)
    for i in range(plen + 1):
        crc = crc16_update_bits(crc, pcf_and_scr[i], 8, 0x1021)
    crc = crc16_update_bits(crc, pcf_and_scr[plen + 1], 1, 0x1021)
    return crc


def encode_hs6200(addr_reg: bytes, payload: bytes, pid: int = 0, no_ack: bool = True, crc_en: bool = True) -> bytes:
    """Exact port of HS6200_SendPayload() from HS6200_EMU.ino."""
    plen = len(payload)
    if plen == 0 or plen > len(HS6200_SCRAMBLE):
        raise ValueError(f"HS6200 payload length must be 1..{len(HS6200_SCRAMBLE)}")

    out = bytearray()
    for b in reversed(addr_reg):
        out.append(b)
    out.append(addr_reg[0])
    out.append(addr_reg[0])

    pcf_start = len(out)
    out.append((((plen & 0x3F) << 2) | (pid & 0x03)) & 0xFF)
    s0 = payload[0] ^ HS6200_SCRAMBLE[0]
    out.append((((1 if no_ack else 0) << 7) | (s0 >> 1)) & 0xFF)
    for i in range(1, plen):
        prev_s = payload[i - 1] ^ HS6200_SCRAMBLE[i - 1]
        cur_s = payload[i] ^ HS6200_SCRAMBLE[i]
        out.append(((prev_s << 7) | (cur_s >> 1)) & 0xFF)
    last_s = payload[plen - 1] ^ HS6200_SCRAMBLE[plen - 1]
    out.append((last_s << 7) & 0xFF)

    if crc_en:
        c = _hs6200_crc(addr_reg, bytes(out[pcf_start:]) + b"\x00", plen)
        hcrc = (c >> 8) & 0xFF
        lcrc = c & 0xFF
        out[-1] |= (hcrc >> 1) & 0x7F
        out.append(((hcrc << 7) | (lcrc >> 1)) & 0xFF)
        out.append((lcrc << 7) & 0xFF)
    return bytes(out)


def decode_hs6200(raw: bytes, addr_reg: bytes) -> List[Hs6200DecodedFrame]:
    """Offline bit-sliding decoder for HS6200 frames."""
    prefix = bytes(reversed(addr_reg)) + bytes([addr_reg[0], addr_reg[0]])
    hits: List[Hs6200DecodedFrame] = []
    for sh in range(8):
        shifted = shift_left_bits(raw, sh)
        start = 0
        while True:
            idx = shifted.find(prefix, start)
            if idx == -1:
                break
            p0 = idx + len(prefix)
            if p0 + 4 <= len(shifted):
                plen = (shifted[p0] >> 2) & 0x3F
                pid = shifted[p0] & 0x03
                no_ack = bool((shifted[p0 + 1] >> 7) & 1)
                needed = p0 + plen + 4
                if 1 <= plen <= len(HS6200_SCRAMBLE) and needed <= len(shifted):
                    seg = shifted[p0:needed]
                    hcrc = (((seg[plen + 1] & 0x7F) << 1) | ((seg[plen + 2] >> 7) & 1)) & 0xFF
                    lcrc = (((seg[plen + 2] & 0x7F) << 1) | ((seg[plen + 3] >> 7) & 1)) & 0xFF
                    rx_crc = (hcrc << 8) | lcrc

                    crc_in = bytearray(seg[: plen + 2])
                    crc_in[plen + 1] &= 0x80
                    comp = _hs6200_crc(addr_reg, bytes(crc_in) + b"\x00", plen)
                    if rx_crc == comp:
                        scr_pay = bytearray(plen)
                        for i in range(plen):
                            scr_pay[i] = (((seg[i + 1] << 1) & 0xFE) | ((seg[i + 2] >> 7) & 1)) & 0xFF
                        plain = bytes(scr_pay[i] ^ HS6200_SCRAMBLE[i] for i in range(plen))
                        hits.append(
                            Hs6200DecodedFrame(
                                bit_shift=sh,
                                byte_offset=idx,
                                address_reg=addr_reg,
                                payload=plain,
                                pid=pid,
                                no_ack=no_ack,
                                crc_ok=True,
                            )
                        )
            start = idx + 1
    return hits
