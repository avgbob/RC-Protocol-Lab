"""Module 16: Packet timing, periodicity, slot repetition, turnaround windows,
and deterministic statistical change-point detection (CUSUM + Pettitt)."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from statistics import median
from typing import Dict, List, Optional, Sequence, Tuple

from .models import PacketRecord


@dataclass(frozen=True)
class TimingProfile:
    packet_period_us: float
    period_iqr_us: float
    packets_per_channel_dwell: int
    unique_channels: int
    tour_period_us: Optional[float]
    rx_turnaround_median_us: Optional[float]
    rx_turnaround_max_us: Optional[float]
    sample_count: int


@dataclass(frozen=True)
class ChangePointResult:
    index: int
    cusum_max: float
    pettitt_u: float
    before_mean: float
    after_mean: float
    detected: bool


def _quantile(sorted_vals: Sequence[float], q: float) -> float:
    if not sorted_vals:
        return 0.0
    pos = q * (len(sorted_vals) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(sorted_vals) - 1)
    frac = pos - lo
    return sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac


def analyze_packet_timing(packets: Sequence[PacketRecord]) -> Optional[TimingProfile]:
    """Recover inter-packet period, per-channel dwell multiplicity, tour period, and RX turnaround."""
    tx = sorted((p for p in packets if p.direction == "TX"), key=lambda p: p.timestamp_us)
    if len(tx) < 3:
        return None

    deltas = [float(b.timestamp_us - a.timestamp_us) for a, b in zip(tx, tx[1:]) if b.timestamp_us > a.timestamp_us]
    if not deltas:
        return None
    deltas_sorted = sorted(deltas)
    # Use lower-half / core deltas to stay robust against occasional dropped packets (2x/3x gaps)
    core = [d for d in deltas_sorted if d <= 1.5 * median(deltas_sorted)]
    period_med = median(core) if core else median(deltas_sorted)
    iqr = _quantile(core, 0.75) - _quantile(core, 0.25) if len(core) >= 4 else 0.0

    # Infer packets per channel dwell from consecutive same-channel runs
    run_lengths: List[int] = []
    cur_ch = tx[0].channel
    cur_len = 1
    for p in tx[1:]:
        if p.channel == cur_ch:
            cur_len += 1
        else:
            run_lengths.append(cur_len)
            cur_ch = p.channel
            cur_len = 1
    run_lengths.append(cur_len)
    dwell_mult = Counter(run_lengths).most_common(1)[0][0] if run_lengths else 1

    chans = sorted({p.channel for p in tx})
    tour_us = round(period_med * dwell_mult * len(chans), 2) if len(chans) >= 2 else None

    # RX turnaround: time from preceding TX packet on the same channel
    rx = sorted((p for p in packets if p.direction == "RX"), key=lambda p: p.timestamp_us)
    turnarounds: List[float] = []
    ti = 0
    for r in rx:
        while ti + 1 < len(tx) and tx[ti + 1].timestamp_us <= r.timestamp_us:
            ti += 1
        if tx[ti].timestamp_us <= r.timestamp_us and tx[ti].channel == r.channel:
            dt = float(r.timestamp_us - tx[ti].timestamp_us)
            if 0.0 < dt < period_med:
                turnarounds.append(dt)

    return TimingProfile(
        packet_period_us=round(period_med, 2),
        period_iqr_us=round(iqr, 2),
        packets_per_channel_dwell=dwell_mult,
        unique_channels=len(chans),
        tour_period_us=tour_us,
        rx_turnaround_median_us=round(median(turnarounds), 2) if turnarounds else None,
        rx_turnaround_max_us=round(max(turnarounds), 2) if turnarounds else None,
        sample_count=len(tx),
    )


def detect_change_point(series: Sequence[float], min_effect_ratio: float = 0.75) -> ChangePointResult:
    """Deterministic CUSUM + Pettitt non-parametric change-point detector."""
    n = len(series)
    if n < 6:
        mean_v = sum(series) / n if n else 0.0
        return ChangePointResult(0, 0.0, 0.0, mean_v, mean_v, False)

    mean_all = sum(series) / n
    # Cumulative sum of centered values
    cusum: List[float] = []
    acc = 0.0
    for x in series:
        acc += x - mean_all
        cusum.append(abs(acc))
    best_idx = max(range(1, n - 1), key=lambda i: cusum[i])
    cusum_max = cusum[best_idx]

    # Pettitt U statistic at best_idx
    u_val = 0.0
    for i in range(best_idx + 1):
        for j in range(best_idx + 1, n):
            if series[j] > series[i]:
                u_val += 1.0
            elif series[j] < series[i]:
                u_val -= 1.0
    pettitt_u = abs(u_val)

    before_mean = sum(series[: best_idx + 1]) / (best_idx + 1)
    after_mean = sum(series[best_idx + 1 :]) / (n - best_idx - 1)
    var = sum((x - mean_all) ** 2 for x in series) / n
    std = var ** 0.5
    detected = (std > 0) and (abs(after_mean - before_mean) >= min_effect_ratio * std) and (
        pettitt_u >= 0.35 * (best_idx + 1) * (n - best_idx - 1)
    )

    return ChangePointResult(
        index=best_idx,
        cusum_max=round(cusum_max, 4),
        pettitt_u=round(pettitt_u, 4),
        before_mean=round(before_mean, 4),
        after_mean=round(after_mean, 4),
        detected=detected,
    )
