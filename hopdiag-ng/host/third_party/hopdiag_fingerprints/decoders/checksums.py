"""Offline CRC and application-level checksum library (pure Python stdlib)."""

from __future__ import annotations

from typing import Iterable

from .bitstream import bit_reverse_byte


def crc8(
    data: bytes,
    poly: int = 0x07,
    init: int = 0x00,
    xorout: int = 0x00,
    refin: bool = False,
    refout: bool = False,
) -> int:
    crc = init & 0xFF
    for byte in data:
        b = bit_reverse_byte(byte) if refin else byte
        crc ^= b
        for _ in range(8):
            if crc & 0x80:
                crc = ((crc << 1) ^ poly) & 0xFF
            else:
                crc = (crc << 1) & 0xFF
    if refout:
        crc = bit_reverse_byte(crc)
    return (crc ^ xorout) & 0xFF


def crc16_update_bits(crc: int, byte: int, bits: int = 8, poly: int = 0x1021) -> int:
    """Exact port of MultiProtocol's crc16_update(uint8_t a, uint8_t bits) (MSB-first)."""
    crc ^= (byte & 0xFF) << 8
    for _ in range(bits):
        if crc & 0x8000:
            crc = ((crc << 1) ^ poly) & 0xFFFF
        else:
            crc = (crc << 1) & 0xFFFF
    return crc


def crc16(
    data: bytes,
    poly: int = 0x1021,
    init: int = 0xFFFF,
    xorout: int = 0x0000,
    refin: bool = False,
    refout: bool = False,
) -> int:
    crc = init & 0xFFFF
    for byte in data:
        b = bit_reverse_byte(byte) if refin else byte
        crc = crc16_update_bits(crc, b, 8, poly)
    if refout:
        crc = int(f"{crc:016b}"[::-1], 2)
    return (crc ^ xorout) & 0xFFFF


def sum8(data: Iterable[int], init: int = 0) -> int:
    return (init + sum(b & 0xFF for b in data)) & 0xFF


def neg_sum8(data: Iterable[int]) -> int:
    return (-sum(b & 0xFF for b in data)) & 0xFF


def xor8(data: Iterable[int], init: int = 0) -> int:
    acc = init & 0xFF
    for b in data:
        acc ^= b & 0xFF
    return acc


def nibble_sum8(data: Iterable[int]) -> int:
    acc = 0
    for b in data:
        acc = (acc + ((b >> 4) & 0x0F) + (b & 0x0F)) & 0xFF
    return acc


def fletcher16(data: bytes) -> int:
    s1 = 0
    s2 = 0
    for b in data:
        s1 = (s1 + b) % 255
        s2 = (s2 + s1) % 255
    return (s2 << 8) | s1


def crc16_reflected(
    data: bytes,
    poly: int = 0xA001,
    init: int = 0xFFFF,
    xorout: int = 0x0000,
) -> int:
    """LSB-first reflected CRC-16 (e.g. CRC-16/IBM / CRC-16/MODBUS with poly=0xA001)."""
    crc = init & 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ poly
            else:
                crc >>= 1
    return (crc ^ xorout) & 0xFFFF
