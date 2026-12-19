"""Deterministic stdlib-only reference tests for HOPDIAG_RX_MATHEMATICAL_SPEC_FOR_CLAUDE.md.

Every case is emulator/simulated: synthetic records and frames generated here, plus synthetic RE-CONSTRUCTIONS of
Set 1 failure modes from their published parameters (no Set 1 fixture file is read, no hardware is involved).
Run:  python3 -m unittest discover -s math_spec_reference -v      (from the HOPDIAG_INDEPENDENT_AUDIT directory)
"""
from __future__ import annotations

import math
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import eig_planner as E                      # noqa: E402
import epistemic_state as S                  # noqa: E402
import hierarchical_open_set as H            # noqa: E402
import period_inference as P                 # noqa: E402

DB = H.load_db()
VECTORS: dict = {}          # numeric reference values, captured by run_reference_tests.py


def hop_dwell_records(t_pkt, hop, dwell_ch, n_tours, miss=0.0, jitter=0.0, ppm=0.0, seed=1, t0=1000, payload="p"):
    """emulator/simulated: a transmitter hopping 'hop' (one packet per slot, period t_pkt) seen by a receiver dwelling
    on one channel. Missed packets with probability 'miss'; Gaussian timestamp jitter; clock rate error in ppm."""
    rng = random.Random(seed)
    out = []
    for k in range(n_tours * len(hop)):
        ch = hop[k % len(hop)]
        if ch != dwell_ch or rng.random() < miss:
            continue
        t = t0 + k * t_pkt
        t = int(round(t * (1 + ppm * 1e-6) + rng.gauss(0, jitter))) if jitter or ppm else t
        out.append(P.RxRecord(t % P.WRAP_US, ch, "%s%d" % (payload, k)))
    return out


def ivs_of(records):
    un = P.unwrap_runs(P.dedupe_raw(records)[0])
    dd = P.dedupe(un.records)
    return [d for v in P.channel_intervals(dd.records).values() for d in v]


def entry(name):
    return next(e for e in DB if e.name == name)


def score_of(scores, name):
    return next(s for s in scores if s.name == name)


RESOLVED_1 = P.HarmonicResolution("RESOLVED", [1], "test: L = 1", {})


