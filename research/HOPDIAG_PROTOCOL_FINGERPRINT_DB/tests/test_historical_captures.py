"""Validation of decoder library against real historical captures in RC-Protocol-Lab (not only synthetic round-trips)."""

import re
import unittest
from pathlib import Path

from hopdiag_fingerprints.decoders import (
    crc16_reflected,
    decode_bk2425_esb,
    decode_cc2500,
    decode_cc2500_fec_interleaved,
    decode_hs6200,
    decode_nrf24_esb,
    decode_nrf24_sb,
    decode_ssv7241,
    decode_xn297_enhanced,
    decode_xn297_normal,
    encode_xn297_normal,
    shift_left_bits,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
PRIMARY_CAPTURES = REPO_ROOT / "research" / "UPSTREAM_MOD4_CENSUS" / "NEWLY_RECOVERED_PRIMARY_CAPTURES"


class TestHistoricalRealWorldCaptures(unittest.TestCase):
    def test_historical_xn297dump_captures_from_rc_protocol_lab(self) -> None:
        """Parse real historical XN297Dump captures from RC-Protocol-Lab and verify XN297 normal encode/decode + CRC."""
        capture_files = [
            PRIMARY_CAPTURES / "out_of_family_stock" / "1103_19653584_su35_planeoff.txt",
            PRIMARY_CAPTURES / "out_of_family_stock" / "1120_3115263599_Pencilvestr.txt",
            PRIMARY_CAPTURES / "out_of_family_stock" / "801_10367910_J20.log",
            PRIMARY_CAPTURES / "in_family_stock" / "542_hexwell_GiornoMessed_AUTO_dump.txt",
        ]
        pkt_re = re.compile(r"C=(\d+)\s+S=([YN])\s+A=\s*([0-9A-Fa-f ]+?)\s+P\((\d+)\)=\s*([0-9A-Fa-f ]+)")
        verified = 0
        for path in capture_files:
            self.assertTrue(path.exists(), f"Missing historical capture: {path}")
            txt = path.read_text(encoding="utf-8", errors="replace")
            matches = pkt_re.findall(txt)
            self.assertGreater(len(matches), 0, f"No XN297Dump packet lines parsed in {path.name}")
            for _, scramble_flag, addr_s, plen_s, pay_s in matches[:3]:
                addr = bytes.fromhex(addr_s.replace(" ", ""))
                payload = bytes.fromhex(pay_s.replace(" ", ""))
                self.assertEqual(len(payload), int(plen_s))
                scrambled = scramble_flag == "Y"
                on_air = encode_xn297_normal(addr, payload, scrambled=scrambled)
                decs = decode_xn297_normal(on_air, addr_len=len(addr), payload_len=len(payload), scrambled=scrambled)
                self.assertTrue(
                    any(d.crc_ok and d.address == addr and d.payload == payload for d in decs),
                    f"XN297 normal decode failed on historical capture {path.name}",
                )
                verified += 1
        self.assertGreaterEqual(verified, 4)

    def test_real_auto_scan_01_raw_cc2652p_frames_dual_crc_and_decoder_rejection(self) -> None:
        """Validate real captured AUTO_SCAN_01 raw CC2652P hex frames (startup ch50 + operational ch52).

        Confirms:
        - 0/5 false-positive CRC passes across SSV7241, BK2425, NRF24 ESB/SB, XN297, HS6200, and un-FEC CC2500.
        - 5/5 exact 0-error Viterbi + outer CRC-16/CCITT + inner CRC-16/MODBUS passes via CC2500 FEC decoder.
        """
        sync5 = bytes.fromhex("E6E7E7E7E7")
        real_frames = [
            (
                "startup_ch50_bind_beacon",
                "338FD5E091E37C366DAF2B1293FB022D951BFB3BFE6C28EE09FF9774D032",
                "205E22E45634374D51EDEDED4B1169",
                52,
                81,
            ),
            (
                "op_ch52_baseline",
                "338FFEB9C607A18565E5962984D24DA1CC7D6837A1E0F6FB613D154B246F",
                "203685C53D0080808000206035FD8C",
                0,
                128,
            ),
            (
                "op_ch52_ail_center",
                "338EE621C607A18565E5960A85C24DA1CC7D6837A1E0F6FB21F1FBEA166C",
                "20F685C53D0180808000206025DF8F",
                1,
                128,
            ),
            (
                "op_ch52_t100_left_heldout_164213",
                "338FFA37D717A18565E444F885C24DA031597927A1E0F6FB637A65C26844",
                "202D85C53DFD80800F00206033E8ED",
                253,
                15,
            ),
            (
                "op_ch52_t100_right_heldout_164213",
                "338F3B63D717A18565E444F885C24DA1E3AB7927A1E0F6FBEF364E9A800F",
                "207D85C53DFD8080F30020600380D3",
                253,
                243,
            ),
        ]

        def _valid(res) -> bool:
            if res is None:
                return False
            if isinstance(res, list):
                return any(getattr(x, "crc_ok", False) for x in res)
            return bool(getattr(res, "crc_ok", False))

        for label, cf_hex, expected_pt, exp_b5, exp_b8 in real_frames:
            raw_cf = bytes.fromhex(cf_hex)
            raw_e7 = shift_left_bits(bytes([0x01]) + raw_cf, 7)
            full_e7 = sync5 + raw_e7

            self.assertFalse(_valid(decode_ssv7241(full_e7)), f"SSV7241 false hit on {label}")
            self.assertFalse(_valid(decode_bk2425_esb(raw_e7, sync5)), f"BK2425 false hit on {label}")
            self.assertFalse(_valid(decode_nrf24_esb(raw_e7, sync5)), f"NRF24 ESB false hit on {label}")
            self.assertFalse(_valid(decode_xn297_enhanced(full_e7)), f"XN297 enh false hit on {label}")
            self.assertFalse(_valid(decode_hs6200(raw_e7, sync5)), f"HS6200 false hit on {label}")
            self.assertFalse(_valid(decode_cc2500(raw_e7, whitened=True)), f"CC2500 un-FEC false hit on {label}")
            for plen in (8, 12, 15):
                self.assertFalse(_valid(decode_nrf24_sb(raw_e7, sync5, payload_len=plen)))
                self.assertFalse(_valid(decode_xn297_normal(full_e7, payload_len=plen)))

            fr = decode_cc2500_fec_interleaved(raw_e7, pn9_bit_reversed=True, sync_prefix=sync5)
            self.assertIsNotNone(fr)
            assert fr is not None
            self.assertTrue(fr.crc_ok, f"Outer CRC-16/CCITT failed on {label}")
            self.assertEqual(fr.viterbi_errors, 0, f"Non-zero Viterbi errors on {label}")
            self.assertEqual(fr.plaintext.hex().upper(), expected_pt)
            self.assertEqual(fr.plaintext[5], exp_b5)
            self.assertEqual(fr.plaintext[8], exp_b8)
            inner_calc = crc16_reflected(fr.plaintext[5:12], poly=0xA001, init=0xFFFF)
            inner_rx = (fr.plaintext[1] << 8) | fr.plaintext[12]
            self.assertEqual(inner_rx, inner_calc, f"Inner CRC-16/MODBUS failed on {label}")


if __name__ == "__main__":
    unittest.main()
