"""Unit tests for all 21 mathematical discovery modules."""

from __future__ import annotations

import unittest

from hopdiag_discovery.checksum import (
    crc8_compute,
    crc16_compute,
    recover_crc8,
    recover_crc16,
    recover_modular_checksum,
)
from hopdiag_discovery.clustering import cluster_packets
from hopdiag_discovery.fields import (
    analyze_byte_fields,
    detect_conditional_fields,
    detect_packed_controls,
    detect_trim_encoding,
    extract_bitfields,
    infer_signed_and_scaling,
)
from hopdiag_discovery.frequency import (
    channels_to_rank_permutation,
    discover_frequency_table_formulas,
    discover_traversal_selectors,
    generate_row_rule_hypotheses,
)
from hopdiag_discovery.fsm import infer_binding_fsm, interpret_telemetry
from hopdiag_discovery.identity import IdentityObservation, extract_identity_and_address_rule
from hopdiag_discovery.models import PacketRecord
from hopdiag_discovery.reconcile_freq import CANONICAL_SGF22_TABLE, run_reconciliation
from hopdiag_discovery.recovery import (
    BlackoutTrial,
    RetainOneTrial,
    infer_receiver_timing_bounds,
    score_recovery_cycles,
)
from hopdiag_discovery.rf_fingerprint import fingerprint_rf
from hopdiag_discovery.sequence import analyze_pid_relationships, recover_sequence_counters
from hopdiag_discovery.timing import analyze_packet_timing, detect_change_point


