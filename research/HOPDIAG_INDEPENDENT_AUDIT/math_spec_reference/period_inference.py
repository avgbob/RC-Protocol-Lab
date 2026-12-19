"""Area 1 reference: packet-period inference under channel hopping, missed observations,
duplicates and clock uncertainty.

Stdlib-only, deterministic. All times are integer or float microseconds.

Pipeline (spec section 1):
    raw records (log order) -> dedupe_raw()   [exact repeats of (segment, channel, payload, raw t)]
                            -> unwrap_runs()  [32-bit wrap guard, run splitting]
                            -> dedupe()       [remaining exact and dt == 0 burst duplicates]
                            -> channel_intervals()
                            -> estimate_lattice_period()   [approximate GCD, significance-gated]
                            -> resolve_harmonic_factor()   [T_revisit = L * T_packet]
                            -> period_compatibility()      [EXACT / HARMONIC / AMBIGUOUS / INCOMPATIBLE + null coverage p0]
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

WRAP_US = 1 << 32
DEFAULT_WRAP_WINDOW_US = 60_000_000          # W: a wrap is accepted only inside [2^32 - W, 2^32) -> [0, W)
DEFAULT_GAP_US = 1_000_000                    # forward jumps larger than this start a new run (another recording)
MIN_DISTINCT_FRAMES = 8                       # same value as flow.MIN_FRAMES, but counted AFTER de-duplication


# ----------------------------------------------------------------------------- records and hygiene
@dataclass(frozen=True)
class RxRecord:
    """One received frame as the importer/engine sees it. t_raw_us is the device counter (may wrap at 2^32)."""
    t_raw_us: int
    channel: int
    payload_hash: str
    segment: str = "0"


@dataclass(frozen=True)
class TimedRecord:
    run_id: int
    t_us: int                 # monotonic within run_id (64-bit, unwrapped)
    channel: int
    payload_hash: str
    segment: str


@dataclass
class UnwrapReport:
    records: List[TimedRecord]
    wraps_accepted: int = 0
    backward_jumps: List[dict] = field(default_factory=list)   # out-of-order / reset events, never intervals
    forward_gaps: int = 0


def dedupe_raw(records: Sequence[RxRecord]) -> Tuple[List[RxRecord], int]:
    """Exact repeats of (segment, channel, payload_hash, raw device timestamp) BEFORE unwrapping: a tool that prints a
    block twice produces a backward jump; without this step the copy would become a second run and count again."""
    seen, out, dup = set(), [], 0
    for r in records:
        k = (r.segment, r.channel, r.payload_hash, int(r.t_raw_us))
        if k in seen:
            dup += 1
            continue
        seen.add(k)
        out.append(r)
    return out, dup


def unwrap_runs(records: Sequence[RxRecord], wrap_window_us: int = DEFAULT_WRAP_WINDOW_US,
                gap_us: int = DEFAULT_GAP_US) -> UnwrapReport:
    """32-bit counter -> monotonic runs. A backward step is a wrap ONLY if t_prev > 2^32 - W and t_curr < W.
    Any other backward step (log reorder, device reset, concatenated files) closes the current run: no interval is
    ever formed across it. Forward jumps > gap_us also close the run. Processed per segment, in log order."""
    out = UnwrapReport(records=[])
    run_id = -1
    by_seg: Dict[str, List[RxRecord]] = {}
    order: List[str] = []
    for r in records:
        if r.segment not in by_seg:
            by_seg[r.segment] = []
            order.append(r.segment)
        by_seg[r.segment].append(r)
    for seg in order:
        prev_raw: Optional[int] = None
        base = 0
        run_id += 1
        for r in by_seg[seg]:
            t = int(r.t_raw_us)
            if not 0 <= t < WRAP_US:
                raise ValueError("timestamp outside the 32-bit counter range: %r" % t)
            if prev_raw is not None:
                if t < prev_raw:
                    if prev_raw > WRAP_US - wrap_window_us and t < wrap_window_us:
                        base += WRAP_US
                        out.wraps_accepted += 1
                    else:
                        out.backward_jumps.append({"segment": seg, "from_raw_us": prev_raw, "to_raw_us": t,
                                                   "treated_as": "out_of_order_or_reset: new run, no interval"})
                        run_id += 1
                        base = 0
                elif t - prev_raw > gap_us:
                    out.forward_gaps += 1
                    run_id += 1
                    base = 0
            out.records.append(TimedRecord(run_id, base + t, r.channel, r.payload_hash, seg))
            prev_raw = t
    return out


@dataclass
class DedupReport:
    records: List[TimedRecord]
    exact_duplicates: int
    zero_dt_duplicates: int

    @property
    def n_distinct(self) -> int:
        return len(self.records)


def dedupe(records: Sequence[TimedRecord]) -> DedupReport:
    """Remove (run, channel, payload_hash, t_us) exact repeats (a tool printing a frame twice) and dt == 0 bursts on
    one channel (one radio cannot receive two frames at the same microsecond). Frame-count gates use n_distinct."""
    seen = set()
    exact = zero = 0
    kept: List[TimedRecord] = []
    last_t: Dict[Tuple[int, str, int], int] = {}
    for r in sorted(records, key=lambda x: (x.run_id, x.segment, x.channel, x.t_us, x.payload_hash)):
        k = (r.run_id, r.segment, r.channel, r.payload_hash, r.t_us)
        if k in seen:
            exact += 1
            continue
        seen.add(k)
        ck = (r.run_id, r.segment, r.channel)
        if ck in last_t and last_t[ck] == r.t_us:
            zero += 1
            continue
        last_t[ck] = r.t_us
        kept.append(r)
    return DedupReport(kept, exact, zero)


def channel_intervals(records: Sequence[TimedRecord]) -> Dict[Tuple[int, str, int], List[int]]:
    """Inter-arrival intervals per (run, segment, channel). Never across runs, segments or channels."""
    by: Dict[Tuple[int, str, int], List[int]] = {}
    for r in records:
        by.setdefault((r.run_id, r.segment, r.channel), []).append(r.t_us)
    out: Dict[Tuple[int, str, int], List[int]] = {}
    for k, ts in sorted(by.items()):
        ts = sorted(ts)
        iv = [b - a for a, b in zip(ts, ts[1:]) if b - a > 0]
        if iv:
            out[k] = iv
    return out


# ----------------------------------------------------------------------------- statistics helpers
def _log10_binom_sf(k: int, n: int, p: float) -> float:
    """log10 P(X >= k), X ~ Bin(n, p). Exact summation in log space."""
    if k <= 0:
        return 0.0
    if p <= 0.0:
        return -math.inf
    if p >= 1.0:
        return 0.0
    lp, lq = math.log(p), math.log1p(-p)
    terms = [math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * lp + (n - i) * lq
             for i in range(k, n + 1)]
    m = max(terms)
    return (m + math.log(sum(math.exp(t - m) for t in terms))) / math.log(10)


# ----------------------------------------------------------------------------- lattice estimator
@dataclass
class PeriodEstimate:
    status: str                                  # "ESTIMATED" | "UNRESOLVED"
    reason: str = ""
    period_us: Optional[float] = None            # T_obs: observed single-channel lattice (revisit) period
    period_min_us: Optional[float] = None
    period_max_us: Optional[float] = None
    se_us: Optional[float] = None
    n_intervals: int = 0
    n_inliers: int = 0
    n_cycles: int = 0                            # sum of multipliers over inliers: lattice cycles spanned
    missed_slots: int = 0                        # sum(m_i - 1)
    multipliers: Dict[int, int] = field(default_factory=dict)
    rms_residual_us: Optional[float] = None
    significance_bans: Optional[float] = None    # -log10 binomial tail of the inlier count under chance
    bonferroni_bans: Optional[float] = None      # log10(N_candidates / alpha) the significance had to exceed
    subharmonic_risk: Optional[float] = None     # P(no odd multiple | true lattice = T/2), see spec 1.4
    candidates_evaluated: int = 0

    def interval(self) -> Tuple[float, float]:
        assert self.period_min_us is not None and self.period_max_us is not None
        return (self.period_min_us, self.period_max_us)


def _tolerance(d: float, jitter_us: float, quant_us: float, clock_ppm: float) -> float:
    # residual of one interval = difference of two timestamps: jitter enters twice; drift scales with the interval
    return 3.0 * math.sqrt(2.0 * jitter_us ** 2 + quant_us ** 2) + clock_ppm * 1e-6 * d


def _fit(intervals: Sequence[float], T: float, tols: Sequence[float], max_mult: int):
    inl = []
    for d, tol in zip(intervals, tols):
        m = max(1, int(round(d / T)))
        if m <= max_mult and abs(d - m * T) <= tol:
            inl.append((d, m))
    return inl


def estimate_lattice_period(intervals: Sequence[float], *, t_min_us: float = 300.0, t_max_us: float = 120_000.0,
                            jitter_us: float = 10.0, quant_us: float = 1.0, clock_ppm: float = 100.0,
                            max_mult: int = 16, alpha: float = 0.01, frac_slack: float = 0.05,
                            min_intervals: int = 4, seed_intervals: int = 32, z: float = 3.0) -> PeriodEstimate:
    """Approximate GCD of noisy intervals d_i = m_i * T + e_i, m_i in {1..max_mult}.

    1. Candidates T = d/k for the seed_intervals smallest distinct intervals d and k = 1..max_mult, inside [t_min, t_max].
    2. For each T: inliers |d_i - round(d_i/T) T| <= tol_i; chance rate p_c(T) = min(1, 2 * mean(tol) / T) (a random
       interval lands within tol of the lattice with that probability); significance S(T) = -log10 P(Bin(n, p_c) >= n_in).
    3. A candidate is significant if S(T) >= log10(N_candidates / alpha) (Bonferroni over every candidate tried).
    4. Among significant candidates whose inlier fraction is within frac_slack of the best, choose the LARGEST T
       (every divisor T/j explains the same intervals; the largest is the approximate GCD).
    5. Refine by least squares through the origin: T = sum(m d) / sum(m^2); SE = s / sqrt(sum m^2).
       Interval = T +- (z SE + clock_ppm * T + quant / sum(m))."""
    iv = sorted(float(d) for d in intervals if d > 0)
    n = len(iv)
    est = PeriodEstimate(status="UNRESOLVED", n_intervals=n)
    if n < min_intervals:
        est.reason = "fewer than %d positive intervals after de-duplication" % min_intervals
        return est
    tols = [_tolerance(d, jitter_us, quant_us, clock_ppm) for d in iv]
    seeds = sorted(set(round(d, 3) for d in iv))[:seed_intervals]
    cands = sorted({round(d / k, 3) for d in seeds for k in range(1, max_mult + 1) if t_min_us <= d / k <= t_max_us})
    est.candidates_evaluated = len(cands)
    if not cands:
        est.reason = "no candidate period inside [%g, %g] us" % (t_min_us, t_max_us)
        return est
    need = math.log10(len(cands) / alpha)
    mean_tol = sum(tols) / n
    scored = []
    for T in cands:
        inl = _fit(iv, T, tols, max_mult)
        p_c = min(1.0, 2.0 * mean_tol / T)
        s = -_log10_binom_sf(len(inl), n, p_c)
        if s >= need:
            scored.append((T, len(inl) / n, s))
    est.bonferroni_bans = round(need, 3)
    if not scored:
        est.reason = ("no candidate lattice explains the intervals better than chance after a Bonferroni correction over "
                      "%d candidates (needed %.2f bans)" % (len(cands), need))
        return est
    best = max(f for _, f, _ in scored)
    T0 = max(T for T, f, _ in scored if f >= best - frac_slack)
    T = T0
    inl: List[Tuple[float, int]] = []
    for _ in range(3):
        inl = _fit(iv, T, tols, max_mult)
        smm = sum(m * m for _, m in inl)
        T = sum(m * d for d, m in inl) / smm
    smm = sum(m * m for _, m in inl)
    res = [d - m * T for d, m in inl]
    k = len(inl)
    s2 = sum(r * r for r in res) / (k - 1) if k > 1 else (jitter_us ** 2) * 2
    se = math.sqrt(max(s2, 1e-12) / smm)
    ncyc = sum(m for _, m in inl)
    half = z * se + clock_ppm * 1e-6 * T + quant_us / max(1, ncyc)
    mults: Dict[int, int] = {}
    for _, m in inl:
        mults[m] = mults.get(m, 0) + 1
    # spec 1.4: under "true lattice is T/2" with per-slot reception probability p' = k / (2 ncyc), an interval is an odd
    # multiple of T/2 with probability 1/(2 - p'); seeing none of k intervals odd has probability ((1-p')/(2-p'))^k
    pp = min(1.0, k / (2.0 * ncyc))
    risk = ((1 - pp) / (2 - pp)) ** k
    p_c = min(1.0, 2.0 * mean_tol / T0)
    est.status = "ESTIMATED"
    est.reason = "approximate-GCD lattice"
    est.period_us = round(T, 3)
    est.period_min_us = round(T - half, 3)
    est.period_max_us = round(T + half, 3)
    est.se_us = round(se, 4)
    est.n_inliers = k
    est.n_cycles = ncyc
    est.missed_slots = ncyc - k
    est.multipliers = dict(sorted(mults.items()))
    est.rms_residual_us = round(math.sqrt(sum(r * r for r in res) / k), 3)
    est.significance_bans = round(-_log10_binom_sf(k, n, p_c), 3)
    est.subharmonic_risk = float("%.3g" % risk)
    return est


# ----------------------------------------------------------------------------- revisit factor L
@dataclass
class HarmonicResolution:
    status: str                       # "RESOLVED" | "AMBIGUOUS"
    factors: List[int]                # the set of L consistent with everything measured
    basis: str
    packet_period_intervals: Dict[int, Tuple[float, float]]

    @property
    def resolved(self) -> bool:
        return self.status == "RESOLVED"


def resolve_harmonic_factor(t_obs: Tuple[float, float], *, known_L: Optional[int] = None,
                            burst_repetition: Optional[Tuple[float, float]] = None,
                            hop_channels_found: int = 0, t_pkt_min_us: float = 300.0,
                            L_max: int = 64) -> HarmonicResolution:
    """T_obs (single-channel revisit lattice) = L * T_pkt. Returns the honest set of L.

    - known_L: the hop-table length is known (e.g., a source-derived table and a full-band membership scan).
    - burst_repetition: T_pkt measured directly (energy trace of the transmitter alone across the band, or a
      simultaneous/fast-sweep multi-channel capture on one clock). L must be the unique integer with
      L * T_pkt-interval intersecting T_obs-interval.
    - otherwise L ranges over max(1, hop_channels_found)..floor(T_obs_max / t_pkt_min) (capped at L_max);
      hop_channels_found >= 2 distinct channels in one tour imply L >= that count."""
    lo, hi = t_obs
    if known_L is not None:
        Ls = [known_L] if known_L * t_pkt_min_us <= hi else []
        basis = "hop length known"
    elif burst_repetition is not None:
        blo, bhi = burst_repetition
        Ls = [L for L in range(1, L_max + 1) if L * blo <= hi and L * bhi >= lo]
        basis = "packet period measured directly (burst repetition / multi-channel on one clock)"
    else:
        lmin = max(1, hop_channels_found)
        lmax = min(L_max, int(math.floor(hi / t_pkt_min_us)))
        Ls = list(range(lmin, lmax + 1))
        basis = "single-channel dwell only: L unresolved (lower bound %d from channels found)" % lmin
    status = "RESOLVED" if len(Ls) == 1 else "AMBIGUOUS"
    return HarmonicResolution(status, Ls, basis, {L: (round(lo / L, 3), round(hi / L, 3)) for L in Ls})


# ----------------------------------------------------------------------------- compatibility with a protocol's periods
@dataclass
class PeriodCompat:
    status: str           # "EXACT" | "HARMONIC_RESOLVED" | "AMBIGUOUS_COMPATIBLE" | "INCOMPATIBLE" | "NOT_COMPARABLE"
    matched: List[Tuple[int, float]]      # (L, cited period)
    p0: float                             # null coverage: P(a log-uniform T_obs falls in the compatible set | H_0)
    evidence_bans: float                  # -log10 p0 if compatible else 0
    is_contradiction: bool


def _union_len(ivs: List[Tuple[float, float]]) -> float:
    tot, cur = 0.0, None
    for a, b in sorted(ivs):
        if cur is None or a > cur[1]:
            if cur is not None:
                tot += cur[1] - cur[0]
            cur = [a, b]
        else:
            cur[1] = max(cur[1], b)
    if cur is not None:
        tot += cur[1] - cur[0]
    return tot


def period_compatibility(t_obs: Tuple[float, float], harmonic: HarmonicResolution, cited_periods_us: Sequence[float],
                         *, db_rel_tol: float = 0.005, db_abs_tol_us: float = 20.0,
                         null_range_us: Tuple[float, float] = (300.0, 120_000.0), p_floor: float = 1e-3) -> PeriodCompat:
    """Compare a measured revisit interval with a protocol's cited packet periods under the honest L-set.

    Window for cited period p and factor L: [L p (1 - r) - a, L p (1 + r) + a] (r, a = DB/implementation tolerance).
    Compatible iff the window intersects the measured interval. The null coverage p0 is the log-measure, inside
    null_range, of the union over (p, L) of windows widened by the measured half-width, divided by the log-length
    of null_range. Every cited period and every admissible L is a separate chance to match: the union is exactly the
    look-elsewhere correction for this entry. p0 is floored at p_floor (implementation jitter / DB quantisation)."""
    if not cited_periods_us:
        return PeriodCompat("NOT_COMPARABLE", [], 1.0, 0.0, False)
    lo, hi = t_obs
    half = (hi - lo) / 2.0
    matched: List[Tuple[int, float]] = []
    cover: List[Tuple[float, float]] = []
    nlo, nhi = null_range_us
    for L in harmonic.factors:
        for p in sorted(set(float(x) for x in cited_periods_us)):
            a = L * p * (1 - db_rel_tol) - db_abs_tol_us
            b = L * p * (1 + db_rel_tol) + db_abs_tol_us
            if a <= hi and b >= lo:
                matched.append((L, p))
            ca, cb = max(nlo, a - half), min(nhi, b + half)
            if cb > ca:
                cover.append((math.log(ca), math.log(cb)))
    p0 = min(1.0, max(p_floor, _union_len(cover) / (math.log(nhi) - math.log(nlo))))
    if not matched:
        return PeriodCompat("INCOMPATIBLE", [], p0, 0.0, True)
    if harmonic.resolved:
        st = "EXACT" if harmonic.factors == [1] else "HARMONIC_RESOLVED"
    else:
        st = "AMBIGUOUS_COMPATIBLE"
    return PeriodCompat(st, matched, p0, round(-math.log10(p0), 4), False)


def analyse_dwell(records: Sequence[RxRecord], **kw) -> dict:
    """Convenience: full Area-1 pipeline on single-channel dwell records; returns a JSON-able summary."""
    raw, raw_dup = dedupe_raw(records)
    un = unwrap_runs(raw)
    dd = dedupe(un.records)
    ivs = [d for v in channel_intervals(dd.records).values() for d in v]
    out = {"n_records": len(records), "n_distinct": dd.n_distinct, "exact_duplicates": raw_dup + dd.exact_duplicates,
           "zero_dt_duplicates": dd.zero_dt_duplicates, "wraps_accepted": un.wraps_accepted,
           "backward_jumps": len(un.backward_jumps), "max_interval_us": max(ivs) if ivs else None}
    if dd.n_distinct < MIN_DISTINCT_FRAMES:
        out["period"] = {"status": "UNRESOLVED", "reason": "fewer than %d distinct frames" % MIN_DISTINCT_FRAMES}
        return out
    e = estimate_lattice_period(ivs, **kw)
    out["period"] = {k: v for k, v in e.__dict__.items()}
    return out
