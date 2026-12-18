# Frequency Table Reconciliation: `5 + 4r + offsets[c]` vs. Canonical `12, 42, 27, 57`

**Verification Script:** `hopdiag_discovery/reconcile_freq.py`  
**Output Artifact:** `benchmarks/freq_reconciliation.json`  
**Verdict:** **Confirmed Prose Transcription Error** in four markdown files of commit `9786c4e2` (branch `research/sgf22-unified-family-architecture`); **not** a different hardware table and **not** a coordinate transformation.

---

## 1. Side-by-Side Matrix Comparison

### Canonical SGF22 Table (`SGF22_nrf24l01.ino` & `benchmark_freq_formulas.py`)
```text
row 0: [12, 42, 27, 57]   (0x0C, 0x2A, 0x1B, 0x39)
row 1: [15, 45, 30, 61]   (0x0F, 0x2D, 0x1E, 0x3D)
row 2: [18, 49, 33, 65]   (0x12, 0x31, 0x21, 0x41)
row 3: [21, 52, 36, 68]   (0x15, 0x34, 0x24, 0x44)
row 4: [24, 55, 39, 71]   (0x18, 0x37, 0x27, 0x47)
```

### Erroneous Prose Matrix Reported in `9786c4e2` Markdown
`5 + 4*r + {0, 17, 36, 53}[c]` (+1 at `(r=2, c=1)`):
```text
row 0: [ 5, 22, 41, 58]
row 1: [ 9, 26, 45, 62]
row 2: [13, 31, 49, 66]
row 3: [17, 34, 53, 70]
row 4: [21, 38, 57, 74]
```

---

## 2. Programmatic Equivalence Check (`reconcile_freq.py`)

| Check | Result |
|---|---|
| Exact cell-by-cell matches | **0 / 20** |
| Global constant-shift match | `False` |
| Global 1D affine transformation match | `False` |
| Column-0 row step (prose vs. canonical) | `[4, 4, 4, 4]` vs. `[3, 3, 3, 3]` |
| Coordinate transformation? | **`False`** |

---

## 3. Root Cause & Re-Verification on Canonical Table

1. **What actually compiled in `9786c4e2`:** Inspection of `research/SGF22_UNIFIED_FAMILY_ARCHITECTURE/followup/scripts/benchmark_freq_formulas.py` and `data/freq_formula_benchmark.json` confirms that all 8 compiled C candidates (`F0`–`F7`) on STM32 Cortex-M3 and AVR tested the **canonical `{12, 42, 27, 57}` table**.
2. **Where the error occurred:** Only the prose summaries in four markdown files (`FREQUENCY_FORMULA_SENSITIVITY.md`, `ENGINEERING_RECOMMENDATION.md`, `ADVERSARIAL_REVIEW.md`, `PROTOCOL_ANCESTRY_QUALIFICATION.md`) fabricated the `5 + 4r` matrix when describing the benchmark.
3. **Independent recovery by `hopdiag_discovery/frequency.py`:** Running our unbiased symbolic regression directly on the canonical `{12, 42, 27, 57}` table recovers the exact 20/20 piecewise formula:
   ```text
   b0 = 12 + 3*r
   col[0] = b0
   col[1] = b0 + 30 + (r >= 2)
   col[2] = b0 + 15
   col[3] = b0 + 45 + (r >= 1) + (r >= 2)
   ```
4. **Impact on firmware recommendation:** Unchanged—on the canonical `{12, 42, 27, 57}` table, the 20-byte ROM LUT (`F0`) remains smaller and faster on both STM32 (36 B / 5 insns vs. 46 B / 20 insns) and AVR (46 B / 13 insns vs. 48 B / 24 insns).
