# P51 investigation: read-only inventory (20 Dec 2026)

Sources consulted (read only, nothing modified):
- `P51_forensics_20261220_v3_closing.zip` (SHA-256 `1aefea54…`): forensic report, closing addendum, scripts, supplied exports
- `P51_V13_DIAGNOSTIC_KIT_20261220.zip` (SHA-256 from kit staging): 4 firmware images, logger, build manifests
- RC-Protocol-Lab integration commit `63c8ff0` on `research/hopdiag-ng-irx4-beta`: P-51 fixtures, test, handoff
- RC-Protocol-Lab `research/duet-p51-forensics-20261220` branch (tip `dc56677c`, 4 commits ahead of `63c8ff0`): Duet forensics, independent decode, pipeline replay verification
- avgbob/DIY-Multiprotocol-TX-Module `experimental/p51-stock-compatibility` branch (tip `595400da`, 3 commits ahead of V13 `0030585a`): P51 candidate subtype, CI workflow, manifest
- Diagnostic export `P51-Diagnostic-Export-20261221_093358.zip` (SHA-256 `866a73e7…`): 6 bench runs with contributor logs

## Diagnostic firmware variants

All four diagnostic images share the same V13 SGF22 source file (git blob `5b1602aa…`, file SHA-256 `06c733b4…`).
That blob is byte-identical at commits `0030585a` (V13 as cited in the kit manifests as `source_sha256`) and `6a9cb5a7` (the commit the kit manifests name as `v13_commit`). Three images share one diagnostic source hash (`f5547b77…`); STOCK_HANDSHAKE has a different one (`168059f3…`), indicating additional patching for the two extra A0s.

All binary hashes in `SHA256SUMS.txt` verified against the kit's `.bin` files.

| Variant | File | Bytes | Identity method | A0→A1 behavior | A1 reception | Binary SHA-256 | Build source available |
|---|---|---:|---|---|---|---|---|
| STOCK_HANDSHAKE | `P51_V13_STOCK_ID_AETR.bin` | 60,116 | generated (dynamic) | 2 extra A0 after ACK at ~15.91 ms cadence, then 14 A1 on the A0 grid | none (no listen window) | `ea2547ea…efd9` | **NO.** Only the binary and the kit README description exist. The diagnostic source (`168059f3…`) is local to the builder's machine. The addendum's disassembly audit at offsets 3170–34c8 confirms the two-A0 tail and full-grid transition but cannot substitute for inspectable source. |
| GENERATED | `P51_V13_GENERATED_AETR.bin` | 59,980 | generated (dynamic) | V13 unchanged: immediate A1 at T_d + 800 (off the A0 grid), 14 A1 | none | `1b6247f3…f769` | **NO.** Diagnostic source (`f5547b77…`) is local. The compiled SGF22 path is V13 `0030585a` with added USB diagnostic events only (per the addendum). |
| STOCK_ID | `P51_V13_STOCK_ID_AETR.bin` | 59,948 | **fixed 08 00 14** | V13 unchanged (same as GENERATED) | none | `5c2772aa…2547` | **NO.** Same diagnostic source as GENERATED. Identity override is in the binary, not in a published diff. |
| CONFIRM_LISTEN | `P51_V13_CONFIRM_LISTEN_AETR.bin` | 60,460 | generated (dynamic) | V13 unchanged (same as GENERATED) | **700 µs RX window** after each A1; bounded decode of up to 6 reply bytes | `a3923151…0b04` | **NO.** Same diagnostic source as GENERATED. The listen window and reader are in the binary only. |

**None of the four diagnostic firmware variants has published build source.** The diagnostic source hashes in their manifests (`f5547b77…` and `168059f3…`) do not match any file on any branch of `avgbob/DIY-Multiprotocol-TX-Module` or `avgbob/RC-Protocol-Lab` (searched all 52 fork branches and tags per the forensic report section 0). The kit's README describes each variant's behavior in prose; the addendum audits STOCK_HANDSHAKE from its disassembly. The base V13 SGF22 source is fully available; only the diagnostic patches are missing.

