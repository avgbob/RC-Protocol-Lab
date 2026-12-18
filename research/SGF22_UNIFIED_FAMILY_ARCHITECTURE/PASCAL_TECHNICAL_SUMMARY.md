# Technical Summary for Pascal Langer (Ready to Share — Not Posted)

*Prepared from verified measurements in `RC-Protocol-Lab` (`cc0c03e7` + `research/sgf22-unified-family-architecture`).*

### 1. SGF22 Family Architecture — What Is Established `[MEASURED]`
- **Shared OEM protocol lineage across 6 verified variants** (Gen-1: SG F22, ParkTen F22S, KF700 J20, FMS T28; Gen-1.5: SGF22-CX10; Gen-2: SAYZON F35):
  - **Bind RF address:** `C7 95 3C BB A5` (XN297 1 Mbps, scrambled, CRC enabled).
  - **5×4 frequency table `[12..71]`:** Indexed by `row = sum8 % 5` across F22, F22S, J20, T28, and F35 (excludes `SGF22_CX10`, which uses `[55..75]`). Mathematically, Band 3 (`57, 61, 65, 68, 71`) is non-Sturmian (`+4, +4, +3, +3`), so a 20-byte ROM table (or your existing commented piecewise formula) is exact while no single affine floor formula exists.
  - **Identity-derived mod-4 traversal:** `selector = sum8 & 3` (`0: 1324`, `1: 1432`, `2: 1234`, `3: 1423`) matches F35 (TX1, TX2, and 14+ RX-tested IDs including 4 prospective declared tests) and retrospectively matches stock captures of FMS T28 (`0D B6`), KF700 J20 (`00 0B`), SG F22 (`1F 61`), and SGF22-CX10 (`4C D7` after correcting XN297Dump Bug 1) — combined `p = 3.57 × 10^-6` across 7 non-derivation tests.
  - **Caveat:** Outside F35, all raw stock captures so far are `sel = 0` or `sel = 3` (no `sel = 1/2` non-F35 raw stock logs yet), so **we do NOT recommend enabling mod-4 traversal on legacy Gen-1 subprotocols yet** without a quick F22S/T28/J20 receiver check.

### 2. SAYZON F35 V13 Status (PR #1231)
- **Production `F35_V13_AETR.bin`** passed **5/5 pre-registered functional bench checks** on Dec 17 (bind, telemetry, control surfaces across DESC/ASC/REV orders, RX & TX power-loss reconnect without rebind; operator observations on bench, not flight validation).
- **Dec 17 confirmation run** confirmed the 40–42 ms RX step-scan model (`log-LR >= 70.8`), found **0 failed blackout recoveries** in 48 trials, and found **no statistically detectable V11 vs V13 blackout difference** (`−1.2 ms, p = 0.875`, 95% CI `−11.7 to +9.3 ms`). We claim **factory protocol fidelity** for V13 — NOT single-channel recovery speedup or RF superiority.
- **Timing constants `W520, P95, D600, R700, 3970 µs, 15910 µs`** remain unchanged.

### 3. Flash Budget & Refactoring Recommendation
- Isolated compile-size benchmarks show that a **fully parameterized profile engine (Arch C) INCREASES flash (+5.8% ROM, 2× RAM)** for 6 subprotocols and hurts T18 / T-Lite AIR budgets.
- **Keep the current V13 structure (Arch A) for PR #1231** (zero regression risk to legacy subprotocols). If a second Gen-2 aircraft (e.g., `#1195` Sayzon V214 P-51D / A160) later proves to share the F35 transport, extracting shared init/math helpers (**Arch B, −2.7% ROM**) plus a tiny Gen-2 config struct is the clean path.

### 4. Unrelated Tooling Finding Worth a 2-Line Upstream Fix
- `XN297Dump_nrf24l01.ino` on `master` has two small Phase-3 AUTO bugs (`86778c59` missing `packet_count = 0` on timeout; `190ebaef` missing `continue;` after `i = 0`) that caused false "Channel order:" summaries (e.g., CX-10 `4C D7`).
