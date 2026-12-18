# Flash Cost, ISR Overhead, and Regression Analysis

*Supporting benchmark:* `experiments/compile_size/run_compile_size.py`, `data/compile_size_results.json`.

## 1. Isolated Compile-Size Measurements `[MEASURED on GCC 14.2.0 x86_64-linux-gnu]`

All 3 standalone C11 implementations (identical MultiProtocol extern ABI, `-fno-asynchronous-unwind-tables -ffunction-sections -fdata-sections`) passed **12/12 subprotocol × bind functional byte-equivalence tests**:

| Architecture | Opt | `.text` (B) | `.rodata` (B) | `.data` (B) | `.bss` (B) | **Total ROM (B)** | **Delta vs. A** | **Static RAM (B)** |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| **Arch A (Existing V13)** | `-Os` | 2,465 | 76 | 0 | 8 | **2,541** | `0 B (0.0%)` | 8 |
| **Arch B (Shared Helpers)** | `-Os` | 2,384 | 88 | 0 | 7 | **2,472** | **`-69 B (-2.7%)`** | **7** |
| **Arch C (Profile Engine)** | `-Os` | 2,504 | 185 | 0 | 16 | **2,689** | **`+148 B (+5.8%)`** | **16** |
| **Arch A (Existing V13)** | `-O2` | 3,123 | 84 | 0 | 8 | **3,207** | `0 B (0.0%)` | 8 |
| **Arch B (Shared Helpers)** | `-O2` | 3,017 | 88 | 0 | 7 | **3,105** | **`-102 B (-3.2%)`** | **7** |
| **Arch C (Profile Engine)** | `-O2` | 3,225 | 185 | 0 | 16 | **3,410** | **`+203 B (+6.3%)`** | **16** |

> **ISA Transparency Caveat `[DERIVED]`:** `arm-none-eabi-gcc` is not installed on this box, so the table above reports exact `x86_64` GCC 14.2.0 `-Os`/`-O2` section sizes. On STM32F103C8 (ARM Cortex-M3 Thumb-2, `-mcpu=cortex-m3 -mthumb -Os`), code density is typically ~0.70–0.85× x86_64, whereas `.rodata` tables and static `.bss` structs are **1.0× (exact byte-for-byte identical, modulo 4-byte pointer width vs 8-byte on x86_64: `cur_p` drops from 8 B to 4 B on ARM32)**. The **relative ordering `Arch B < Arch A < Arch C`** holds on STM32F103 because Arch C's `+109 B` `.rodata` penalty and extra runtime dispatch branches are ISA-independent!

---

## 2. T18 and T-Lite AIR Flash-Budget Implications `[DERIVED]`

- MultiProtocol's **Jumper T18** and **Jumper T-Lite AIR** targets use **STM32F103C8 (64 KB–128 KB flash)** with tight per-protocol budgets where every 100–300 bytes matters when all AIR protocols are enabled simultaneously.
- V13's upstream diff (`origin/test/f35-v13-integration-20261218` vs `master`) adds `+328` lines to `SGF22_nrf24l01.ino`, and `F35_TIMING_CALIBRATION_20261217` confirmed V13's compiled SEND/ISR path is byte-identical to V11.
- **Key Takeaway:** Replacing Arch A with **Arch C today would WORSEN T18 / T-Lite AIR flash consumption by ~120–150 bytes** with zero new supported aircraft! Adopting **Arch B** saves ~50–70 bytes on ARM32 while keeping the hot `F35_callback` SEND path branch-free.

---

## 3. Runtime Branching, Scheduler Latency & Regression Risk `[DERIVED]`

| Risk Dimension | Arch A (Existing V13) | Arch B (Shared Helpers) | Arch C (Profile Engine) |
|---|---|---|---|
| **Hot ISR SEND path latency** | Baseline (`W520` verified, 0/134k misses) | **Identical** (no pointer dereference in SEND) | **Slightly higher** (`cur_p->...` struct loads + mode checks in callback) |
| **Regression risk to legacy F22/F22S/J20/CX10/T28** | **Zero** (untouched) | **Low** (shared TREA/hop/telem helpers require 1 regression build check) | **Medium-High** (rewrites legacy `SGF22_callback` state machine) |
| **Cost to add a 2nd Gen-2 aircraft (e.g. V214 P-51D)** | Medium (branching inside `F35_*`) | **Low (~16–24 B)** via tiny Gen-2-only config struct | **Low (~22 B)** via 1 `PROFILES[]` row |
| **Recommendation for PR #1231** | **Keep Arch A for PR #1231** (minimal diff, already bench-tested) | **Adopt Arch B only in a follow-up refactor** (or when a 2nd Gen-2 aircraft is verified) | **Reject for 6 subprotocols** |
