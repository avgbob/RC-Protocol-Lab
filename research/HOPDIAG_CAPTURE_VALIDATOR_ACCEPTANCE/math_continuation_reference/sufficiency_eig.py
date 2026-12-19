#!/usr/bin/env python3
"""Validator-to-EIG coupling: experiment-specific sufficiency as realised information, and counterfactual repeat
resolution (reference code). Companion of MATHEMATICAL_CONTINUATION_IDENTITY_AND_SUFFICIENCY.md, sections S1-S4.

The planner of 0c3a311 (section 4, eig_planner.py) chooses the next capture by expected information gain per second.
This module answers the two questions the validator must answer for a capture ALREADY made:
  1. did this recording answer its step's question?          realised gain  dI = H(q_prior) - H(q_post)
  2. if not, would the instruction we are about to give fix it?   E[dI(a) | failure cause, instrument] > tau_resolve
Stdlib only, deterministic. Status of every result: emulator/simulated."""
from __future__ import annotations

import math

import identity_model as IM


def H(q):
    return -sum(p * math.log2(p) for p in q.values() if p > 0)


def normalise(w):
    s = sum(w.values())
    return {k: v / s for k, v in w.items()} if s > 0 else dict(w)


# ======================================================================= S1. question-specific realised information
def control_position_question(n_positions, moved_candidates, compliance=0.9, eps=0.02):
    """Q_s = which byte position carries the control (positions 0..n-1, or 'none' = not carried in these frames).
    Latent m = operator moved the control (prob = compliance). Observation y = set of non-masquerading bytes that held
    two values. Likelihoods:
        moved, h = j:     y = {j} with 1 - eps, any other y with eps (spread)
        not moved:        y = {} with 1 - eps          (uninformative about j)
        h = none, moved:  y = {} with 1 - eps
    Returns prior/posterior entropies and realised gain in bits."""
    hyps = list(range(n_positions)) + ["none"]
    prior = {h: 1 / len(hyps) for h in hyps}
    y = frozenset(moved_candidates)
    n_alt = 2 ** n_positions - 1

    def lik(h):
        if h == "none":
            return (1 - eps) if not y else eps / n_alt
        p_moved = ((1 - eps) if y == {h} else eps / n_alt)
        p_not = (1 - eps) if not y else eps / n_alt
        return compliance * p_moved + (1 - compliance) * p_not

    post = normalise({h: prior[h] * lik(h) for h in hyps})
    return {"h_prior": H(prior), "h_post": H(post), "gain": H(prior) - H(post), "map": max(post, key=post.get)}


def hop_table_question(gen, own_channels):
    """Q_s = the transmitter's channel table phi (identity_model generator). gain = log2|Phi| - log2|Phi_S| when S is
    consistent; a contradiction (Phi_S empty) is not information about phi but evidence of attribution failure or a
    wrong family."""
    ev = IM.generator_evidence(gen, own_channels, n_scan=max(max(gen.table(p)) for p in gen.phis) + 1)
    h0 = math.log2(len(gen.phis))
    if ev["contradicted"]:
        return {"h_prior": h0, "h_post": h0, "gain": 0.0, "contradicted": True}
    return {"h_prior": h0, "h_post": ev["h_phi_bits"], "gain": h0 - ev["h_phi_bits"], "contradicted": False}


def period_question(intervals, grid, tol_frac=0.03, eps=0.05, miss=0.1):
    """Q_s = packet period on a finite grid (us). Each interval d supports p when d is within tol of k*p (k = 1..8).
    Intervals are treated as one block per distinct rounded value (repeats of the same interval value are dependent;
    0c3a311 section 3.2). The multiple k follows the missed-packet law P(k) = (1 - miss) * miss^(k-1), which is what
    removes the sub-harmonic ambiguity of 0c3a311 section 1.4 (p/2 explains every interval, but only with k = 2).
    No intervals (tool prints no time) -> posterior = prior, gain 0."""
    prior = {p: 1 / len(grid) for p in grid}
    distinct = sorted({int(round(d / 10.0)) * 10 for d in intervals})
    w = dict(prior)
    for d in distinct:
        for p in grid:
            k = max(1, round(d / p))
            ok = k <= 8 and abs(d - k * p) <= tol_frac * k * p
            w[p] *= (1 - eps) * (1 - miss) * miss ** (k - 1) if ok else eps
    post = normalise(w)
    return {"h_prior": H(prior), "h_post": H(post), "gain": H(prior) - H(post), "map": max(post, key=post.get),
            "blocks": len(distinct)}


def sufficient(realised, tau_bits, h_max_bits=None):
    """a step is sufficient when its realised gain reaches tau and (optionally) the residual entropy is below h_max"""
    ok = realised["gain"] >= tau_bits and (h_max_bits is None or realised["h_post"] <= h_max_bits)
    return ok


