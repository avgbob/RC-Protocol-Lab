# CODEX_FINAL_HANDOFF: P51 consolidated corrective implementation

> **R2 correction (build fidelity).** The image `6673e126` built from `c060cb7` did **not** contain the `Multi_Protos.ino` change. The pre-R2 amalgamation compiled only `loop()` and the SGF22 section from buildsrc, and took everything else from the stock template. The SGF22 table therefore advertised OPTION_NONE, and the operator saw no Option field. The statement in §2 that `Multi_Protos.ino` is "byte-identical … (hashes in BENCH_PROVENANCE.json)" is about **source files**, not about what was compiled.
>
> - **Fix:** source commit `f8055a8`. The amalgamation is now source-faithful and gated, and there are compiled-metadata regression tests.
> - **Corrected image:** `consolidated-build-r2/P51_BENCH_CONSOLIDATED_R2_UNVALIDATED_AETR.bin`, SHA-256 `e41004b8e0a93db663ab6face0e4a4c754fa98b18d29dbd6f3e4f7fd675652e4`, 63,060 bytes. It differs from 6673e126 in one data byte, with identical instructions.
> - **Evidence:** `consolidated-build-r2/BUILD_FIDELITY_AUDIT.md`.
> - **Operator steps:** `consolidated-build-r2/OPERATOR_VALIDATION_R2.md`.
>
> 6673e126 and its directory are preserved unchanged as the hardware-tested baseline.


## 1. Branch and commits

| Item | Value |
|---|---|
| Branch | `claude/p51-diagnostic-corrective-implementation` |
| Parent | Codex `d6c4fbf` (branch tip of `codex/p51-configurable-diagnostic-audit`, 2026-12-21) |
| Source commit | `c060cb7ef03637de944012001d3278f4ccf64e44` (firmware, recorder, tests, docs) |
| Build-artifact commit | the commit containing this file (binary, provenance, logs, handoff) |

**The branch has not been pushed.** This session's GitHub connector returned `403 Resource not accessible by integration` on branch creation, and the session git proxy is read-only. The work is delivered as:
- `p51-claude-consolidated.bundle`: exact commits, so commit IDs and therefore the build provenance are preserved;
- a `git format-patch` series;
- a zip.

To publish without rewriting anything:

```sh
git fetch p51-claude-consolidated.bundle claude/p51-diagnostic-corrective-implementation:claude/p51-diagnostic-corrective-implementation
git log --oneline -3 claude/p51-diagnostic-corrective-implementation   # c060cb7 must be the source commit
git push origin claude/p51-diagnostic-corrective-implementation
```

Do not use `git am` if the provenance should keep `c060cb7`: `git am` creates new commit IDs.

## 2. What was implemented

All firmware changes are in `buildsrc/Multiprotocol/SGF22_nrf24l01.ino` (+284/−39). `Multiprotocol.ino`, `XN297_EMU.ino`, `NRF24l01_SPI.ino` and `Multi_Protos.ino` are byte-identical to `d6c4fbf` (hashes in `BENCH_PROVENANCE.json`).

| Area | What changed |
|---|---|
| Capture integrity (C1, C6, C8) | Queued records are kept across a disconnect within one experiment. EPOCH (at `F35_init`) discards and counts an earlier experiment's records. A SESSION marker carries backlog, pre-connection drops, partial-line loss and reason, and starts with a leading `\n`. Records lost in flight are counted. Marker lines carry the next sequence number and do not consume one. |
| Instrumentation (C5) | `p51_service` max and p99, callback lateness (TCNT1−OCR1A in `SGF22_callback`), USB bytes, high-water, drops, partial losses. LOG_TIMING and LOG_COUNTS every second even under load. The logging-off window is frozen and reported once after re-enable (OFF_TIMING, OFF_COUNTS). Codex's option-1 discard is kept and its discards are counted as suppressed. |
| Passive A1 completion (C3) | A1_TX_LATCHED: one STATUS read before the next TX_EN, and at the first flight send for the last A1. |
| Listening presets (C2) | No power-down on an A1 TX timeout. `TXRX_OFF`→`TX_EN` after the RX window. |
| RX09 (C7) | Added: RX00 with power-down after each A1 once TX_DS is seen at +600 µs; no truncation. |
| Recorder | `diagnostic.ConsolidatedProgress` (the legacy `Progress` is unchanged) and `consolidated-build/bench_recorder.py`: hash check, tail drain, `--pause` for backpressure tests, per-chunk host times. `analyze_capture.py` added. |
| Tests | `host-harness/`: compiles the real SGF22/XN297/NRF24 sources and V13 `0030585a` on the host and runs them through a port of `loop()`. `test_scheduler_service.py` corrected. `verify_stage1/3/6` updated; stage 6 takes `P51_MULTI_REPO`. |
| Documents | `consolidated-build/P51_CONSOLIDATED_DESIGN.md`, `C1_C12_DISPOSITION.md`, `OPERATOR_VALIDATION_CONSOLIDATED.md`. Correction notes prepended to `LOGGER_REVIEW_CHECKPOINT.md` and `INDEPENDENT_AUDIT_FOLLOWUP.md`. Independent review preserved in `independent-review/` with `ERRATA.md`. |

