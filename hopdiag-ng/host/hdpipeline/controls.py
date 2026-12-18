"""Generic control-field analysis of one packet class (protocol-independent).

Per byte position: constant, counter-like (changes on most packets), discrete (few non-adjacent values that hold for
long runs), continuous (a control: many values, long runs, a dominant rest value). For continuous bytes: observed
minimum and maximum with the longest stable run at each, rest (centre) value, and - for every discrete byte -
the range reached in each of its states, so mode-dependent limiting is detected or ruled out from the data alone.
Requested operator actions are carried separately and never merged with what the packets show."""
from __future__ import annotations

from collections import Counter


def _runs(vals, target):
    best = cur = 0
    for v in vals:
        cur = cur + 1 if v == target else 0
        best = max(best, cur)
    return best


def classify_bytes(payloads, min_plateau=3):
    n = len(payloads)
    L = min(len(p) for p in payloads)
    out = []
    for i in range(L):
        v = [p[i] for p in payloads]
        c = Counter(v)
        rate = sum(a != b for a, b in zip(v, v[1:])) / max(1, n - 1)
        vals = sorted(c)
        info = {"byte": i, "distinct": len(c), "min": vals[0], "max": vals[-1], "change_rate": round(rate, 4),
                "most_common": [[x, k] for x, k in c.most_common(4)]}
        if len(c) == 1:
            info["kind"] = "constant"
        elif rate > 0.5:
            info["kind"] = "counter_like"
        elif len(c) <= 4 and all(b - a > 1 for a, b in zip(vals, vals[1:])):
            info["kind"] = "discrete"
            info["states"] = vals
        elif vals[-1] - vals[0] <= 2:
            info["kind"] = "continuous_at_rest"          # a control that only jittered by a count or two
            info["rest"] = c.most_common(1)[0][0]
        else:
            info["kind"] = "continuous"
            rest, rest_n = c.most_common(1)[0]
            interior = vals[0] < rest < vals[-1]
            info["rest"] = rest if interior else None
            info["rest_share"] = round(rest_n / n, 3)
            info["min_plateau_run"] = _runs(v, vals[0])
            info["max_plateau_run"] = _runs(v, vals[-1])
            info["min_stable"] = info["min_plateau_run"] >= min_plateau
            info["max_stable"] = info["max_plateau_run"] >= min_plateau
            # values adjacent to the rest value with a large share = centre jitter (e.g. 7F/80)
            info["rest_neighbours"] = sorted(x for x in c if interior and abs(x - rest) == 1)
        out.append(info)
    return out


def conditional_ranges(payloads, classes, min_samples=20):
    """For each continuous byte X and discrete byte D: min, max, rest of X in each state of D."""
    out = []
    disc = [c for c in classes if c["kind"] == "discrete"]
    cont = [c for c in classes if c["kind"] == "continuous"]
    for d in disc:
        for x in cont:
            per = {}
            for s in d["states"]:
                vals = [p[x["byte"]] for p in payloads if p[d["byte"]] == s]
                if not vals:
                    continue
                c = Counter(vals)
                per[s] = {"n": len(vals), "min": min(vals), "max": max(vals), "rest": c.most_common(1)[0][0],
                          "min_run": _runs(vals, min(vals)), "max_run": _runs(vals, max(vals))}
            enough = all(v["n"] >= min_samples for v in per.values()) and len(per) == len(d["states"])
            same = len({(v["min"], v["max"]) for v in per.values()}) == 1
            reaches_global = all(v["min"] == x["min"] and v["max"] == x["max"] for v in per.values())
            gspan = x["max"] - x["min"]
            held = gspan >= 32 and all(v["min_run"] >= 3 and v["max_run"] >= 3 and v["max"] - v["min"] >= 0.5 * gspan
                                       for v in per.values())    # deliberately swept in every state
            if not enough:
                verdict = "insufficient_data"
            elif not held:
                verdict = "not_swept_in_every_state"     # a difference may be the operator's, not the transmitter's
            elif same and reaches_global:
                verdict = "range_independent_of_state"
            elif same:
                verdict = "same_partial_range_in_all_states"
            else:
                verdict = "range_differs_between_states"
            out.append({"continuous_byte": x["byte"], "discrete_byte": d["byte"], "states": d["states"],
                        "per_state": per, "verdict": verdict,
                        "note": "transmitted values only; says nothing about what the receiver does with them"})
    return out