# ============================================================================ Area 1
class A1PeriodInference(unittest.TestCase):
    def test_01_duplicates_do_not_reach_min_frames(self):
        base = [P.RxRecord(10_000 + i * 6000, 46, "h%d" % i) for i in range(4)]
        out = P.analyse_dwell(base + base)            # a dump tool printing 4 packets twice (DEF-21 residue)
        self.assertEqual(out["n_distinct"], 4)
        self.assertEqual(out["exact_duplicates"], 4)
        self.assertEqual(out["period"]["status"], "UNRESOLVED")

    def test_02_zero_dt_burst_is_a_duplicate(self):
        recs = [P.RxRecord(5000, 7, "a"), P.RxRecord(5000, 7, "b"), P.RxRecord(11000, 7, "c")]
        dd = P.dedupe(P.unwrap_runs(recs).records)
        self.assertEqual((dd.n_distinct, dd.zero_dt_duplicates), (2, 1))

    def test_03_wrap_guard_accepts_genuine_wrap(self):
        t = P.WRAP_US - 3000
        recs = [P.RxRecord(t - 6000, 3, "a"), P.RxRecord(t, 3, "b"), P.RxRecord(3000, 3, "c")]
        un = P.unwrap_runs(recs)
        self.assertEqual(un.wraps_accepted, 1)
        self.assertEqual(ivs_of(recs), [6000, 6000])

    def test_04_backward_jump_is_never_a_4294963296_interval(self):
        recs = [P.RxRecord(1_000_000, 3, "a"), P.RxRecord(1_006_000, 3, "b"), P.RxRecord(1_002_000, 3, "c"),
                P.RxRecord(1_008_000, 3, "d")]
        legacy = (1_002_000 - 1_006_000) & 0xFFFFFFFF           # imports/flow.py L148 at 6913c56
        self.assertEqual(legacy, 4_294_963_296)
        un = P.unwrap_runs(recs)
        self.assertEqual(len(un.backward_jumps), 1)
        self.assertTrue(all(d < 100_000 for d in ivs_of(recs)))
        # a device reset in mid-range (3e9 -> 1e3) is not near the wrap: new run, not a wrap
        un2 = P.unwrap_runs([P.RxRecord(3_000_000_000, 1, "x"), P.RxRecord(1_000, 1, "y")])
        self.assertEqual((un2.wraps_accepted, len(un2.backward_jumps)), (0, 1))

    def test_05_lattice_recovers_period_with_misses_jitter_drift(self):
        recs = hop_dwell_records(6000, [9], 9, 300, miss=0.4, jitter=8, ppm=80, seed=5)
        e = P.estimate_lattice_period(ivs_of(recs))
        self.assertEqual(e.status, "ESTIMATED")
        lo, hi = e.interval()
        self.assertTrue(lo <= 6000.0 <= hi and lo <= 6000 * (1 + 80e-6) <= hi, (lo, hi))
        self.assertGreater(e.missed_slots, 0)
        self.assertGreater(max(e.multipliers), 1)
        VECTORS["a1_lattice_6000"] = {"period_us": e.period_us, "interval": [lo, hi], "n_cycles": e.n_cycles,
                                      "missed": e.missed_slots, "significance_bans": e.significance_bans}

    def test_06_largest_lattice_not_a_subharmonic(self):
        recs = hop_dwell_records(3000, [4], 4, 400, miss=0.3, jitter=5, seed=9)
        e = P.estimate_lattice_period(ivs_of(recs))
        self.assertAlmostEqual(e.period_us, 3000.0, delta=3.0)
        self.assertLess(e.subharmonic_risk, 1e-6)

    def test_07_random_intervals_are_unresolved(self):
        rng = random.Random(11)
        ivs = [300 + int(rng.expovariate(1 / 9000.0)) for _ in range(80)]
        self.assertEqual(P.estimate_lattice_period(ivs).status, "UNRESOLVED")

    def test_08_set1_acc10_revisit_is_not_packet_period(self):
        # synthetic re-construction: 4 hop channels, T_pkt = 6000 us, receiver dwells on one channel
        recs = hop_dwell_records(6000, [7, 46, 54, 69], 7, 60, miss=0.2, jitter=6, seed=2)
        e = P.estimate_lattice_period(ivs_of(recs))
        self.assertAlmostEqual(e.period_us, 24000.0, delta=10.0)
        hr = P.resolve_harmonic_factor(e.interval(), hop_channels_found=4)
        self.assertEqual(hr.status, "AMBIGUOUS")
        self.assertIn(4, hr.factors)
        lo4, hi4 = hr.packet_period_intervals[4]
        self.assertTrue(lo4 <= 6000 <= hi4)
        hr2 = P.resolve_harmonic_factor(e.interval(), burst_repetition=(5995.0, 6005.0))
        self.assertEqual((hr2.status, hr2.factors), ("RESOLVED", [4]))
        VECTORS["a1_acc10"] = {"t_obs": e.period_us, "L_set_size": len(hr.factors), "L_resolved": hr2.factors}

    def test_09_set1_acc11_two_channel_harmonic_is_compatible(self):
        recs = hop_dwell_records(3000, [23, 26], 23, 120, miss=0.1, jitter=4, seed=3)
        e = P.estimate_lattice_period(ivs_of(recs))
        self.assertAlmostEqual(e.period_us, 6000.0, delta=5.0)
        hr = P.resolve_harmonic_factor(e.interval(), hop_channels_found=2)
        pc = P.period_compatibility(e.interval(), hr, entry("KF606").pred["packet_period_us"])
        self.assertEqual(pc.status, "AMBIGUOUS_COMPATIBLE")
        self.assertFalse(pc.is_contradiction)
        pc2 = P.period_compatibility(e.interval(), P.resolve_harmonic_factor(e.interval(), known_L=2),
                                     entry("KF606").pred["packet_period_us"])
        self.assertEqual(pc2.status, "HARMONIC_RESOLVED")
        self.assertGreater(pc2.evidence_bans, pc.evidence_bans)

    def test_10_period_null_coverage_counts_every_period_and_factor(self):
        fx = entry("FX").pred["packet_period_us"]                  # 10 cited periods
        iv = (12190.0, 12198.0)
        amb = P.resolve_harmonic_factor(iv, hop_channels_found=1)
        wide = P.period_compatibility(iv, amb, fx, db_rel_tol=0.03)
        tight = P.period_compatibility(iv, RESOLVED_1, [12194])
        self.assertGreater(wide.p0, 0.5)                           # legacy 3 % windows x 10 periods x L: ~no evidence
        self.assertLess(tight.p0, 0.01)
        VECTORS["a1_fx_coverage"] = {"wide_p0": round(wide.p0, 6), "tight_p0": round(tight.p0, 6)}

    def test_11_incompatible_only_within_the_honest_L_set(self):
        self.assertTrue(P.period_compatibility((4995, 5005), RESOLVED_1, [3000]).is_contradiction)
        amb = P.resolve_harmonic_factor((14995.0, 15005.0), hop_channels_found=1)
        self.assertFalse(P.period_compatibility((14995, 15005), amb, [3000]).is_contradiction)


