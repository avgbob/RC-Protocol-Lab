"""Offline Native NRF24L01 ShockBurst (SB) and Enhanced ShockBurst (ESB) bitstream decoders."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from .bitstream import bits_to_bytes, bytes_to_bits, shift_left_bits
from .checksums import crc8, crc16


@dataclass
class Nrf24DecodedFrame:
    mode: str  # "NRF24_SB" or "NRF24_ESB"
    bit_shift: int
    byte_offset: int
    address: bytes
    payload: bytes
    pid: Optional[int]
    no_ack: Optional[bool]
    crc_len: int
    crc_received: int
    crc_computed: int
    crc_ok: bool


def encode_nrf24_sb(address: bytes, payload: bytes, crc_len: int = 2) -> bytes:
    """Encode an on-air NRF24 ShockBurst frame: [preamble 1B][addr][payload][crc]."""
    preamble = bytes([0xAA if (address[0] & 0x80) else 0x55])
    body = address + payload
    if crc_len == 2:
        c = crc16(body, poly=0x1021, init=0xFFFF)
        crc_bytes = bytes([(c >> 8) & 0xFF, c & 0xFF])
    elif crc_len == 1:
        c = crc8(body, poly=0x07, init=0xFF)
        crc_bytes = bytes([c])
    else:
        crc_bytes = b""
    return preamble + body + crc_bytes


def decode_nrf24_sb(
    raw: bytes,
    address: bytes,
    payload_len: int,
    crc_len: int = 2,
) -> List[Nrf24DecodedFrame]:
    """Offline bit-sliding decoder for native NRF24 ShockBurst."""
    hits: List[Nrf24DecodedFrame] = []
    addr_len = len(address)
    for sh in range(8):
        shifted = shift_left_bits(raw, sh)
        start = 0
        while True:
            idx = shifted.find(address, start)
            if idx == -1:
                break
            end = idx + addr_len + payload_len + crc_len
            if end <= len(shifted):
                payload = shifted[idx + addr_len : idx + addr_len + payload_len]
                body = address + payload
                if crc_len == 2:
                    rx_crc = (shifted[end - 2] << 8) | shifted[end - 1]
                    comp = crc16(body, poly=0x1021, init=0xFFFF)
                    ok = rx_crc == comp
                elif crc_len == 1:
                    rx_crc = shifted[end - 1]
                    comp = crc8(body, poly=0x07, init=0xFF)
                    ok = rx_crc == comp
                else:
                    rx_crc = 0
                    comp = 0
                    ok = True
                if ok:
                    hits.append(
                        Nrf24DecodedFrame(
                            mode="NRF24_SB",
                            bit_shift=sh,
                            byte_offset=idx,
                            address=address,
                            payload=payload,
                            pid=None,
                            no_ack=None,
                            crc_len=crc_len,
                            crc_received=rx_crc,
                            crc_computed=comp,
                            crc_ok=True,
                        )
                    )
            start = idx + 1
    return hits


def _crc16_bitstring(bits: str, init: int = 0xFFFF, poly: int = 0x1021) -> int:
    crc = init & 0xFFFF
    for ch in bits:
        bit = 1 if ch == "1" else 0
        msb = (crc >> 15) & 1
        crc = (crc << 1) & 0xFFFF
        if msb ^ bit:
            crc ^= poly
    return crc


def _crc8_bitstring(bits: str, init: int = 0xFF, poly: int = 0x07) -> int:
    crc = init & 0xFF
    for ch in bits:
        bit = 1 if ch == "1" else 0
        msb = (crc >> 7) & 1
        crc = (crc << 1) & 0xFF
        if msb ^ bit:
            crc ^= poly
    return crc


def encode_nrf24_esb(
    address: bytes,
    payload: bytes,
    pid: int = 0,
    no_ack: bool = False,
    crc_len: int = 2,
) -> bytes:
    """Encode an on-air NRF24 Enhanced ShockBurst frame with 9-bit PCF (6b len, 2b PID, 1b NO_ACK)."""
    preamble = bytes([0xAA if (address[0] & 0x80) else 0x55])
    pcf = ((len(payload) & 0x3F) << 3) | ((pid & 0x03) << 1) | (1 if no_ack else 0)
    bitstr = bytes_to_bits(address) + f"{pcf:09b}" + bytes_to_bits(payload)
    if crc_len == 2:
        c = _crc16_bitstring(bitstr)
        bitstr += f"{c:016b}"
    elif crc_len == 1:
        c = _crc8_bitstring(bitstr)
        bitstr += f"{c:08b}"
    full_bits = bytes_to_bits(preamble) + bitstr
    rem = len(full_bits) % 8
    if rem:
        full_bits += "0" * (8 - rem)
    return bits_to_bytes(full_bits)


def decode_nrf24_esb(
    raw: bytes,
    address: bytes,
    crc_len: int = 2,
) -> List[Nrf24DecodedFrame]:
    """Offline bit-sliding decoder for native NRF24 Enhanced ShockBurst (arbitrary 9-bit PCF)."""
    hits: List[Nrf24DecodedFrame] = []
    raw_bits = bytes_to_bits(raw)
    addr_bits = bytes_to_bits(address)
    addr_bit_len = len(addr_bits)

    start = 0
    while True:
        pos = raw_bits.find(addr_bits, start)
        if pos == -1:
            break
        pcf_start = pos + addr_bit_len
        if pcf_start + 9 <= len(raw_bits):
            pcf = int(raw_bits[pcf_start : pcf_start + 9], 2)
            plen = (pcf >> 3) & 0x3F
            pid = (pcf >> 1) & 0x03
            no_ack = bool(pcf & 1)
            pay_start = pcf_start + 9
            pay_end = pay_start + plen * 8
            crc_end = pay_end + crc_len * 8
            if 0 <= plen <= 32 and crc_end <= len(raw_bits):
                frame_bits = raw_bits[pos:pay_end]
                payload = bits_to_bytes(raw_bits[pay_start:pay_end])
                if crc_len == 2:
                    rx_crc = int(raw_bits[pay_end:crc_end], 2)
                    comp = _crc16_bitstring(frame_bits)
                    ok = rx_crc == comp
                elif crc_len == 1:
                    rx_crc = int(raw_bits[pay_end:crc_end], 2)
                    comp = _crc8_bitstring(frame_bits)
                    ok = rx_crc == comp
                else:
                    rx_crc = 0
                    comp = 0
                    ok = True
                if ok:
                    hits.append(
                        Nrf24DecodedFrame(
                            mode="NRF24_ESB",
                            bit_shift=pos % 8,
                            byte_offset=pos // 8,
                            address=address,
                            payload=payload,
                            pid=pid,
                            no_ack=no_ack,
                            crc_len=crc_len,
                            crc_received=rx_crc,
                            crc_computed=comp,
                            crc_ok=True,
                        )
                    )
        start = pos + 1
    return hits
