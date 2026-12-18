"""Transmitter-agnostic blind discovery with unmodified mpm-v2 bench instruments (receive-only).

Nothing about the target is supplied: no manufacturer, chip, protocol family, address, bit rate, packet length or
channels. Every acquisition and its outcome, including refusals by the device, failed configurations, energy-only
channels and captures without structure, is recorded.

Stages
  S1 survey      rssiscan, transmitter off then on (Raphael's Sanwa method)            FREQUENCY DETECTION (energy)
  S2 traces      rssitrace on each candidate: bursts, levels, intervals                 MEASURED energy timing
  S3 bandwidth   narrow-filter rssiscan on a 250 kHz grid around the strongest channel MEASURED (coarse)
  S4 PHY search  raw capture after a preamble-type sync word at each candidate bit rate, chosen one at a time by an
                 information-gain planner over bit-rate hypotheses (prior from burst airtime and bandwidth)
  S5 framing     host-side: constant bits (sync / address candidates), spreading test, CRC search with
                 false-positive control; the XN297 family test is one hypothesis among others
  S6 membership  the configuration that worked, on every energy candidate (several instruments in parallel)
  S7 timing      repeat period and channel order from decoded frames and, independently, from energy bursts
  S8 fields      per-byte behaviour of CRC-validated frames
  S9 next        what to acquire next (planner) and which capabilities are missing
"""
from __future__ import annotations

import math
import statistics
import threading
import time
from collections import Counter, defaultdict

import analysis as an

try:                                   # family test for XN297 links (scrambled: invisible to the generic CRC search)
    import xn297_discovery as xd
except Exception:                      # pragma: no cover
    xd = None

# bit-rate hypotheses the bench can demodulate (2-GFSK/2-FSK). Deviation for custom PHYs: modulation index 0.5.
RATES = [
    {"id": "2M", "rate": 2_000_000, "phy": ["preset nrf2mble"], "alt_phy": ["preset nrf2m"]},
    {"id": "1M", "rate": 1_000_000, "phy": ["preset nrf1m"]},
    {"id": "500k", "rate": 500_000, "phy": ["preset nrf1m", "phy 500000 250000 97"]},
    {"id": "250k", "rate": 250_000, "phy": ["preset nrf250k"]},
    {"id": "125k", "rate": 125_000, "phy": ["preset nrf1m", "phy 125000 62500 89"]},
    {"id": "50k", "rate": 50_000, "phy": ["preset nrf1m", "phy 50000 25000 85"]},
    {"id": "31k", "rate": 31_250, "phy": ["preset nrf1m", "phy 31250 20000 85"]},
]
OTHER = "outside_tested_phys"     # DSSS without preamble, OOK/ASK, rates or modulations not in the list, ...
SYNCS = {"pre16": "sync aaaa 5555", "pre8": "sync aa 55"}
PLAN_1M = "chplan 2400000000 1000000"
WRAP = 1 << 32


class Unwrap:
    """device microsecond counters (32 bit) -> monotonic per instrument"""

    def __init__(self):
        self.base, self.last = 0, None

    def __call__(self, t):
        if self.last is not None and t + self.base < self.last - WRAP // 2:
            self.base += WRAP
        v = t + self.base
        self.last = max(self.last or v, v)
        return v


# ----------------------------------------------------------------------------- planner
class RatePlanner:
    """Deterministic: picks the acquisition with the largest expected information gain (bits) per second about the
    bit-rate hypotheses, updates the posterior with each outcome. Likelihoods are stated, not learned:
      pre16 at rate r positive: 0.80 if the link is at r (needs >= 2 preamble bytes), 0.02 otherwise
      pre8  at rate r positive: 0.90 if at r (1 byte preamble suffices; more noise captures), 0.03 otherwise
      xn297 at r (1M, 250k):    0.30 if at r (share of such links using XN297 framing, assumed), 0.005 otherwise
    Repeated or related tests are treated as independent (an approximation, stated in the report)."""

    LIK = {"pre16": (0.80, 0.02), "pre8": (0.90, 0.03), "xn297": (0.30, 0.005)}
    COST = {"pre16": 1.0, "pre8": 1.3, "xn297": 1.0}

    def __init__(self, prior, other=0.15, max_tries=1):
        z = sum(prior.values()) or 1.0
        self.post = {k: (1 - other) * v / z for k, v in prior.items()}
        self.post[OTHER] = other
        self.tries = Counter()
        self.max_tries = max_tries
        self.unavailable = set()
        self.history = []

    @staticmethod
    def _H(p):
        return -sum(x * math.log2(x) for x in p.values() if x > 0)

    def _lik(self, test, h):
        kind, r = test
        hit, fa = self.LIK[kind]
        return hit if h == r else fa

    def _update(self, test, positive):
        new = {h: p * (self._lik(test, h) if positive else 1 - self._lik(test, h)) for h, p in self.post.items()}
        z = sum(new.values()) or 1.0
        return {h: v / z for h, v in new.items()}

    def candidates(self):
        out = []
        for r in RATES:
            for kind in ("pre16", "pre8") + (("xn297",) if r["id"] in ("1M", "250k") else ()):
                t = (kind, r["id"])
                if self.tries[t] >= self.max_tries or t in self.unavailable:
                    continue
                pp = sum(p * self._lik(t, h) for h, p in self.post.items())
                ig = self._H(self.post) - (pp * self._H(self._update(t, True)) + (1 - pp) * self._H(self._update(t, False)))
                out.append({"test": t, "p_positive": round(pp, 4), "info_bits": round(ig, 4),
                            "per_cost": round(ig / self.COST[kind], 4)})
        out.sort(key=lambda c: (-c["per_cost"], c["test"][1], c["test"][0]))
        return out

    def choose(self, min_bits=0.02):
        c = self.candidates()
        return c[0] if c and c[0]["info_bits"] >= min_bits else None

    def observe(self, test, positive, note=""):
        self.tries[test] += 1
        self.post = self._update(test, positive)
        self.history.append({"test": test, "positive": positive, "note": note,
                             "posterior": {k: round(v, 4) for k, v in self.post.items()}})

    def coverage_next(self):
        """Before concluding 'not demodulated': every bench rate gets at least one permissive test (1-byte preamble
        sync), highest posterior first. The information threshold can go quiet while rates remain untested (forensic
        finding: 250 kbit/s was never tried in the transmitter-only state)."""
        rest = [r["id"] for r in RATES if self.tries[("pre8", r["id"])] == 0 and ("pre8", r["id"]) not in self.unavailable]
        if not rest:
            return None
        rid = max(rest, key=lambda x: self.post.get(x, 0))
        return {"test": ("pre8", rid), "p_positive": None, "info_bits": None, "per_cost": None,
                "reason": "coverage sweep (planner below its information threshold)"}

    def refused(self, test, why):
        self.unavailable.add(test)
        self.history.append({"test": test, "positive": None, "note": "not executed: " + why})

    def uncertainty(self):
        top = sorted(self.post.items(), key=lambda kv: -kv[1])[:3]
        return {"entropy_bits": round(self._H(self.post), 2), "top": [(k, round(v, 3)) for k, v in top]}


MIN_BURST_US = 40          # rssitrace samples every ~13 us: shorter 'bursts' are 1..3 samples (spikes / fragments)


def length_classes(lengths, tol=0.03, min_us=MIN_BURST_US):
    """burst-length classes: lengths within +-tol of a class centre, credible lengths only, largest class first"""
    ls = sorted(l for l in lengths if l >= min_us)
    cls = []
    for l in ls:
        if cls and l <= cls[-1]["centre"] * (1 + tol) + 2:
            c = cls[-1]
            c["n"] += 1
            c["sum"] += l
            c["centre"] = c["sum"] / c["n"]
        else:
            cls.append({"centre": float(l), "n": 1, "sum": float(l)})
    tot = len(ls) or 1
    return [{"length_us": round(c["centre"], 1), "count": c["n"], "share": round(c["n"] / tot, 3)}
            for c in sorted(cls, key=lambda c: -c["n"])]


def airtime_prior(bursts, bw_mhz=None):
    """Weight of each bit rate from burst-length CLASSES of the channel under test (each class weighted by its
    share; RC packets ~6..60 bytes on air) and, when measured, the occupied bandwidth (GFSK ~1.5 x rate + filter /
    grid resolution). Accepts a number (one length) or a list of classes. Never zero (floor 0.02).
    On hardware the median across ALL candidate channels (mostly Wi-Fi spikes of 0..86 us) outvoted the real
    channel's 1250 us bursts and gave 250 kbit/s a zero prior, so it was never tested (forensic finding)."""
    if isinstance(bursts, (int, float)):
        classes = [{"length_us": float(bursts), "share": 1.0}] if bursts else []
    else:
        classes = [c for c in (bursts or []) if c.get("share", 0) >= 0.1]
    pri = {}
    for r in RATES:
        w = 1.0
        if classes:
            w = 0.0
            for c in classes:
                nbytes = c["length_us"] * r["rate"] / 8e6
                w = max(w, c.get("share", 1.0) ** 0.5 *
                        math.exp(-(math.log(max(nbytes, 0.1) / 20.0)) ** 2 / (2 * 0.9 ** 2)))
            w = max(0.02, w)
        if bw_mhz is not None:
            exp = 1.5 * r["rate"] / 1e6 + 0.4
            sd = max(0.35, 0.3 * exp)
            w *= max(0.02, math.exp(-((bw_mhz - exp) / sd) ** 2 / 2))
        pri[r["id"]] = w
    if sum(pri.values()) == 0:
        pri = {r["id"]: 1.0 for r in RATES}
    return pri


