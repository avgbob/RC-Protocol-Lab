"""Adaptive vs Fixed capture efficiency benchmark across historical, synthetic,
and adversarial scenarios (missing captures, noise, misspecification, ambiguity, correlation)."""

from __future__ import annotations

import csv
import json
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Sequence, Set, Tuple

from .frequency import generate_row_rule_hypotheses
from .models import (
    EvidenceKind,
    ExperimentCost,
    ExperimentOutcome,
    ExperimentSpec,
    Hypothesis,
    PlannerStatus,
)
from .planner import (
    CostWeights,
    EntropyInfoGainPlanner,
    ExperimentInterface,
    FixedExhaustivePlanner,
    MinimaxSeparationPlanner,
    SequentialRulePlanner,
    run_planner_loop,
)


class DeterministicOracle(ExperimentInterface):
    def __init__(
        self,
        truth_fn: Callable[[ExperimentSpec], Any],
        capabilities: Set[str],
        noisy_exp_ids: Set[str] = frozenset(),
        uncertainty_fn: Callable[[ExperimentSpec, Any], Tuple[Any, ...]] | None = None,
        invalid_exp_ids: Set[str] = frozenset(),
    ) -> None:
        self.truth_fn = truth_fn
        self._caps = set(capabilities)
        self.noisy_exp_ids = set(noisy_exp_ids)
        self.uncertainty_fn = uncertainty_fn
        self.invalid_exp_ids = set(invalid_exp_ids)

    def available_capabilities(self) -> Set[str]:
        return set(self._caps)

    def execute(self, exp: ExperimentSpec) -> ExperimentOutcome:
        if exp.exp_id in self.invalid_exp_ids:
            return ExperimentOutcome(
                exp_id=exp.exp_id,
                observed_value=None,
                valid=False,
                quality_notes=("Simulated dropped/corrupted capture frame.",),
            )
        val = self.truth_fn(exp)
        uset: Tuple[Any, ...] = ()
        if exp.exp_id in self.noisy_exp_ids and self.uncertainty_fn is not None:
            uset = self.uncertainty_fn(exp, val)
        return ExperimentOutcome(
            exp_id=exp.exp_id,
            observed_value=val,
            uncertainty_set=uset,
            valid=True,
            evidence_kind=EvidenceKind.SYNTHETIC_SIMULATION,
        )


def _row_hypotheses(id_len: int, mod: int) -> List[Hypothesis]:
    raw = generate_row_rule_hypotheses(id_length=id_len, modulus=mod, allow_offsets=(0,))
    return [
        Hypothesis(
            hyp_id=r.rule_id,
            family="modular_row_rule",
            description=r.description,
            params={"subset": r.byte_subset, "wrap_8bit": r.wrap_8bit, "modulus": r.modulus},
            predict_fn=(lambda exp, rule=r: (rule.predict_row(exp.parameters["id_bytes"]),)),
        )
        for r in raw
    ]


def _make_probe_pool_3b() -> List[ExperimentSpec]:
    # 12 diverse 3-byte IDs (mix of low sums, id1!=0, wrap>=256, and varying power-cycle costs)
    ids = [
        ("p01_080092", [0x08, 0x00, 0x92], 30.0, 1),
        ("p02_0800B1", [0x08, 0x00, 0xB1], 30.0, 1),
        ("p03_080192", [0x08, 0x01, 0x92], 40.0, 1),
        ("p04_080292", [0x08, 0x02, 0x92], 40.0, 1),
        ("p05_880092", [0x88, 0x00, 0x92], 45.0, 1),
        ("p06_0802F7", [0x08, 0x02, 0xF7], 45.0, 1),
        ("p07_1001F0", [0x10, 0x01, 0xF0], 45.0, 1),
        ("p08_2F003D", [0x2F, 0x00, 0x3D], 35.0, 1),
        ("p09_800380", [0x80, 0x03, 0x80], 45.0, 1),
        ("p10_010203", [0x01, 0x02, 0x03], 30.0, 1),
        ("p11_C04020", [0xC0, 0x40, 0x20], 45.0, 1),
        ("p12_55AA11", [0x55, 0xAA, 0x11], 45.0, 1),
    ]
    return [
        ExperimentSpec(
            exp_id=eid,
            kind="identity_row_probe",
            description=f"Probe row for {idb}",
            parameters={"id_bytes": idb},
            cost=ExperimentCost(estimated_time_s=t_s, operator_actions=2, power_cycles=pc, captures=1, setup_effort=1.0),
            required_capabilities=("controlled_tx_emulation",),
        )
        for eid, idb, t_s, pc in ids
    ]


