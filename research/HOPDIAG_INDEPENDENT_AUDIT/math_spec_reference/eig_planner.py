"""Area 4 reference: receive-side experiment selection by expected information gain (EIG).

Belief    q(h) over {H_0} U C_active, a PLANNING WEIGHT (uncalibrated): q(h) proportional to pi(h) * 10^{e_h} with
          e_{H_0} = 0 and e_h the bounded block-level evidence from Area 3.
Actions   Action(kind, params, cost_s, requires) filtered by the instrument capability descriptor (caps-v3 subset)
          and, offline, by the corpus states that exist.
Outcomes  per kind (rate probe, channel-activity probe, revisit-factor probe, bind-phase probe); a hypothesis whose
          DB record does not predict the measured quantity uses the population marginal, exactly like H_0.
EIG(a)  = H(q) - sum_y P(y | a, q) H(q(. | a, y));   score(a) = EIG(a) / cost(a).
Repeats   an action whose block key (kind, params) was already observed has a known outcome under every hypothesis:
          EIG = 0 exactly, and a second observation of it never updates q.
Stopping  NAMED | NO_INFORMATIVE_ACTION (max feasible EIG < eps) | INSTRUMENT_LIMITED | CORPUS_GAP | BUDGET.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

EPS_MODEL = 0.02          # P(outcome contradicting a hypothesis' own prediction | h): measurement / model error floor
EPS_STOP_BITS = 0.05      # stop when no feasible action is expected to yield at least this many bits
H0 = "H0_NOT_IN_DATABASE"


@dataclass(frozen=True)
class Action:
    kind: str                         # "rate_probe" | "channel_activity" | "revisit_factor" | "bind_phase"
    params: Tuple[Tuple[str, object], ...]
    cost_s: float
    requires: Tuple[Tuple[str, object], ...] = ()
    corpus_state: Optional[str] = None   # offline: which recorded state must exist to answer it

    @property
    def block_key(self) -> Tuple[str, Tuple[Tuple[str, object], ...]]:
        return (self.kind, self.params)

    def p(self, k: str, default=None):
        return dict(self.params).get(k, default)

    def label(self) -> str:
        return "%s(%s)" % (self.kind, ",".join("%s=%s" % kv for kv in self.params))


@dataclass
class HypothesisModel:
    """What a hypothesis predicts, per measurable quantity (None = no confirmed value: population marginal)."""
    name: str
    rates_bps: Optional[Sequence[float]] = None
    channels: Optional[Sequence[int]] = None
    channel_table_class: Optional[str] = None      # FIXED_CONSTANT | TX_ID_DERIVED | PARTIAL_EXAMPLE
    packet_periods_us: Optional[Sequence[float]] = None
    bind_channels: Optional[Sequence[int]] = None


@dataclass
class Capabilities:
    """caps-v3 subset the planner needs (hdng-instrument-caps/3 chips[].bitrates_bps, sync_bits_supported, operations)."""
    rates_bps: Sequence[float]
    operations: Sequence[str]
    simultaneous_channels: int = 1
    corpus_states: Optional[Sequence[str]] = None   # offline replay: states present; None = live instrument


def entropy_bits(q: Dict[str, float]) -> float:
    return -sum(p * math.log2(p) for p in q.values() if p > 0)


def _marginal(values: List[object], outcome_space: Sequence[object]) -> Dict[object, float]:
    """Laplace-smoothed population marginal over an outcome space from the predictions that exist."""
    n = len(values)
    k = len(outcome_space)
    return {y: (1 + sum(1 for v in values if v == y)) / (k + n) for y in outcome_space}


class Planner:
    def __init__(self, hyps: Sequence[HypothesisModel], evidence_bans: Optional[Dict[str, float]] = None,
                 prior_h0: float = 0.5, population: Optional[Sequence[HypothesisModel]] = None,
                 eps_model: float = EPS_MODEL, eps_stop_bits: float = EPS_STOP_BITS):
        self.hyps = {h.name: h for h in hyps}
        self.population = list(population) if population is not None else list(hyps)
        self.eps = eps_model
        self.eps_stop = eps_stop_bits
        ev = evidence_bans or {}
        k = max(1, len(hyps))
        w = {h.name: (1 - prior_h0) / k * 10 ** ev.get(h.name, 0.0) for h in hyps}
        w[H0] = prior_h0
        z = sum(w.values())
        self.q = {n: v / z for n, v in sorted(w.items())}
        self.observed: Dict[tuple, object] = {}
        self.history: List[dict] = []

    # ------------------------------------------------------------------ outcome models
    def outcome_space(self, a: Action) -> List[object]:
        if a.kind in ("rate_probe", "channel_activity", "bind_phase"):
            return ["seen", "not_seen"]
        if a.kind == "revisit_factor":
            t_obs = float(a.p("revisit_us"))
            ls = set()
            for h in self.hyps.values():
                for p in h.packet_periods_us or ():
                    L = t_obs / p
                    if abs(L - round(L)) <= 0.01 * max(1.0, round(L)) and round(L) >= 1:
                        ls.add(int(round(L)))
            return sorted(ls) + ["other"]
        raise ValueError(a.kind)

    def _pred_seen(self, h: Optional[HypothesisModel], a: Action) -> Optional[bool]:
        if h is None:
            return None
        if a.kind == "rate_probe":
            if h.rates_bps is None:
                return None
            r = float(a.p("rate_bps"))
            return any(abs(r - c) <= max(0.0015 * c, 150.0) for c in h.rates_bps)
        if a.kind == "channel_activity":
            if h.channels is None or h.channel_table_class == "TX_ID_DERIVED":
                return None            # per-device channels: the DB cannot predict activity on a given channel
            c = int(a.p("channel"))
            if c in h.channels:
                return True
            return False if h.channel_table_class == "FIXED_CONSTANT" else None
        if a.kind == "bind_phase":
            if h.bind_channels is None:
                return None
            return int(a.p("channel")) in h.bind_channels
        return None

    def likelihood(self, name: str, a: Action) -> Dict[object, float]:
        space = self.outcome_space(a)
        if a.block_key in self.observed:                        # already measured: outcome known under every h
            y0 = self.observed[a.block_key]
            return {y: (1.0 if y == y0 else 0.0) for y in space}
        h = self.hyps.get(name)
        if a.kind == "revisit_factor":
            t_obs = float(a.p("revisit_us"))
            pers = (h.packet_periods_us if h else None)
            if pers:
                ls = [int(round(t_obs / p)) for p in pers if round(t_obs / p) >= 1
                      and abs(t_obs / p - round(t_obs / p)) <= 0.01 * max(1.0, round(t_obs / p))]
                ls = [L for L in ls if L in space]
                if ls:
                    d = {y: self.eps / len(space) for y in space}
                    for L in set(ls):
                        d[L] += (1 - self.eps) / len(set(ls))
                    return d
                d = {y: self.eps / len(space) for y in space}
                d["other"] += 1 - self.eps
                return d
            vals: List[object] = []
            for g in self.population:
                for p in g.packet_periods_us or ():
                    L = t_obs / p
                    if round(L) >= 1 and abs(L - round(L)) <= 0.01 * max(1.0, round(L)) and int(round(L)) in space:
                        vals.append(int(round(L)))
                    else:
                        vals.append("other")
            return _marginal(vals, space)
        s = self._pred_seen(h, a)
        if s is None:
            vals = [self._pred_seen(g, a) for g in self.population]
            vals = ["seen" if v else "not_seen" for v in vals if v is not None]
            return _marginal(vals, space)
        return {"seen": 1 - self.eps, "not_seen": self.eps} if s else {"seen": self.eps, "not_seen": 1 - self.eps}

    # ------------------------------------------------------------------ EIG
    def posterior(self, a: Action, y: object) -> Dict[str, float]:
        w = {n: p * self.likelihood(n, a)[y] for n, p in self.q.items()}
        z = sum(w.values())
        return {n: v / z for n, v in w.items()} if z > 0 else dict(self.q)

    def eig(self, a: Action) -> float:
        if a.block_key in self.observed:
            return 0.0
        h0 = entropy_bits(self.q)
        exp = 0.0
        for y in self.outcome_space(a):
            py = sum(p * self.likelihood(n, a)[y] for n, p in self.q.items())
            if py > 0:
                exp += py * entropy_bits(self.posterior(a, y))
        return max(0.0, h0 - exp)

    def feasibility(self, a: Action, caps: Capabilities) -> Tuple[bool, str]:
        req = dict(a.requires)
        if caps.corpus_states is not None:
            if a.corpus_state is None or a.corpus_state not in caps.corpus_states:
                return False, "CORPUS_GAP"
        if "rate_bps" in req and not any(abs(float(req["rate_bps"]) - r) <= max(0.0015 * r, 150.0) for r in caps.rates_bps):
            return False, "INSTRUMENT_LIMITED"
        if "operation" in req and req["operation"] not in caps.operations:
            return False, "INSTRUMENT_LIMITED"
        if int(req.get("simultaneous_channels", 1)) > caps.simultaneous_channels:
            return False, "INSTRUMENT_LIMITED"
        return True, "feasible"

    def select(self, actions: Sequence[Action], caps: Capabilities, *, named: bool = False,
               budget_s: Optional[float] = None) -> dict:
        table = []
        for a in actions:
            ok, why = self.feasibility(a, caps)
            g = self.eig(a)
            table.append({"action": a.label(), "eig_bits": round(g, 6), "cost_s": a.cost_s,
                          "score": round(g / a.cost_s, 6) if a.cost_s > 0 else None, "feasible": ok, "gate": why,
                          "repeat": a.block_key in self.observed, "_a": a})
        table.sort(key=lambda t: (not t["feasible"], -(t["score"] or 0.0), t["action"]))
        clean = [{k: v for k, v in t.items() if k != "_a"} for t in table]
        base = {"entropy_bits": round(entropy_bits(self.q), 6), "considered": clean,
                "q_planning_weight": {k: round(v, 6) for k, v in self.q.items()},
                "note": "q is an uncalibrated planning weight, not a probability"}
        if named:
            return dict(base, stop=True, stop_reason="NAMED", choice=None)
        feas = [t for t in table if t["feasible"] and (budget_s is None or t["_a"].cost_s <= budget_s)]
        best = feas[0] if feas else None
        if best is not None and best["eig_bits"] >= self.eps_stop:
            return dict(base, stop=False, stop_reason=None, choice=best["action"])
        blocked = [t for t in table if not t["feasible"] and t["eig_bits"] >= self.eps_stop]
        if blocked:
            kinds = sorted({t["gate"] for t in blocked})
            reason = "INSTRUMENT_LIMITED" if "INSTRUMENT_LIMITED" in kinds else "CORPUS_GAP"
            return dict(base, stop=True, stop_reason=reason, choice=None,
                        blocked_informative=[t["action"] for t in blocked])
        if budget_s is not None and any(t["feasible"] and t["eig_bits"] >= self.eps_stop for t in table):
            return dict(base, stop=True, stop_reason="BUDGET", choice=None)
        active = [n for n, p in self.q.items() if n != H0 and p >= 0.05]
        tier = "TIE_GROUP" if len(active) >= 2 else "ABSTAIN"
        return dict(base, stop=True, stop_reason="NO_INFORMATIVE_ACTION", choice=None, honest_outcome=tier,
                    remaining=sorted(active))

    def observe(self, a: Action, y: object) -> str:
        """Bayes update with the outcome model; a repeated block key never updates q (n_eff = 1 per block)."""
        if a.block_key in self.observed:
            same = self.observed[a.block_key] == y
            self.history.append({"action": a.label(), "outcome": y, "applied": False,
                                 "why": "repeat of an observed block" + ("" if same else ": CONFLICT (measurement uncertainty)")})
            return "repeat_ignored" if same else "conflict"
        self.q = self.posterior(a, y)
        self.observed[a.block_key] = y
        self.history.append({"action": a.label(), "outcome": y, "applied": True})
        return "applied"
