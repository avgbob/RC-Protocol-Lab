#!/usr/bin/env python3
"""
Conservative statistical audit of the SGF22 mod-4 traversal rule.
Re-evaluates the naive p = 3.57e-6 claim under dependence, shared ancestry,
multiple-testing (look-elsewhere), and prospective vs. retrospective splits.
"""
import json
from pathlib import Path

def main():
    # Null single-draw probability among 6 directed 4-cycles: 1/6
    p1 = 1.0 / 6.0

    # Breakdown of observations:
    # 1. Derivation / known-prior set (EXCLUDED from any p-value):
    #    - F35 TX1 (08 00 92 -> 1234, sel 2)
    #    - F35 TX2 (08 00 B1 -> 1432, sel 1)
    #    - SG F22 TX1 (1F 61 -> 1324, sel 0; known before mapping)
    #    - 10 F35 RX post-hoc fitting identities
    # 2. Prospective held-out F35 RX declared tests (frozen mapping BEFORE test):
    #    - 2F 00 3D, 08 00 93, 09 00 91, 08 05 92 (4/4 match; covers all 4 selectors)
    #    - Caveat: all 4 run on ONE physical F35 receiver unit (tests the RX firmware's
    #      mapping across 4 new IDs, NOT 4 independent aircraft models!)
    # 3. Retrospective non-F35 stock captures:
    #    - FMS T28 (0D B6 -> 1423, sel 3, direct 3-ch timed)
    #    - KF700 J20 (00 0B -> 1423, sel 3, equal-dwell 2-ch timed)
    #    - SGF22-CX10 (4C D7 -> 1423, sel 3, Bug-1-corrected AUTO)
    #    - CRITICAL DEPENDENCE: All 3 fall on sel = 3 AND share SGF22 ancestry!
    #      If they share one OEM/SDK traversal table, they are 1 dependent draw of sel=3,
    #      NOT 3 independent draws!

    audit = {
        "previous_naive_claim": {
            "formula": "(1/6)^7",
            "p_value": round(p1 ** 7, 8),
            "flaws": [
                "Pools 4 F35 RX-interrogation tests with 3 retrospective non-F35 stock captures as if all 7 were independent draws.",
                "Treats T28 (0D B6), J20 (00 0B), and SGF22-CX10 (4C D7) as 3 independent confirmations even though all 3 share SGF22 ancestry AND all 3 have selector = 3 (testing only 1 of the 4 table entries).",
                "Counts J20 (00 0B) at full weight despite 1 untimed channel (equal-dwell assumption required).",
                "Does not separate prospective held-out F35 RX tests from retrospective historical corroboration."
            ]
        },
        "corrected_scoped_estimates": {
            "f35_prospective_rx_only_4_declared_ids": {
                "n_independent_ids": 4,
                "p_exact": round(p1 ** 4, 6),
                "scope": "Tests whether the F35 receiver firmware implements sum8 & 3 -> {1324,1432,1234,1423} on held-out IDs (incl. middle-byte id1=05). Valid for F35 RX firmware; does NOT by itself prove cross-variant generality.",
                "look_elsewhere_note": "Mapping was frozen prior to these 4 declared tests (M=1). Even under a conservative M=10 sensitivity check for prior exploratory selectors (id2, XOR, sum2, sum3, etc.), Bonferroni bound is 10 * (1/6)^4 = 0.00772."
            },
            "non_f35_retrospective_if_shared_codebase_1_sel3_entry": {
                "effective_independent_entries_tested": 1,
                "p_effective": round(p1 ** 1, 4),
                "scope": "Under shared-ancestry dependence, T28 + J20 + CX10 all test the single sel=3 entry (1423). Effective p = 1/6 = 0.1667 (NOT statistically significant on its own!)."
            },
            "non_f35_retrospective_if_only_direct_t28_and_cx10_independent": {
                "n": 2,
                "p_conditional": round(p1 ** 2, 5),
                "scope": "Only holds if T28 and SGF22-CX10 are assumed independent implementations; contradicted by the shared-ancestry hypothesis."
            }
        },
        "selector_coverage_matrix": {
            "sel_0_1324": {"f35_stock": 0, "f35_rx_prospective": 1, "non_f35_stock": "2 (1F61 known prior, 2ADE inferred)"},
            "sel_1_1432": {"f35_stock": "1 (TX2 derivation)", "f35_rx_prospective": 1, "non_f35_stock": "0 raw (F22S 29 B4 & CX10 50 E1 unverified)"},
            "sel_2_1234": {"f35_stock": "1 (TX1 derivation)", "f35_rx_prospective": 1, "non_f35_stock": "0"},
            "sel_3_1423": {"f35_stock": 0, "f35_rx_prospective": 1, "non_f35_stock": "3 (T28 direct, CX10 Bug-1-fixed, J20 equal-dwell)"}
        },
        "recommendation": "Retract the pooled p = 3.57e-6 claim. Report (a) F35 receiver rule strongly established by 4/4 prospective declared tests (p = 7.72e-4, single RX unit) + TX1/TX2 consistency, and (b) cross-variant corroboration as an explicit qualitative evidence count (3/3 retrospective matches on sel=3 + 2/2 prior matches on sel=0, 0/0 on sel=1/2, 0 contradictions)."
    }

    out_path = Path(__file__).resolve().parent.parent / "data" / "traversal_confidence_audit.json"
    out_path.write_text(json.dumps(audit, indent=2) + "\n")
    print(f"Wrote {out_path}")
    print("F35 prospective 4 declared tests p =", audit["corrected_scoped_estimates"]["f35_prospective_rx_only_4_declared_ids"]["p_exact"])
    print("Non-F35 shared-codebase effective p (1 sel=3 entry) =", audit["corrected_scoped_estimates"]["non_f35_retrospective_if_shared_codebase_1_sel3_entry"]["p_effective"])

if __name__ == "__main__":
    main()
