#!/usr/bin/env python3
"""Reference tests for MATHEMATICAL_CONTINUATION_IDENTITY_AND_SUFFICIENCY.md (stdlib unittest, deterministic).
All inputs are constructed here; every result is emulator/simulated (no hardware, no RF, no recorded capture)."""
import math
import os
import random
import sys
import unittest
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import identity_model as IM  # noqa: E402
import sufficiency_eig as SE  # noqa: E402


def frames_of(e, chans, n, data="5500808080003c00"):
    return [{"e": e, "ch": chans[k % len(chans)], "data": data} for k in range(n)]


class T1_IdentityDerivedChannels(unittest.TestCase):
    def test_01_affine_pair_matches_published_predicate(self):
        """the general formula reproduces 0c3a311 s2.6 for {c, c+3}: |Phi_S| = 1 of 64, LR = C(84,2)/(64*1)"""
        g = IM.affine_pair()
        ev = IM.generator_evidence(g, {20, 23}, n_scan=84)
        self.assertEqual(ev["phi_consistent"], 1)
        self.assertEqual(ev["phi_total"], 64)
        self.assertAlmostEqual(ev["lr"], math.comb(84, 2) / 64, places=9)          # 54.47 -> 1.736 bans
        self.assertAlmostEqual(ev["bans"], math.log10(3486 / 64), places=9)

    def test_02_inconsistent_set_contradicts_family_not_null(self):
        g = IM.affine_pair()
        ev = IM.generator_evidence(g, {20, 24}, n_scan=84)
        self.assertTrue(ev["contradicted"])
        self.assertEqual(ev["lr"], 0.0)

    def test_03_modular_progression_phi_shrinks_with_channels(self):
        g = IM.modular_progression(n_hops=8, modulus=40, base=2)
        true = g.table((7, 3))
        S = sorted(true)
        h = [IM.generator_evidence(g, S[:k], n_scan=42)["h_phi_bits"] for k in (1, 2, 3, 4)]
        self.assertTrue(all(a >= b for a, b in zip(h, h[1:])))
        self.assertLess(h[-1], h[0])
        self.assertGreaterEqual(IM.generator_evidence(g, S[:4], 42)["phi_consistent"], 1)

    def test_04_prediction_set_points_to_unseen_channels(self):
        g = IM.modular_progression(n_hops=8, modulus=40, base=2)
        S = sorted(g.table((7, 3)))[:3]
        pred = IM.channel_prediction(g, S)
        self.assertTrue(pred)
        best = max(pred, key=pred.get)
        self.assertIn(best, g.table((7, 3)) | set().union(*(g.table(p) for p in g.consistent(S))))
        self.assertTrue(all(0 < v <= 1 for v in pred.values()))

    def test_05_lfsr_family_evidence_is_finite_and_positive(self):
        g = IM.lfsr_table(n_hops=16, n_channels=80)
        S = sorted(set(g.table(0x5A)))[:5]
        ev = IM.generator_evidence(g, S, n_scan=80)
        self.assertFalse(ev["contradicted"])
        self.assertGreater(ev["bans"], 0)


class T2_PhaseTransition(unittest.TestCase):
    def test_06_bind_to_operation_strong_when_op_address_inside_bind_payload(self):
        b, o = ("addr", "1234567890"), ("addr", "c15e229b40")
        recs = [(b, "b1c15e229b4000")] * 30 + [(o, "5500808080003c")] * 60
        self.assertEqual(IM.transition_evidence(recs, {b})["tier"], "STRONG")

    def test_07_interleaved_identities_are_two_emitters_not_a_transition(self):
        b, o = ("addr", "1234567890"), ("addr", "d7038e61f2")
        recs = []
        for k in range(120):
            recs.append((b if k % 2 else o, "00"))
        self.assertEqual(IM.transition_evidence(recs, {b})["tier"], "NONE")

    def test_08_order_only_without_tx_alone_context(self):
        b, o = ("len", 7), ("len", 8)
        recs = [(b, "aa" * 7)] * 20 + [(o, "bb" * 8)] * 20
        self.assertEqual(IM.transition_evidence(recs, set())["tier"], "ORDER_ONLY")

    def test_09_phase_dependent_period_is_not_pooled(self):
        per = IM.per_phase([("bind", 9000)] * 5 + [("op", 4000)] * 9, "period")
        self.assertEqual(sorted(per), ["bind", "op"])
        self.assertEqual(set(per["bind"]), {9000})


