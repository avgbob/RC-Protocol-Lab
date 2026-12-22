# CURRENT_HANDOFF: Unified RC Protocol Lab takeover

**Branch:** `claude/unified-protocol-lab-takeover` (`avgbob/RC-Protocol-Lab`). The latest verified remote commit is in the push log of the most recent commit that touched this file; check it with `git ls-remote origin refs/heads/claude/unified-protocol-lab-takeover`.

**Objective:** continue Codex's full assignment (master takeover brief, 2026-12-21) offline, under the safety limits in §16. Nothing here has hardware validation.

## State

- **Milestone A (recovery):** done. See `takeover/TAKEOVER_AUDIT.md` (anchors, missing items, defects D1–D6, design decision §7, critical path §8) and `takeover/REQUIREMENTS_TRACEABILITY.md`.
- **Milestone B (baseline):** done on Linux. Results are below; logs are in `takeover/baseline/`.
- **Milestone C (host control integration):** core done, offline.
  - `hopdiag-ng/host/p51ctl_link.py` is the single protocol-1 host layer. 18 tests run against both the Python model and the compiled firmware control core; mutation-checked.
  - `p51ctl_experiment.py` is the aircraft-off lifecycle (6 outcome tests).
  - The GUI simulator now uses protocol 1, with four separate P/M/R/F confirmations, enforced server-side.
  - The live P51_CTRL_1 action is shown unavailable (D2).
  - Review package: see "Deliverables" below.
  - The CLI `hopdiag-usb-audit/host/p51ctl_host.py` now uses `p51ctl_link` too, so CLI and GUI share one parser. Its 22-step `--selftest first-test` gives identical step names and verdicts before and after, and it runs from the extracted package.

- **Milestone D (hardware-test readiness):** offline part done.
  - The required physical validation is consolidated into **one bench session**: `hopdiag-usb-audit/HARDWARE_VALIDATION_PLAN.md`, tool `host/p51_validation.py`, launchers `Run-Validation.ps1`/`.cmd`.
  - It covers two stages (USBCTL1, then TFIX1), with no R2 re-run and one evidence ZIP returned.
  - Quantitative criteria are set, including worst-case STATUS cost under bind load (answers §17: the 25 s first test was not adequate for timing).
  - The R2 baseline is recomputed from the preserved raw capture.
  - Offline rehearsal passes, and negative controls catch R2-rate wraps and missing confirmations.
  - **Waiting on the operator's bench session.**