## 3. Independent findings resolved

C1, C2, C3, C5, C6, C7, C8, C9, C10, C11 and C12 are resolved. Source locations and regression tests are listed in `consolidated-build/C1_C12_DISPOSITION.md`.

## 4. Deferred or rejected, and why

| Item | Disposition |
|---|---|
| **C4: `Multiprotocol.ino` lines 803–806 comment** ("At most two 64-byte USB chunks per idle interval") | Deferred. The comment is wrong, but changing it alters the file and the image hash. Documents and tests are corrected. If wanted, make this comment-only edit in the next rebuild (it does not change behaviour): `// Up to two calls per Update_All pass inside the repeating wait loop; each starts only with > 1500 us left.` |
| RX10, forced ACK, synthetic replies | Not implemented (not authorised). The previous review's bench plan T1, T3 and T4 proposals are withdrawn (ERRATA E3). |
| Plain `bcb056c` keep-on-disconnect; "identical to V13" | Refined (ERRATA E4, E5): epoch flush added; register writes identical, timing not. |
| Throughput threshold 15 kB/s | Withdrawn. Replaced by U-1 ≥ 25 kB/s backlog drain plus U-2 (design §8). The earlier "loss below about 16 kB/s" was a model artifact (ERRATA E1). |

## 5. What was actually verified

| Check | Command or evidence | Result |
|---|---|---|
| Static source assertions | `verify_stage1`–`4` | exit 0 |
| Package and provenance | `verify_stage6` | exit 0 |
| Codex models | `test_scheduler_service` 14, `test_option_logging` 5, `test_recorder` 11 | all OK |
| **Executed real source** | `host-harness`: 40 firmware + 3 recorder-replay tests | all OK |

All of this is in `consolidated-build/logs/regression.log`, run from a clean worktree at `c060cb7`.

**The executed-source tests cover:**
- Register-write fidelity: exact presets RX00, RX01, RX05 against V13 `0030585a` have identical SPI writes; the only additions are 14 STATUS reads.
- Passive TX_DS (completed and not-completed cases).
- RX09 and listening-preset register sequences, timeout paths, and the absence of any PRX→PTX switch.
- Identities, CRCs and hops for all ten presets.
- Reconnect-only presets.
- Option transitions and the logging-off window.
- Pre-capture, earlier-experiment, in-capture, suppressed, tail and partial-line accounting.
- Unusual replies and sequence wrap.
- The scheduler structure: call count bounded by time, and the per-call deadline check.

**Compilation succeeded.** Pinned xPack ARM GCC 8.3.1-1.4 (linux-x64 archive SHA-256 `31338c3b…`, matches the board index) and multi4in1 STM32F1 1.3.1 (archive `1b95420a…`, `platform.txt` `a82b073a…`, matches `BUILD_PROVENANCE.json`), with Codex's pinned objects and `bootloader_20.ld`.

| Toolchain check | Result |
|---|---|
| Rebuild of `80a675f` | **bit-exact** to `7298e090…` (61,556 bytes) |
| Rebuild of `35b400c` | **bit-exact** to `0d42c629…` (61,588 bytes) |
| Two builds of `c060cb7` | identical |

Rebuild log: `consolidated-build/logs/reproduce_previous_images.log`.

