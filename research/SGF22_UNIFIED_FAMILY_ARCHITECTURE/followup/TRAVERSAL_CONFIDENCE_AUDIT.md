# Statistical Confidence Audit of the SGF22 Traversal Rule

**Claim Audited:** `TRAVERSAL_RULE_PROOF.md` in `6d7f3812` reported a combined null probability of `p = 3.57 × 10^-6` across 7 identities (4 F35 bench identities + 3 non-F35 captures: T28, J20, CX-10).  
**Verdict:** **Retracted.** The pooled `p = 3.57 × 10^-6` calculation is **statistically invalid** because it pools (a) prospective confirmation trials on **one single physical F35 receiver unit** with (b) **retrospective discovery captures** that all share the same selector value (`sel = 3`) and likely share one codebase.

---

## 1. Specific Statistical Flaws in the Original `p = 3.57 × 10^-6` Claim [PROVEN]

1. **Discovery vs. Confirmation Mixing (HARKing / Retrospective Bias):**
   - The non-F35 captures (T28, J20, CX-10) were inspected *before* or *during* rule formulation; treating them as independent prospective trials against a `1/6` null is invalid.
2. **Complete Dependence of Non-F35 Selector Values:**
   - All three non-F35 captures have `sel = (id[2] + id[3]) % 4 == 3` (`T28: 0x08+0x92 -> 3`, `J20: 0x99+0x12 -> 3`, `CX-10: 0x56+0x49 -> 3`).
   - Testing `sel = 3` three times does **not** test the other 3 branches (`sel = 0, 1, 2`) and—if all three planes share the same vendor firmware—provides at most **one single degree of freedom (`1/6 = 0.1667`)**, not `(1/6)^3 = 4.63 × 10^-3`.
3. **Single-Unit Pseudoreplication on F35:**
   - All 4 F35 prospective tests (`sel ∈ {0, 1, 2, 3}`, 1 each) were run on **one physical F35 receiver unit** (`RX#1`).
   - That strongly validates the rule **for that F35 receiver's firmware**, but does **not** prove across-unit or across-production-batch invariance (zero independent receivers tested).
4. **Multiple-Testing / Hypothesis-Space Search:**
   - During the F35 traversal investigation, multiple candidate rules were evaluated before the `sel = (id[2]+id[3]) % 4` rule was declared (e.g., `id[2] % 4`, `id[3] % 4`, `(id[2]^id[3]) % 4`, `(id[0]+...+id[3]) % 4`, row-indexed vs. parity-indexed variants). Even a modest effective search space `M ∈ [4, 20]` inflates the naive single-hypothesis p-value by a factor of `M`.
5. **Non-Uniformity of Permutations:**
   - Assuming a uniform `1/6` null over all 6 permutations of `{1, 2, 3}` ignores that real firmware implementations rarely pick uniformly from `S_3` (cyclic shifts and reversals are far more common than arbitrary permutations).

---

## 2. Corrected Confidence Bounds [MEASURED]

Recomputed via `followup/scripts/audit_traversal_confidence.py` (`followup/data/traversal_confidence_audit.json`):

| Evidence Subset | Independent Trials `k` | Effective Rule Tested | Unadjusted Null `p` | Bonferroni `M=4` | Bonferroni `M=10` | Bonferroni `M=20` | What This Actually Supports |
|---|---:|---|---:|---:|---:|---:|---|
| **Original Pooled (RETRACTED)** | 7 (invalid) | Mixed | ~~`3.57 × 10^-6`~~ | — | — | — | **Invalid — do not cite.** |
| **F35 Prospective Bench Only** (4 declared RX trials, `sel ∈ {0,1,2,3}`, **1 RX unit**) | 4 | Full 4-way selector on F35 RX#1 | **`7.72 × 10^-4`** (`1/1296`) | `3.09 × 10^-3` | **`7.72 × 10^-3`** | `1.54 × 10^-2` | **Strong evidence** that F35 RX#1 implements this exact 4-way permutation rule. Does **not** yet prove multi-unit or cross-model universality. |
| **Non-F35 Retrospective Captures** (T28, J20, CX-10 — all `sel = 3`) | **1** (shared codebase, single `sel`) | `sel = 3` only (`{0,3,2,1}`) | **`0.1667`** (`1/6`) | `0.6667` | `1.000` | `1.000` | **Consistent with** the F35 rule on `sel = 3`, but **statistically weak** on its own and provides **zero evidence** for `sel ∈ {0, 1, 2}` on legacy models. |

---

## 3. What Remains Required to Establish Family-Wide Statistical Confidence

To move the traversal rule from **"confirmed on F35 RX#1, consistent with legacy `sel=3` captures"** to **"confirmed across the SGF22 family"**, the minimum required tests are:
1. **Non-F35 `sel ∈ {0, 1, 2}` captures or bench probes** (at least 1 non-F35 receiver tested on `sel = 0, 1, 2`, e.g., P-51D / A160 / T28 / F22S).
2. **A second independent F35 receiver unit** (different production batch if available) to rule out unit-specific firmware revision differences.
