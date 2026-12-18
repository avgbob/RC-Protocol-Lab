"""Deterministic experiment selection and version-space hypothesis management.

Implements four planners behind a common generic ExperimentInterface:
  1. FixedExhaustivePlanner
  2. SequentialRulePlanner
  3. EntropyInfoGainPlanner (with explicit uncalibrated-prior guard)
  4. MinimaxSeparationPlanner (prior-free worst-case hypothesis separation)
"""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from .models import (
    ExperimentCost,
    ExperimentOutcome,
    ExperimentSpec,
    Hypothesis,
    PlannerStatus,
    PlannerStepResult,
    SelectionExplanation,
)


class ExperimentInterface(ABC):
    """Generic execution interface decoupled from any specific hardware or firmware."""

    @abstractmethod
    def available_capabilities(self) -> Set[str]:
        """Return hardware/acquisition capabilities supported by this backend."""

    @abstractmethod
    def execute(self, exp: ExperimentSpec) -> ExperimentOutcome:
        """Execute an experiment and return its observed outcome."""


@dataclass
class CostWeights:
    """Deterministic operational cost penalty weights."""

    time_weight: float = 0.002  # per second
    power_cycle_weight: float = 0.35
    operator_action_weight: float = 0.05
    setup_effort_weight: float = 0.10

    def penalty(self, cost: ExperimentCost) -> float:
        return (
            self.time_weight * cost.estimated_time_s
            + self.power_cycle_weight * cost.power_cycles
            + self.operator_action_weight * cost.operator_actions
            + self.setup_effort_weight * cost.setup_effort
        )


def is_experiment_safe_and_supported(
    exp: ExperimentSpec,
    capabilities: Set[str],
) -> Tuple[bool, Optional[str]]:
    """Enforce hard safety interlocks and capability filtering."""
    if exp.unsafe_reason:
        return False, f"Unsafe experiment rejected: {exp.unsafe_reason}"
    forbidden = {"flight_test", "motors_connected", "unbounded_throttle"}
    bad_tags = forbidden.intersection(exp.safety_tags)
    if bad_tags:
        return False, f"Forbidden safety tag(s): {sorted(bad_tags)}"
    missing = set(exp.required_capabilities) - capabilities
    if missing:
        return False, f"Missing capability(ies): {sorted(missing)}"
    return True, None


def _partition_hypotheses(
    surviving: Sequence[Hypothesis],
    exp: ExperimentSpec,
) -> Dict[str, List[str]]:
    """Map each predicted outcome string to the list of surviving hypothesis IDs consistent with it.
    A hypothesis that predicts multiple outcomes (ambiguity) appears in each corresponding bucket."""
    buckets: Dict[str, List[str]] = defaultdict(list)
    for h in surviving:
        preds = h.predict(exp)
        if not preds:
            buckets["UNPREDICTED"].append(h.hyp_id)
        else:
            for val in preds:
                buckets[str(val)].append(h.hyp_id)
    return dict(buckets)


def _shannon_entropy_gain(
    surviving: Sequence[Hypothesis],
    partition: Dict[str, List[str]],
    use_calibrated_priors: bool,
) -> Tuple[float, bool]:
    """Compute expected information gain (bits).
    Returns (gain_bits, calibrated_flag). If priors are absent, computes uniform-weight
    combinatorial split entropy and marks calibrated_flag=False so callers never misread it
    as a calibrated Bayesian posterior."""
    n = len(surviving)
    if n <= 1:
        return 0.0, use_calibrated_priors

    if use_calibrated_priors and all(h.calibrated_prior is not None and h.calibrated_prior > 0 for h in surviving):
        raw_w = {h.hyp_id: float(h.calibrated_prior) for h in surviving}  # type: ignore[arg-type]
        z = sum(raw_w.values())
        weights = {k: v / z for k, v in raw_w.items()}
        calibrated = True
    else:
        weights = {h.hyp_id: 1.0 / n for h in surviving}
        calibrated = False

    h_before = -sum(p * math.log2(p) for p in weights.values() if p > 0)

    # Fractional membership if a hypothesis spans multiple outcome buckets
    mem_counts: Dict[str, int] = defaultdict(int)
    for hids in partition.values():
        for hid in hids:
            mem_counts[hid] += 1

    h_after = 0.0
    for hids in partition.values():
        bucket_mass = sum(weights[hid] / mem_counts[hid] for hid in hids)
        if bucket_mass <= 0:
            continue
        inner = 0.0
        for hid in hids:
            p_cond = (weights[hid] / mem_counts[hid]) / bucket_mass
            if p_cond > 0:
                inner -= p_cond * math.log2(p_cond)
        h_after += bucket_mass * inner

    return max(0.0, h_before - h_after), calibrated


