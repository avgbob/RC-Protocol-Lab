# Build fidelity audit and R2 correction

**Scope.** Does the compiled firmware contain every intended buildsrc change? The operator found it does not: the SGF22 Option field was absent on the Q X7 (EdgeTX 2.11.4) with image 6673e126. This document reproduces that defect independently, audits every source file against what was compiled, and records the corrected pipeline and image.

**Status.** Build and analysis only. No hardware was flashed and no RF was transmitted. Nothing here is hardware validation.

## 1. Commits and artifacts

| Item | Value |
|---|---|
| Historical hardware-tested image (preserved, not modified) | `consolidated-build/P51_BENCH_CONSOLIDATED_UNVALIDATED_AETR.bin`, 63,060 bytes, SHA-256 `6673e126ed3175ab02c5cb82317fc8a7ddda7a2206071983abcf265d5b126df6`, source c060cb7, artifact commit 3e2156e |
| R2 source commit (pipeline fix, tools, tests; **no buildsrc change**) | `f8055a8eb2b5d9982efe056196969feb3f75405e` |
| R2 image | `consolidated-build-r2/P51_BENCH_CONSOLIDATED_R2_UNVALIDATED_AETR.bin`, 63,060 bytes, SHA-256 `e41004b8e0a93db663ab6face0e4a4c754fa98b18d29dbd6f3e4f7fd675652e4` |
| R2 artifact commit | the commit adding this directory (child of f8055a8) |
| Toolchain | xPack arm-none-eabi-gcc 8.3.1-1.4 (8.3.1 20190703), multi4in1 STM32F1 1.3.1 (platform.txt pinned), MULTI signature `multi-x00001b81-01030477` |

## 2. Root cause, reproduced from compiled output

`build_manual.amalgamate()` (pre-R2) started from `build-base/stock-id-template.cpp`. That file is the Arduino amalgamation of the **stock** sketch. The function replaced only two things from buildsrc:
- `loop()`, from `void loop()` up to `void End_Bind()`;
- the text from the SGF22 `#line 1` marker up to the `SPI.ino` marker.

Every other `.ino` came from the template. `build_bench_reproducible.py`, `build_bench_linux.py` and `build_option_gate_linux.py` all called this function.

The operator's diagnosis is confirmed. Three independent views of the 6673e126 build show the same thing:

| View | Evidence |
|---|---|
| Generated translation unit | `amalgamated.cpp` line 25,986: `{PROTO_SGF22, STR_SGF22, STR_SUBTYPE_SGF22, 6, OPTION_NONE, …}`. There is no `#ifdef P51_DIAG_USB` branch. |
| Preprocessed unit (`g++ -E`) | One SGF22 entry, with `OPTION_NONE`. |
| Linked ELF table | `multi_protocols` is at 0x08010EAB, 0x5F bytes (5 × 19-byte packed `mm_protocol_definition`). The SGF22 row is `61 510e0108 6c0d0108 06 08 …`. Byte 9 is 0x06, which decodes as nbrSubProto 6 and optionType 0 (OPTION_NONE). |
| Flashable image | The same row is at image offset 0xEEBE. It is decoded directly from the `.bin` (`inspect_protocol_table.py - <image>`). |

**How the value reaches the radio.** `Multi_Protos.ino:637` sends `flags | (multi_protocols[i].optionType << 4)` in the protocol list to the radio. `Multiprotocol.h:1314` defines OPTION_NONE as "Hidden field". The firmware advertised a hidden field, and the radio hid it. **No EdgeTX defect is needed to explain the missing field, and none is claimed.**

**Same defect in every earlier image.** Each committed image decodes to OPTION_NONE (`logs/protocol_table.log`):

| Image | Notes |
|---|---|
| 6673e126 (consolidated) | |
| 0d42c629 (Codex option-gate, 35b400c) | Built to expose the Option field, but never contained it |
| 7298e090 / bench-only | Its buildsrc never had the change, so OPTION_NONE was correct for it |

## 3. Section-by-section source-fidelity audit

`tools/audit_source_fidelity.py` splits a generated unit at its `#line 1 "<file>.ino"` markers. It removes only the Arduino-generated prototype block and compares each section with the buildsrc file. Full output: `logs/source_fidelity_audit.log`.

