#!/usr/bin/env python3
"""Identity-dependent properties, emitter attribution and byte-role discrimination (reference code).

Companion of MATHEMATICAL_CONTINUATION_IDENTITY_AND_SUFFICIENCY.md, sections I1-I4. Stdlib only, deterministic.
It extends, and does not repeat, the published 5-area specification (research/hopdiag-independent-audit @ 0c3a311,
HOPDIAG_RX_MATHEMATICAL_SPEC_FOR_CLAUDE.md): there, section 2.6 classifies channel tables and gives one derivation
predicate; here the general generator likelihood, the bind -> operation identity transition, mixtures of emitters and
masquerading byte roles are specified. Status of every result: emulator/simulated."""
from __future__ import annotations

import math
from collections import Counter
from itertools import combinations  # noqa: F401  (kept for readers extending the generator families)


# ======================================================================= I1. parameters as functions of identity
CONSTANT, ID_DERIVED, PHASE_DEPENDENT = "CONSTANT", "ID_DERIVED", "PHASE_DEPENDENT"


def log2(x):
    return math.log(x, 2)


def comb(n, k):
    return math.comb(n, k) if 0 <= k <= n else 0


class Generator:
    """A family of channel tables T_phi indexed by an identity-derived parameter phi in Phi (finite, enumerable)."""

    def __init__(self, name, phis, table):
        self.name, self.phis, self._table = name, list(phis), table

    def table(self, phi):
        return frozenset(self._table(phi))

    def consistent(self, S):
        S = frozenset(S)
        return [phi for phi in self.phis if S <= self.table(phi)]


def affine_pair(lo=9, hi=72, step=3):
    """c0 = (id & mask) + offset, c1 = c0 + step (the shape of 0c3a311 section 2.6's example), phi = c0"""
    return Generator("affine_pair", range(lo, hi + 1), lambda c0: (c0, c0 + step))


def modular_progression(n_hops, modulus, base=0, steps=(1, 3, 5, 7, 11, 13)):
    """c_k = base + (a + k*s) mod modulus, phi = (a, s): the common 'start and stride from the TX ID' family"""
    phis = [(a, s) for s in steps for a in range(modulus)]
    return Generator("modular_progression", phis, lambda p: {base + (p[0] + k * p[1]) % modulus for k in range(n_hops)})


def lfsr_table(n_hops, n_channels, seeds=range(1, 256)):
    """8-bit Galois LFSR (taps 0xB8) seeded by an ID byte, channel = state mod n_channels: a hash-like family"""
    def tab(seed):
        s, out = seed, []
        for _ in range(n_hops):
            lsb = s & 1
            s >>= 1
            if lsb:
                s ^= 0xB8
            out.append(s % n_channels)
        return out
    return Generator("lfsr", seeds, tab)


def generator_evidence(gen, S, n_scan):
    """Set-level likelihood ratio of generator family G (phi uniform on Phi, channels uniform inside T_phi) against
    the open-set null H0 (k distinct channels uniform among the n_scan scanned):

        P(S | G)  = (1/|Phi|) * sum_phi 1{S <= T_phi} / C(|T_phi|, k)
        P(S | H0) = 1 / C(n_scan, k)
        LR        = P(S | G) / P(S | H0)

    Only the SET of distinct channels enters (repeat visits of one channel are dependent observations; see 0c3a311
    section 3.2). Returns LR, bans, |Phi_S| and H(phi | S) in bits (uniform posterior on Phi_S)."""
    S = frozenset(S)
    k = len(S)
    cons = gen.consistent(S)
    p_g = sum(1.0 / comb(len(gen.table(phi)), k) for phi in cons) / len(gen.phis)
    p_0 = 1.0 / comb(n_scan, k)
    lr = p_g / p_0
    return {"lr": lr, "bans": (math.log10(lr) if lr > 0 else float("-inf")), "phi_consistent": len(cons),
            "phi_total": len(gen.phis), "h_phi_bits": (log2(len(cons)) if cons else 0.0),
            "contradicted": not cons}