# ============================================================================ Area 2: stage 1
class A2FamilyStage(unittest.TestCase):
    def test_12_exact_identity_from_emulated_frames(self):
        rng = random.Random(4)
        addr = bytes([0xC1, 0x52, 0x9E, 0x33, 0x07])
        mk = lambda f: [f(bytes(rng.randrange(256) for _ in range(8))) for _ in range(12)]
        self.assertEqual(H.resolve_identity(mk(lambda p: H.emulate_plain_nrf24(addr, p))), H.PLAIN_NRF24_CRC16)
        self.assertEqual(H.resolve_identity(mk(lambda p: H.emulate_xn297(addr, p, True))), H.XN297_SCRAMBLED_CRC)
        self.assertEqual(H.resolve_identity(mk(lambda p: H.emulate_xn297(addr, p, False))), H.XN297_UNSCRAMBLED_CRC)
        self.assertEqual(H.xn297_scramble_bytes(5).hex(), "e3b14bea85")

    def test_13_plain_nrf24_crc_is_never_xn297(self):
        fam = H.classify_family(H.PLAIN_NRF24_CRC16, "NONE", None, (249_900, 250_100))
        self.assertEqual(fam.allowed, {"plain_nrf24_shockburst": "exact"})
        self.assertFalse(fam.admits(["xn297_scrambled"])[0])
        self.assertFalse(fam.admits(["xn297_unscrambled"])[0])

    def test_14_no_whitening_is_not_xn297_evidence(self):
        fam = H.classify_family(None, "NONE", None, (999_000, 1_001_000))
        self.assertEqual(fam.allowed.get("xn297_unscrambled"), "ambiguous")
        self.assertEqual(fam.allowed.get("plain_nrf24_shockburst"), "ambiguous")
        unscr = [e for e in DB if "xn297_unscrambled" in e.families]
        sc, _, _ = H.score_entries(H.Observation(whitening="NONE"), DB)
        for e in unscr:
            self.assertNotIn("whitening", score_of(sc, e.name).features)

    def test_15_polynomial_only_is_family_ambiguous(self):
        fam = H.classify_family(H.CheckIdentity(16, 0x1021, None, None), None, None, None)
        self.assertFalse(fam.exact)
        for f in ("plain_nrf24_shockburst", "xn297_scrambled", "xn297_unscrambled", "other_ssv7241"):
            self.assertEqual(fam.allowed[f], "ambiguous")

    def test_16_ti_fec_or_pn9_is_cc2500(self):
        fam = H.classify_family(H.CC2500_HW_CRC, "PN9", "TI_CONV_FEC", (249_900, 250_100))
        self.assertEqual(fam.allowed, {"cc2500_packet": "exact"})
        fam2 = H.classify_family(None, None, None, (1_999_000, 2_001_000))
        self.assertNotIn("cc2500_packet", fam2.allowed)          # CC2500 packet engine stops at 500 kbit/s


# ============================================================================ Area 2: stage 2
def acc10_like():
    hr = P.resolve_harmonic_factor((23990.0, 24010.0), hop_channels_found=4)
    return H.Observation(rate_bps=(249_900, 250_100), check=H.PLAIN_NRF24_CRC16, whitening="NONE", payload_bytes=8,
                         sync_hex="97649642dd", revisit_us=(23990.0, 24010.0), harmonic=hr,
                         channels=[7, 46, 54, 69], channels_scanned=True)


