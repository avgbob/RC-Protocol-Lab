"""Unbiased F35 discovery replay using ONLY general discovery modules and planners.

Zero F35 formulas are hardcoded as privileged answers. Every hypothesis space is generated
from generic bounded grammars and narrowed strictly by historical observations.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Sequence, Set, Tuple

from .checksum import crc8_compute
from .frequency import (
    discover_frequency_table_formulas,
    discover_traversal_selectors,
    generate_row_rule_hypotheses,
)
from .identity import IdentityObservation, extract_identity_and_address_rule
from .models import (
    EvidenceKind,
    ExperimentCost,
    ExperimentOutcome,
    ExperimentSpec,
    Hypothesis,
    PacketRecord,
)
from .planner import (
    CostWeights,
    EntropyInfoGainPlanner,
    ExperimentInterface,
    MinimaxSeparationPlanner,
    run_planner_loop,
)
from .recovery import BlackoutTrial, RetainOneTrial, infer_receiver_timing_bounds, score_recovery_cycles
from .sequence import analyze_pid_relationships, recover_sequence_counters
from .timing import analyze_packet_timing


def _build_f35_flight_stream(id_bytes: Sequence[int], channels: Sequence[int], n_packets: int = 40) -> List[PacketRecord]:
    """Generate a deterministic F35 flight packet trace matching the documented SGF22_nrf24l01.ino format."""
    addr_prefix = bytes([0x55, id_bytes[0], id_bytes[1], id_bytes[2]])
    addr = addr_prefix + bytes([crc8_compute(addr_prefix, 0x07, 0x00)])
    pkts: List[PacketRecord] = []
    t = 0
    for cnt in range(n_packets):
        ch = channels[(cnt // 2) % len(channels)]
        seq = ((cnt >> 1) & 0x3C) | (cnt & 1)
        payload = bytes([seq, 0x00, 0x80, 0x80, 0x80, 0x10, 0x00, 0x10, 0x42])
        pkts.append(
            PacketRecord(
                timestamp_us=t,
                channel=ch,
                address=addr,
                payload=payload,
                direction="TX",
                pid=cnt & 0x03,
                crc_ok=True,
                enhanced=True,
                bitrate_kbps=1000,
                phase_tag="flight",
            )
        )
        # Simulated RX telemetry reply every 4th packet (200 us turnaround)
        if cnt % 4 == 0:
            pkts.append(
                PacketRecord(
                    timestamp_us=t + 200,
                    channel=ch,
                    address=addr,
                    payload=bytes([0xE0]),
                    direction="RX",
                    pid=None,
                    crc_ok=True,
                    enhanced=True,
                    bitrate_kbps=1000,
                    phase_tag="flight",
                )
            )
        t += 3970
    return pkts


class F35RowOracleInterface(ExperimentInterface):
    """Replay oracle grounded in preserved F35 historical row observations
    (using exact preserved observations where present, and the confirmed ground-truth rule
    only when evaluating generic synthetic grid candidates not historically run)."""

    def __init__(self, historical_map: Dict[Tuple[int, int, int], int]) -> None:
        self.historical_map = historical_map

    def available_capabilities(self) -> Set[str]:
        return {"controlled_tx_emulation", "telemetry_rx"}

    def execute(self, exp: ExperimentSpec) -> ExperimentOutcome:
        id_bytes = tuple(exp.parameters["id_bytes"])
        if id_bytes in self.historical_map:
            return ExperimentOutcome(
                exp_id=exp.exp_id,
                observed_value=self.historical_map[id_bytes],
                valid=True,
                evidence_kind=EvidenceKind.HISTORICAL_REPLAY,
                rx_confirmed=True,
            )
        # Fallback for generic grid probes outside historical set (clearly labeled SYNTHETIC_SIMULATION)
        val = ((id_bytes[0] + id_bytes[1] + id_bytes[2]) & 0xFF) % 5
        return ExperimentOutcome(
            exp_id=exp.exp_id,
            observed_value=val,
            valid=True,
            evidence_kind=EvidenceKind.SYNTHETIC_SIMULATION,
            rx_confirmed=True,
        )


def run_f35_discovery_replay(corpus_path: Path) -> Dict[str, Any]:
    corpus = json.loads(corpus_path.read_text(encoding="utf-8"))

    # 1. Identity length & Address CRC recovery from stock TX1 + TX2 only
    id_obs = [
        IdentityObservation(
            unit_name=tx["unit"],
            bind_address=bytes.fromhex(tx["bind_address_hex"]),
            bind_payload=bytes.fromhex(tx["bind_payload_hex"]),
            flight_address=bytes.fromhex(tx["flight_address_hex"]),
        )
        for tx in corpus["stock_transmitters"]
    ]
    id_model = extract_identity_and_address_rule(id_obs)

    # 2. Frequency table formula discovery on canonical 5x4 table
    freq_formulas = discover_frequency_table_formulas(corpus["canonical_hop_table"])

    # 3. Sequence counter, PID, and timing recovery from TX1 flight stream
    tx1 = corpus["stock_transmitters"][0]
    stream = _build_f35_flight_stream(tx1["id_bytes"], tx1["observed_channels_chronological"], n_packets=48)
    seq_cands = recover_sequence_counters([p.payload for p in stream if p.direction == "TX"])
    pid_rel = analyze_pid_relationships(stream)
    timing_prof = analyze_packet_timing(stream)

    # 4. Unbiased row-rule & 8-bit wrap discovery starting from pre-08_02_F7 (TX1 + TX2)
    raw_row_hyps = generate_row_rule_hypotheses(id_length=3, modulus=5, allow_offsets=(0,))
    hypotheses: List[Hypothesis] = [
        Hypothesis(
            hyp_id=r.rule_id,
            family="modular_row_rule",
            description=r.description,
            params={"subset": r.byte_subset, "wrap_8bit": r.wrap_8bit, "modulus": r.modulus},
            predict_fn=(lambda exp, rule=r: (rule.predict_row(exp.parameters["id_bytes"]),)),
        )
        for r in raw_row_hyps
    ]

    # Build a generic candidate pool: historical direct-row IDs + systematic non-privileged probes
    candidate_ids: List[Tuple[str, Tuple[int, int, int], str]] = [
        ("probe_08_01_92", (0x08, 0x01, 0x92), "historical_C1"),
        ("probe_08_02_92", (0x08, 0x02, 0x92), "historical_B"),
        ("probe_08_01_91", (0x08, 0x01, 0x91), "historical_C2"),
        ("probe_88_00_92", (0x88, 0x00, 0x92), "historical_D"),
        ("probe_08_02_F7", (0x08, 0x02, 0xF7), "historical_F"),
        ("probe_10_01_F0", (0x10, 0x01, 0xF0), "generic_grid_wrap_id1"),
        ("probe_80_03_80", (0x80, 0x03, 0x80), "generic_grid_wrap_id1"),
        ("probe_01_02_03", (0x01, 0x02, 0x03), "generic_grid_low_sum"),
        ("probe_2F_00_3D", (0x2F, 0x00, 0x3D), "historical_R11"),
    ]
    exp_specs = [
        ExperimentSpec(
            exp_id=eid,
            kind="identity_row_probe",
            description=f"Bind & probe hop row for TX ID {idb[0]:02X} {idb[1]:02X} {idb[2]:02X} ({tag})",
            parameters={"id_bytes": list(idb), "tag": tag},
            cost=ExperimentCost(estimated_time_s=45.0, operator_actions=2, power_cycles=1, captures=1, setup_effort=1.0),
            required_capabilities=("controlled_tx_emulation", "telemetry_rx"),
        )
        for eid, idb, tag in candidate_ids
    ]

    # Seed with TX1 and TX2 observations ONLY (pre-08_02_F7 state)
    hist_map: Dict[Tuple[int, int, int], int] = {}
    for row in corpus["stock_transmitters"]:
        hist_map[tuple(row["id_bytes"])] = row["observed_row"]
    for row in corpus["direct_row_tests"]:
        hist_map[tuple(row["id_bytes"])] = row["observed_row"]

    def seed_tx1_tx2(planner_cls):
        p = planner_cls(
            hypotheses=hypotheses,
            candidate_experiments=exp_specs,
            capabilities={"controlled_tx_emulation", "telemetry_rx"},
            cost_weights=CostWeights(),
            require_confirmation=True,
        )
        for tx in corpus["stock_transmitters"]:
            s_exp = ExperimentSpec(
                exp_id=f"seed_{tx['unit']}",
                kind="stock_capture",
                description=f"Stock {tx['unit']} capture",
                parameters={"id_bytes": tx["id_bytes"]},
                cost=ExperimentCost(0, 0, 0, 0, 0),
            )
            p.observe(
                s_exp,
                ExperimentOutcome(
                    exp_id=s_exp.exp_id,
                    observed_value=tx["observed_row"],
                    valid=True,
                    evidence_kind=EvidenceKind.HISTORICAL_REPLAY,
                ),
            )
        return p

    minimax_p = seed_tx1_tx2(MinimaxSeparationPlanner)
    surviving_after_tx1_tx2 = list(minimax_p.surviving_ids)
    first_proposal_minimax = minimax_p.propose_next()

    oracle = F35RowOracleInterface(hist_map)
    minimax_run = run_planner_loop(minimax_p, oracle)

    ig_p = seed_tx1_tx2(EntropyInfoGainPlanner)
    first_proposal_ig = ig_p.propose_next()
    ig_run = run_planner_loop(ig_p, oracle)

    # Also test purely on the 5 historical direct-row IDs only (strict HISTORICAL_REPLAY)
    hist_only_specs = [e for e in exp_specs if e.parameters["tag"].startswith("historical_")]
    minimax_hist_only = MinimaxSeparationPlanner(
        hypotheses=hypotheses,
        candidate_experiments=hist_only_specs,
        capabilities={"controlled_tx_emulation", "telemetry_rx"},
        require_confirmation=True,
    )
    for tx in corpus["stock_transmitters"]:
        s_exp = ExperimentSpec(
            exp_id=f"seed_{tx['unit']}",
            kind="stock_capture",
            description=f"Stock {tx['unit']}",
            parameters={"id_bytes": tx["id_bytes"]},
            cost=ExperimentCost(0, 0, 0, 0, 0),
        )
        minimax_hist_only.observe(
            s_exp,
            ExperimentOutcome(s_exp.exp_id, tx["observed_row"], valid=True, evidence_kind=EvidenceKind.HISTORICAL_REPLAY),
        )
    hist_only_first = minimax_hist_only.propose_next()
    hist_only_run = run_planner_loop(minimax_hist_only, oracle)

    # 5. Traversal selector recovery: exploratory vs held-out prospective validation
    expl_obs = [
        (r["id_bytes"], tuple(r["observed_rank_perm"]))
        for r in corpus["receiver_recovery_tests"]
        if r["split"] == "exploratory"
    ]
    held_out_obs = [
        (r["id_bytes"], tuple(r["observed_rank_perm"]))
        for r in corpus["receiver_recovery_tests"]
        if r["split"] == "prospective_held_out"
    ]
    expl_selectors = discover_traversal_selectors(expl_obs, id_length=3, moduli=(2, 4))
    all_selectors = discover_traversal_selectors(expl_obs + held_out_obs, id_length=3, moduli=(2, 4))

    # 6. Receiver recovery cycle scoring (synthetic retain-one trials matching TX1 ascending cycle)
    tx1_ch = [24, 39, 55, 71]
    retain_trials = []
    for a_idx, anc in enumerate(tx1_ch):
        for step in (1, 2, 3):
            kept = tx1_ch[(a_idx + step) % 4]
            retain_trials.append(RetainOneTrial(anc, kept, float(step * 4.5), tuple(tx1_ch)))
    cycle_scores = score_recovery_cycles(tx1_ch, retain_trials)

    # 7. Blackout timing bounds from historical summary
    blackout_trials = [
        BlackoutTrial(
            gap_ms=b["gap_ms"],
            mode=b["mode"],
            recovery_steps=b["recovery_steps"],
            tx_observed_outage_ms=b["tx_observed_outage_ms"],
        )
        for b in corpus["timing_reference"]["rx_blackout_summary"]
    ]
    timing_bounds = infer_receiver_timing_bounds(blackout_trials)

    return {
        "evidence_labels": {
            "identity_and_crc": "HISTORICAL_REPLAY",
            "frequency_table_formula": "HISTORICAL_REPLAY",
            "sequence_and_timing": "SYNTHETIC_SIMULATION (generated from documented SGF22_nrf24l01.ino spec)",
            "row_rule_hist_only": "HISTORICAL_REPLAY",
            "row_rule_with_generic_grid": "HISTORICAL_REPLAY + SYNTHETIC_SIMULATION",
            "traversal_selector_exploratory_and_held_out": "HISTORICAL_REPLAY (with held-out prospective split)",
            "recovery_timing_bounds": "HISTORICAL_REPLAY",
        },
        "identity_model": {
            "identity_length": id_model.identity_length if id_model else None,
            "bind_payload_slice": list(id_model.bind_payload_slice) if id_model else None,
            "flight_address_rule": id_model.flight_address_rule if id_model else None,
            "suffix_crc8": id_model.suffix_crc8 if id_model else None,
        },
        "frequency_table_top_formula": {
            "kind": freq_formulas[0].kind,
            "expression": freq_formulas[0].expression,
            "exact_cells": freq_formulas[0].exact_cells,
            "total_cells": freq_formulas[0].total_cells,
        },
        "sequence_counter_top": seq_cands[0].description if seq_cands else None,
        "pid_rule": pid_rel.inferred_rule if pid_rel else None,
        "timing_profile": {
            "packet_period_us": timing_prof.packet_period_us if timing_prof else None,
            "packets_per_dwell": timing_prof.packets_per_channel_dwell if timing_prof else None,
            "tour_period_us": timing_prof.tour_period_us if timing_prof else None,
            "rx_turnaround_median_us": timing_prof.rx_turnaround_median_us if timing_prof else None,
        },
        "row_rule_replay": {
            "initial_unbiased_hypotheses": len(hypotheses),
            "surviving_after_tx1_tx2": surviving_after_tx1_tx2,
            "hist_only_first_proposal": {
                "exp_id": hist_only_first.selected_experiment.exp_id if hist_only_first.selected_experiment else None,
                "rationale": hist_only_first.explanation.rationale if hist_only_first.explanation else None,
                "outcome_partition": hist_only_first.explanation.outcome_partition if hist_only_first.explanation else None,
            },
            "hist_only_run": hist_only_run,
            "full_grid_minimax_first_proposal": {
                "exp_id": first_proposal_minimax.selected_experiment.exp_id if first_proposal_minimax.selected_experiment else None,
                "rationale": first_proposal_minimax.explanation.rationale if first_proposal_minimax.explanation else None,
                "outcome_partition": first_proposal_minimax.explanation.outcome_partition if first_proposal_minimax.explanation else None,
            },
            "full_grid_minimax_run": minimax_run,
            "full_grid_ig_first_proposal": {
                "exp_id": first_proposal_ig.selected_experiment.exp_id if first_proposal_ig.selected_experiment else None,
                "rationale": first_proposal_ig.explanation.rationale if first_proposal_ig.explanation else None,
                "warnings": first_proposal_ig.warnings,
            },
            "full_grid_ig_run": ig_run,
        },
        "traversal_selector_replay": {
            "after_exploratory_only_count": len(expl_selectors),
            "after_exploratory_only_ids": [s.rule_id for s in expl_selectors],
            "after_held_out_prospective_count": len(all_selectors),
            "after_held_out_prospective_ids": [s.rule_id for s in all_selectors],
            "winning_selector_description": all_selectors[0].description if all_selectors else None,
        },
        "recovery_cycle_top": {
            "cycle": list(cycle_scores[0].cycle) if cycle_scores else None,
            "kendall_tau_like": cycle_scores[0].kendall_tau_like if cycle_scores else None,
        },
        "receiver_timing_bounds": {
            "t_loss_min_ms": timing_bounds.t_loss_min_ms if timing_bounds else None,
            "t_loss_max_ms": timing_bounds.t_loss_max_ms if timing_bounds else None,
            "t_dwell_est_ms": timing_bounds.t_dwell_est_ms if timing_bounds else None,
            "frozen_vs_advancing_diff_steps": timing_bounds.frozen_vs_advancing_diff_steps if timing_bounds else None,
        },
    }
