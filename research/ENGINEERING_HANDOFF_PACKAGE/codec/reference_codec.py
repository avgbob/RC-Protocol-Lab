"""Zero-dependency host-side reference encoder/decoder for offline packet verification.

Implements the verified link-layer coding pipeline observed across Units 1-3:
  15-byte plaintext (13-byte body + 2-byte outer CRC-16/CCITT)
    -> Rate-1/2 K=3 (7,5) convolutional FEC (zero-initialized, 0 terminator bytes)
    -> 4x4 bit-matrix interleaver over 15 x 16-bit blocks (240 bits = 30 bytes)
    -> Bit-reversed TI CC2500 PN9 whitening XOR (x^9 + x^5 + 1, init 0x1FF)
    -> 30-byte E6E7E7E7E7-aligned coded air frame.

STRICT SCOPE: Offline host-side analysis and test verification only. No firmware.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple

SYNC_5B: bytes = bytes.fromhex("E6E7E7E7E7")

# Precomputed 30-byte bit-reversed CC2500 PN9 whitening table (x^9 + x^5 + 1, init 0x1FF).
PN9_BIT_REVERSED_30B: bytes = bytes.fromhex(
    "FF87B859B7A1CC24575E4B9C0EE9EA502ABEB41BB6B05DF1E69AE345FD2C"
)


@dataclass(frozen=True)
class DecodedFrame:
    """Result of decoding a 30-byte E6E7E7E7E7-aligned coded frame."""

    plaintext: bytes
    viterbi_errors: int
    outer_crc_ok: bool
    outer_crc_received: int
    outer_crc_computed: int
    inner_modbus_ok: bool
    inner_modbus_received: int
    inner_modbus_computed: int
    rx_byte6_checksum_ok: bool
    frame_family: str


def bit_reverse_byte(value: int) -> int:
    b = value & 0xFF
    out = 0
    for _ in range(8):
        out = (out << 1) | (b & 1)
        b >>= 1
    return out


def bit_reverse_bytes(data: bytes) -> bytes:
    return bytes(bit_reverse_byte(b) for b in data)


def cc2500_pn9_stream(num_bytes: int) -> bytes:
    """Generate raw TI CC2500 PN9 sequence: x^9 + x^5 + 1, init 0x1FF, LSB-first per byte."""
    lfsr = 0x1FF
    out = bytearray()
    for _ in range(num_bytes):
        out.append(lfsr & 0xFF)
        for _bit in range(8):
            fb = ((lfsr >> 0) ^ (lfsr >> 5)) & 1
            lfsr = ((lfsr >> 1) | (fb << 8)) & 0x1FF
    return bytes(out)


def pn9_whitening_table(num_bytes: int = 30, *, bit_reversed: bool = True) -> bytes:
    raw = cc2500_pn9_stream(num_bytes)
    return bit_reverse_bytes(raw) if bit_reversed else raw


def bytes_to_bits(data: bytes) -> str:
    return "".join(f"{b:08b}" for b in data)


def bits_to_bytes(bits: str) -> bytes:
    if len(bits) % 8 != 0:
        raise ValueError(f"Bit string length must be a multiple of 8, got {len(bits)}")
    return bytes(int(bits[i : i + 8], 2) for i in range(0, len(bits), 8))


def crc16_ccitt(data: bytes, init: int = 0xFFFF) -> int:
    """CRC-16/CCITT-FALSE: poly=0x1021, init=0xFFFF, refin=False, refout=False, xorout=0x0000."""
    crc = init & 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return crc


def crc16_modbus(data: bytes, init: int = 0xFFFF) -> int:
    """CRC-16/MODBUS: poly=0x8005 (reflected 0xA001), init=0xFFFF, refin=True, refout=True, xorout=0x0000."""
    crc = init & 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            if crc & 0x0001:
                crc = ((crc >> 1) ^ 0xA001) & 0xFFFF
            else:
                crc >>= 1
    return crc


def conv_encode_k3(data: bytes, g0: int = 0b111, g1: int = 0b101) -> str:
    """Rate-1/2 K=3 convolutional encoder with generator polynomials (7, 5) octal, zero init, no terminator."""
    bits = bytes_to_bits(data)
    state = 0
    out = []
    for ch in bits:
        in_bit = 1 if ch == "1" else 0
        reg = (in_bit << 2) | state
        o0 = (reg & g0).bit_count() & 1
        o1 = (reg & g1).bit_count() & 1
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
    """Hard-decision Viterbi decoder for rate-1/2 K=3 (7, 5) convolutional code."""
    n_pairs = len(coded_bits) // 2
    dp = {0: (0, [])} if zero_init else {s: (0, []) for s in range(4)}
    for i in range(n_pairs):
        rx0 = 1 if coded_bits[2 * i] == "1" else 0
        rx1 = 1 if coded_bits[2 * i + 1] == "1" else 0
        ndp = {}
        for st, (cost, path) in dp.items():
            for in_bit in (0, 1):
                reg = (in_bit << 2) | st
                o0 = (reg & g0).bit_count() & 1
                o1 = (reg & g1).bit_count() & 1
                nc = cost + (o0 ^ rx0) + (o1 ^ rx1)
                nst = (in_bit << 1) | (st >> 1)
                if nst not in ndp or nc < ndp[nst][0]:
                    ndp[nst] = (nc, path + [in_bit])
        dp = ndp
    best_cost, best_path = min(dp.values(), key=lambda item: item[0])
    bit_str = "".join("1" if b else "0" for b in best_path)
    n_bytes = len(bit_str) // 8
    return best_cost, bits_to_bytes(bit_str[: n_bytes * 8])


def interleave_4x4(bits: str) -> str:
    """4x4 bit-matrix transpose interleaver over 16-bit blocks (write rows, read columns)."""
    if len(bits) % 16 != 0:
        raise ValueError(f"Interleaver input length must be a multiple of 16 bits, got {len(bits)}")
    out = []
    for blk in range(len(bits) // 16):
        chunk = bits[blk * 16 : (blk + 1) * 16]
        for c in range(4):
            for r in range(4):
                out.append(chunk[r * 4 + c])
    return "".join(out)


def deinterleave_4x4(bits: str) -> str:
    """Inverse of 4x4 bit-matrix transpose interleaver (involutive)."""
    if len(bits) % 16 != 0:
        raise ValueError(f"Deinterleaver input length must be a multiple of 16 bits, got {len(bits)}")
    out = []
    for blk in range(len(bits) // 16):
        chunk = bits[blk * 16 : (blk + 1) * 16]
        for r in range(4):
            for c in range(4):
                out.append(chunk[c * 4 + r])
    return "".join(out)


def verify_outer_ccitt_crc(plaintext_15b: bytes, sync_prefix: bytes = SYNC_5B) -> Tuple[bool, int, int]:
    if len(plaintext_15b) != 15:
        raise ValueError(f"Expected 15-byte plaintext, got {len(plaintext_15b)}")
    rx_crc = (plaintext_15b[13] << 8) | plaintext_15b[14]
    calc_crc = crc16_ccitt(sync_prefix + plaintext_15b[:13])
    return rx_crc == calc_crc, rx_crc, calc_crc


def verify_inner_modbus_crc(plaintext_15b: bytes) -> Tuple[bool, int, int]:
    if len(plaintext_15b) != 15:
        raise ValueError(f"Expected 15-byte plaintext, got {len(plaintext_15b)}")
    rx_crc = (plaintext_15b[1] << 8) | plaintext_15b[12]
    calc_crc = crc16_modbus(plaintext_15b[5:12])
    return rx_crc == calc_crc, rx_crc, calc_crc


def compute_rx_byte6_checksum(plaintext_or_prefix: bytes) -> int:
    if len(plaintext_or_prefix) < 6:
        raise ValueError("Need at least 6 bytes (pt[0..5]) to compute RX byte-6 checksum")
    return sum(plaintext_or_prefix[1:6]) & 0xFF


def verify_rx_byte6_checksum(plaintext_15b: bytes) -> bool:
    if len(plaintext_15b) != 15:
        raise ValueError(f"Expected 15-byte plaintext, got {len(plaintext_15b)}")
    return plaintext_15b[6] == compute_rx_byte6_checksum(plaintext_15b)


def derive_op_id_bytewise_mod256(tx_id_3b: bytes, rx_id_3b: bytes) -> bytes:
    if len(tx_id_3b) != 3 or len(rx_id_3b) != 3:
        raise ValueError("TX_ID and RX_ID must each be exactly 3 bytes")
    return bytes((a + b) & 0xFF for a, b in zip(tx_id_3b, rx_id_3b))


def encode_frame_15b(plaintext_15b: bytes) -> bytes:
    if len(plaintext_15b) != 15:
        raise ValueError(f"Expected 15-byte plaintext, got {len(plaintext_15b)}")
    coded_bits = conv_encode_k3(plaintext_15b)
    interleaved_bytes = bits_to_bytes(interleave_4x4(coded_bits))
    pn9 = pn9_whitening_table(len(interleaved_bytes), bit_reversed=True)
    return bytes(a ^ b for a, b in zip(interleaved_bytes, pn9))


def encode_payload_13b(payload_13b: bytes, sync_prefix: bytes = SYNC_5B) -> Tuple[bytes, bytes]:
    if len(payload_13b) != 13:
        raise ValueError(f"Expected 13-byte payload, got {len(payload_13b)}")
    c = crc16_ccitt(sync_prefix + payload_13b)
    pt15 = payload_13b + bytes([(c >> 8) & 0xFF, c & 0xFF])
    return pt15, encode_frame_15b(pt15)


def classify_frame_family(plaintext_15b: bytes, inner_modbus_ok: bool) -> str:
    if plaintext_15b[:3] == b"\x20\xCA\xDE" and not inner_modbus_ok and plaintext_15b[7:13] == b"\x00" * 6:
        return "BIND_ACK_RX"
    if inner_modbus_ok and plaintext_15b[0] == 0x20:
        if plaintext_15b[9:12] == b"\xED\xED\xED":
            return "BIND_TX_UNPAIRED"
        ch = list(plaintext_15b[5:9])
        if all(40 <= c <= 85 for c in ch) and ch == sorted(ch) and (ch[1] - ch[0] == 3):
            return "BIND_TX_PAIRED"
        return "OPERATIONAL_TX"
    return "UNKNOWN"


def decode_coded_30b(coded_30b: bytes, sync_prefix: bytes = SYNC_5B) -> DecodedFrame:
    if len(coded_30b) < 30:
        raise ValueError(f"Expected at least 30 coded bytes, got {len(coded_30b)}")
    frame = coded_30b[:30]
    pn9 = pn9_whitening_table(30, bit_reversed=True)
    unw = bytes(a ^ b for a, b in zip(frame, pn9))
    deint_bits = deinterleave_4x4(bytes_to_bits(unw))
    v_err, pt = viterbi_decode_k3(deint_bits, zero_init=True)
    outer_ok, outer_rx, outer_calc = verify_outer_ccitt_crc(pt, sync_prefix=sync_prefix)
    inner_ok, inner_rx, inner_calc = verify_inner_modbus_crc(pt)
    b6_ok = verify_rx_byte6_checksum(pt)
    family = classify_frame_family(pt, inner_ok)
    return DecodedFrame(
        plaintext=pt,
        viterbi_errors=v_err,
        outer_crc_ok=outer_ok,
        outer_crc_received=outer_rx,
        outer_crc_computed=outer_calc,
        inner_modbus_ok=inner_ok,
        inner_modbus_received=inner_rx,
        inner_modbus_computed=inner_calc,
        rx_byte6_checksum_ok=b6_ok,
        frame_family=family,
    )


def align_cfcfcfcf_to_e7(cf_bytes: bytes) -> bytes:
    if len(cf_bytes) < 30:
        raise ValueError(f"Need at least 30 cf-aligned bytes to recover 30 E7-aligned bytes, got {len(cf_bytes)}")
    bits = "1" + bytes_to_bits(cf_bytes[:30])
    return bits_to_bytes(bits[:240])


def align_e7_to_cfcfcfcf_29b(e7_coded_30b: bytes) -> bytes:
    if len(e7_coded_30b) != 30:
        raise ValueError(f"Expected 30-byte E7-aligned frame, got {len(e7_coded_30b)}")
    bits = bytes_to_bits(e7_coded_30b)
    return bits_to_bytes(bits[1 : 1 + 29 * 8])
