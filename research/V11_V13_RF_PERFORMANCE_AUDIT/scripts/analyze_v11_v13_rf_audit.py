#!/usr/bin/env python3
"""
Independent, adversarial RF performance audit: SAYZON F35 / SGF22 V11 vs V13.

Reconstructs link-quality, burst-loss, outage, anchor-migration, PID-continuity,
and retain-one recovery metrics directly from committed raw logs in RC-Protocol-Lab,
with zero external workspace dependencies.

Outputs (written to --output-dir, default = parent of scripts/):
  - DATASET_INVENTORY.csv
  - PAIRED_TRAVERSAL_COMPARISONS.csv
  - audit_metrics_summary.json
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
import re
import statistics
import tarfile
from typing import Any

# ----------------------------- Statistical helpers -----------------------------

def erf_cdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def normal_two_sided_p(z: float) -> float:
    return max(0.0, min(1.0, 2.0 * (1.0 - erf_cdf(abs(z)))))


def bootstrap_diff_ci(
    a: list[float],
    b: list[float],
    paired: bool = False,
    n_boot: int = 5000,
    seed: int = 20261217,
) -> tuple[float, float, float, float]:
    """Return (diff_mean_a_minus_b, ci_lo, ci_hi, two_sided_perm_or_boot_p)."""
    rng = random.Random(seed)
    if paired:
        assert len(a) == len(b)
        diffs = [x - y for x, y in zip(a, b)]
        n = len(diffs)
        if n == 0:
            return (math.nan, math.nan, math.nan, math.nan)
        est = statistics.mean(diffs)
        if n == 1:
            return (est, math.nan, math.nan, 1.0)
        boots = []
        for _ in range(n_boot):
            samp = [diffs[rng.randrange(n)] for _ in range(n)]
            boots.append(statistics.mean(samp))
        boots.sort()
        ci_lo = boots[int(0.025 * n_boot)]
        ci_hi = boots[int(0.975 * n_boot)]
        # Exact sign-flip permutation p-value for small n <= 16, else Monte Carlo
        if n <= 14:
            ge = 0
            total = 1 << n
            for mask in range(total):
                s = 0.0
                for i in range(n):
                    s += diffs[i] if (mask & (1 << i)) else -diffs[i]
                if abs(s / n) >= abs(est) - 1e-12:
                    ge += 1
            pval = ge / total
        else:
            ge = 0
            for _ in range(n_boot):
                s = sum(d if rng.getrandbits(1) else -d for d in diffs) / n
                if abs(s) >= abs(est) - 1e-12:
                    ge += 1
            pval = (ge + 1) / (n_boot + 1)
        return (est, ci_lo, ci_hi, pval)
    else:
        na, nb = len(a), len(b)
        if na == 0 or nb == 0:
            return (math.nan, math.nan, math.nan, math.nan)
        est = statistics.mean(a) - statistics.mean(b)
        if na < 2 or nb < 2:
            return (est, math.nan, math.nan, 1.0)
        boots = []
        for _ in range(n_boot):
            sa = [a[rng.randrange(na)] for _ in range(na)]
            sb = [b[rng.randrange(nb)] for _ in range(nb)]
            boots.append(statistics.mean(sa) - statistics.mean(sb))
        boots.sort()
        ci_lo = boots[int(0.025 * n_boot)]
        ci_hi = boots[int(0.975 * n_boot)]
        # Permutation test
        comb = list(a) + list(b)
        ge = 0
        for _ in range(n_boot):
            rng.shuffle(comb)
            d = statistics.mean(comb[:na]) - statistics.mean(comb[na:])
            if abs(d) >= abs(est) - 1e-12:
                ge += 1
        pval = (ge + 1) / (n_boot + 1)
        return (est, ci_lo, ci_hi, pval)


def tost_equivalence(
    ci_lo: float, ci_hi: float, margin: float
) -> tuple[str, str]:
    """90% CI would be standard for alpha=0.05 TOST; using 95% CI is conservative
    (alpha=0.025 per tail). We check both whether 95% CI lies strictly inside
    [-margin, +margin] and whether 0 lies inside the CI."""
    if math.isnan(ci_lo) or math.isnan(ci_hi):
        return ("NOT_TESTABLE", "Insufficient independent blocks/units for CI")
    if ci_lo > -margin and ci_hi < margin:
        return ("EQUIVALENT", f"95% CI [{ci_lo:+.2f}, {ci_hi:+.2f}] inside +/-{margin}")
    if ci_lo > 0 or ci_hi < 0:
        return ("DIFFERENCE_DETECTED", f"95% CI [{ci_lo:+.2f}, {ci_hi:+.2f}] excludes 0")
    return ("INCONCLUSIVE_NOT_EQUIVALENT", f"95% CI [{ci_lo:+.2f}, {ci_hi:+.2f}] spans 0 and exceeds +/-{margin}")


def holm_bonferroni(pvals: list[float]) -> list[float]:
    n = len(pvals)
    indexed = sorted(
        [(p if not math.isnan(p) else 1.0, i) for i, p in enumerate(pvals)]
    )
    adj = [1.0] * n
    running_max = 0.0
    for rank, (p, idx) in enumerate(indexed):
        val = min(1.0, p * (n - rank))
        running_max = max(running_max, val)
        adj[idx] = running_max
    return adj


def bh_fdr(pvals: list[float]) -> list[float]:
    n = len(pvals)
    indexed = sorted(
        [(p if not math.isnan(p) else 1.0, i) for i, p in enumerate(pvals)]
    )
    adj = [1.0] * n
    running_min = 1.0
    for rank in range(n - 1, -1, -1):
        p, idx = indexed[rank]
        val = min(1.0, p * n / (rank + 1))
        running_min = min(running_min, val)
        adj[idx] = running_min
    return adj


# ----------------------------- Constants & maps --------------------------------

ROW_SETS = {
    frozenset([12, 27, 42, 57]): 0,
    frozenset([15, 30, 45, 61]): 1,
    frozenset([18, 33, 49, 65]): 2,
    frozenset([21, 36, 52, 68]): 3,
    frozenset([24, 39, 55, 71]): 4,
}

ORD_MAP = {0: "ASC", 2: "TABLE", 5: "DESC"}

# Verified RX recovery cycles from mod-4 rule (sum & 3):
# 0 -> TABLE (1324), 1 -> DESC (1432), 2 -> ASC (1234), 3 -> REV (1423)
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


def canonical_id_for_log(log_name: str, id2: str, ident3: str | None) -> str | None:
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


# ----------------------------- Raw log parsers ---------------------------------

def parse_d1_order_jump(repo: pathlib.Path) -> dict[str, Any]:
    """Parse Dec 17 f35cal 4 r3 D1-order-jump (4 interleaved pairs V13 DESC vs V11 TABLE)."""
    log_p = repo / "research/F35_TIMING_CALIBRATION_20261217/data/dec17_f35cal4/results/D1-order-jump/serial_raw.log"
    runs_csv = repo / "research/F35_TIMING_CALIBRATION_20261217/analysis/output/runs_dec17.csv"
    runs = []
    with runs_csv.open() as f:
        for r in csv.DictReader(f):
            if r["request"] == "D1-order-jump":
                runs.append(r)

    # Also parse @P0..@P7 and @R5 from serial_raw.log if present
    raw_runs = []
    if log_p.exists():
        cur = None
        for ln in log_p.read_text(errors="replace").splitlines():
            if "@R0 " in ln:
                cur = {"r0": ln, "P": {}}
                raw_runs.append(cur)
            elif cur is not None:
                if "@R5 " in ln:
                    cur["r5"] = ln
                m = re.search(r"@P(\d)\s+ch=(\d+)\s+sch=(\d+)\s+win=(\d+)\s+E=(\d+)\s+S=(\d+)\s+bad=(\d+)", ln)
                if m:
                    cur["P"][int(m.group(1))] = {
                        "ch": int(m.group(2)),
                        "sch": int(m.group(3)),
                        "win": int(m.group(4)),
                        "E": int(m.group(5)),
                        "S": int(m.group(6)),
                        "bad": int(m.group(7)),
                    }

    v13_anc = []
    v11_anc = []
    v13_s = []
    v11_s = []
    v13_p1 = []
    v13_p2 = []
    v11_p1 = []
    v11_p2 = []
    v13_bad = 0
    v11_bad = 0
    per_run_detail = []

    for idx, r in enumerate(runs):
        slots = int(r["slots"])
        replies = int(r["replies"])
        anc_pct = 100.0 * replies / (slots / 4.0)
        cond = r["cond"]
        detail = {
            "run": int(r["run"]),
            "cond": cond,
            "O": r["O"],
            "slots": slots,
            "replies": replies,
            "overall_pct": 100.0 * replies / slots,
            "anc_pct": anc_pct,
            "timeouts": int(r["timeouts"]),
        }
        if idx < len(raw_runs) and raw_runs[idx]["P"]:
            P = raw_runs[idx]["P"]
            # Find anchor channel pair (even, odd)
            pair_hits = []
            for p_even in (0, 2, 4, 6):
                if p_even in P and (p_even + 1) in P:
                    e1, s1, b1 = P[p_even]["E"], P[p_even]["S"], P[p_even]["bad"]
                    e2, s2, b2 = P[p_even + 1]["E"], P[p_even + 1]["S"], P[p_even + 1]["bad"]
                    pair_hits.append((e1 + s1 + e2 + s2, p_even, P[p_even]["ch"], e1, s1, b1, P[p_even]["win"], e2, s2, b2, P[p_even + 1]["win"]))
            pair_hits.sort(reverse=True)
            top = pair_hits[0]
            tot_e = sum(P[k]["E"] for k in P)
            tot_s = sum(P[k]["S"] for k in P)
            tot_b = sum(P[k]["bad"] for k in P)
            non_anc = (tot_e + tot_s) - top[0]
            p1_pct = 100.0 * (top[3] + top[4]) / top[6] if top[6] else 0.0
            p2_pct = 100.0 * (top[7] + top[8]) / top[10] if top[10] else 0.0
            s_pct = 100.0 * tot_s / (tot_e + tot_s) if (tot_e + tot_s) else 0.0
            detail.update({
                "anchor_ch": top[2],
                "non_anc_replies": non_anc,
                "s_share_pct": s_pct,
                "p1_pct": p1_pct,
                "p2_pct": p2_pct,
                "bad": tot_b,
            })
            if cond == "SW_V13":
                v13_s.append(s_pct)
                v13_p1.append(p1_pct)
                v13_p2.append(p2_pct)
                v13_bad += tot_b
            else:
                v11_s.append(s_pct)
                v11_p1.append(p1_pct)
                v11_p2.append(p2_pct)
                v11_bad += tot_b

        if cond == "SW_V13":
            v13_anc.append(anc_pct)
        else:
            v11_anc.append(anc_pct)
        per_run_detail.append(detail)

    return {
        "runs": per_run_detail,
        "v13_anc": v13_anc,
        "v11_anc": v11_anc,
        "v13_s": v13_s,
        "v11_s": v11_s,
        "v13_p1": v13_p1,
        "v13_p2": v13_p2,
        "v11_p1": v11_p1,
        "v11_p2": v11_p2,
        "v13_bad": v13_bad,
        "v11_bad": v11_bad,
    }


def parse_dec15_ab(tf: tarfile.TarFile) -> dict[str, Any]:
    """Parse Dec 15 A/B bridge session (Build A TABLE vs Build B ASC, row 3, id ...B4)."""
    ab_csv = tf.extractfile("f35bridge/AB_pack/report/AB_session_runs.csv").read().decode("utf-8", errors="replace")
    rows = list(csv.DictReader(io.StringIO(ab_csv)))
    # Also parse raw serial_raw.log for pkt1 vs pkt2 on anchor pair
    by_req = collections.defaultdict(list)
    for r in rows:
        by_req[r["request"]].append(r)

    phase_map = {
        "p2_preact_rest": (["AB-V1A-p2-preact"], ["AB-V2B-p2-preact", "AB-V3B-p2-preact"]),
        "p4_postact_rest": (["AB-V1A-p4-postact"], ["AB-V2B-p4-postact", "AB-V3B-p4-postact"]),
        "p5_sticks_active": (["AB-V1A-p5r-sticks"], ["AB-V2B-p5-sticks", "AB-V3B-p5-sticks"]),
        "p3_init_10runs": (["AB-V1A-p3-init"], ["AB-V2B-p3-init", "AB-V3B-p3-init"]),
        "p1_connect_valid": (["AB-V1A-p1r2-connect"], ["AB-V2B-p1-connect", "AB-V3B-p1-connect"]),
        "p6_powercycle_valid": (["AB-V1A-p6r-powercycle"], ["AB-V2B-p6-powercycle", "AB-V3B-p6-powercycle"]),
    }

    phases = {}
    for pname, (reqs_a, reqs_b) in phase_map.items():
        ra = [r for rq in reqs_a for r in by_req[rq]]
        rb = [r for rq in reqs_b for r in by_req[rq]]
        anc_a = [4.0 * float(r["response_pct"]) for r in ra]
        anc_b = [4.0 * float(r["response_pct"]) for r in rb]
        # Exclude zero-reply runs for connected-only sensitivity
        anc_a_nz = [x for x in anc_a if x > 0]
        anc_b_nz = [x for x in anc_b if x > 0]
        s_a = [100.0 * int(r["status"]) / int(r["valid"]) for r in ra if int(r["valid"]) > 0]
        s_b = [100.0 * int(r["status"]) / int(r["valid"]) for r in rb if int(r["valid"]) > 0]
        bad_a = sum(int(r["crc_bad"]) for r in ra)
        bad_b = sum(int(r["crc_bad"]) for r in rb)
        out_a = sum(int(r["valid_outside_pair"]) for r in ra)
        out_b = sum(int(r["valid_outside_pair"]) for r in rb)
        tx_a = [float(r["tx_done_mean_us"]) for r in ra]
        tx_b = [float(r["tx_done_mean_us"]) for r in rb]
        phases[pname] = {
            "n_a": len(ra),
            "n_b": len(rb),
            "anc_a": anc_a,
            "anc_b": anc_b,
            "anc_a_nz": anc_a_nz,
            "anc_b_nz": anc_b_nz,
            "s_a": s_a,
            "s_b": s_b,
            "bad_a": bad_a,
            "bad_b": bad_b,
            "out_a": out_a,
            "out_b": out_b,
            "tx_a_mean": statistics.mean(tx_a),
            "tx_b_mean": statistics.mean(tx_b),
            "zero_runs_a": sum(1 for x in anc_a if x == 0),
            "zero_runs_b": sum(1 for x in anc_b if x == 0),
        }

    # Verify pkt1 vs pkt2 on anchor pair across all valid non-zero runs using valid_by_position
    p1_a, p2_a, p1_b, p2_b = [], [], [], []
    for r in rows:
        if int(r["valid"]) == 0:
            continue
        # valid_by_position is like "0:0 1:0 2:1074 3:1060 4:0 5:0 6:0 7:0" or comma/slash
        nums = [int(x) for x in re.findall(r"\d+", r["valid_by_position"])]
        # Format in AB_session_runs.csv: check if 8 ints or pairs
        if len(nums) == 8:
            pos_v = nums
        elif len(nums) == 16:
            pos_v = [nums[2 * i + 1] for i in range(8)]
        else:
            continue
        best_pair = max((0, 2, 4, 6), key=lambda k: pos_v[k] + pos_v[k + 1])
        denom = int(r["windows"]) / 8.0
        if denom <= 0:
            continue
        if r["build"] == "A":
            p1_a.append(100.0 * pos_v[best_pair] / denom)
            p2_a.append(100.0 * pos_v[best_pair + 1] / denom)
        else:
            p1_b.append(100.0 * pos_v[best_pair] / denom)
            p2_b.append(100.0 * pos_v[best_pair + 1] / denom)

    return {
        "total_runs": len(rows),
        "phases": phases,
        "pkt1_vs_pkt2": {
            "A_p1_mean": statistics.mean(p1_a) if p1_a else math.nan,
            "A_p2_mean": statistics.mean(p2_a) if p2_a else math.nan,
            "B_p1_mean": statistics.mean(p1_b) if p1_b else math.nan,
            "B_p2_mean": statistics.mean(p2_b) if p2_b else math.nan,
        },
    }


def parse_hopdiag_raw_sessions(tf: tarfile.TarFile) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """
    Parse raw W/T/O/D records from HOPDIAG 3.3 (raw_20261217_123617.log) and
    HOPDIAG 3.4 (raw_20261217_144341.log) for all 8 multi-order identities.
    Returns:
      - ss_windows: list of trial-level steady-state pre-cut windows
      - ret_trials: list of trial-level retain-one recovery trials (non-anchor kept)
    """
    log_paths = [
        "f35bridge/hopdiag33/lab/bench-1217-v33/raw_20261217_123617.log",
        "f35bridge/hopdiag34/lab/bench-1217-v34/raw_20261217_144341.log",
    ]
    ss_windows = []
    ret_trials = []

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
                    "O": [],
                    "T": [],
                }
                sessions.append(cur)
            elif cur is not None:
                if t == "W" and len(f) >= 20:
                    cur["W"].append(f)
                elif t == "O":
                    cur["O"].append(f)
                elif t == "T":
                    cur["T"].append(f)

        for sess in sessions:
            if sess["mode"] != 9 or sess["comp"] != 1:
                continue
            cid = canonical_id_for_log(sess["log"], sess["id2"], sess["ident3"])
            if cid is None or cid not in RX_CYCLES:
                continue
            rx_cyc, exp_row, sel, v13_ord = RX_CYCLES[cid]
            tx_ord_name = ORD_MAP.get(sess["ord"], str(sess["ord"]))

            # Dominant 4-ch order in state 3/4 unsuppressed tours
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

            # Group W by trial number (f[3])
            by_tr = collections.defaultdict(list)
            for w in sess["W"]:
                if w[4] in ("3", "4"):
                    by_tr[int(w[3])].append(w)

            # Session-level timing overruns count from O records
            sess_ovrs = len(sess["O"])

            for tr_n, ws in sorted(by_tr.items()):
                # Flatten to slots for exact retain-one + pre-cut steady-state analysis
                slots = []
                pre_tours = []
                seen_cut = False
                for w in ws:
                    chs = [int(x) for x in w[11].split("/")]
                    iv = w[13]
                    code = w[14]
                    rpid = w[15]
                    st = int(w[4])
                    tdev = int(w[20]) if len(w) > 20 else 0
                    if "S" in iv:
                        seen_cut = True
                    elif not seen_cut and tuple(chs[::2]) == dom_ord:
                        pre_tours.append(w)
                    for i in range(8):
                        slots.append((st, chs[i], iv[i], code[i], rpid[i], tdev))

                # --- (a) Pre-cut steady-state window ---
                if len(pre_tours) >= 16:
                    c_hits = collections.Counter()
                    tot_hits = 0
                    tot_slots = len(pre_tours) * 8
                    e_cnt = s_cnt = bad_cnt = tx_to = 0
                    tdevs = []
                    for w in pre_tours:
                        chs = [int(x) for x in w[11].split("/")]
                        iv = w[13]
                        code = w[14]
                        tdevs.append(int(w[20]) if len(w) > 20 else 0)
                        for i in range(8):
                            if iv[i] == "T":
                                tx_to += 1
                            if code[i] in ("e", "s"):
                                c_hits[chs[i]] += 1
                                tot_hits += 1
                                if code[i] == "e":
                                    e_cnt += 1
                                else:
                                    s_cnt += 1
                            elif code[i] in ("b", "c"):
                                bad_cnt += 1
                    if c_hits:
                        anc, anc_hits = c_hits.most_common(1)[0]
                        anc_opps = p1_n = p1_h = p2_n = p2_h = 0
                        consec = max_consec = 0
                        outages = []
                        pid_pairs = pid_ok = 0
                        last_pid = None
                        tour_ancs = []
                        for w in pre_tours:
                            chs = [int(x) for x in w[11].split("/")]
                            code = w[14]
                            rpid = w[15]
                            t_chs = [chs[i] for i in range(8) if code[i] in ("e", "s")]
                            if t_chs:
                                tour_ancs.append(collections.Counter(t_chs).most_common(1)[0][0])
                            for i in range(8):
                                if chs[i] == anc:
                                    anc_opps += 1
                                    hit = code[i] in ("e", "s")
                                    if i % 2 == 0:
                                        p1_n += 1
                                        if hit:
                                            p1_h += 1
                                    else:
                                        p2_n += 1
                                        if hit:
                                            p2_h += 1
                                    if hit:
                                        if consec > 0:
                                            outages.append(consec)
                                            consec = 0
                                        if rpid[i].isdigit():
                                            p = int(rpid[i])
                                            if last_pid is not None:
                                                pid_pairs += 1
                                                if (p - last_pid) % 4 == 1:
                                                    pid_ok += 1
                                            last_pid = p
                                    else:
                                        consec += 1
                                        if consec > max_consec:
                                            max_consec = consec
                                        last_pid = None
                        if consec > 0:
                            outages.append(consec)
                        migs = 0
                        if tour_ancs:
                            ca = tour_ancs[0]
                            for k in range(1, len(tour_ancs) - 1):
                                if tour_ancs[k] != ca and tour_ancs[k + 1] == tour_ancs[k]:
                                    migs += 1
                                    ca = tour_ancs[k]
                        ss_windows.append({
                            "log": log_name,
                            "sess_idx": sess["idx"],
                            "cid": cid,
                            "row": row_id,
                            "sel": sel,
                            "v13_ord": v13_ord,
                            "tx_ord": tx_ord_name,
                            "tr_n": tr_n,
                            "n_tours": len(pre_tours),
                            "anc": anc,
                            "overall_pct": 100.0 * tot_hits / tot_slots,
                            "anc_pct": 100.0 * anc_hits / anc_opps if anc_opps else 0.0,
                            "non_anc_hits": tot_hits - anc_hits,
                            "s_share_pct": 100.0 * s_cnt / tot_hits if tot_hits else 0.0,
                            "bad": bad_cnt,
                            "tx_to": tx_to,
                            "p1_pct": 100.0 * p1_h / p1_n if p1_n else 0.0,
                            "p2_pct": 100.0 * p2_h / p2_n if p2_n else 0.0,
                            "max_consec_miss": max_consec,
                            "outages_ge4": sum(1 for x in outages if x >= 4),
                            "outages_ge8": sum(1 for x in outages if x >= 8),
                            "pid_ok_pct": 100.0 * pid_ok / pid_pairs if pid_pairs else math.nan,
                            "migs": migs,
                            "sess_ovrs": sess_ovrs,
                        })

                # --- (b) Retain-one recovery trial ---
                cut_i = next((i for i, sl in enumerate(slots) if sl[2] == "S"), None)
                if cut_i is None:
                    continue
                cut_end = cut_i
                for j in range(cut_i, len(slots)):
                    if slots[j][2] == "S":
                        cut_end = j
                pre = slots[max(0, cut_i - 128):cut_i]
                ac = collections.Counter(sl[1] for sl in pre if sl[3] in ("e", "s"))
                if not ac:
                    continue
                init_anc = ac.most_common(1)[0][0]
                kept_chs = [slots[j][1] for j in range(cut_i, cut_end + 1) if slots[j][2] != "S"]
                if not kept_chs:
                    continue
                kept = collections.Counter(kept_chs).most_common(1)[0][0]
                if kept == init_anc:
                    continue  # only non-anchor forced recovery

                first_opp = next(
                    (j - cut_i for j in range(cut_i, cut_end + 1) if slots[j][1] == kept and slots[j][2] != "S"),
                    None,
                )
                first_rep = next(
                    (j - cut_i for j in range(cut_i, cut_end + 1) if slots[j][1] == kept and slots[j][3] in ("e", "s")),
                    None,
                )
                if first_opp is None or first_rep is None:
                    continue

                # Kept quality & longest outage during cut
                kept_opps = 0
                kept_hits = 0
                miss_before = 0
                seen_first = False
                cur_out = max_out_slots = 0
                for j in range(cut_i, cut_end + 1):
                    if slots[j][1] == kept and slots[j][2] != "S":
                        kept_opps += 1
                        if slots[j][3] in ("e", "s"):
                            kept_hits += 1
                            seen_first = True
                        elif not seen_first:
                            miss_before += 1
                    if slots[j][3] in ("e", "s"):
                        cur_out = 0
                    else:
                        cur_out += 1
                        if cur_out > max_out_slots:
                            max_out_slots = cur_out

                # Post-cut resume first reply
                resume_slots = None
                for j in range(cut_end + 1, len(slots)):
                    if slots[j][3] in ("e", "s"):
                        resume_slots = j - (cut_end + 1)
                        break

                rx_step = (rx_cyc.index(kept) - rx_cyc.index(init_anc)) % 4
                tx_pos = (dom_ord.index(kept) - dom_ord.index(init_anc)) % 4
                ret_trials.append({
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
                    "rx_step": rx_step,
                    "tx_pos": tx_pos,
                    "matched_tx_rx": (tx_ord_name == v13_ord),
                    "first_opp_ms": first_opp * 3.97,
                    "first_reply_ms": first_rep * 3.97,
                    "excess_ms": (first_rep - first_opp) * 3.97,
                    "missed_before": miss_before,
                    "kept_quality_pct": 100.0 * kept_hits / kept_opps if kept_opps else 0.0,
                    "longest_outage_slots": max_out_slots,
                    "longest_outage_ms": max_out_slots * 3.97,
                    "resume_ms": resume_slots * 3.97 if resume_slots is not None else math.nan,
                })

    return ss_windows, ret_trials


# ----------------------------- Main pipeline -----------------------------------

def build_dataset_inventory(repo: pathlib.Path, out_csv: pathlib.Path) -> list[dict[str, str]]:
    """Build complete DATASET_INVENTORY.csv covering every dataset in RC-Protocol-Lab + missing datasets."""
    rows = [
        # Dec 14 calibration
        {
            "dataset_id": "DEC14_CAL3_TIMING",
            "date": "2026-12-14",
            "source_path": "research/F35_TIMING_CALIBRATION_20261217/analysis/output/runs_dec14.csv; research/F35_SGF22_FINAL_20261217/raw/f35bridge_tree_20261217.tar.xz (results/E01-E15, L01-L03, C1-C15)",
            "firmware": "f35cal 3 (Dec 14 binary, TABLE order only)",
            "identities": "Own RX num (...B4, row 3)",
            "rows_tested": "3",
            "orders_tested": "TABLE only",
            "n_units": "232 run records (186 included, 46 excluded; 68,000 included W520 slots, 0 misses)",
            "permits_isolated_traversal_comparison": "NO",
            "reason_or_role": "Single traversal order (TABLE). Establishes TX-complete timing edge (W520), baseline telemetry stability, and sync/rebind diagnostics; cannot compare V11 vs V13 traversal.",
        },
        # Dec 15 A/B bridge
        {
            "dataset_id": "DEC15_AB_BRIDGE",
            "date": "2026-12-15",
            "source_path": "research/F35_SGF22_FINAL_20261217/raw/f35bridge_tree_20261217.tar.xz (AB_pack/, results/AB-V1A-*, AB-V2B-*, AB-V3B-*)",
            "firmware": "f35cal 3 Build A (TABLE 1324) vs Build B (ASC 1234)",
            "identities": "Own RX num (...B4, row 3; full 3-byte ID unrecorded so V13 selector unknown)",
            "rows_tested": "3 (21, 52, 36, 68)",
            "orders_tested": "TABLE vs ASC",
            "n_units": "130 runs (10,000 slots each = 1.3M slots) across 3 visits (V1A, V2B, V3B; V4A not run)",
            "permits_isolated_traversal_comparison": "PARTIAL",
            "reason_or_role": "Same identity & row, controlled geometry, TABLE vs ASC. Limited by A-B-B design (final V4A omitted, drift unchecked), unknown full 3-byte ID (unknown whether ASC matches V13 for ...B4), and 1-visit A baseline.",
        },
        # Dec 17 timing calibration (commit 792be49)
        {
            "dataset_id": "DEC17_CAL4_D1_ORDER_JUMP",
            "date": "2026-12-17",
            "source_path": "research/F35_TIMING_CALIBRATION_20261217/data/dec17_f35cal4/results/D1-order-jump/; analysis/output/runs_dec17.csv",
            "firmware": "f35cal 4 r3 (live order switch O=0 V13 vs O=1 V11 without rebinding)",
            "identities": "Row-3 identity (21-68-52-36 V13 DESC vs 21-52-36-68 V11 TABLE)",
            "rows_tested": "3 (21, 52, 36, 68)",
            "orders_tested": "V13 (DESC) vs V11 (TABLE)",
            "n_units": "4 interleaved pairs (8 runs x 2,000 slots = 16,000 slots, 0 excluded)",
            "permits_isolated_traversal_comparison": "YES",
            "reason_or_role": "Strongest steady-state paired V11-vs-V13 comparison in the repo: same identity, same row, live order switching without rebinding, interleaved A-B pairs. Small n_pairs=4 (underpowered for equivalence), W=492 sweep mode.",
        },
        {
            "dataset_id": "DEC17_CAL4_TIMING_SUITE",
            "date": "2026-12-17",
            "source_path": "research/F35_TIMING_CALIBRATION_20261217/analysis/output/runs_dec17.csv; REPORT.md; send_path_model.txt",
            "firmware": "f35cal 4 r3/r6 + Dec 14 rerun + ARM emulator comparison (production V13 vs PR #1231)",
            "identities": "Row-3 test identity",
            "rows_tested": "3",
            "orders_tested": "V11/V13 timing sweeps + C=1 redundant RF_CH write",
            "n_units": "199 run records total (128 included, 71 excluded; 134,000 total W520 slots, 0 misses)",
            "permits_isolated_traversal_comparison": "NO (timing/mechanism only)",
            "reason_or_role": "Rules out RF hop-distance / PLL settling overhead (C=1 proves 8 us first-vs-second shift is purely SPI RF_CH write); emulator shows production V13 & PR #1231 run identical SEND code (~300 fewer instructions than r6, ~18-20 us margin at W520, derived).",
        },
        # HOPDIAG 3.1
        {
            "dataset_id": "HOPDIAG31_ACTIVATION_LIVE",
            "date": "2026-12-17",
            "source_path": "research/F35_SGF22_FINAL_20261217/raw/f35bridge_tree_20261217.tar.xz (hopdiag31/logs/f35hd_20261217_103853.lines)",
            "firmware": "HOPDIAG 3.1-usb",
            "identities": "2F 00 3D (OWN)",
            "rows_tested": "3",
            "orders_tested": "TABLE only",
            "n_units": "50,450 tours (403,600 slots)",
            "permits_isolated_traversal_comparison": "NO",
            "reason_or_role": "Single order (TABLE). Activation and passive logging validation.",
        },
        # HOPDIAG 3.2
        {
            "dataset_id": "HOPDIAG32_MODEX_AND_LIVE",
            "date": "2026-12-17",
            "source_path": "research/F35_SGF22_FINAL_20261217/raw/f35bridge_tree_20261217.tar.xz (hopdiag32/**/raw_*.log; hdbridge/results/r01-r10)",
            "firmware": "HOPDIAG 3.2-usb",
            "identities": "2F 00 3D (OWN), 08 00 B1",
            "rows_tested": "0, 3",
            "orders_tested": "TABLE only (Mode LIVE, Mode M, Mode X 4x4 TX/RX matrix)",
            "n_units": "132,465 tours across 5 raw logs; Mode X verdict X_NONE on OWN",
            "permits_isolated_traversal_comparison": "NO",
            "reason_or_role": "Single traversal order (TABLE). Establishes single-channel anchor telemetry gating (X_NONE: replies occur only when tx==rx==anchor).",
        },
        # HOPDIAG 3.3 multi-order retain-one & steady-state
        {
            "dataset_id": "HOPDIAG33_MULTIORDER_CAMPAIGN",
            "date": "2026-12-17",
            "source_path": "research/F35_SGF22_FINAL_20261217/raw/f35bridge_tree_20261217.tar.xz (hopdiag33/lab/bench-1217-v33/raw_20261217_123617.log); records/results_campaign/ALL_retain_one_trials_20261217.csv",
            "firmware": "HOPDIAG 3.3-usb (mode 9 retain-one + pre-cut steady-state, mode 8 X on B1, mode 6 T on 8E)",
            "identities": "6 multi-order IDs: 08 00 B1, 08 00 8E, 08 00 92 (direct V11 vs V13); 2F 00 3D (V11==V13 negative control); 08 00 93, 08 00 97 (V13=REV not transmitted); plus 6 single-order IDs (8F,90,91,94,95,96)",
            "rows_tested": "0, 1, 2, 3, 4 (multi-order on rows 0, 3, 4)",
            "orders_tested": "TABLE, ASC, DESC on each of the 6 multi-order IDs",
            "n_units": "206,451 tours; 465 multi-order pre-cut windows + 339 clean non-anchor retain-one trials across 6 IDs",
            "permits_isolated_traversal_comparison": "YES (with sequential-block caveat)",
            "reason_or_role": "Primary multi-identity same-ID/same-row traversal comparison for both steady-state (pre-cut/control) and retain-one recovery. Sequential order blocks (not interleaved within-session); REV order never transmitted; 11 trials on 97 flagged operator_touch.",
        },
        # HOPDIAG 3.4 multi-order retain-one
        {
            "dataset_id": "HOPDIAG34_MULTIORDER_RETAINONE",
            "date": "2026-12-17",
            "source_path": "research/F35_SGF22_FINAL_20261217/raw/f35bridge_tree_20261217.tar.xz (hopdiag34/lab/bench-1217-v34/raw_20261217_144341.log)",
            "firmware": "HOPDIAG 3.4-usb (mode 9 comp 1 retain-one)",
            "identities": "09 00 91 (direct V11 TABLE vs V13 ASC + DESC); 08 05 92 (V13=REV not transmitted: TABLE, ASC, DESC); 08 00 8F, 08 00 91 (TABLE only)",
            "rows_tested": "4 (multi-order), 1, 3",
            "orders_tested": "TABLE, ASC, DESC on 09 00 91 and 08 05 92",
            "n_units": "105 multi-order pre-cut windows + 81 non-anchor retain-one trials",
            "permits_isolated_traversal_comparison": "YES (with sequential-block caveat)",
            "reason_or_role": "Adds 4th direct V11-vs-V13 identity (09 00 91, row 4, sel=2) and 3rd non-V13 multi-order identity (08 05 92, row 4, sel=3).",
        },
        # HOPDIAG 3.4 EXP4 blackouts
        {
            "dataset_id": "HOPDIAG34_EXP4_BLACKOUTS",
            "date": "2026-12-17",
            "source_path": "research/F35_SGF22_FINAL_20261217/records/results_exp4/exp4_interruptions_08_00_92.csv",
            "firmware": "HOPDIAG 3.4-usb (mode 9 comp 2)",
            "identities": "08 00 92",
            "rows_tested": "4",
            "orders_tested": "TABLE only",
            "n_units": "90 trials: 72/72 frozen-gap trials INVALID (TX timeout reason=2); 18 advancing/probe trials valid",
            "permits_isolated_traversal_comparison": "NO",
            "reason_or_role": "Single traversal order (TABLE) and 72/72 frozen-gap trials invalidated by TX-complete timeout bug (fixed in 3.4.1).",
        },
        # HOPDIAG 3.4.1 valid blackouts & row-rule tests
        {
            "dataset_id": "HOPDIAG341_E1_E2_BLACKOUTS_AND_ROW_TESTS",
            "date": "2026-12-17",
            "source_path": "research/F35_SGF22_FINAL_20261217/records/results_341/ (E1_interruptions.csv, E2_interruptions.csv, C2_selector_trials.csv, raw_20261217_160400_v341.log.xz)",
            "firmware": "HOPDIAG 3.4.1-usb (fixed frozen-gap wake)",
            "identities": "08 00 92 (E1/E2), 08 02 92 (B), 08 01 92 (C1), 08 01 91 (C2), 88 00 92 (D), 08 02 F7 (F)",
            "rows_tested": "0, 1, 2, 3, 4",
            "orders_tested": "TABLE only",
            "n_units": "27 valid E2 blackout trials (9 advancing + 18 frozen 24-95 ms, 0 TX timeouts), 3 E1 wake trials, 15 C2 retain-one trials, 103,318 total tours",
            "permits_isolated_traversal_comparison": "NO",
            "reason_or_role": "Single traversal order (TABLE). Validates RX stepping during controlled blackouts (steps increase with gap length; frozen vs advancing indistinguishable) and 3-byte sum%5 row rule, but never varied TX traversal order.",
        },
        # Stock TX captures
        {
            "dataset_id": "STOCK_TX1_TX2_CAPTURES",
            "date": "2026-10-02 / 2026-12-16",
            "source_path": "research/UPSTREAM_MOD4_CENSUS/NEWLY_RECOVERED_PRIMARY_CAPTURES/user_own_f35_public_attachments/",
            "firmware": "Stock SAYZON F35 transmitters TX1 (08 00 92) and TX2 (08 00 B1) captured by XN297Dump",
            "identities": "08 00 92 (ASC), 08 00 B1 (DESC)",
            "rows_tested": "4 (TX1), 0 (TX2)",
            "orders_tested": "Stock factory traversal only",
            "n_units": "2 stock transmitters (3 capture archives)",
            "permits_isolated_traversal_comparison": "NO",
            "reason_or_role": "Establishes factory TX traversal for 2 identities only (no receiver link-quality measurements).",
        },
        # Upstream receiver tolerance
        {
            "dataset_id": "UPSTREAM_MOD4_CENSUS_TOLERANCE",
            "date": "2026-12-17",
            "source_path": "research/UPSTREAM_MOD4_CENSUS/DOCUMENTED_RECEIVER_TOLERANCE.md; CONSOLIDATION CSVs",
            "firmware": "Upstream MultiProtocol SGF22 family (F22, F22S, J20, T28, CX-10)",
            "identities": "Cross-family upstream captures",
            "rows_tested": "SGF22 family tables",
            "orders_tested": "Fixed single table order vs mismatched stock orders",
            "n_units": "Qualitative functional acceptance reports across 5 sub-protocols",
            "permits_isolated_traversal_comparison": "NO",
            "reason_or_role": "Shows SGF22-family receivers functionally tolerate mismatched TX traversal orders (and F22 tolerates single-channel TX), but provides no controlled quantitative RF performance comparison.",
        },
        # EXPLICITLY MISSING DATASETS
        {
            "dataset_id": "MISSING_PRODUCTION_V13_BENCH",
            "date": "MISSING",
            "source_path": "NONE (only plan exists in firmware repo docs/F35_V13/BENCH_VALIDATION_PLAN_V13.md)",
            "firmware": "F35_V13_AETR.bin (a49be5fc)",
            "identities": "NONE",
            "rows_tested": "NONE",
            "orders_tested": "NONE",
            "n_units": "0 runs (NOT COLLECTED)",
            "permits_isolated_traversal_comparison": "MISSING",
            "reason_or_role": "Explicitly missing: RELEASE_NOTES_V13.md confirms bench and flight comparisons against V11 have not yet been executed.",
        },
        {
            "dataset_id": "MISSING_PRODUCTION_V11_V13_CAL_PAIR",
            "date": "MISSING",
            "source_path": "NONE (Dec 15 A/B used cal3 TABLE vs ASC on unknown-selector ...B4; Dec 17 D1 used cal4 r3 W492 sweep on 4 pairs only)",
            "firmware": "Production V11 (7c1116f9) vs Production V13 (a49be5fc) at W520",
            "identities": "NONE",
            "rows_tested": "NONE",
            "orders_tested": "NONE",
            "n_units": "0 runs (NOT COLLECTED)",
            "permits_isolated_traversal_comparison": "MISSING",
            "reason_or_role": "Explicitly missing: no powered, interleaved W520 A/B comparison across non-trivial V13 selectors (1, 2, 3) plus an identical-traversal negative control (selector 0).",
        },
        {
            "dataset_id": "MISSING_SELECTOR3_REV_TX_DATA",
            "date": "MISSING",
            "source_path": "NONE (HOPDIAG 3.3/3.4 only implemented O_ASC=0, O_TABLE=2, O_DESC=5; O_REV never transmitted)",
            "firmware": "HOPDIAG 3.3/3.4",
            "identities": "08 00 93, 08 00 97, 08 05 92 (all sum&3==3)",
            "rows_tested": "0, 4",
            "orders_tested": "REV (1423) NEVER TRANSMITTED",
            "n_units": "0 runs for selector-3 V13 traversal",
            "permits_isolated_traversal_comparison": "MISSING",
            "reason_or_role": "Explicitly missing: V13's selector-3 permutation (1423 / table-reversed) has zero on-air bench telemetry or recovery measurements.",
        },
        {
            "dataset_id": "MISSING_PER_CHANNEL_CONTROL_AND_FLIGHT",
            "date": "MISSING",
            "source_path": "NONE",
            "firmware": "V11 / V13",
            "identities": "NONE",
            "rows_tested": "NONE",
            "orders_tested": "NONE",
            "n_units": "0 servo/control-acceptance or flight-test records",
            "permits_isolated_traversal_comparison": "MISSING",
            "reason_or_role": "Explicitly missing: all quantitative bench metrics measure RX->TX telemetry replies on the single anchor channel, NOT TX->RX servo/control acceptance or outdoor range/flight dropouts.",
        },
    ]

    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with out_csv.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Independent adversarial V11 vs V13 RF performance audit.")
    script_dir = pathlib.Path(__file__).resolve().parent
    default_repo = script_dir.parents[2]
    parser.add_argument("--repo-root", type=pathlib.Path, default=default_repo, help="Path to RC-Protocol-Lab root")
    parser.add_argument("--output-dir", type=pathlib.Path, default=script_dir.parent, help="Directory for output CSV/JSON")
    args = parser.parse_args()

    repo = args.repo_root.resolve()
    out_dir = args.output_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    tar_path = repo / "research/F35_SGF22_FINAL_20261217/raw/f35bridge_tree_20261217.tar.xz"
    tf = tarfile.open(tar_path, "r:xz")

    # 1. Dataset inventory
    inv_rows = build_dataset_inventory(repo, out_dir / "DATASET_INVENTORY.csv")

    # 2. Parse D1-order-jump (Dec 17 f35cal 4 r3)
    d1 = parse_d1_order_jump(repo)

    # 3. Parse Dec 15 A/B bridge
    ab = parse_dec15_ab(tf)

    # 4. Parse HOPDIAG 3.3 & 3.4 raw logs (steady-state & retain-one)
    ss_windows, ret_trials = parse_hopdiag_raw_sessions(tf)

    # Load touch flags from results_97_confirm/ALL_trials_with_touch_flags.csv
    touch_csv = repo / "research/F35_SGF22_FINAL_20261217/records/results_97_confirm/ALL_trials_with_touch_flags.csv"
    touch_count_97 = 0
    with touch_csv.open() as f:
        for r in csv.DictReader(f):
            if r.get("operator_touch", "").lower() not in ("", "false", "0"):
                touch_count_97 += 1

    # 5. Build PAIRED_TRAVERSAL_COMPARISONS.csv with rigorous block/trial-level statistics
    comparisons = []

    def add_comp(
        comp_id: str,
        category: str,
        dataset: str,
        identity: str,
        row: str,
        v13_order: str,
        cond_a: str,
        cond_b: str,
        metric: str,
        unit: str,
        vals_a: list[float],
        vals_b: list[float],
        paired: bool,
        n_eff_a: int,
        n_eff_b: int,
        excluded_note: str,
        equiv_margin: float,
        status_label: str,
    ) -> None:
        est, lo, hi, pval = bootstrap_diff_ci(vals_a, vals_b, paired=paired)
        eq_status, eq_detail = tost_equivalence(lo, hi, equiv_margin)
        comparisons.append({
            "comparison_id": comp_id,
            "category": category,
            "dataset": dataset,
            "identity": identity,
            "hop_row": row,
            "v13_order": v13_order,
            "arm_a": cond_a,
            "arm_b": cond_b,
            "metric": metric,
            "unit": unit,
            "mean_a": f"{statistics.mean(vals_a):.3f}" if vals_a else "",
            "median_a": f"{statistics.median(vals_a):.3f}" if vals_a else "",
            "mean_b": f"{statistics.mean(vals_b):.3f}" if vals_b else "",
            "median_b": f"{statistics.median(vals_b):.3f}" if vals_b else "",
            "diff_a_minus_b": f"{est:+.3f}" if not math.isnan(est) else "",
            "ci95_lo": f"{lo:+.3f}" if not math.isnan(lo) else "",
            "ci95_hi": f"{hi:+.3f}" if not math.isnan(hi) else "",
            "p_raw": pval,
            "n_units_a": len(vals_a),
            "n_units_b": len(vals_b),
            "n_eff_independent": f"{n_eff_a} vs {n_eff_b}" if not paired else f"{n_eff_a} pairs",
            "excluded_observations": excluded_note,
            "equiv_margin": f"+/-{equiv_margin} {unit}",
            "equivalence_verdict": eq_status,
            "equivalence_detail": eq_detail,
            "analysis_status": status_label,
        })

    # 5a. D1-order-jump (Dec 17 f35cal 4 r3): 4 interleaved pairs V13 (DESC) vs V11 (TABLE)
    add_comp(
        "D1_V13_vs_V11_anc_rate", "DIRECT_V11_V13_STEADY_STATE", "DEC17_CAL4_D1_ORDER_JUMP",
        "Row3_sel1 (DESC vs TABLE)", "3", "DESC", "V13 (DESC)", "V11 (TABLE)",
        "anchor_normalized_reply_rate", "pp", d1["v13_anc"], d1["v11_anc"], True, 4, 4,
        "0/8 runs excluded", 3.0, "EXPLORATORY_POST_HOC"
    )
    if d1["v13_s"] and d1["v11_s"]:
        add_comp(
            "D1_V13_vs_V11_s_share", "DIRECT_V11_V13_STEADY_STATE", "DEC17_CAL4_D1_ORDER_JUMP",
            "Row3_sel1 (DESC vs TABLE)", "3", "DESC", "V13 (DESC)", "V11 (TABLE)",
            "status_reply_share", "pp", d1["v13_s"], d1["v11_s"], True, 4, 4,
            "0/8 runs excluded", 3.0, "EXPLORATORY_POST_HOC"
        )

    # 5b. Dec 15 A/B bridge (Build B ASC vs Build A TABLE, row 3, id ...B4)
    for pname, pdata in ab["phases"].items():
        add_comp(
            f"DEC15_AB_{pname}", "DEC15_AB_TRAVERSAL", "DEC15_AB_BRIDGE",
            "...B4 (V13 sel unknown)", "3", "UNKNOWN", "Build B (ASC)", "Build A (TABLE)",
            "anchor_normalized_reply_rate", "pp", pdata["anc_b"], pdata["anc_a"], False,
            pdata["n_b"], pdata["n_a"],
            f"V4A omitted; p1r/p5/p6 operator deviations excluded; zero-reply runs: B={pdata['zero_runs_b']}, A={pdata['zero_runs_a']}",
            3.0, "PREREGISTERED_RECHECK"
        )

    # 5c. HOPDIAG 3.3 & 3.4 Steady-State pre-cut windows: direct V11 vs V13 + negative control 2F 00 3D
    direct_v11_v13 = [
        ("08 00 B1", "0", "DESC"),
        ("08 00 8E", "0", "ASC"),
        ("08 00 92", "4", "ASC"),
        ("09 00 91", "4", "ASC"),
    ]
    for cid, row_s, v13_o in direct_v11_v13:
        va = [w["anc_pct"] for w in ss_windows if w["cid"] == cid and w["tx_ord"] == v13_o]
        vb = [w["anc_pct"] for w in ss_windows if w["cid"] == cid and w["tx_ord"] == "TABLE"]
        sa = len(set((w["log"], w["sess_idx"]) for w in ss_windows if w["cid"] == cid and w["tx_ord"] == v13_o))
        sb = len(set((w["log"], w["sess_idx"]) for w in ss_windows if w["cid"] == cid and w["tx_ord"] == "TABLE"))
        add_comp(
            f"SS_{cid.replace(' ','')}_V13_vs_V11", "DIRECT_V11_V13_STEADY_STATE", "HOPDIAG33_34_RAW",
            cid, row_s, v13_o, f"V13 ({v13_o})", "V11 (TABLE)",
            "pre_cut_anchor_reply_rate", "pp", va, vb, False, sa, sb,
            "0 pre-cut windows excluded (trial-level CI; n_eff sessions noted)", 3.0, "EXPLORATORY_POST_HOC"
        )

    # Negative control 2F 00 3D (V11 == V13 == TABLE) vs ASC and DESC
    for alt in ("ASC", "DESC"):
        va = [w["anc_pct"] for w in ss_windows if w["cid"] == "2F 00 3D" and w["tx_ord"] == "TABLE"]
        vb = [w["anc_pct"] for w in ss_windows if w["cid"] == "2F 00 3D" and w["tx_ord"] == alt]
        add_comp(
            f"SS_2F003D_NEGCTRL_TABLE_vs_{alt}", "NEGATIVE_CONTROL_STEADY_STATE", "HOPDIAG33_34_RAW",
            "2F 00 3D", "3", "TABLE", "V11==V13 (TABLE)", f"Mismatch ({alt})",
            "pre_cut_anchor_reply_rate", "pp", va, vb, False, 1, 1,
            "0 excluded; 1 sequential session per order", 3.0, "EXPLORATORY_POST_HOC"
        )

    # Pooled across the 4 direct V11-vs-V13 identities (session-mean level, n=4 paired identities!)
    id_means_v13 = []
    id_means_v11 = []
    for cid, _, v13_o in direct_v11_v13:
        id_means_v13.append(statistics.mean(w["anc_pct"] for w in ss_windows if w["cid"] == cid and w["tx_ord"] == v13_o))
        id_means_v11.append(statistics.mean(w["anc_pct"] for w in ss_windows if w["cid"] == cid and w["tx_ord"] == "TABLE"))
    add_comp(
        "SS_POOLED_4ID_V13_vs_V11", "DIRECT_V11_V13_STEADY_STATE_POOLED", "HOPDIAG33_34_RAW",
        "4 direct IDs (B1,8E,92,090091)", "0,4", "MATCHED", "V13 (matched)", "V11 (TABLE)",
        "identity_mean_anchor_reply_rate", "pp", id_means_v13, id_means_v11, True, 4, 4,
        "Paired by identity (n=4 identities)", 3.0, "EXPLORATORY_POST_HOC"
    )

    # 5d. Retain-one recovery latency (non-anchor kept): Direct V11 vs V13 (unstratified AND RX-step-balanced!)
    ret_id_v13_1st = []
    ret_id_v11_1st = []
    ret_id_v13_exc = []
    ret_id_v11_exc = []
    for cid, row_s, v13_o in direct_v11_v13:
        ra = [r["first_reply_ms"] for r in ret_trials if r["cid"] == cid and r["tx_ord"] == v13_o]
        rb = [r["first_reply_ms"] for r in ret_trials if r["cid"] == cid and r["tx_ord"] == "TABLE"]
        ea = [r["excess_ms"] for r in ret_trials if r["cid"] == cid and r["tx_ord"] == v13_o]
        eb = [r["excess_ms"] for r in ret_trials if r["cid"] == cid and r["tx_ord"] == "TABLE"]
        # RX-step-balanced mean (equal weight across RX_step 1, 2, 3) to control for anchor-history imbalance!
        def step_balanced(sub, key):
            means = []
            for st in (1, 2, 3):
                vs = [x[key] for x in sub if x["rx_step"] == st]
                if vs:
                    means.append(statistics.mean(vs))
            return statistics.mean(means) if means else math.nan

        sub_a = [r for r in ret_trials if r["cid"] == cid and r["tx_ord"] == v13_o]
        sub_b = [r for r in ret_trials if r["cid"] == cid and r["tx_ord"] == "TABLE"]
        ret_id_v13_1st.append(step_balanced(sub_a, "first_reply_ms"))
        ret_id_v11_1st.append(step_balanced(sub_b, "first_reply_ms"))
        ret_id_v13_exc.append(step_balanced(sub_a, "excess_ms"))
        ret_id_v11_exc.append(step_balanced(sub_b, "excess_ms"))

        sa = len(set((r["log"], r["sess_idx"]) for r in sub_a))
        sb = len(set((r["log"], r["sess_idx"]) for r in sub_b))
        add_comp(
            f"RET_{cid.replace(' ','')}_1stMs_V13_vs_V11", "DIRECT_V11_V13_RETAIN_ONE", "HOPDIAG33_34_RAW",
            cid, row_s, v13_o, f"V13 ({v13_o})", "V11 (TABLE)",
            "first_reply_latency_non_anchor", "ms", ra, rb, False, sa, sb,
            "Anchor-kept & cond=0 excluded; note RX_step imbalance (see step-balanced pooled row)", 16.0, "EXPLORATORY_POST_HOC"
        )
        add_comp(
            f"RET_{cid.replace(' ','')}_excMs_V13_vs_V11", "DIRECT_V11_V13_RETAIN_ONE", "HOPDIAG33_34_RAW",
            cid, row_s, v13_o, f"V13 ({v13_o})", "V11 (TABLE)",
            "excess_latency_non_anchor", "ms", ea, eb, False, sa, sb,
            "Anchor-kept & cond=0 excluded; note RX_step imbalance", 16.0, "EXPLORATORY_POST_HOC"
        )

    # Pooled step-balanced across the 4 direct V11-vs-V13 identities
    add_comp(
        "RET_POOLED_4ID_STEPBAL_1stMs", "DIRECT_V11_V13_RETAIN_ONE_POOLED", "HOPDIAG33_34_RAW",
        "4 direct IDs (step-balanced)", "0,4", "MATCHED", "V13 (matched)", "V11 (TABLE)",
        "step_balanced_first_reply_ms", "ms", ret_id_v13_1st, ret_id_v11_1st, True, 4, 4,
        "Equal weight across RX_step 1,2,3 per ID (controls RX_step imbalance)", 16.0, "EXPLORATORY_POST_HOC"
    )
    add_comp(
        "RET_POOLED_4ID_STEPBAL_excMs", "DIRECT_V11_V13_RETAIN_ONE_POOLED", "HOPDIAG33_34_RAW",
        "4 direct IDs (step-balanced)", "0,4", "MATCHED", "V13 (matched)", "V11 (TABLE)",
        "step_balanced_excess_ms", "ms", ret_id_v13_exc, ret_id_v11_exc, True, 4, 4,
        "Equal weight across RX_step 1,2,3 per ID (controls RX_step imbalance)", 16.0, "EXPLORATORY_POST_HOC"
    )

    # Negative control 2F 00 3D retain-one (TABLE [V11==V13] vs ASC and DESC)
    for alt in ("ASC", "DESC"):
        ra = [r["first_reply_ms"] for r in ret_trials if r["cid"] == "2F 00 3D" and r["tx_ord"] == "TABLE"]
        rb = [r["first_reply_ms"] for r in ret_trials if r["cid"] == "2F 00 3D" and r["tx_ord"] == alt]
        add_comp(
            f"RET_2F003D_NEGCTRL_TABLE_vs_{alt}", "NEGATIVE_CONTROL_RETAIN_ONE", "HOPDIAG33_34_RAW",
            "2F 00 3D", "3", "TABLE", "V11==V13 (TABLE)", f"Mismatch ({alt})",
            "first_reply_latency_non_anchor", "ms", ra, rb, False, 1, 1,
            "Anchor-kept & cond=0 excluded", 16.0, "EXPLORATORY_POST_HOC"
        )

    # Exploratory (RX_step, TX_pos) matched vs mismatched across ALL 8 multi-order identities!
    for st in (1, 2, 3):
        m_1st = [r["first_reply_ms"] for r in ret_trials if r["rx_step"] == st and r["tx_pos"] == st]
        u_1st = [r["first_reply_ms"] for r in ret_trials if r["rx_step"] == st and r["tx_pos"] != st]
        add_comp(
            f"EXPLORATORY_RXSTEP{st}_TXPOS_EQ_vs_NEQ_1stMs", "EXPLORATORY_PHASE_INTERACTION", "HOPDIAG33_34_RAW",
            "All 8 multi-order IDs", "0,3,4", "ALL", f"TX_pos==RX_step ({st})", f"TX_pos!=RX_step ({st})",
            "first_reply_latency_non_anchor", "ms", m_1st, u_1st, False, len(m_1st), len(u_1st),
            "Exploratory phase-beating test across all 8 multi-order IDs", 16.0, "EXPLORATORY_DISCOVERY"
        )

    # Multiple-comparison corrections across all comparisons
    raw_ps = [c["p_raw"] for c in comparisons]
    holm_ps = holm_bonferroni(raw_ps)
    fdr_ps = bh_fdr(raw_ps)
    for c, hp, fp in zip(comparisons, holm_ps, fdr_ps):
        c["p_raw"] = f"{c['p_raw']:.4f}" if not math.isnan(c["p_raw"]) else ""
        c["p_holm"] = f"{hp:.4f}"
        c["p_bh_fdr"] = f"{fp:.4f}"

    comp_csv = out_dir / "PAIRED_TRAVERSAL_COMPARISONS.csv"
    with comp_csv.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(comparisons[0].keys()))
        w.writeheader()
        w.writerows(comparisons)

    # 6. Detailed burst-loss, outage, migration, PID, pkt1/pkt2, and (RX_step, TX_pos) summary JSON
    phase_grid = {}
    for st in (1, 2, 3):
        for tp in (1, 2, 3):
            sub = [r for r in ret_trials if r["rx_step"] == st and r["tx_pos"] == tp]
            if sub:
                phase_grid[f"rx{st}_tx{tp}"] = {
                    "n": len(sub),
                    "first_opp_med_ms": round(statistics.median(r["first_opp_ms"] for r in sub), 2),
                    "first_reply_med_ms": round(statistics.median(r["first_reply_ms"] for r in sub), 2),
                    "first_reply_mean_ms": round(statistics.mean(r["first_reply_ms"] for r in sub), 2),
                    "first_reply_max_ms": round(max(r["first_reply_ms"] for r in sub), 2),
                    "excess_med_ms": round(statistics.median(r["excess_ms"] for r in sub), 2),
                    "excess_mean_ms": round(statistics.mean(r["excess_ms"] for r in sub), 2),
                    "zero_miss_pct": round(100.0 * sum(1 for r in sub if r["missed_before"] == 0) / len(sub), 1),
                    "kept_quality_mean_pct": round(statistics.mean(r["kept_quality_pct"] for r in sub), 2),
                }

    # Steady-state summary per (cid, tx_ord)
    ss_summary = {}
    by_ss = collections.defaultdict(list)
    for w in ss_windows:
        by_ss[(w["cid"], w["v13_ord"], w["tx_ord"])].append(w)
    for (cid, v13o, txo), ws in sorted(by_ss.items()):
        pids = [w["pid_ok_pct"] for w in ws if not math.isnan(w["pid_ok_pct"])]
        ss_summary[f"{cid}|{txo}"] = {
            "v13_ord": v13o,
            "n_trials": len(ws),
            "n_sessions": len(set((w["log"], w["sess_idx"]) for w in ws)),
            "overall_pct_mean": round(statistics.mean(w["overall_pct"] for w in ws), 2),
            "anc_pct_mean": round(statistics.mean(w["anc_pct"] for w in ws), 2),
            "anc_pct_med": round(statistics.median(w["anc_pct"] for w in ws), 2),
            "s_share_mean": round(statistics.mean(w["s_share_pct"] for w in ws), 2),
            "p1_pct_mean": round(statistics.mean(w["p1_pct"] for w in ws), 2),
            "p2_pct_mean": round(statistics.mean(w["p2_pct"] for w in ws), 2),
            "max_consec_miss_med": round(statistics.median(w["max_consec_miss"] for w in ws), 1),
            "max_consec_miss_max": max(w["max_consec_miss"] for w in ws),
            "outages_ge4_total": sum(w["outages_ge4"] for w in ws),
            "outages_ge8_total": sum(w["outages_ge8"] for w in ws),
            "migs_total": sum(w["migs"] for w in ws),
            "bad_total": sum(w["bad"] for w in ws),
            "tx_to_total": sum(w["tx_to"] for w in ws),
            "pid_ok_pct_mean": round(statistics.mean(pids), 2) if pids else None,
        }

    # Retain-one worst-case & summary per (cid, tx_ord)
    ret_summary = {}
    by_rt = collections.defaultdict(list)
    for r in ret_trials:
        by_rt[(r["cid"], r["v13_ord"], r["tx_ord"])].append(r)
    for (cid, v13o, txo), rs in sorted(by_rt.items()):
        res_ms = [r["resume_ms"] for r in rs if not math.isnan(r["resume_ms"])]
        ret_summary[f"{cid}|{txo}"] = {
            "v13_ord": v13o,
            "n_nonanc": len(rs),
            "steps_1_2_3": [sum(1 for r in rs if r["rx_step"] == k) for k in (1, 2, 3)],
            "first_reply_med_ms": round(statistics.median(r["first_reply_ms"] for r in rs), 1),
            "first_reply_mean_ms": round(statistics.mean(r["first_reply_ms"] for r in rs), 1),
            "first_reply_max_ms": round(max(r["first_reply_ms"] for r in rs), 1),
            "excess_med_ms": round(statistics.median(r["excess_ms"] for r in rs), 1),
            "excess_mean_ms": round(statistics.mean(r["excess_ms"] for r in rs), 1),
            "kept_quality_mean_pct": round(statistics.mean(r["kept_quality_pct"] for r in rs), 1),
            "longest_outage_max_slots": max(r["longest_outage_slots"] for r in rs),
            "resume_med_ms": round(statistics.median(res_ms), 1) if res_ms else None,
        }

    summary = {
        "inventory_count": len(inv_rows),
        "comparisons_count": len(comparisons),
        "d1_order_jump": d1,
        "dec15_ab": ab,
        "touch_flagged_trials_97": touch_count_97,
        "steady_state_summary": ss_summary,
        "retain_one_summary": ret_summary,
        "phase_interaction_grid": phase_grid,
    }
    with (out_dir / "audit_metrics_summary.json").open("w") as f:
        json.dump(summary, f, indent=2)

    # Print compact console summary
    print(f"Wrote {len(inv_rows)} rows to {out_dir / 'DATASET_INVENTORY.csv'}")
    print(f"Wrote {len(comparisons)} rows to {comp_csv}")
    print(f"Wrote summary JSON to {out_dir / 'audit_metrics_summary.json'}")
    print("\n=== KEY PAIRED COMPARISONS ===")
    for c in comparisons:
        print(
            f"  {c['comparison_id']:42s} | diff={c['diff_a_minus_b']:>8s} {c['unit']:2s} "
            f"95%CI=[{c['ci95_lo']:>7s},{c['ci95_hi']:>7s}] p={c['p_raw']:>6s} holm={c['p_holm']:>6s} fdr={c['p_bh_fdr']:>6s} | {c['equivalence_verdict']}"
        )


if __name__ == "__main__":
    main()