# ----------------------------------------------------------------------------- helpers (pure)
def ranked_channels(off, on, min_rise_db=6, min_gain=0.005):
    out = []
    lvl = {c: v["max"] for c, v in on.items()}
    for c, v in on.items():
        o = off.get(c, {"busy": 0.0, "max": -110})
        rise, gain = v["max"] - o["max"], v["busy"] - o["busy"]
        if not (rise >= min_rise_db or (gain >= min_gain and v["max"] <= -100)):
            continue
        if not all(lvl[c] >= lvl.get(c + d, -127) for d in (-2, -1, 1, 2)):
            continue
        out.append({"channel": c, "rise_db": rise, "busy_gain": round(gain, 4), "busy_off": o["busy"],
                    "max_on": v["max"], "quiet_when_off": o["busy"] <= 0.01})
    # a signal wider than the 1 MHz grid gives a plateau of equal local maxima: keep its centre, list the rest
    out.sort(key=lambda x: x["channel"])
    merged, i = [], 0
    while i < len(out):
        j = i
        while j + 1 < len(out) and out[j + 1]["channel"] - out[j]["channel"] <= 2 and \
                abs(out[j + 1]["max_on"] - out[i]["max_on"]) <= 3:
            j += 1
        grp = out[i:j + 1]
        c = dict(grp[len(grp) // 2])
        c["plateau"] = [g["channel"] for g in grp] if len(grp) > 1 else None
        merged.append(c)
        i = j + 1
    merged.sort(key=lambda x: (not x["quiet_when_off"], -x["rise_db"], -x["busy_gain"], x["channel"]))
    return merged


def parse_rssiscan(lines):
    res = {}
    for l in lines:
        p = l.split()
        if len(p) >= 4 and p[0] == "@rssi":
            kv = dict(x.split("=", 1) for x in p[3:] if "=" in x)
            b = kv.get("busy", "0/0").split("/")
            if int(b[1]):
                res[int(p[1])] = {"busy": int(b[0]) / int(b[1]), "max": int(kv.get("max", -110))}
    return res


def parse_bursts(lines):
    out = []
    for l in lines:
        p = l.split()
        if len(p) >= 3 and p[0] == "@burst":
            kv = dict(x.split("=", 1) for x in p[3:] if "=" in x)
            out.append((int(p[1]), int(p[2]), int(kv.get("max", -127))))
    return out


def split_levels(bursts):
    """primary transmitter bursts vs a weaker population (e.g. replies from a receiver): split at the largest gap
    in burst levels if it is >= 10 dB"""
    if not bursts:
        return [], []
    lv = sorted({b[2] for b in bursts})
    gaps = [(b - a, b) for a, b in zip(lv, lv[1:])]
    if gaps and max(gaps)[0] >= 10:
        thr = max(gaps)[1]
        return [b for b in bursts if b[2] >= thr], [b for b in bursts if b[2] < thr]
    return bursts, []


def order_from_phases(per_ch_times, T, se_T, label_basis):
    """Channel order from the phase of each channel's dwells modulo the repeat period T, all times on ONE clock.
    Phase uncertainty grows with the time elapsed since the reference: n_tours x se_T, plus the phase scatter.
    The order is INFERRED only if every adjacent pair of phases is separated by more than 3 sigma of both; never
    'discovered': no instrument observed two channels at once."""
    if not per_ch_times or len(per_ch_times) < 2 or not T:
        return {"label": "UNRESOLVED", "reason": "fewer than two channels with timing, or no period"}
    t_ref = min(min(v) for v in per_ch_times.values() if v)
    ph, sig = {}, {}
    for ch, ts in per_ch_times.items():
        if not ts:
            continue
        ts = sorted(ts)
        starts = [ts[0]] + [b for a, b in zip(ts, ts[1:]) if b - a > 0.5 * T]
        vals = [((x - t_ref) % T) for x in starts[:60]]
        # circular median around the first value
        c0 = vals[0]
        rel = sorted(((v - c0 + T / 2) % T) - T / 2 for v in vals)
        med = (c0 + rel[len(rel) // 2]) % T
        mad = statistics.median(abs(r - rel[len(rel) // 2]) for r in rel) if len(rel) > 1 else 0.0
        n_tours = (statistics.median(starts) - t_ref) / T
        ph[ch] = med
        sig[ch] = (n_tours * se_T) + 1.4826 * mad
    seq = sorted(ph, key=lambda c: ph[c])
    gaps = []
    for a, b in zip(seq, seq[1:] + seq[:1]):
        d = (ph[b] - ph[a]) % T
        gaps.append({"from": a, "to": b, "gap_us": round(d, 1), "sigma_us": round(max(sig[a], sig[b]), 1)})
    ok = all(g["gap_us"] > 3 * g["sigma_us"] for g in gaps)
    return {"label": ("INFERRED (%s, one instrument clock; channels were not observed simultaneously)" % label_basis)
            if ok else "UNRESOLVED (phase uncertainty too large: %s)" % label_basis,
            "order_cyclic": seq if ok else None, "phase_us": {c: round(ph[c], 1) for c in seq},
            "phase_sigma_us": {c: round(sig[c], 1) for c in seq}, "adjacent_gaps": gaps,
            "period_us": round(T, 3), "period_se_us": round(se_T, 3)}


def combine_periods(ests):
    ests = [e for e in ests if e]
    if not ests:
        return None
    # channels may report multiples of the tour (missed dwells): use the smallest, divide the others
    base = min(e["period_us"] for e in ests)
    w = []
    for e in ests:
        k = round(e["period_us"] / base)
        if k >= 1 and abs(e["period_us"] / k - base) < 0.03 * base:
            se = max(e["se_us"], 0.05) / k
            w.append((e["period_us"] / k, se))
    if not w:
        return None
    iw = [1 / s ** 2 for _, s in w]
    m = sum(v * x for (v, _), x in zip(w, iw)) / sum(iw)
    return {"period_us": m, "se_us": (1 / sum(iw)) ** 0.5, "channels": len(w)}


TRACE_DBM, SURVEY_DBM = -70, -85


def rssi_profile(caps, structured):
    """RSSI the device reported for structured captures vs the rest, checked against the energy thresholds the
    survey (-85 dBm busy) and the burst traces (-70 dBm) use: a structured packet weaker than a threshold means that
    energy stage could not have seen it"""
    sid = {id(c) for c in structured}
    a = sorted(c["rssi"] for c in caps if "data" in c and id(c) in sid and c.get("rssi") is not None)
    b = sorted(c["rssi"] for c in caps if "data" in c and id(c) not in sid and c.get("rssi") is not None)
    q = lambda v, f: v[min(len(v) - 1, int(f * len(v)))] if v else None
    out = {"structured": {"n": len(a), "min": q(a, 0), "p10": q(a, 0.1), "median": q(a, 0.5)},
           "other": {"n": len(b), "median": q(b, 0.5), "p90": q(b, 0.9)}}
    flags = []
    if a and q(a, 0.1) < TRACE_DBM:
        flags.append("10 %% of structured packets are below the burst-trace threshold (%d dBm): traces under-count" % TRACE_DBM)
    if a and q(a, 0.1) < SURVEY_DBM:
        flags.append("structured packets below the survey threshold (%d dBm): the survey can miss such channels" % SURVEY_DBM)
    if a and b and q(b, 0.9) >= q(a, 0.1):
        flags.append("unstructured captures as strong as structured ones: RSSI alone cannot separate them")
    out["flags"] = flags
    return out


def frame_estimate(classes, median_all, rate, const_bits, cap_bits):
    """Frame length from the LONGEST credible burst class (share >= 10 %) at this rate, and what can be concluded
    about 'identical frames'. Forensic finding: '42 constant bits of about 36 on air' came from a median over noise
    bursts; a constant run longer than the estimate means the estimate is wrong, never that frames are identical,
    and a capture shorter than the frame cannot show that frames are identical either."""
    longest = max((c["length_us"] for c in classes if c.get("share", 0) >= 0.1), default=None)
    burst = longest or median_all
    out = {"airtime_basis": {"burst_class_us": burst, "classes": classes[:4]}, "captured_bits_per_frame": cap_bits,
           "verdict": "unknown", "estimated_frame_bits_from_airtime": None}
    if not burst:
        return out
    est = round(burst * rate / 1e6 - 8)                       # minus about one preamble byte
    out["estimated_frame_bits_from_airtime"] = est
    if const_bits > est:
        out["airtime_inconsistent"] = ("%d constant bits exceed the %d-bit estimate from a %s us burst class: the burst "
                                       "classes do not describe this frame" % (const_bits, est, burst))
        out["verdict"] = "inconsistent"
    elif cap_bits and cap_bits < est:
        out["capture_shorter_than_frame"] = ("captured %d bits per frame of about %d: frames that look identical may "
                                             "differ after the capture" % (cap_bits, est))
        out["verdict"] = "capture_too_short"
    elif const_bits >= 0.8 * est:
        out["verdict"] = "identical"
    else:
        out["verdict"] = "varying"
    return out


def off_channel_duplicates(per_channel, members, min_db=15):
    """A member whose robust family consensus equals the strongest member's but which is >= min_db weaker is an
    off-channel duplicate candidate (receiver spurious response or transmitter spur), not an independent hop channel
    unless a simultaneous observation shows it filling the strongest channel's gaps."""
    sus = {}
    if len(members) < 2:
        return sus
    top = max(members, key=lambda c: (per_channel[c].get("family_rssi_median") or -127))
    for c in members:
        if c == top:
            continue
        d = (per_channel[top].get("family_rssi_median") or -127) - (per_channel[c].get("family_rssi_median") or -127)
        a_, b_ = per_channel[c].get("_consensus"), per_channel[top].get("_consensus")
        n_ = min(len(a_ or ""), len(b_ or ""))
        same = bool(a_ and b_ and n_ >= 6 and a_[:n_] == b_[:n_])          # compared over the common length
        if d >= min_db and same:
            sus[c] = {"strongest_member": top, "db_weaker": d, "identical_content": True,
                      "conclusion": "UNRESOLVED: same content, >= %d dB weaker - leakage / spurious reception OR a "
                                    "weaker hop channel (a hop channel carries the same packets); not counted as a "
                                    "confirmed hop channel until simultaneous timing evidence (channel_confidence)" % min_db}
    return sus


def consensus_hex(vecs, max_dist=0.2):
    """robust per-bit consensus of aligned family frames (outliers > max_dist away dropped), as hex; None if < 5"""
    if len(vecs) < 5:
        return None
    L = min(len(v) for v in vecs)
    maj = [1 if 2 * sum(v[i] for v in vecs) >= len(vecs) else 0 for i in range(L)]
    keep = [v for v in vecs if sum(v[i] != maj[i] for i in range(L)) <= max_dist * L]
    if len(keep) < 5:
        return None
    return an.bits_hex([1 if 2 * sum(v[i] for v in keep) >= len(keep) else 0 for i in range(L)])


def prune_leakage(confirmed, per_channel, min_db=5.0):
    """A strong signal leaks into the adjacent 1 MHz channels; when a survey dwell missed the real channel, the
    neighbour can look like a member. A confirmed channel is set aside as leakage when an adjacent confirmed channel
    is >= min_db stronger with the same repeat period (energy evidence only; listed, not deleted)."""
    leak = {}
    for c in confirmed:
        pc = per_channel.get(c, {})
        for d in (-1, 1):
            n = c + d
            if n not in confirmed:
                continue
            pn = per_channel.get(n, {})
            lc, ln = pc.get("level_dbm_median"), pn.get("level_dbm_median")
            tc, tn = (pc.get("repeat") or {}).get("period_us"), (pn.get("repeat") or {}).get("period_us")
            if lc is not None and ln is not None and ln - lc >= min_db and tc and tn and abs(tc - tn) < 0.01 * tn:
                leak[c] = {"neighbour": n, "level_db_below": ln - lc}
    return [c for c in confirmed if c not in leak], leak


# ----------------------------------------------------------------------------- session
class BlindSession:
    def __init__(self, instruments, operator, progress=print, budget_s=600.0, prior_state=None, shared=None,
                 state="single", off_baseline=None, prior_hint=None):
        self.state = state
        self.off_baseline = off_baseline          # transmitter-off survey taken earlier in the same session
        self.prior_hint = prior_hint              # this engine's own posterior from an earlier state (never manual data)
        self.power_on_t = None
        self.shared = shared
        self.inst = instruments
        self.op = operator
        self.progress_cb = progress
        self.budget = budget_s
        self.prior_state = prior_state
        self.r = {"format": "hdng-blind/1", "supplied": "nothing (no manufacturer, model, chip, protocol, address, rate, "
                  "length or channels)", "acquisitions": [], "stages": {}, "progress": []}
        self.lines = {}             # acquisition id -> verbatim lines
        self.unwrap = {i.id: Unwrap() for i in instruments}
        self.refused = {}           # PHY settings the instrument refused in this session (not retried)
        if shared is not None:
            self.refused = shared.setdefault("refused", {})      # one acquisition numbering, transcript and clock across the states of a run
            self.r["acquisitions"] = shared["acq"]
            self.r["progress"] = shared["progress"]
            self.lines = shared["lines"]
            self.unwrap = shared["unwrap"]
            self.t0 = shared["t0"]
        self.valid_frames = 0
        self.planner = None

    # -- infrastructure
    def progress(self, stage, msg, **kw):
        el = round(time.monotonic() - self.t0, 1)
        rec = {"t_s": el, "state": self.state, "stage": stage, "msg": msg, "valid_frames": self.valid_frames,
               "acquisitions": len(self.r["acquisitions"])}
        if self.planner:
            rec["uncertainty"] = self.planner.uncertainty()
        rec.update(kw)
        self.r["progress"].append(rec)
        self.progress_cb(rec)

    def acquire(self, inst, stage, setup, seconds, until=None, purpose=""):
        """Runs one passive acquisition. Every outcome, including device refusals, is recorded with the device's own
        replies to each command and an `info` readback of the configuration actually applied (taken after the setup,
        before the capture starts)."""
        aid = "A%03d" % (len(self.r["acquisitions"]) + 1)
        rec = {"id": aid, "state": self.state, "stage": stage, "instrument": inst.id, "setup": list(setup),
               "purpose": purpose, "start_s": round(time.monotonic() - self.t0, 2), "replies": []}
        lines, resp = [], None
        try:
            try:
                inst.cmd("stop")
            except Exception:
                pass
            time.sleep(0.05)
            while True:
                try:
                    inst.b.events.get_nowait()
                except Exception:
                    break
            inst.mark("blind %s %s %s %s" % (aid, self.state, stage, purpose))
            for l in setup[:-1]:
                rec["failed_command"] = l
                rec["replies"].append([l, inst.cmd(l)])
            rec["failed_command"] = "info"
            rec["readback"] = inst.cmd("info")
            rec["failed_command"] = setup[-1]
            resp = inst.cmd(setup[-1])
            rec["replies"].append([setup[-1], resp])
            rec.pop("failed_command")
            inst.setup = list(setup)                   # re-applied by the adapter after a device reset
            for ev in inst.events(seconds):
                lines.append(ev.line)
                if until and ev.line.startswith(until):
                    break
            rec["outcome"] = "completed"
        except Exception as e:                        # the device refused a command, or the link failed
            msg = str(e)
            rec["outcome"] = "device_error"
            rec["error"] = msg
            rec["error_class"] = ("INSTRUMENT LINK (no answer / port)" if ("no answer" in msg or "Serial" in msg or
                                                                            "could not" in msg.lower()) else
                                  "INSTRUMENT LIMITATION (the device refused this setting)")
        finally:
            try:
                inst.cmd("stop")
            except Exception:
                pass
        rec.update(response=resp, lines=len(lines), duration_s=round(time.monotonic() - self.t0 - rec["start_s"], 2),
                   resets=sum(1 for l in lines if l.startswith("!reset") or "bench ready" in l))
        if self.power_on_t is not None:
            rec["s_since_operator_power_event"] = round(time.monotonic() - self.power_on_t, 2)
        self.lines[aid] = lines
        self.r["acquisitions"].append(rec)
        return aid, lines, resp, rec

    def over_budget(self):
        return time.monotonic() - self.t0 > self.budget

    # -- S1
    def s1_survey(self):
        i = self.inst[0]
        scan = ["preset nrf1m", PLAN_1M, "rssiscan 0 83 150 85"]
        if self.off_baseline is None:
            self.op("Switch the transmitter OFF (leave everything else as it is). The band is surveyed without it.")
            _, l_off, _, _ = self.acquire(i, "S1", scan, 60, "@end rssiscan", "survey, transmitter off")
            off = parse_rssiscan(l_off)
            self.op("Switch the transmitter ON and leave it in the state you want to study. Do not touch the controls.")
        else:
            off = self.off_baseline
        _, l_on, _, _ = self.acquire(i, "S1", scan, 60, "@end rssiscan", "survey, %s" % self.state)
        on = parse_rssiscan(l_on)
        cands = ranked_channels(off, on)
        self.r["stages"]["S1_survey"] = {"label": "FREQUENCY DETECTION (energy only; not packets)", "off": off, "on": on,
                                         "candidates": cands, "channels_scanned": len(on), "grid": "1 MHz, 2400-2483 MHz"}
        self.progress("S1 survey", "%d channels rose with the transmitter on" % len(cands),
                      candidates=[c["channel"] for c in cands])
        return cands

    # -- S2
    def s2_traces(self, cands, ms=1300):
        out, abs_times = {}, {}
        for k, c in enumerate(cands[:32]):
            ch = c["channel"]
            aid, lines, resp, _ = self.acquire(self.inst[0], "S2", ["preset nrf1m", PLAN_1M, "ch %d" % ch,
                                                                     "rssitrace %d 70" % ms], 10, "@end rssitrace",
                                               "energy bursts ch %d" % ch)
            b = parse_bursts(lines)
            prim, weak = split_levels(b)
            t0 = None
            if resp:
                kv = dict(x.split("=", 1) for x in resp.split() if "=" in x)
                t0 = int(kv["t0"]) if "t0" in kv else None
            info = {"acquisition": aid, "bursts": len(b), "primary": len(prim), "weaker": len(weak)}
            cred = [x for x in prim if x[1] >= MIN_BURST_US]
            info["credible"] = len(cred)
            if len(cred) >= 3:
                prim = cred
                lens = [x[1] for x in prim]
                cls = length_classes(lens)
                info.update(length_us_median=statistics.median(lens),
                            length_us_values=Counter(lens).most_common(4), length_classes=cls[:5],
                            level_dbm_median=statistics.median(x[2] for x in prim))
                if t0 is not None:
                    u = self.unwrap[self.inst[0].id](t0)
                    abs_times[ch] = [u + x[0] for x in prim]
                    pe = an.period_estimate(abs_times[ch])
                    info["repeat"] = pe
            if weak and prim:
                dl = []
                for w in weak:
                    before = [p for p in prim if p[0] < w[0]]
                    if before:
                        dl.append(w[0] - before[-1][0])
                if dl:
                    info["weaker_bursts"] = {"count": len(weak), "level_dbm_median": statistics.median(x[2] for x in weak),
                                             "delay_after_primary_us_median": statistics.median(dl),
                                             "note": "a second, weaker emitter answering on the same channel (e.g. a "
                                                     "receiver's replies) is one explanation; not decoded"}
            out[ch] = info
            self.progress("S2 traces", "ch %d: %d bursts (%d primary)" % (ch, len(b), len(prim)),
                          traced=k + 1, of=min(32, len(cands)))
        def credible(v):
            # repeated bursts of a consistent length (a dominant class) or a measurable repeat period; random spikes of
            # Wi-Fi / noise (0..86 us, all lengths) are not a transmitter (forensic finding: 8 of 9 'confirmed'
            # channels in the first hardware run were such noise)
            cls = v.get("length_classes") or []
            return v.get("credible", 0) >= 3 and ((cls and cls[0]["share"] >= 0.25 and cls[0]["count"] >= 3)
                                                  or (v.get("repeat") and v["repeat"].get("n", 0) >= 5))
        confirmed = [c["channel"] for c in cands[:32] if credible(out.get(c["channel"], {}))]
        confirmed, leak = prune_leakage(confirmed, out)
        energy_only = [c["channel"] for c in cands if c["channel"] not in confirmed]
        allb = [x for ch in confirmed for x in [out[ch].get("length_us_median")] if x]
        lens_all = sorted(l for ch in confirmed for l, n in out[ch].get("length_us_values", []) for _ in range(n))
        per = combine_periods([out[ch].get("repeat") for ch in confirmed])
        st = {"label": "MEASURED (energy bursts, not packets)", "per_channel": out, "confirmed": confirmed,
              "energy_only_not_confirmed": energy_only, "burst_us_median_all": statistics.median(allb) if allb else None,
              "burst_us_p90_all": lens_all[int(0.9 * (len(lens_all) - 1))] if lens_all else None,
              "repeat_period_energy": per, "adjacent_leakage_set_aside": leak}
        if per and len(confirmed) >= 2:
            st["order_energy"] = order_from_phases({c: abs_times.get(c, []) for c in confirmed}, per["period_us"],
                                                   per["se_us"], "energy bursts")
        self.r["stages"]["S2_traces"] = st
        self._energy_times = abs_times
        return confirmed

    def s1b_resurvey(self, confirmed, dwell_ms=150):
        """A survey dwell shorter than the transmitter's revisit period can miss channels (or see only a neighbour's
        leakage). When the energy repeat period exceeds the dwell, survey again (transmitter still on) with a dwell
        of 1.5 periods, and trace the channels that appear only then."""
        st = self.r["stages"]["S2_traces"]
        per = st.get("repeat_period_energy")
        if not per or per["period_us"] / 1000.0 <= 0.8 * dwell_ms:
            st["resurvey"] = {"done": False, "reason": "repeat period within the survey dwell"}
            return confirmed
        ms = int(min(1000, 1.5 * per["period_us"] / 1000.0))
        _, lines, _, _ = self.acquire(self.inst[0], "S1b", ["preset nrf1m", PLAN_1M, "rssiscan 0 83 %d 85" % ms],
                                      84 * ms / 1000.0 + 30, "@end rssiscan", "survey again, dwell %d ms" % ms)
        on2 = parse_rssiscan(lines)
        s1 = self.r["stages"]["S1_survey"]
        cands2 = ranked_channels(s1["off"], on2)
        known = {c["channel"] for c in s1["candidates"]}
        new = [c for c in cands2 if c["channel"] not in known]
        s1["resurvey"] = {"dwell_ms": ms, "on": on2, "candidates": cands2, "new_channels": [c["channel"] for c in new]}
        self.progress("S1b resurvey", "dwell %d ms (repeat period %.0f us): %d new channel(s) %s" % (
            ms, per["period_us"], len(new), [c["channel"] for c in new]))
        if new:
            s1["candidates"] = s1["candidates"] + new
            old_per, old_times = dict(st["per_channel"]), dict(self._energy_times)
            st2 = self.s2_traces(new)
            st2_dict = self.r["stages"]["S2_traces"]
            st2_dict["per_channel"] = {**old_per, **st2_dict["per_channel"]}
            self._energy_times = {**old_times, **self._energy_times}
            confirmed, leak = prune_leakage(confirmed + st2, st2_dict["per_channel"])
            st2_dict["adjacent_leakage_set_aside"] = leak
            # recompute the combined energy statistics over all confirmed channels
            st2_dict["confirmed"] = confirmed
            st2_dict["energy_only_not_confirmed"] = [c["channel"] for c in s1["candidates"] if c["channel"] not in confirmed]
            allb = [st2_dict["per_channel"][c].get("length_us_median") for c in confirmed]
            allb = [x for x in allb if x]
            st2_dict["burst_us_median_all"] = statistics.median(allb) if allb else None
            p2 = combine_periods([st2_dict["per_channel"][c].get("repeat") for c in confirmed])
            st2_dict["repeat_period_energy"] = p2
            if p2 and len(confirmed) >= 2:
                st2_dict["order_energy"] = order_from_phases({c: self._energy_times.get(c, []) for c in confirmed},
                                                             p2["period_us"], p2["se_us"], "energy bursts")
            st2_dict["resurvey"] = {"done": True, "dwell_ms": ms}
        else:
            st["resurvey"] = {"done": True, "dwell_ms": ms, "new_channels": []}
        return confirmed

    # -- S3
    def s3_bandwidth(self, ch):
        per = self.r["stages"]["S2_traces"]["per_channel"].get(ch, {}).get("repeat") or {}
        ms = int(min(400, max(100, 2.5 * per.get("period_us", 40000) / 1000)))
        base = (2400 + ch - 3) * 1_000_000
        setup = ["preset nrf1m", "phy 250000 60000 85", "chplan %d 250000" % base, "rssiscan 0 24 %d 95" % ms]
        aid, lines, _, rec = self.acquire(self.inst[0], "S3", setup, 60, "@end rssiscan", "occupied bandwidth ch %d" % ch)
        sc = parse_rssiscan(lines)
        res = {"acquisition": aid, "channel": ch, "grid_khz": 250, "filter": "rx_bw code 85 (175 kHz)",
               "levels": {round(2400 + ch - 3 + 0.25 * k, 2): v["max"] for k, v in sorted(sc.items())}}
        if sc:
            pk = max(v["max"] for v in sc.values())
            kpk = max(sc, key=lambda k: sc[k]["max"])
            lo = hi = kpk
            while lo - 1 in sc and sc[lo - 1]["max"] >= pk - 10:
                lo -= 1
            while hi + 1 in sc and sc[hi + 1]["max"] >= pk - 10:
                hi += 1
            res.update(peak_dbm=pk, width_10db_mhz=round((hi - lo + 1) * 0.25, 2),
                       centre_mhz=round(2400 + ch - 3 + 0.25 * (lo + hi) / 2, 3),
                       label="MEASURED (coarse: 250 kHz grid, 175 kHz filter, peak hold)")
        else:
            res["label"] = "NOT MEASURED (%s)" % rec.get("error", "no readings")
        self.r["stages"]["S3_bandwidth"] = res
        self.progress("S3 bandwidth", "ch %d: -10 dB width %s MHz" % (ch, res.get("width_10db_mhz")))
        return res.get("width_10db_mhz")

    # -- S4
    def _rate(self, rid):
        return next(r for r in RATES if r["id"] == rid)

    def _raw_setup(self, rid, kind, ch, nbytes):
        r = self._rate(rid)
        if kind == "xn297":
            phy = ["preset nrf1m"] if rid == "1M" else ["preset xn250k"]
            return phy + [PLAN_1M, "sync 0c710f55", "ch %d" % ch, "rxraw 48"]
        phy = r["alt_phy"] if getattr(self, "_use_alt", None) == rid and r.get("alt_phy") else r["phy"]
        sync = SYNCS[kind] if kind in SYNCS else "sync " + kind.split(":", 1)[1]      # 'sync:<hex>': derived word
        return phy + [PLAN_1M, sync, "ch %d" % ch, "rxraw %d" % nbytes]

    def run_test(self, test, ch, burst_us, pps, scale=1.0):
        kind, rid = test
        r = self._rate(rid)
        p90 = self.r["stages"].get("S2_traces", {}).get("burst_us_p90_all")
        span = max(burst_us or 0, p90 or 0) or 500
        nbytes = int(min(255, max(16, math.ceil(1.5 * span * r["rate"] / 8e6) + 4)))
        secs = scale * min(10.0, max(2.5, 25.0 / max(pps, 0.1)))
        setup = self._raw_setup(rid, kind, ch, nbytes)
        phy_key = tuple(l for l in setup if l.split()[0] in ("preset", "phy", "chip"))
        known = self.refused.get(phy_key)
        if known:
            # the same PHY settings were refused earlier in this session: not retried unless the settings change
            res = {"acquisition": None, "test": list(test), "channel": ch, "capture_bytes": nbytes, "captures": 0,
                   "device": "skipped_known_refusal", "error": known["error"],
                   "classification": "INSTRUMENT LIMITATION (known: %s refused this setting; not retried)" % known["acquisition"]}
            return res, None, []
        aid, lines, _, rec = self.acquire(self.inst[0], "S4", setup, secs, None, "%s @ %s ch %d" % (kind, rid, ch))
        if rec["outcome"] != "completed" and (rec.get("error_class") or "").startswith("INSTRUMENT LIMITATION") \
                and rec.get("failed_command", "").split()[0] in ("preset", "phy", "chip"):
            self.refused[phy_key] = {"acquisition": aid, "error": rec.get("error")}
        caps = an.parse_raw(lines)
        res = {"acquisition": aid, "test": list(test), "channel": ch, "capture_bytes": nbytes, "captures": len(caps),
               "device": rec["outcome"]}
        res["readback"] = rec.get("readback")
        if rec["outcome"] != "completed":
            res["error"] = rec.get("error")
            res["classification"] = rec.get("error_class")
            return res, None, caps
        if kind == "xn297":
            recs = [(c["line"], c["t"], c["ch"], c["data"]) for c in caps if "data" in c]
            d = xd.discover(recs, min_frames=3) if xd else {"addresses": [], "captures": len(recs),
                                                             "captures_with_valid_frame": 0}
            disc = [a for a in d["addresses"] if a["status"] == "discovered"]
            res.update(xn297={"captures": d["captures"], "with_crc_valid_frame": d["captures_with_valid_frame"],
                              "addresses": d["addresses"][:6]}, positive=bool(disc))
            res["classification"] = ("DECODED (XN297 frames, CRC valid)" if disc else
                                     "NO SYNC (no capture after the XN297 preamble)" if not caps else
                                     "CAPTURES, NO XN297 FRAME ABOVE CHANCE (decoding unsuccessful, not a device limit)")
            return res, (disc or None), caps
        st = an.structure(caps, anchored=kind.startswith("sync:"))
        res.update(structure={k: v for k, v in st.items() if k not in ("members", "constant_prefix",
                                                                          "late_alignment_members")},
                   capture_bytes_rule="1.5 x max(median, p90 burst) at this rate + 4, 16..255",
                   positive=bool(st["structured"]))
        dur = max(0.1, rec.get("duration_s") or secs)
        # sync candidates are compared by STRUCTURED yield (packets of the family per second), never by raw count:
        # a short sync word produces many captures on noise
        res["structured_per_s"] = round(st.get("structured_yield", 0) / dur, 2)
        res["captures_per_s"] = round(len(caps) / dur, 2)
        res["rssi"] = rssi_profile(caps, st.get("members", []) + st.get("late_alignment_members", []))
        res["classification"] = ("STRUCTURE (bit-synchronous frames demodulated)" if st["structured"] else
                                 "NO SYNC (nothing matched the sync word: wrong rate / deviation / sync type, or "
                                 "nothing on air on this channel during the capture)" if not caps else
                                 "CAPTURES WITHOUT STRUCTURE (syncs on noise or at the wrong rate; not a device limit)")
        return res, (st if st["structured"] else None), caps

    def s4_phy(self, confirmed):
        tr = self.r["stages"]["S2_traces"]
        per = tr["per_channel"]
        bw = self.r["stages"].get("S3_bandwidth", {}).get("width_10db_mhz")
        # burst classes of the channel(s) actually under test: the strongest confirmed channel, not a median over
        # every candidate (most of which may be noise)
        ref = max(confirmed, key=lambda c: (per[c].get("level_dbm_median") or -127)) if confirmed else None
        classes = (per.get(ref) or {}).get("length_classes") or []
        burst = classes[0]["length_us"] if classes else tr["burst_us_median_all"]
        self._burst_classes = classes
        prior = airtime_prior(classes or burst, bw)
        if self.prior_hint:
            # this engine's own result from an earlier state of the same transmitter: a prior, not a conclusion
            # (mixed 50/50 with the airtime prior so a different PHY in this state can still win)
            z = sum(prior.values()) or 1.0
            prior = {k: 0.5 * prior[k] / z + 0.5 * self.prior_hint.get(k, 0.0) for k in prior}
        self.planner = RatePlanner(prior, max_tries=1 if not self.prior_state else 2)
        if self.prior_state:
            for h in self.prior_state.get("planner_history", []):
                if h.get("positive") is not None:
                    self.planner.observe(tuple(h["test"]), h["positive"], "from the parent run")
                elif h.get("note", "").startswith("not executed"):
                    pass
        # busiest confirmed channels first
        per = tr["per_channel"]
        order = sorted(confirmed, key=lambda c: -per[c].get("primary", 0))
        cen = self.r["stages"].get("S3_bandwidth", {}).get("centre_mhz")
        if cen is not None:                      # the measured centre beats the 1 MHz survey grid
            c3 = int(round(cen - 2400))
            order = [c3] + [c for c in order if c != c3]
        tests, found = [], None
        self._s4_stop = "planner: no remaining test with >= 0.02 bits expected information"
        self.progress("S4 PHY search", "prior from burst %s us%s" % (burst, ", bandwidth %s MHz" % bw if bw else ""),
                      prior={k: round(v, 3) for k, v in self.planner.post.items()})
        while True:
            if self.over_budget():
                self._s4_stop = "time budget exhausted"
                break
            choice = self.planner.choose()
            if not choice:
                # coverage: before concluding 'not demodulated', every bench rate gets at least one permissive test
                # (1-byte sync), lowest-cost first by prior; a model that has gone quiet is not evidence
                choice = self.planner.coverage_next()
                if not choice:
                    break
            t = tuple(choice["test"])
            k = self.planner.tries[t]
            ch = order[min(k, len(order) - 1)]
            pps = per.get(ch, {}).get("primary", 3) / 1.3
            res, hit, caps = self.run_test(t, ch, burst, pps, scale=1.0 + k)
            res["planner_choice"] = choice
            tests.append(res)
            if res["device"] == "device_error" and self._rate(t[1]).get("alt_phy") and not getattr(self, "_alt_" + t[1], False):
                # the instrument refused this PHY: try the alternative PHY for the same rate once before giving up
                setattr(self, "_alt_" + t[1], True)
                self.progress("S4 PHY search", "%s refused (%s): trying %s" % (self._rate(t[1])["phy"], res.get("error"),
                                                                              self._rate(t[1])["alt_phy"]))
                self._use_alt = t[1]
                res2, hit2, caps2 = self.run_test(t, ch, burst, pps, scale=1.0 + k)
                res2["planner_choice"] = "alternative PHY after a refusal"
                tests.append(res2)
                res, hit, caps = res2, hit2, caps2
            if res["device"] != "completed":
                self.planner.refused(t, res.get("error") or "device error")
                self.progress("S4 PHY search", "%s at %s: device refused (%s)" % (t[0], t[1], res.get("error")),
                              candidates_tested=len(tests))
                continue
            self.planner.observe(t, res["positive"], res["acquisition"])
            self.progress("S4 PHY search", "%s at %s ch %d: %d captures, %s" % (
                t[0], t[1], ch, res["captures"],
                "STRUCTURE (%d in the dominant cluster)" % len(hit["members"]) if hit and t[0] != "xn297" else
                "XN297 frames with valid CRC" if hit else "no structure"), candidates_tested=len(tests))
            if hit:
                found = {"test": t, "channel": ch, "hit": hit, "caps": caps, "result": res}
                # the other sync type at the same rate: keep the one with the higher structured yield
                if t[0] in SYNCS:
                    alt = ("pre8" if t[0] == "pre16" else "pre16", t[1])
                    if self.planner.tries[alt] == 0 and not self.over_budget():
                        r2, hit2, caps2 = self.run_test(alt, ch, burst, pps, scale=1.0 + k)
                        r2["planner_choice"] = "sync comparison at the confirmed rate (structured yield)"
                        tests.append(r2)
                        if r2["device"] == "completed":
                            self.planner.observe(alt, r2["positive"], r2["acquisition"])
                        comp = {"first": {"test": list(t), "structured_per_s": res["structured_per_s"],
                                          "captures_per_s": res["captures_per_s"]},
                                "second": {"test": list(alt), "structured_per_s": r2.get("structured_per_s"),
                                           "captures_per_s": r2.get("captures_per_s")}}
                        if hit2 and (r2.get("structured_per_s") or 0) > res["structured_per_s"]:
                            found = {"test": alt, "channel": ch, "hit": hit2, "caps": caps2, "result": r2}
                        comp["chosen"] = list(found["test"])
                        self._sync_comparison = comp
                        self.progress("S4 PHY search", "sync comparison at %s: %s %.1f/s vs %s %.1f/s structured -> %s" % (
                            t[1], t[0], res["structured_per_s"], alt[0], r2.get("structured_per_s") or 0,
                            found["test"][0]), candidates_tested=len(tests))
                    if not self.over_budget():
                        found = self.sync_discovery(found, ch, burst, pps, k, tests)
                break
        self.r["stages"]["S4_phy_search"] = {
            "label": "MEASURED per test; rate posterior is a model output (likelihoods stated in the planner)",
            "prior": {k: round(v, 4) for k, v in prior.items()}, "tests": tests,
            "planner_history": [dict(h, test=list(h["test"])) for h in self.planner.history],
            "posterior": {k: round(v, 4) for k, v in self.planner.post.items()},
            "remaining_candidates": self.planner.candidates()[:8], "stopped_because": None if found else self._s4_stop,
            "sync_comparison": getattr(self, "_sync_comparison", None),
            "sync_discovery": getattr(self, "_sync_discovery", None)}
        return found

    def sync_discovery(self, found, ch, burst, pps, k, tests):
        """Derive synchronisation words (8..32 bits) from the constant bits every frame of the family shares, score
        them offline on the captures already taken, and test the best bench-configurable one (whole bytes, unique,
        not preamble-like, no shorter self-period) on air.

        A derived sync is recorded as a finding and, when it is at least as rich and purer on air, flagged as the
        acquisition the operator / later runs / S6 membership should use (fewer noise captures, one alignment). It is
        NOT swapped into the decode path: configuring a long sync makes the device strip the leading frame bytes it
        matched, which shifts the whitening phase and frame offset, so S5 decodes on the key-aligned captures that
        still contain the whole frame. (Regression: adopting the derived sync for decoding broke S5 on the gfsk250k /
        esb2m / staged simulations, which de-whiten and CRC-check from the frame start.)"""
        hit = found["hit"]
        const = hit.get("constant_prefix") or []
        rec = {"from": list(found["test"]), "constant_bits": len(const)}
        cands = an.sync_candidates(const) if len(const) >= 8 else []
        rec["candidates"] = [{k: v for k, v in c.items() if k != "pattern_bits"} for c in cands]
        best = an.choose_bench_sync(cands)
        if not best:
            rec["result"] = "no unique, non-periodic, bench-configurable window in the constant bits"
            self._sync_discovery = rec
            return found
        cfg_sync = SYNCS.get(found["test"][0], "").split()[1:2]
        pre = "".join("".join(str((int(h, 16) >> (3 - i)) & 1) for i in range(4)) for h in (cfg_sync[0] if cfg_sync else ""))
        rec["chosen"] = {k: v for k, v in best.items() if k != "pattern_bits"}
        rec["offline_score_on_current_captures"] = an.score_sync(found["caps"], best["pattern_bits"], pre)
        t2 = ("sync:" + best["hex_left_aligned"][: best["bits"] // 4], found["test"][1])
        r3, hit3, caps3 = self.run_test(t2, ch, burst, pps, scale=1.0 + k)
        r3["planner_choice"] = "sync word derived from the family's constant bits"
        tests.append(r3)
        cur = found["result"]
        pur = lambda r_: (r_.get("structure") or {}).get("structured_yield", 0) / max(1, r_.get("captures") or 1)
        better = bool(hit3 and (r3.get("structured_per_s") or 0) >= 0.8 * (cur.get("structured_per_s") or 0)
                      and pur(r3) > pur(cur))
        rec["on_air"] = {"current": {"test": list(found["test"]), "structured_per_s": cur.get("structured_per_s"),
                                     "purity": round(pur(cur), 3)},
                         "derived": {"test": list(t2), "structured_per_s": r3.get("structured_per_s"),
                                     "purity": round(pur(r3), 3), "device": r3["device"]}}
        rec["result"] = ("derived sync is richer and purer: recommended for acquisition / S6 membership (decode stays "
                         "on the key-aligned captures)" if better else "derived sync not better on air")
        # a finding on `found`, never a replacement of the decode captures
        found["derived_sync"] = {"hex": best["hex_left_aligned"][: best["bits"] // 4], "bits": best["bits"],
                                 "use_for_membership": better}
        self._sync_discovery = rec
        self.progress("S4 PHY search", "sync discovery: %d-bit %s -> %s" % (best["bits"], t2[0][5:],
                      "recommended" if better else "kept short sync for decode"))
        return found

    # -- S5
    def s5_framing(self, found):
        t, hit = found["test"], found["hit"]
        res = {"rate_hypothesis": t[1], "acquired_with": t[0], "channel": found["channel"]}
        if t[0] == "xn297":
            main = max(hit, key=lambda a: a["frames"])
            res.update(family="XN297 framing (CRC-16 checked by the XN297 decoder)", address=main["address"],
                       enhanced=main["enhanced"], scrambled=main["scrambled"], frames=main["frames"],
                       chance_level_frames=main["chance_level_frames"], label="DECODED (CRC valid)",
                       alternatives=[a for a in hit if a is not main])
            self.valid_frames += main["frames"]
            self.r["stages"]["S5_framing"] = res
            return res
        st = hit
        res.update(constant_prefix_bits=st["constant_prefix_bits"], constant_prefix_hex=st["constant_prefix_hex"],
                   constant_prefix_note="bits right after the preamble that every frame of the dominant cluster "
                                        "shares: a sync word / address candidate. Bit alignment to byte boundaries "
                                        "is not known (the preamble/sync boundary is ambiguous by up to a few bits)",
                   periodicity=st["periodicity"], clusters_ge3=st["clusters_ge3"], alignments=st.get("alignments"),
                   other_families=st.get("other_families"))
        cls_ = getattr(self, "_burst_classes", None) or []
        longest = max((c["length_us"] for c in cls_ if c.get("share", 0) >= 0.1), default=None)
        if st.get("other_families") and longest:
            ids = {id(c) for c in st.get("members", []) + st.get("late_alignment_members", [])}
            famt = [c["t"] for c in st.get("members", [])]
            oth = [c["t"] for c in found["caps"] if "data" in c and id(c) not in ids]
            fsh = an.fragment_share(famt, oth, longest)
            res["other_captures_inside_family_packets"] = fsh
            if fsh is not None and fsh > 0.8:
                res["other_families_note"] = ("%.0f %% of the other captures start inside a family packet (%.0f us): "
                                              "intra-packet re-synchronisation of the short sync word, not another "
                                              "emitter or frame type" % (100 * fsh, longest))
        if st["periodicity"]["spread_spectrum_suspected"]:
            res.update(label="STRUCTURE, NOT DECODED: repeating chip code (period %s bits at this rate)" %
                       st["periodicity"]["period_bits"])
            self.r["stages"]["S5_framing"] = res
            return res
        self.progress("S5 framing", "CRC search over %d distinct frames" % len(st["members"]))
        cs = an.crc_search(st["members"])
        res["crc_search"] = {k: v for k, v in cs.items() if k != "accepted"}
        res["crc_accepted"] = cs["accepted"][:4]
        if cs["accepted"]:
            cell = cs["accepted"][0]
            fr = an.frames_with(cell, found["caps"])
            self.valid_frames += len(fr)
            res.update(cell=cell, frames_valid=len(fr), label="DECODED (CRC-validated framing)")
            if cs["accepted"][1:]:
                res["other_frame_types"] = "%d further CRC configuration(s) accepted (other lengths / frame types)" % (
                    len(cs["accepted"]) - 1)
            res["family_interpretation"] = self._xn297_interpretation(t, found)
        else:
            res["label"] = "STRUCTURE, NOT DECODED (no standard CRC closes the frames beyond chance)"
            # identical frames cannot validate any frame check: say so instead of implying a decoding failure
            fe = frame_estimate(getattr(self, "_burst_classes", None) or [],
                                self.r["stages"]["S2_traces"].get("burst_us_median_all"), self._rate(t[1])["rate"],
                                st["constant_prefix_bits"], 8 * (found["result"].get("capture_bytes") or 0))
            res.update({k: v for k, v in fe.items() if k != "verdict"})
            if fe.get("estimated_frame_bits_from_airtime") is not None:
                est_bits = fe["estimated_frame_bits_from_airtime"]
                if fe["verdict"] == "identical":
                    res["label"] = ("STRUCTURE, NOT DECODED: every captured frame is identical (%d constant bits of "
                                    "about %d on air), so no frame check can be validated: a different-content frame "
                                    "is needed" % (st["constant_prefix_bits"], est_bits))
                    res["identical_frames"] = True
            # scrambled framings (XN297) hide from the generic search: test that family at the same rate, if it has
            # not been tested yet (one more hypothesis, decided by its own CRC, not assumed)
            xt = ("xn297", t[1])
            if t[1] in ("1M", "250k") and self.planner and self.planner.tries[xt] == 0:
                per = self.r["stages"]["S2_traces"]["per_channel"].get(found["channel"], {})
                r2, hit2, caps2 = self.run_test(xt, found["channel"], self.r["stages"]["S2_traces"]["burst_us_median_all"],
                                                per.get("primary", 3) / 1.3)
                r2["planner_choice"] = "framing follow-up after an undecoded structure"
                self.r["stages"]["S4_phy_search"]["tests"].append(r2)
                if r2["device"] == "completed":
                    self.planner.observe(xt, r2["positive"], r2["acquisition"])
                res["xn297_followup"] = {"acquisition": r2["acquisition"], "positive": r2.get("positive")}
                self.progress("S5 framing", "XN297 family test at %s: %s" % (t[1], "frames with valid CRC" if hit2 else "negative"))
                if hit2:
                    generic = res
                    res = self.s5_framing({"test": xt, "channel": found["channel"], "hit": hit2, "caps": caps2})
                    res["generic_structure_before"] = {k: v for k, v in generic.items() if k != "crc_accepted"}
                    found.update(test=xt, hit=hit2, caps=caps2)
                    return res
        self.r["stages"]["S5_framing"] = res
        self.progress("S5 framing", res["label"])
        return res

    def _xn297_interpretation(self, t, found):
        """after a generic CRC-validated decode at 1M/250k: test the XN297 family as an interpretation (its
        scrambling and final XOR are constant offsets a generic CRC absorbs, so the generic decode can succeed on such
        links without giving the descrambled address). Its outcome adds information; it never replaces the generic
        result."""
        if t[1] not in ("1M", "250k") or (self.planner and self.planner.tries[("xn297", t[1])]):
            return {"tested": False}
        per = self.r["stages"]["S2_traces"]["per_channel"].get(found["channel"], {})
        r2, hit2, _ = self.run_test(("xn297", t[1]), found["channel"], self.r["stages"]["S2_traces"]["burst_us_median_all"],
                                    per.get("primary", 3) / 1.3)
        r2["planner_choice"] = "family interpretation after a generic decode"
        self.r["stages"]["S4_phy_search"]["tests"].append(r2)
        if r2["device"] == "completed" and self.planner:
            self.planner.observe(("xn297", t[1]), r2["positive"], r2["acquisition"])
        out = {"tested": True, "acquisition": r2["acquisition"], "family": "XN297", "positive": bool(hit2)}
        if hit2:
            m = max(hit2, key=lambda a: a["frames"])
            out.update(address=m["address"], enhanced=m["enhanced"], scrambled=m["scrambled"], frames=m["frames"],
                       chance_level_frames=m["chance_level_frames"])
        self.progress("S5 framing", "family test XN297 at %s: %s" % (t[1], "consistent (address %s)" % out.get("address")
                                                                     if hit2 else "negative"))
        return out

    # -- S6 / S7 / S8
    def s6_membership(self, found, framing, confirmed, secs=4.0):
        t = found["test"]
        res, lock = {}, threading.Lock()
        cell = framing.get("cell")
        key_hex = None
        if t[0] != "xn297":
            al = found["hit"].get("alignments") or []
            key_hex = al[0]["key_hex"] if al else found["hit"]["top_clusters"][0]["key_hex"]
        burst = self.r["stages"]["S2_traces"]["burst_us_median_all"]
        per = self.r["stages"]["S2_traces"]["per_channel"]

        def work(inst, chans):
            for ch in chans:
                if t[0] == "xn297":
                    a = framing
                    setup = ["xn 1 %d %d 0 %d" % (a["scrambled"], t[1] == "250k", a["enhanced"]), PLAN_1M,
                             "xaddr " + a["address"], "ch %d" % ch, "rx 32"]
                else:
                    setup = self._raw_setup(t[1], t[0], ch, found["result"]["capture_bytes"])
                pps = per.get(ch, {}).get("primary", 3) / 1.3
                aid, lines, _, rec = self.acquire(inst, "S6", setup, max(secs, min(10.0, 12.0 / max(pps, 0.1))), None,
                                                  "membership ch %d" % ch)
                info = {"acquisition": aid, "instrument": inst.id, "device": rec["outcome"]}
                times = []
                if t[0] == "xn297":
                    ok = [l for l in lines if l.startswith("@rx") and "crc=ok" in l]
                    info.update(crc_valid=len(ok), crc_invalid=sum(1 for l in lines if l.startswith("@rx") and "crc=bad" in l))
                    times = [int(l.split()[1]) for l in ok]
                    frames = [{"t": int(l.split()[1]), "covered": an.to_bits(bytes.fromhex(l.split()[3]))} for l in ok]
                else:
                    caps = an.parse_raw(lines)
                    anchored = t[0].startswith("sync:")
                    key_bits = None if anchored else an.to_bits(bytes.fromhex(key_hex))
                    match = an.align_family(caps, key_bits)
                    airtime = (self._burst_classes[0]["length_us"] if getattr(self, "_burst_classes", None) else 0)
                    if airtime:
                        frag = len(match)
                        match = an.drop_fragments(match, 0.9 * airtime)
                        info["intra_packet_fragments_dropped"] = frag - len(match)
                    rs = sorted(c["rssi"] for c in match if c.get("rssi") is not None)
                    info.update(captures=len(caps), structured_matches=len(match),
                                family_rssi_median=rs[len(rs) // 2] if rs else None)
                    info["_consensus"] = consensus_hex([c["_bits"][c["_start"]:] for c in match])
                    frames = an.frames_with(cell, caps) if cell else []
                    info["crc_valid"] = len(frames) if cell else None
                    times = [f["t"] for f in frames] if cell else [c["t"] for c in match]
                u = self.unwrap[inst.id]
                info["_times"] = [u(x) for x in times]
                info["_frames"] = frames
                with lock:
                    res[ch] = info
                    self.valid_frames += len(frames) if (cell or t[0] == "xn297") else 0
                self.progress("S6 membership", "ch %d: %s" % (ch, "%d CRC-valid" % info["crc_valid"]
                              if info.get("crc_valid") is not None else "%d structured" % info["structured_matches"]),
                              done=len(res), of=len(confirmed))
        n = len(self.inst)
        chans = list(confirmed)
        th = [threading.Thread(target=work, args=(self.inst[k], chans[k::n])) for k in range(n)]
        for x in th:
            x.start()
        for x in th:
            x.join()
        evidence = "crc_valid" if (cell or t[0] == "xn297") else "structured_matches"
        need = 2 if evidence == "crc_valid" else 3
        members = sorted(ch for ch, v in res.items() if (v.get(evidence) or 0) >= need)
        # independent-channel check: a member whose family content is identical to the strongest member's but which is
        # >= 15 dB weaker is an off-channel duplicate candidate (receiver spurious response or transmitter spur), not
        # evidence of hopping, unless a simultaneous observation shows it in the strongest channel's gaps
        suspects = off_channel_duplicates(res, members) if evidence == "structured_matches" else {}
        members = [c for c in members if c not in suspects]
        self.r["stages"]["S6_membership"] = {
            "label": "DECODED per channel (CRC valid)" if evidence == "crc_valid" else
                     "STRUCTURE per channel (bit pattern match, no CRC)",
            "members": members, "evidence": evidence, "threshold": need, "set_aside_as_off_channel": suspects,
            "per_channel": {ch: {k: v for k, v in r.items() if not k.startswith("_") or k == "_consensus"}
                            for ch, r in sorted(res.items())},
            "not_tested": "channels without an energy rise were not tested: absence there is not evidence"}
        return members, res

    def s7_timing(self, members, res):
        out = {}
        same_inst = len({res[c]["instrument"] for c in members}) == 1
        pe = {c: an.period_estimate(res[c]["_times"]) for c in members}
        per = combine_periods(list(pe.values()))
        out["per_channel_repeat"] = pe
        out["repeat_period_decoded"] = per
        if per and len(members) >= 2:
            if same_inst:
                out["order_decoded"] = order_from_phases({c: res[c]["_times"] for c in members}, per["period_us"],
                                                         per["se_us"], "decoded frame times")
            else:
                out["order_decoded"] = {"label": "UNRESOLVED: channels measured by different instruments; no clock "
                                                 "alignment between them is implemented"}
            out["slot_us_if_one_dwell_per_tour"] = round(per["period_us"] / len(members), 2)
        within = [p["within_dwell_us"] for p in pe.values() if p and p.get("within_dwell_us")]
        if within:
            out["within_dwell_spacing_us_median"] = statistics.median(within)
        self.r["stages"]["S7_timing"] = out
        return out

    def s8_fields(self, members, res, framing):
        frames = [f for c in members for f in res[c]["_frames"]]
        out = {"frames": len(frames)}
        if frames:
            out["bytes"] = an.byte_fields(frames)
            n = len(out["bytes"])
            out["length_field_candidates"] = [b["byte"] for b in out["bytes"] if b["kind"] == "constant" and
                                              int(b["most_common"][0], 16) in (n - b["byte"] - 1, n - b["byte"] + 1,
                                                                               n - b["byte"] - 1 + 2)]
            out["note"] = ("bytes counted from the start of the CRC-covered bits (XN297: the payload). Field meaning "
                           "is not inferred here: controls need a guided capture with markers")
        self.r["stages"]["S8_fields"] = out
        return out

    # -- S9
    def next_steps(self):
        st = self.r["stages"]
        recs = []
        dec = st.get("S5_framing", {}).get("label", "")
        if "S4_phy_search" in st and not st.get("S5_framing"):
            for c in st["S4_phy_search"]["remaining_candidates"][:3]:
                recs.append({"acquisition": "%s at %s" % tuple(c["test"]), "expected_info_bits": c["info_bits"],
                             "how": "run again with --extend <this run folder> (more time per test, another channel)"})
            recs.append({"acquisition": "bit rate / deviation / sync measured directly",
                         "capability_needed": "an SDR capture (mpm-v2 tools/bench/sdr.py with an ESP32-S3 running "
                                              "esp-sdr) - not available on the dongle alone"})
            if st.get("S2_traces", {}).get("burst_us_median_all") and (st["S4_phy_search"]["posterior"].get(OTHER, 0) > 0.5):
                recs.append({"acquisition": "preamble-less capture with carrier sense and 1-byte sync pairs "
                                            "(Raphael's Sanwa/WirelessUSB method, `rxraw <len> <dbm>`)",
                             "capability_needed": "host-side despreading / code search for an unknown chip code "
                                                  "(not implemented in HOPDIAG-NG)"})
        if "repeating chip code" in dec:
            recs.append({"acquisition": "despreading", "capability_needed": "DSSS chip-code recovery and despreading "
                         "on the host for captures at this chip rate (mpm-v2 fhrx covers only 64-chip WirelessUSB codes "
                         "it is given or can search)"})
        if "identical" in dec:
            recs.append({"acquisition": "a state in which the content changes (another power state, a link, control "
                                        "movement)", "how": "the staged run's next state, or --extend after changing it"})
        elif "NOT DECODED" in dec and "chip code" not in dec:
            recs.append({"acquisition": "longer captures of more distinct frames (move the controls slowly)",
                         "how": "--extend <this run folder>"})
            recs.append({"acquisition": "frame check beyond standard CRCs", "capability_needed":
                         "CRC reverse engineering (unknown polynomial / final XOR from frame differences), FEC "
                         "(Hamming, convolutional), Manchester or other line codes: host decoders not implemented"})
        if dec.startswith("DECODED"):
            recs.append({"acquisition": "guided control capture with markers (one control at a time)",
                         "how": "host/mpmv2_tools/mpm_bench_capture.py with the configuration reported here, "
                                "markers '!<control> <position>'"})
            recs.append({"acquisition": "power-cycle / bind capture on the most active channel",
                         "how": "operator steps; same configuration"})
            o = st.get("S7_timing", {}).get("order_decoded", {})
            if not o.get("order_cyclic"):
                recs.append({"acquisition": "channel order with simultaneous observation",
                             "capability_needed": "two or more dongles with a clock-alignment fit (not implemented)"})
        st["S9_next"] = recs
        return recs

    # -- run
    def run(self):
        self.t0 = self.shared["t0"] if self.shared else time.monotonic()
        self.r["started_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        self.r["instruments"] = [{"id": i.id, "info": i.info} for i in self.inst]
        try:
            if self.prior_state:
                ps = self.prior_state["stages"]
                ik = lambda d: {int(k): v for k, v in d.items()}           # JSON turned channel keys into text
                for key in ("off", "on"):
                    ps["S1_survey"][key] = ik(ps["S1_survey"][key])
                ps["S2_traces"]["per_channel"] = ik(ps["S2_traces"]["per_channel"])
                self._energy_times = {}
                self.r["stages"]["S1_survey"] = self.prior_state["stages"]["S1_survey"]
                self.r["stages"]["S2_traces"] = self.prior_state["stages"]["S2_traces"]
                if "S3_bandwidth" in self.prior_state["stages"]:
                    self.r["stages"]["S3_bandwidth"] = self.prior_state["stages"]["S3_bandwidth"]
                self.r["extends"] = self.prior_state.get("run_id")
                self.op("Extension run: put the transmitter back in the SAME state as in the parent run, then continue.")
                confirmed = self.r["stages"]["S2_traces"]["confirmed"]
            else:
                cands = self.s1_survey()
                errs = [a for a in self.r["acquisitions"] if a["stage"] == "S1" and a.get("state") == self.state
                        and a["outcome"] != "completed"]
                if errs:
                    self.r["outcome"] = "INSTRUMENT ERROR during the survey: %s" % errs[0].get("error")
                    return self.r
                if not cands:
                    self.r["outcome"] = "NO ENERGY RISE with the transmitter on (nothing detected in 2400-2483 MHz)"
                    return self.r
                confirmed = self.s2_traces(cands)
                confirmed = self.s1b_resurvey(confirmed)
                if not confirmed:
                    self.r["outcome"] = "ENERGY ONLY: survey rise but no repeated bursts on any candidate"
                    return self.r
                strongest = max(confirmed, key=lambda c: self.r["stages"]["S2_traces"]["per_channel"][c]
                                .get("level_dbm_median", -127))
                self.s3_bandwidth(strongest)
            found = self.s4_phy(confirmed)
            if not found:
                self.r["outcome"] = ("INCOMPLETE: time budget exhausted before the PHY search finished (RF observed)"
                                     if self._s4_stop == "time budget exhausted" else
                                     "RF OBSERVED, NOT DEMODULATED with the tested bench PHYs")
                return self.r
            self._found = found
            framing = self.s5_framing(found)
            self._framing = framing
            if "repeating chip code" in framing["label"]:
                self.r["outcome"] = "SPREAD SPECTRUM SUSPECTED: structure found, data not recovered"
                return self.r
            plate = {c["channel"]: c.get("plateau") or [] for c in self.r["stages"]["S1_survey"]["candidates"]}
            test_chs = sorted(set(confirmed) | {x for c in confirmed for x in plate.get(c, [])} | {found["channel"]})
            members, res = self.s6_membership(found, framing, test_chs)
            self.s7_timing(members, res)
            if framing["label"].startswith("DECODED"):
                self.s8_fields(members, res, framing)
            self.r["outcome"] = ("DECODED: framing recovered and CRC-validated" if framing["label"].startswith("DECODED")
                                 else "DEMODULATED, NOT DECODED: bit structure found, frame check unknown")
            return self.r
        finally:
            self.next_steps()
            self.r["elapsed_s"] = round(time.monotonic() - self.t0, 1)
            self.progress("done", self.r.get("outcome", "stopped"))