# ======================================================================= S2. counterfactual repeat resolution
# Failure causes and, for each corrective action, the Beta prior on 'this action removes the cause'. The numbers are
# planning defaults (fixed in advance, not fitted): they must be replaced by rates measured on held-out sessions.
CAUSES = {
    "OPERATOR_NO_MOVEMENT":   {"repeat_with_instruction": (9, 1)},
    "OPERATOR_STARTED_LATE":  {"repeat_with_instruction": (8, 2)},
    "REPEATED_FILE":          {"new_recording": (19, 1)},
    "OTHER_EMITTER":          {"repeat_remove_devices": (3, 2)},
    "TRANSPORT_LOSS":         {"repeat_page_in_front": (4, 1)},
    "WRONG_DEVICE_MODE":      {"select_xn297dump_auto": (9, 1), "repeat_same": (1, 99)},
    "FIXED_CHANNEL_TOOL":     {"repeat_same": (0, 1), "select_xn297dump_auto": (7, 3), "host_sweep": (9, 1)},
    "TOOL_PRINTS_NO_TIME":    {"repeat_same": (0, 1)},
    "SCANNING_TOOL_TIMING":   {"repeat_same": (0, 1), "host_fixed_channel_listen": (8, 2)},
}
# which actions a pathway can carry out (capabilities, not wishes)
PATHWAY_ACTIONS = {
    "A": {"repeat_with_instruction", "new_recording", "repeat_remove_devices", "repeat_page_in_front",
          "select_xn297dump_auto", "repeat_same"},
    "B": {"repeat_with_instruction", "new_recording", "repeat_remove_devices", "repeat_page_in_front",
          "repeat_same", "host_sweep", "host_fixed_channel_listen"},
}
COST_S = {"repeat_with_instruction": 90, "new_recording": 75, "repeat_remove_devices": 150, "repeat_page_in_front": 80,
          "select_xn297dump_auto": 140, "repeat_same": 75, "host_sweep": 90, "host_fixed_channel_listen": 90}


def p_resolve(cause, action, failures=0):
    """posterior mean of Beta(a, b + failures): each repeat that failed with the same signature counts as a failure"""
    a, b = CAUSES[cause].get(action, (0, 1))
    return a / (a + b + failures) if a + b + failures > 0 else 0.0


def expected_gain(cause, action, full_gain_bits, failures=0):
    return p_resolve(cause, action, failures) * full_gain_bits


def choose_correction(cause, pathway, full_gain_bits, tau_resolve_bits, failures=None, next_step_rate=None):
    """-> the action to instruct, or None (instrument-limited / accept with limits). Among the actions this pathway
    can perform, take the best expected gain per contributor-second; issue it only if its expected gain exceeds
    tau_resolve AND its rate beats the best next step's rate (when given: then the session moves on instead)."""
    failures = failures or {}
    best = None
    for act in sorted(CAUSES[cause]):
        if act not in PATHWAY_ACTIONS[pathway]:
            continue
        g = expected_gain(cause, act, full_gain_bits, failures.get(act, 0))
        rate = g / COST_S[act]
        if g > tau_resolve_bits and (best is None or rate > best[2]):
            best = (act, g, rate)
    if best is None:
        return {"action": None, "verdict": "instrument-limited" if cause in ("FIXED_CHANNEL_TOOL", "TOOL_PRINTS_NO_TIME",
                "SCANNING_TOOL_TIMING") else "accept-with-limits", "repeat": False}
    if next_step_rate is not None and best[2] < next_step_rate:
        return {"action": None, "verdict": "accept-with-limits", "repeat": False, "deferred": best[0]}
    return {"action": best[0], "expected_gain_bits": best[1], "rate_bits_per_s": best[2], "repeat": True}


def expected_repeats(cause, action, full_gain_bits, tau_resolve_bits, max_iter=50):
    """expected number of repeat requests under the policy 'ask while E[dI] > tau', true resolve rate = the prior
    mean (planning). Returns (expected requests, the cap after which the policy stops asking)."""
    cap = 0
    while cap < max_iter and expected_gain(cause, action, full_gain_bits, cap) > tau_resolve_bits:
        cap += 1
    p = p_resolve(cause, action, 0)
    e = sum((1 - p) ** k for k in range(cap))       # request k+1 is made only if the first k all failed
    return {"cap": cap, "expected_requests": e}


# ======================================================================= S3. one decision for a finished recording
def decide(realised, tau_bits, cause, pathway, full_gain_bits, tau_resolve_bits, failures=None, next_step_rate=None):
    if sufficient(realised, tau_bits):
        return {"verdict": "valid", "repeat": False}
    c = choose_correction(cause, pathway, full_gain_bits, tau_resolve_bits, failures, next_step_rate)
    if c.get("action"):
        return {"verdict": "insufficient", "repeat": True, "action": c["action"], "expected_gain_bits": c["expected_gain_bits"]}
    return {"verdict": c["verdict"], "repeat": False, "action": None}
