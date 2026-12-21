# TAKEOVER_AUDIT: Codex → Claude, Unified RC Protocol Lab

Milestone A of the master takeover assignment. Recorded 2026-12-21 (America/New_York). Offline only: no hardware was flashed, no RF was transmitted, nothing was bound.

Integration branch: `claude/unified-protocol-lab-takeover` in `avgbob/RC-Protocol-Lab`. Its parents are Codex's GUI tip `3a9b200`, Claude's USB audit tip `ac04210` and the parallel verification tip `4629c6d`. No history was rewritten, no branch was force-pushed and no Codex branch was modified.

## 1. Repositories

| Repository | Role | Default head at audit |
|---|---|---|
| `avgbob/RC-Protocol-Lab` | Research platform: GUI, HOPDIAG/HOPDIAG-NG, P51 diagnostics, USB audit, evidence | `main` `26170a8` |
| `avgbob/DIY-Multiprotocol-TX-Module` (fork) | Production F35 firmware line, V7–V13 tags, P51 experimental build | `master` `39254e5` |
| `pascallanger/DIY-Multiprotocol-TX-Module` | Upstream; PR 1231 (F35) open | not modified |
| `pascallanger/DIY-Multiprotocol-TX-Module-Boards` | Pinned board package 1.3.1 (read-only input) | archive SHA-256 `1b95420a…ffece3` |

## 2. Recovery anchors: claimed vs actual

| Anchor in assignment | Claimed location | Found | Actual remote head / note |
|---|---|---|---|
| `6e15f51`, `de365be` | `codex/unified-protocol-lab-gui` | yes | Head is **`3a9b200`** (2026-12-21 14:01 UTC), well past both |
| `codex/hopdiag-tx` | | yes | `eb88faa` |
| `779115b`, `f766ad6` | `codex/p51-v13-experiment` | **Recovered 2026-12-21** | Absent at audit time. The operator restored the branch from a local repository, unrewritten; head `1b00123`, and both commits are verified ancestors. See `P51_V13_EXPERIMENT_RECONCILIATION.md` |
| `cfa0382`, `d6c4fbf` | `codex/p51-configurable-diagnostic-audit` | yes | Head `d6c4fbf`; both are ancestors of the GUI branch |
| `ac04210`, `a93fdd1` | `claude/hopdiag-usb-regression-audit` | yes | Head `ac04210` |
| `c060cb7ef036…` | `claude/p51-diagnostic-corrective-implementation` "maybe bundle only" | yes, **on the remote** | Branch head `897aca5`; it was published after its handoff said it had not been |
| `63c8ff0a5a84…` | `research/hopdiag-ng-irx4-beta` | yes | Ancestor of 8 branches incl. GUI; irx4-beta head is `66e4365` |
| not listed | `claude/p51-r2-a0-timer-research` | yes | `4e31491`; an ancestor of `ac04210` |
| not listed | `claude/independent-research-verification` | yes | `4629c6d`, created 2026-12-21 09:58 by a parallel session during this audit |
| not listed | `codex/p51-r2-recovery-audit` | yes | `a013fff`; the GUI branch's base |
| not listed | `antigravity/hopdiag-qa` | yes | `f92af56`: independent Windows QA, 27 defect findings. Relevant to §18 |

Every remote branch head recorded at audit time is listed in `takeover/BRANCH_HEADS_20261221.md`.

## 3. Handoff documents recovered

| Document | Location on takeover branch | Origin |
|---|---|---|
| `CODEX_FINAL_HANDOFF.md` | `p51-v13/CODEX_FINAL_HANDOFF.md` | Despite the name, written by Claude to Codex (consolidated R2 work, `c060cb7`) with an R2 correction header |
| `CONTROL_PROTOCOL.md` | `hopdiag-usb-audit/CONTROL_PROTOCOL.md` | Claude, protocol 1 (`fw=p51r2c1`) |
| `FIRST_HARDWARE_TEST.md` | `hopdiag-usb-audit/FIRST_HARDWARE_TEST.md` | Claude |
| `DEVELOPMENT_STATUS.md` (×2) | `/DEVELOPMENT_STATUS.md` (Codex GUI) and `hopdiag-usb-audit/DEVELOPMENT_STATUS.md` (Claude) | both kept |
| GUI architecture | `hopdiag-ng/docs/ARCHITECTURE.md`, `GUI_LIVE_CAPTURE_DESIGN.md`, `GUI_MILESTONE_VERIFICATION.md` | Codex |
| Experiment schema and definition | `p51-v13/contributor-r2-run/p51_transition_capture.experiment.json` (`hdng-experiment-definition/1`) | Claude original, Codex-corrected |
| 11 research parameters | `p51-v13/computer-control-bench/PARAMETER_ROADMAP.json`, `SGF22_INIT_INTEGRATION.md`, `p51-v13/contributor-r2-run/SGF22_INIT_EVIDENCE.md` | Codex roadmap from Claude evidence `4e31491` |
| Codex handoff from USB audit | `hopdiag-usb-audit/CODEX_HANDOFF.md` | Claude to Codex |
| Known defects | `hopdiag-usb-audit/KNOWN_DEFECT_REGRESSION_MATRIX.md`; `antigravity/hopdiag-qa:hopdiag-ng/qa/qa_defect_report.md` (not merged) | |