def channel_prediction(gen, S):
    """for each channel not yet seen: share of consistent phi whose table contains it (what to listen to next)"""
    cons = gen.consistent(S)
    c = Counter(ch for phi in cons for ch in gen.table(phi) if ch not in S)
    return {ch: n / len(cons) for ch, n in sorted(c.items())} if cons else {}


# ----------------------------------------------------------------------- bind -> operation identity transition
def transition_evidence(records, tx_alone_ids, max_gap=50):
    """records: [(identity, payload_hex)] in arrival order. Supports 'id_bind -> id_op is one transmitter changing
    phase' when (i) id_bind occurs first and id_op after it, with at most max_gap records of overlap/gap; (ii) id_bind
    was seen in tx_alone and id_op was not; (iii, strong) id_op's address bytes appear inside id_bind's payloads.
    Returns the tier: NONE, ORDER_ONLY, SUPPORTED, STRONG."""
    seq = [i for i, _ in records]
    order = list(dict.fromkeys(seq))
    if len(order) < 2:
        return {"tier": "NONE", "why": "one identity"}
    b, o = order[0], order[-1]
    last_b = max(k for k, i in enumerate(seq) if i == b)
    first_o = min(k for k, i in enumerate(seq) if i == o)
    if first_o < last_b - max_gap:
        return {"tier": "NONE", "why": "the later identity interleaves with the first: two emitters, not a phase change"}
    tier = "ORDER_ONLY"
    if b in tx_alone_ids and o not in tx_alone_ids:
        tier = "SUPPORTED"
    op_addr = o[1] if o[0] == "addr" else None
    if tier == "SUPPORTED" and op_addr and any(op_addr in p for i, p in records if i == b):
        tier = "STRONG"
    return {"tier": tier, "bind": b, "op": o}


def per_phase(records_with_phase, field):
    """sufficient statistics are kept per phase; pooling bind and operation values of a phase-dependent field is
    refused (returns {phase: values})"""
    out = {}
    for phase, value in records_with_phase:
        out.setdefault(phase, []).append(value)
    return out


