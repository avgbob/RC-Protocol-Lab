"""Emitter / channel-role analysis from decoded observations (receive-only, deterministic).

Input: OBSERVATIONS, one per (session, channel) capture: arrival times (one instrument clock), RSSI, a content key
per valid frame (e.g. the plaintext, or its identity bytes) and the decoder's path-error count.

Everything is DERIVED from the observations; no channel, packet period or interference period is built in:

  * base interval T0 of a family on a channel (median of the short arrival intervals)
  * activity WINDOWS: runs of frames separated by gaps > GAP_FACTOR x T0; the window-start times are tested for
    periodicity over a scanned period range (Rayleigh statistic; the period is searched, never supplied); a
    significant period gives the window period, the active and silent durations (and the silent duration in T0
    slots)
  * per content family, across the channels of one session: the PRIMARY channel (strongest, fewest decoder errors)
    and, for every other channel carrying the same family:
       off_channel_copy  much weaker (>= COPY_DB) and/or gated by a periodic process the primary does not show
       hop_channel       comparable level, its own frames sparse on the family's slot grid (visited 1 in N slots)
       unresolved        neither test is decisive
  * DEVICES: families with independent clocks (different base intervals and no phase locking of one family's
    arrivals to the other's period) are separate transmitting devices; the channels where a device is primary
    are its frequency roles
  * interpretations (e.g. "the silent window may be receive-listening") are kept apart, labelled INFERRED, and
    never enter the measured fields.

Thresholds are generic statistics (Rayleigh significance, dB levels, slot fractions) stated in one place."""
from __future__ import annotations

import math
import statistics
from collections import Counter, defaultdict

GAP_FACTOR = 2.5         # a gap longer than this many base intervals ends an activity window
RAYLEIGH_Z_MIN = 12.0    # n R^2 >= 12  ->  p = exp(-z) < 1e-5 for a periodic window-start process
R_MIN = 0.6
NO_LEVEL_MIN_SPACING = 3        # channels (1 MHz steps); adjacent-channel leakage of GFSK stays within +-2
COPY_DB = 15.0           # a same-content channel this much weaker than the primary is a copy
HOP_DB = 8.0             # within this of the primary (and sparse on the slot grid) it may be a hop channel
LOCK_R = 0.5             # arrivals of family B locked to family A's base interval -> same clock


def rayleigh(times, period):
    if not times or period <= 0:
        return 0.0
    c = sum(math.cos(2 * math.pi * t / period) for t in times)
    s = sum(math.sin(2 * math.pi * t / period) for t in times)
    return math.hypot(c, s) / len(times)