class BaseExperimentPlanner(ABC):
    """Base deterministic experiment planner with version-space tracking,
    misspecification detection, abstention, and confirmation scheduling."""

    name: str = "base"

    def __init__(
        self,
        hypotheses: Sequence[Hypothesis],
        candidate_experiments: Sequence[ExperimentSpec],
        capabilities: Set[str],
        cost_weights: Optional[CostWeights] = None,
        max_experiments: int = 30,
        require_confirmation: bool = True,
    ) -> None:
        self.all_hypotheses: Dict[str, Hypothesis] = {h.hyp_id: h for h in hypotheses}
        self.surviving_ids: List[str] = [h.hyp_id for h in hypotheses]
        self.eliminated_ids: List[str] = []
        self.candidates: List[ExperimentSpec] = list(candidate_experiments)
        self.capabilities: Set[str] = set(capabilities)
        self.cost_weights: CostWeights = cost_weights or CostWeights()
        self.max_experiments: int = max_experiments
        self.require_confirmation: bool = require_confirmation

        self.executed_ids: Set[str] = set()
        self.history: List[Tuple[ExperimentSpec, ExperimentOutcome]] = []
        self.confirmation_done: bool = False
        self.mismatch_counts: Dict[str, int] = {h.hyp_id: 0 for h in hypotheses}

    def surviving_hypotheses(self) -> List[Hypothesis]:
        return [self.all_hypotheses[hid] for hid in self.surviving_ids]

    def eligible_candidates(self) -> Tuple[List[ExperimentSpec], List[str]]:
        eligible: List[ExperimentSpec] = []
        filtered_notes: List[str] = []
        for exp in self.candidates:
            if exp.exp_id in self.executed_ids:
                continue
            ok, reason = is_experiment_safe_and_supported(exp, self.capabilities)
            if ok:
                eligible.append(exp)
            elif reason:
                filtered_notes.append(f"{exp.exp_id}: {reason}")
        return eligible, filtered_notes

    def observe(self, exp: ExperimentSpec, outcome: ExperimentOutcome) -> PlannerStepResult:
        """Update version space with an observed outcome, respecting measurement uncertainty."""
        self.executed_ids.add(exp.exp_id)
        self.history.append((exp, outcome))

        if not outcome.valid:
            return PlannerStepResult(
                status=PlannerStatus.CONTINUE,
                selected_experiment=None,
                explanation=None,
                surviving_hypotheses=list(self.surviving_ids),
                eliminated_hypotheses=list(self.eliminated_ids),
                warnings=[f"Outcome for {exp.exp_id} marked invalid; version space unchanged."],
            )

        acceptable: Set[str] = (
            {str(v) for v in outcome.uncertainty_set}
            if outcome.uncertainty_set
            else {str(outcome.observed_value)}
        )

        # Update mismatch counts across ALL hypotheses (for misspecification diagnostics)
        for hid, h in self.all_hypotheses.items():
            preds = {str(v) for v in h.predict(exp)}
            if preds.isdisjoint(acceptable):
                self.mismatch_counts[hid] += 1

        new_surviving: List[str] = []
        for hid in self.surviving_ids:
            h = self.all_hypotheses[hid]
            preds = {str(v) for v in h.predict(exp)}
            if not preds.isdisjoint(acceptable):
                new_surviving.append(hid)
            else:
                self.eliminated_ids.append(hid)

        self.surviving_ids = new_surviving

        if len(self.surviving_ids) == 0:
            closest = sorted(self.mismatch_counts.items(), key=lambda kv: (kv[1], kv[0]))[:3]
            return PlannerStepResult(
                status=PlannerStatus.MODEL_MISSPECIFICATION,
                selected_experiment=None,
                explanation=None,
                surviving_hypotheses=[],
                eliminated_hypotheses=list(self.eliminated_ids),
                warnings=["All hypotheses falsified: true protocol rule lies outside current hypothesis space."],
                diagnostics={
                    "closest_hypotheses_by_mismatches": closest,
                    "falsifying_experiment": exp.exp_id,
                    "observed_value": str(outcome.observed_value),
                },
            )

        if exp.is_confirmation and len(self.surviving_ids) == 1:
            self.confirmation_done = True
            return PlannerStepResult(
                status=PlannerStatus.CONFIRMED,
                selected_experiment=None,
                explanation=None,
                surviving_hypotheses=list(self.surviving_ids),
                eliminated_hypotheses=list(self.eliminated_ids),
            )

        status = PlannerStatus.NEEDS_CONFIRMATION if (len(self.surviving_ids) == 1 and self.require_confirmation) else (
            PlannerStatus.CONVERGED if len(self.surviving_ids) == 1 else PlannerStatus.CONTINUE
        )
        return PlannerStepResult(
            status=status,
            selected_experiment=None,
            explanation=None,
            surviving_hypotheses=list(self.surviving_ids),
            eliminated_hypotheses=list(self.eliminated_ids),
        )

    def _select_confirmation_experiment(
        self,
        eligible: Sequence[ExperimentSpec],
    ) -> Optional[Tuple[ExperimentSpec, SelectionExplanation]]:
        """Pick an independent confirmation experiment not yet run, preferring lowest cost
        and non-redundant parameters (tagged is_confirmation or distinct probe)."""
        if not eligible:
            return None
        conf_pool = [e for e in eligible if e.is_confirmation] or list(eligible)
        chosen = min(conf_pool, key=lambda e: (self.cost_weights.penalty(e.cost), e.exp_id))
        winner = self.all_hypotheses[self.surviving_ids[0]]
        pred = winner.predict(chosen)
        expl = SelectionExplanation(
            chosen_exp_id=chosen.exp_id,
            planner_name=self.name,
            score=0.0,
            surviving_before=1,
            outcome_partition={str(pred[0]) if pred else "UNPREDICTED": [winner.hyp_id]},
            worst_case_remaining=1,
            expected_remaining=1.0,
            information_gain_bits=0.0,
            cost=chosen.cost,
            runner_up_summary=[],
            rationale=(
                f"Independent confirmation for sole surviving hypothesis '{winner.hyp_id}': "
                f"predicts {pred}; any mismatch will trigger MODEL_MISSPECIFICATION."
            ),
        )
        # Mark a confirmation copy so observe() recognizes confirmation completion
        conf_spec = ExperimentSpec(
            exp_id=chosen.exp_id,
            kind=chosen.kind,
            description=chosen.description,
            parameters=chosen.parameters,
            cost=chosen.cost,
            required_capabilities=chosen.required_capabilities,
            safety_tags=chosen.safety_tags,
            unsafe_reason=chosen.unsafe_reason,
            is_confirmation=True,
        )
        return conf_spec, expl

    @abstractmethod
    def _rank_candidates(
        self,
        surviving: Sequence[Hypothesis],
        eligible: Sequence[ExperimentSpec],
    ) -> Tuple[ExperimentSpec, SelectionExplanation, List[str]]:
        """Select the best discriminating experiment among eligible candidates."""

    def propose_next(self) -> PlannerStepResult:
        """Propose the next experiment or emit a terminal status (CONVERGED/CONFIRMED/ABSTAIN/MISSPECIFIED/BUDGET)."""
        if len(self.surviving_ids) == 0:
            return PlannerStepResult(
                status=PlannerStatus.MODEL_MISSPECIFICATION,
                selected_experiment=None,
                explanation=None,
                surviving_hypotheses=[],
                eliminated_hypotheses=list(self.eliminated_ids),
            )

        if len(self.history) >= self.max_experiments:
            return PlannerStepResult(
                status=PlannerStatus.BUDGET_EXHAUSTED,
                selected_experiment=None,
                explanation=None,
                surviving_hypotheses=list(self.surviving_ids),
                eliminated_hypotheses=list(self.eliminated_ids),
                warnings=[f"Experiment budget ({self.max_experiments}) reached."],
            )

        eligible, filtered_notes = self.eligible_candidates()

        if len(self.surviving_ids) == 1:
            if not self.require_confirmation or self.confirmation_done:
                return PlannerStepResult(
                    status=PlannerStatus.CONFIRMED if self.confirmation_done else PlannerStatus.CONVERGED,
                    selected_experiment=None,
                    explanation=None,
                    surviving_hypotheses=list(self.surviving_ids),
                    eliminated_hypotheses=list(self.eliminated_ids),
                )
            conf = self._select_confirmation_experiment(eligible)
            if conf is None:
                return PlannerStepResult(
                    status=PlannerStatus.CONVERGED,
                    selected_experiment=None,
                    explanation=None,
                    surviving_hypotheses=list(self.surviving_ids),
                    eliminated_hypotheses=list(self.eliminated_ids),
                    warnings=["No additional independent confirmation experiment available."],
                )
            spec, expl = conf
            return PlannerStepResult(
                status=PlannerStatus.NEEDS_CONFIRMATION,
                selected_experiment=spec,
                explanation=expl,
                surviving_hypotheses=list(self.surviving_ids),
                eliminated_hypotheses=list(self.eliminated_ids),
            )

        # Filter to experiments that actually separate at least 2 surviving hypotheses
        surviving = self.surviving_hypotheses()
        separating = [
            e for e in eligible
            if len(_partition_hypotheses(surviving, e)) >= 2
            and max(len(v) for v in _partition_hypotheses(surviving, e).values()) < len(surviving)
        ]

        if not separating:
            return PlannerStepResult(
                status=PlannerStatus.ABSTAIN_UNRESOLVABLE,
                selected_experiment=None,
                explanation=None,
                surviving_hypotheses=list(self.surviving_ids),
                eliminated_hypotheses=list(self.eliminated_ids),
                warnings=[
                    f"ABSTAIN: {len(self.surviving_ids)} surviving hypotheses are observationally "
                    f"indistinguishable under all remaining eligible experiments."
                ],
                diagnostics={"filtered_out_experiments": filtered_notes},
            )

        chosen, expl, warnings = self._rank_candidates(surviving, separating)
        return PlannerStepResult(
            status=PlannerStatus.CONTINUE,
            selected_experiment=chosen,
            explanation=expl,
            surviving_hypotheses=list(self.surviving_ids),
            eliminated_hypotheses=list(self.eliminated_ids),
            warnings=warnings,
        )