class A2OpenSetScoring(unittest.TestCase):
    def test_17_q303_cannot_win_by_survivorship(self):
        d, sc = H.decide(acc10_like(), DB)
        self.assertNotEqual(d.named, "Q303")
        self.assertEqual(d.tier, "ABSTAIN")
        self.assertEqual(score_of(sc, "Q303").status, "FAMILY_EXCLUDED")
        # sole-survivor trap: every dense entry contradicted, sparse Q303 uncontradicted -> still ABSTAIN
        dense = [H.Entry("D%d" % i, ["xn297_scrambled"], {"bitrate_bps": [1_000_000], "payload_bytes": [9 + i],
                                                          "packet_period_us": [5000 + 100 * i]}) for i in range(6)]
        mini = dense + [entry("Q303")]
        obs = H.Observation(rate_bps=(249_900, 250_100), payload_bytes=8)
        d2, sc2 = H.decide(obs, mini)
        survivors = [s.name for s in sc2 if s.status == "CANDIDATE"]
        self.assertEqual(survivors, ["Q303"])
        self.assertEqual(d2.tier, "ABSTAIN")
        self.assertLess(score_of(sc2, "Q303").evidence_bans, d2.tau0_bans)
        VECTORS["a2_q303_sole_survivor_bans"] = score_of(sc2, "Q303").evidence_bans

    def test_18_missing_db_value_is_zero_bans(self):
        sparse = H.Entry("SPARSE", [], {"bitrate_bps": [250_000]})
        dense = H.Entry("DENSE", [], {"bitrate_bps": [250_000], "payload_bytes": [8]})
        others = [H.Entry("O%d" % i, [], {"bitrate_bps": [1_000_000], "payload_bytes": [i + 3]}) for i in range(12)]
        sc, _, _ = H.score_entries(H.Observation(rate_bps=(249_900, 250_100), payload_bytes=8), [sparse, dense] + others)
        self.assertNotIn("LENGTH_BLOCK", score_of(sc, "SPARSE").blocks)
        self.assertGreater(score_of(sc, "DENSE").evidence_bans, score_of(sc, "SPARSE").evidence_bans)

    def test_19_redpine_bitrate_tolerance(self):
        self.assertTrue(H.rate_matches((249_990, 250_010), 249_940))
        self.assertFalse(H.rate_matches((250_790, 250_810), 249_940))
        obs = H.Observation(rate_bps=(249_990, 250_010), check=H.CC2500_HW_CRC, payload_bytes=11,
                            revisit_us=(3995.0, 4005.0), harmonic=RESOLVED_1)
        _, sc = H.decide(obs, DB)
        rp = score_of(sc, "Redpine")
        self.assertEqual(rp.status, "CANDIDATE")
        self.assertEqual(rp.features["bitrate"]["outcome"], "support")
        self.assertEqual(rp.features["check"]["outcome"], "support")

    def test_20_set1_acc04_redpine_excluded_for_the_right_reason(self):
        obs = H.Observation(rate_bps=(249_990, 250_010), check=H.CheckIdentity(16, 0x1021, 0xFFFF, 0x0000,
                            coverage="length+payload"), payload_bytes=11, sync_hex="d391d391",
                            revisit_us=(79_990.0, 80_010.0), harmonic=P.resolve_harmonic_factor((79_990.0, 80_010.0)))
        d, sc = H.decide(obs, DB)
        rp = score_of(sc, "Redpine")
        self.assertEqual(rp.status, "FAMILY_EXCLUDED")
        self.assertIn("hardware check", rp.family_admission)
        self.assertEqual(d.tier, "ABSTAIN")

    def test_21_hott_reanchored_sync_supports_and_names(self):
        obs = H.Observation(sync_hex="aaaa2c6e", payload_bytes=22, check=H.CC2500_HW_CRC,
                            rate_bps=(99_900, 100_100), revisit_us=(9995.0, 10005.0), harmonic=RESOLVED_1)
        d, sc = H.decide(obs, DB)
        hott = score_of(sc, "HoTT")
        self.assertEqual(hott.features["sync_word"]["note"], "MATCH_PREAMBLE_REANCHOR")
        self.assertEqual((d.tier, d.named), ("NAMED", "HoTT"))
        VECTORS["a2_hott"] = {"e": hott.evidence_bans, "tau0": d.tau0_bans, "blocks": hott.blocks}

    def test_22_dead7d7d_is_a_suffix_collision_not_skyartc(self):
        c = H.compare_sync("dead7d7d", "7d7d")
        self.assertEqual((c.status, c.is_contradiction), ("SUFFIX_COLLISION", True))
        self.assertFalse(H.compare_sync("dead7d7d", "7d7d", alignment_uncertainty_bits=4).status.startswith("MATCH"))
        obs = H.Observation(sync_hex="dead7d7d", payload_bytes=12, revisit_us=(2995.0, 3005.0), harmonic=RESOLVED_1)
        d, sc = H.decide(obs, DB)
        self.assertNotEqual(d.named, "Skyartc")
        self.assertEqual(score_of(sc, "Skyartc").status, "CONTRADICTED")

    def test_23_sync_effective_bits_and_repeated_sync(self):
        self.assertEqual([H.effective_bits(w) for w in ("7d7d", "2c6e", "aaaa")], [8, 16, 2])
        self.assertEqual(H.compare_sync("d391d391", "d391").status, "MATCH_REPEATED_SYNC")
        self.assertAlmostEqual(H.compare_sync("aaaa7d7d", "7d7d").evidence_bans, math.log10(256), places=3)

    def test_24_kf606_per_txid_channels_not_contradicted(self):
        hr = P.resolve_harmonic_factor((5990.0, 6010.0), hop_channels_found=2)
        obs = H.Observation(rate_bps=(249_900, 250_100), payload_bytes=4, revisit_us=(5990.0, 6010.0), harmonic=hr,
                            channels=[23, 26], channels_scanned=False)
        _, sc = H.decide(obs, DB)
        self.assertEqual(score_of(sc, "KF606").status, "CANDIDATE")
        obs.channels_scanned = True
        _, sc2 = H.decide(obs, DB)
        # analytic null 64 / C(84, 2) = 0.0184, floored by the population share 1 / (1 + 16 other tables) = 0.0588
        self.assertAlmostEqual(score_of(sc2, "KF606").features["channels"]["p0"],
                               round(max(64 / math.comb(84, 2), 1 / 17), 6), places=5)
        fixed = H.Entry("FIXED_TWIN", entry("KF606").families, dict(entry("KF606").pred), "FIXED_CONSTANT")
        _, sc3 = H.decide(obs, [fixed])
        self.assertEqual(score_of(sc3, "FIXED_TWIN").status, "CONTRADICTED")

    def test_25_leave_one_out_open_set_has_no_false_names(self):
        named_closed, false_open, names = 0, 0, []
        for e in DB:
            o = H.ideal_observation(e)
            d, _ = H.decide(o, DB)
            if d.tier == "NAMED":
                named_closed += 1
                names.append(d.named)
            d2, _ = H.decide(o, [x for x in DB if x.name != e.name])
            false_open += d2.tier == "NAMED"
        self.assertEqual(false_open, 0)
        self.assertGreaterEqual(named_closed, 1)
        VECTORS["a2_leave_one_out"] = {"entries": len(DB), "false_names_open_set": false_open,
                                       "named_closed_set": named_closed, "names": sorted(names),
                                       "false_id_cp95_upper": round(H.clopper_pearson_interval(false_open, len(DB))[1], 4)}
        curve = {}
        for alpha, m in ((0.01, 1), (0.05, 1), (0.10, 1)):
            nc = fo = 0
            for e in DB:
                o = H.ideal_observation(e)
                nc += H.decide(o, DB, alpha=alpha, m_sets=m)[0].tier == "NAMED"
                fo += H.decide(o, [x for x in DB if x.name != e.name], alpha=alpha, m_sets=m)[0].tier == "NAMED"
            curve["alpha=%g,M=%d" % (alpha, m)] = {"named_closed_set": nc, "false_names_open_set": fo}
        VECTORS["a2_operating_curve_nominal_per_pattern"] = curve


