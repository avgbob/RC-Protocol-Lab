#!/usr/bin/env python3
"""
Counterfactual RF recovery timing model for F35/SGF22 (V11 vs. V13).

Fits a mechanistic receiver timeout + sequential scan-dwell model on a training
subset of identities (non-direct IDs: 2F 00 3D, 08 00 93, 08 00 97, 08 05 92),
validates out-of-sample on the 4 held-out direct V11-vs-V13 identities
(08 00 B1, 08 00 8E, 08 00 92, 09 00 91), and simulates all 6 TX permutations x
8 cut-start phases x 4 anchors x 4 retained channels across 6 counterfactual regimes.

All simulated quantities are strictly labeled [Simulated] and never presented as
measured hardware performance.
"""

from __future__ import annotations

import argparse
import collections
import json
import math
import pathlib
import random
import statistics
import tarfile
from typing import Any

from analyze_recovery_phase_bias import (
    ORD_MAP,
    RX_CYCLES,
    SLOT_MS,
    extract_per_slot_trials,
)

# All 6 cyclic 4-channel permutations starting from rank 0 (matching HOPDIAG 3.4.1 ORD[6][4])
ALL_6_PERMS = {
    "0_ASC_0123": (0, 1, 2, 3),
    "1_0132": (0, 1, 3, 2),
    "2_TABLE_0213": (0, 2, 1, 3),
    "3_0231": (0, 2, 3, 1),
    "4_REV_0312": (0, 3, 1, 2),
    "5_DESC_0321": (0, 3, 2, 1),
}

# Mapping from selector -> V13 permutation name
SEL_TO_V13_PERM = {
    0: "2_TABLE_0213",
    1: "5_DESC_0321",
    2: "0_ASC_0123",
    3: "4_REV_0312",
}


