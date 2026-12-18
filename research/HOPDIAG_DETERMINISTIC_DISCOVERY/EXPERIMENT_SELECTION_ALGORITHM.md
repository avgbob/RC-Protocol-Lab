# Deterministic Experiment Selection Algorithm

**Module:** `hopdiag_discovery/planner.py`  
**Goal:** Select the highest-information, lowest-cost, safe, and non-redundant experiment from a candidate pool to separate competing hypotheses in a deterministic version space.

---

## 1. Version-Space State & Measurement Uncertainty

- Maintain surviving hypothesis set `H_t ⊆ H_0` and cumulative mismatch counts `m(h)` across all `h ∈ H_0`.
- Each hypothesis `h` predicts a non-empty outcome tuple `O(h, e)` for candidate experiment `e`.
- Each executed experiment returns `ExperimentOutcome(observed_value, uncertainty_set, valid)`:
  - If `valid == False`, `H_t` is left unchanged (corrupted/dropped captures never falsely eliminate a valid hypothesis).
  - If `uncertainty_set` is non-empty (e.g., noisy measurement compatible with `{r, (r+1)%5}`), a hypothesis `h` survives iff `O(h, e) ∩ uncertainty_set ≠ ∅`.

## 2. Safety, Capability, and Redundancy Filtering

Before ranking, `eligible_candidates()` removes any experiment that:
1. Has already been executed (`exp_id ∈ executed_ids`).
2. Carries `unsafe_reason` or any forbidden safety tag (`flight_test`, `motors_connected`, `unbounded_throttle`).
3. Requires any hardware capability missing from `interface.available_capabilities()`.
4. (For adaptive planners) Does not partition `H_t` into `>= 2` strictly smaller outcome buckets (zero-information redundant probe).

## 3. Operational Cost Model

Every candidate experiment carries `ExperimentCost(estimated_time_s, operator_actions, power_cycles, captures, setup_effort)` mapped to a deterministic penalty:
```text
cost_penalty(e) = 0.002 * time_s + 0.35 * power_cycles + 0.05 * operator_actions + 0.10 * setup_effort
```

## 4. Four Selectable Planners

1. **`FixedExhaustivePlanner`:** Executes eligible candidates in fixed catalog order without adaptive pruning.
2. **`SequentialRulePlanner`:** Selects the lowest-cost separating experiment in deterministic order.
3. **`EntropyInfoGainPlanner`:** Maximizes `IG(e) / (1 + cost_penalty(e))` where `IG(e) = H(H_t) - E_o[H(H_t | o)]`.
   - **Calibration Guard:** If `calibrated_prior` is not provided on all surviving hypotheses, the planner computes uniform combinatorial split entropy and emits an explicit warning that it is *not* a calibrated Bayesian posterior.
4. **`MinimaxSeparationPlanner` (Recommended Default when Priors Are Uncalibrated):**
   - Requires **zero** priors or likelihood assumptions.
   - Maximizes guaranteed worst-case fractional elimination per unit cost:
     ```text
     score(e) = ((|H_t| - max_o |H_{t,o}|) / |H_t|) / (1 + cost_penalty(e))
     ```
   - Deterministic tie-breakers: (1) larger guaranteed elimination count, (2) more distinct outcome buckets, (3) smaller expected remaining set size, (4) lexicographic `exp_id`.

## 5. Stopping Criteria, Abstention, Misspecification, and Confirmation

- **`MODEL_MISSPECIFICATION`:** Triggered immediately when `|H_t| == 0`. Emits the falsifying experiment, observed value, and the top-3 closest hypotheses by mismatch count.
- **`ABSTAIN_UNRESOLVABLE`:** Triggered when `|H_t| > 1` and zero remaining eligible experiments can separate any pair of surviving hypotheses.
- **`NEEDS_CONFIRMATION` -> `CONFIRMED`:** When `|H_t| == 1` and `require_confirmation == True`, the planner schedules one additional non-redundant held-out confirmation experiment. If its outcome matches the sole survivor, status becomes `CONFIRMED`; if it contradicts the survivor, status flips to `MODEL_MISSPECIFICATION`.
- **`BUDGET_EXHAUSTED`:** Triggered when executed count reaches `max_experiments`.

## 6. Deterministic Selection Explanation

Every chosen experiment emits a `SelectionExplanation` containing: `chosen_exp_id`, `planner_name`, `score`, `surviving_before`, `outcome_partition`, `worst_case_remaining`, `expected_remaining`, `information_gain_bits` (if applicable), `cost`, `runner_up_summary`, and a human-readable `rationale` string.