# ============================================================================ Area 3
class A3EvidenceDependence(unittest.TestCase):
    def test_26_coupled_features_are_not_double_counted(self):
        obs = H.Observation(rate_bps=(999_000, 1_001_000), check=H.XN297_SCRAMBLED_CRC, whitening="XN297_LFSR",
                            payload_bytes=15, frame_bytes=15)
        sc, _, _ = H.score_entries(obs, DB)
        b = score_of(sc, "Bayang")
        phy = [b.features[f]["bans"] for f in ("bitrate", "check", "whitening", "framing_family") if f in b.features]
        self.assertGreaterEqual(len(phy), 3)
        self.assertAlmostEqual(b.blocks["PHY_FRAMING_BLOCK"], max(phy), places=4)
        self.assertLess(b.blocks["PHY_FRAMING_BLOCK"], sum(phy))
        self.assertAlmostEqual(b.blocks["LENGTH_BLOCK"],
                               max(b.features["payload_bytes"]["bans"], b.features["frame_bytes"]["bans"]), places=4)
        sj, _, _ = H.score_entries(obs, DB, block_policy="joint")
        self.assertLessEqual(score_of(sj, "Bayang").blocks["PHY_FRAMING_BLOCK"], sum(phy) + 1e-9)

    def test_27_repeated_identical_cycles_add_no_identity_evidence(self):
        one = hop_dwell_records(6000, [9], 9, 30, seed=1)
        twenty = one * 20                                          # the same cycle printed 20 times
        self.assertEqual(ivs_of(one), ivs_of(twenty))
        e1 = P.estimate_lattice_period(ivs_of(one))
        e20 = P.estimate_lattice_period(ivs_of(twenty))
        self.assertEqual((e1.period_us, e1.n_inliers), (e20.period_us, e20.n_inliers))

    def test_28_threshold_formula_and_tie_group(self):
        self.assertAlmostEqual(H.tau0(107, 0.01, 10), math.log10(107 * 10 / 0.01), places=9)
        twin = {"sync_word_hex": "2c6e", "payload_bytes": [22], "packet_period_us": [10000]}
        mini = [H.Entry("A", ["cc2500_packet"], dict(twin)), H.Entry("B", ["cc2500_packet"], dict(twin))]
        obs = H.Observation(sync_hex="2c6e", payload_bytes=22, revisit_us=(9995.0, 10005.0), harmonic=RESOLVED_1)
        d, _ = H.decide(obs, mini, alpha=0.05, m_sets=1)
        self.assertEqual((d.tier, sorted(d.tie_group)), ("TIE_GROUP", ["A", "B"]))

    def test_29_clamps_and_multipliers_do_not_change_decisions(self):
        rng = random.Random(8)
        s = [rng.uniform(0, 8) for _ in range(200)]
        a, b = H.decisions_under_monotone_transform(s, 5.0, lambda x: min(20.0, 3.0 * x))
        self.assertEqual(a, b)                      # increasing through the threshold: identical decisions
        _, c = H.decisions_under_monotone_transform(s, 5.0, lambda x: min(10.0, 3.0 * x))
        self.assertGreater(sum(c), sum(a))          # a clamp that saturates below the threshold only adds false names
        chance = [min(1.0, m * (n / 84.0) ** k) for m, n, k in ((10, 30, 1), (10, 2, 3), (1, 84, 4))]
        self.assertEqual([c > 0.02 for c in chance], [m * (n / 84.0) ** k > 0.02 for m, n, k in ((10, 30, 1), (10, 2, 3), (1, 84, 4))])

    def test_30_finite_sample_bounds(self):
        self.assertAlmostEqual(H.clopper_pearson_interval(0, 106)[1], 0.0342, places=4)
        lo, hi = H.wilson_interval(72, 106)
        self.assertAlmostEqual(lo, 0.5855, places=3)
        self.assertAlmostEqual(hi, 0.7605, places=3)
        VECTORS["a3_bounds"] = {"cp_0_106": [round(x, 6) for x in H.clopper_pearson_interval(0, 106)],
                                "wilson_72_106": [round(lo, 6), round(hi, 6)]}

    def test_31_probability_contract(self):
        st = S.EpistemicState([], [], S.IdentificationState("NAMED", "X", "NONE", probability=0.97))
        self.assertIn("E9_PROBABILITY_WITHOUT_CALIBRATION", S.validate(st))
        st.identification.calibration_certificate = {"prior_stated": True, "heldout_live_sessions": 500, "ece": 0.04}
        self.assertEqual(S.validate(st), [])
        self.assertLess(H.expected_calibration_error([0.2] * 10, [1, 1] + [0] * 8), 1e-9)