## 4. Firmware reference images (full SHA-256, verified from the artifacts)

All of these were hashed from the files on the takeover branch. The R2 rows were also **rebuilt bit-exact** here with the pinned toolchain: xPack ARM GCC 8.3.1-1.4 linux-x64 `31338c3b8bdb…46597`, board 1.3.1 `1b95420a2db6…ffece3`, `platform.txt` `a82b073a…`.

| Image | SHA-256 | Bytes | Path | Rebuilt here |
|---|---|---:|---|---|
| **R2** | `e41004b8e0a93db663ab6face0e4a4c754fa98b18d29dbd6f3e4f7fd675652e4` | 63,060 | `p51-v13/consolidated-build-r2/P51_BENCH_CONSOLIDATED_R2_UNVALIDATED_AETR.bin` | yes, bit-exact |
| **USBCTL1** | `510b8ec18043cf885cc2b214fd402e7f6e239dc70f053851b131fee122d1d1cc` | 67,716 | `hopdiag-usb-audit/fw/images/ctl-on/…USBCTL1….bin` | yes (`run_all.sh`) |
| **TFIX1** | `b3be0d3549e1cc2467e16f4c4c9e8a101b8d378d749ebb320289f8f16557f26b` | 63,076 | `hopdiag-usb-audit/fw/images/tfix/…TFIX1….bin` | yes (`run_all.sh`) |
| USBCTL1 compiled out | = R2 | 63,060 | | yes |
| TFIX1 compiled out | = R2 | 63,060 | | yes |
| Codex control (P51_CTRL_1) | `769b51ad3050e33961a95fe9152ebd61fd82e4c7d939bc17922f4018f503a4db` | 66,696 | `p51-v13/computer-control-bench/…` | yes, via new opt-in variant `codex-ctl` |
| Pre-R2 consolidated (hardware-tested baseline) | `6673e126ed3175ab02c5cb82317fc8a7ddda7a2206071983abcf265d5b126df6` | 63,060 | `p51-v13/consolidated-build/` | not rebuilt |
| Bench-only (80a675f) | `7298e090a06c41d558d794a89c7d62c8c59335a1ef7671b48a88bb7579118d99` | 61,556 | `p51-v13/bench-only-build/` | not rebuilt |
| Option gate (35b400c) | `0d42c629ed999226335393dc13789b9d7ff7ea05e3b5ef182fea59bff2aa9512` | 61,588 | `p51-v13/option-gate-build/` | not rebuilt |
| Configurable kit | `a6252868aa24b36f5d4e35a26317af4d441df3edb177a3874127e772a621077d` | 61,492 | `p51-v13/contributor-kit/firmware/` | not rebuilt |
| **P51 V13 stock-ID (recovery)** | `5c2772aacfa46c056efb48ab847a1181cbd09258b63011028e1c60291a262547` | 59,948 | `1b00123:p51-v13/dist/P51_V13_STOCK_ID_AETR.bin` (recovered branch); hash verified | n/a (original) |

**Correction to the assignment:** the stock-ID hash in §13 is truncated to 57 hex digits. The full 64-digit value above comes from `p51-v13/contributor-r2-run/CONTRIBUTOR_README.md`. The artifact itself is not stored anywhere I can reach. The contributor README says the operator must supply and authenticate their own copy, so it cannot be verified here.

## 5. Defects found during the takeover

| ID | Severity | Finding | Status |
|---|---|---|---|
| **TAKEOVER-D1** | High (provenance) | Codex `f40460a` added `#define P51_CONTROL_USB` to `p51-v13/buildsrc/_MyConfig.h`, the R2 **reference** source. From then on, the R2 recipe built Codex's control image (`769b51ad`, 66,696 B), not R2. Once merged, `hopdiag-usb-audit/run_all.sh` failed with "R2 rebuild differs". | **Fixed** in `7b8d825`: define removed and opt-in `codex-ctl` variant added. Both rebuilds verified bit-exact |
| **TAKEOVER-D2** | High (safety design) | Codex's P51_CTRL_1 (`P51_control.h`, image `769b51ad`) does not meet the radio-ownership requirements (§6, §16). While owned, `Update_All()` overwrites `RX_num`/`option` with the computer's values and suppresses `CHANGE_PROTOCOL_FLAG`, so the radio's RX change is ignored. Ownership ends only on `RELEASE` or a power cycle, with no lease and no option-2 veto. It also includes a bounded USB **bind**, which `CODEX_HANDOFF.md` lists under "do not reuse". | **Decision:** the GUI's control path will target USBCTL1 protocol 1 (see §7). The Codex image and code are preserved unchanged, marked superseded, and not offered as an operational path |
| **TAKEOVER-D3** | Low (test) | `p51-v13/verify_stage3.py` fails on Codex `3a9b200` alone (it passes on `ac04210`). Its text-split stops at the new `#else` that Codex added when wrapping the logger in `p51_service_body()`, so `usb_cdcacm_tx` is no longer inside the slice. The verifier is stale; there is no evidence of a logger regression. | **Fixed**: the slice now covers wrapper + `p51_service_body()`, with the original assertions unchanged; passes on both `ac04210` and takeover source |
| **TAKEOVER-D4** | Low (portability) | `tools/test_gui_browser.py` hardcoded `/usr/bin/chromium`. It could not run here, or on Windows. | **Fixed** in `6b8398a` |
| **TAKEOVER-D5** | Medium (integration) | Two incompatible control protocols exist: Codex's `P51_CTRL_1` runner and simulator (`computer_control_runner.py`, `control_simulator.py`) and Claude's protocol 1 (`p51r2c1`, `p51ctl_model.py`, `p51ctl_host.py`). The GUI only speaks Codex's. | Open: highest-priority unblocked work (§8) |
| TAKEOVER-D6 | Info | `P51_FIRMWARE_SELECTION.md` on Codex's side cited verdict codes `BOUND_REPLIES` and `ACK_A1_NO_REPLIES`, which no code emits. | Resolved in the merge `757e9ca`: took the side that matches `p51_decide.py` |

