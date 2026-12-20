"""Autonomous receive-only acquisition loop (hdng-autoloop/1).

After the discovery sequence, the loop repeatedly:
  1. works out which link properties are still not established from the session's own findings;
  2. asks the follow-up planner (followup.plan) for receive-only acquisitions the instrument can run, with settings
     taken only from MEASURED / DERIVED findings, or for an explicit refusal or abstention;
  3. runs them in the same session (captures are stored immutably as every other capture);
  4. classifies every acquisition as useful, insufficient, failed or instrument-limited, retries insufficient and
     failed ones a bounded number of times (insufficient: longer capture), and gives up on the others;
  5. stops when every property is established or settled, when a round brings no new information twice, when the
     loop's acquisition budget is spent, or on the operator's stop.

The operator is prompted only for physical state changes (transmitter and receiver on and bound; re-binding), through
the engine's set_phase, which does not prompt when the state is unchanged. Every selection is journalled with the
reason it was chosen, the findings its settings came from and what it produced. A stored-capture re-analysis runs the
same loop on the stored captures and makes the same choices.

Nothing here contains values of a particular transmitter: what is acquired comes from the session's findings."""
from __future__ import annotations

import followup as FU

FORMAT = "hdng-autoloop/1"
ESTABLISHED = ("MEASURED", "DERIVED")
# property -> the finding that establishes it; order = priority (link properties first: one physical state)
PROPERTY_FINDING = {"link_channel": "link_channel", "membership_link_rest": "membership_link_rest", "timing": "timing",
                    "fields": "fields", "byte_roles": "byte_roles", "check_coverage": "check_coverage",
                    "inner_check": "inner_check", "frames_startup": "frames_startup", "bind_transition": "bind_transition"}
# a negative result that settles a property (it was looked for, properly, and is absent)
SETTLED_NEGATIVE = {"inner_check": ("INFERRED",)}
CLASSES = ("useful", "insufficient", "failed", "instrument-limited")
FAILED = ("no_response", "device_error", "not_run", "error")
LIMITED = ("instrument_limit", "refused", "guard_refused", "corpus_gap")
DEFAULTS = {"budget": 16, "max_rounds": 5, "max_retries": 2, "max_retries_physical": 1, "stall_rounds": 2}


def property_state(eng):
    """property -> {"state": established | settled | weak | missing, "label"}"""
    labels = {f["id"]: f["label"] for f in eng.findings}
    out = {}
    for p, fid in PROPERTY_FINDING.items():
        lab = labels.get(fid)
        st = "established" if lab in ESTABLISHED else "missing" if lab is None else "weak"
        out[p] = {"state": st, "label": lab}
    return out


def _resolved(state, p, attempts):
    s = state[p]
    if s["state"] == "established":
        return True
    # a properly looked-for negative (e.g. no embedded check) is settled once an acquisition for it was useful
    return s["label"] in SETTLED_NEGATIVE.get(p, ()) and any(a == "useful" for a in attempts.get(p, []))


def classify(row, acq_by_id, before, after, props):
    """one executed planner row -> (class, why)"""
    oc = row.get("outcome")
    if oc in FAILED:
        return "failed", "the instrument did not complete the acquisition (%s)%s" % (oc, ": " + row["note"] if row.get("note") else "")
    if oc in LIMITED:
        return "instrument-limited", "outside what this instrument can do here (%s)%s" % (oc, ": " + row["note"] if row.get("note") else "")
    if oc == "from existing evidence":
        return ("useful" if row.get("evidence_obtained") else "insufficient"), row.get("note") or "derived from existing findings"
    if oc == "abstained":
        return "insufficient", row.get("note") or "nothing to capture"
    q = (acq_by_id.get(row.get("acquisition")) or {}).get("quality") or {}
    gained = [p for p in props if before[p]["state"] != "established" and after[p]["state"] == "established"]
    improved = [p for p in props if before[p]["label"] != after[p]["label"]]
    if q.get("verdict") == "insufficient":
        return "insufficient", "capture quality: %s (%s packets)" % (", ".join(q.get("reasons", [])), q.get("packets"))
    if q.get("verdict") == "undetermined" and not gained:
        return "insufficient", "capture quality: several emitters, attribution not established"
    if gained or (row.get("evidence_obtained") and improved):
        return "useful", "established: %s" % ", ".join(gained or improved)
    if row.get("evidence_obtained"):
        return "insufficient", "data obtained, but %s still not established" % ", ".join(props)
    return "insufficient", "no usable data in the capture"