## P51 candidate (Codex, separate from the diagnostic kit)

| Item | Value |
|---|---|
| Branch | `experimental/p51-stock-compatibility` on avgbob/DIY-Multiprotocol-TX-Module |
| Tip commit | `595400da` (3 commits: `5692b93` staging + 2 CI commits by Copilot) |
| Source commit for the subtype | `5692b93` — adds `tools/p51_experiment/` (16 files), no changes under `Multiprotocol/` |
| Base | V13 `0030585a` (the same SGF22 blob) |
| Staging method | `stage.py` patches a fresh `git archive` of V13 at build time: adds subtype `SGF22_P51 = 6`, inserts `p51.inc` via `p51::tick()` and `p51::init()` dispatches |
| Identity | generated (same as V13); `08 00 14` is the offline test vector only |
| A0→A1 behavior | 2 extra A0 after ACK, then 14 A1 on the A0 grid (like STOCK_HANDSHAKE), bind period 15,917 µs |
| A1 reception | 700 µs listen window after every A1; bounded 6-byte reader; records 50/51 but does not gate on them |
| Operational timing | 3,973 / 3,987 µs alternating (mean 3,980), vs V13's flat 3,970 |
| CI workflow | `p51-experiment.yml` on the same branch; triggers on push or manual dispatch |
| CI status | **1 successful run** (run 50683060092, completed 21:35 UTC 20 Dec). Artifact `P51-EXPERIMENTAL-UNVALIDATED-AETR` uploaded (89,984 bytes zipped, not expired, retention 30 days). |
| Build source available | **YES.** All 16 files under `tools/p51_experiment/` are on GitHub. `build.sh` builds a pinned reference (`53c42b2f`, SHA-256 `c47958a6…`) and the candidate from the same toolchain. |

## Bench results (from diagnostic exports)

| Run (UTC) | Build | Identity on air | ACK | A1 sent | Flight replies | Aircraft observation |
|---|---|---|---|---|---|---|
| 19:54 | STOCK_HANDSHAKE | `41000F` | 2 empty | 28 (2 binds) | 0 | — |
| 20:11 | CONFIRM_LISTEN | — | — | — | — | "no reactions, F22 selected" (no USB output) |
| 20:22 | STOCK_HANDSHAKE | `41000F` | 1 empty | 14 | 0 | "nothing happened, LED slowly blinking" |
| 20:29 | CONFIRM_LISTEN | `41000F` | 1 empty | 14 | 0 | — (1 `A1_REPLY` logged, value 255/0/0) |
| **22:25** | **STOCK_ID** | **`080014`** | **1 empty** | **14** | **2,002** (743 empty + 1,109 × 0xD0) | **"bound, motor and surfaces work"** |
| 22:31 | GENERATED | `41000F` | 1 empty | 14 | 0 | "no bind, LED slowly blinking" |

**Key finding:** the generated ID `41000F` produces channels 12/27/42/57 and address `5541000f72`. The stock ID `080014` produces channels 21/52/36/68 and address `550800148f`. **Zero channel overlap.** The failed generated-ID runs were transmitting flight packets on entirely different channels than the aircraft was listening on. The diagnostic therefore cannot distinguish "aircraft rejects the ID" from "aircraft never heard the packets because they were on the wrong channels." See `C1_P51_HANDOFF.md` for the channel-overlap analysis.

## What is not in this inventory

- The diagnostic firmware **build source** (the patches that add USB events to V13 for the four kit images). Location: local to Codex's machine. Not on GitHub, not in the kit, not in the forensics package.
- A **failed V13 bind recording**. No recording of MULTI/V13 transmitting to a P-51 and failing exists in any of these sources (forensic report section 0 confirms this).
- The P51 candidate **binary** (`P51_EXPERIMENTAL_UNVALIDATED_AETR.bin`). It was built by CI (run 50683060092, artifact uploaded) but has not been downloaded or verified against the manifest. Its SHA-256 is in the CI artifact's `SHA256SUMS.txt`.