class FixedExhaustivePlanner(BaseExperimentPlanner):
    """Runs eligible experiments in fixed catalog order without adaptive pruning."""

    name = "fixed_exhaustive"

    def propose_next(self) -> PlannerStepResult:
        if len(self.surviving_ids) == 0:
            return PlannerStepResult(
                PlannerStatus.MODEL_MISSPECIFICATION, None, None, [], list(self.eliminated_ids)
            )
        if len(self.history) >= self.max_experiments:
            return PlannerStepResult(
                PlannerStatus.BUDGET_EXHAUSTED, None, None, list(self.surviving_ids), list(self.eliminated_ids)
            )
        eligible, _ = self.eligible_candidates()
        if not eligible:
            status = PlannerStatus.CONVERGED if len(self.surviving_ids) == 1 else PlannerStatus.ABSTAIN_UNRESOLVABLE
            return PlannerStepResult(status, None, None, list(self.surviving_ids), list(self.eliminated_ids))
        chosen = eligible[0]
        part = _partition_hypotheses(self.surviving_hypotheses(), chosen)
        worst = max((len(v) for v in part.values()), default=len(self.surviving_ids))
        expl = SelectionExplanation(
            chosen_exp_id=chosen.exp_id,
            planner_name=self.name,
            score=0.0,
            surviving_before=len(self.surviving_ids),
            outcome_partition=part,
            worst_case_remaining=worst,
            expected_remaining=float(worst),
            information_gain_bits=None,
            cost=chosen.cost,
            runner_up_summary=[],
            rationale="Fixed exhaustive schedule: next unexecuted experiment in predetermined order.",
        )
        return PlannerStepResult(
            PlannerStatus.CONTINUE, chosen, expl, list(self.surviving_ids), list(self.eliminated_ids)
        )

    def _rank_candidates(self, surviving, eligible):  # pragma: no cover
        raise NotImplementedError


