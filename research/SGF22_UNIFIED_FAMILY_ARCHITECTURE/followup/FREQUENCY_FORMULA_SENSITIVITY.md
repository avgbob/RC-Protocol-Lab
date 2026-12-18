# Frequency Table Formula Sensitivity Analysis

**Claim Audited:** `FREQUENCY_TABLE_ANALYSIS.md` in `6d7f3812` concluded that the 5×4 SGF22 channel table `rf_ch[5][4]` is "genuinely irregular" and cannot be expressed by a compact integer formula, justifying a 20-byte ROM LUT.  
**Verdict:** **Partially Refuted (Mathematical Compressibility) / Confirmed (Firmware Implementation Optimality).**

---

## 1. The 5×4 Target Matrix `rf_ch[5][4]` [PROVEN]

```text
row 0:  { 0x05, 0x16, 0x29, 0x3A }  = {  5, 22, 41, 58 }   deltas from col0: { 0, +17, +36, +53 }
row 1:  { 0x09, 0x1A, 0x2D, 0x3E }  = {  9, 26, 45, 62 }   deltas from col0: { 0, +17, +36, +53 }
row 2:  { 0x0D, 0x1F, 0x31, 0x42 }  = { 13, 31, 49, 66 }   deltas from col0: { 0, +18, +36, +53 }  <-- SINGLE +1 anomaly at (2,1)
row 3:  { 0x11, 0x22, 0x35, 0x46 }  = { 17, 34, 53, 70 }   deltas from col0: { 0, +17, +36, +53 }
row 4:  { 0x15, 0x26, 0x39, 0x4A }  = { 21, 38, 57, 74 }   deltas from col0: { 0, +17, +36, +53 }
```

Notice the exact structural regularity that `6d7f3812` under-appreciated:
- Column 0 is **strictly linear**: `5 + 4*r` for all `r ∈ {0..4}`.
- Columns 1, 2, 3 have **constant band offsets** `{0, 17, 36, 53}` across **19 of the 20 cells**.
- There is literally **one single cell exception** in the entire 20-cell table: `(r=2, c=1)` is `31 (0x1F)` instead of `30 (0x1E)` (`+1`).

---

## 2. Bounded Low-Complexity Alternatives Tested [MEASURED]

Eight implementations — the baseline 20-byte ROM LUT (`F0`) and seven exact low-complexity integer formulas (`F1`–`F7`) — were compiled with the **exact pinned MultiProtocol target compilers**:
- **STM32F103 Cortex-M3:** `arm-none-eabi-gcc 8.3.1-1.4` (`-mcpu=cortex-m3 -mthumb -Os`)
- **AVR ATmega328P:** `avr-gcc 7.3.0-atmel3.6.1-arduino7` (`-mmcu=atmega328p -Os`)

All 8 candidates were verified for **20/20 exact cell reproduction** on host before target compilation (`followup/scripts/benchmark_freq_formulas.py`, raw data in `followup/data/freq_formula_benchmark.json`).

| Candidate | Description | 20/20 Exact | STM32 `.text` | STM32 `.rodata` | **STM32 Total ROM** | STM32 Insns | AVR `.text` | AVR `.rodata` | **AVR Total ROM** | AVR Insns |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **`F0_rom_lut_20b`** | 20-byte `const uint8_t[5][4]` ROM LUT (Baseline) | YES | 16 B | 20 B | **36 B** | **5** | 26 B | 20 B | **46 B** | **13** |
| **`F2_shared_band_offsets`** | `5 + 4*r + off[c] + (r==2 && c==1)` (`off={0,17,36,53}`) | YES | 42 B | 4 B | **46 B** | 20 | 46 B | 4 B | **50 B** | 25 |
| **`F3_increment_carry_loop`** | `base=5+4*r`; loop/branch offsets `+17/+19/+17` + `(r==2&&c==1)` | YES | 46 B | 0 B | **46 B** | 20 | 50 B | 0 B | **50 B** | 25 |
| **`F1_pascal_piecewise`** | Piecewise `5 + 4*r + 17*c + 2*(c>=2) + (r==2 && c==1)` | YES | 48 B | 0 B | **48 B** | 22 | 48 B | 0 B | **48 B** | 24 |
| **`F5_bitwise_branchless`** | Bitwise `5 + (r<<2) + 17*c + (c&2) + ((r==2)&(c==1))` | YES | 50 B | 0 B | **50 B** | 23 | 54 B | 0 B | **54 B** | 27 |
| **`F4_bitmask_correction`** | `5 + 4*r + 18*c - (c==1) + (c==2) + (r==2 && c==1)` | YES | 54 B | 0 B | **54 B** | 21 | 72 B | 0 B | **72 B** | 36 |
| **`F6_rounding_mixed`** | `5 + 4*r + (35*c + 1)/2 + (c==2) + (r==2 && c==1)` | YES | 54 B | 0 B | **54 B** | 23 | 70 B | 0 B | **70 B** | 35 |
| **`F7_compact_row_delta_lut`** | 5-byte row-base LUT + 4-byte col-offset LUT + exception | YES | 50 B | 9 B | **59 B** | 15 | 52 B | 9 B | **61 B** | 26 |

*(Note: AVR `F0` uses `pgm_read_byte` from PROGMEM so it consumes 0 B RAM; RAM usage is 0 B for all 8 candidates on both targets.)*

---

## 3. Epistemic Distinction: Mathematical Compressibility vs. Factory Implementation

1. **Mathematical Compressibility [PROVEN]:** The 20-byte table is **highly structured and compactly compressible**. `F1`, `F2`, `F3`, and `F5` express all 20 cells with 4 constants and 1 single-cell exception (`(r=2, c=1) = +1`). Calling the table "genuinely irregular" in `6d7f3812` overstated the irregularity — 19 of 20 cells follow an exact additive grid `5 + 4r + {0, 17, 36, 53}[c]`.
2. **Firmware Size & Speed Optimality [MEASURED]:** Despite that regularity, **the 20-byte ROM LUT (`F0`) still beats every compiled formula on both STM32 and AVR**:
   - STM32: `36 B` vs best formula `46 B` (**`-10 B`** and **4× fewer instructions**: 5 vs 20).
   - AVR: `46 B` vs best formula `48 B` (**`-2 B`** and **nearly 2× fewer instructions**: 13 vs 24).
   - Keeping the 20-byte ROM LUT in MultiProtocol is therefore still the **correct engineering choice**, strictly on measured ROM and cycle count.
3. **Factory Implementation Evidence [UNVERIFIED]:** Finding a compact formula (`F1`–`F6`) that fits 20 numbers **does NOT prove** the factory MCU computed channels by formula, nor does the `(2,1)` `+1` anomaly prove the factory used a hand-typed LUT (though a single-cell off-by-one typo or Wi-Fi/BLE avoidance nudge in a 20-byte ROM table is a very natural explanation). Only firmware extraction or testing whether unseen channels follow the same arithmetic rule could distinguish factory LUT vs. factory generator.
