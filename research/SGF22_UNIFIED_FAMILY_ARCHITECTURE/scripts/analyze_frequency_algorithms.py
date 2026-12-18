#!/usr/bin/env python3
"""
Reproducible analysis of SGF22 5x4 frequency table generation formulas,
CX-10 / SGF22-CX10 frequency sets, and chance-probability bounds.
"""
import json
import math
from pathlib import Path

MPM_TABLE = [
    [12, 42, 27, 57],
    [15, 45, 30, 61],
    [18, 49, 33, 65],
    [21, 52, 36, 68],
    [24, 55, 39, 71],
]
SORTED_TABLE = [sorted(r) for r in MPM_TABLE]

def analyze_columns():
    cols = [[SORTED_TABLE[r][c] for r in range(5)] for c in range(4)]
    diffs = [[cols[c][r+1] - cols[c][r] for r in range(4)] for c in range(4)]
    band_gaps = [[SORTED_TABLE[r][c+1] - SORTED_TABLE[r][c] for c in range(3)] for r in range(5)]

    col_matches = []
    for c, seq in enumerate(cols):
        base = seq[0]
        matches = []
        for den in range(1, 13):
            for num in range(1, 50):
                if den > 1 and math.gcd(num, den) != 1:
                    continue
                for off in range(den):
                    pred = [base + (num * r + off) // den for r in range(5)]
                    if pred == seq:
                        matches.append({
                            "formula": f"{base} + ({num}*r + {off}) // {den}" if den > 1 else f"{base} + {num}*r",
                            "base": base, "num": num, "den": den, "off": off,
                            "slope": round(num / den, 6)
                        })
        col_matches.append({
            "band_index": c,
            "values": seq,
            "step_diffs": diffs[c],
            "exact_affine_floor_count_den_le_12": len(matches),
            "simplest_formulas": sorted(matches, key=lambda x: (x["den"], x["off"], x["num"]))[:6],
        })

    pascal_ok = True
    for r in range(5):
        h0 = 0x0C + 3 * r
        h1 = h0 + 0x1E + (1 if r > 1 else 0)
        h2 = h0 + 0x0F
        h3 = h1 + 0x0F + (1 if r > 0 else 0)
        if [h0, h1, h2, h3] != MPM_TABLE[r]:
            pascal_ok = False

    grid_residuals = [
        [SORTED_TABLE[r][b] - (12 + 3 * r + 15 * b) for b in range(4)]
        for r in range(5)
    ]

    wifi_centers = {"wifi_ch1": 12, "wifi_ch6": 37, "wifi_ch11": 62}
    min_dist_to_wifi = {}
    for name, center in wifi_centers.items():
        dists = [min(abs(ch - center) for ch in row) for row in SORTED_TABLE]
        min_dist_to_wifi[name] = {
            "center_rf_ch": center,
            "per_row_min_mhz": dists,
            "any_direct_hit": any(d == 0 for d in dists),
        }

    all_chs = sorted(ch for row in SORTED_TABLE for ch in row)
    unique_count = len(set(all_chs))
    min_inter_row_gap = min(all_chs[i+1] - all_chs[i] for i in range(len(all_chs)-1))

    sgf22_cx10 = {
        "TX_A_4C_D7": {"id": [0x4C, 0xD7], "sum8": (0x4C + 0xD7) & 0xFF, "channels_sorted": [55, 60, 66, 71], "gaps": [5, 6, 5]},
        "TX_B_50_E1_claimed": {"id": [0x50, 0xE1], "sum8": (0x50 + 0xE1) & 0xFF, "channels_sorted": [59, 65, 70, 75], "gaps": [6, 5, 5]},
    }
    for k, v in sgf22_cx10.items():
        i0, i1 = v["id"]
        v["legacy_cx10_ino_formula"] = [
            0x03 + (i0 & 0x0F),
            0x16 + (i0 >> 4),
            0x2D + (i1 & 0x0F),
            0x40 + (i1 >> 4),
        ]

    joint_tuples = 1
    for cm in col_matches:
        joint_tuples *= cm["exact_affine_floor_count_den_le_12"]

    return {
        "mpm_table_1324": MPM_TABLE,
        "sorted_table": SORTED_TABLE,
        "band_gaps_per_row": band_gaps,
        "grid_residuals_from_12_plus_3r_plus_15b": grid_residuals,
        "pascal_commented_formula_exact_match": pascal_ok,
        "column_formula_search": col_matches,
        "joint_4col_affine_floor_combinations_den_le_12": joint_tuples,
        "unique_channels_used": unique_count,
        "total_cells": 20,
        "channel_range": [min(all_chs), max(all_chs)],
        "min_adjacent_channel_spacing_across_all_rows_mhz": min_inter_row_gap,
        "wifi_overlap_check": min_dist_to_wifi,
        "sgf22_cx10_comparison": sgf22_cx10,
    }

def main():
    out = analyze_columns()
    out_path = Path(__file__).resolve().parent.parent / "data" / "frequency_algorithm_analysis.json"
    out_path.write_text(json.dumps(out, indent=2) + "\n")
    print(f"Wrote {out_path}")
    print(f"Unique channels: {out['unique_channels_used']}/{out['total_cells']}, range={out['channel_range']}, min_gap={out['min_adjacent_channel_spacing_across_all_rows_mhz']} MHz")
    print(f"Pascal commented formula exact match: {out['pascal_commented_formula_exact_match']}")
    print("Grid residuals from 12 + 3*r + 15*b:", out["grid_residuals_from_12_plus_3r_plus_15b"])
    for cm in out["column_formula_search"]:
        print(f"  Band {cm['band_index']} {cm['values']} diffs={cm['step_diffs']} matches(den<=12)={cm['exact_affine_floor_count_den_le_12']} top={cm['simplest_formulas'][0]['formula'] if cm['simplest_formulas'] else 'NONE (non-Sturmian!)'}")
    print(f"Joint 4-column affine floor combinations (den<=12): {out['joint_4col_affine_floor_combinations_den_le_12']}")
    print("Wi-Fi overlap:", {k: v["any_direct_hit"] for k, v in out["wifi_overlap_check"].items()})

if __name__ == "__main__":
    main()
