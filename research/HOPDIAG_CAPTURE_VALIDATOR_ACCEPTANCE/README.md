# HOPDIAG-NG Independent Capture-Validator Acceptance, Browser Integration Review, and Mathematical Continuation

- **Branch:** `research/hopdiag-capture-validator-acceptance` (docs and reference tests only; no firmware, GUI, RX/TX implementation, or hardware-access changes)
- **Exact Evaluated Commit:** `origin/research/hopdiag-ng-irx4-beta` @ `97f4a55d4c774f1a165d204d3b413c0d3294c7be` (`hdng-capture-check/1`, which was remote HEAD when this evaluation began; `0974551c5f8dfb3a0c44b54bcc35935263e68eca` landed on remote after evaluation started and has not yet been re-evaluated)
- **Upstream Browser Reference Reviewed:** `https://github.com/raphaelcoeffic/mpmv2` `tools/sniffer_web/index.html` @ `374a1d4efae60e333aa310cce7857b6d252c5fe8` (main, 2026-12-18, page 22)
- **Epistemic Status:** All acceptance results, equivalence-vector checks, and mathematical reference tests in this package are **emulator/simulated** (0 hardware-validated, 0 live RF, 0 serial-port captures).
- **Governance:** Existing Set 1 (`research/hopdiag-independent-acceptance` @ `cfa5d7d`) and private sealed Set 2 discovery evaluations are preserved untouched. The 33 held-out capture-validator acceptance fixtures and their exact parameters remain strictly private until the designated evaluation milestone; SHA-256 commitments to the sealed fixtures, ground truth, and raw predictions are published in `REDACTED_EVALUATION_REPORT.md` and `results/REDACTED_RESULTS.json`.

## Contents

### 1. Independent Capture-Validator Acceptance Evaluation (Redacted)
- `ACCEPTANCE_METHODOLOGY_AND_SCORING.md` — Two-phase blinded evaluation protocol, 16-category taxonomy, 10 separate scoring dimensions (`D1`–`D10`), and counterfactual repeat-resolution rules.
- `REDACTED_EVALUATION_REPORT.md` — Full 10-dimension redacted scorecard on `97f4a55`, 10 root-cause bug classes (`BC-1`–`BC-10`, prioritized P0/P1/P2), corrective recommendations, reproducibility instructions, and SHA-256 commitments to the sealed fixtures and ground truth.
- `results/REDACTED_RESULTS.json` — Machine-readable aggregate metrics, Wilson 95% intervals, bug-class counts, and sealed commitment hashes (no fixture parameters or ground-truth details).

### 2. Browser Integration Review & Python/JS Behavioral Specification
- `BROWSER_INTEGRATION_REVIEW.md` — Code-grounded review of `sniffer_web` (`374a1d4`) across Pathway A (XN297Dump USB-debug) and Pathway B (dedicated HOPDIAG RX firmware): 15 findings (including DTR-off zero-output blocker on STM32 Maple USB core, `@`-line filter dropping Pathway A frames, non-passive auto-reconnect/probe, two-clock mismatch, and misleading aggregate counters) and 8 prioritized recommendations.
- `SHARED_VALIDATOR_BEHAVIORAL_SPEC.md` — Normative `hdng-capture-canon/1` behavioral specification ensuring exact verdict and reason-code parity between Python and browser JavaScript validators.
- `equivalence_vectors/` — 26 independent public equivalence vectors (`vectors.json`), stdlib-only reference oracle (`canonical_reference.py`), generator (`build_vectors.py`), verification runner (`verify_python_equivalence.py`), dev-case crosscheck (`crosscheck_dev_vectors.py`), and frozen `97f4a55` comparison outputs (`results/`).

### 3. Mathematical Continuation (Extends `0c3a311`)
- `MATHEMATICAL_CONTINUATION_IDENTITY_AND_SUFFICIENCY.md` — Implementation-ready mathematics and pseudocode extending `research/hopdiag-independent-audit` @ `0c3a311` without repeating prior derivations: identity-dependent properties and general channel-generator likelihood, bind-to-operation identity transition tiers, multi-emitter contamination proof and period-lattice mixture test, counter-vs-control discrimination, experiment-specific evidence sufficiency, and repeat-value / move-on coupling to EIG.
- `math_continuation_reference/` — Stdlib-only Python reference modules (`identity_model.py`, `sufficiency_eig.py`), 33 deterministic reference tests (`test_math_continuation.py`, `run_tests.py`), and frozen test results (`results/continuation_test_results.json`).

### 4. Integrity
- `SHA256SUMS.txt` — SHA-256 manifest for every file in this directory (`sha256sum -c SHA256SUMS.txt`).