class T3_Mixtures(unittest.TestCase):
    def test_10_pooling_inflates_channel_coverage_033809_class(self):
        fr = frames_of("tx", [12], 120) + frames_of("other", [30, 45, 60], 75, data="5600808080003c00")
        r = IM.pooled_vs_attributed(fr, "tx", IM.channel_coverage)
        self.assertEqual((r["pooled"], r["attributed"], r["inflation"]), (4, 1, 3))

    def test_11_pooled_statistic_never_below_attributed(self):
        rng = random.Random(11)
        for _ in range(200):
            fr = []
            for e in ("a", "b", "c"):
                chans = rng.sample(range(80), rng.randint(1, 6))
                fr += frames_of(e, chans, rng.randint(0, 40))
            if not any(f["e"] == "a" for f in fr):
                continue
            r = IM.pooled_vs_attributed(fr, "a", IM.channel_coverage)
            self.assertGreaterEqual(r["inflation"], 0)

    def test_12_total_variance_decomposition(self):
        tv = IM.total_variance([[0x55] * 100, [0x56] * 40])
        self.assertAlmostEqual(tv["pooled"], tv["within"] + tv["between"], places=12)
        self.assertEqual(tv["within"], 0.0)
        self.assertGreater(tv["between"], 0.0)        # a constant byte 'varies' only because two emitters are pooled

    def test_13_robust_sufficiency_takes_the_minimum_attribution(self):
        fr = frames_of("len8", [12], 120) + [dict(f, e="len8") for f in frames_of("x", [30, 45, 60], 75, data="5600808080003c00")]
        adm = [lambda f: True, lambda f: f["data"][:2] == "55"]
        r = IM.robust_sufficiency(fr, adm, IM.channel_coverage)
        self.assertEqual(r["values"], [4, 1])
        self.assertEqual(r["robust"], 1)

    def test_14_lattice_consistency_separates_one_emitter_from_two(self):
        rng = random.Random(14)
        t, one = 1000, []
        for _ in range(200):
            t += 7000 * (2 if rng.random() < 0.1 else 1) + rng.randint(-20, 20)
            one.append(t)
        s1 = IM.lattice_consistency(one, 7000, 150)
        t2, other = 1333, []
        for _ in range(120):
            t2 += 11300 + rng.randint(-20, 20)
            other.append(t2)
        mixed = sorted(one + other)
        s2 = IM.lattice_consistency(mixed, 7000, 150)
        self.assertGreater(s1, 0.95)
        self.assertLess(s2, 0.6)


