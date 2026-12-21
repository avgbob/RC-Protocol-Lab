# REQUIREMENTS_TRACEABILITY

Source: master takeover assignment §§3–29 (operator, 2026-12-21). Status vocabulary per §24: Not started · Recovered · Designed · Implemented · Offline validated · HW validation pending · HW validated · Blocked · Rejected/superseded.

"Offline validated" means only that tests passed in this Linux workspace. The Evidence column says which kind: selftest, independent method, compiled-code emulation, static analysis.

| ID | Requirement (§) | Status | Implementation / location | Evidence | Gap |
|---|---|---|---|---|---|
| A1 | Recovery audit of repos, branches, handoffs (§3) | Implemented | `takeover/TAKEOVER_AUDIT.md`, `BRANCH_HEADS_20261221.md` | ls-remote, anchor resolution | `779115b`/`f766ad6` missing |
| A2 | Takeover branch, no overwrite or rewrite (§4) | Implemented | `claude/unified-protocol-lab-takeover` | remote SHAs verified after every push | |
| A3 | Provenance and dependency map (§4) | Designed | TAKEOVER_AUDIT §1–4 | | Machine-readable map not yet produced |
| F1 | Immutable R2/USBCTL1/TFIX1 refs, full hashes (§5) | Offline validated | TAKEOVER_AUDIT §4 | rebuilt bit-exact (compiled) | HW pending |
| F2 | Compiled-out = R2 for both (§5) | Offline validated | `build_variants.py` assertions | `run_all.sh` | |
| F3 | No premature USBCTL1+TFIX1 combination (§5) | Implemented | not built | | |
| U1 | USBCTL1 properties: option-2 gate, 4 confirmations, ≤120 s lease, revocations, SEQ_REUSED, idle execution (§6) | Offline validated (source tests, model, emulation) | `P51_usb_control.h`, CONTROL_PROTOCOL.md | 33 firmware-core tests, 3,000-stream model agreement, Phase I emulation; independent call-graph (`4629c6d`) | Takeover's own adversarial review of each §6 item not done; HW pending |
| U2 | §6 edge cases (cancel mid-apply, restart, bind, partial I/O, wrap, stalled host …) | Not started (takeover review) | | some covered by existing 33 + Phase I | Per-item mapping to tests needed |
| H1 | Historical HOPDIAG regression findings verified (§7) | Recovered | `HOPDIAG_USB_REUSE_AUDIT.md`, `KNOWN_DEFECT_REGRESSION_MATRIX.md`, `test_hopdiag_host_protocol.py` (11) | selftest on historical sim | |
| T1 | Timer lost-compare analysis; TFIX1 timer-only (§8) | Offline validated (emulation) | `timerfix-src`, `test_timer_fix.py` (9) | compiled `loop()` in Unicorn | Wrap/compare ordering not yet re-derived by an independent method; cold-start 5 ms finding not located yet |
| T2 | R2 vs TFIX1 HW comparison procedure (§8) | Designed, offline validated; HW pending | `HARDWARE_VALIDATION_PLAN.md` stage B, T1–T7 | R2 baseline recomputed from raw; negative control | Operator session |
| G1 | Recover Codex GUI, keep working functions (§9) | Offline validated | `hopdiag-ng/app`, `/p51` | Codex suites all pass; browser and extracted package pass | Windows untested |
| G2 | Unsupported operations visibly unavailable (§9) | Implemented, offline validated | `p51.html` disabled with reason; server refusal | `test_p51_workflow` default-refusal test | Audit the rest of the GUI for other live controls |
| P1 | Shared host protocol layer used by CLI and GUI (§10) | Implemented (GUI + CLI); offline validated | `hopdiag-ng/host/p51ctl_link.py` | 18 tests vs firmware core + model; fixtures; mutation | |
| P2 | Effective-config records, never infer apply (§10) | Implemented, offline validated | `Link.apply_preset` (bounded STATUS poll), `p51ctl_experiment` | apply/revert from STATUS + IDENT log tests | HW pending |
| P3 | Reserved verbs stay unsupported (§10) | Implemented (firmware + host) | firmware `ERR,UNSUPPORTED`; host refuses verbs absent from VERBS | `test_reserved_verbs_refused_locally` | |
| R1 | 11 SGF22 parameters recovered with semantics (§11) | Recovered | `PARAMETER_ROADMAP.json` (11 names), `SGF22_INIT_EVIDENCE.md` | | Per-parameter table (§11 fields) not yet written; `op_slot_us` and `bind_identity` need safety review |
| R2 | Incremental experimental firmware support (§11) | Not started | | | After C/D |
| X1 | Transition-capture definition integrated with corrections (§12) | Implemented (definition) | `p51_transition_capture.experiment.json` v1 | Codex: 11 commands pass receive-only allowlist; `test_experiment_dual` | Outcome taxonomy (§12, 7 outcomes) to verify in executor |
| B1 | P51 bind investigation continuity, state distinctions (§13) | Recovered | `p51_decide.py`, `P51_FIRMWARE_SELECTION.md`, `RADIO_STATE_TRANSITION_MATRIX.md` | `test_p51_decide` (9) | Stock-ID artifact unavailable here |
| N1 | Generalized layered capture/analysis (§14) | Recovered (partial) | `hopdiag-ng/` | Codex tests | Layer-separation audit not done; deferred recorder defects list not compiled |
| E1 | Hypothesis registry and recommendation (§15) | Not started | | `P51_CAUSAL_HYPOTHESIS_MATRIX.md` exists as prose | |
| S1 | Safety: offline only, radio ownership, no overrides (§16) | Implemented (process) | this takeover; D2 decision | | |
| TM2 | Instrumented timing builds R2-TI, TFIX1-TI, USBCTL2-TI (authorization 11:06, §2): margin, service time, ISR share, lateness, compare behaviour, overhead; references preserved | Implemented, offline validated; HW pending (authorization) | `takeover/timing/` (header, patcher, `TIMING_INSTRUMENTATION.md`); `fw/images/timing/`; stages TI-* in `p51_validation.py` | references byte-identical with option off (asserted); compiled per-function diff; emulated compiled-ELF test, mutation-checked (7/7 effective); overhead measured; validation self-test + negative control; release rebuild test | Emulation is not timing; only the USART2 ISR separated; operator authorization for T1–T3 |
| TM1 | Timing pass/fail criteria; 430 µs vs 500 µs (§17) | Designed; HW pending | plan U2/U4b/U4c/T5; 25 s judged inadequate, U4 added | criteria encoded in `p51_validation.py` | Long-duration soak not covered |
| W1 | Windows distribution, single launcher (§18) | Implemented (unverified) | `dist/RC-Protocol-Lab-GUI-review.zip`, `Run-P51CTL.ps1` | Linux extraction test | No Windows run; antigravity QA's 27 findings not integrated |
| V1 | Self-verification discipline (§19) | Implemented (process) | merged independent session `4629c6d` | | |
| TS1 | Run all tests, report by category (§20) | Offline validated | `takeover/baseline/` | see VERIFICATION in CURRENT_HANDOFF | `verify_stage3` stale (D3) |
| HW1 | First-hardware package, three independent conditions (§21) | Implemented, offline validated; HW pending | `dist/P51-Hardware-Validation-Package.zip`; R2 condition from existing HW evidence (documented) | packaged self-test, manifest | Windows run |
| EV1 | Evidence packages with manifest (§22) | Implemented (GUI export) | Collections ZIP export | Codex tests | |
| D1 | Status documents (§24) | Implemented (partial) | TAKEOVER_AUDIT, this file, CURRENT_HANDOFF | | Others mapped to existing equivalents in CURRENT_HANDOFF |
| C1 | Continuous commit and push, CURRENT_HANDOFF (§29) | Implemented | | remote SHA checks | |