class SequentialRulePlanner(BaseExperimentPlanner):
    """Selects the first separating experiment in fixed heuristic order (cheapest first)."""

    name = "sequential_rule"

    def _rank_candidates(
        self,
        surviving: Sequence[Hypothesis],
        eligible: Sequence[ExperimentSpec],
    ) -> Tuple[ExperimentSpec, SelectionExplanation, List[str]]:
        ordered = sorted(eligible, key=lambda e: (self.cost_weights.penalty(e.cost), e.exp_id))
        chosen = ordered[0]
        part = _partition_hypotheses(surviving, chosen)
        worst = max(len(v) for v in part.values())
        exp_rem = sum(len(v) ** 2 for v in part.values()) / len(surviving)
        expl = SelectionExplanation(
            chosen_exp_id=chosen.exp_id,
            planner_name=self.name,
            score=-self.cost_weights.penalty(chosen.cost),
            surviving_before=len(surviving),
            outcome_partition=part,
            worst_case_remaining=worst,
            expected_remaining=round(exp_rem, 4),
            information_gain_bits=None,
            cost=chosen.cost,
            runner_up_summary=[f"{e.exp_id} (cost_pen={self.cost_weights.penalty(e.cost):.3f})" for e in ordered[1:4]],
            rationale=(
                f"Sequential rule: lowest-cost separating experiment ({chosen.exp_id}); "
                f"splits {len(surviving)} hypotheses into {len(part)} outcomes (worst-case {worst})."
            ),
        )
        return chosen, expl, []


