#!/usr/bin/env python3
"""
Counterfactual stock-timing recovery simulator and nonlinear comb-edge phase sensitivity analysis.

Replays measured/reconstructed stock TX1/TX2 and MultiProtocol V11/V13 8-slot packet schedules
(with exact intra-dwell and inter-channel intervals) into the receiver timeout-and-scan model.

Every output of this script is explicitly [Simulated] / [Derived], never measured hardware recovery.

Usage:
  python3 scripts/simulate_stock_recovery_model.py --input-json <data/stock_timing_reconstruction.json> --output-dir <out dir>
"""

import argparse
import csv
import json
import math
import random
import statistics
from pathlib import Path

PERMS = [
    ("P0_0123_FACTORY_V13", (0, 1, 2, 3)),
    ("P1_0132", (0, 1, 3, 2)),
    ("P2_0213", (0, 2, 1, 3)),
    ("P3_0231_V11_ASC", (0, 2, 3, 1)),
    ("P4_0312", (0, 3, 1, 2)),
    ("P5_0321_COUNTER", (0, 3, 2, 1)),
]


def qtile(vals, q):
    if not vals:
        return None
    s = sorted(vals)
    idx = (len(s) - 1) * q
    lo = int(math.floor(idx))
    hi = int(math.ceil(idx))
    if lo == hi:
        return float(s[lo])
    return float(s[lo] + (s[hi] - s[lo]) * (idx - lo))


def stats_ms(vals):
    return {
        "n": len(vals),
        "mean": round(statistics.mean(vals), 3),
        "median": round(statistics.median(vals), 3),
        "p90": round(qtile(vals, 0.90), 3),
        "p95": round(qtile(vals, 0.95), 3),
        "max": round(max(vals), 3),
    }