- **Instrumented timing builds (2026-12-21, authorized 11:06; task #11):** done offline. See `takeover/timing/TIMING_INSTRUMENTATION.md`.
  - R2-TI `20f286c9…`, TFIX1-TI `7a81a75e…` and USBCTL2-TI `3ab1641f…` measure four things with DWT/TIMER2 and report them as five `TI_*` records per second, from a snapshot taken at `LOG_TIMING`:
    - service wall and exclusive time;
    - callback margin at service exit;
    - USART2 RX interrupt share;
    - lost compares, as RF-callback gaps of 30 ms or more.
  - The references are preserved: with the option off, R2, TFIX1 and USBCTL2 rebuild byte-identical (asserted).
  - Compiled diff: only `p51_service`, `p51_note_callback` and the USART2 handler change; `loop()`, `SGF22_callback()` and all radio code are unchanged.
  - Probe cost in the emulator: 18 instructions at RF-callback entry (≤ 0.5 µs) and about 45 per service call.
  - The emulated test on the compiled ELFs passes and is mutation-checked: 7 effective mutants, all caught.
  - The validation tool has passive stages `TI-R2`, `TI-TFIX1` and `TI-USBCTL2` (checks M1–M10), merged into the one bench session as steps T1–T3. That session now has five flashes, all awaiting authorization.
  - This answers IV D-10: the instrumented builds exist, so the timing measurement no longer blocks the session design.
- **Recovery (2026-12-21):** the operator restored `codex/p51-v13-experiment` (head `1b00123`; `779115b` and `f766ad6` verified ancestors) and the original stock-ID image (`5c2772aa…`, hash verified, at `1b00123:p51-v13/dist/`).
  - Reconciled in `takeover/P51_V13_EXPERIMENT_RECONCILIATION.md`.
  - It corrects the 20 Dec "no published build source" finding: the manifest hashes are CRLF hashes of that branch's `SGF22_nrf24l01.ino`.
  - Not merged (it would import `codex/hopdiag-tx`). The branch is the preserved record.

## COORDINATION (19:00): see `DEVELOPMENT_COORDINATION.md`

That file is the single authoritative roadmap: workstreams, heads, owners, images, interfaces, gates, integration order and next actions. Milestone E proceeds on `claude/milestone-e-runtime-config`.

## USBCTL3 READY FOR INDEPENDENT REVIEW (18:45): c4 r2 `1fa0363e…`

**Hand to the independent Claude reviewer.**
- Brief: `takeover/REVIEWER_HANDOFF_USBCTL3.md`.
- Package: `review-packages/usbctl3/` (`MANIFEST.json` SHA-256 `3f722840fa92a0d797f0838eba17ca81119b5b1a944dfdfaf837c36b799bd514`, regenerated at `92481bf` after the regression summary was added; the reviewed content is otherwise that of `d1b3e9a`).
- Checklist: `openhands-research/usbctl-review/USBCTL3_ACCEPTANCE_CHECKLIST.md` (`c3da4a9`).
- **Author verification only. Not accepted. No flashing, RF or hardware request until the verdict.**

| Item | Value |
|---|---|
| Candidate | **c4 r2**, `fw=p51r2c4`, `1fa0363e06946a96c6a09a2798ee4c207bab3c8e5eb6c93fee81717f3007af8a`, 68,964 B, `fw/images/ctl-on-c4/` |
| Source | commit `1dd2fd35259627bfbabb0f9f44aad323fb3deb35`, tree `fw/control4-src`, `source_tree_clean: true` |
| ELF | `firmware.elf.xz`; bin = `objcopy` + 24-byte signature |
| Build | `build_variants.py --only ctl4 ctl4-off` with xPack 8.3.1-1.4 and board 1.3.1 (both tarballs hash-verified); `ctl4-off` == R2 |
| Superseded | c4 r1 `23c1b078…` (source `df0ceca`) in `fw/images/experimental/ctl4-r1`: raised a revert during a radio bind; caught by the pinned IV differential |
| Contract | `CONTROL_PROTOCOL.md` §3.2 (commit point, snapshot bound, precedence, output queue, bus-reset boundary, autobind, duplicates, cost) |
| Matrix | `test_usbctl3_matrix.py`: c4 r2 **139/139**; c4 r1 138 (the bind case); c3x r1/r4/r5 19; c2 47; c1 15. All historical failures recorded (`usbctl3_expected_failures.json`), all assertion FAILs |
| Other gates on r2 | F001/F002/F003/F012 hold; bootloader + latch 8/8; IV findings `--fixed` and the 336-sweep OK; IV differential classes all explained (`USBCTL3_REPORT.md` §4.3); PC corpus c2/c3x/c4 44/44; restart invariant (D4) OK |
| Reviewer's own cases (G4) | A1 ×4, A3 PASS. A2 needs `PONG`, which no image emits; A6 injects at fixed c3x r1 addresses. Both are reported to the reviewer, not edited |
| Cost (estimates) | max 10,556 instructions per call (matrix), 10,123 (reviewer `adv_cost`); 147–293 µs at CPI 1–2; 1,500 µs guard unchanged |
| **Combined regression on `d1b3e9a`** | **45/45 PASS**: adds `c4_core_corpus`, `usbctl3_matrix_stored`, `reconnect_latch_c4`, `usbctl3_matrix_all_images` (R-01 and boundary subset re-executed on all 7 images). Summary: `takeover/verification/results/usbctl3/combined_regression_d1b3e9a_SUMMARY.txt` |
| Preserved | c1, c2, c3x r1–r5, TFIX1 (separate, untouched), TI images, all ELFs and sources; review packages `usbctl-comparative`, `timing-instrumentation`, `hosted-security` current |

**Next session:**
1. Wait for the independent verdict on c4 r2; address findings as r3 or later, preserving r2.
2. Only after ACCEPT: prepare a hardware plan revision (USBCTL3 in place of USBCTL2 at T3/A, autobind-off precondition kept), which needs operator authorization.
3. Deferred, unchanged: the Milestone 2+ plan below; PR #6 stays unmerged; the hosted Postgres HTTP path is Grok's.

Other findings this session:
- The reference firmware's `XN297_ReadEnhancedPayload` reads uninitialised stack for over-long replies (`takeover/codex-hosted-integration/HARNESS_UB_FINDING.md`).
- `p51ctl_model.py` now parses on Python 3.11.

## Codex hosted integration review merged (operator 15:11): `9348540`

- Merged normally as `1596333`. Only the evidence and the host-harness test correction are new: phase 3 was already integrated as `c7c0d21`.
- **Codex's harness correction was not adopted as written.** Its new assertion ("every reply logs 255") fails in this environment, and the original ("logs 2") fails in Codex's.
  - Root cause: undefined behaviour in the reference firmware's `XN297_ReadEnhancedPayload`, which CRC-checks never-received stack bytes when a reply is longer than requested. `-O0`/`-O1` give 2 ×504; `-O2` gives 255 ×504.
  - The test now asserts only deterministic properties (`3c617d0`).
  - See `takeover/codex-hosted-integration/HARNESS_UB_FINDING.md`. No firmware was changed.
- The stale `usbctl-comparative` manifest was regenerated; `build_review_packages --check` matches.
- **Combined regression on the committed tree `3c617d0`: 41/41 PASS** (`takeover/codex-hosted-integration/takeover-merge-regression/`).

## Hosted phase 3 INTEGRATED (operator 14:30): `03b1923` merged as `c7c0d21`

- **Review:** `takeover/PR6_PHASE3_INTEGRATION_REVIEW.md`; evidence in `takeover/hosted/phase3_review_evidence/`.
- **Reproduced on the historical commits:**
  - the six original defects (`6cbc70e`);
  - the four follow-ups (`858cc80`);
  - I1–I7 on PR #6 `a9ab048` (6 files, 16 hunks; no UX; no `/ux/`; deep JSON → 500; no `EXPORT_MAX`).
- **On the candidate:** every phase 2 and phase 3 regression PASSES.
- **Combined regression on the committed merge: 41/41 PASS, none skipped.** This includes `run_all.sh` with the toolchain, `verify_stage6` against `0030585a`, the browser suites and `build_review_packages --check`.
- **Not run here:** Docker Compose (no daemon) and PostgreSQL (`HOSTED_DATABASE_URL` unset). The operator reports Actions 50879443097 green for both.
- **Firmware, control host, takeover evidence and contract schemas are unchanged by the merge.** No serial write or RF path was added.
- **PR #6 is not merged. `main` is untouched.**
- **Follow-up on the takeover side:** `p51ctl_model.py` needs Python ≥ 3.12 (nested f-string). Fixed in a separate commit.
- **Non-blocking for Grok:** the `test_hosted_serial` reconnect check is racy (review §6).

## (Done 18:45: see "USBCTL3 READY FOR INDEPENDENT REVIEW" above.) Original resume point (operator 14:03): USBCTL3 under these requirements

**Attribution correction.** The R-01 to R-05 review was done by **another independent Claude session**, not
OpenHands/Qwen. The branch name `openhands/qwen-usbctl-review` is historical. USBCTL3 goes to that independent
Claude reviewer for acceptance. OpenHands models may run parallel checks, but their results are evaluated
independently. The author's reproduction at `963a274` is accepted as the basis.

**Steps, in order:**

1. **Obtain the review.** Fetch `openhands/qwen-usbctl-review` (1c02e90, ecb13d2) and read `openhands-research/usbctl-review/`. Reproduce R-02 to R-05 from its text (R-01 is done: `takeover/verification/R01_FINDING_AND_PLAN.md`).
2. **Tests first. They must FAIL on c2 and c3x r4/r5 where the defect exists.** Exact expected values only; no "0 or 2".
   - Host read capacity 0, 1, 8, 16, 32, 48 and 64 B per call; the harness and emulator need a configurable read rate.
   - Reply lengths around the 64-byte packet boundary, including session and epoch digit transitions (`s=9→10`, `e=99→100`).
   - Fragmented and coalesced commands; continuous incoming traffic; a full output queue; a host that stops reading.
   - Cancellation immediately before and after the commit point, by every mechanism: STOP, DISARM, HELLO, Option veto, lease, link watchdog, scope, bind, USB loss, reconnect, bus reset.
   - Reconnect or USB reset during a pending APPLY; autobind on and off (R-04); a radio-originated configuration change (radio restarts must be preserved when USB ones are cancelled).
   - Duplicate commands and stale replies.
   - Run the whole applicable suite on **every** image. Record expected historical failures (c1, c2, c3x) separately from new regressions.
3. **Design** (`CONTROL_PROTOCOL.md` is the single authoritative contract):
   - **APPLY commit point:** APPLY stages the change; it commits at a defined, bounded point.
   - **Bounded input snapshot:** a byte count taken when APPLY executes, fully consumed within a bounded number of calls. Continuous input never postpones commitment indefinitely and never starves the RF scheduler.
   - **Cancellation** is read and processed independently of reply transmission progress.
   - **Precedence over pending USB actions:** STOP, DISARM, HELLO, radio veto, lease, link and connection invalidation.
   - Sequence correlation, reply ordering, duplicate handling and session isolation are preserved.
   - Defined behaviour when the output queue is full or the host stops reading.
   - R-02 (reconnect/reset race), R-03 (lifecycle invalidates authorization, handshake required), R-04 (explicit autobind; no implicit bind; radio ownership), R-05 (instruction-count documentation).
4. **Build USBCTL3** (`fw=p51r2c4`) as a new tree or revision. Preserve c1, c2 and c3x r1–r5 binaries, ELFs, source, hashes and evidence. TFIX1 stays separate.
5. **Report** compiled-image instruction counts and timing *estimates*, kept apart from physical measurements (there are none).
6. **Submit** to the independent Claude reviewer through a review package built like `review-packages/usbctl-comparative`. No flashing, no RF.

## PRIORITY (operator 13:59): independent audit; c3x REJECTED; R-01 to R-05 before any USB-control hardware

- **c3x r1–r5: rejected. Do not promote or distribute.** USBCTL2 was conditionally accepted for T3 and A by the reviewer, but the operator requires R-01 resolved first.
- **R-01 reproduced by the author:** same-chunk APPLY+STOP cancellation depends on reply length and backpressure.
  - c2 is 0 restarts only at a 64-byte host read rate; c3x fails at all rates.
  - Root cause, why acceptance missed it, and the fix plan: `takeover/verification/R01_FINDING_AND_PLAN.md`.
- **Next session:**
  1. Fetch the review branch (see the EXACT RESUME POINT above; the reviewer is an independent Claude session).
  2. Reproduce R-02 to R-05 from the reviewer's text.
  3. Add the R-01 matrix and an automatic F001-on-every-image check to the regression.
  4. Implement the commit-point design in a new candidate (provisional `USBCTL3`, `fw=p51r2c4`), preserving every image.
  5. Update `CONTROL_PROTOCOL.md` as the single authoritative contract.
  6. Hand the candidate to OpenHands/Qwen before any hardware request.
- The Milestone 2+ plan below is deferred behind this.

## RESUME PLAN (operator brief 13:24): read this first in a new session

**Architecture (mandatory).** The lab is **offline-first**, with one core engine in three modes: a standalone
offline workstation, a private LAN laboratory, and an optional hosted collaborative platform.

- Nothing essential may need internet access, cloud authentication, a hosted database or an AI subscription: analysis, evidence management, experiment design, visualization, and approved local hardware operation.
- Grok owns hosted infrastructure, persistence, authentication, portable research bundles and external AI integration, through the versioned contracts in `contracts/`.

**PR #6 status (13:24 brief, step 1 done):** *not integration-compatible* (6 files / 16 hunks in conflict; UX integration and `/ux/` route absent; H3 regression; H4 and lease coverage to be shown). Conditions for Grok: `takeover/PR6_INTEGRATION_REVIEW.md` and `takeover/handoffs/TO_GROK_20261221.md` §6. The re-review resumes when the rebased commit and its Compose CI exist.

**Order of work:**

1. **PR #6 integration review.** Head `grok/hosted-platform-phase2` @ `a9ab0480bb17d89a2c90b56412cd2cff3cfbcc18`; the operator reports Actions runs 50866508575 and 50866728857 green (standalone smoke and Compose). An isolated CI run is **not** proof of integration.
   1. In a scratch worktree from the takeover head, reproduce the six reported defects on the *uncorrected* PR #6 head (job recovery, stale worker results, backup integrity, storage enforcement, user authorization, Compose startup), and the four follow-up findings (Compose CI, API/worker separation, backup hardening, storage configuration).
   2. Merge `a9ab048` into the scratch branch and check that it preserves:
      - the hosted `/ux/` route and its tests;
      - the Host allowlist and the H1–H11 corrections;
      - the BR-1 transmitter provenance;
      - the BR-3 control states;
      - the shared contracts (`contracts/test_contracts.py`);
      - all firmware gates and reference hashes (`run_all.sh`; `tools/build_review_packages.py --check`).
   3. Run the full combined regression on the *committed* merge.
   4. Merge into the takeover branch only if everything passes. Use a merge commit, never squash.
2. **(Moved off the critical path, operator 18:30: `SINGLE_INSTRUMENT_ARCHITECTURE.md` §4. Optional research track; the next milestone is Milestone E.)** Two-receiver alignment (IV-F016/F017; code `p51-v13/.../LiveExperiment`; review `independent-verification/TWO_RECEIVER_ALIGNMENT_REVIEW.md` on the IV branch).
   - Separate meaningful packet bytes (A0 bytes 0–16) from buffer tails (bytes 17+ are noise).
   - Ambiguity-aware anchors: anchor uniqueness, and rejection of repeated identical packets and periodic ambiguity.
   - Confidence, ambiguity, uncertainty and validity in the result.
   - Drift estimate with propagated uncertainty, periodic re-anchoring, and gap handling.
   - A historical negative control (A048 must report *ambiguous*, not aligned) and controlled synthetic recovery.
   - A low residual is never treated as proof.
   - Show confidence, ambiguity and validity in the GUI and the exported evidence. Never label anything hardware-validated.
3. **Milestone E:** the 11 SGF22 parameters (`PARAMETER_ROADMAP.json`, `SGF22_INIT_EVIDENCE.md`). Validated ranges, defaults unchanged, deterministic configuration, readback with the BR-3 states, explicit authorization, regression tests.
4. **Transition experiment engine**, offline and simulated only.
5. **Evidence and hypothesis management:** immutable originals; `rc-lab-registry-record/1`; observation vs inference; competing explanations.
6. **Historical research:** preserved captures first.

**Standing gates:**

- c3x r5 `84c3d567…` is the *candidate*, not accepted. Preserve r1–r5, USBCTL2 and every reference hash and reproduction test.
- Independent acceptance stays separate from developer verification.
- No flashing, RF, `main` merge, public deployment or DNS change without explicit authorization.

## Milestone 1: UX integration and issue #4 (2026-12-21): done

- **Merge** `design/unified-protocol-lab-ux` (`b8d0cd6`) → `47ad36f`.
  - Conflict resolved in `ui.html`: the UX header and router, plus Acquire, Log analysis and the hosted routes.
  - The UX branch's stray `.pyc` was removed.
- **Integration defect fixed:** in the hosted lab, every `/ux/` design-system asset returned 404. Fixed with a whitelisted route and tests.
- **BR-1 (capture provenance):** the operator's transmitter configuration is recorded with the Collection (`POST collections/<id>/transmitter`).
  - It is validated against the UI's profiles, labelled **operator-declared**, and snapshotted into every new `session.json`.
  - An old session keeps its own copy.
  - Tests: `test_transmitter_evidence.py`.
- **BR-3 (state distinctions):** every APPLY record carries `state` (requested / acknowledged / confirmed / refused / unknown) with its basis (`p51ctl_link.control_state`).
  - "Confirmed" requires a STATUS readback.
  - The UI shows the state and its basis.
  - Tests: `test_control_state.py`; the browser test now asserts "confirmed".
- **BR-7:** the GUI review package includes `app/ux` (9 files): `7465bd804bf19dabd0e85412a07281e968c5a40ec74ecee338446dd2182b31c4`, 16,336,415 B; extracted test PASS (2,293 files).
- **Already held:**
  - UX-23: the unavailable control button stays disabled;
  - clock-domain separation: browser and firmware clocks are labelled not-RF in manifests and the UI.
- **Issue #4:** acceptance criteria complete (`takeover/ISSUE_4_STATUS.md`); recommend closing.
- **Combined regression on committed head `55fc5f2`: 41/41 suites PASS** (adds `ux_workflows`, `app_gui`, `test_transmitter_evidence`, `test_control_state`).
- **Open from the UX branch (low or medium; not blocking):**
  - D-2 / BR-2: structured engine actions;
  - D-3: the activity log closes on every redraw;
  - D-4: the schematic Q X7;
  - D-7: no Windows run;
  - D-9 / BR-4: `prompt()` approvals;
  - BR-5 and BR-6.

## Checkpoint closed (2026-12-21, 12:56 request)

- **`CONTROL_PROTOCOL.md` §1.1** describes c3x's connection semantics:
  - connection boundaries (DTR rise; observed absence, including bus reset);
  - exact stale discard;
  - revocation and command ownership;
  - `NEED_HELLO`;
  - reply isolation (r2);
  - the logger boundary (r5);
  - the residual and assumption H1.
- **Logger investigation:** under r4 a fast reconnect gave the new host a fragment of the old P line and no `SESSION` marker (observed, E1/E2). That is evidence integrity, not control safety.
- **c3x r5** `84c3d567…` (TI: `3ac65b87…`) fixes it as a separate revision. r4 `8ee0df35…` is preserved. The tool's c3x stages now gate on r5.
- **Combined regression on committed tree `d84e127`: 37/37 suites PASS.** This includes `run_all`, the hosted suites, the contracts, the review manifests, the c3x core corpus, the c3x differential, `dtr_race`, `reconnect_latch_c3x` and `c3x_adversarial` (r5, with r1 and r4 negative controls).
- **Validation package** `26fc2a93ef415eb4e6393e5d7914dbcf6cf3541a1f1ab8beceaf3ccb1bcb962c` (569,706 B).
- All of this is **author verification**. Independent acceptance is still required (`review-packages/`).

## PR #6 (Grok, hosted Phase 2): NOT integrated (operator, 12:38)

- An independent review reproduced **six defects**: job recovery, stale worker results, backup integrity, storage enforcement, user authorization, and Docker Compose startup. Grok is assigned the corrections.
- **When the corrected PR #6 arrives:**
  1. independently reproduce the six original defects on the uncorrected head;
  2. review each fix and keep a negative test for it;
  3. run the hosted suites, `contracts/test_contracts.py` and the full combined regression;
  4. verify that no takeover firmware work or evidence regressed: reference hashes, `run_all.sh`, review manifests (`tools/build_review_packages.py --check`), and the USBCTL2/c3x gates.
- Phase 2 is not integrated until the corrected branch passes that review. (12:56) Follow-up review: Compose CI fails; API/worker separation incomplete; backup hardening gaps; storage configuration discrepancy. Integration also requires **actual Compose CI** passing on the corrected commit. PR #5 integration stays as accepted.

## Coordination and review packages (2026-12-21)

- **Shared contracts with Grok:** `contracts/SHARED_INTERFACE_CONTRACTS.md`.
  - It sets ownership: control is local-only and Claude's; hosted, auth and storage are Grok's.
  - Versioned schemas: capture manifest, registry records; a validator; a test against the hosted code.
  - Handoff to Grok: `takeover/handoffs/TO_GROK_20261221.md` (the 11 corrections and the reconnect findings).
- **Independent reviewer packages:** `review-packages/` (`usbctl-comparative`, `timing-instrumentation`, `hosted-security`).
  - Each has its build, known answers, labelled claims, questions to challenge, and criteria.
  - Manifests are machine-generated; the combined regression checks they are current.

## Operator decisions of 12:07: c3x preferred experimental successor; matrix and overhead revised

- **c3x r4** `8ee0df35…` (`fw/images/experimental/ctl3x-r4`). r1 is preserved as a negative control.
  - Pre-review hardening found and fixed **three defects** (r2 pending reply, r3 bus reset, r4 rise during a poll).
  - Evidence: the harness and the model cover c3x; the 44-test corpus and a 600-stream differential agree; 12 adversarial and concurrency tests run on libmaple's **real** receive code.
  - Cost vs USBCTL2: +496 B flash, +24 B RAM, +8 B stack, +4 % worst call, 63-instruction masked window.
  - Build: integrates through `arduino-cli --build-property` with no libmaple fork.
  - Details: `takeover/verification/RECONNECT_LATCH_C3X.md`. **Not accepted; USBCTL2 stays the reference.**
- **Instrumented c3x** `cea5b892…` (`experimental/ctl3x-r4-ti`): instrumentation kept separate from the functional change.
- **Hardware matrix:** if review accepts c3x, USBCTL2 is not flashed (4 flashes + restore). Stages `C3X`, `TI-C3X` and `TI-C3X-LOAD` are gated on an ACCEPT for c3x's hash.
- **The 5 µs criterion was not supported** (R2 data: ±5 µs between-run noise). Replaced by M11, a paired per-window probe cost inside one capture, plus a ±15 µs bootstrap guard and distributions (M12). See TIMING_INSTRUMENTATION §11.

## Timing follow-up (2026-12-21, 11:45 request)

- **Overhead validation on hardware:** `overhead_validation.json` compares the reference and TI builds (median per-window `LOG_TIMING` service max under bind load; |Δ| ≤ 5 µs).
- **The passive USBCTL2-TI stage does not exercise the command path.** The new stage `TI-USBCTL2-LOAD` does: HELLO, then STATUS every 100 ms under bind load, with checks L1–L7. It is **gated** on a separate reviewer's ACCEPT for USBCTL2 `5a45c491…`.
- See `takeover/timing/TIMING_INSTRUMENTATION.md` §10. The three TI images are unchanged.

## PR #5 (Grok hosted lab) integrated (2026-12-21)

- Merge commit `0213c26` brings in `grok/hosted-protocol-lab` @ `55f414f` with its history. The next commit holds the review fixes.
- Review document: `takeover/PR5_HOSTED_INTEGRATION_REVIEW.md`.
- **11 defects fixed (H1–H11), each with a negative regression test:**
  - DNS rebinding token theft (Host allowlist);
  - unbounded read on a negative `Content-Length`;
  - a temporary-directory leak on every export, and no export cap;
  - stale `running` jobs never recovered;
  - an unexpected exception killing the worker;
  - fixed-name blob temporary files across processes;
  - Web Serial accepting 1200 baud (the Maple reset signal);
  - the storage path disclosed by `/api/state`;
  - a non-constant-time token comparison;
  - 500s on malformed input;
  - a Docker-environment test assumption.
- **H-record rule:** the strict CR/LF-only rule is kept. All 69 historical H records end exactly at `*HH`.
- **Tests:** the five hosted/analyzer suites PASS. The combined regression, now 32 suites including the hosted suites, `dtr_race` and `reconnect_latch_c3x`, PASS.
- **Docker:** `compose config` is valid and loopback-only. The image is **not built**: the registry is unreachable here.
- **Not verified:** Postgres, a real Web Serial device, and production security. Loopback and a single operator only; **not deployed**.
- **Issue #4:** stays open until the UX integration check (#13).

## Experimental c3x: fast-reconnect gap closed (2026-12-21)

- `takeover/verification/RECONNECT_LATCH_C3X.md`.
- Image `27309597…`, 68,332 B, in `fw/images/experimental/ctl3x`. **Not a candidate** until reviewed.
- How it works: a USB-interrupt latch on each DTR rise discards exactly the old connection's bytes and requires HELLO. Maple's bootloader hook is kept, chained through `--wrap`.
- Evidence: 8 tests on the compiled image, the bootloader behaviour identical to USBCTL2, and a mutation check.
- Cost: +416 B flash; +312 instructions in the worst call.
- USBCTL2 `5a45c491` is unchanged.
- Separately: the recipe's `source_tree_clean` flag now checks the tree actually built.

## USBCTL2 reviewer handoff and reconnect guarantees (2026-12-21, task #12)

- `takeover/REVIEWER_HANDOFF_USBCTL2.md`: the self-contained brief for the separate reviewer. It covers the pinned environment with download URLs and hashes, the rebuild, defect reproductions, commands, the mutation table, limitations, assumptions, and six questions for the verdict.
- `takeover/verification/DTR_RECONNECT_GUARANTEES.md` answers the two reconnect questions:
  - A DTR disconnect/reconnect between two service calls is **invisible** to the firmware (N1).
  - Stale bytes **can** survive the bounded drain when fewer than ⌈U/64⌉ calls see the host absent (N2).
  - Guarantees G0–G6 hold, and the effects of N1/N2 are bounded: one stale authorised command runs late in the old session; a stale APPLY gives 0 or 2 restarts, never 1; the EdgeTX preset is restored by the new host's HELLO.
  - Closing N1 in firmware would disable the Maple bootloader resets. That is left for the reviewer and operator.
- Evidence: `takeover/verification/test_dtr_race.py`, 7 tests on the compiled image with the real host `Link`. The no-drain firmware mutant fails G1 and N2. The test is in the combined regression, now 29 suites, PASS.
- Host-layer fix (G4): `p51ctl_link` no longer accepts a same-seq stale reply as the answer to HELLO, CAPS or VERBS. Before the fix, a stale `1 STATUS` reply was taken as HELLO's.
- The emulator stub `emu_service._avail` is now libmaple-faithful; `run_all.sh` PASS and the c1 repro is unchanged. The c2 compiled-image repro result is committed (`results/repro_c2_5a45c491.json`).

## USBCTL1 correction (2026-12-21): status

- **USBCTL1 c1 `510b8ec1…` is SUPERSEDED FOR HARDWARE.** It has IV-F001/F002/F003 plus IV-F012, all reproduced on the compiled image by `takeover/verification/repro_usbctl1.py`. IV-F002 is worse than registered: one restart per idle pass on another protocol. The image is preserved, and it rebuilds from `ac04210`.
- **USBCTL2 c2 `5a45c491a0625758fe6d90bb1d2376467b9f3ccd165b13ab07f3c938686066e2`** (67,916 B; source `765e009`; `fw=p51r2c2`) is a candidate.
  - All 20 IV-differential disagreements are resolved (0 in 400 streams); they came from the first, reconnect-edge F012 design.
  - IV `run_regression.sh` passes; `run_all.sh` passes all 122 checks.
  - **Verdict: NOT READY FOR HARDWARE** until a separate reviewer accepts it; details in `takeover/HARDWARE_READINESS.md`.
- Contract revision c2: `hopdiag-usb-audit/CONTROL_PROTOCOL.md`. TFIX1 stays separate.

## GUI integration: what is integrated where (Milestone C reconciled with IV-F014)

| Path | Protocol | State |
|---|---|---|
| GUI **simulator** (`/api/control-simulator`, `control_sim_job.py` → `p51ctl_experiment.py` → `p51ctl_link.ModelTransport`) | protocol 1 (now c2 semantics) | **integrated**, offline-tested, browser-tested |
| GUI **live control** of a real module | — | **not integrated.** The only live control action in the GUI was Codex's P51_CTRL_1; it is shown disabled (TAKEOVER-D2). No GUI path opens a port for protocol-1 control |
| CLI `p51ctl_host.py` and bench tool `p51_validation.py` | protocol 1 c2, via `p51ctl_link.SerialTransport` | **live-capable**, but run only by the operator; hardware unvalidated |
| GUI read-only P51 recorder | none (passive) | unchanged |

The independent review's first statement, "the GUI does not use the protocol", was based on a stale ref, and its round 2 withdrew it (IV-F014). The accurate statement: the GUI uses protocol 1 **in simulation only**. Live protocol-1 control exists in the CLI and bench tools, not in the GUI.

## Known limitation from the independent track (2026-12-21)

**IV-F016:** the optional two-receiver step D (Codex `4e11088`) pairs frames by equality of the full 32-byte raw buffer. On two physical radios, the bytes after the packet are noise, so pairs never match and receiver 2 never retunes.
- It fails safe: no false alignment.
- But step D cannot run on hardware as written.
- IV-F017: the drift fit from about 143 ms cannot bound alignment over long captures.
- See `independent-verification/TWO_RECEIVER_ALIGNMENT_REVIEW.md` on `claude/independent-research-verification`. Single-receiver steps are unaffected.

## Deliverables (built from this branch; deterministic; NOT YET CLEARED FOR HARDWARE)

| File | SHA-256 | Bytes | Verified |
|---|---|---:|---|
| `dist/P51-Hardware-Validation-Package.zip` | `26fc2a93ef415eb4e6393e5d7914dbcf6cf3541a1f1ab8beceaf3ccb1bcb962c` | 569,706 | 34 files incl. the three TI images; manifest verifies; extracted self-test of all five stages PASS (Linux) |
| `dist/RC-Protocol-Lab-GUI-review.zip` | `7465bd804bf19dabd0e85412a07281e968c5a40ec74ecee338446dd2182b31c4` | 16,336,415 | PR #5 integrated (hosted lab + review fixes); 2,283 entries; deterministic; extracted package test PASS (2,282 authenticated files, Linux) |
| `hopdiag-usb-audit/host/Run-Validation.ps1` | `9b19a81601bdb08d7c7802457951eacd3d82555a30ed1eabbe1f790d0420158d` | | not run: no PowerShell here; its stage/hash table is tested against the tool and images |
| `dist/SUPERSEDED_FOR_HARDWARE.md` | | | lists superseded and replacement hashes |

## Reference images (full hashes in TAKEOVER_AUDIT §4)

| Image | SHA-256 (start) | Bytes | Status |
|---|---|---:|---|
| R2 | `e41004b8` | 63,060 | rebuilt bit-exact; reference |
| USBCTL1 | `510b8ec1` | 67,716 | **SUPERSEDED FOR HARDWARE** (IV-F001..F003, F012) |
| USBCTL2 | `5a45c491` | 67,916 | candidate; separate review pending |
| TFIX1 | `b3be0d35` | 63,076 | bench-only; HW pending |
| Codex P51_CTRL_1 | `769b51ad` | 66,696 | **superseded** (TAKEOVER-D2); kept, not offered |
| R2-TI | `20f286c9` | 63,708 | instrumented, measurement only (`fw/images/timing/`) |
| TFIX1-TI | `7a81a75e` | 63,708 | instrumented, measurement only |
| USBCTL2-TI | `3ab1641f` | 68,564 | instrumented, measurement only; no TFIX1 in it |

## Baseline test results (Linux, 2026-12-21)

| Category | Suite | Result | Establishes / does not establish |
|---|---|---|---|
| Firmware-core unit (source compiled for PC) | `test_p51ctl_firmware` | 33 OK | parser and state machine semantics; not MCU timing |
| Second-implementation differential | `test_model_vs_firmware`, `test_model_fixtures` | 1 + 2 OK | model ≡ firmware core over 3,000 streams; both could share a spec error |
| Compiled-code emulation | Phase I 9, TFIX1 9, compiled images 8, release reproduce 1 | all OK | ARM machine code behaviour in Unicorn; time is estimated |
| Historical | HOPDIAG 3.4.1 host 11, bench logs 3 | OK | reproduces historical defects in simulation |
| Host tool | `test_host_tool` | 3 OK | selftest path only |
| Executed real source (host harness) | `p51-v13/host-harness` | 43 OK | register-write fidelity vs V13; timing modelled |
| Codex GUI/host | 13 suites (experiment, workflow, recorder, simulator, runner, decide …) | all OK | simulated instruments only |
| Takeover host layer (independent devices) | `test_p51ctl_link` 18, `test_p51ctl_experiment` 6, `test_p51_workflow` 12 | all OK | host layer agrees with the compiled firmware core *and* the model; simulated time only |
| Browser | `test_gui_browser`, `test_extracted_gui_package` | PASS (2,202 files) | Linux Chrome; not Windows |
| Static verifiers | `verify_stage1`–`4`, `6` OK | | stage 3 was stale (TAKEOVER-D3), fixed |

## Reproduce

```sh
# toolchain (hash-pinned): xpack-arm-none-eabi-gcc-8.3.1-1.4-linux-x64.tar.gz  31338c3b…46597
#                          package_multi_4in1_stm32_board_v1.3.1.tar.gz       1b95420a…ffece3
pip install pyelftools unicorn pyserial playwright
GCC_BIN=<xpack>/bin BOARD=<…>/package_multi_4in1_stm32_board_v1.3.1 sh hopdiag-usb-audit/run_all.sh
python3 hopdiag-usb-audit/fw/build_variants.py --board $BOARD --gcc $GCC_BIN --out /tmp/bv --only r2 codex-ctl
(cd p51-v13/host-harness && python3 -m unittest test_firmware_harness test_bench_recorder)
python3 tools/test_gui_browser.py   # HDNG_CHROMIUM=<path> to choose a browser
```

## Exact next steps

1. **Separate reviewer:** review USBCTL2 (`takeover/HARDWARE_READINESS.md`). The instrumented builds now exist (IV D-10), and the plan's steps T1–T3 use them. Any bench step needs the operator's authorization; T1, T2 and B do not depend on the USBCTL2 review. No combined USBCTL2+TFIX1 image until both pass separately.
2. Next offline work, in order: #12 reviewer handoff and DTR-race guarantees (including the `emu_service.py` `_avail` stub); #13 UX integration; #14 two-receiver alignment; #15 Milestone E; #17 Grok contract; #16 research.
3. Older items: §6 edge-case to test mapping (U2); Milestone E per-parameter table for the 11 SGF22 parameters (`op_slot_us` and `bind_identity` need safety review); integrate the `antigravity/hopdiag-qa` Windows findings.
4. §6 edge-case to test mapping (U2). The timing criteria table (§17) is now in HARDWARE_VALIDATION_PLAN (U4*, T*, M*).

## Status-document map (§24)

| Required | Where |
|---|---|
| TAKEOVER_AUDIT, REQUIREMENTS_TRACEABILITY | `takeover/` |
| DEVELOPMENT_STATUS | `/DEVELOPMENT_STATUS.md` (GUI) + `hopdiag-usb-audit/DEVELOPMENT_STATUS.md` (firmware) |
| ARCHITECTURE | `hopdiag-ng/docs/ARCHITECTURE.md` |
| CONTROL_PROTOCOL | `hopdiag-usb-audit/CONTROL_PROTOCOL.md` (authoritative, protocol 1) |
| HARDWARE_VALIDATION_PLAN | `hopdiag-usb-audit/FIRST_HARDWARE_TEST.md` + `HARDWARE_VALIDATION_CHECKLIST.md` (TFIX1 procedure still to add) |
| KNOWN_LIMITATIONS, NEXT_ACTIONS | this file + TAKEOVER_AUDIT §5, §8 |
| OPEN_HYPOTHESES | `p51-v13/independent-review/P51_CAUSAL_HYPOTHESIS_MATRIX.md` (registry not yet built) |
| EXPERIMENT_REGISTRY | `p51-v13/contributor-r2-run/*.experiment.json` (registry not yet built) |
| VERIFICATION_REPORT | baseline table above; `independent-verification/` (parallel session) |
| RECOVERY_INSTRUCTIONS | Reproduce section above |

## Constraints in force

No flashing, RF, binding, motors or surface movement. No changes to production F35 firmware, releases or upstream PRs. No force-push or history rewrite. `independent-verification/` belongs to the parallel verification session; the takeover does not edit it.