class EntropyInfoGainPlanner(BaseExperimentPlanner):
    """Maximizes expected Shannon entropy reduction per unit operational cost.
    Emits an explicit warning whenever calibrated priors are unavailable."""

    name = "entropy_info_gain"

    def _rank_candidates(
        self,
        surviving: Sequence[Hypothesis],
        eligible: Sequence[ExperimentSpec],
    ) -> Tuple[ExperimentSpec, SelectionExplanation, List[str]]:
        scored = []
        any_uncalibrated = False
        for e in eligible:
            part = _partition_hypotheses(surviving, e)
            ig, calibrated = _shannon_entropy_gain(surviving, part, use_calibrated_priors=True)
            if not calibrated:
                any_uncalibrated = True
            cost_pen = self.cost_weights.penalty(e.cost)
            utility = ig / (1.0 + cost_pen)
            worst = max(len(v) for v in part.values())
            exp_rem = sum(len(v) ** 2 for v in part.values()) / len(surviving)
            scored.append((utility, ig, -worst, -cost_pen, e, part, worst, exp_rem))

        scored.sort(key=lambda t: (-t[0], -t[1], -t[2], t[4].exp_id))
        top = scored[0]
        utility, ig, _, _, chosen, part, worst, exp_rem = top
        warnings = (
            ["Calibrated priors unavailable; info gain computed over uniform combinatorial weights (not a calibrated Bayesian posterior)."]
            if any_uncalibrated
            else []
        )
        expl = SelectionExplanation(
            chosen_exp_id=chosen.exp_id,
            planner_name=self.name,
            score=round(utility, 6),
            surviving_before=len(surviving),
            outcome_partition=part,
            worst_case_remaining=worst,
            expected_remaining=round(exp_rem, 4),
            information_gain_bits=round(ig, 6),
            cost=chosen.cost,
            runner_up_summary=[
                f"{t[4].exp_id}: IG={t[1]:.3f}b, worst={t[6]}, util={t[0]:.3f}" for t in scored[1:4]
            ],
            rationale=(
                f"Entropy/cost planner chose {chosen.exp_id}: IG={ig:.3f} bits across "
                f"{len(part)} outcome buckets (worst-case {worst}/{len(surviving)} remaining, "
                f"cost_penalty={self.cost_weights.penalty(chosen.cost):.3f})."
            ),
        )
        return chosen, expl, warnings