def operator_feedback(requested: list[str], classes, cond, mapping: dict):
    """Messages for the operator. requested: operator instructions (labels); mapping: instruction -> byte, inferred
    from the packets (never assumed). Every message says whether it rests on packets (observed) or on the request."""
    msgs = []
    by = {c["byte"]: c for c in classes}
    for instr, b in mapping.items():
        c = by.get(b)
        if c is None:
            continue
        if c["kind"] == "continuous":
            msgs.append({"kind": "observed", "text": "%s (requested) -> byte %d (inferred from packets)" % (instr, b)})
            msgs.append({"kind": "observed", "text": "%s minimum captured: 0x%02X, held %d packets%s" % (
                instr, c["min"], c["min_plateau_run"], "" if c["min_stable"] else " (not held long enough: repeat)")})
            msgs.append({"kind": "observed", "text": "%s maximum captured: 0x%02X, held %d packets%s" % (
                instr, c["max"], c["max_plateau_run"], "" if c["max_stable"] else " (not held long enough: repeat)")})
            if c.get("rest") is not None and c.get("rest_share", 0) >= 0.2:
                nb = "".join("/0x%02X" % x for x in c["rest_neighbours"])
                msgs.append({"kind": "observed", "text": "%s centre confirmed: 0x%02X%s" % (instr, c["rest"], nb)})
            else:
                msgs.append({"kind": "needs_capture", "text": "%s centre not confirmed: hold the stick centred for a few seconds" % instr})
        elif c["kind"] == "discrete":
            msgs.append({"kind": "observed", "text": "%s (requested) -> byte %d: %d states detected (%s)" % (
                instr, b, len(c["states"]), ", ".join("0x%02X" % s for s in c["states"]))})
    for r in cond:
        instr = next((k for k, v in mapping.items() if v == r["continuous_byte"]), "byte %d" % r["continuous_byte"])
        mode = next((k for k, v in mapping.items() if v == r["discrete_byte"]), "byte %d" % r["discrete_byte"])
        if r["verdict"] == "range_independent_of_state":
            v0 = next(iter(r["per_state"].values()))
            msgs.append({"kind": "observed", "text": "%s range 0x%02X..0x%02X identical in all %d states of %s" % (
                instr, v0["min"], v0["max"], len(r["states"]), mode)})
        elif r["verdict"] in ("insufficient_data", "not_swept_in_every_state"):
            msgs.append({"kind": "needs_capture", "text": "%s in each state of %s: additional capture required to "
                         "distinguish mode-dependent from mode-independent range" % (instr, mode)})
        elif r["verdict"] == "same_partial_range_in_all_states":
            msgs.append({"kind": "needs_capture", "text": "%s reached only 0x%02X..0x%02X: full travel not captured, "
                         "repeat with full stick travel in each state of %s" % (
                             instr, next(iter(r["per_state"].values()))["min"], next(iter(r["per_state"].values()))["max"], mode)})
        else:
            msgs.append({"kind": "observed", "text": "%s range differs between states of %s: %s" % (
                instr, mode, ", ".join("0x%02X: 0x%02X..0x%02X" % (s, v["min"], v["max"]) for s, v in r["per_state"].items()))})
    return msgs


def unrequested_movement(classes, mapping):
    """continuous bytes that moved although no request maps to them: quality notes, not findings"""
    mapped = set(mapping.values())
    return [{"byte": c["byte"], "min": c["min"], "max": c["max"],
             "note": "moved without a matching request: operator movement or another input; not used for mapping"}
            for c in classes if c["kind"] == "continuous" and c["byte"] not in mapped]


def map_requests(requested: list[str], classes) -> dict:
    """Instruction -> byte, from the data: a stick request maps to the continuous byte with the widest span that held
    both endpoints; a mode/switch request to a discrete byte. Ambiguity -> not mapped (reported as such)."""
    m = {}
    cont = sorted((c for c in classes if c["kind"] == "continuous" and c["min_stable"] and c["max_stable"]),
                  key=lambda c: -(c["max"] - c["min"]))
    disc = [c for c in classes if c["kind"] == "discrete"]
    for r in requested:
        if r.startswith(("move_", "sweep_")) and cont:
            if len(cont) > 1 and cont[0]["max"] - cont[0]["min"] == cont[1]["max"] - cont[1]["min"]:
                continue                                  # two equally wide: ambiguous, not mapped
            m[r] = cont.pop(0)["byte"]
        elif r.startswith(("change_flight_mode", "change_rates", "switch_")) and len(disc) == 1:
            m[r] = disc[0]["byte"]
    return m