## 6. What remains modelled

All timing in the harness comes from named models (the real source runs in zero simulated CPU time):
- callback, `Update_All`, `snprintf` and CDC copy costs;
- USB host drain;
- radio completion: 500 µs, from the calibration report;
- reply visibility: 932 µs;
- aircraft behaviour.

The derived figures that rest on these models:
- the 9.9 kB/s realistic stream;
- the about 10 kB/s loss threshold;
- the call counts per gap.

None of this establishes RF timing safety.

## 7. What remains physically unverified

All of these are unverified on hardware:
- the consolidated image itself;
- real `p51_service` duration and callback lateness;
- USB drain rate;
- sustained full-rate logging;
- passive TX_DS on hardware;
- the physical effect of the listening-preset power-down blip and of RX09;
- any P-51 behaviour.

## 8. Compilation status

**Succeeded.**

| Item | Value |
|---|---|
| Image | `consolidated-build/P51_BENCH_CONSOLIDATED_UNVALIDATED_AETR.bin` |
| SHA-256 | `6673e126ed3175ab02c5cb82317fc8a7ddda7a2206071983abcf265d5b126df6` |
| Size | 63,060 bytes (limit 120,808) |
| Trailer | `multi-x00001b81-01030477` |
| Source | `c060cb7`, clean tree |
| Recorder | `consolidated-build/bench_recorder.py` |

**Deviation from the original Windows build (unchanged from Codex's Linux builds):**
- linux-x64 xPack instead of win32;
- the signature is appended directly instead of being produced by `do_version.exe`.

The rebuild of Codex's two images shows this route is bit-identical to Codex's established Linux route.

## 9. Build commands

Only needed to rebuild:

```sh
cd p51-v13
python3 build_bench_reproducible.py --board <…>/packages/multi4in1/hardware/STM32F1/1.3.1 \
  --gcc <…>/xpack-arm-none-eabi-gcc-8.3.1-1.4/bin --out consolidated-build --name P51_BENCH_CONSOLIDATED_UNVALIDATED_AETR.bin
```

**Inputs:**
- Board package: `DIY-Multiprotocol-TX-Module-Boards/archives/package_multi_4in1_stm32_board_v1.3.1.tar.gz`, extracted to `…/STM32F1/1.3.1`.
- GCC: `xpack-arm-none-eabi-gcc-8.3.1-1.4-linux-x64.tar.gz`.

**Expected SHA-256:** `6673e126…df6`.

## 10. Remaining tasks for Codex

1. Publish the branch from the bundle (section 1) if the operator has not done so.
2. Independent implementation audit of `git diff d6c4fbf c060cb7 -- p51-v13/buildsrc p51-v13/contributor-kit/diagnostic.py`. Focus on:
   - marker sequence semantics (§1 of the design);
   - `p51_new_epoch` accounting;
   - the 0→1/1→0 option transitions;
   - the CONFIRM path edits at SGF22 lines 914–1027.
3. Optional: confirm `6673e126…` in Codex's own environment with `build_option_gate_linux.py`-equivalent paths.
4. After hardware Stage A/B, review the captures with `analyze_capture.py`. Change nothing before Stage A.

## 11. Hardware validation steps for the operator

Follow `consolidated-build/OPERATOR_VALIDATION_CONSOLIDATED.md`:
- **Stage A** (transmitter-only screening, about 20 min).
- **Stage B:**
  - B-1 logging on/off lateness;
  - B-2 backpressure with real A0-loop records;
  - B-3 disconnect;
  - B-4 optional full-rate run with the local F-35, which rebinds the F-35 to RX01's identity.
- **Stage C** logic analyzer: only if the SPI pads are reachable without disassembly.

That takes one flash.

## 12. Conditions before contributor testing

1. Image hash verified.
2. Stage A all pass.
3. L-1, L-2, L-3, R-1, R-2, U-1, C-1 and C-2 pass.
4. U-2 and F-1 pass, or are explicitly accepted as unverified. Without the F-35 run they can only be established on the P-51.
5. Codex audit (item 10.2) has found no blocking defect.
6. The contributor has the safety setup and the stock transmitter.
7. The contributor follows Stage D in order and stops at the first decisive result.