def base_interval(times):
    t = sorted(times)
    iv = [b - a for a, b in zip(t, t[1:]) if b > a]
    if len(iv) < 3:
        return None
    srt = sorted(iv)
    lo = srt[: max(3, len(srt) // 2)]         # the short half: consecutive frames, not gaps
    return statistics.median(lo)


def refine_period(times, p0, rel=0.005, steps=401):
    """repeat interval of one channel's arrivals in instrument units (absorbs the emitter/instrument clock offset)"""
    if not p0 or len(times) < 6:
        return None, 0.0
    best = (0.0, p0)
    for k in range(steps):
        p = p0 * (1 - rel + 2 * rel * k / (steps - 1))
        r = rayleigh(times, p)
        if r > best[0]:
            best = (r, p)
    return best[1], best[0]


def own_period(feat):
    """the channel's own repeat period of the family: the fundamental of its arrival times between 1.5 and 50 base
    intervals (a hop channel repeats once per sequence; a copy repeats exactly like its source)"""
    if "_own" in feat:
        return feat["_own"]
    t, T0 = feat["_times"][:800], feat["T0_us"]
    r = None
    if T0 and len(t) >= 12:
        sp = scan_period(t, 0.9 * T0, 50 * T0)
        if sp and sp["R"] >= 0.5:
            # precision from ALL arrivals (phases are compared across captures minutes apart)
            p2, r2 = refine_period(feat["_times"], sp["period_us"], rel=2e-4, steps=201)
            r = (p2, r2) if r2 >= 0.5 else (sp["period_us"], sp["R"])
    if r is None:
        r = refine_period(feat["_times"], T0)
    feat["_own"] = r
    return r


def mean_phase(times, period):
    c = sum(math.cos(2 * math.pi * t / period) for t in times)
    s = sum(math.sin(2 * math.pi * t / period) for t in times)
    return (math.atan2(s, c) / (2 * math.pi)) % 1.0


def contiguous_runs(times, max_gap_us=1_000_000):
    out, cur = [], []
    for t in sorted(times):
        if cur and t - cur[-1] > max_gap_us:
            out.append(cur)
            cur = []
        cur.append(t)
    if cur:
        out.append(cur)
    return out


def scan_period(starts, lo, hi, max_grid=200_000):
    """period of a point process by maximising the Rayleigh statistic on a log grid fine enough that the phase of
    the last event slips < 1/8 cycle between grid points, then refining. A process with period P scores equally at
    P/2, P/3 ... (sub-multiples) but not at 2P: the LARGEST period scoring within 85 % of the best is the
    fundamental."""
    n = len(starts)
    if n < 6 or hi <= lo:
        return None
    ts = [float(x - starts[0]) for x in starts]
    span = max(ts[-1], 1.0)
    rel = 1.0 / (8 * span)
    # step in period dp with span/p cycles: phase slip span*dp/p^2 <= 1/8  ->  dp <= p^2 / (8 span)
    grid = []
    p = lo
    while p <= hi and len(grid) < max_grid:
        grid.append(p)
        p += max(p * p * rel, 1e-3)
    try:                                   # numpy when it is installed (faster); identical result without it
        import numpy as np
        g = np.asarray(grid)
        best = np.zeros(len(g))
        t = np.asarray(ts)
        for i in range(0, len(g), 4000):
            gg = g[i:i + 4000]
            ph = 2 * np.pi * t[None, :] / gg[:, None]
            best[i:i + 4000] = np.hypot(np.cos(ph).sum(1), np.sin(ph).sum(1)) / n
        best = best.tolist()
    except ImportError:
        tw = [2 * math.pi * x for x in ts]
        best = []
        for q in grid:
            c = s_ = 0.0
            for x in tw:
                a = x / q
                c += math.cos(a)
                s_ += math.sin(a)
            best.append(math.hypot(c, s_) / n)
    top = max(best)
    if top <= 0:
        return None
    cand = float(grid[max(i for i, b in enumerate(best) if b >= 0.85 * top)])
    r_best, p_best = rayleigh(ts, cand), cand
    for k in range(-40, 41):
        q = cand * (1 + k * 2e-4)
        r = rayleigh(ts, q)
        if r > r_best:
            r_best, p_best = r, q
    return {"period_us": p_best, "R": r_best, "z": n * r_best ** 2, "n": n}


def windows(times, T0):
    """activity windows of one channel/family (within contiguous runs)"""
    wins = []
    for run in contiguous_runs(times):
        cur = [run[0]]
        for a, b in zip(run, run[1:]):
            if b - a > GAP_FACTOR * T0:
                wins.append((cur[0], cur[-1], len(cur)))
                cur = []
            cur.append(b)
        wins.append((cur[0], cur[-1], len(cur)))
    return wins


def window_structure(times, T0):
    """periodic transmission/reception windows: period (searched), active and silent durations"""
    if not T0 or len(times) < 12:
        return None
    w = windows(times, T0)
    if len(w) < 6:
        return {"windows": len(w), "periodic": False, "note": "too few windows"}
    starts = [a for a, _, _ in w]
    # search between 3 x T0 and half the longest contiguous run
    longest = max((r[-1] - r[0] for r in contiguous_runs(times)), default=0)
    sp = None
    best = None
    for run in contiguous_runs(starts):
        if len(run) < 6:
            continue
        r = scan_period(run, 3 * T0, max(3 * T0 * 1.01, longest / 3))
        if r and (best is None or r["z"] > best["z"]):
            best = r
    sp = best
    act = [b - a + T0 for a, b, _ in w]
    gaps = [w[i + 1][0] - w[i][1] for i in range(len(w) - 1) if w[i + 1][0] > w[i][1]]
    periodic = bool(sp and sp["z"] >= RAYLEIGH_Z_MIN and sp["R"] >= R_MIN)
    out = {"windows": len(w), "periodic": periodic, "window_period": sp,
           "active_us_median": statistics.median(act), "silent_us_median": statistics.median(gaps) if gaps else None,
           "frames_per_window_median": statistics.median([k for _, _, k in w])}
    if periodic and gaps:
        out["silent_slots"] = round(statistics.median(gaps) / T0, 2)
        out["period_slots"] = round(sp["period_us"] / T0, 2)
    return out


def family_features(obs, key):
    fr = [f for f in obs["frames"] if f["key"] == key]
    t = sorted(f["t"] for f in fr)
    T0 = base_interval(t)
    rs = [f["rssi"] for f in fr if f.get("rssi") is not None]
    ve = [f.get("verr", 0) for f in fr]
    dur = obs.get("duration_s") or ((t[-1] - t[0]) / 1e6 if len(t) > 1 else 0)
    return {"channel": obs["channel"], "key": key, "valid": len(fr), "T0_us": T0,
            "rssi_median": statistics.median(rs) if rs else None,
            "zero_error_share": (sum(1 for v in ve if v == 0) / len(ve)) if ve else None,
            "rate_hz": len(fr) / dur if dur else None,
            "windows": window_structure(t, T0) if T0 else None, "_times": t}


def analyse_session(observations, min_frames=5):
    """observations of ONE session (one geometry). Returns per-family channel roles, devices and empty channels."""
    per_fam = defaultdict(list)
    empty = []
    # repeated captures of the SAME channel in one session are one observation of that channel (not two channels)
    merged = {}
    for o in observations:
        m = merged.setdefault(o["channel"], {"channel": o["channel"], "raw": 0, "duration_s": None, "frames": [],
                                             "repeats": 0})
        m["raw"] += o.get("raw", 0)
        fr = o["frames"]
        if m["frames"] and fr:
            lo, hi = min(f["t"] for f in fr), max(f["t"] for f in m["frames"])
            if lo <= hi:
                # the repeat's clock range overlaps the earlier capture (separate sessions / counter restarts): keep it
                # as a separate contiguous run instead of interleaving two unrelated time bases
                d = hi - lo + 2_000_000
                fr = [dict(f, t=f["t"] + d) for f in fr]
        m["frames"] += fr
        m["repeats"] += 1
    for m in merged.values():
        m["frames"].sort(key=lambda f: f["t"])
    observations = list(merged.values())
    for o in observations:
        keys = Counter(f["key"] for f in o["frames"])
        if not keys:
            empty.append({"channel": o["channel"], "raw": o.get("raw", 0)})
            continue
        for k, n in keys.items():
            if n >= min_frames:
                per_fam[k].append(family_features(o, k))
    fams = {}
    for k, feats in per_fam.items():
        prim = max(feats, key=lambda f: ((f["rssi_median"] if f["rssi_median"] is not None else -200),
                                         f["zero_error_share"] or 0, f["valid"]))
        P = prim
        pw = (P["windows"] or {}).get("window_period") if (P["windows"] or {}).get("periodic") else None
        roles = []
        for f in feats:
            if f is P:
                roles.append({"channel": f["channel"], "role": "primary", "label": "MEASURED"})
                continue
            d = (f["rssi_median"] - P["rssi_median"]) if f["rssi_median"] is not None and P["rssi_median"] is not None else None
            w = f["windows"] or {}
            gated = bool(w.get("periodic"))
            g_per = (w.get("window_period") or {}).get("period_us") if gated else None
            own = bool(pw and g_per and abs(g_per / pw["period_us"] - round(g_per / pw["period_us"])) < 0.02)
            # gating by an EXTERNAL process: its period is not a whole number of the channel's own frame intervals
            # (a hop channel's visits repeat with a whole number of the family's slots)
            ratio = (g_per / f["T0_us"]) if gated and f["T0_us"] else None
            external = gated and not own and ratio is not None and abs(ratio - round(ratio)) > 0.05
            # timing relation to the primary: a copy carries the SAME frames (same repeat interval, same phase on one
            # instrument clock); a hop channel carries the family at OTHER times (other phase or other interval)
            tc_p, rp = own_period(P)
            tc_f, rf = own_period(f)
            timing = None
            if tc_p and tc_f and rp >= 0.5 and rf >= 0.5:
                if abs(tc_f / tc_p - 1) < 0.005:
                    tc = (tc_p + tc_f) / 2
                    dphi = abs(mean_phase(f["_times"], tc) - mean_phase(P["_times"], tc))
                    dphi = min(dphi, 1 - dphi)
                    timing = "same_slots" if dphi < 0.08 else "other_slots"
                else:
                    timing = "other_interval"
            why = []
            if d is not None and d <= -COPY_DB:
                why.append("%.0f dB below the primary" % d)
            if external:
                why.append("reception gated by a periodic process of %.3f ms that the primary does not show"
                           % (g_per / 1000))
            if not external and tc_f and P["T0_us"]:
                rr = tc_f / P["T0_us"]
                if rr > 1.5 and abs(rr - round(rr)) > 0.05:
                    # at most one frame per gating window: the copy's own arrival interval IS the gating period
                    external, g_per = True, tc_f
                    if d is not None and d <= -COPY_DB:
                        why.append("arrivals every %.3f ms, not a whole number of the primary's %.3f ms intervals: "
                                   "reception gated by an external periodic process" % (tc_f / 1000, P["T0_us"] / 1000))
            if why or (external and d is not None and d <= -HOP_DB):
                role = "off_channel_copy"
            elif d is not None and d > -HOP_DB and timing in ("other_slots", "other_interval"):
                role = "hop_channel"
                why.append("level within %.0f dB of the primary, frames at %s" % (
                    abs(d), "other times on the same slot grid" if timing == "other_slots" else "another repeat interval"))
            elif d is None and timing in ("other_slots", "other_interval") and \
                    min(abs(f["channel"] - g["channel"]) for g in feats if g is not f) >= NO_LEVEL_MIN_SPACING:
                # an instrument without a level (nRF24: RPD only) cannot tell a copy from a hop channel by level. A
                # channel at least NO_LEVEL_MIN_SPACING channels from every other channel carrying the family, with the
                # family's frames at other times, is not adjacent-channel leakage: a hop channel, by inference only
                role = "hop_channel"
                why.append("no level from this instrument; frames at %s, and %d or more channels from every other "
                           "channel carrying them (not adjacent-channel leakage)" % (
                               "other times on the same slot grid" if timing == "other_slots" else "another repeat interval",
                               NO_LEVEL_MIN_SPACING))
                roles.append({"channel": f["channel"], "role": role, "delta_db": None, "gating_period_us": None,
                              "why": "; ".join(why), "label": "INFERRED"})
                continue
            else:
                role = "unresolved"
                why.append("level %s dB, not gated, timing %s" % (None if d is None else round(d, 1), timing))
            roles.append({"channel": f["channel"], "role": role, "delta_db": None if d is None else round(d, 1),
                          "gating_period_us": round(g_per, 1) if g_per else None, "why": "; ".join(why),
                          "label": "MEASURED" if role != "unresolved" else "UNRESOLVED"})
        hops = [r["channel"] for r in roles if r["role"] == "hop_channel"]
        if hops:
            for r in roles:
                if r["role"] == "primary":
                    r["role"] = "hop_channel"
                    r["why"] = "strongest member of a hopping set"
        fams[k] = {"key": k, "primary": P["channel"], "T0_us": P["T0_us"], "rssi": P["rssi_median"],
                   "windows": {kk: vv for kk, vv in (P["windows"] or {}).items()}, "roles": roles,
                   "_times": P["_times"]}
    devices = group_devices(fams)
    for f in fams.values():
        f.pop("_times", None)
    return {"families": fams, "devices": devices, "empty_channels": empty}


def group_devices(fams):
    """families sharing a clock (one's arrivals phase-locked to the other's base interval) belong to one device;
    otherwise separate devices"""
    keys = list(fams)
    parent = {k: k for k in keys}

    def root(k):
        while parent[k] != k:
            k = parent[k]
        return k
    links = []
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            A, B = fams[a], fams[b]
            if not A["T0_us"] or not B["T0_us"]:
                continue
            same_T = abs(A["T0_us"] / B["T0_us"] - 1) < 0.01
            ta, tb = A["_times"], B["_times"]
            ov = max(0, min(ta[-1], tb[-1]) - max(ta[0], tb[0])) / max(1, min(ta[-1] - ta[0], tb[-1] - tb[0]))
            if ov < 0.1:
                # one family follows the other (a state change): phase locking cannot be tested; the same base
                # interval is the evidence (DERIVED), different intervals mean different emitters or modes (UNRESOLVED)
                links.append({"a": a, "b": b, "same_base_interval": same_T, "sequential": True, "overlap": round(ov, 3),
                              "same_clock": same_T, "basis": "sequential families, same base interval" if same_T else
                              "sequential families, different base intervals (not decidable)"})
                if same_T:
                    parent[root(a)] = root(b)
                continue
            # concurrent: B's arrivals on A's slot grid (period refined on A's own arrivals)
            pa, _ = refine_period(ta, A["T0_us"])
            pb, _ = refine_period(tb, B["T0_us"])
            win = [t for t in tb if ta[0] <= t <= ta[-1]][:400]
            rab = rayleigh(win, pa) if len(win) >= 20 and pa else None
            win2 = [t for t in ta if tb[0] <= t <= tb[-1]][:400]
            rba = rayleigh(win2, pb) if len(win2) >= 20 and pb else None
            locked = same_T and ((rab or 0) >= LOCK_R or (rba or 0) >= LOCK_R)
            links.append({"a": a, "b": b, "same_base_interval": same_T, "sequential": False, "overlap": round(ov, 3),
                          "R_b_on_a": rab, "R_a_on_b": rba, "same_clock": locked})
            if locked:
                parent[root(a)] = root(b)
    groups = defaultdict(list)
    for k in keys:
        groups[root(k)].append(k)
    dev = []
    for i, (r, ks) in enumerate(sorted(groups.items(), key=lambda kv: -max(fams[k]["rssi"] or -200 for k in kv[1]))):
        prim = sorted({fams[k]["primary"] for k in ks})
        dev.append({"device": "D%d" % (i + 1), "families": ks,
                    "primary_channels": prim,
                    "base_intervals_us": [round(fams[k]["T0_us"], 1) for k in ks if fams[k]["T0_us"]],
                    "label": "MEASURED"})
    return {"devices": dev, "pairwise": links}


def interpretations(result):
    """hypotheses that go beyond the measurement, kept separate and labelled INFERRED"""
    hyp = []
    for k, f in result["families"].items():
        w = f.get("windows") or {}
        if w.get("periodic") and w.get("silent_us_median"):
            hyp.append({"family": k, "label": "INFERRED",
                        "statement": "the emitter of this family is silent %.1f ms of every %.3f ms window period; "
                                     "the silence may be time spent receiving (listening) or on another channel -- "
                                     "not observed directly" % (w["silent_us_median"] / 1000,
                                                               w["window_period"]["period_us"] / 1000)})
    return hyp