**Historical unit (6673e126, c060cb7 sources).** 119 of 125 `.ino` files were compiled verbatim.

| File | Finding | Compiled effect |
|---|---|---|
| `Multi_Protos.ino` | **Omitted change.** The template's stock text was compiled. The 35b400c `#ifdef P51_DIAG_USB … OPTION_OPTION … #else … #endif` block was absent. | SGF22 advertised OPTION_NONE. **This is the operator's defect.** |
| `SGF22_nrf24l01.ino` | **Misattributed.** The splice began at the SGF22 marker and replaced the marker too. The buildsrc SGF22 text is compiled verbatim, but under `Redpine_cc2500.ino`'s `#line` marker. | Diagnostics, `__FILE__` and DWARF name the wrong file. No code effect: preprocessed tokens and instructions are identical (§5). |
| `Redpine_cc2500.ino` | Stale as a section only: its own text is intact, followed by the misattributed SGF22 text. | None. |
| `SHENQI2_nrf24l01.ino`, `SHENQI_nrf24l01.ino`, `SLT_ccnrf.ino` | **Omitted entirely.** The splice ran from SGF22 to the `SPI.ino` marker and deleted every section between them. | None under the current configuration: all three are `#undef`'d in `_MyConfig.h` (lines 88–91), and the preprocessed token streams are equal. They would fail to compile or link if enabled. |

The same audit gives the same findings for the 35b400c option-gate unit. For 80a675f, `Multi_Protos.ino` is verbatim because that commit had no metadata change; the other five findings are the same.

**Verbatim in all three historical units:**
- the rest of `Multiprotocol.ino`: the serial option decode (`option = rx_ok_buff[3]`, line 1453), `protocol_init`, the `p51_service` prototype and the two-call service block in `loop()`;
- `Telemetry.ino`;
- `XN297_EMU.ino`;
- `NRF24l01_SPI.ino`;
- `Convert.ino`;
- every other `.ino`.

The prototype block is the template's generated block. It is 129 `#line`/prototype pairs, validated in that form. It contains no code. Its `#line` numbers come from the stock sources, so they can be off for diagnostics only (unchanged from before).

**Headers and configuration.** The template contains only `#include` directives, never header text. `build_bench_reproducible.py` now compiles with `-MD`. It fails if any project header resolves outside the source directory. Headers compiled from buildsrc (recorded in `BENCH_PROVENANCE.json`):
- `Multiprotocol.h`
- `_Config.h`
- `_MyConfig.h`, which defines `P51_DIAG_USB`
- `Pins.h`
- `TX_Def.h`
- `Validate.h`
- `iface_*.h`

**Diagnostic service integration** (the `loop()` block) **and the SGF22 implementation** were already compiled from buildsrc, apart from the file attribution above. The 6673e126 timing results apply to that code.

## 4. Pipeline fix (smallest change that guarantees fidelity)

`build_manual.amalgamate()` now does the following (commit f8055a8):
1. It keeps the template's preamble and its generated prototype block. That block is validated as `#line N "file"` + one prototype per pair and closed by `#line 281 "Multiprotocol.ino"`. Any other line aborts the build.
2. It emits **every** `.ino` section as the buildsrc file, byte for byte, in the template's order.
3. It calls `verify_translation_unit()`. That function re-derives each section independently and fails the build unless:
   - all 125 buildsrc `.ino` files are present exactly once;
   - every section equals its file;
   - the preamble is the template's.

The old function is kept as `amalgamate_legacy()`, documented as defective. It is reachable only through `build_bench_reproducible.py --legacy-amalgamation`, so historical images can still be reproduced.

The build also writes these into `BENCH_PROVENANCE.json`:
- `preprocessed.ii`;
- the fidelity report;
- the list of compiled project headers.

The diagnostic architecture and all firmware sources are unchanged.

## 5. Proof of no unintended RF behaviour change

