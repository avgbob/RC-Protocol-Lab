# Statistical Validation Specification

**Purpose:** Establish defensible statistical rules for the deterministic discovery engine so that no module or planner fabricates confidence values, pools correlated observations, or confuses exploratory fits with prospective proof.

---

## 1. No Invented Priors or Misleading Confidence Numbers

- When calibrated prior probabilities or likelihood models do not exist (the standard situation when reverse-engineering an unknown RC protocol), the engine uses **prior-free version-space elimination** (`MinimaxSeparationPlanner`).
- `EntropyInfoGainPlanner` is permitted only as a combinatorial split heuristic when priors are absent and **must** emit an explicit warning (`"Calibrated priors unavailable; info gain computed over uniform combinatorial weights (not a calibrated Bayesian posterior)."`). It must never report uniform split entropy as a calibrated Bayesian posterior probability.

## 2. Exploratory vs. Held-Out Prospective Separation

- **Rule:** Any hypothesis selected from an exploratory dataset (e.g., searching 46 features on 10 F35 identities) carries post-selection bias and cannot be reported as prospectively confirmed on the same data.
- **Enforcement in `planner.py`:** Reaching `|H_t| == 1` emits `NEEDS_CONFIRMATION`, not `CONFIRMED`. The planner must schedule at least one **independent held-out confirmation experiment** (`is_confirmation=True`) whose predicted outcome is fixed *before* execution. Any mismatch immediately triggers `MODEL_MISSPECIFICATION`.

## 3. Non-Parametric & Stratified Inference Rules

- **Recovery cycles (`recovery.py`):** Evaluate all 6 directed cycles using within-anchor pairwise concordance (Kendall-like `tau`). When reporting p-values on live bench rounds, use round-level permutation nulls within anchor strata and apply best-of-6 max-statistic selection correction (matching HOPDIAG 3.4.1 `f35sr_cycle.py`).
- **Blackout timing (`recovery.py`):** Always stratify `frozen` vs `advancing` comparisons strictly on **matched gap durations** so differing gap schedules cannot confound the step-count difference.
- **Change-point detection (`timing.py`):** Use non-parametric CUSUM + Pettitt U statistics (`detect_change_point()`) rather than Gaussian-assumption z-tests, because RF packet latencies and stick plateaus are non-Gaussian.
- **Multiple comparisons:** When declaring a family of `M` targeted tests simultaneously, apply Holm-Bonferroni correction across the declared family.

## 4. Correlated Observations & Shared Ancestry

- Never pool correlated observations (such as retrospective `sel = 3` captures across related SGF22 variants T28, J20, CX-10) as independent binomial trials.
- In `planner.py`, probes that predict identical outcomes across competing hypotheses contribute **zero** separating power and trigger `ABSTAIN_UNRESOLVABLE` rather than inflating confidence.