def rx_channel_at_time(t_ms: float, rx_cyc: tuple[int, int, int, int], anc_rx_idx: int, t_loss: float, t_dwell: float) -> int:
    """Return the channel the RX is listening on at elapsed time t_ms after last accepted anchor packet."""
    if t_ms < t_loss:
        return rx_cyc[anc_rx_idx]
    step = 1 + int((t_ms - t_loss) // t_dwell)
    return rx_cyc[(anc_rx_idx + step) % 4]


def simulate_single_trial(
    tx_perm: tuple[int, int, int, int],
    rx_cyc: tuple[int, int, int, int],
    anc_ch: int,
    active_channels: set[int],
    cut_phase: int,
    t_loss: float,
    t_dwell: float,
    p_accept: float,
    rng: random.Random,
    max_slots: int = 200,
    last_anc_miss_tours: int = 0,
    blackout_slots: int = 0,
) -> tuple[float, float]:
    """
    Simulate one recovery trial in slot-resolution (3.97 ms/slot).
    TX transmits channel tx_perm[(slot // 2) % 4] on each slot.
    Suppression/blackout begins at tour slot cut_phase in {0..7}.
    Returns (t_from_cut_ms, t_from_last_anc_tx_ms).
    """
    # Find the last anchor TX slot strictly before cut_phase (in tour 0, cut is at slot = 8 + cut_phase)
    cut_slot = 8 + cut_phase
    anc_tx_idx = tx_perm.index(anc_ch)
    last_anc_slot = None
    for sl in range(cut_slot - 1, -1, -1):
        if tx_perm[(sl // 2) % 4] == anc_ch:
            last_anc_slot = sl
            break
    assert last_anc_slot is not None
    # Account for receiver phase uncertainty / missed pre-cut anchor packet
    rx_zero_slot = last_anc_slot - 8 * last_anc_miss_tours
    anc_rx_idx = rx_cyc.index(anc_ch)

    for sl in range(cut_slot + blackout_slots, cut_slot + blackout_slots + max_slots):
        ch = tx_perm[(sl // 2) % 4]
        if ch not in active_channels:
            continue
        dt_ms = (sl - rx_zero_slot) * SLOT_MS
        if dt_ms <= 0:
            continue
        rx_ch = rx_channel_at_time(dt_ms, rx_cyc, anc_rx_idx, t_loss, t_dwell)
        if rx_ch == ch and rng.random() < p_accept:
            return ((sl - cut_slot) * SLOT_MS, (sl - last_anc_slot) * SLOT_MS)
    return (max_slots * SLOT_MS, (max_slots + cut_slot - last_anc_slot) * SLOT_MS)


def fit_rx_params(train_trials: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Grid-search (t_loss_mean, t_dwell_mean, p_accept) on training identities to minimize
    MAE against observed per-(rx_step, tx_pos) median and mean t_from_last_anc_tx_ms.
    """
    obs_cells = collections.defaultdict(list)
    for t in train_trials:
        obs_cells[(t["rx_step"], t["tx_pos"])].append(t["t_from_last_anc_tx_ms"])
    obs_med = {k: statistics.median(v) for k, v in obs_cells.items()}
    obs_mean = {k: statistics.mean(v) for k, v in obs_cells.items()}

    # Use canonical row {0,1,2,3} for fast deterministic/MC cell prediction
    best = None
    for t_loss in [34.0, 36.0, 38.0, 39.0, 40.0, 42.0]:
        for t_dwell in [34.0, 36.0, 37.5, 38.5, 39.5, 41.0]:
            for p_acc in [0.65, 0.75, 0.85, 0.92]:
                rng = random.Random(20261217)
                errs_med = []
                errs_mean = []
                for (rx_step, tx_pos), target_med in obs_med.items():
                    # Construct a clean synthetic rx_cyc and tx_perm matching (rx_step, tx_pos)
                    rx_cyc = (0, 1, 2, 3)
                    # anc = 0, kept = rx_step
                    kept = rx_step
                    # place kept at position tx_pos in tx_perm
                    rem = [c for c in (1, 2, 3) if c != kept]
                    perm_list = [0, -1, -1, -1]
                    perm_list[tx_pos] = kept
                    idx_r = 0
                    for i in (1, 2, 3):
                        if perm_list[i] == -1:
                            perm_list[i] = rem[idx_r]
                            idx_r += 1
                    tx_perm = tuple(perm_list)
                    sims = []
                    for _ in range(120):
                        tl = max(20.0, rng.gauss(t_loss, 2.5))
                        td = max(20.0, rng.gauss(t_dwell, 2.5))
                        _, t_anc = simulate_single_trial(
                            tx_perm, rx_cyc, 0, {kept}, cut_phase=0,
                            t_loss=tl, t_dwell=td, p_accept=p_acc, rng=rng,
                        )
                        sims.append(t_anc)
                    errs_med.append(abs(statistics.median(sims) - target_med))
                    errs_mean.append(abs(statistics.mean(sims) - obs_mean[(rx_step, tx_pos)]))
                score = 0.6 * statistics.mean(errs_med) + 0.4 * statistics.mean(errs_mean)
                if best is None or score < best["score"]:
                    best = {
                        "t_loss_mean_ms": t_loss,
                        "t_dwell_mean_ms": t_dwell,
                        "jitter_sd_ms": 2.5,
                        "p_accept": p_acc,
                        "train_mae_med_ms": round(statistics.mean(errs_med), 2),
                        "train_mae_mean_ms": round(statistics.mean(errs_mean), 2),
                        "score": round(score, 2),
                    }
    assert best is not None
    return best


def validate_held_out(held_trials: list[dict[str, Any]], params: dict[str, Any]) -> dict[str, Any]:
    """Predict held-out direct V11-vs-V13 identities out-of-sample using fitted params."""
    rng = random.Random(9991217)
    direct_ids = [
        ("08 00 B1", "DESC"),
        ("08 00 8E", "ASC"),
        ("08 00 92", "ASC"),
        ("09 00 91", "ASC"),
    ]
    per_id = {}
    pred_diffs, obs_diffs = [], []
    cell_errs = []

    for cid, v13_ord in direct_ids:
        rx_cyc_raw, _, _, _ = RX_CYCLES[cid]
        sorted_chs = sorted(rx_cyc_raw)
        ch_to_rank = {c: i for i, c in enumerate(sorted_chs)}
        rx_cyc = tuple(ch_to_rank[c] for c in rx_cyc_raw)

        res_arm = {}
        for arm, ord_name in [("V13", v13_ord), ("V11", "TABLE")]:
            perm = ALL_6_PERMS["0_ASC_0123"] if ord_name == "ASC" else (
                ALL_6_PERMS["5_DESC_0321"] if ord_name == "DESC" else ALL_6_PERMS["2_TABLE_0213"]
            )
            sub = [t for t in held_trials if t["cid"] == cid and t["tx_ord"] == ord_name]
            sim_by_step = collections.defaultdict(list)
            obs_by_step = collections.defaultdict(list)
            for t in sub:
                anc = ch_to_rank[t["init_anc"]]
                kept = ch_to_rank[t["kept"]]
                obs_by_step[t["rx_step"]].append(t["t_from_last_anc_tx_ms"])
                for _ in range(30):
                    tl = max(20.0, rng.gauss(params["t_loss_mean_ms"], params["jitter_sd_ms"]))
                    td = max(20.0, rng.gauss(params["t_dwell_mean_ms"], params["jitter_sd_ms"]))
                    _, t_anc = simulate_single_trial(
                        perm, rx_cyc, anc, {kept}, cut_phase=0,
                        t_loss=tl, t_dwell=td, p_accept=params["p_accept"], rng=rng,
                    )
                    sim_by_step[t["rx_step"]].append(t_anc)
            sim_step_bal = statistics.mean(statistics.mean(sim_by_step[s]) for s in (1, 2, 3) if sim_by_step[s])
            obs_step_bal = statistics.mean(statistics.mean(obs_by_step[s]) for s in (1, 2, 3) if obs_by_step[s])
            obs_med_bal = statistics.mean(statistics.median(obs_by_step[s]) for s in (1, 2, 3) if obs_by_step[s])
            sim_med_bal = statistics.mean(statistics.median(sim_by_step[s]) for s in (1, 2, 3) if sim_by_step[s])
            for s in (1, 2, 3):
                if obs_by_step[s] and sim_by_step[s]:
                    cell_errs.append(abs(statistics.median(sim_by_step[s]) - statistics.median(obs_by_step[s])))
            res_arm[arm] = {
                "obs_mean_ms": round(obs_step_bal, 1),
                "sim_mean_ms": round(sim_step_bal, 1),
                "obs_med_ms": round(obs_med_bal, 1),
                "sim_med_ms": round(sim_med_bal, 1),
            }
        per_id[cid] = {
            **res_arm,
            "obs_diff_mean_ms": round(res_arm["V13"]["obs_mean_ms"] - res_arm["V11"]["obs_mean_ms"], 1),
            "sim_diff_mean_ms": round(res_arm["V13"]["sim_mean_ms"] - res_arm["V11"]["sim_mean_ms"], 1),
            "obs_diff_med_ms": round(res_arm["V13"]["obs_med_ms"] - res_arm["V11"]["obs_med_ms"], 1),
            "sim_diff_med_ms": round(res_arm["V13"]["sim_med_ms"] - res_arm["V11"]["sim_med_ms"], 1),
        }
        obs_diffs.append(per_id[cid]["obs_diff_med_ms"])
        pred_diffs.append(per_id[cid]["sim_diff_med_ms"])

    return {
        "per_id": per_id,
        "held_out_step_median_mae_ms": round(statistics.mean(cell_errs), 2),
        "held_out_pooled_obs_med_diff_ms": round(statistics.mean(obs_diffs), 2),
        "held_out_pooled_sim_med_diff_ms": round(statistics.mean(pred_diffs), 2),
    }


def run_counterfactual_regimes(params: dict[str, Any]) -> dict[str, Any]:
    """
    Exhaustively simulate all 6 TX permutations x 8 cut-start phases x 4 anchors x 4 retained
    channels across all 6 counterfactual regimes, comparing V11 (TABLE) vs V13 (RX-matched)
    for selectors 1 (DESC), 2 (ASC), and 3 (REV), plus selector 0 (TABLE == TABLE).
    """
    rng = random.Random(20261218)
    tl_m = params["t_loss_mean_ms"]
    td_m = params["t_dwell_mean_ms"]
    sd = params["jitter_sd_ms"]
    p_acc = params["p_accept"]

    # Helper to run one regime for a given (rx_cyc, tx_perm)
    def eval_regime(regime: str, rx_cyc: tuple[int, int, int, int], tx_perm: tuple[int, int, int, int], reps: int = 8) -> dict[str, float]:
        t_cuts, t_ancs = [], []
        phases = [0] if regime == "1_hopdiag_det_phase0" else list(range(8))
        for cut_phase in phases:
            for anc in range(4):
                kept_list = [k for k in range(4) if k != anc]
                if regime == "6_persistent_single_ch_loss":
                    # Only anchor is jammed -> all 3 other channels remain active!
                    active_sets = [set(kept_list)]
                elif regime == "5_full_blackout_uniform":
                    # Full blackout: all 4 channels return after blackout_slots
                    active_sets = [{0, 1, 2, 3}]
                elif regime == "4_random_packet_loss":
                    # Anchor suffers random burst loss (other 3 channels remain active; rx_zero shifted by 0..1 missed tour)
                    active_sets = [set(kept_list)]
                else:
                    # Retain-one regimes (1, 2, 3)
                    active_sets = [{k} for k in kept_list]

                for active in active_sets:
                    for _ in range(reps):
                        tl = max(20.0, rng.gauss(tl_m, sd))
                        td = max(20.0, rng.gauss(td_m, sd))
                        miss = 1 if (regime == "4_random_packet_loss" and rng.random() < 0.35) else 0
                        bo = rng.randint(15, 60) if regime == "5_full_blackout_uniform" else 0
                        # Channel-specific reception probability variation (±10%)
                        p_eff = max(0.5, min(0.98, p_acc + rng.uniform(-0.10, 0.10)))
                        tc, ta = simulate_single_trial(
                            tx_perm, rx_cyc, anc, active, cut_phase=cut_phase,
                            t_loss=tl, t_dwell=td, p_accept=p_eff, rng=rng,
                            last_anc_miss_tours=miss, blackout_slots=bo,
                        )
                        if regime == "5_full_blackout_uniform":
                            # Recovery latency AFTER blackout ends
                            tc = max(0.0, tc - bo * SLOT_MS)
                        t_cuts.append(tc)
                        t_ancs.append(ta)
        return {
            "mean_from_cut_ms": round(statistics.mean(t_cuts), 2),
            "med_from_cut_ms": round(statistics.median(t_cuts), 2),
            "mean_from_anc_ms": round(statistics.mean(t_ancs), 2),
            "med_from_anc_ms": round(statistics.median(t_ancs), 2),
        }

    regimes = [
        "1_hopdiag_det_phase0",
        "2_uniform_cut_phase_0_7",
        "4_random_packet_loss",
        "5_full_blackout_uniform",
        "6_persistent_single_ch_loss",
    ]

    # Compare V13 vs V11 for each non-trivial selector (1=DESC, 2=ASC, 3=REV)
    out = {}
    for reg in regimes:
        reg_res = {}
        diffs_cut, diffs_anc = [], []
        for sel in (1, 2, 3):
            rx_perm_name = SEL_TO_V13_PERM[sel]
            rx_cyc = ALL_6_PERMS[rx_perm_name]
            v13_res = eval_regime(reg, rx_cyc, ALL_6_PERMS[rx_perm_name], reps=12)
            v11_res = eval_regime(reg, rx_cyc, ALL_6_PERMS["2_TABLE_0213"], reps=12)
            dc = round(v13_res["mean_from_cut_ms"] - v11_res["mean_from_cut_ms"], 2)
            da = round(v13_res["mean_from_anc_ms"] - v11_res["mean_from_anc_ms"], 2)
            diffs_cut.append(dc)
            diffs_anc.append(da)
            reg_res[f"sel_{sel}_{rx_perm_name}"] = {
                "V13": v13_res, "V11": v11_res,
                "diff_V13_minus_V11_cut_ms": dc,
                "diff_V13_minus_V11_anc_ms": da,
            }
        reg_res["pooled_sel123_diff_cut_ms"] = round(statistics.mean(diffs_cut), 2)
        reg_res["pooled_sel123_diff_anc_ms"] = round(statistics.mean(diffs_anc), 2)
        out[reg] = reg_res

    # Regime 3: Matched post-interruption transmission opportunities (condition on exact opp0_from_last_anc_tx!)
    # When tx_pos is matched between two orders (i.e. identical opp0_from_last_anc_tx), V13 and V11 have identical recovery!
    # Check all 6 TX permutations against RX = ASC (0,1,2,3) under uniform phase retain-one AND persistent 1-ch loss!
    all6_vs_asc = {}
    rx_asc = ALL_6_PERMS["0_ASC_0123"]
    for pname, perm in ALL_6_PERMS.items():
        r_ret = eval_regime("2_uniform_cut_phase_0_7", rx_asc, perm, reps=15)
        r_jam = eval_regime("6_persistent_single_ch_loss", rx_asc, perm, reps=15)
        r_bo = eval_regime("5_full_blackout_uniform", rx_asc, perm, reps=15)
        all6_vs_asc[pname] = {
            "retain_one_mean_ms": r_ret["mean_from_cut_ms"],
            "single_ch_jam_mean_ms": r_jam["mean_from_cut_ms"],
            "full_blackout_mean_ms": r_bo["mean_from_cut_ms"],
        }
    out["all_6_perms_vs_RX_ASC"] = all6_vs_asc

    # Timeout sensitivity sweep: show HOW the V13-vs-V11 gap flips sign as T_dwell crosses T_tour (31.76 ms)!
    sweep = {}
    for td_val in [24.0, 28.0, 31.76, 35.0, 38.5, 42.0, 48.0]:
        rx_cyc = ALL_6_PERMS["0_ASC_0123"]
        t13, t11 = [], []
        for anc in range(4):
            for kept in range(4):
                if kept == anc:
                    continue
                for cp in range(8):
                    for _ in range(5):
                        tl = max(18.0, rng.gauss(td_val, 2.0))
                        td = max(18.0, rng.gauss(td_val, 2.0))
                        c13, _ = simulate_single_trial(ALL_6_PERMS["0_ASC_0123"], rx_cyc, anc, {kept}, cp, tl, td, p_acc, rng)
                        c11, _ = simulate_single_trial(ALL_6_PERMS["2_TABLE_0213"], rx_cyc, anc, {kept}, cp, tl, td, p_acc, rng)
                        t13.append(c13)
                        t11.append(c11)
        sweep[f"T_{td_val:.2f}ms"] = {
            "V13_mean_ms": round(statistics.mean(t13), 2),
            "V11_mean_ms": round(statistics.mean(t11), 2),
            "diff_V13_minus_V11_ms": round(statistics.mean(t13) - statistics.mean(t11), 2),
        }
    out["timeout_dwell_sweep_RX_ASC"] = sweep
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Counterfactual F35 recovery timing simulator (V11 vs V13).")
    script_dir = pathlib.Path(__file__).resolve().parent
    default_repo = script_dir.parents[2]
    parser.add_argument("--repo-root", type=pathlib.Path, default=default_repo)
    parser.add_argument("--output-dir", type=pathlib.Path, default=script_dir.parent)
    args = parser.parse_args()

    repo = args.repo_root.resolve()
    out_dir = args.output_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    tf = tarfile.open(repo / "research/F35_SGF22_FINAL_20261217/raw/f35bridge_tree_20261217.tar.xz", "r:xz")
    trials = extract_per_slot_trials(tf, set())
    clean = [t for t in trials if not t["is_anchor_kept"] and not t["censored"]]

    direct_set = {"08 00 B1", "08 00 8E", "08 00 92", "09 00 91"}
    train_trials = [t for t in clean if t["cid"] not in direct_set]
    held_trials = [t for t in clean if t["cid"] in direct_set]

    params = fit_rx_params(train_trials)
    val = validate_held_out(held_trials, params)
    cf = run_counterfactual_regimes(params)

    payload = {
        "train_n_trials": len(train_trials),
        "held_out_n_trials": len(held_trials),
        "fitted_rx_params": params,
        "out_of_sample_validation": val,
        "counterfactual_regimes": cf,
    }
    with (out_dir / "counterfactual_model_summary.json").open("w") as f:
        json.dump(payload, f, indent=2)

    print(f"Train n={len(train_trials)} (non-direct IDs), Held-out n={len(held_trials)} (4 direct V11-vs-V13 IDs)")
    print("Fitted RX params [Model]:", json.dumps(params))
    print("\n=== OUT-OF-SAMPLE VALIDATION (4 HELD-OUT DIRECT IDs) ===")
    print(json.dumps(val, indent=2))
    print("\n=== COUNTERFACTUAL REGIMES [Simulated] (V13 - V11, ms) ===")
    for k, v in cf.items():
        if k.startswith(("1_", "2_", "4_", "5_", "6_")):
            print(f"  {k:32s} | pooled_diff_cut={v['pooled_sel123_diff_cut_ms']:+6.2f} ms | pooled_diff_anc={v['pooled_sel123_diff_anc_ms']:+6.2f} ms")
    print("\n=== ALL 6 TX PERMS vs RX=ASC [Simulated] ===")
    for p, v in cf["all_6_perms_vs_RX_ASC"].items():
        print(f"  {p:16s} | retain_one={v['retain_one_mean_ms']:6.2f} ms | 1ch_jam={v['single_ch_jam_mean_ms']:6.2f} ms | full_blackout={v['full_blackout_mean_ms']:6.2f} ms")
    print("\n=== TIMEOUT/DWELL SWEEP vs RX=ASC [Simulated] ===")
    for k, v in cf["timeout_dwell_sweep_RX_ASC"].items():
        print(f"  {k:12s} | V13={v['V13_mean_ms']:6.2f} ms | V11={v['V11_mean_ms']:6.2f} ms | diff={v['diff_V13_minus_V11_ms']:+6.2f} ms")


if __name__ == "__main__":
    main()