class TestDiscoveryModules(unittest.TestCase):
    def test_rf_fingerprint_and_clustering(self) -> None:
        pkts = [
            PacketRecord(i * 15910, 28, bytes.fromhex("5555555555"), bytes.fromhex("A000000000080092"), "TX", i & 3, True, True, 1000, phase_tag="bind")
            for i in range(6)
        ] + [
            PacketRecord(200000 + i * 3970, [24, 39, 55, 71][(i // 2) % 4], bytes.fromhex("5508009214"), bytes([i, 0, 128, 128, 128, 16, 0, 16, 66]), "TX", i & 3, True, True, 1000, phase_tag="flight")
            for i in range(16)
        ] + [
            PacketRecord(200200 + i * 15880, 24, bytes.fromhex("5508009214"), bytes([0xE0]), "RX", None, True, True, 1000, phase_tag="flight")
            for i in range(4)
        ]
        fp = fingerprint_rf(pkts)
        self.assertEqual(fp.bitrate_kbps, 1000)
        self.assertEqual(fp.bind_channels, (28,))
        self.assertEqual(fp.flight_channels, (24, 39, 55, 71))
        self.assertEqual(fp.framing_guess, "XN297_OR_NRF24_ENHANCED_WITH_PID")

        clusters = cluster_packets(pkts)
        roles = {c.inferred_role for c in clusters}
        self.assertIn("BIND", roles)
        self.assertIn("FLIGHT_CONTROL", roles)
        self.assertIn("TELEMETRY_RX", roles)

    def test_fields_signed_packed_trim_conditional(self) -> None:
        # Signed two's complement & inversion
        refs = [-1.0, -0.5, 0.0, 0.5, 1.0]
        raw_tc = [(-100) & 0xFF, (-50) & 0xFF, 0, 50, 100]
        si = infer_signed_and_scaling(raw_tc, refs, bit_width=8)
        self.assertEqual(si.encoding, "twos_complement")
        self.assertFalse(si.inverted)
        self.assertGreater(si.linearity_r2, 0.999)

        # Packed 10-bit little-endian control
        packed = [((int((r + 1.0) * 500) & 0x3FF) << 4).to_bytes(4, "little") for r in refs]
        cands = detect_packed_controls(packed, refs, widths=(10,))
        self.assertTrue(any(c.bit_width == 10 and c.bit_offset == 4 for c in cands))

        # Trim encoding
        base = [bytes([0, 128, 128, 0x10])]
        steps = [(-2, bytes([0, 128, 128, 0x0E])), (-1, bytes([0, 128, 128, 0x0F])), (0, bytes([0, 128, 128, 0x10])), (1, bytes([0, 128, 128, 0x11])), (2, bytes([0, 128, 128, 0x12]))]
        trims = detect_trim_encoding(base, steps)
        self.assertTrue(any(t["byte_index"] == 3 and abs(t["step_per_click"] - 1.0) < 1e-3 for t in trims))

        # Conditional field: byte 2 varies only when byte 1 == 0x02
        cond_payloads = [bytes([0, 0x01, 0x00]) for _ in range(5)] + [bytes([0, 0x02, v]) for v in (10, 40, 80, 120, 160)]
        rules = detect_conditional_fields(cond_payloads)
        self.assertTrue(any(r.target_byte == 2 and r.condition_byte == 1 and r.condition_value == 2 for r in rules))

        # Byte summary + bitfields
        s = analyze_byte_fields(cond_payloads)
        self.assertTrue(s[0].is_constant)
        bf = extract_bitfields(cond_payloads)
        self.assertIn(1, bf)

    def test_identity_and_checksums(self) -> None:
        obs = [
            IdentityObservation("TX1", bytes.fromhex("5555555555"), bytes.fromhex("A000000000080092"), bytes.fromhex("5508009214")),
            IdentityObservation("TX2", bytes.fromhex("5555555555"), bytes.fromhex("A0000000000800B1"), bytes.fromhex("550800B1FD")),
        ]
        m = extract_identity_and_address_rule(obs)
        self.assertIsNotNone(m)
        assert m is not None
        self.assertEqual(m.identity_length, 3)
        self.assertEqual(m.bind_payload_slice, (5, 8))
        self.assertIsNotNone(m.suffix_crc8)
        self.assertEqual(m.suffix_crc8["poly"], 0x07)

        # CRC-16 recovery
        msgs = [b"\x01\x02\x03\x04", b"\x10\x20\x30\x40", b"\xAA\x55\x00\xFF"]
        t16 = [crc16_compute(x, 0x1021, 0xFFFF).to_bytes(2, "big") for x in msgs]
        c16 = recover_crc16(msgs, t16)
        self.assertTrue(any(c.poly == 0x1021 and c.init == 0xFFFF for c in c16))

        # Modular sum8 checksum recovery
        pl = []
        for i in range(6):
            body = bytes([i, (i * 17) & 0xFF, (i * 31 + 5) & 0xFF])
            pl.append(body + bytes([(sum(body) + 0x5A) & 0xFF]))
        mc = recover_modular_checksum(pl)
        self.assertTrue(any(c.kind == "sum8" and c.target_index == 3 and c.offset == 0x5A for c in mc))

    def test_sequence_pid_and_timing(self) -> None:
        # F35 split-bit sequence counter
        payloads = [bytes([((c >> 1) & 0x3C) | (c & 1), 0, 128]) for c in range(40)]
        seqs = recover_sequence_counters(payloads)
        self.assertTrue(any(s.byte_index == 0 and s.kind == "split_bit_slot_counter" for s in seqs))

        pkts = [
            PacketRecord(i * 3970, [24, 39, 55, 71][(i // 2) % 4], b"\x55\x08\x00\x92\x14", payloads[i], "TX", i & 3)
            for i in range(40)
        ]
        pid = analyze_pid_relationships(pkts)
        self.assertIsNotNone(pid)
        assert pid is not None
        self.assertEqual(pid.inferred_rule, "STRICT_INCREMENT_MOD4_EVERY_TX")

        tp = analyze_packet_timing(pkts)
        self.assertIsNotNone(tp)
        assert tp is not None
        self.assertEqual(tp.packet_period_us, 3970.0)
        self.assertEqual(tp.packets_per_channel_dwell, 2)
        self.assertEqual(tp.tour_period_us, 31760.0)

        cp = detect_change_point([10.0] * 10 + [50.0] * 10)
        self.assertTrue(cp.detected)
        self.assertEqual(cp.index, 9)

    def test_frequency_table_and_reconciliation(self) -> None:
        cands = discover_frequency_table_formulas(CANONICAL_SGF22_TABLE)
        self.assertEqual(cands[0].kind, "piecewise_step_offset")
        self.assertEqual(cands[0].exact_cells, 20)
        self.assertIn("b0 = 12 + 3*r", cands[0].expression)

        rec = run_reconciliation()
        self.assertFalse(rec["transform_check"]["is_coordinate_transformation"])
        self.assertEqual(rec["transform_check"]["exact_cell_matches"], 0)

        hyps = generate_row_rule_hypotheses(3, 5)
        self.assertEqual(len(hyps), 11)
        self.assertEqual(channels_to_rank_permutation([24, 39, 55, 71]), (1, 2, 3, 4))
        self.assertEqual(channels_to_rank_permutation([12, 57, 42, 27]), (1, 4, 3, 2))

    def test_fsm_telemetry_and_recovery(self) -> None:
        pkts = [
            PacketRecord(0, 28, b"\x55" * 5, b"\xA0\x00", "TX", phase_tag="bind_a0"),
            PacketRecord(200, 28, b"\x55" * 5, b"", "RX", phase_tag="bind_a0"),
            PacketRecord(15910, 28, b"\x55" * 5, b"\xA1\x00", "TX", phase_tag="bind_a1"),
            PacketRecord(30000, 24, b"\x55\x08\x00\x92\x14", b"\x00\x00", "TX", phase_tag="flight"),
            PacketRecord(30200, 24, b"\x55\x08\x00\x92\x14", b"\xE0", "RX", phase_tag="flight"),
            PacketRecord(34000, 24, b"\x55\x08\x00\x92\x14", b"\xD1", "RX", phase_tag="flight"),
            PacketRecord(38000, 24, b"\x55\x08\x00\x92\x14", b"\xC0", "RX", phase_tag="flight"),
        ]
        fsm = infer_binding_fsm(pkts)
        self.assertEqual(fsm.states, ("BIND_A0", "BIND_A1", "FLIGHT"))
        telem = interpret_telemetry(pkts)
        self.assertEqual(telem.rx_packet_count, 4)
        self.assertIn((0, 0), telem.low_battery_bit_candidates)

        ch = [24, 39, 55, 71]
        trials = [RetainOneTrial(ch[i], ch[(i + s) % 4], float(s * 5.0), tuple(ch)) for i in range(4) for s in (1, 2, 3)]
        scores = score_recovery_cycles(ch, trials)
        self.assertEqual(scores[0].cycle, (24, 39, 55, 71))
        self.assertEqual(scores[0].kendall_tau_like, 1.0)

        tb = infer_receiver_timing_bounds([
            BlackoutTrial(30.0, "frozen", 0.0, 58.0),
            BlackoutTrial(45.0, "frozen", 1.0, 74.0),
            BlackoutTrial(85.0, "frozen", 2.0, 114.0),
        ])
        self.assertIsNotNone(tb)
        assert tb is not None
        self.assertEqual(tb.t_loss_min_ms, 30.0)
        self.assertEqual(tb.t_loss_max_ms, 45.0)


if __name__ == "__main__":
    unittest.main()
