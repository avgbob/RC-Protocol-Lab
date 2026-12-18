#!/usr/bin/env python3
"""
Deterministic cut-phase bias, clustered sensitivity analysis, and true
identical-traversal (TABLE-vs-TABLE) negative-control reassessment.

Reads directly from committed RC-Protocol-Lab raw logs with zero external paths.
Outputs (written to --output-dir, default = parent of scripts/):
  - RECOVERY_EFFECT_SENSITIVITY.csv
  - phase_bias_audit_summary.json
"""

from __future__ import annotations

import argparse
import collections
import csv
import io
import json
import math
import pathlib
import random
import statistics
import tarfile
from typing import Any

SLOT_MS = 3.97

ROW_SETS = {
    frozenset([12, 27, 42, 57]): 0,
    frozenset([15, 30, 45, 61]): 1,
    frozenset([18, 33, 49, 65]): 2,
    frozenset([21, 36, 52, 68]): 3,
    frozenset([24, 39, 55, 71]): 4,
}

ORD_MAP = {0: "ASC", 2: "TABLE", 5: "DESC"}

RX_CYCLES = {
    "2F 00 3D": ([21, 52, 36, 68], 3, 0, "TABLE"),
    "08 00 B1": ([12, 57, 42, 27], 0, 1, "DESC"),
    "08 00 8E": ([12, 27, 42, 57], 0, 2, "ASC"),
    "08 00 92": ([24, 39, 55, 71], 4, 2, "ASC"),
    "09 00 91": ([24, 39, 55, 71], 4, 2, "ASC"),
    "08 00 93": ([12, 57, 27, 42], 0, 3, "REV"),
    "08 00 97": ([24, 71, 39, 55], 4, 3, "REV"),
    "08 05 92": ([24, 71, 39, 55], 4, 3, "REV"),
}


def canonical_id(log_name: str, id2: str, ident3: str | None) -> str | None:
    if log_name == "raw_20261217_123617.log":
        if id2 == "3D":
            return "2F 00 3D"
        if id2 in ("B1", "8E", "92", "93", "97"):
            return f"08 00 {id2}"
        return None
    if log_name == "raw_20261217_144341.log":
        if ident3 in ("09 00 91", "08 05 92"):
            return ident3
        return None
    return None