## 6. Missing or inaccessible sources

| Missing | Why it matters | Recovery attempted | Can work continue? |
|---|---|---|---|
| ~~`codex/p51-v13-experiment`, `779115b`, `f766ad6`~~ **RESOLVED 2026-12-21** (operator restore; see reconciliation) | Named as Codex's P51 V13 experiment line | `ls-remote` on both repos; fetched all `codex/*`, `claude/*` and key research branches to depth 300; `grep` for the IDs across all fetched trees. The closest match is the fork branch `experimental/p51-stock-compatibility` (`595400d`), with `tools/p51_experiment/` built on V13 `0030585`. | Yes. The P51 V13 material that the later branches depend on is in `p51-v13/` (recovered V13 source, `RECOVERY_MANIFEST.md`). Ask the operator if a local copy or bundle exists |
| ~~`P51_V13_STOCK_ID_AETR.bin`~~ **RESOLVED**: on the recovered branch, hash matches | Recovery image for contributor tests | Searched all fetched trees. The documented policy is operator-supplied | Yes for offline work; needed before any contributor aircraft test |
| `p51-claude-consolidated.bundle` | Said to hold the unpublished `c060cb7` work | Not needed: `c060cb7` is reachable on the remote | n/a |
| Research branches not fetched in full (12) | Historical evidence | Heads recorded; fetch on demand | Yes |

## 7. Design decision: one control protocol

Requirement §10 calls for one shared host protocol layer, and §6/§16 require the radio to win. Protocol 1 (USBCTL1) is the implementation that:

- revokes on option leaving 2, RX change, bind, lease, link (2 s), USB and STOP;
- has four physical confirmations (P/M/R/F) and a ≤ 120 s lease;
- has firmware-derived fixtures and a byte-for-byte second implementation;
- has compiled-code evidence that its code is unreachable from `SGF22_callback` and interrupt vectors. That evidence comes from `run_all.sh` Phase I and, separately, from the parallel independent session.

The GUI's existing control workflow (`computer_control_runner.py`, `control_simulator.py`, dashboard controls) is therefore re-targeted to protocol 1 through one adapter over `hopdiag-usb-audit/tools/p51ctl_model.py` and the `p51ctl_host.py` framing. Codex's P51_CTRL_1 files stay in the tree unchanged for provenance. Reversible: nothing is deleted.

## 8. Critical path

1. **D5, control-protocol convergence (Milestone C).** Shared host layer for protocol 1, then GUI adapter, then fixture and model tests, then removal of P51_CTRL_1 as an offered path. Unblocked.
2. **Hardware-test readiness (Milestone D).** Reconcile `FIRST_HARDWARE_TEST.md` (USBCTL1) with Codex's `computer-control-bench/HARDWARE_VALIDATION.md`. Set R2/USBCTL1/TFIX1 acceptance criteria; the STATUS reply is estimated at about 430 µs against a 500 µs target. Decide whether 25 s is enough. Unblocked offline; validation needs the operator.
3. **D3** stale verifier. Small, unblocked.
4. **Windows.** Merge or port the `antigravity/hopdiag-qa` findings. A real Windows run needs the operator or a Windows runner.
5. **11 parameters (Milestone E).** Recovered as `PARAMETER_ROADMAP.json`. `op_slot_us` (hop timing) and `bind_identity` (identity) need explicit safety review before any firmware support (§11: no live hop-timing changes; no identity outside reviewed presets).
6. Transition capture (F) and generalized platform (G) build on 1–5.

## 9. What this audit did not establish

- Nothing about hardware behaviour. Every timing figure is emulated or modelled.
- Windows execution.
- ~~The contents of `779115b`/`f766ad6`~~: since recovered and reconciled. Also corrected the 20 Dec inventory's "no published build source" for the four V13 diagnostic images (CRLF hashing).
- An independent review of Codex's GUI code beyond running its tests.
