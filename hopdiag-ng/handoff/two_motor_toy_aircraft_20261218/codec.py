"""Standalone reference codec for the two-motor toy aircraft link (host-side, Python standard library only).

Independent implementation of the verified frame format (see HANDOFF.md section 2). It is a REFERENCE for checking
captures and packet vectors on a host; it is not firmware and contains no radio code.

  plaintext (15 bytes)  --outer CRC-16/CCITT over address+pt[0:13]-->  pt[13:15]
  rate-1/2 K=3 convolutional code, generators 7 and 5 (MSB-first input, zero initial state, no tail)
  4x4 bit interleaver over each 16-bit group (written by rows, read by columns)
  PN9 whitening x^9+x^5+1, seed 0x1FF, each whitening byte bit-reversed
  on air: preamble AA, address E6 E7 E7 E7 E7, 30 coded bytes (36 bytes)

Checks inside the plaintext (DERIVED from captures, see HANDOFF.md section 3):
  inner CRC-16/MODBUS (poly 0x8005 reflected, init 0xFFFF) over pt[5:12]; high byte at pt[1], low byte at pt[12]
      (transmitter frames: bind and operational)
  additive check pt[6] = (pt[1] + pt[2] + pt[3] + pt[4] + pt[5]) mod 256   (receiver frames)
"""
from __future__ import annotations

PREAMBLE = bytes([0xAA])
ADDRESS = bytes.fromhex("E6E7E7E7E7")


# ---------------------------------------------------------------- checks
def crc16_ccitt(data: bytes, init: int = 0xFFFF) -> int:
    crc = init
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def crc16_modbus(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def outer_check(pt13: bytes) -> bytes:
    c = crc16_ccitt(ADDRESS + pt13)
    return bytes([c >> 8, c & 0xFF])


def with_inner_modbus(pt: bytearray) -> bytearray:
    c = crc16_modbus(bytes(pt[5:12]))
    pt[1], pt[12] = c >> 8, c & 0xFF
    return pt


def receiver_additive(pt: bytes) -> int:
    return sum(pt[1:6]) & 0xFF


# ---------------------------------------------------------------- coding
def _bits(data: bytes):
    return [(b >> (7 - i)) & 1 for b in data for i in range(8)]


def _bytes(bits) -> bytes:
    return bytes(sum(bit << (7 - i) for i, bit in enumerate(bits[k:k + 8])) for k in range(0, len(bits) - 7, 8))


def conv_encode(data: bytes):
    s1 = s2 = 0                        # the two previous input bits
    out = []
    for u in _bits(data):
        out += [u ^ s1 ^ s2, u ^ s2]   # g0 = 111, g1 = 101
        s1, s2 = u, s1
    return out


def interleave(bits):
    out = []
    for k in range(0, len(bits), 16):
        g = bits[k:k + 16]
        out += [g[4 * r + c] for c in range(4) for r in range(4)]
    return out


def deinterleave(bits):
    out = []
    for k in range(0, len(bits), 16):
        g = bits[k:k + 16]
        out += [g[4 * c + r] for r in range(4) for c in range(4)]
    return out


def pn9(n: int) -> bytes:
    lfsr, out = 0x1FF, bytearray()
    for _ in range(n):
        b = lfsr & 0xFF
        out.append(int("{:08b}".format(b)[::-1], 2))       # bit-reversed whitening byte
        for _ in range(8):
            fb = (lfsr ^ (lfsr >> 5)) & 1
            lfsr = (lfsr >> 1) | (fb << 8)
    return bytes(out)


def encode_block(pt15: bytes) -> bytes:
    """15-byte plaintext (checks already in place) -> 30 whitened coded bytes"""
    inter = _bytes(interleave(conv_encode(pt15)))
    return bytes(a ^ b for a, b in zip(inter, pn9(len(inter))))


def on_air(pt15: bytes) -> bytes:
    return PREAMBLE + ADDRESS + encode_block(pt15)


def viterbi(bits):
    """hard-decision Viterbi, zero start state; returns (path errors, decoded bits)"""
    INF = 1 << 30
    cost = [0, INF, INF, INF]                  # state = (s1 << 1) | s2
    paths = [[], [], [], []]
    for k in range(0, len(bits) - 1, 2):
        r0, r1 = bits[k], bits[k + 1]
        nc, npth = [INF] * 4, [None] * 4
        for st in range(4):
            if cost[st] >= INF:
                continue
            s1, s2 = st >> 1, st & 1
            for u in (0, 1):
                c = cost[st] + ((u ^ s1 ^ s2) != r0) + ((u ^ s2) != r1)
                ns = (u << 1) | s1
                if c < nc[ns]:
                    nc[ns], npth[ns] = c, paths[st] + [u]
        cost, paths = nc, npth
    best = min(range(4), key=lambda s: cost[s])
    return cost[best], paths[best]


def decode_block(coded30: bytes):
    """30 coded bytes -> (plaintext 15 bytes, path errors, outer check ok)"""
    unw = bytes(a ^ b for a, b in zip(coded30, pn9(len(coded30))))
    err, bits = viterbi(deinterleave(_bits(unw)))
    pt = _bytes(bits)
    return pt, err, outer_check(pt[:13]) == pt[13:15]


# ---------------------------------------------------------------- frames (field layout: HANDOFF.md section 2.4)
def tx_bind_frame(tx_id: bytes, channel_bytes: bytes, rx_field: bytes, byte1: int = 0) -> bytes:
    pt = bytearray(13)
    pt[0] = 0x20
    pt[2:5], pt[5:9], pt[9:12] = tx_id, channel_bytes, rx_field
    pt = with_inner_modbus(pt)
    return bytes(pt) + outer_check(bytes(pt))


def tx_operational_frame(op_id: bytes, throttle: int, b6: int, b7: int, steering: int, tail=b"\x00\x20\x60") -> bytes:
    pt = bytearray(13)
    pt[0] = 0x20
    pt[2:5] = op_id
    pt[5], pt[6], pt[7], pt[8] = throttle, b6, b7, steering
    pt[9:12] = tail
    pt = with_inner_modbus(pt)
    return bytes(pt) + outer_check(bytes(pt))


def receiver_frame(rx_id: bytes) -> bytes:
    pt = bytearray(13)
    pt[0], pt[1], pt[2] = 0x20, 0xCA, 0xDE
    pt[3:6] = rx_id
    pt[6] = receiver_additive(bytes(pt))
    return bytes(pt) + outer_check(bytes(pt))


def operational_id(tx_id: bytes, rx_id: bytes) -> bytes:
    """DERIVED relation (two pairings): bytewise sum mod 256"""
    return bytes((a + b) & 0xFF for a, b in zip(tx_id, rx_id))