# ======================================================================= I2. mixtures of emitters
def partition(frames):
    """frames: [{"e": identity, "ch": int, "data": hex}] -> {e: (C_e channel Counter, T_e times, V_e byte Counters)}"""
    out = {}
    for f in frames:
        C, Tm, V = out.setdefault(f["e"], (Counter(), [], {}))
        C[f["ch"]] += 1
        if f.get("t") is not None:
            Tm.append(f["t"])
        for j in range(len(f["data"]) // 2):
            V.setdefault(j, Counter())[f["data"][2 * j:2 * j + 2]] += 1
    return out


def channel_coverage(C, min_frames=3):
    return sum(1 for n in C.values() if n >= min_frames)


def held_values(Vj, sustain=5):
    return sum(1 for n in Vj.values() if n >= sustain)


def pooled_vs_attributed(frames, main, stat):
    """the contamination effect of pooling on a monotone sufficiency statistic: (pooled, attributed, inflation)"""
    P = partition(frames)
    pooled = Counter()
    for C, _, _ in P.values():
        pooled.update(C)
    s_pool, s_main = stat(pooled), stat(P[main][0])
    return {"pooled": s_pool, "attributed": s_main, "inflation": s_pool - s_main}


def total_variance(groups):
    """law of total variance for a byte pooled over emitters: Var = E[Var_e] + Var(E_e) (population variances)"""
    allv = [x for g in groups for x in g]
    n = len(allv)
    mu = sum(allv) / n
    var = sum((x - mu) ** 2 for x in allv) / n
    within = sum(len(g) * (sum((x - sum(g) / len(g)) ** 2 for x in g) / len(g)) for g in groups) / n
    between = sum(len(g) * (sum(g) / len(g) - mu) ** 2 for g in groups) / n
    return {"pooled": var, "within": within, "between": between}


def robust_sufficiency(frames, admissible, stat):
    """frames attributed under every admissible attribution (a list of predicates frame -> belongs to the transmitter);
    the statistic that may be quoted is the minimum over them (an attribution the data cannot exclude)"""
    vals = []
    for belongs in admissible:
        C = Counter(f["ch"] for f in frames if belongs(f))
        vals.append(stat(C))
    return {"values": vals, "robust": min(vals) if vals else 0}


def lattice_consistency(times, period, tol):
    """share of consecutive differences within tol of a positive integer multiple of period (device clock, 2^32
    wrap handled). One emitter with that period gives ~1; interleaved independent emitters lower it."""
    if len(times) < 3:
        return None
    good = 0
    for a, b in zip(times, times[1:]):
        d = (b - a) % (1 << 32)
        k = max(1, round(d / period))
        good += abs(d - k * period) <= tol
    return good / (len(times) - 1)


# ======================================================================= I3. byte roles
def entropy(counter):
    n = sum(counter.values())
    return -sum(c / n * log2(c / n) for c in counter.values() if c) if n else 0.0


def cond_entropy(pairs):
    """H(Y | X) from (x, y) pairs, bits"""
    by = {}
    for x, y in pairs:
        by.setdefault(x, Counter())[y] += 1
    n = len(pairs)
    return sum(sum(c.values()) / n * entropy(c) for c in by.values()) if n else 0.0


def runs(values):
    return [v for k, v in enumerate(values) if k == 0 or v != values[k - 1]]


def byte_role(values, channels, rest_values=None, modulus=256):
    """Classifies one byte position of one emitter's frames (values: ints in arrival order, channels: same length).

    Measures (all in bits):
      h        = H(b)                        marginal entropy
      h_run    = H(R_{k+1} | R_k)            run-level predictability: 0 for any fixed successor (counter, phase)
      h_step   = H((b_t - b_{t-1}) mod M | change)   a sequence number with missed packets keeps a narrow step law
      i_ch     = I(b; channel) / H(b)        1 for a byte fixed by the channel
      rest     = number of held values inside a rest window (operator untouched), if one is given
    Decision (first match): CONSTANT if one held value; CHANNEL_INDEX if >= 3 channels and i_ch >= 0.9; COUNTER if the
    byte changes faster than an operator holds (mean run < 5 frames) and either h_run == 0 over >= 2 cycles or the
    step law is monotone (all steps in 1..M/4) over >= 8 runs; NOT_CONTROL if the byte varies inside the rest window;
    CONTROL otherwise."""
    h = entropy(Counter(values))
    held = sum(1 for n in Counter(values).values() if n >= 5)
    R = runs(values)
    h_run = cond_entropy(list(zip(R, R[1:]))) if len(R) >= 2 else 0.0
    steps = [(b - a) % modulus for a, b in zip(R, R[1:])]
    h_step = entropy(Counter(steps)) if steps else 0.0
    i_ch = (h - cond_entropy(list(zip(channels, values)))) / h if h > 0 else 0.0
    m = {"h": h, "h_run": h_run, "h_step": h_step, "i_ch": i_ch, "held": held, "runs": len(R)}
    if held <= 1 and len(R) <= 2:
        return "CONSTANT", m
    if len(set(channels)) >= 3 and i_ch >= 0.9:
        return "CHANNEL_INDEX", m
    n_vals = len(set(R))
    fast = len(values) < 5 * len(R)              # mean run shorter than an operator's hold (sustain = 5 frames)
    if len(R) >= 8 and fast and h_run == 0.0 and (len(R) - 1) >= 2 * n_vals:
        return "COUNTER", m
    if len(R) >= 8 and fast and steps and all(1 <= s <= modulus // 4 for s in steps):
        return "COUNTER", m
    if rest_values is not None and sum(1 for n in Counter(rest_values).values() if n >= 5) >= 2:
        m["rest_held"] = sum(1 for n in Counter(rest_values).values() if n >= 5)
        return "NOT_CONTROL", m
    return ("CONTROL" if held >= 2 else "CONSTANT"), m