def quantile(vals: list[float], q: float) -> float:
    if not vals:
        return math.nan
    s = sorted(vals)
    pos = q * (len(s) - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return s[lo]
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def restricted_mean(vals: list[float], cap: float) -> float:
    if not vals:
        return math.nan
    return statistics.mean(min(v, cap) for v in vals)


def paired_sign_flip_p(diffs: list[float]) -> float:
    n = len(diffs)
    if n == 0:
        return math.nan
    est = statistics.mean(diffs)
    ge = 0
    total = 1 << n
    for mask in range(total):
        s = 0.0
        for i in range(n):
            s += diffs[i] if (mask & (1 << i)) else -diffs[i]
        if abs(s / n) >= abs(est) - 1e-12:
            ge += 1
    return ge / total


def t_ci95(vals: list[float]) -> tuple[float, float, float]:
    """Exact Student-t 95% CI for small n (exact critical values for df=1..30)."""
    t_crit = {
        1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447,
        7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228, 11: 2.201, 12: 2.179,
        15: 2.131, 20: 2.086, 30: 2.042,
    }
    n = len(vals)
    if n == 0:
        return (math.nan, math.nan, math.nan)
    m = statistics.mean(vals)
    if n < 2:
        return (m, math.nan, math.nan)
    sd = statistics.stdev(vals)
    se = sd / math.sqrt(n)
    df = n - 1
    tc = t_crit.get(df, 1.96)
    return (m, m - tc * se, m + tc * se)


def boot_diff_ci(a: list[float], b: list[float], paired: bool = False, n_boot: int = 5000, seed: int = 20261217) -> tuple[float, float, float, float]:
    rng = random.Random(seed)
    if paired:
        diffs = [x - y for x, y in zip(a, b)]
        n = len(diffs)
        if n == 0:
            return (math.nan, math.nan, math.nan, math.nan)
        est = statistics.mean(diffs)
        if n < 2:
            return (est, math.nan, math.nan, 1.0)
        boots = sorted(statistics.mean(diffs[rng.randrange(n)] for _ in range(n)) for _ in range(n_boot))
        return (est, boots[int(0.025 * n_boot)], boots[int(0.975 * n_boot)], paired_sign_flip_p(diffs))
    na, nb = len(a), len(b)
    if na == 0 or nb == 0:
        return (math.nan, math.nan, math.nan, math.nan)
    est = statistics.mean(a) - statistics.mean(b)
    if na < 2 or nb < 2:
        return (est, math.nan, math.nan, 1.0)
    boots = sorted(
        statistics.mean(a[rng.randrange(na)] for _ in range(na))
        - statistics.mean(b[rng.randrange(nb)] for _ in range(nb))
        for _ in range(n_boot)
    )
    comb = list(a) + list(b)
    ge = 0
    for _ in range(n_boot):
        rng.shuffle(comb)
        if abs(statistics.mean(comb[:na]) - statistics.mean(comb[na:])) >= abs(est) - 1e-12:
            ge += 1
    return (est, boots[int(0.025 * n_boot)], boots[int(0.975 * n_boot)], (ge + 1) / (n_boot + 1))


def extract_per_slot_trials(tf: tarfile.TarFile, touch_set: set[tuple[str, int, str]]) -> list[dict[str, Any]]:
    """
    Reconstruct every retain-one trial directly from raw W lines in HOPDIAG 3.3 and 3.4,
    including exact slot-mod-8 cut start, last observed anchor reply, last transmitted
    anchor packet (last possible accepted control packet), all kept-channel opportunities,
    censored trials (no reply during cut), and RX recovery distance.
    """
    log_paths = [
        "f35bridge/hopdiag33/lab/bench-1217-v33/raw_20261217_123617.log",
        "f35bridge/hopdiag34/lab/bench-1217-v34/raw_20261217_144341.log",
    ]
    trials = []
    for lp in log_paths:
        log_name = lp.split("/")[-1]
        data = tf.extractfile(lp).read().decode("utf-8", errors="replace")
        sessions = []
        cur = None
        ident3 = None
        for ln in data.splitlines():
            s = ln.strip()
            if not s or s.startswith("#"):
                continue
            if " " in s[:30] and s[:4].isdigit():
                s = s.split(" ", 1)[1]
            s = s.rsplit("*", 1)[0]
            f = s.split(",")
            t = f[0]
            if t == "I" and len(f) >= 7 and f[3] == "ident3":
                ident3 = f"{f[4]} {f[5]} {f[6]}"
            elif t == "C" and len(f) >= 13:
                cur = {
                    "log": log_name,
                    "idx": len(sessions),
                    "mode": int(f[3]),
                    "ord": int(f[5]),
                    "comp": int(f[8]),
                    "id2": f[12],
                    "ident3": ident3,
                    "W": [],
                }
                sessions.append(cur)
            elif cur is not None and t == "W" and len(f) >= 20:
                cur["W"].append(f)

        for sess in sessions:
            if sess["mode"] != 9 or sess["comp"] != 1:
                continue
            cid = canonical_id(sess["log"], sess["id2"], sess["ident3"])
            if cid is None or cid not in RX_CYCLES:
                continue
            rx_cyc, exp_row, sel, v13_ord = RX_CYCLES[cid]
            tx_ord_name = ORD_MAP.get(sess["ord"], str(sess["ord"]))

            ch_cnt = collections.Counter()
            for w in sess["W"]:
                if "S" not in w[13] and w[4] in ("3", "4"):
                    chs = tuple(int(x) for x in w[11].split("/")[::2])
                    if len(set(chs)) == 4:
                        ch_cnt[chs] += 1
            if not ch_cnt:
                continue
            dom_ord = ch_cnt.most_common(1)[0][0]
            row_id = ROW_SETS.get(frozenset(dom_ord), -1)
            if row_id != exp_row:
                continue

            by_tr = collections.defaultdict(list)
            for w in sess["W"]:
                if w[4] in ("3", "4"):
                    by_tr[int(w[3])].append(w)

            for tr_n, ws in sorted(by_tr.items()):
                slots = []
                for w in ws:
                    chs = [int(x) for x in w[11].split("/")]
                    iv = w[13]
                    code = w[14]
                    st = int(w[4])
                    tdev = int(w[20]) if len(w) > 20 else 0
                    for pos in range(8):
                        slots.append((st, pos, chs[pos], iv[pos], code[pos], tdev))

                # Find exact first slot of S_MEAS (state == 4) and first suppressed slot ('S')
                meas_i = next((i for i, sl in enumerate(slots) if sl[0] == 4), None)
                cut_i = next((i for i, sl in enumerate(slots) if sl[3] == "S"), None)
                if cut_i is None or meas_i is None:
                    continue
                cut_end = cut_i
                for j in range(cut_i, len(slots)):
                    if slots[j][3] == "S":
                        cut_end = j

                # Pre-cut anchor (last 128 slots before S_MEAS)
                pre = slots[max(0, meas_i - 128):meas_i]
                ac = collections.Counter(sl[2] for sl in pre if sl[4] in ("e", "s"))
                if not ac:
                    continue
                init_anc = ac.most_common(1)[0][0]
                anc_pre_opps = sum(1 for sl in pre if sl[2] == init_anc)
                anc_pre_hits = sum(1 for sl in pre if sl[2] == init_anc and sl[4] in ("e", "s"))

                # Retained channel during cut
                kept_chs = [slots[j][2] for j in range(meas_i, cut_end + 1) if slots[j][3] != "S"]
                if not kept_chs:
                    continue
                kept = collections.Counter(kept_chs).most_common(1)[0][0]

                # Crucial distinction:
                # 1. Cut start slot in S_MEAS: ALWAYS meas_i (pos = slots[meas_i][1])!
                #    Note: if kept is at pos 0,1 then the first 'S' is at pos 2, EVEN THOUGH suppression window began at meas_i (pos 0)!
                meas_start_pos = slots[meas_i][1]
                first_s_pos = slots[cut_i][1]

                # 2. Last transmitted anchor packet BEFORE S_MEAS (last possible accepted anchor control packet!)
                last_anc_tx_i = None
                for j in range(meas_i - 1, -1, -1):
                    if slots[j][2] == init_anc and slots[j][3] != "S":
                        last_anc_tx_i = j
                        break

                # 3. Last observed telemetry reply on anchor BEFORE S_MEAS
                last_anc_rep_i = None
                for j in range(meas_i - 1, -1, -1):
                    if slots[j][2] == init_anc and slots[j][4] in ("e", "s"):
                        last_anc_rep_i = j
                        break

                # 4. All kept-channel TX opportunities during cut window [meas_i, cut_end]
                opp_indices = [j for j in range(meas_i, cut_end + 1) if slots[j][2] == kept and slots[j][3] != "S"]
                hit_indices = [j for j in opp_indices if slots[j][4] in ("e", "s")]
                censored = len(hit_indices) == 0
                first_opp_i = opp_indices[0] if opp_indices else None
                first_hit_i = hit_indices[0] if hit_indices else None

                # Position of anchor and kept in dom_ord (0, 1, 2, 3 -> slot pairs 0..1, 2..3, 4..5, 6..7)
                anc_idx_tx = dom_ord.index(init_anc)
                kept_idx_tx = dom_ord.index(kept)
                tx_pos = (kept_idx_tx - anc_idx_tx) % 4
                rx_step = (rx_cyc.index(kept) - rx_cyc.index(init_anc)) % 4

                # Pre-cut elapsed from last anchor TX to S_MEAS start (slot 0 of tour):
                # Since anchor is at slots (2*anc_idx_tx, 2*anc_idx_tx + 1) of the preceding tour,
                # last_anc_tx_i is at meas_i - (8 - (2*anc_idx_tx + 1)) = meas_i - (7 - 2*anc_idx_tx)!
                slots_last_anc_tx_to_meas = (meas_i - last_anc_tx_i) if last_anc_tx_i is not None else None
                slots_last_anc_rep_to_meas = (meas_i - last_anc_rep_i) if last_anc_rep_i is not None else None

                # First reply measured from THREE distinct time origins:
                # (A) From S_MEAS start (meas_i, pos=0) -- what HOPDIAG / CSV reported (when kept != dom_ord[0], cut_i == meas_i; when kept == dom_ord[0], cut_i == meas_i + 2!)
                # (B) From cut_i (first 'S' slot) -- exact legacy CSV definition
                # (C) From last_anc_tx_i (last POSSIBLE accepted anchor control packet!)
                # (D) From last_anc_rep_i (last OBSERVED anchor telemetry reply!)
                cut_len_slots = cut_end - meas_i + 1
                t_from_meas_ms = (first_hit_i - meas_i) * SLOT_MS if first_hit_i is not None else math.nan
                t_from_cut_ms = (first_hit_i - cut_i) * SLOT_MS if first_hit_i is not None else math.nan
                t_from_last_anc_tx_ms = (first_hit_i - last_anc_tx_i) * SLOT_MS if (first_hit_i is not None and last_anc_tx_i is not None) else math.nan
                t_from_last_anc_rep_ms = (first_hit_i - last_anc_rep_i) * SLOT_MS if (first_hit_i is not None and last_anc_rep_i is not None) else math.nan
                opp0_from_last_anc_tx_ms = (first_opp_i - last_anc_tx_i) * SLOT_MS if (first_opp_i is not None and last_anc_tx_i is not None) else math.nan
                excess_ms = (first_hit_i - first_opp_i) * SLOT_MS if (first_hit_i is not None and first_opp_i is not None) else math.nan

                kept_q = (len(hit_indices) / len(opp_indices)) if opp_indices else 0.0
                # Check if trial was touch-flagged (only relevant on 08 00 97)
                is_touch = (cid, tr_n, tx_ord_name) in touch_set

                trials.append({
                    "log": log_name,
                    "sess_idx": sess["idx"],
                    "cid": cid,
                    "row": row_id,
                    "sel": sel,
                    "v13_ord": v13_ord,
                    "tx_ord": tx_ord_name,
                    "tr_n": tr_n,
                    "init_anc": init_anc,
                    "kept": kept,
                    "is_anchor_kept": (kept == init_anc),
                    "anc_idx_tx": anc_idx_tx,
                    "kept_idx_tx": kept_idx_tx,
                    "tx_pos": tx_pos,
                    "rx_step": rx_step,
                    "meas_start_pos": meas_start_pos,
                    "first_s_pos": first_s_pos,
                    "slots_last_anc_tx_to_meas": slots_last_anc_tx_to_meas,
                    "slots_last_anc_rep_to_meas": slots_last_anc_rep_to_meas,
                    "opp0_from_last_anc_tx_ms": opp0_from_last_anc_tx_ms,
                    "t_from_meas_ms": t_from_meas_ms,
                    "t_from_cut_ms": t_from_cut_ms,
                    "t_from_last_anc_tx_ms": t_from_last_anc_tx_ms,
                    "t_from_last_anc_rep_ms": t_from_last_anc_rep_ms,
                    "excess_ms": excess_ms,
                    "censored": censored,
                    "cut_len_slots": cut_len_slots,
                    "kept_quality": kept_q,
                    "pre_anc_rate": anc_pre_hits / anc_pre_opps if anc_pre_opps else 0.0,
                    "n_opps": len(opp_indices),
                    "touch_flagged": is_touch,
                })
    return trials


def analyze_true_table_vs_table(tf: tarfile.TarFile, repo: pathlib.Path, trials: list[dict[str, Any]]) -> dict[str, Any]:
    """Find EVERY genuine identical-traversal repetition (TABLE vs TABLE, or same-order vs same-order)."""
    results = {}

    # 1. HOPDIAG 3.3: 08 00 97 repeated TABLE sessions (4 separate TABLE sessions!)
    t97 = collections.defaultdict(list)
    for t in trials:
        if t["cid"] == "08 00 97" and t["tx_ord"] == "TABLE" and not t["is_anchor_kept"] and not t["censored"]:
            t97[t["sess_idx"]].append(t)
    s97 = {}
    for sidx, rs in sorted(t97.items()):
        s97[str(sidx)] = {
            "n_nonanc": len(rs),
            "pre_anc_rate_mean_pct": round(100.0 * statistics.mean(r["pre_anc_rate"] for r in rs), 2),
            "t_from_meas_med_ms": round(statistics.median(r["t_from_meas_ms"] for r in rs), 1),
            "t_from_meas_mean_ms": round(statistics.mean(r["t_from_meas_ms"] for r in rs), 1),
            "t_from_last_anc_tx_med_ms": round(statistics.median(r["t_from_last_anc_tx_ms"] for r in rs), 1),
            "t_from_last_anc_tx_mean_ms": round(statistics.mean(r["t_from_last_anc_tx_ms"] for r in rs), 1),
            "steps_1_2_3": [sum(1 for r in rs if r["rx_step"] == k) for k in (1, 2, 3)],
        }
    results["hopdiag33_080097_TABLE_sessions"] = s97

    # 2. HOPDIAG 3.3: 08 00 B1 repeated TABLE sessions (2 TABLE sessions), plus repeated DESC (2) and ASC (2)
    for ord_name in ("TABLE", "DESC", "ASC"):
        tb1 = collections.defaultdict(list)
        for t in trials:
            if t["cid"] == "08 00 B1" and t["tx_ord"] == ord_name and not t["is_anchor_kept"] and not t["censored"]:
                tb1[t["sess_idx"]].append(t)
        sb1 = {}
        for sidx, rs in sorted(tb1.items()):
            sb1[str(sidx)] = {
                "n_nonanc": len(rs),
                "pre_anc_rate_mean_pct": round(100.0 * statistics.mean(r["pre_anc_rate"] for r in rs), 2),
                "t_from_meas_med_ms": round(statistics.median(r["t_from_meas_ms"] for r in rs), 1),
                "t_from_meas_mean_ms": round(statistics.mean(r["t_from_meas_ms"] for r in rs), 1),
                "t_from_last_anc_tx_med_ms": round(statistics.median(r["t_from_last_anc_tx_ms"] for r in rs), 1),
                "t_from_last_anc_tx_mean_ms": round(statistics.mean(r["t_from_last_anc_tx_ms"] for r in rs), 1),
                "steps_1_2_3": [sum(1 for r in rs if r["rx_step"] == k) for k in (1, 2, 3)],
            }
        results[f"hopdiag33_0800B1_{ord_name}_sessions"] = sb1

    # 3. Dec 15 A/B: V2B vs V3B (EXACT SAME Build B ASC order across two separate visits!)
    ab_csv = tf.extractfile("f35bridge/AB_pack/report/AB_session_runs.csv").read().decode("utf-8", errors="replace")
    ab_rows = list(csv.DictReader(io.StringIO(ab_csv)))
    by_req = collections.defaultdict(list)
    for r in ab_rows:
        by_req[r["request"]].append(r)
    v2b_v3b = {}
    for ph in ("p1-connect", "p2-preact", "p3-init", "p4-postact", "p5-sticks", "p6-powercycle"):
        r2 = [4.0 * float(r["response_pct"]) for r in by_req[f"AB-V2B-{ph}"]]
        r3 = [4.0 * float(r["response_pct"]) for r in by_req[f"AB-V3B-{ph}"]]
        v2b_v3b[ph] = {
            "n_v2b": len(r2), "mean_v2b_pct": round(statistics.mean(r2), 2),
            "n_v3b": len(r3), "mean_v3b_pct": round(statistics.mean(r3), 2),
            "diff_v3b_minus_v2b_pp": round(statistics.mean(r3) - statistics.mean(r2), 2),
        }
    results["dec15_V2B_vs_V3B_same_ASC"] = v2b_v3b

    # 4. Dec 17 f35cal 4: A1-current-c vs A2-current (EXACT SAME firmware, SAME TABLE O=1 order, 12 min apart!)
    r17_csv = repo / "research/F35_TIMING_CALIBRATION_20261217/analysis/output/runs_dec17.csv"
    a1_rep, a2_rep = [], []
    d1_v11, d1_v13 = [], []
    with r17_csv.open() as f:
        for r in csv.DictReader(f):
            if r["excluded"] != "no":
                continue
            anc_pct = 100.0 * int(r["replies"]) / (int(r["slots"]) / 4.0)
            if r["request"] == "A1-current-c":
                a1_rep.append(anc_pct)
            elif r["request"] == "A2-current":
                a2_rep.append(anc_pct)
            elif r["request"] == "D1-order-jump":
                if r["cond"] == "SW_V11":
                    d1_v11.append(anc_pct)
                else:
                    d1_v13.append(anc_pct)
    results["dec17_A1_vs_A2_same_TABLE"] = {
        "n_a1": len(a1_rep), "mean_a1_pct": round(statistics.mean(a1_rep), 2), "sd_a1_pp": round(statistics.stdev(a1_rep), 2),
        "n_a2": len(a2_rep), "mean_a2_pct": round(statistics.mean(a2_rep), 2), "sd_a2_pp": round(statistics.stdev(a2_rep), 2),
        "diff_a2_minus_a1_pp": round(statistics.mean(a2_rep) - statistics.mean(a1_rep), 2),
    }
    results["dec17_D1_within_arm_repeatability"] = {
        "SW_V11_runs_pct": [round(x, 2) for x in d1_v11],
        "SW_V11_sd_pp": round(statistics.stdev(d1_v11), 2),
        "SW_V13_runs_pct": [round(x, 2) for x in d1_v13],
        "SW_V13_sd_pp": round(statistics.stdev(d1_v13), 2),
    }
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze deterministic cut-phase bias, clustered sensitivity, and true negative controls.")
    script_dir = pathlib.Path(__file__).resolve().parent
    default_repo = script_dir.parents[2]
    parser.add_argument("--repo-root", type=pathlib.Path, default=default_repo)
    parser.add_argument("--output-dir", type=pathlib.Path, default=script_dir.parent)
    args = parser.parse_args()

    repo = args.repo_root.resolve()
    out_dir = args.output_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    tf = tarfile.open(repo / "research/F35_SGF22_FINAL_20261217/raw/f35bridge_tree_20261217.tar.xz", "r:xz")

    # Touch flags from results_97_confirm
    touch_set = set()
    p_touch = repo / "research/F35_SGF22_FINAL_20261217/records/results_97_confirm/ALL_trials_with_touch_flags.csv"
    with p_touch.open() as f:
        for r in csv.DictReader(f):
            if r.get("operator_touch", "").lower() not in ("", "false", "0"):
                cid = f"08 00 {r['ident']}" if len(r["ident"]) == 2 else r["ident"]
                touch_set.add((cid, int(r["trial"]), r["order"]))

    trials = extract_per_slot_trials(tf, touch_set)
    nonanc = [t for t in trials if not t["is_anchor_kept"]]
    censored_n = sum(1 for t in nonanc if t["censored"])
    clean = [t for t in nonanc if not t["censored"]]

    # 1. Verify exact cut-start phase determinism
    meas_pos_dist = dict(collections.Counter(t["meas_start_pos"] for t in trials))
    first_s_pos_dist = dict(collections.Counter(t["first_s_pos"] for t in trials))

    # 2. Check the EXACT geometric relationship between anc_idx_tx, kept_idx_tx, and time from last_anc_tx!
    # Crucially, compare V13 vs V11 across the 4 direct IDs under BOTH time origins:
    #   Origin 1: t_from_cut_ms (legacy HOPDIAG CSV origin: first 'S' slot)
    #   Origin 2: t_from_meas_ms (S_MEAS start, pos == 0)
    #   Origin 3: t_from_last_anc_tx_ms (last POSSIBLE accepted anchor control packet!)
    #   Origin 4: t_from_last_anc_rep_ms (last OBSERVED anchor telemetry reply!)
    direct_ids = [
        ("08 00 B1", "DESC"),
        ("08 00 8E", "ASC"),
        ("08 00 92", "ASC"),
        ("09 00 91", "ASC"),
    ]

    sens_rows = []

    def step_bal(sub: list[dict[str, Any]], key: str, fn=statistics.mean) -> float:
        vals = []
        for st in (1, 2, 3):
            vs = [r[key] for r in sub if r["rx_step"] == st and not math.isnan(r[key])]
            if vs:
                vals.append(fn(vs))
        return statistics.mean(vals) if vals else math.nan

    def add_sens(
        analysis_id: str,
        cluster_unit: str,
        origin_metric: str,
        filter_desc: str,
        v13_vals: list[float],
        v11_vals: list[float],
        paired: bool,
        v13_raw: list[float],
        v11_raw: list[float],
        note: str,
    ) -> None:
        est, lo, hi, p_sf = boot_diff_ci(v13_vals, v11_vals, paired=paired)
        if paired:
            diffs = [x - y for x, y in zip(v13_vals, v11_vals)]
            tm, tlo, thi = t_ci95(diffs)
        else:
            tm, tlo, thi = est, math.nan, math.nan
        sens_rows.append({
            "analysis_id": analysis_id,
            "cluster_unit": cluster_unit,
            "origin_metric": origin_metric,
            "filter": filter_desc,
            "n_clusters_v13": len(v13_vals),
            "n_clusters_v11": len(v11_vals),
            "n_trials_v13": len(v13_raw),
            "n_trials_v11": len(v11_raw),
            "v13_mean_ms": f"{statistics.mean(v13_vals):.2f}",
            "v11_mean_ms": f"{statistics.mean(v11_vals):.2f}",
            "diff_v13_minus_v11_ms": f"{est:+.2f}",
            "boot95_lo_ms": f"{lo:+.2f}" if not math.isnan(lo) else "",
            "boot95_hi_ms": f"{hi:+.2f}" if not math.isnan(hi) else "",
            "t95_lo_ms": f"{tlo:+.2f}" if not math.isnan(tlo) else "",
            "t95_hi_ms": f"{thi:+.2f}" if not math.isnan(thi) else "",
            "exact_signflip_or_perm_p": f"{p_sf:.4f}",
            "v13_med_ms": f"{quantile(v13_raw, 0.5):.1f}",
            "v11_med_ms": f"{quantile(v11_raw, 0.5):.1f}",
            "v13_p10_p90_ms": f"{quantile(v13_raw, 0.1):.1f} / {quantile(v13_raw, 0.9):.1f}",
            "v11_p10_p90_ms": f"{quantile(v11_raw, 0.1):.1f} / {quantile(v11_raw, 0.9):.1f}",
            "v13_p95_ms": f"{quantile(v13_raw, 0.95):.1f}",
            "v11_p95_ms": f"{quantile(v11_raw, 0.95):.1f}",
            "v13_rmst250_ms": f"{restricted_mean(v13_raw, 250.0):.1f}",
            "v11_rmst250_ms": f"{restricted_mean(v11_raw, 250.0):.1f}",
            "note": note,
        })

    # Run sensitivity across all 4 origins + outlier filters + median vs mean + session-level clustering!
    for origin_key, origin_label in [
        ("t_from_cut_ms", "From first suppressed slot (legacy CSV)"),
        ("t_from_meas_ms", "From S_MEAS start (slot pos=0)"),
        ("t_from_last_anc_tx_ms", "From LAST TX anchor packet (last possible control accept)"),
        ("t_from_last_anc_rep_ms", "From LAST observed anchor telemetry reply"),
        ("excess_ms", "Excess above first kept-channel TX opportunity"),
    ]:
        for filt_name, max_cap in [
            ("all_clean", None),
            ("excl_929ms_outlier", 500.0),
            ("excl_gt250ms_tail", 250.0),
        ]:
            v13_id_means, v11_id_means = [], []
            v13_id_meds, v11_id_meds = [], []
            v13_raw_all, v11_raw_all = [], []
            for cid, v13o in direct_ids:
                s13 = [t for t in clean if t["cid"] == cid and t["tx_ord"] == v13o and (max_cap is None or t["t_from_cut_ms"] <= max_cap)]
                s11 = [t for t in clean if t["cid"] == cid and t["tx_ord"] == "TABLE" and (max_cap is None or t["t_from_cut_ms"] <= max_cap)]
                v13_id_means.append(step_bal(s13, origin_key, statistics.mean))
                v11_id_means.append(step_bal(s11, origin_key, statistics.mean))
                v13_id_meds.append(step_bal(s13, origin_key, statistics.median))
                v11_id_meds.append(step_bal(s11, origin_key, statistics.median))
                v13_raw_all.extend(r[origin_key] for r in s13 if not math.isnan(r[origin_key]))
                v11_raw_all.extend(r[origin_key] for r in s11 if not math.isnan(r[origin_key]))

            add_sens(
                f"ID_CLUSTER_MEAN_{origin_key}_{filt_name}",
                "identity_paired (n=4)",
                origin_label,
                filt_name,
                v13_id_means, v11_id_means, True, v13_raw_all, v11_raw_all,
                "Step-balanced mean per ID; n=4 min two-sided sign-flip p = 0.125"
            )
            if filt_name == "all_clean":
                add_sens(
                    f"ID_CLUSTER_MEDIAN_{origin_key}_{filt_name}",
                    "identity_paired (n=4)",
                    origin_label,
                    "all_clean_step_medians",
                    v13_id_meds, v11_id_meds, True, v13_raw_all, v11_raw_all,
                    "Step-balanced median per ID (robust to upper-tail outliers)"
                )

    # Also session-level clustering (5 V13 sessions vs 5 V11 sessions across the 4 direct IDs)
    v13_sess_vals, v11_sess_vals = [], []
    v13_sess_tx_vals, v11_sess_tx_vals = [], []
    for cid, v13o in direct_ids:
        for ord_name, dst_cut, dst_tx in [(v13o, v13_sess_vals, v13_sess_tx_vals), ("TABLE", v11_sess_vals, v11_sess_tx_vals)]:
            by_s = collections.defaultdict(list)
            for t in clean:
                if t["cid"] == cid and t["tx_ord"] == ord_name:
                    by_s[(t["log"], t["sess_idx"])].append(t)
            for _, rs in sorted(by_s.items()):
                dst_cut.append(step_bal(rs, "t_from_cut_ms", statistics.mean))
                dst_tx.append(step_bal(rs, "t_from_last_anc_tx_ms", statistics.mean))
    v13_all_cut = [t["t_from_cut_ms"] for cid, v13o in direct_ids for t in clean if t["cid"] == cid and t["tx_ord"] == v13o]
    v11_all_cut = [t["t_from_cut_ms"] for cid, _ in direct_ids for t in clean if t["cid"] == cid and t["tx_ord"] == "TABLE"]
    v13_all_tx = [t["t_from_last_anc_tx_ms"] for cid, v13o in direct_ids for t in clean if t["cid"] == cid and t["tx_ord"] == v13o]
    v11_all_tx = [t["t_from_last_anc_tx_ms"] for cid, _ in direct_ids for t in clean if t["cid"] == cid and t["tx_ord"] == "TABLE"]

    add_sens(
        "SESSION_CLUSTER_t_from_cut_ms", "session_unpaired (5 vs 5)",
        "From first suppressed slot (legacy CSV)", "all_clean",
        v13_sess_vals, v11_sess_vals, False, v13_all_cut, v11_all_cut,
        "Independent sessions across 4 direct IDs (B1 has 2 sessions/arm)"
    )
    add_sens(
        "SESSION_CLUSTER_t_from_last_anc_tx_ms", "session_unpaired (5 vs 5)",
        "From LAST TX anchor packet (last possible control accept)", "all_clean",
        v13_sess_tx_vals, v11_sess_tx_vals, False, v13_all_tx, v11_all_tx,
        "Independent sessions re-indexed to last transmitted anchor packet"
    )

    # Also check matched-opportunity subset: compare V13 vs V11 ONLY when opp0_from_last_anc_tx_ms is matched!
    # Specifically examine (rx_step, tx_pos) under BOTH t_from_cut_ms AND t_from_last_anc_tx_ms!
    phase_reindexed = {}
    for st in (1, 2, 3):
        for tp in (1, 2, 3):
            sub = [t for t in clean if t["rx_step"] == st and t["tx_pos"] == tp]
            if sub:
                phase_reindexed[f"rx{st}_tx{tp}"] = {
                    "n": len(sub),
                    "opp0_from_last_anc_tx_med_ms": round(statistics.median(t["opp0_from_last_anc_tx_ms"] for t in sub), 2),
                    "t_from_cut_med_ms": round(statistics.median(t["t_from_cut_ms"] for t in sub), 2),
                    "t_from_cut_mean_ms": round(statistics.mean(t["t_from_cut_ms"] for t in sub), 2),
                    "t_from_last_anc_tx_med_ms": round(statistics.median(t["t_from_last_anc_tx_ms"] for t in sub), 2),
                    "t_from_last_anc_tx_mean_ms": round(statistics.mean(t["t_from_last_anc_tx_ms"] for t in sub), 2),
                    "t_from_last_anc_rep_med_ms": round(statistics.median(t["t_from_last_anc_rep_ms"] for t in sub), 2),
                }

    # Check exact distribution of slots_last_anc_tx_to_meas for V13 vs V11!
    v13_pre_lag = [t["slots_last_anc_tx_to_meas"] * SLOT_MS for cid, v13o in direct_ids for t in clean if t["cid"] == cid and t["tx_ord"] == v13o]
    v11_pre_lag = [t["slots_last_anc_tx_to_meas"] * SLOT_MS for cid, _ in direct_ids for t in clean if t["cid"] == cid and t["tx_ord"] == "TABLE"]

    # Check incomplete transition coverage (12 ordered (init_anc, kept) non-anchor pairs per identity)
    coverage = {}
    for cid, v13o in direct_ids:
        c13 = set((t["init_anc"], t["kept"]) for t in clean if t["cid"] == cid and t["tx_ord"] == v13o)
        c11 = set((t["init_anc"], t["kept"]) for t in clean if t["cid"] == cid and t["tx_ord"] == "TABLE")
        coverage[cid] = {"v13_transitions_of_12": len(c13), "v11_transitions_of_12": len(c11), "overlap": len(c13 & c11)}

    # Write CSV
    csv_out = out_dir / "RECOVERY_EFFECT_SENSITIVITY.csv"
    with csv_out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(sens_rows[0].keys()))
        w.writeheader()
        w.writerows(sens_rows)

    # True TABLE-vs-TABLE negative controls
    neg_ctrl = analyze_true_table_vs_table(tf, repo, trials)

    summary = {
        "total_trials_parsed": len(trials),
        "non_anchor_trials": len(nonanc),
        "censored_non_anchor_trials": censored_n,
        "clean_non_anchor_trials": len(clean),
        "meas_start_pos_distribution": meas_pos_dist,
        "first_s_pos_distribution": first_s_pos_dist,
        "pre_cut_lag_from_last_anc_tx_ms": {
            "v13_mean": round(statistics.mean(v13_pre_lag), 2),
            "v11_mean": round(statistics.mean(v11_pre_lag), 2),
        },
        "transition_coverage_4_direct_ids": coverage,
        "phase_reindexed_grid": phase_reindexed,
        "true_identical_traversal_controls": neg_ctrl,
    }
    with (out_dir / "phase_bias_audit_summary.json").open("w") as f:
        json.dump(summary, f, indent=2)

    print(f"Parsed {len(trials)} retain-one trials ({len(nonanc)} non-anchor, {censored_n} censored).")
    print(f"S_MEAS start slot mod 8 distribution: {meas_pos_dist}")
    print(f"First 'S' slot mod 8 distribution: {first_s_pos_dist}")
    print(f"Pre-cut lag (last anchor TX -> S_MEAS): V13 mean={statistics.mean(v13_pre_lag):.2f} ms, V11 mean={statistics.mean(v11_pre_lag):.2f} ms")
    print("\n=== RECOVERY_EFFECT_SENSITIVITY.csv (key rows) ===")
    for r in sens_rows:
        print(f"  {r['analysis_id']:48s} | diff={r['diff_v13_minus_v11_ms']:>7s} ms boot=[{r['boot95_lo_ms']:>6s},{r['boot95_hi_ms']:>6s}] t95=[{r['t95_lo_ms']:>6s},{r['t95_hi_ms']:>6s}] p={r['exact_signflip_or_perm_p']} | med {r['v13_med_ms']} vs {r['v11_med_ms']}")
    print("\n=== PHASE REINDEXED GRID (t_from_last_anc_tx_ms vs t_from_cut_ms) ===")
    for k, v in sorted(phase_reindexed.items()):
        print(f"  {k}: n={v['n']:2d} opp0_ancTx={v['opp0_from_last_anc_tx_med_ms']:5.1f}ms | cut_med={v['t_from_cut_med_ms']:5.1f}ms mean={v['t_from_cut_mean_ms']:5.1f}ms | ancTx_med={v['t_from_last_anc_tx_med_ms']:5.1f}ms mean={v['t_from_last_anc_tx_mean_ms']:5.1f}ms")
    print("\n=== TRUE IDENTICAL-TRAVERSAL CONTROLS ===")
    print(json.dumps(neg_ctrl, indent=2))


if __name__ == "__main__":
    main()
