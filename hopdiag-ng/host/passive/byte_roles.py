"""Per-position byte roles from validated frames, derived only from observations (no protocol knowledge).

For each byte position of a frame family (frames sharing a header / identity, already check-validated):

  constant        one value in every frame
  dominant        one value in >= DOMINANT of frames; the other values are reported as
                    episodic  - the variant persists in time-contiguous runs (a state: trim, mode, flag)
                    sporadic  - isolated occurrences (rare event or residual decode error)
  state           few distinct values (<= STATE_MAX), each held in time-contiguous runs covering >= STATE_RUN_SHARE
                    of frames, none dominant (a mode / switch / trim held by the operator for a while)
  variable        none of the above (a control, counter or check byte; see q_fields / inner_check)

Motivation (2026-12-18 handoff): a tail that looked invariant in sampled frames carried two other values for
seconds at a time during control exercise. A classifier that calls such a byte 'constant' hides a state field.
"""
from collections import Counter, defaultdict

DOMINANT = 0.95
EPISODE_MIN = 3          # consecutive variant frames that make a run
GAP_FACTOR = 4.0
STATE_MAX = 4
STATE_RUN_SHARE = 0.9         # frames further apart than GAP_FACTOR x median spacing break a run


def _median(v):
    v = sorted(v)
    return v[len(v) // 2] if v else None


def classify(frames, dominant=DOMINANT, episode_min=EPISODE_MIN):
    """frames: list of (t_us, plaintext bytes) for one family. Returns {position: role dict}."""
    frames = sorted(frames, key=lambda x: x[0])
    if not frames:
        return {}
    L = min(len(p) for _, p in frames)
    gaps = [b[0] - a[0] for a, b in zip(frames, frames[1:]) if b[0] > a[0]]
    step = _median(gaps) or 1
    out = {}
    for i in range(L):
        vals = [p[i] for _, p in frames]
        c = Counter(vals)
        top, n_top = c.most_common(1)[0]
        n = len(vals)
        if len(c) == 1:
            out[i] = {"role": "constant", "value": top, "n": n}
            continue
        # runs of every value, broken by a different value or by a long time gap
        runs = defaultdict(list)
        cur, start, length, last_t = None, None, 0, None
        for (t, p) in frames:
            v = p[i]
            broken = last_t is not None and t - last_t > GAP_FACTOR * step
            if v != cur or broken:
                if cur is not None:
                    runs[cur].append((start, last_t, length))
                cur, start, length = v, t, 0
            length += 1
            last_t = t
        runs[cur].append((start, last_t, length))
        if n_top / n < dominant:
            in_runs = sum(r[2] for rs in runs.values() for r in rs if r[2] >= episode_min)
            if len(c) <= STATE_MAX and in_runs >= STATE_RUN_SHARE * n:
                out[i] = {"role": "state", "values": {"%02X" % v: c[v] for v in c}, "n": n,
                          "runs": {"%02X" % v: len(rs) for v, rs in runs.items()},
                          "longest_run_us": {"%02X" % v: max(r[1] - r[0] for r in rs) for v, rs in runs.items()}}
            else:
                out[i] = {"role": "variable", "distinct": len(c), "n": n}
            continue
        runs.pop(top, None)
        variants = {}
        for v, rs in runs.items():
            long_runs = [r for r in rs if r[2] >= episode_min]
            covered = sum(r[2] for r in long_runs)
            variants["%02X" % v] = {
                "frames": c[v], "runs": len(rs), "longest_run_frames": max(r[2] for r in rs),
                "longest_run_us": max(r[1] - r[0] for r in rs),
                "kind": "episodic" if long_runs and covered >= 0.5 * c[v] else "sporadic"}
        out[i] = {"role": "dominant", "value": top, "share": round(n_top / n, 4), "n": n, "variants": variants}
    return out


def summary(roles):
    """compact text: positions grouped by role, episodic variants named"""
    const = [i for i, r in roles.items() if r["role"] == "constant"]
    var = [i for i, r in roles.items() if r["role"] == "variable"]
    state = ["%d=%s" % (i, "/".join(r["values"])) for i, r in roles.items() if r["role"] == "state"]
    dom = []
    for i, r in roles.items():
        if r["role"] == "dominant":
            ep = [v for v, d in r["variants"].items() if d["kind"] == "episodic"]
            sp = [v for v, d in r["variants"].items() if d["kind"] == "sporadic"]
            dom.append("%d=%02X (%.1f%%; episodic %s; sporadic %s)" % (i, r["value"], 100 * r["share"], ep or "-", sp or "-"))
    return "constant %s; variable %s; state %s; dominant-with-variants %s" % (const, var, state or "none",
                                                                               dom or "none")
