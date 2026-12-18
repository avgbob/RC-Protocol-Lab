"""Offline SSV7241 / FQ777 / XBM-37 and BK2425 bitstream encoder/decoder.

Faithfully matches MultiProtocol's FQ777_nrf24l01.ino (pinned commit 85810ab2):
- Bind address: {0xE7, 0xE7, 0xE7, 0xE7, 0x67} (transmitted MSByte-first on air: 67 E7 E7 E7 E7)
- 9-bit ESB-like PCF: ((len & 0x3F) << 3) | ((pid & 0x03) << 1) | 0
- CRC-16/CCITT (poly 0x1021, init 0x3C18) over 7-byte bit-shifted [addr, pcf] header + unscrambled payload
- Payload and CRC XORed with 30-byte ssv_xor[] table
- Packed into NRF24L01 raw payload with 1-bit shift (len + 4 bytes).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Tuple

from .bitstream import shift_left_bits
from .checksums import crc16_update_bits
from .nrf24 import Nrf24DecodedFrame, decode_nrf24_esb, encode_nrf24_esb

SSV_XOR_TABLE = bytes([
    0x80, 0x44, 0x64, 0x75, 0x6C, 0x71, 0x2A, 0x36,
    0x7C, 0xF1, 0x6E, 0x52, 0x09, 0x9D, 0x1F, 0x78,
    0x3F, 0xE1, 0xEE, 0x16, 0x6D, 0xE8, 0x73, 0x09,
    0x15, 0xD7, 0x92, 0xE7, 0x03, 0xBA,
])

FQ777_BIND_ADDR_REG = bytes([0xE7, 0xE7, 0xE7, 0xE7, 0x67])
FQ777_BIND_ADDR_AIR = bytes(reversed(FQ777_BIND_ADDR_REG))  # 67 E7 E7 E7 E7


@dataclass
class Ssv7241DecodedFrame:
    bit_shift: int
    byte_offset: int
    address_reg: bytes
    address_air: bytes
    payload: bytes
    pid: int
    crc_received: int
    crc_computed: int
    crc_ok: bool


def ssv_pack_dpl(addr_reg: bytes, pid: int, payload: bytes) -> bytes:
    """Exact port of ssv_pack_dpl() from FQ777_nrf24l01.ino."""
    if len(addr_reg) != 5:
        raise ValueError("SSV7241 requires a 5-byte address")
    plen = len(payload)
    if plen + 2 > len(SSV_XOR_TABLE):
        raise ValueError("Payload exceeds 28 bytes (SSV_XOR_TABLE limit)")

    pcf = ((plen & 0x3F) << 3) | ((pid & 0x03) << 1)
    header = bytes([
        (addr_reg[4] >> 7) & 0xFF,
        ((addr_reg[3] >> 7) | (addr_reg[4] << 1)) & 0xFF,
        ((addr_reg[2] >> 7) | (addr_reg[3] << 1)) & 0xFF,
        ((addr_reg[1] >> 7) | (addr_reg[2] << 1)) & 0xFF,
        ((addr_reg[0] >> 7) | (addr_reg[1] << 1)) & 0xFF,
        ((pcf >> 7) | (addr_reg[0] << 1)) & 0xFF,
        pcf & 0xFF,
    ])

    crc = 0x3C18
    for b in header:
        crc = crc16_update_bits(crc, b, 8, 0x1021)
    for b in payload:
        crc = crc16_update_bits(crc, b, 8, 0x1021)

    enc_pay = bytes(payload[i] ^ SSV_XOR_TABLE[i] for i in range(plen))
    enc_crc = crc ^ (SSV_XOR_TABLE[plen] << 8) ^ SSV_XOR_TABLE[plen + 1]

    packed = bytearray(plen + 4)
    packed[0] = (pcf >> 1) & 0xFF
    packed[1] = ((pcf << 7) | (enc_pay[0] >> 1)) & 0xFF
    for i in range(plen - 1):
        packed[i + 2] = ((enc_pay[i] << 7) | (enc_pay[i + 1] >> 1)) & 0xFF
    packed[plen + 1] = ((enc_pay[plen - 1] << 7) | (enc_crc >> 9)) & 0xFF
    packed[plen + 2] = (enc_crc >> 1) & 0xFF
    packed[plen + 3] = (enc_crc << 7) & 0xFF
    return bytes(packed)


def encode_ssv7241_on_air(addr_reg: bytes, pid: int, payload: bytes) -> bytes:
    """Encode full on-air SSV7241 frame as transmitted by NRF24L01 (preamble + air addr + packed)."""
    addr_air = bytes(reversed(addr_reg))
    preamble = bytes([0xAA if (addr_air[0] & 0x80) else 0x55])
    packed = ssv_pack_dpl(addr_reg, pid, payload)
    return preamble + addr_air + packed


def ssv_unpack_dpl(addr_reg: bytes, packed: bytes) -> Tuple[bytes, int, int, int, bool]:
    """Invert ssv_pack_dpl() and verify SSV7241 CRC-16 (init 0x3C18)."""
    if len(packed) < 5:
        return b"", 0, 0, 0, False
    pcf = ((packed[0] << 1) | ((packed[1] >> 7) & 1)) & 0x1FF
    plen = (pcf >> 3) & 0x3F
    pid = (pcf >> 1) & 0x03
    if plen == 0 or plen + 2 > len(SSV_XOR_TABLE) or len(packed) < plen + 4:
        return b"", pid, 0, 0, False

    enc_pay = bytearray(plen)
    for i in range(plen):
        enc_pay[i] = (((packed[i + 1] << 1) & 0xFE) | ((packed[i + 2] >> 7) & 1)) & 0xFF
    enc_crc = (
        ((packed[plen + 1] & 0x7F) << 9)
        | (packed[plen + 2] << 1)
        | ((packed[plen + 3] >> 7) & 1)
    ) & 0xFFFF

    payload = bytes(enc_pay[i] ^ SSV_XOR_TABLE[i] for i in range(plen))
    rx_crc = enc_crc ^ (SSV_XOR_TABLE[plen] << 8) ^ SSV_XOR_TABLE[plen + 1]

    header = bytes([
        (addr_reg[4] >> 7) & 0xFF,
        ((addr_reg[3] >> 7) | (addr_reg[4] << 1)) & 0xFF,
        ((addr_reg[2] >> 7) | (addr_reg[3] << 1)) & 0xFF,
        ((addr_reg[1] >> 7) | (addr_reg[2] << 1)) & 0xFF,
        ((addr_reg[0] >> 7) | (addr_reg[1] << 1)) & 0xFF,
        ((pcf >> 7) | (addr_reg[0] << 1)) & 0xFF,
        pcf & 0xFF,
    ])
    comp = 0x3C18
    for b in header:
        comp = crc16_update_bits(comp, b, 8, 0x1021)
    for b in payload:
        comp = crc16_update_bits(comp, b, 8, 0x1021)

    return payload, pid, rx_crc, comp, (rx_crc == comp)


def decode_ssv7241(raw: bytes, addr_reg: bytes = FQ777_BIND_ADDR_REG) -> List[Ssv7241DecodedFrame]:
    """Offline bit-sliding decoder for SSV7241 (FQ777/XBM-37) frames across all 8 bit shifts."""
    addr_air = bytes(reversed(addr_reg))
    hits: List[Ssv7241DecodedFrame] = []
    for sh in range(8):
        shifted = shift_left_bits(raw, sh)
        start = 0
        while True:
            idx = shifted.find(addr_air, start)
            if idx == -1:
                break
            packed = shifted[idx + 5 :]
            payload, pid, rx_crc, comp, ok = ssv_unpack_dpl(addr_reg, packed)
            if ok:
                hits.append(
                    Ssv7241DecodedFrame(
                        bit_shift=sh,
                        byte_offset=idx,
                        address_reg=addr_reg,
                        address_air=addr_air,
                        payload=payload,
                        pid=pid,
                        crc_received=rx_crc,
                        crc_computed=comp,
                        crc_ok=True,
                    )
                )
            start = idx + 1
    return hits


def encode_bk2425_esb(address: bytes, payload: bytes, pid: int = 0, no_ack: bool = False) -> bytes:
    """BK2425 on-air ESB framing is wire-compatible with NRF24L01 Enhanced ShockBurst."""
    return encode_nrf24_esb(address, payload, pid=pid, no_ack=no_ack, crc_len=2)


def decode_bk2425_esb(raw: bytes, address: bytes) -> List[Nrf24DecodedFrame]:
    """Offline decoder for BK2425 ESB frames (wire-compatible with NRF24L01 ESB)."""
    return decode_nrf24_esb(raw, address, crc_len=2)