From `logs/reproducibility_and_rf_diff.log`:
- **Image:** historical and R2 differ in **exactly one byte**: image offset 0xEEC7 (flash 0x08010EC7), the SGF22 table entry's nbrSubProto/optionType byte, 0x06 → 0x16. Size is unchanged at 63,060 bytes.
- **Instructions:** `objdump -d` of both ELFs is identical. The sized symbol table (`nm -S`) is identical.
- **Preprocessed tokens:** the only differing line is the SGF22 table entry (OPTION_NONE → OPTION_OPTION).
- **Who reads `option`:** the module always decodes the option byte from MULTI serial byte 3 (`Multiprotocol.ino:1453`), whatever the protocol's optionType. optionType only tells the radio whether to show the field. In the SGF22, XN297_EMU and NRF24l01_SPI code, only the logger reads `option`: the gate `option != 1` and the LOG_METRICS c field. The radio layer never reads it.
- **Intended behaviour change:** the operator can now set Option 1 to switch event recording off, as designed in 35b400c and the consolidated build. That path was untestable on 6673e126.

## 6. Production configuration

A test build with `#define P51_DIAG_USB` removed from a temporary copy of `_MyConfig.h` compiles to 40,948 bytes. Its linked table has SGF22 = OPTION_NONE, and its preprocessed unit contains no `p51_service` (only two unused static declarations). This is a test only: no production artifact was made, and production F35 firmware was not touched.

## 7. Reproducibility

R2 was built twice from two clean worktrees at f8055a8. Both images are `e41004b8…`, 63,060 bytes. `amalgamated.cpp` is identical (`3a18c494…`).

`preprocessed.ii` and `firmware.elf` differ only through absolute worktree paths:
- with linemarkers removed, the preprocessed units are identical;
- with `--strip-debug`, the ELFs are identical.

The same commit with `--legacy-amalgamation` reproduces the historical `6673e126…` byte for byte.

## 8. Regression tests (`tools/test_build_fidelity.py`)

None of these tests read buildsrc text on its own. Each one inspects generated or compiled output.

| Class | Tests |
|---|---|
| TranslationUnit | All 125 sections verbatim. SGF22 metadata in the generated unit is OPTION_OPTION under `P51_DIAG_USB` and OPTION_NONE in `#else`. The legacy unit is flagged with exactly the six findings of §3. A one-character change in XN297_EMU, NRF24l01_SPI, SGF22, Multi_Protos, Multiprotocol, Telemetry or Convert is detected. Code inserted into the prototype block is rejected. Missing and duplicated sections are detected. |
| HistoricalArtifact | 6673e126 is unchanged and decodes as OPTION_NONE. |
| R2Artifact | The R2 image hash matches `EXPECTED_SHA256.txt`. Its SGF22 entry decodes as OPTION_OPTION. It differs from the historical image only in that nibble. |
| CompiledBuilds (needs `P51_BOARD`, `P51_GCC`) | Diagnostic build: ELF table and image are OPTION_OPTION, and the preprocessed unit has a single SGF22 entry with OPTION_OPTION. Production configuration: OPTION_NONE, no `p51_service`. The diagnostic build equals the committed R2 image. `--legacy-amalgamation` reproduces 6673e126. Disassembly is identical between historical and R2, and only one preprocessed line differs. |

The earlier tests `test_option_logging.test_source_uses_live_option…` and `host-harness … test_option_metadata_only_in_diagnostic_build` are source-text checks. They passed while the defect was present. Both are now marked as such. The host harness compiles buildsrc directly, not the amalgamation, so it cannot detect pipeline omissions.

Results: `logs/regression.log`.

## 9. Corrections to earlier statements

| Earlier statement | Correction |
|---|---|
| "`Multi_Protos.ino` … byte-identical to d6c4fbf (hashes in BENCH_PROVENANCE.json)" (CODEX_FINAL_HANDOFF.md, P51_CONSOLIDATED_DESIGN.md) | True of the **source files** only. The compiled unit did not contain the `Multi_Protos.ino` change. `BENCH_PROVENANCE.json` hashed source files, not compiled sections. |
| "Option field advertised only in the diagnostic build — 35b400c" (C1_C12_DISPOSITION.md) | Never compiled into 0d42c629 or 6673e126. It is first compiled in R2. |
| Rebuilds "match exactly" (7298e090, 0d42c629, 6673e126) | These prove reproducibility only, not source fidelity. |
| Option-gate procedure (OPTION_PROPAGATION_AUDIT.md, image 0d42c629) | That image could not show the Option field. Any option-gate result recorded with it reflects whatever option byte the radio sent for a hidden field. Only the module-side LOG_METRICS c value shows what was received. |
