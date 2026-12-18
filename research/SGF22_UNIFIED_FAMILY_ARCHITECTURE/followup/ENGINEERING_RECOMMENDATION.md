# Final Engineering Recommendation & Direct Answers to the 8 Questions

**Bottom-Line Engineering Decision:**
1. **Keep the 20-byte `rf_ch[5][4]` ROM LUT** (proven smallest and fastest on both STM32 and AVR).
2. **Reject Architecture C (Profile Engine)** (larger on every target, +8 B STM32 RAM, and silently diverged on `SGF22_CX10` telemetry state).
3. **Adopt Architecture B (Shared Helpers) ONLY as an optional clean-up when adding a 7th subtype (e.g., P-51D/A160)** — do **not** churn PR #1231 now, because Arch B saves only **44–64 B** on STM32 and **does not fix T18 (+580 B) or T-Lite (+644 B) AIR flash overruns**.
4. **Retract the pooled `p = 3.57 × 10^-6` statistic**; report F35 single-RX prospective `p = 7.72 × 10^-4` (Bonferroni `M=10`: `0.00772`) and non-F35 retrospective `p = 0.1667` separately.

---

## Direct Answers to All 8 Required Final Questions

### Q1. Is the 5×4 frequency table truly irregular, or is there a compact formula — and should MultiProtocol use the LUT or a formula?
- **Mathematical status:** **Not irregular.** 19 of 20 cells follow the exact additive grid `5 + 4r + {0, 17, 36, 53}[c]`, with a single `+1` anomaly at `(r=2, c=1) = 0x1F`. Compact integer formulas (`F1`–`F5`) reproduce all 20 cells exactly.
- **Firmware decision:** **Keep the 20-byte ROM LUT (`F0`).** On pinned target compilers, `F0` is **36 B** (5 insns) on STM32 vs. **46 B** (20 insns) for the smallest formula (`F2`/`F3`), and **46 B** (13 insns) on AVR vs. **48 B** (24 insns) for `F1`.
- **Epistemic boundary:** Formula compressibility does **not** prove how the factory MCU generated the channels.

### Q2. What is the honest statistical confidence in the traversal rule `sel = (id[2]+id[3]) % 4`?
- The pooled `p = 3.57 × 10^-6` from `6d7f3812` is **retracted** (invalid pooling of retrospective `sel=3` captures with single-unit prospective F35 tests).
- **F35 RX#1 (4 prospective trials, `sel ∈ {0,1,2,3}`):** Strong single-unit evidence: unadjusted `p = 7.72 × 10^-4` (conservative `M=10` Bonferroni bound **`0.00772`**).
- **Non-F35 legacy models (T28, J20, CX-10 — all retrospective, all `sel=3`):** Weak independent evidence (**`p = 1/6 = 0.1667`** assuming shared codebase) and **zero evidence** for `sel ∈ {0, 1, 2}`.

### Q3. How do Architectures A, B, and C compare on real MultiProtocol STM32 and AVR builds?
- Measured across **30 full MultiProtocol builds** (pinned `arduino-cli 0.32.2`, `multi4in1:STM32F1@1.3.1`, `multi4in1:avr@1.1.1`):
  - **Arch B (Shared Helpers):** Saves **44–64 B** flash on STM32 (0 B RAM delta) and **178–198 B** on AVR; **100% byte-identical** to Arch A across all **6,445 events** on all 6 subtypes.
  - **Arch C (Profile Engine):** **Adds +56 to +72 B** flash and **+8 B** RAM on STM32, **adds +48 to +102 B** flash on AVR, and **silently diverged** from Arch A's telemetry state machine on `SGF22_CX10`.

### Q4. Does Architecture B practically reduce the T18 / T-Lite AIR flash overruns?
- **NO.** T18 5-in-1 AIR overflows by **+580 B** (telem ON) / **+164 B** (telem OFF); T-Lite 5-in-1 AIR overflows by **+644 B** (telem ON) / **+228 B** (telem OFF). Arch B trims only **60 B** (telem ON) / **44 B** (telem OFF) — leaving both targets **120–584 B over the 120,808 B board limit**.

### Q5. Does current evidence prove a single-OEM protocol lineage?
- **NO.** Current evidence proves shared XN297 framing, shared 5×4 LUT, and shared 12-byte TREA-CRC8 conventions, but **cannot distinguish** single-OEM lineage (H1) from a shared chipset-vendor / RF-module reference SDK reused across unrelated OEMs (H2).

### Q6. How did the frozen P-51D / A160 predictions hold up against upstream `#1195`?
- `P51_A160_FROZEN_PREDICTIONS.md` remains untouched (SHA-256 verified). Against `#1195`: **0 predictions were contradicted**, **1–2 broad structural predictions were confirmed** (XN297 family, 12-byte TREA framing), and **4 of 6 remain untestable/ambiguous** from `#1195` alone (requiring the 4-step bench plan in `P51_A160_MINIMUM_TEST_PLAN.md`).

### Q7. Is Generalized HOPDIAG worth building, and is "~20 minutes per new variant" realistic?
- **Worth building (Staged):** **Yes, Stage 1 only** (parameterized SGF22-family adapter preserving all `3.4.1` firmware safety interlocks) when the next SGF22-family plane is ready for bench testing. Defer Stage 3 (multi-chip) until needed.
- **Time estimate:** "~20 minutes" is realistic **only** for a confirmed SGF22-family subtype with known bind address and Enhanced ACK (**20–35 min**). Unknown XN297 planes take **45–105 min**; non-XN297 chips take **hours to days**.

### Q8. What should be done next vs. left alone?
- **Leave PR #1231 / V13 untouched** (do not refactor for 60 B of STM32 flash).
- **Do not implement Arch C** or replace the 20-byte LUT.
- **Highest-value next empirical step (when hardware is available):** Run a 4-selector (`sel ∈ {0,1,2,3}`) bench test on one non-F35 SGF22-family receiver (e.g., P-51D/A160/T28) and a second F35 RX unit.