class MinimaxSeparationPlanner(BaseExperimentPlanner):
    """Prior-free deterministic worst-case hypothesis separation:
    maximizes guaranteed worst-case elimination (N - max_o |H_o|) penalized by cost,
    breaking ties by number of distinct outcome buckets and expected remaining size."""

    name = "minimax_separation"

    def _rank_candidates(
        self,
        surviving: Sequence[Hypothesis],
        eligible: Sequence[ExperimentSpec],
    ) -> Tuple[ExperimentSpec, SelectionExplanation, List[str]]:
        n = len(surviving)
        scored = []
        for e in eligible:
            part = _partition_hypotheses(surviving, e)
            worst = max(len(v) for v in part.values())
            guaranteed_elim = n - worst
            n_buckets = len(part)
            exp_rem = sum(len(v) ** 2 for v in part.values()) / n
            cost_pen = self.cost_weights.penalty(e.cost)
            # Score: guaranteed elimination fraction divided by (1 + cost_penalty),
            # with tie-breaker on bucket count and lower expected remaining hypotheses.
            score = (guaranteed_elim / n) / (1.0 + cost_pen)
            scored.append((score, guaranteed_elim, n_buckets, -exp_rem, -cost_pen, e, part, worst, exp_rem))

        scored.sort(key=lambda t: (-t[0], -t[1], -t[2], -t[3], t[5].exp_id))
        top = scored[0]
        score, g_elim, n_buckets, _, _, chosen, part, worst, exp_rem = top
        expl = SelectionExplanation(
            chosen_exp_id=chosen.exp_id,
            planner_name=self.name,
            score=round(score, 6),
            surviving_before=n,
            outcome_partition=part,
            worst_case_remaining=worst,
            expected_remaining=round(exp_rem, 4),
            information_gain_bits=None,
            cost=chosen.cost,
            runner_up_summary=[
                f"{t[5].exp_id}: elim>={t[1]}, buckets={t[2]}, worst={t[7]}, score={t[0]:.3f}" for t in scored[1:4]
            ],
            rationale=(
                f"Minimax separation chose {chosen.exp_id} (prior-free): guarantees eliminating "
                f">= {g_elim}/{n} hypotheses (worst-case {worst} remaining across {n_buckets} outcomes; "
                f"cost_penalty={self.cost_weights.penalty(chosen.cost):.3f})."
            ),
        )
        return chosen, expl, []


def run_planner_loop(
    planner: BaseExperimentPlanner,
    interface: ExperimentInterface,
) -> Dict[str, Any]:
    """Execute a complete closed-loop deterministic investigation until a terminal status."""
    trace: List[Dict[str, Any]] = []
    total_time_s = 0.0
    total_actions = 0
    total_power_cycles = 0
    total_captures = 0

    while True:
        step = planner.propose_next()
        if step.selected_experiment is None:
            return {
                "planner": planner.name,
                "terminal_status": step.status.value,
                "surviving_hypotheses": step.surviving_hypotheses,
                "eliminated_count": len(step.eliminated_hypotheses),
                "experiments_run": len(trace),
                "total_captures": total_captures,
                "total_operator_actions": total_actions,
                "total_power_cycles": total_power_cycles,
                "estimated_time_s": round(total_time_s, 2),
                "warnings": step.warnings,
                "diagnostics": step.diagnostics,
                "trace": trace,
            }

        exp = step.selected_experiment
        outcome = interface.execute(exp)
        obs_res = planner.observe(exp, outcome)

        total_time_s += exp.cost.estimated_time_s
        total_actions += exp.cost.operator_actions
        total_power_cycles += exp.cost.power_cycles
        total_captures += exp.cost.captures

        trace.append(
            {
                "exp_id": exp.exp_id,
                "is_confirmation": exp.is_confirmation,
                "rationale": step.explanation.rationale if step.explanation else "",
                "observed_value": str(outcome.observed_value),
                "valid": outcome.valid,
                "surviving_after": list(obs_res.surviving_hypotheses),
                "status_after": obs_res.status.value,
            }
        )

        if obs_res.status in (
            PlannerStatus.MODEL_MISSPECIFICATION,
            PlannerStatus.CONFIRMED,
        ):
            return {
                "planner": planner.name,
                "terminal_status": obs_res.status.value,
                "surviving_hypotheses": obs_res.surviving_hypotheses,
                "eliminated_count": len(obs_res.eliminated_hypotheses),
                "experiments_run": len(trace),
                "total_captures": total_captures,
                "total_operator_actions": total_actions,
                "total_power_cycles": total_power_cycles,
                "estimated_time_s": round(total_time_s, 2),
                "warnings": obs_res.warnings,
                "diagnostics": obs_res.diagnostics,
                "trace": trace,
            }