def _key(act):
    return tuple(sorted((k, str(v)) for k, v in act.items() if k not in ("analysis",))) + (("analysis", act.get("analysis")),)


def run(eng, mode, note=None, budget=None, max_rounds=None, max_retries=None, stall_rounds=None, session_id=None,
        halted=lambda: False):
    """run the loop on an engine that has finished its discovery sequence; returns the journal (also stored as the
    finding `autonomous_collection`)"""
    note = note or (lambda m: None)
    cfg = dict(DEFAULTS)
    for k, v in (("budget", budget), ("max_rounds", max_rounds), ("max_retries", max_retries), ("stall_rounds", stall_rounds)):
        if v is not None:
            cfg[k] = v
    start_acq = len(eng.acq)
    start_state = property_state(eng)
    attempts = {p: [] for p in PROPERTY_FINDING}         # property -> classes of its acquisitions
    tries = {p: 0 for p in PROPERTY_FINDING}
    journal = {"format": FORMAT, "mode": mode, "config": cfg, "start": start_state, "rounds": [], "stop": None}
    stall = 0
    for rnd in range(1, cfg["max_rounds"] + 1):
        if halted():
            journal["stop"] = "stopped by the operator"
            break
        used = len(eng.acq) - start_acq
        if used >= cfg["budget"]:
            journal["stop"] = "the loop's acquisition budget (%d) is spent" % cfg["budget"]
            break
        state = property_state(eng)
        open_props = [p for p in PROPERTY_FINDING if not _resolved(state, p, attempts)]
        todo = [p for p in open_props
                if tries[p] == 0 or (attempts[p] and attempts[p][-1] in ("insufficient", "failed") and tries[p] <= cfg["max_retries"])]
        if not open_props:
            journal["stop"] = "every property is established or settled"
            break
        if not todo:
            journal["stop"] = "no feasible experiment left: %s" % ", ".join(
                "%s (%s)" % (p, attempts[p][-1] if attempts[p] else "abstained/refused") for p in open_props)
            break
        reqs = [{"request": {"kind": "rxraw", "request_id": "L%d-%s" % (rnd, p)}, "resolves": p} for p in todo]
        pl = FU.plan(reqs, mode, findings=eng.findings, k=eng.k)
        rec = {"round": rnd, "open": {p: state[p] for p in open_props}, "selected": [], "refused": [], "abstained": []}
        for r in pl["refused"]:
            p = r["resolves"]
            attempts[p].append("instrument-limited")
            tries[p] = cfg["max_retries"] + 1
            rec["refused"].append({"property": p, "class": "instrument-limited", "why": r["reason"]})
        for r in pl["abstained"]:
            p = r["resolves"]
            tries[p] = cfg["max_retries"] + 1
            rec["abstained"].append({"property": p, "why": r["reason"]})
        # one acquisition serves every property that asked for the same settings; retries capture for longer
        merged = {}
        for a in pl["actions"]:
            p = a["resolves"]
            act = dict(a["action"])
            if tries[p] and act.get("seconds"):
                act["seconds"] = min(FU.MAX_SECONDS, act["seconds"] * (2 ** tries[p]))
            k = _key(act)
            if k in merged:
                merged[k]["props"].append(p)
                continue
            merged[k] = {"action": dict(a, action=act), "props": [p]}
        left = cfg["budget"] - (len(eng.acq) - start_acq)
        if not merged:
            journal["rounds"].append(rec)
            continue
        # physical state first: everything on the link needs transmitter and receiver on and bound (prompted only if
        # the operator is not already in that state); re-bind captures ask for their action while they capture
        link_first = sorted(merged.values(), key=lambda m: 1 if m["action"]["action"].get("during") else 0)
        if any(not m["action"]["action"].get("during") and m["action"]["action"].get("engine") != "none" for m in link_first):
            eng.set_phase("link_rest", "Both ON and bound, controls at rest.")
        before = property_state(eng)
        sub = dict(pl, actions=[m["action"] for m in link_first])
        for m in link_first:
            a = m["action"]
            why = "%s %s; settings: %s" % (", ".join(m["props"]), "not yet established" if all(tries[p] == 0 for p in m["props"])
                                           else "retry %d (previous attempt %s)" % (max(tries[p] for p in m["props"]),
                                                                                   attempts[m["props"][0]][-1]),
                                           "; ".join("%s from %s" % (k2, v) for k2, v in (a.get("resolved_from") or {}).items()))
            a["why"] = why
            note("autonomous round %d: %s" % (rnd, why))
        for p in [p for m in link_first for p in m["props"]]:
            tries[p] += 1
        saved_cap = eng.budget_acq
        eng.budget_acq = start_acq + cfg["budget"]           # hard ceiling: execute() may only raise a lower budget
        try:
            rows = FU.execute(eng, sub, budget=max(0, left), session_id=session_id)
        finally:
            eng.budget_acq = max(saved_cap, len(eng.acq))
        budget_hit = [r for r in rows if r.get("outcome") == "not_run" and "BudgetExhausted" in (r.get("note") or "")]
        rows = [r for r in rows if r not in budget_hit]
        after = property_state(eng)
        acq_by_id = {x["id"]: x for x in eng.acq}
        gained_any = False
        for m, row in zip(link_first, rows):
            cls, why = classify(row, acq_by_id, before, after, m["props"])
            act = m["action"]["action"]
            for p in m["props"]:
                attempts[p].append(cls)
                if act.get("engine") == "none" and cls != "useful":
                    tries[p] = cfg["max_retries"] + 1       # derived from existing findings: repeating it changes nothing
                elif act.get("during") and tries[p] > cfg["max_retries_physical"]:
                    tries[p] = cfg["max_retries"] + 1       # each retry would ask the operator for another physical action
            gained_any = gained_any or cls == "useful"
            q = (acq_by_id.get(row.get("acquisition")) or {}).get("quality")
            rec["selected"].append({"properties": m["props"], "action": m["action"]["action"], "why_selected": m["action"]["why"],
                                    "acquisition": row.get("acquisition"), "outcome": row.get("outcome"), "quality": q,
                                    "class": cls, "why_class": why})
            note("autonomous round %d: %s -> %s (%s)" % (rnd, row.get("acquisition") or "-", cls, why))
        rec["established_after"] = sorted({p for p in PROPERTY_FINDING if after[p]["state"] == "established"
                                           and before[p]["state"] != "established"})
        if budget_hit:
            rec["not_run_budget"] = len(budget_hit)
        journal["rounds"].append(rec)
        if budget_hit or len(eng.acq) - start_acq >= cfg["budget"]:
            journal["stop"] = "the loop's acquisition budget (%d) is spent" % cfg["budget"]
            break
        stall = 0 if gained_any else stall + 1
        if stall >= cfg["stall_rounds"]:
            journal["stop"] = "no new information in %d consecutive rounds" % stall
            break
    else:
        journal["stop"] = journal["stop"] or "round limit (%d) reached" % cfg["max_rounds"]
    final = property_state(eng)
    counts = {c: sum(1 for r in journal["rounds"] for s in r["selected"] if s["class"] == c) for c in CLASSES}
    counts["instrument-limited"] += sum(len(r["refused"]) for r in journal["rounds"])
    journal.update(final=final, acquisitions=len(eng.acq) - start_acq, counts=counts,
                   established_before=sorted(p for p, v in start_state.items() if v["state"] == "established"),
                   established_after=sorted(p for p, v in final.items() if v["state"] == "established"),
                   abstained=sorted({a["property"] for r in journal["rounds"] for a in r["abstained"]}))
    gained = sorted(set(journal["established_after"]) - set(journal["established_before"]))
    ev = [s["acquisition"] for r in journal["rounds"] for s in r["selected"] if s.get("acquisition")]
    eng.find("autonomous_collection", "MEASURED" if ev else "UNRESOLVED",
             "autonomous receive-only loop: %d round(s), %d acquisition(s); established %d -> %d of %d properties%s; "
             "useful %d, insufficient %d, failed %d, instrument-limited %d; stopped: %s" % (
                 len(journal["rounds"]), journal["acquisitions"], len(journal["established_before"]),
                 len(journal["established_after"]), len(PROPERTY_FINDING), " (+%s)" % ", ".join(gained) if gained else "",
                 counts["useful"], counts["insufficient"], counts["failed"], counts["instrument-limited"], journal["stop"]),
             journal, ev)
    return journal