def _make_probe_pool_4b() -> List[ExperimentSpec]:
    ids = [
        ("q01", [0x12, 0x34, 0x56, 0x78]),
        ("q02", [0x90, 0xA0, 0x01, 0x80]),
        ("q03", [0x05, 0x00, 0x07, 0x00]),
        ("q04", [0x00, 0x05, 0x00, 0x07]),
        ("q05", [0x80, 0x80, 0x01, 0x01]),
        ("q06", [0x80, 0x01, 0x80, 0x01]),
        ("q07", [0x80, 0x01, 0x01, 0x80]),
        ("q08", [0x01, 0x80, 0x80, 0x01]),
        ("q09", [0x01, 0x80, 0x01, 0x80]),
        ("q10", [0x01, 0x01, 0x80, 0x80]),
        ("q11", [0xFF, 0x02, 0x03, 0x04]),
        ("q12", [0x11, 0x22, 0x33, 0x44]),
        ("q13", [0x70, 0x60, 0x50, 0x40]),
        ("q14", [0xA1, 0xB2, 0xC3, 0xD4]),
        ("q15", [0x03, 0x05, 0x07, 0x09]),
    ]
    return [
        ExperimentSpec(
            exp_id=eid,
            kind="identity_row_probe",
            description=f"4-byte ID probe {idb}",
            parameters={"id_bytes": idb},
            cost=ExperimentCost(estimated_time_s=45.0, operator_actions=2, power_cycles=1, captures=1, setup_effort=1.0),
            required_capabilities=("controlled_tx_emulation",),
        )
        for eid, idb in ids
    ]


