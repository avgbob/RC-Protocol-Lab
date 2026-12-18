"""Pure-Python XN297 frame recovery, a direct port of the XN297 parts of mpm-v2 src/core/frame.c (GPL-3.0,
Raphael Coeffic), for hosts without a C compiler (Windows operator PCs). Equivalence with frame.c is checked by
host/tests/test_xn297_py.py on random frames and noise; frame.c (via xn297_probe.c) stays the reference."""
from __future__ import annotations

SCR = bytes([0xE3, 0xB1, 0x4B, 0xEA, 0x85, 0xBC, 0xE5, 0x66, 0x0D, 0xAE, 0x8C, 0x88, 0x12,
             0x69, 0xEE, 0x1F, 0xC7, 0x62, 0x97, 0xD5, 0x0B, 0x79, 0xCA, 0xCC, 0x1B, 0x5D,
             0x19, 0x10, 0x24, 0xD3, 0xDC, 0x3F, 0x8E, 0xC5, 0x2F, 0xAA, 0x16, 0xF3, 0x95])
CRC_INIT = 0xB5D2


def _br(b):
    return int("{:08b}".format(b & 0xFF)[::-1], 2)


def _crc16(crc, b, bits=8):
    crc ^= (b & 0xFF) << 8
    for _ in range(bits):
        crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def _crc_buf(crc, data):
    for b in data:
        crc = _crc16(crc, b)
    return crc


def _xorout(scramble, bits):
    x = 0xFFFF ^ CRC_INIT
    lfsr = 0x71
    for i in range(bits + 16):
        s = (lfsr >> 6) if scramble else 0
        lfsr = ((lfsr << 1) | (((lfsr >> 6) ^ (lfsr >> 2)) & 1)) & 0x7F
        if i < bits:
            x = ((x << 1) ^ 0x1021) & 0xFFFF if ((x >> 15) ^ s) else (x << 1) & 0xFFFF
        else:
            x ^= (s << (bits + 15 - i)) & 0xFFFF
    return (~x) & 0xFFFF


def _s(scramble, i):
    return SCR[i] if scramble and i < len(SCR) else 0


def probe(air: bytes, max_out=8):
    out = []
    n = len(air)
    for scramble in (True, False):
        for L in (5, 4, 3):
            if n < L + 3:
                continue
            addr = bytes(air[L - 1 - i] ^ _s(scramble, L - 1 - i) for i in range(L))   # as given to SetTXAddr
            for enh in (True, False):
                if enh:
                    b = air[L:]
                    size = (b[0] ^ _s(scramble, L)) >> 1
                    if size > 32 or L + size + 2 > len(SCR) or len(b) < size + 4:
                        continue
                    pay = bytes(_br(((b[i + 1] << 2) | (b[i + 2] >> 6)) & 0xFF) ^
                                _br(((_s(scramble, L + i + 1) << 2) | (_s(scramble, L + i + 2) >> 6)) & 0xFF)
                                for i in range(size))
                    crc = _crc_buf(CRC_INIT, air[:L + size + 1])
                    crc = _crc16(crc, b[size + 1] & 0xC0, 2)
                    crc ^= _xorout(scramble, 8 * (L + size) + 10)
                    rx = ((b[size + 1] << 10) | (b[size + 2] << 2) | (b[size + 3] >> 6)) & 0xFFFF
                    if crc == rx and len(out) < max_out:
                        pid = (((b[0] ^ _s(scramble, L)) & 1) << 1) | (((b[1] ^ _s(scramble, L + 1)) >> 7) & 1)
                        out.append({"addr": addr.hex(), "addr_len": L, "enhanced": True, "scramble": scramble,
                                    "payload": pay.hex(), "pid": pid})
                else:
                    for ln in range(1, 33):
                        if L + ln + 2 > len(SCR) or n < L + ln + 2:
                            continue
                        pay = bytes(_br(air[L + i] ^ _s(scramble, L + i)) for i in range(ln))
                        crc = _crc_buf(CRC_INIT, air[:L + ln]) ^ _xorout(scramble, 8 * (L + ln))
                        if air[L + ln] == crc >> 8 and air[L + ln + 1] == crc & 0xFF and len(out) < max_out:
                            out.append({"addr": addr.hex(), "addr_len": L, "enhanced": False, "scramble": scramble,
                                        "payload": pay.hex(), "pid": None})
    return out