# ============================================================================ Area 4
def worked_example_planner():
    hyps = [E.HypothesisModel("A", rates_bps=[250_000], channels=[10, 20, 30], channel_table_class="FIXED_CONSTANT"),
            E.HypothesisModel("B", rates_bps=[250_000], channels=None, channel_table_class="TX_ID_DERIVED"),
            E.HypothesisModel("C", rates_bps=[1_000_000])]
    return E.Planner(hyps, evidence_bans={"A": 1.0, "B": 1.0, "C": 0.0}, prior_h0=0.5)


CAPS = E.Capabilities(rates_bps=[250_000, 1_000_000], operations=["rx.raw", "rx.energy_trace"])


class A4ExperimentSelection(unittest.TestCase):
    def test_32_worked_example_discriminating_probe_beats_redundant_repeat(self):
        pl = worked_example_planner()
        rate = E.Action("rate_probe", (("rate_bps", 250_000), ("channel", 10)), 2.0, (("rate_bps", 250_000),))
        pl.observe(rate, "seen")
        chan = E.Action("channel_activity", (("channel", 10),), 2.0, (("rate_bps", 250_000),))
        r1m = E.Action("rate_probe", (("rate_bps", 1_000_000), ("channel", 10)), 2.0, (("rate_bps", 1_000_000),))
        res = pl.select([rate, chan, r1m], CAPS)
        eig = {t["action"]: t["eig_bits"] for t in res["considered"]}
        self.assertEqual(eig[rate.label()], 0.0)
        self.assertEqual(res["choice"], chan.label())
        self.assertGreater(eig[chan.label()], eig[r1m.label()])
        VECTORS["a4_worked_example"] = {"q_after_rate": res["q_planning_weight"], "entropy_bits": res["entropy_bits"],
                                        "eig": eig}

    def test_33_capability_filter_and_instrument_limited_stop(self):
        hyps = [E.HypothesisModel("A", rates_bps=[2_000_000]), E.HypothesisModel("B", rates_bps=[1_000_000])]
        pl = E.Planner(hyps, prior_h0=0.3)
        r2m = E.Action("rate_probe", (("rate_bps", 2_000_000),), 1.0, (("rate_bps", 2_000_000),))
        res = pl.select([r2m], CAPS)
        self.assertEqual(res["stop_reason"], "INSTRUMENT_LIMITED")
        self.assertIn(r2m.label(), res["blocked_informative"])

    def test_34_offline_corpus_gap_stop(self):
        hyps = [E.HypothesisModel("A", bind_channels=[7]), E.HypothesisModel("B", bind_channels=[40])]
        pl = E.Planner(hyps)
        bind = E.Action("bind_phase", (("channel", 7),), 5.0, (), corpus_state="bind")
        off = E.Capabilities(rates_bps=[250_000], operations=["rx.raw"], corpus_states=["tx_on", "link_rest"])
        res = pl.select([bind], off)
        self.assertEqual(res["stop_reason"], "CORPUS_GAP")

    def test_35_revisit_factor_probe_resolves_harmonic_ambiguity(self):
        hyps = [E.HypothesisModel(n, rates_bps=[250_000], packet_periods_us=[p]) for n, p in
                (("P6000", 6000), ("P4000", 4000), ("P3000", 3000))]
        pl = E.Planner(hyps)
        rate = E.Action("rate_probe", (("rate_bps", 250_000),), 1.0, (("rate_bps", 250_000),))
        rev = E.Action("revisit_factor", (("revisit_us", 24000.0),), 3.0, (("operation", "rx.energy_trace"),))
        res = pl.select([rate, rev], CAPS)
        self.assertEqual(res["choice"], rev.label())

    def test_36_indistinguishable_candidates_stop_honestly(self):
        hyps = [E.HypothesisModel("A", rates_bps=[250_000]), E.HypothesisModel("B", rates_bps=[250_000])]
        pl = E.Planner(hyps, evidence_bans={"A": 3.0, "B": 3.0}, prior_h0=0.2)
        rate = E.Action("rate_probe", (("rate_bps", 250_000),), 1.0, (("rate_bps", 250_000),))
        pl.observe(rate, "seen")
        res = pl.select([rate], CAPS)
        self.assertEqual((res["stop_reason"], res["honest_outcome"]), ("NO_INFORMATIVE_ACTION", "TIE_GROUP"))

    def test_37_repeated_observation_never_collapses_belief(self):
        pl = worked_example_planner()
        rate = E.Action("rate_probe", (("rate_bps", 250_000),), 1.0, (("rate_bps", 250_000),))
        pl.observe(rate, "seen")
        q1 = dict(pl.q)
        for _ in range(10):
            self.assertEqual(pl.observe(rate, "seen"), "repeat_ignored")
        self.assertEqual(pl.q, q1)
        self.assertEqual(pl.observe(rate, "not_seen"), "conflict")
        # contrast: treating 11 identical probes as independent (blindrf/session.py RatePlanner L95-L122 at 6913c56)
        naive = worked_example_planner().q
        for _ in range(11):
            w = {n: p * ({"A": 0.98, "B": 0.98, "C": 0.02}.get(n, 0.5)) for n, p in naive.items()}
            z = sum(w.values())
            naive = {n: v / z for n, v in w.items()}
        self.assertLess(naive[E.H0], 1e-3)
        self.assertGreater(q1[E.H0], 0.05)