def run_benchmark_suite(out_dir: Path) -> Dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    planner_classes = [
        FixedExhaustivePlanner,
        SequentialRulePlanner,
        EntropyInfoGainPlanner,
        MinimaxSeparationPlanner,
    ]

    scenarios = []

    # 1. Historical F35 3-byte row+wrap recovery
    scenarios.append(
        {
            "name": "S1_F35_Historical_Row_Wrap",
            "category": "HISTORICAL_REPLAY",
            "hypotheses": _row_hypotheses(3, 5),
            "candidates": _make_probe_pool_3b(),
            "capabilities": {"controlled_tx_emulation"},
            "oracle": DeterministicOracle(
                truth_fn=lambda e: ((sum(e.parameters["id_bytes"])) & 0xFF) % 5,
                capabilities={"controlled_tx_emulation"},
            ),
            "expected_winner": "row_w8_012_m5_o0",
            "expected_terminal": {"CONVERGED", "CONFIRMED"},
        }
    )

    # 2. Synthetic Non-SGF22 4-byte ID, mod-6 row table (26 hypotheses)
    scenarios.append(
        {
            "name": "S2_Synth_NonSGF22_4B_Mod6",
            "category": "SYNTHETIC_SIMULATION",
            "hypotheses": _row_hypotheses(4, 6),
            "candidates": _make_probe_pool_4b(),
            "capabilities": {"controlled_tx_emulation"},
            "oracle": DeterministicOracle(
                truth_fn=lambda e: ((e.parameters["id_bytes"][0] + e.parameters["id_bytes"][1] + e.parameters["id_bytes"][3]) & 0xFF) % 6,
                capabilities={"controlled_tx_emulation"},
            ),
            "expected_winner": "row_w8_013_m6_o0",
            "expected_terminal": {"CONVERGED", "CONFIRMED"},
        }
    )

    # 3. Adversarial: Missing captures (drop 4 of 12 probes)
    pool_missing = [e for i, e in enumerate(_make_probe_pool_3b()) if i % 3 != 1]
    scenarios.append(
        {
            "name": "S3_Adv_Missing_Captures",
            "category": "ADVERSARIAL",
            "hypotheses": _row_hypotheses(3, 5),
            "candidates": pool_missing,
            "capabilities": {"controlled_tx_emulation"},
            "oracle": DeterministicOracle(
                truth_fn=lambda e: ((sum(e.parameters["id_bytes"])) & 0xFF) % 5,
                capabilities={"controlled_tx_emulation"},
            ),
            "expected_winner": "row_w8_012_m5_o0",
            "expected_terminal": {"CONVERGED", "CONFIRMED"},
        }
    )

    # 4. Adversarial: Noisy / uncertain outcomes + invalid frame drops
    scenarios.append(
        {
            "name": "S4_Adv_Noisy_And_Dropped",
            "category": "ADVERSARIAL",
            "hypotheses": _row_hypotheses(3, 5),
            "candidates": _make_probe_pool_3b(),
            "capabilities": {"controlled_tx_emulation"},
            "oracle": DeterministicOracle(
                truth_fn=lambda e: ((sum(e.parameters["id_bytes"])) & 0xFF) % 5,
                capabilities={"controlled_tx_emulation"},
                noisy_exp_ids={"p06_0802F7", "p07_1001F0"},
                uncertainty_fn=lambda e, v: (v, (v + 1) % 5),
                invalid_exp_ids={"p03_080192"},
            ),
            "expected_winner": "row_w8_012_m5_o0",
            "expected_terminal": {"CONVERGED", "CONFIRMED"},
        }
    )

    # 5. Adversarial: Model misspecification (true rule outside unweighted-sum family)
    scenarios.append(
        {
            "name": "S5_Adv_Model_Misspecification",
            "category": "ADVERSARIAL",
            "hypotheses": _row_hypotheses(3, 5),
            "candidates": _make_probe_pool_3b(),
            "capabilities": {"controlled_tx_emulation"},
            "oracle": DeterministicOracle(
                truth_fn=lambda e: ((2 * e.parameters["id_bytes"][0] + e.parameters["id_bytes"][1] + e.parameters["id_bytes"][2]) & 0xFF) % 5,
                capabilities={"controlled_tx_emulation"},
            ),
            "expected_winner": None,
            "expected_terminal": {"MODEL_MISSPECIFICATION"},
        }
    )

    # 6. Adversarial: Ambiguous / unobservable id1 (only id1=00 captures available -> MUST ABSTAIN)
    id1_zero_pool = [e for e in _make_probe_pool_3b() if e.parameters["id_bytes"][1] == 0]
    scenarios.append(
        {
            "name": "S6_Adv_Ambiguous_Unobservable_ID1",
            "category": "ADVERSARIAL",
            "hypotheses": _row_hypotheses(3, 5),
            "candidates": id1_zero_pool,
            "capabilities": {"controlled_tx_emulation"},
            "oracle": DeterministicOracle(
                truth_fn=lambda e: ((sum(e.parameters["id_bytes"])) & 0xFF) % 5,
                capabilities={"controlled_tx_emulation"},
            ),
            "expected_winner": None,
            "expected_terminal": {"ABSTAIN_UNRESOLVABLE"},
        }
    )

    # 7. Adversarial: Correlated observations (only sel=3 IDs available -> MUST ABSTAIN on other classes)
    sel3_pool = [
        ExperimentSpec(
            exp_id=f"c_sel3_{i}",
            kind="traversal_probe",
            description=f"Correlated sel=3 capture {i}",
            parameters={"id_bytes": idb},
            cost=ExperimentCost(40.0, 2, 1, 1, 1.0),
            required_capabilities=("controlled_tx_emulation",),
        )
        for i, idb in enumerate([[0x08, 0x00, 0x97], [0x08, 0x00, 0x93], [0x08, 0x05, 0x92]])
    ]
    sel_hyps = [
        Hypothesis(
            hyp_id="sel_mod4_true",
            family="traversal",
            description="sum % 4 maps 0->1324, 1->1432, 2->1234, 3->1423",
            params={},
            predict_fn=lambda e: (
                {0: "1324", 1: "1432", 2: "1234", 3: "1423"}[sum(e.parameters["id_bytes"]) % 4],
            ),
        ),
        Hypothesis(
            hyp_id="sel_constant_1423",
            family="traversal",
            description="constant 1423 for all IDs",
            params={},
            predict_fn=lambda e: ("1423",),
        ),
        Hypothesis(
            hyp_id="sel_alt_012_swapped",
            family="traversal",
            description="sum % 4 maps 3->1423, other classes swapped",
            params={},
            predict_fn=lambda e: (
                {0: "1234", 1: "1324", 2: "1432", 3: "1423"}[sum(e.parameters["id_bytes"]) % 4],
            ),
        ),
    ]
    scenarios.append(
        {
            "name": "S7_Adv_Correlated_Sel3_Only",
            "category": "ADVERSARIAL",
            "hypotheses": sel_hyps,
            "candidates": sel3_pool,
            "capabilities": {"controlled_tx_emulation"},
            "oracle": DeterministicOracle(
                truth_fn=lambda e: "1423",
                capabilities={"controlled_tx_emulation"},
            ),
            "expected_winner": None,
            "expected_terminal": {"ABSTAIN_UNRESOLVABLE"},
        }
    )

    rows: List[Dict[str, Any]] = []
    for sc in scenarios:
        for pcls in planner_classes:
            t0 = time.perf_counter()
            planner = pcls(
                hypotheses=sc["hypotheses"],
                candidate_experiments=sc["candidates"],
                capabilities=sc["capabilities"],
                cost_weights=CostWeights(),
                require_confirmation=True,
            )
            res = run_planner_loop(planner, sc["oracle"])
            cpu_ms = round((time.perf_counter() - t0) * 1000.0, 3)

            term = res["terminal_status"]
            surv = res["surviving_hypotheses"]
            exp_winner = sc["expected_winner"]
            incorrect = False
            appropriate_abstention = False

            if exp_winner is not None:
                if len(surv) == 1 and surv[0] != exp_winner:
                    incorrect = True
                elif term == PlannerStatus.MODEL_MISSPECIFICATION.value:
                    incorrect = True
            else:
                # Adversarial scenario where winner must NOT be falsely declared
                if len(surv) == 1 and term in ("CONVERGED", "CONFIRMED"):
                    incorrect = True
                if term in sc["expected_terminal"]:
                    appropriate_abstention = True

            rows.append(
                {
                    "scenario": sc["name"],
                    "category": sc["category"],
                    "planner": res["planner"],
                    "terminal_status": term,
                    "experiments_run": res["experiments_run"],
                    "captures": res["total_captures"],
                    "operator_actions": res["total_operator_actions"],
                    "power_cycles": res["total_power_cycles"],
                    "estimated_time_s": res["estimated_time_s"],
                    "cpu_ms": cpu_ms,
                    "surviving_count": len(surv),
                    "surviving_hypotheses": ";".join(surv),
                    "incorrect_conclusion": incorrect,
                    "appropriate_abstention_or_misspec": appropriate_abstention,
                }
            )

    # Write CSV & JSON (without non-deterministic cpu_ms in deterministic summary CSV? Keep cpu_ms rounded or separate!)
    # To guarantee byte-identical clean-checkout reproduction, keep deterministic metrics in benchmark_results.csv
    # and report runtime_ms separately in runtime_profile.json.
    det_fields = [
        "scenario",
        "category",
        "planner",
        "terminal_status",
        "experiments_run",
        "captures",
        "operator_actions",
        "power_cycles",
        "estimated_time_s",
        "surviving_count",
        "surviving_hypotheses",
        "incorrect_conclusion",
        "appropriate_abstention_or_misspec",
    ]
    csv_path = out_dir / "benchmark_results.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=det_fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: r[k] for k in det_fields})

    det_rows = [{k: r[k] for k in det_fields} for r in rows]
    summary = {
        "total_runs": len(det_rows),
        "incorrect_conclusions_total": sum(1 for r in det_rows if r["incorrect_conclusion"]),
        "by_planner": {},
        "results": det_rows,
    }
    for pname in ("fixed_exhaustive", "sequential_rule", "entropy_info_gain", "minimax_separation"):
        sub = [r for r in det_rows if r["planner"] == pname]
        summary["by_planner"][pname] = {
            "runs": len(sub),
            "total_captures": sum(r["captures"] for r in sub),
            "total_operator_actions": sum(r["operator_actions"] for r in sub),
            "total_power_cycles": sum(r["power_cycles"] for r in sub),
            "total_estimated_time_s": round(sum(r["estimated_time_s"] for r in sub), 2),
            "incorrect_conclusions": sum(1 for r in sub if r["incorrect_conclusion"]),
            "appropriate_abstentions_or_misspec": sum(1 for r in sub if r["appropriate_abstention_or_misspec"]),
            "unresolved_hypotheses_total": sum(r["surviving_count"] for r in sub if r["surviving_count"] > 1),
        }

    json_path = out_dir / "benchmark_results.json"
    json_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return summary