def rx_channel_at(t_ms: float, t_loss: float, t_dwell: float) -> int:
    if t_ms < t_loss:
        return 0
    return (1 + int((t_ms - t_loss) // t_dwell)) % 4


def build_packet_stream(slot_intervals_us, perm, start_slot: int, max_ms: float = 600.0):
    out = []
    t_us = 0.0
    s = start_slot
    while t_us < max_ms * 1000.0:
        t_us += slot_intervals_us[s % 8]
        s = (s + 1) % 8
        ch = perm[s // 2]
        out.append((t_us / 1000.0, ch, s))
    return out


def first_catch_deterministic(stream, t_loss: float, t_dwell: float, allowed_channels, min_t_ms: float = 0.0):
    for t_ms, ch, _s in stream:
        if t_ms < min_t_ms:
            continue
        if ch not in allowed_channels:
            continue
        if rx_channel_at(t_ms, t_loss, t_dwell) == ch:
            return t_ms
    return 600.0


def first_catch_stochastic(stream, t_loss: float, t_dwell: float, allowed_channels, p_accept: float, rng: random.Random, min_t_ms: float = 0.0):
    for t_ms, ch, _s in stream:
        if t_ms < min_t_ms:
            continue
        if ch not in allowed_channels:
            continue
        if rx_channel_at(t_ms, t_loss, t_dwell) == ch:
            if rng.random() < p_accept:
                return t_ms
    return 600.0


def simulate_regime(slot_intervals_us, perm, regime: str, t_loss: float, t_dwell: float, rng: random.Random, n_mc: int = 400):
    streams = {
        0: build_packet_stream(slot_intervals_us, perm, 0, max_ms=500.0),
        1: build_packet_stream(slot_intervals_us, perm, 1, max_ms=500.0),
    }
    p_last_p2 = 0.85 / (1.0 - 0.15 * 0.15)

    lats = []
    if regime == "anchor_loss_3_avail":
        for _ in range(n_mc):
            ss = 1 if rng.random() < p_last_p2 else 0
            t = first_catch_deterministic(streams[ss], t_loss, t_dwell, {1, 2, 3})
            lats.append(t)
    elif regime == "retain_one_uniform":
        for _ in range(n_mc):
            ss = 1 if rng.random() < p_last_p2 else 0
            kept = rng.choice((1, 2, 3))
            t = first_catch_stochastic(streams[ss], t_loss, t_dwell, {kept}, 0.85, rng)
            lats.append(t)
    elif regime == "retain_one_hopdiag_p0":
        for _ in range(n_mc):
            anc_pos = rng.choice((0, 1, 2, 3))
            ss = 1 if rng.random() < p_last_p2 else 0
            lag_us = sum(slot_intervals_us[k % 8] for k in range(2 * anc_pos + ss, 8))
            lag_ms = lag_us / 1000.0
            kept = rng.choice((1, 2, 3))
            t_from_anc = first_catch_stochastic(streams[ss], t_loss, t_dwell, {kept}, 0.85, rng, min_t_ms=lag_ms)
            lats.append(max(0.0, t_from_anc - lag_ms))
    elif regime == "random_packet_loss_35pct":
        for _ in range(n_mc):
            ss = 1 if rng.random() < p_last_p2 else 0
            t = first_catch_stochastic(streams[ss], t_loss, t_dwell, {0, 1, 2, 3}, 0.65, rng, min_t_ms=t_loss)
            lats.append(t)
    elif regime == "persistent_1ch_dead":
        for _ in range(n_mc):
            ss = 1 if rng.random() < p_last_p2 else 0
            t = first_catch_stochastic(streams[ss], t_loss, t_dwell, {1, 2, 3}, 0.85, rng)
            lats.append(t)
    elif regime == "full_blackout_60_240ms":
        for _ in range(n_mc):
            ss = 1 if rng.random() < p_last_p2 else 0
            b_ms = rng.uniform(60.0, 240.0)
            t = first_catch_stochastic(streams[ss], t_loss, t_dwell, {0, 1, 2, 3}, 0.85, rng, min_t_ms=b_ms)
            lats.append(max(0.0, t - b_ms))
    elif regime == "spontaneous_recovery":
        for _ in range(n_mc):
            ss = 1 if rng.random() < p_last_p2 else 0
            t = first_catch_stochastic(streams[ss], t_loss, t_dwell, {1, 2, 3}, 0.85, rng)
            lats.append(t)
    else:
        raise ValueError(regime)
    return lats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input-json", type=Path, required=True)
    ap.add_argument("--output-dir", type=Path, required=True)
    args = ap.parse_args()

    recon = json.loads(args.input_json.read_text())
    scheds = recon["reconstructed_schedules"]
    out_dir = args.output_dir.resolve()
    data_dir = out_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    schedule_defs = {
        "A_stock_tx1_quiet": scheds["stock_tx1_quiet"]["slot_intervals_us"],
        "A_stock_tx1_ack_ch0": [3979.0, 3976.75, 3968.0, 3987.75, 3968.0, 3987.75, 3968.0, 3987.75],
        "B_stock_tx2_quiet": scheds["stock_tx2_quiet"]["slot_intervals_us"],
        "C_v13_uniform_3970": scheds["mpm_v11_v13_nominal"]["slot_intervals_us"],
        "C_v13_physical_onair": scheds["mpm_v11_v13_physical_onair"]["slot_intervals_us"],
        "D_v13_hopdiag_stock_like": scheds["hopdiag_stock_like"]["slot_intervals_us"],
    }

    regimes = [
        "anchor_loss_3_avail",
        "retain_one_uniform",
        "retain_one_hopdiag_p0",
        "random_packet_loss_35pct",
        "persistent_1ch_dead",
        "full_blackout_60_240ms",
        "spontaneous_recovery",
    ]

    t_loss_grid = [40.0 + 0.5 * i for i in range(9)]
    t_dwell_grid = [40.0 + 0.5 * i for i in range(5)]
    rng = random.Random(20261217)

    main_models = [
        ("A_Stock_TX1_quiet_factory", schedule_defs["A_stock_tx1_quiet"], (0, 1, 2, 3)),
        ("A2_Stock_TX1_ack_ch0_factory", schedule_defs["A_stock_tx1_ack_ch0"], (0, 1, 2, 3)),
        ("B_Stock_TX2_quiet_factory", schedule_defs["B_stock_tx2_quiet"], (0, 1, 2, 3)),
        ("C_V13_uniform_3970_factory", schedule_defs["C_v13_uniform_3970"], (0, 1, 2, 3)),
        ("C2_V13_physical_onair_factory", schedule_defs["C_v13_physical_onair"], (0, 1, 2, 3)),
        ("D_V13_stock_like_3968_3988_factory", schedule_defs["D_v13_hopdiag_stock_like"], (0, 1, 2, 3)),
        ("E_V11_uniform_3970_nonfactory_0231", schedule_defs["C_v13_uniform_3970"], (0, 2, 3, 1)),
        ("E2_V11_physical_onair_nonfactory_0231", schedule_defs["C_v13_physical_onair"], (0, 2, 3, 1)),
    ]

    baseline_results = {}
    grid_results = {}

    for m_name, slots, perm in main_models:
        baseline_results[m_name] = {}
        grid_results[m_name] = {}
        for reg in regimes:
            lats_base = simulate_regime(slots, perm, reg, 42.0, 41.0, rng, n_mc=600)
            baseline_results[m_name][reg] = stats_ms(lats_base)
            lats_grid = []
            for tl in t_loss_grid:
                for td in t_dwell_grid:
                    lats_grid.extend(simulate_regime(slots, perm, reg, tl, td, rng, n_mc=60))
            grid_results[m_name][reg] = stats_ms(lats_grid)

    all6_results = {}
    for timing_label, slots in [("stock_3968_3988", schedule_defs["D_v13_hopdiag_stock_like"]), ("uniform_3970", schedule_defs["C_v13_uniform_3970"])]:
        all6_results[timing_label] = {}
        for p_name, perm in PERMS:
            all6_results[timing_label][p_name] = {}
            for reg in ("anchor_loss_3_avail", "retain_one_uniform", "persistent_1ch_dead", "full_blackout_60_240ms"):
                lats_g = []
                for tl in t_loss_grid:
                    for td in t_dwell_grid:
                        lats_g.extend(simulate_regime(slots, perm, reg, tl, td, rng, n_mc=40))
                all6_results[timing_label][p_name][reg] = stats_ms(lats_g)

    cliff_sweep = []
    for i in range(81):
        t_rx = round(28.0 + 0.25 * i, 2)
        s_tx1 = first_catch_deterministic(build_packet_stream(schedule_defs["A_stock_tx1_quiet"], (0,1,2,3), 1), t_rx, t_rx, {1,2,3})
        s_tx2 = first_catch_deterministic(build_packet_stream(schedule_defs["B_stock_tx2_quiet"], (0,1,2,3), 1), t_rx, t_rx, {1,2,3})
        s_v13_u = first_catch_deterministic(build_packet_stream(schedule_defs["C_v13_uniform_3970"], (0,1,2,3), 1), t_rx, t_rx, {1,2,3})
        s_v13_p = first_catch_deterministic(build_packet_stream(schedule_defs["C_v13_physical_onair"], (0,1,2,3), 1), t_rx, t_rx, {1,2,3})
        s_v11_u = first_catch_deterministic(build_packet_stream(schedule_defs["C_v13_uniform_3970"], (0,2,3,1), 1), t_rx, t_rx, {1,2,3})
        cliff_sweep.append({
            "t_rx_ms": t_rx,
            "stock_tx1_ms": round(s_tx1, 3),
            "stock_tx2_ms": round(s_tx2, 3),
            "v13_unif_ms": round(s_v13_u, 3),
            "v13_phys_ms": round(s_v13_p, 3),
            "v11_unif_ms": round(s_v11_u, 3),
            "tx1_minus_v13u_ms": round(s_tx1 - s_v13_u, 3),
            "v13u_minus_v11u_ms": round(s_v13_u - s_v11_u, 3),
        })

    sens_rows = []
    for d_slot in [-25, -10, -5, -2, -1, 0, 1, 2, 5, 8, 9, 10, 15, 25]:
        slot_us = 3970.0 + d_slot
        tour_us = 8.0 * slot_us
        slots = [slot_us] * 8
        d_tour_us = tour_us - 31760.0
        beat_tours_vs_mpm = round(31760.0 / abs(d_tour_us), 1) if d_tour_us != 0 else float("inf")
        beat_sec_vs_mpm = round((beat_tours_vs_mpm * 31.76) / 1000.0, 2) if d_tour_us != 0 else float("inf")

        fac_p1, fac_p2, v11_p2 = [], [], []
        cliff_hit_prob = 0
        for tl in t_loss_grid:
            for td in t_dwell_grid:
                t_p1 = first_catch_deterministic(build_packet_stream(slots, (0,1,2,3), 0), tl, td, {1,2,3})
                t_p2 = first_catch_deterministic(build_packet_stream(slots, (0,1,2,3), 1), tl, td, {1,2,3})
                t_v11 = first_catch_deterministic(build_packet_stream(slots, (0,2,3,1), 1), tl, td, {1,2,3})
                fac_p1.append(t_p1)
                fac_p2.append(t_p2)
                v11_p2.append(t_v11)
                v1_p2_ms = (tour_us + 2 * slot_us) / 1000.0
                if abs(v1_p2_ms - tl) <= 1.0:
                    cliff_hit_prob += 1
        cliff_prob = round(cliff_hit_prob / (len(t_loss_grid) * len(t_dwell_grid)), 4)
        sens_rows.append({
            "sweep_type": "tx_slot_spacing",
            "parameter": f"delta_slot={d_slot:+d}us (slot={slot_us:.1f}us, tour={tour_us:.1f}us)",
            "tour_delta_vs_mpm_us": round(d_tour_us, 1),
            "beat_tours_vs_mpm": beat_tours_vs_mpm if math.isfinite(beat_tours_vs_mpm) else "inf",
            "beat_sec_vs_mpm": beat_sec_vs_mpm if math.isfinite(beat_sec_vs_mpm) else "inf",
            "factory_anchor_loss_p2_mean_ms": round(statistics.mean(fac_p2), 3),
            "factory_anchor_loss_p1_mean_ms": round(statistics.mean(fac_p1), 3),
            "v11_anchor_loss_p2_mean_ms": round(statistics.mean(v11_p2), 3),
            "factory_minus_v11_p2_ms": round(statistics.mean(fac_p2) - statistics.mean(v11_p2), 3),
            "prob_tx_within_1ms_of_cliff": cliff_prob,
            "notes": "d_slot=+8us (+64us/tour) equals stock TX1/HOPDIAG stock-like tour period" if d_slot == 8 else "",
        })

    for tol_pct in [-5.0, -2.0, -1.0, -0.5, 0.0, 0.5, 1.0, 2.0, 5.0]:
        scale = 1.0 + tol_pct / 100.0
        tl = 42.0 * scale
        td = 41.0 * scale
        t_tx1 = first_catch_deterministic(build_packet_stream(schedule_defs["A_stock_tx1_quiet"], (0,1,2,3), 1), tl, td, {1,2,3})
        t_tx2 = first_catch_deterministic(build_packet_stream(schedule_defs["B_stock_tx2_quiet"], (0,1,2,3), 1), tl, td, {1,2,3})
        t_v13 = first_catch_deterministic(build_packet_stream(schedule_defs["C_v13_uniform_3970"], (0,1,2,3), 1), tl, td, {1,2,3})
        t_v11 = first_catch_deterministic(build_packet_stream(schedule_defs["C_v13_uniform_3970"], (0,2,3,1), 1), tl, td, {1,2,3})
        sens_rows.append({
            "sweep_type": "rx_oscillator_tolerance",
            "parameter": f"rx_clk={tol_pct:+.1f}% (T_loss={tl:.2f}ms, T_dwell={td:.2f}ms)",
            "tour_delta_vs_mpm_us": 63.0,
            "beat_tours_vs_mpm": "",
            "beat_sec_vs_mpm": "",
            "factory_anchor_loss_p2_mean_ms": round(t_tx1, 3),
            "factory_anchor_loss_p1_mean_ms": round(t_v13, 3),
            "v11_anchor_loss_p2_mean_ms": round(t_v11, 3),
            "factory_minus_v11_p2_ms": round(t_tx1 - t_v11, 3),
            "prob_tx_within_1ms_of_cliff": "",
            "notes": f"stock_tx1={t_tx1:.2f}ms, stock_tx2={t_tx2:.2f}ms, v13_unif={t_v13:.2f}ms, v11_unif={t_v11:.2f}ms (col p1=v13_unif)",
        })

    for ss in (0, 1):
        for anc_pos in range(4):
            slot_idx = 2 * anc_pos + ss
            t_tx1 = first_catch_deterministic(build_packet_stream(schedule_defs["A_stock_tx1_quiet"], (0,1,2,3), ss), 42.0, 41.0, {1,2,3})
            t_v13 = first_catch_deterministic(build_packet_stream(schedule_defs["C_v13_uniform_3970"], (0,1,2,3), ss), 42.0, 41.0, {1,2,3})
            t_v11 = first_catch_deterministic(build_packet_stream(schedule_defs["C_v13_uniform_3970"], (0,2,3,1), ss), 42.0, 41.0, {1,2,3})
            sens_rows.append({
                "sweep_type": "loss_start_slot_position",
                "parameter": f"slot={slot_idx} (anc_pos={anc_pos}, pkt={ss+1})",
                "tour_delta_vs_mpm_us": 63.0,
                "beat_tours_vs_mpm": "",
                "beat_sec_vs_mpm": "",
                "factory_anchor_loss_p2_mean_ms": round(t_tx1, 3),
                "factory_anchor_loss_p1_mean_ms": round(t_v13, 3),
                "v11_anchor_loss_p2_mean_ms": round(t_v11, 3),
                "factory_minus_v11_p2_ms": round(t_tx1 - t_v11, 3),
                "prob_tx_within_1ms_of_cliff": "",
                "notes": "After pkt1 (ss=0), ch1 visit-1 pkt2 lands at ~43.7ms (after T_loss=42ms -> fast catch); after pkt2 (ss=1), lands at ~39.7ms (before T_loss=42ms -> +31.8ms miss)",
            })

    with (out_dir / "TIMING_PHASE_SENSITIVITY.csv").open("w", newline="") as f:
        fieldnames = list(sens_rows[0].keys())
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for row in sens_rows:
            w.writerow(row)

    sim_out = {
        "evidence_tag": "[Simulated]",
        "baseline_params_ms": {"T_loss": 42.0, "T_dwell": 41.0},
        "plausible_grid_ms": {"T_loss": t_loss_grid, "T_dwell": t_dwell_grid},
        "baseline_results": baseline_results,
        "plausible_grid_results": grid_results,
        "all6_perms_grid_results": all6_results,
        "cliff_sweep_28_to_48ms": cliff_sweep,
    }
    (data_dir / "stock_recovery_simulation_summary.json").write_text(json.dumps(sim_out, indent=2, sort_keys=True) + "\n")

    print("SUCCESS: simulate_stock_recovery_model.py completed.")
    print("\n=== PLAUSIBLE GRID (T_loss 40..44, T_dwell 40..42 ms) MEAN / MEDIAN / P95 [Simulated] ===")
    for reg in regimes:
        print(f"\nRegime: {reg}")
        for m_name, _, _ in main_models:
            s = grid_results[m_name][reg]
            print(f"  {m_name:40s} mean={s['mean']:6.2f}  med={s['median']:6.2f}  p95={s['p95']:6.2f}  max={s['max']:6.2f}")

    diffs = [r for r in cliff_sweep if abs(r["tx1_minus_v13u_ms"]) > 1.0]
    print(f"\n=== CLIFF SWEEP (28..48 ms, 81 pts): Points where |Stock_TX1 - V13_unif| > 1 ms: {len(diffs)} / {len(cliff_sweep)} ===")
    for d in diffs:
        print(" ", d)

    print("\n=== ALL 6 PERMS (stock 3968/3988 vs uniform 3970) on anchor_loss_3_avail & retain_one_uniform ===")
    for p_name, _ in PERMS:
        sa = all6_results["stock_3968_3988"][p_name]["anchor_loss_3_avail"]["mean"]
        ua = all6_results["uniform_3970"][p_name]["anchor_loss_3_avail"]["mean"]
        sr = all6_results["stock_3968_3988"][p_name]["retain_one_uniform"]["mean"]
        ur = all6_results["uniform_3970"][p_name]["retain_one_uniform"]["mean"]
        sb = all6_results["stock_3968_3988"][p_name]["full_blackout_60_240ms"]["mean"]
        ub = all6_results["uniform_3970"][p_name]["full_blackout_60_240ms"]["mean"]
        print(f"  {p_name:22s} anc_loss: stock={sa:5.2f} unif={ua:5.2f} | retain1: stock={sr:5.2f} unif={ur:5.2f} | blackout: stock={sb:5.2f} unif={ub:5.2f}")


if __name__ == "__main__":
    main()
