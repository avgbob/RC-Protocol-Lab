"""Module 21: Receiver timeout and recovery model inference.
Explicitly distinguishes TX-observed telemetry outage from RX-side recovery timing."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import permutations
from typing import Dict, List, Optional, Sequence, Tuple


@dataclass(frozen=True)
class RetainOneTrial:
    """One retain-one suppression trial: anchor channel lost, kept channel remains active."""

    anchor_ch: int
    kept_ch: int
    excess_slots: float
    tx_order: Tuple[int, ...]


@dataclass(frozen=True)
class RecoveryCycleScore:
    cycle: Tuple[int, ...]
    kendall_tau_like: float
    mean_step1_slots: float
    mean_step2_slots: float
    mean_step3_slots: float


@dataclass(frozen=True)
class BlackoutTrial:
    """One full-blackout trial at gap duration gap_ms."""

    gap_ms: float
    mode: str  # "frozen" or "advancing"
    recovery_steps: float
    tx_observed_outage_ms: float


@dataclass(frozen=True)
class ReceiverTimingBounds:
    t_loss_min_ms: float
    t_loss_max_ms: float
    t_dwell_est_ms: float
    frozen_vs_advancing_diff_steps: Optional[float]
    tx_outage_inflation_note: str


def score_recovery_cycles(
    channels: Sequence[int],
    trials: Sequence[RetainOneTrial],
) -> List[RecoveryCycleScore]:
    """Evaluate all 6 directed cyclic orders of 4 channels (fixing smallest channel first)
    against retain-one excess-slot latencies using within-anchor concordance."""
    sorted_ch = sorted(set(channels))
    if len(sorted_ch) != 4 or not trials:
        return []

    first = sorted_ch[0]
    rest = sorted_ch[1:]
    scores: List[RecoveryCycleScore] = []

    for perm in permutations(rest):
        cycle = (first,) + perm
        pos = {ch: i for i, ch in enumerate(cycle)}

        # Compute within-anchor pairwise concordance between predicted step j in {1,2,3} and excess_slots
        concordant = 0
        discordant = 0
        step_buckets: Dict[int, List[float]] = {1: [], 2: [], 3: []}

        by_anchor: Dict[int, List[Tuple[int, float]]] = {}
        for tr in trials:
            if tr.anchor_ch not in pos or tr.kept_ch not in pos or tr.anchor_ch == tr.kept_ch:
                continue
            step = (pos[tr.kept_ch] - pos[tr.anchor_ch]) % 4
            if step in step_buckets:
                step_buckets[step].append(tr.excess_slots)
                by_anchor.setdefault(tr.anchor_ch, []).append((step, tr.excess_slots))

        for anchor_rows in by_anchor.values():
            for i in range(len(anchor_rows)):
                s_i, l_i = anchor_rows[i]
                for j in range(i + 1, len(anchor_rows)):
                    s_j, l_j = anchor_rows[j]
                    if s_i == s_j or l_i == l_j:
                        continue
                    if (s_i < s_j and l_i < l_j) or (s_i > s_j and l_i > l_j):
                        concordant += 1
                    else:
                        discordant += 1

        denom = concordant + discordant
        tau = (concordant - discordant) / denom if denom > 0 else 0.0
        means = {
            k: (sum(v) / len(v) if v else 0.0)
            for k, v in step_buckets.items()
        }
        scores.append(
            RecoveryCycleScore(
                cycle=cycle,
                kendall_tau_like=round(tau, 6),
                mean_step1_slots=round(means[1], 4),
                mean_step2_slots=round(means[2], 4),
                mean_step3_slots=round(means[3], 4),
            )
        )

    scores.sort(key=lambda s: -s.kendall_tau_like)
    return scores


def infer_receiver_timing_bounds(blackouts: Sequence[BlackoutTrial]) -> Optional[ReceiverTimingBounds]:
    """Infer deterministic T_loss and T_dwell bounds from blackout step counts while explicitly
    noting TX-observed outage inflation vs RX-side recovery."""
    if not blackouts:
        return None

    zero_step_gaps = [b.gap_ms for b in blackouts if b.recovery_steps <= 0.25]
    pos_step_gaps = [b.gap_ms for b in blackouts if b.recovery_steps >= 0.75]

    t_loss_min = max(zero_step_gaps) if zero_step_gaps else 0.0
    t_loss_max = min(pos_step_gaps) if pos_step_gaps else max(b.gap_ms for b in blackouts)

    # Estimate T_dwell from slope of gap_ms vs recovery_steps for multi-step gaps
    multi = [(b.gap_ms, b.recovery_steps) for b in blackouts if b.recovery_steps >= 1.0]
    if len(multi) >= 2:
        t_loss_mid = 0.5 * (t_loss_min + t_loss_max)
        slopes = [(g - t_loss_mid) / s for g, s in multi if g > t_loss_mid]
        t_dwell = sum(slopes) / len(slopes) if slopes else 40.0
    else:
        t_dwell = 40.0

    # Compare frozen vs advancing strictly on matched gap durations to avoid confounding by gap length
    by_gap = {}
    for b in blackouts:
        by_gap.setdefault(b.gap_ms, {"frozen": [], "advancing": []})
        if b.mode in by_gap[b.gap_ms]:
            by_gap[b.gap_ms][b.mode].append(b.recovery_steps)
    matched_diffs = [
        (sum(d["frozen"]) / len(d["frozen"])) - (sum(d["advancing"]) / len(d["advancing"]))
        for d in by_gap.values()
        if d["frozen"] and d["advancing"]
    ]
    diff = round(sum(matched_diffs) / len(matched_diffs), 4) if matched_diffs else None

    return ReceiverTimingBounds(
        t_loss_min_ms=round(t_loss_min, 2),
        t_loss_max_ms=round(t_loss_max, 2),
        t_dwell_est_ms=round(t_dwell, 2),
        frozen_vs_advancing_diff_steps=diff,
        tx_outage_inflation_note=(
            "TX-observed telemetry outage includes unacknowledged control-packet wait "
            "and is NOT identical to RX-side control recovery latency."
        ),
    )
