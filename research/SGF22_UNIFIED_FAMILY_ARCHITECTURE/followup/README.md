# SGF22 Unified Family Architecture — Adversarial Review & Follow-Up

This directory contains the targeted adversarial review and real target-architecture validation of commit `6d7f38124ee834a1ce6229e8363d5bdcf7732c89` (preserving all earlier files, including `P51_A160_FROZEN_PREDICTIONS.md` from `b4797176`, byte-for-byte unchanged).

## Deliverables (14 Core Files)
1. `ADVERSARIAL_REVIEW.md` — Master summary of audited claims, retractions, and corrections.
2. `FREQUENCY_FORMULA_SENSITIVITY.md` — 8-candidate STM32 & AVR ROM/instruction benchmark for `rf_ch[5][4]`.
3. `TRAVERSAL_CONFIDENCE_AUDIT.md` — Retraction of pooled `p = 3.57 × 10^-6`; corrected prospective/retrospective bounds.
4. `TARGET_ARCHITECTURE_SIZE_COMPARISON.csv` — Full 30-build real MultiProtocol integration matrix (STM32 4-in-1, 5-in-1, T18, T-Lite, AVR × telem ON/OFF × Arch A/B/C).
5. `TARGET_BUILD_VALIDATION.md` — Detailed analysis of the 30 real builds, isolated object stack/branch audits, and 6,445-event stream-equivalence testing.
6. `PROTOCOL_ANCESTRY_QUALIFICATION.md` — 5-tier evidence separation and H1 (Single-OEM) vs. H2 (Shared Reference SDK) analysis.
7. `P51_A160_PREDICTION_SCORING.md` — Strict audit of frozen P-51D/A160 predictions against upstream `#1195`.
8. `P51_A160_MINIMUM_TEST_PLAN.md` — Minimum 4-step bench plan to resolve remaining P-51D/A160 unknowns.
9. `GENERALIZED_HOPDIAG_TECHNICAL_SPEC.md` — Firmware/host split grounded in `hopdiag/3.4.1/` preserving all hard safety interlocks.
10. `PROTOCOL_PROFILE_SCHEMA.md` — JSON Schema (`hd_profile_v1`) and 48-byte STM32 struct mapping.
11. `PASSIVE_TO_ACTIVE_AUTOMATION_DESIGN.md` — Uncertainty-aware passive-to-active loop with observability gating and anti-overfitting stops.
12. `STAGED_HARNESS_IMPLEMENTATION_PLAN.md` — 3-stage plan and honest audit of the "~20-minute" bench estimate.
13. `REMAINING_RESEARCH_PRIORITIES.md` — Ranked engineering backlog (Do Now / Do Next / Defer).
14. `ENGINEERING_RECOMMENDATION.md` — Final recommendations and direct answers to all 8 engineering questions.

## Scripts & Measured Data
- `scripts/benchmark_freq_formulas.py` -> `data/freq_formula_benchmark.json`
- `scripts/audit_traversal_confidence.py` -> `data/traversal_confidence_audit.json`
- `scripts/benchmark_target_objects.py` -> `data/target_object_audit.json`
- `scripts/run_real_mpm_builds.py` -> `data/real_mpm_build_results.json` & `TARGET_ARCHITECTURE_SIZE_COMPARISON.csv`
- `scripts/test_stream_equivalence.c` — 6,445-event multi-subtype stream & telemetry equivalence verifier.
- `build_results/SGF22_archB.ino` & `build_results/SGF22_archC.ino` — Real MultiProtocol drop-in implementations compiled across all 30 builds.
