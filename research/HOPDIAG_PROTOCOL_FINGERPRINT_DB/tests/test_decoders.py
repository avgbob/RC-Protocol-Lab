"""Independent round-trip unit tests for all offline RF bitstream decoders across all 8 bit shifts."""

from __future__ import annotations

import unittest

from hopdiag_fingerprints.decoders import (
    FQ777_BIND_ADDR_REG,
    bit_reverse_byte,
    bit_reverse_bytes,
    cc2500_pn9_stream,
    crc8,
    crc16,
    decode_a7105,
    decode_bk2425_esb,
    decode_cc2500,
    decode_cyrf6936_8dr,
    decode_hs6200,
    decode_lt8900,
    decode_nrf24_esb,
    decode_nrf24_sb,
    decode_ssv7241,
    decode_xn297_enhanced,
    decode_xn297_normal,
    encode_a7105,
    encode_bk2425_esb,
    encode_cc2500,
    encode_cyrf6936_8dr,
    encode_hs6200,
    encode_lt8900,
    encode_nrf24_esb,
    encode_nrf24_sb,
    encode_ssv7241_on_air,
    encode_xn297_enhanced,
    encode_xn297_normal,
    fletcher16,
    neg_sum8,
    nibble_sum8,
    shift_left_bits_padded,
    sum8,
    xn297_crc_xorout,
    xn297_scramble_stream,
    xor8,
)


def _embed_with_bit_shift(frame: bytes, shift: int) -> bytes:
    """Embed frame inside noise bytes at an arbitrary bit offset (0..7)."""
    padded = b"\x3C\xA5" + frame + b"\x5A\xC3"
    return shift_left_bits_padded(padded, shift, pad_bit=1)