class T4_ByteRoles(unittest.TestCase):
    def setUp(self):
        self.ch = [(11, 27, 43, 59)[k % 4] for k in range(160)]

    def test_15_rolling_counter(self):
        self.assertEqual(IM.byte_role([k & 0xFF for k in range(160)], self.ch)[0], "COUNTER")

    def test_16_counter_with_resent_packets(self):
        self.assertEqual(IM.byte_role([(k // 3) & 0xFF for k in range(160)], self.ch)[0], "COUNTER")

    def test_17_two_bit_phase_every_second_frame(self):
        role, m = IM.byte_role([(k // 2) % 4 for k in range(160)], self.ch)
        self.assertEqual(role, "COUNTER")
        self.assertEqual(m["h_run"], 0.0)

    def test_18_sequence_number_with_missed_packets(self):
        rng = random.Random(18)
        v, x = [], 0
        for _ in range(160):
            x = (x + rng.choice((1, 1, 1, 2, 3))) & 0xFF
            v.append(x)
        self.assertEqual(IM.byte_role(v, self.ch)[0], "COUNTER")

    def test_19_channel_index_byte(self):
        role, m = IM.byte_role([{11: 0, 27: 1, 43: 2, 59: 3}[c] for c in self.ch], self.ch)
        self.assertEqual(role, "CHANNEL_INDEX")
        self.assertAlmostEqual(m["i_ch"], 1.0, places=12)

    def test_20_genuine_control_back_and_forth(self):
        thr = [0x00] * 30 + [0x80] * 30 + [0xFF] * 30 + [0x80] * 30 + [0x00] * 40
        role, m = IM.byte_role(thr, self.ch, rest_values=[0x00] * 100)
        self.assertEqual(role, "CONTROL")
        self.assertGreater(m["h_run"], 0.0)

    def test_21_byte_varying_at_rest_is_not_control(self):
        v = ([0x10] * 10 + [0x40] * 10 + [0x70] * 10 + [0x40] * 10) * 4
        rest = [0x10] * 10 + [0x40] * 10 + [0x70] * 10 + [0x40] * 10 + [0x10] * 10
        self.assertEqual(IM.byte_role(v, self.ch, rest_values=rest)[0], "NOT_CONTROL")

    def test_22b_switch_toggled_with_holds_is_control_not_counter(self):
        """a 2-position switch flipped 6 times with long holds is a deterministic 2-cycle, but slow: CONTROL"""
        v = ([0x00] * 40 + [0x01] * 40) * 4
        self.assertEqual(IM.byte_role(v, [(11, 27, 43, 59)[k % 4] for k in range(len(v))], rest_values=[0x00] * 60)[0], "CONTROL")

    def test_22_one_way_ramp_is_a_documented_limit(self):
        """a stick pushed up once and never back looks monotone: classified COUNTER (the instruction asks for
        end-to-end AND back, which breaks monotonicity)"""
        v = [min(255, k * 2) for k in range(160)]
        self.assertEqual(IM.byte_role(v, self.ch)[0], "COUNTER")


class T5_Sufficiency(unittest.TestCase):
    def test_23_control_question_moved_vs_not(self):
        moved = SE.control_position_question(8, [1])
        none = SE.control_position_question(8, [])
        self.assertGreater(moved["gain"], 2.5)
        self.assertEqual(moved["map"], 1)
        self.assertLess(none["gain"], 1.0)
        self.assertTrue(SE.sufficient(moved, 2.0))
        self.assertFalse(SE.sufficient(none, 2.0))

    def test_24_hop_question_attributed_vs_pooled(self):
        g = IM.modular_progression(n_hops=8, modulus=40, base=2)
        own = sorted(g.table((7, 3)))[:1]
        pooled = own + [41, 39 if 39 not in g.table((7, 3)) else 0]
        a = SE.hop_table_question(g, own)
        b = SE.hop_table_question(g, sorted(set(pooled)))
        three = SE.hop_table_question(g, sorted(g.table((7, 3)))[:3])
        self.assertLess(a["gain"], three["gain"])     # one own channel: much less is known about phi than with three
        # pooling foreign channels either contradicts the family or manufactures certainty about a wrong phi
        self.assertTrue(b["contradicted"] or b["gain"] > a["gain"])

    def test_25_period_question_and_missing_time(self):
        grid = list(range(3000, 12001, 500))
        rng = random.Random(25)
        dts = [7000 * (2 if rng.random() < 0.1 else 1) + rng.randint(-30, 30) for _ in range(80)]
        r = SE.period_question(dts, grid)
        self.assertEqual(r["map"], 7000)
        self.assertGreater(r["gain"], 1.5)
        z = SE.period_question([], grid)
        self.assertEqual(z["gain"], 0.0)


class T6_Counterfactual(unittest.TestCase):
    def test_26_tool_without_timestamps_never_asks_for_a_repeat(self):
        for pw in ("A", "B"):
            c = SE.choose_correction("TOOL_PRINTS_NO_TIME", pw, full_gain_bits=3.0, tau_resolve_bits=0.5)
            self.assertIsNone(c["action"])
            self.assertEqual(c["verdict"], "instrument-limited")

    def test_27_fixed_channel_tool_correction_depends_on_pathway(self):
        a = SE.choose_correction("FIXED_CHANNEL_TOOL", "A", 4.0, 0.5)
        b = SE.choose_correction("FIXED_CHANNEL_TOOL", "B", 4.0, 0.5)
        self.assertEqual(a["action"], "select_xn297dump_auto")
        self.assertEqual(b["action"], "host_sweep")
        self.assertEqual(SE.expected_gain("FIXED_CHANNEL_TOOL", "repeat_same", 4.0), 0.0)

    def test_28_wrong_device_mode_only_the_radio_setting_helps(self):
        c = SE.choose_correction("WRONG_DEVICE_MODE", "A", 5.0, 0.5)
        self.assertEqual(c["action"], "select_xn297dump_auto")
        self.assertLess(SE.expected_gain("WRONG_DEVICE_MODE", "repeat_same", 5.0), 0.5)

    def test_29_failures_bound_the_number_of_repeat_requests(self):
        r = SE.expected_repeats("OTHER_EMITTER", "repeat_remove_devices", full_gain_bits=3.0, tau_resolve_bits=1.5)
        self.assertEqual(r["cap"], 1)            # Beta(3,2): 0.6*3 = 1.8 > 1.5; after one failure 0.5*3 = 1.5, stop
        c = SE.choose_correction("OTHER_EMITTER", "A", 3.0, 1.5, failures={"repeat_remove_devices": 1})
        self.assertIsNone(c["action"])
        self.assertEqual(c["verdict"], "accept-with-limits")

    def test_30_operator_causes_allow_more_requests_than_environment(self):
        op = SE.expected_repeats("OPERATOR_NO_MOVEMENT", "repeat_with_instruction", 3.0, 1.5)
        env = SE.expected_repeats("OTHER_EMITTER", "repeat_remove_devices", 3.0, 1.5)
        self.assertGreater(op["cap"], env["cap"])
        self.assertLess(op["expected_requests"], op["cap"] + 1e-9)

    def test_31_move_on_when_the_next_step_is_worth_more(self):
        c = SE.choose_correction("TRANSPORT_LOSS", "B", full_gain_bits=1.0, tau_resolve_bits=0.2, next_step_rate=0.05)
        self.assertIsNone(c["action"])
        self.assertEqual(c["deferred"], "repeat_page_in_front")
        c2 = SE.choose_correction("TRANSPORT_LOSS", "B", full_gain_bits=1.0, tau_resolve_bits=0.2, next_step_rate=0.001)
        self.assertEqual(c2["action"], "repeat_page_in_front")

    def test_32_decide_end_to_end(self):
        moved = SE.control_position_question(8, [1])
        none = SE.control_position_question(8, [])
        self.assertEqual(SE.decide(moved, 2.0, "OPERATOR_NO_MOVEMENT", "A", 3.17, 0.5)["verdict"], "valid")
        d = SE.decide(none, 2.0, "OPERATOR_NO_MOVEMENT", "A", 3.17, 0.5)
        self.assertEqual((d["verdict"], d["action"]), ("insufficient", "repeat_with_instruction"))
        g = SE.decide(SE.period_question([], [7000]), 1.0, "TOOL_PRINTS_NO_TIME", "A", 2.0, 0.5)
        self.assertEqual((g["verdict"], g["repeat"]), ("instrument-limited", False))


if __name__ == "__main__":
    unittest.main(verbosity=2)