# ============================================================================ Area 5
def cap(cid, outcome, frames, prov=S.Provenance.EMULATED_SIMULATED, il=(), cl=(), statement=""):
    return S.Capture(cid, outcome, prov, frames, list(il), list(cl), statement)


class A5EpistemicState(unittest.TestCase):
    def test_38_corpus_gap_is_never_an_experiment_with_zero_frames(self):
        bad = S.EpistemicState([cap("A001", S.CaptureOutcome.CORPUS_GAP, 0,
                                    cl=[S.CorpusLimitation.CORPUS_GAP_MISSING_STATE], statement="experiment run, frames: 0")], [])
        v = S.validate(bad)
        self.assertIn("E1_CORPUS_GAP_HAS_FRAMES:A001", v)
        self.assertIn("E1_CORPUS_GAP_REPORTED_AS_RUN:A001", v)
        good = S.EpistemicState([cap("A001", S.CaptureOutcome.CORPUS_GAP, None,
                                     cl=[S.CorpusLimitation.CORPUS_GAP_MISSING_STATE], statement="state not recorded")], [])
        self.assertEqual(S.validate(good), [])

    def test_39_measured_needs_a_completed_capture(self):
        caps = [cap("A1", S.CaptureOutcome.COMPLETED, 40), cap("A2", S.CaptureOutcome.CORPUS_GAP, None,
                cl=[S.CorpusLimitation.CORPUS_GAP_MISSING_STATE]), cap("A3", S.CaptureOutcome.REFUSED, None,
                il=[S.InstrumentLimitation.CAPABILITY_REFUSED])]
        fs = [S.Finding("f1", "MEASURED", {"rate": 250000}, []), S.Finding("f2", "MEASURED", {"x": 1}, ["A2"]),
              S.Finding("f3", "DERIVED", {"y": 1}, ["A3"]), S.Finding("f4", "MEASURED", {"z": 1}, ["A1"])]
        v = S.validate(S.EpistemicState(caps, fs))
        self.assertIn("E2_UNEVIDENCED_MEASURED:f1", v)
        self.assertIn("E2_CITES_NON_COMPLETED:f2:A2", v)
        self.assertIn("E2_CITES_NON_COMPLETED:f3:A3", v)
        self.assertFalse(any(":f4" in x for x in v))
        idn = S.IdentificationState("ABSTAIN", None, "CORPUS_GAP", [S.EvidenceItem("X", "SYNC_BLOCK", "support", ["A2"])])
        self.assertTrue(any(x.startswith("E3_") for x in S.validate(S.EpistemicState(caps, [], idn))))

    def test_40_importer_defaults_to_unverified_provenance(self):
        self.assertEqual(S.import_provenance(None), (S.Provenance.IMPORTED_UNVERIFIED_PROVENANCE,
                                                     [S.CorpusLimitation.PROVENANCE_UNDECLARED]))
        self.assertEqual(S.import_provenance("RECORDED")[0], S.Provenance.IMPORTED_UNVERIFIED_PROVENANCE)
        self.assertEqual(S.import_provenance("SIMULATED")[0], S.Provenance.EMULATED_SIMULATED)
        att = {"verified": True, "raw_artifact_sha256": "0" * 64, "instrument_id": "inst-1"}
        self.assertEqual(S.import_provenance("RECORDED", att)[0], S.Provenance.RECORDED_HARDWARE)

    def test_41_primary_limitations_gate_naming(self):
        empty = S.IdentificationState("NAMED", "X", "EMPTY_AIR")
        self.assertIn("E5_EMPTY_AIR_NAMED", S.validate(S.EpistemicState([], [], empty)))
        lim_ok = S.IdentificationState("NAMED", "X", "INSTRUMENT_LIMITED", decisive_blocks_from_present_states=True)
        self.assertEqual(S.validate(S.EpistemicState([], [], lim_ok)), [])
        lim_bad = S.IdentificationState("NAMED", "X", "CORPUS_GAP", decisive_blocks_from_present_states=False)
        self.assertIn("E5_NAMED_ON_MISSING_OBSERVATIONS", S.validate(S.EpistemicState([], [], lim_bad)))
        ea = cap("A9", S.CaptureOutcome.COMPLETED, 0, il=[S.InstrumentLimitation.EMPTY_AIR_NO_SIGNAL])
        self.assertEqual(S.validate(S.EpistemicState([ea], [])), [])

    def test_42_axes_cannot_be_conflated_and_L_gates_measured_period(self):
        c = cap("A1", S.CaptureOutcome.COMPLETED, 10, il=[S.CorpusLimitation.CORPUS_GAP_MISSING_STATE])
        self.assertIn("E6_AXIS_CONFLATED:A1:instrument_limitations", S.validate(S.EpistemicState([c], [])))
        ok = cap("A2", S.CaptureOutcome.COMPLETED, 50, il=[S.InstrumentLimitation.SINGLE_CHANNEL_DWELL_ONLY])
        per = S.Finding("p", "MEASURED", {"packet_period_us": 6000}, ["A2"],
                        {"harmonic_factor_set": [1, 2, 3, 4], "period_revisit_us": [23990, 24010]}, "packet_period_us")
        rev = S.Finding("r", "MEASURED", {"revisit_us": 24000}, ["A2"], {"period_revisit_us": [23990, 24010]}, "revisit_us")
        st = S.EpistemicState([ok], [per, rev])
        self.assertEqual(S.validate(st), ["E8_PACKET_PERIOD_MEASURED_WITH_UNRESOLVED_L:p"])
        self.assertIn('"format": "hdng-epistemic-state/1"', st.to_json())


if __name__ == "__main__":
    unittest.main(verbosity=2)