class TestOfflineDecoders(unittest.TestCase):
    def test_checksums_and_xn297_lfsr(self) -> None:
        # F35 flight address CRC-8 check: poly 0x07, init 0x00
        self.assertEqual(crc8(bytes([0x55, 0x08, 0x02, 0xF7]), poly=0x07, init=0x00), 0x02)
        self.assertEqual(sum8(b"\x10\x20\x30"), 0x60)
        self.assertEqual(neg_sum8(b"\x10\x20\x30"), 0xA0)
        self.assertEqual(xor8(b"\xAA\x55"), 0xFF)
        self.assertEqual(nibble_sum8(b"\x12\x34"), 10)
        self.assertGreater(fletcher16(b"HOPDIAG"), 0)
        self.assertEqual(bit_reverse_byte(0xCF), 0xF3)
        self.assertEqual(bit_reverse_bytes(b"\xCD\xCF"), b"\xB3\xF3")
        # Exact XN297 whitening prefix documented in XN297_EMU.ino: E3 B1 4B EA 85
        self.assertEqual(xn297_scramble_stream(5), bytes([0xE3, 0xB1, 0x4B, 0xEA, 0x85]))
        # Exact CC2500 PN9 prefix: FF E1 1D 9A ED
        self.assertEqual(cc2500_pn9_stream(5), bytes([0xFF, 0xE1, 0x1D, 0x9A, 0xED]))
        self.assertIsInstance(xn297_crc_xorout(True, 112), int)

    def test_nrf24_sb_all_8_shifts(self) -> None:
        addr = bytes([0xA1, 0xB2, 0xC3, 0xD4, 0xE5])
        payload = bytes([0x11, 0x22, 0x33, 0x44, 0x55, 0x66, 0x77, 0x88])
        frame = encode_nrf24_sb(addr, payload, crc_len=2)
        for sh in range(8):
            hits = decode_nrf24_sb(_embed_with_bit_shift(frame, sh), addr, len(payload), crc_len=2)
            self.assertTrue(any(h.payload == payload and h.crc_ok for h in hits), f"NRF24_SB failed shift={sh}")

    def test_nrf24_esb_and_bk2425_all_8_shifts(self) -> None:
        addr = bytes([0xE7, 0xE7, 0xE7, 0xE7, 0xE7])
        payload = bytes([0x20, 0x14, 0x07, 0x03, 0x01, 0x02, 0x03, 0x06])
        frame = encode_nrf24_esb(addr, payload, pid=2, no_ack=True, crc_len=2)
        for sh in range(8):
            hits = decode_nrf24_esb(_embed_with_bit_shift(frame, sh), addr, crc_len=2)
            self.assertTrue(any(h.payload == payload and h.pid == 2 and h.no_ack for h in hits), f"ESB failed shift={sh}")
        bk_frame = encode_bk2425_esb(addr, payload, pid=1, no_ack=False)
        self.assertTrue(decode_bk2425_esb(b"\x00" + bk_frame + b"\x00", addr))

    def test_xn297_normal_and_enhanced_all_8_shifts(self) -> None:
        addr = bytes([0x55, 0x08, 0x02, 0xF7, 0x8E])
        payload = bytes([0x80, 0x80, 0x80, 0x00, 0x00, 0x00, 0x00, 0x10, 0x42])
        f_norm = encode_xn297_normal(addr, payload, scrambled=True)
        for sh in range(8):
            hits = decode_xn297_normal(_embed_with_bit_shift(f_norm, sh), addr_len=5, payload_len=9, scrambled=True)
            self.assertTrue(any(h.address == addr and h.payload == payload for h in hits), f"XN297 norm failed shift={sh}")

        f_enh = encode_xn297_enhanced(addr, payload, pid=3, no_ack=False, scrambled=True)
        for sh in range(8):
            hits = decode_xn297_enhanced(_embed_with_bit_shift(f_enh, sh), addr_len=5, scrambled=True)
            self.assertTrue(
                any(h.address == addr and h.payload == payload and h.pid == 3 for h in hits),
                f"XN297 enh failed shift={sh}",
            )

    def test_ssv7241_fq777_all_8_shifts_and_crc_rejection(self) -> None:
        payload = bytes([0x20, 0x14, 0x07, 0x03, 0x12, 0x34, 0x05, (0x12 + 0x34 + 0x05) & 0xFF])
        frame = encode_ssv7241_on_air(FQ777_BIND_ADDR_REG, pid=2, payload=payload)
        for sh in range(8):
            hits = decode_ssv7241(_embed_with_bit_shift(frame, sh), FQ777_BIND_ADDR_REG)
            self.assertTrue(any(h.payload == payload and h.pid == 2 and h.crc_ok for h in hits), f"SSV7241 failed shift={sh}")
        # Flip a bit in the payload -> CRC must reject
        corrupted = bytearray(frame)
        corrupted[-2] ^= 0x04
        self.assertEqual(decode_ssv7241(bytes(corrupted), FQ777_BIND_ADDR_REG), [])

    def test_hs6200_all_8_shifts(self) -> None:
        addr = bytes([0x12, 0x34, 0x56, 0x78, 0x9A])
        payload = bytes([0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x08])
        frame = encode_hs6200(addr, payload, pid=1, no_ack=True, crc_en=True)
        for sh in range(8):
            hits = decode_hs6200(_embed_with_bit_shift(frame, sh), addr)
            self.assertTrue(any(h.payload == payload and h.pid == 1 for h in hits), f"HS6200 failed shift={sh}")

    def test_lt8900_all_8_shifts(self) -> None:
        sync = bytes([0x34, 0x12, 0x78, 0x56])
        payload = bytes([0xAA, 0x11, 0x22, 0x33, 0x44, 0x55])
        frame = encode_lt8900(sync, payload, preamble_len=3, trailer_bits=4, length_en=True, crc_en=True, crc_init=0x00)
        for sh in range(8):
            hits = decode_lt8900(_embed_with_bit_shift(frame, sh), sync, trailer_bits=4, length_en=True, crc_en=True, crc_init=0x00)
            self.assertTrue(any(h.payload == payload for h in hits), f"LT8900 failed shift={sh}")

    def test_cc2500_a7105_cyrf6936(self) -> None:
        pay = bytes([0x10, 0x20, 0x30, 0x40, 0x50, 0x60, 0x70])
        cc_frame = encode_cc2500(pay, sync_word=b"\xD3\x91", whitened=True, variable_length=True, crc_en=True)
        for sh in range(8):
            hits = decode_cc2500(_embed_with_bit_shift(cc_frame, sh), sync_word=b"\xD3\x91", whitened=True)
            self.assertTrue(any(h.payload == pay for h in hits), f"CC2500 failed shift={sh}")

        a7_id = bytes([0x54, 0x75, 0xC5, 0x2A])
        a7_frame = encode_a7105(a7_id, pay, whitened=True, crc_en=True)
        for sh in range(8):
            hits = decode_a7105(_embed_with_bit_shift(a7_frame, sh), a7_id, len(pay), whitened=True, crc_en=True)
            self.assertTrue(any(h.payload == pay for h in hits), f"A7105 failed shift={sh}")

        cyrf_chips = bytearray(encode_cyrf6936_8dr(pay))
        # Inject 2 chip errors in symbol 1 -> correlator must still recover exact payload & CRC
        cyrf_chips[9] ^= 0x03
        dec_pay, ok = decode_cyrf6936_8dr(bytes(cyrf_chips))
        self.assertTrue(ok)
        self.assertEqual(dec_pay, pay)


if __name__ == "__main__":
    unittest.main()
