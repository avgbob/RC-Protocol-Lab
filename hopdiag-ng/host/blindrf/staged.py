"""Staged blind validation of an unfamiliar transmitter + receiver (receive-only).

States, each a separate acquisition stage with its own operator step:
  B0 baseline   transmitter OFF, receiver OFF                       band survey (the noise reference for all states)
  B1 tx_only    transmitter ON, receiver OFF                        full blind discovery
  B2 binding    receiver powered while the engine watches the channel/configuration B1 found (if any), then a survey
  B3 link       link established, controls at rest                  full blind discovery (B1's rate posterior is a prior)
  B4 guided     if B3 decoded: one control at a time, markers, per-byte changes against rest
Only this engine's own earlier results feed later states. No manual capture finding is used anywhere."""
from __future__ import annotations

import time
from collections import Counter, defaultdict

import analysis as an
import session as bs

try:
    import xn297probe
except Exception:                      # pragma: no cover
    xn297probe = None

GUIDED_STEPS = [
    ("rest", "All controls at rest: sticks centred, throttle stick at its lowest, switches in their usual positions."),
    ("right_h_low", "RIGHT stick fully LEFT and hold."),
    ("right_h_high", "RIGHT stick fully RIGHT and hold."),
    ("right_v_high", "RIGHT stick fully UP and hold."),
    ("right_v_low", "RIGHT stick fully DOWN and hold."),
    ("left_h_low", "LEFT stick fully LEFT and hold (if this stick springs back to centre horizontally)."),
    ("left_h_high", "LEFT stick fully RIGHT and hold."),
    ("left_v_high", "LEFT stick fully UP and hold. ONLY if motors/propellers are physically disconnected; else type s."),
    ("left_v_low", "LEFT stick fully DOWN and hold."),
    ("switch_a", "Move ONE switch or button to another position and hold (type its name, then Enter)."),
    ("switch_b", "Move ANOTHER switch or button to another position and hold (type its name, then Enter)."),
    ("trim", "Press ONE trim button 3 times in one direction (type which, then Enter)."),
    ("rest_end", "All controls back to rest, as in the first step."),
]


LAYOUTS = {
    # operator-chosen layouts for nonstandard transmitters (names describe controls, never a product)
    "two_channel_aircraft": [("throttle", "oneway"), ("steering", "centred")],
    "car": [("throttle", "centred"), ("steering", "centred")],              # forward / brake-reverse on one trigger
    "boat": [("throttle", "oneway"), ("rudder", "centred")],
    "boat_reversible": [("throttle", "centred"), ("rudder", "centred")],
    "tank_dual_stick": [("left_track", "centred"), ("right_track", "centred")],
    "plane_4ch": [("throttle", "oneway"), ("aileron", "centred"), ("elevator", "centred"), ("rudder", "centred")],
    "multirotor_4ch": [("throttle", "oneway"), ("roll", "centred"), ("pitch", "centred"), ("yaw", "centred")],
}


def step_group(name):
    if name in ("rest", "rest_end"):
        return "rest"
    if name.startswith("m_"):
        return "matrix"
    return name.rsplit("_", 1)[0]


def build_steps(controls=None, matrix=True):
    """Guided steps for the controls the operator says exist (none supplied: the generic two-stick list).
    controls: [(name, kind)] with kind 'oneway' (rests at one end, e.g. a throttle) or 'centred' (springs to the
    middle, e.g. steering). With two or more controls and matrix=True, the first oneway x first centred control are
    also captured in combination (low / half / high x side A / centre / side B)."""
    if not controls:
        return list(GUIDED_STEPS)
    warn = " ONLY if motors/propellers are physically disconnected; otherwise type s."
    steps = [("rest", "All controls at rest: %s." % ", ".join(
        "%s at its lowest" % n.upper() if k == "oneway" else "%s centred" % n.upper() for n, k in controls))]
    for n, k in controls:
        if k == "oneway":
            steps += [("%s_half" % n, "%s at about HALF and hold.%s" % (n.upper(), warn)),
                      ("%s_high" % n, "%s FULLY UP and hold.%s" % (n.upper(), warn)),
                      ("%s_low" % n, "%s back to its LOWEST and hold." % n.upper())]
        else:
            steps += [("%s_a" % n, "%s fully to ONE side (call it side A; type which, e.g. left) and hold." % n.upper()),
                      ("%s_b" % n, "%s fully to the OTHER side (side B) and hold." % n.upper()),
                      ("%s_centre" % n, "%s back to CENTRE and hold." % n.upper())]
    ow = [n for n, k in controls if k == "oneway"]
    ce = [n for n, k in controls if k == "centred"]
    if matrix and not ow and len(ce) >= 2:                  # e.g. car / tank: two centred controls in combination
        a_, b_ = ce[0], ce[1]
        sd = {"a": "fully to side A", "centre": "CENTRED", "b": "fully to side B"}
        for x in ("a", "centre", "b"):
            for y in ("a", "centre", "b"):
                steps.append(("m_%s_%s_%s_%s" % (a_, x, b_, y), "MATRIX: %s %s and %s %s, hold." % (
                    a_.upper(), sd[x], b_.upper(), sd[y])))
    if matrix and ow and ce:
        o, c = ow[0], ce[0]
        lv = {"low": "at its LOWEST", "half": "at about HALF", "high": "FULLY UP"}
        sd = {"a": "fully to side A", "centre": "CENTRED", "b": "fully to side B"}
        for a in ("low", "half", "high"):
            for b in ("a", "centre", "b"):
                steps.append(("m_%s_%s_%s_%s" % (o, a, c, b), "MATRIX: %s %s and %s %s, hold.%s" % (
                    o.upper(), lv[a], c.upper(), sd[b], warn if a != "low" else "")))
    steps.append(("rest_end", "All controls back to rest, as in the first step."))
    return steps


class StagedValidation:
    def __init__(self, instruments, operator, progress, budget_tx=600.0, budget_link=600.0, guided_s=5.0, bind_s=25.0,
                 controls=None, matrix=True):
        self.inst, self.op, self.progress_cb = instruments, operator, progress
        self.steps = build_steps(controls, matrix)
        self.budget_tx, self.budget_link, self.guided_s, self.bind_s = budget_tx, budget_link, guided_s, bind_s
        self.t0 = time.monotonic()
        self.shared = {"acq": [], "progress": [], "lines": {}, "t0": self.t0,
                       "unwrap": {i.id: bs.Unwrap() for i in instruments}}
        self.r = {"format": "hdng-blind-staged/1", "supplied": "nothing about the transmitter or receiver",
                  "acquisitions": self.shared["acq"], "progress": self.shared["progress"], "states": {},
                  "operator_interventions": [],
                  "declared_controls": [list(c) for c in (controls or [])],
                  "declared_controls_note": "operator statement of which controls exist; used only to choose the "
                                            "guided steps, never by discovery"}

    def ask(self, text):
        t = time.monotonic()
        ans = self.op(text)
        self.r["operator_interventions"].append({"t_s": round(t - self.t0, 1), "prompt": text,
                                                 "answer": ans or "", "wait_s": round(time.monotonic() - t, 1)})
        return ans or ""

    def session(self, state, budget, off=None, hint=None):
        s = bs.BlindSession(self.inst, self.ask, self.progress_cb, budget_s=budget, shared=self.shared, state=state,
                            off_baseline=off, prior_hint=hint)
        return s

    # ------------------------------------------------------------------ B0
    def b0_baseline(self):
        s = self.session("baseline", 120)
        s.t0 = self.t0
        self.ask("BASELINE: transmitter OFF and receiver OFF. Nothing else of yours transmitting nearby if possible.")
        aid, lines, _, rec = s.acquire(self.inst[0], "B0", ["preset nrf1m", bs.PLAN_1M, "rssiscan 0 83 150 85"], 60,
                                       "@end rssiscan", "baseline survey")
        off = bs.parse_rssiscan(lines)
        busy = sorted(((v["busy"], c) for c, v in off.items()), reverse=True)[:8]
        self.r["states"]["B0_baseline"] = {"acquisition": aid, "device": rec["outcome"], "readback": rec.get("readback"),
                                           "channels": len(off), "busiest": [{"ch": c, "busy": round(b, 3)} for b, c in busy],
                                           "off": off}
        s.progress("B0 baseline", "%d channels surveyed; busiest %s" % (len(off), [c for _, c in busy[:5]]))
        return off, rec["outcome"] == "completed"

    # ------------------------------------------------------------------ B2
    def _config_of(self, s):
        """the working capture configuration a state's discovery ended with (or None)"""
        f = getattr(s, "_found", None)
        if not f:
            return None
        prefix = f["hit"].get("constant_prefix") if f["test"][0] != "xn297" else None
        ref_key = None
        if f["test"][0] != "xn297" and not f["test"][0].startswith("sync:"):
            al = f["hit"].get("alignments") or []
            ref_key = al[0]["key_hex"] if al else f["hit"]["top_clusters"][0]["key_hex"]
        return {"test": f["test"], "channel": f["channel"], "key": ref_key,
                "prefix": prefix[:64] if prefix else None, "anchored": f["test"][0].startswith("sync:"),
                "cell": (getattr(s, "_framing", {}) or {}).get("cell")}

    def _setup_for(self, s, sref, cfg, longer=1):
        rid, kind, ch = cfg["test"][1], cfg["test"][0], cfg["channel"]
        f = getattr(sref, "_found", None)
        nb = (f["result"].get("capture_bytes") if f else None) or 32
        s._use_alt = getattr(sref, "_use_alt", None)
        return s._raw_setup(rid, kind, ch, 48 if kind == "xn297" else int(min(255, nb * longer)))

    def watch(self, s, cfg, setup, seconds, stage, purpose):
        """Parks on a working channel/configuration and classifies every capture against the earlier state's family:
        'as before' (same full constant prefix), 'same start, new content' (the family's key at any bit alignment
        within 16 bits, other content), 'other'. Reports time segments and analyses everything that was not 'as
        before' (structure, alignments, CRC search)."""
        aid, lines, _, rec = s.acquire(self.inst[0], stage, setup, seconds, None, purpose)
        out = {"acquisition": aid, "device": rec["outcome"], "readback": rec.get("readback"), "configuration": setup,
               "error_class": rec.get("error_class")}
        caps = an.parse_raw(lines)
        kind = cfg["test"][0]
        key = an.to_bits(bytes.fromhex(cfg["key"])) if cfg.get("key") else None
        pre = cfg.get("prefix") or []
        bins, other, t_first, first_struct = defaultdict(Counter), [], None, None
        for c in caps:
            if "data" not in c:
                continue
            t_first = c["t"] if t_first is None else t_first
            b = int((c["t"] - t_first) / 1e6)
            if kind == "xn297":
                ms = xn297probe.probe(c["data"]) if xn297probe else []
                enh = [m for m in ms if m["enhanced"]]
                lab = ("xn297 " + enh[0]["addr"]) if enh else "other"
            elif cfg.get("anchored"):
                bits = an.to_bits(c["data"])
                lab = "as before" if bits[:len(pre)] == pre else "same start, new content"
            else:
                al = an.align_family([c], key)
                lab = "other"
                if al:
                    bits, a = al[0]["_bits"], al[0]["_start"]
                    lab = "as before" if bits[a:a + len(pre)] == pre else "same start, new content"
            if lab != "other" and first_struct is None:
                first_struct = round((c["t"] - t_first) / 1e6, 3)
            if lab != "as before":
                other.append(c)
            bins[b][lab] += 1
        segs = []
        for b, v in sorted(bins.items()):
            top = max(v.values())
            sig = tuple(sorted((lab, round(n, -2) if n >= 0.2 * top else "<20%") for lab, n in v.items() if n >= 3))
            if segs and segs[-1]["sig"] == sig and segs[-1]["to_s"] == b - 1:
                segs[-1]["to_s"] = b
            else:
                segs.append({"from_s": b, "to_s": b, "sig": sig})
        out.update(captures=len(caps), first_family_capture_s=first_struct,
                   timeline_segments=[{"from_s": x["from_s"], "to_s": x["to_s"], "per_s": dict(x["sig"])} for x in segs])
        if other:
            st = an.structure([dict(c) for c in other], anchored=bool(cfg.get("anchored")))
            info = {"captures": st["captures"], "structured": st["structured"], "top_clusters": st["top_clusters"][:3],
                    "alignments": st.get("alignments")}
            if st["structured"]:
                info["constant_prefix_hex"] = st["constant_prefix_hex"]
                cs = an.crc_search(st["members"])
                info["crc_accepted"] = cs["accepted"][:2]
                info["crc_cells_tried"] = cs["cells_tried"]
                info["rssi"] = bs.rssi_profile(other, st["members"])
            out["not_as_before"] = info
        lv = Counter((c.get("rssi") or -127) // 5 * 5 for c in caps if "data" in c)
        out["capture_levels_dbm_5db_bins"] = dict(sorted(lv.items()))
        s.progress(stage, "%s: %d captures, first family capture at %s s, %s" % (
            purpose, len(caps), first_struct, "new structure seen" if out.get("not_as_before", {}).get("structured")
            else "no new structure"))
        return out

    def b1r_restart(self, s1):
        """Transient startup. Binding / startup packets can end before the survey and PHY search are done, so the
        start of the transmitter was not observed. Once B1 has a working channel and configuration (or at least an
        energy channel), the planner requests one targeted restart and records it from before power-on."""
        cfg = self._config_of(s1)
        first = [a for a in self.r["acquisitions"] if a.get("state") == "tx_only" and a["stage"] in ("S4", "S6")]
        unobserved = first[0].get("s_since_operator_power_event") if first else None
        conf = s1.r["stages"].get("S2_traces", {}).get("confirmed") or []
        out = {"decision": None}
        if not cfg and not conf:
            out["decision"] = {"restart": False, "reason": "B1 found no channel: nothing to park on"}
            self.r["states"]["B1r_restart"] = out
            return
        out["decision"] = {"restart": True, "reason": "the first %s s after power-on were not observed on a working "
                           "channel; startup / binding packets may have ended before discovery reached them" % unobserved,
                           "unobserved_after_power_on_s": unobserved}
        s = self.session("tx_restart", 120)
        self.ask("RESTART: switch the TRANSMITTER OFF now (receiver stays OFF). Press Enter when it is off.")
        time.sleep(3)
        if cfg:
            setup = self._setup_for(s, s1, cfg)
            self.ask("Press Enter, then switch the TRANSMITTER ON within 3 s. Hands off. Recording %d s." % self.bind_s)
            s.power_on_t = time.monotonic() + 1.5
            out["watch"] = self.watch(s, cfg, setup, self.bind_s, "B1r", "startup on ch %d" % cfg["channel"])
        else:
            ch = conf[0]
            self.ask("Press Enter, then switch the TRANSMITTER ON within 3 s. Hands off. Energy trace for 10 s on ch %d." % ch)
            s.power_on_t = time.monotonic() + 1.5
            aid, lines, resp, rec = s.acquire(self.inst[0], "B1r", ["preset nrf1m", bs.PLAN_1M, "ch %d" % ch,
                                                                    "rssitrace 10000 70"], 15, "@end rssitrace",
                                              "startup energy ch %d" % ch)
            b = bs.parse_bursts(lines)
            out["energy"] = {"acquisition": aid, "bursts": len(b), "first_burst_ms": (b[0][0] / 1000.0) if b else None,
                             "repeat": an.period_estimate([x[0] for x in b]) if len(b) > 3 else None,
                             "burst_lengths": Counter(x[1] for x in b).most_common(4)}
        self.r["states"]["B1r_restart"] = out

    def b2_binding(self, s1):
        cfg = self._config_of(s1)
        s = self.session("binding", 300)
        out = {"watched": None}
        if cfg:
            setup = self._setup_for(s, s1, cfg)
            out["watched"] = {"channel": cfg["channel"], "configuration": setup}
            self.ask("Get ready to power the RECEIVER. Press Enter, then switch the receiver ON within 3 seconds. "
                     "The engine records for %d s." % self.bind_s)
            s.power_on_t = time.monotonic() + 1.5
            w = self.watch(s, cfg, setup, self.bind_s, "B2", "watch ch %d while the receiver powers up" % cfg["channel"])
            out.update(w)
            if "not_as_before" in w:
                out["new_structure_on_watched_channel"] = w["not_as_before"]
        else:
            self.ask("Switch the RECEIVER ON now, then press Enter. (No configuration from the previous state to watch: "
                     "energy only.)")
            s.power_on_t = time.monotonic()
        # energy picture shortly after the receiver came up
        aid, lines, _, rec = s.acquire(self.inst[0], "B2", ["preset nrf1m", bs.PLAN_1M, "rssiscan 0 83 150 85"], 60,
                                       "@end rssiscan", "survey after receiver power-up")
        on = bs.parse_rssiscan(lines)
        out["survey_after"] = {"acquisition": aid, "candidates": bs.ranked_channels(self.off, on)}
        s.progress("B2 binding", "survey after receiver power-up: candidates %s" %
                   [c["channel"] for c in out["survey_after"]["candidates"]])
        self.r["states"]["B2_binding"] = out

    # ------------------------------------------------------------------ B4
    @staticmethod
    def _consensus(vs, max_dist=0.2, min_n=5):
        """Robust per-bit consensus of a step's family frames. Noise captures that happen to carry the family key are
        about 50 % away from the true content in every later bit; per-bit majorities still follow the true content when
        real frames are a sizeable share, so: majority -> keep frames within max_dist (Hamming, fraction of bits) of
        it -> per-bit stability on those. Counters and other changing fields stay 'unstable' instead of breaking the
        method (an exact-content mode fails when every frame carries a counter)."""
        if not vs:
            return None
        L = min(len(v) for v in vs)
        if L < 8:
            return None
        maj = [1 if 2 * sum(v[i] for v in vs) >= len(vs) else 0 for i in range(L)]
        keep = [v for v in vs if sum(v[i] != maj[i] for i in range(L)) <= max_dist * L]
        if len(keep) < min_n:
            return {"frames": len(vs), "kept": len(keep), "L": L, "cons": None}
        frac = [sum(v[i] for v in keep) / len(keep) for i in range(L)]
        cons = [1 if f >= 0.5 else 0 for f in frac]
        stable = [f >= 0.9 or f <= 0.1 for f in frac]
        return {"frames": len(vs), "kept": len(keep), "L": L, "cons": cons, "stable": stable}

    @staticmethod
    def _bit_changes(rest, step, prev):
        """Bits that are stable within rest and within this step (robust consensus, see _consensus) and differ between
        them; 'new' = also different from the previous step. A per-bit majority over ALL frames was used before and
        failed on hardware (noise captures carrying the key diluted every bit); an exact-content mode fails on links
        with counters. Both are covered by the consensus with outlier rejection."""
        cr, cs = StagedValidation._consensus(rest), StagedValidation._consensus(step)
        cp = StagedValidation._consensus(prev) if prev else cr
        if not cr or not cs or cr.get("cons") is None or cs.get("cons") is None:
            return {"no_consensus": True, "rest": {k: v for k, v in (cr or {}).items() if k in ("frames", "kept")},
                    "step": {k: v for k, v in (cs or {}).items() if k in ("frames", "kept")},
                    "changed_bit_ranges": [], "new_in_this_step": []}
        if not cp or cp.get("cons") is None:
            cp = cr
        L = min(cr["L"], cs["L"], cp["L"])
        def rngs(a, b):
            out = []
            for i in range(L):
                if a["stable"][i] and b["stable"][i] and a["cons"][i] != b["cons"][i]:
                    if out and out[-1][1] == i:
                        out[-1][1] = i + 1
                    else:
                        out.append([i, i + 1])
            return out
        return {"compared_bits": L, "rest_frames_kept": [cr["kept"], cr["frames"]], "step_frames_kept": [cs["kept"], cs["frames"]],
                "changed_bit_ranges": rngs(cr, cs), "new_in_this_step": rngs(cp, cs),
                "step_consensus_hex": an.bits_hex(cs["cons"]),
                "unstable_bits_in_step": sum(1 for x in cs["stable"][:L] if not x)}

    @staticmethod
    def repeated_frames(frames, min_repeats=3, frame_bits=None):
        """one representative per content seen >= min_repeats times (real frames repeat; noise does not). Content is
        judged over the frame region only (frame_bits from the airtime estimate): captures longer than the frame end
        in receiver noise, so whole-capture identity made every capture unique and the framing check was skipped
        (regression found by test_blind_staged_sim sum8 after guided captures were lengthened)."""
        ext = an.repeat_extent([c["_bits"][c["_start"]:] for c in frames], min_repeats)
        fb = min(x for x in (frame_bits, ext) if x) if (frame_bits or ext) else None
        key = (lambda c: tuple(c["_bits"][c["_start"]:c["_start"] + fb])) if fb else \
              (lambda c: tuple(c["_bits"][c["_start"]:]))
        cnt = Counter(key(c) for c in frames)
        seen, out = set(), []
        for c in frames:
            k = key(c)
            if cnt[k] >= min_repeats and k not in seen:
                seen.add(k)
                out.append(c)
        return out

    @staticmethod
    def _bit_changes_majority(rest, step, prev):
        """bit positions stable at rest (>= 95 % one value) whose majority value differs in this step; grouped into
        contiguous ranges. 'new' = also different from the previous step."""
        if not rest or not step:
            return None
        L = min(min(len(v) for v in rest), min(len(v) for v in step))
        def maj(vs, i):
            ones = sum(v[i] for v in vs)
            return ones / len(vs)
        ranges, newr, cur, curn = [], [], None, None
        for i in range(L):
            pr = maj(rest, i)
            stable = pr <= 0.05 or pr >= 0.95
            ps = maj(step, i)
            ch = stable and ((pr >= 0.95 and ps <= 0.4) or (pr <= 0.05 and ps >= 0.6))
            pp = maj(prev, i) if prev else pr
            nw = ch and abs(ps - pp) >= 0.6
            for flag, lst, name in ((ch, ranges, "c"), (nw, newr, "n")):
                if flag and lst and lst[-1][1] == i:
                    lst[-1][1] = i + 1
                elif flag:
                    lst.append([i, i + 1])
        return {"compared_bits": L, "changed_bit_ranges": ranges, "new_in_this_step": newr}

    def b4_guided(self, s3):
        """Eligible whenever the link state yielded a repeatable structured packet family, even with framing, check,
        scrambling or payload unresolved. Bit-level changes per step are always reported (relative to the family's
        key); bytes when a frame check is known. The pooled guided captures are then used to discriminate framing
        hypotheses: a CRC search over frames whose contents now differ, and the bits that change in EVERY step
        that changed anything (a checksum / integrity field candidate)."""
        cfg = self._config_of(s3)
        m = s3.r["stages"].get("S6_membership", {})
        per = m.get("per_channel", {})
        if not cfg or not per:
            self.r["states"]["B4_guided"] = {"done": False, "reason": "no repeatable structured packet family in the link state"}
            return
        ev = "crc_valid" if any(v.get("crc_valid") for v in per.values()) else "structured_matches"
        ch = max(per, key=lambda c: (per[c].get(ev) or 0))
        rid, kind = cfg["test"][1], cfg["test"][0]
        s = self.session("guided", 900)
        if kind == "xn297":
            a = s3.r["stages"]["S5_framing"]
            fi = a if "address" in a else a.get("family_interpretation", {})
            setup = ["xn 1 %d %d 0 %d" % (fi["scrambled"], rid == "250k", fi["enhanced"]), bs.PLAN_1M,
                     "xaddr " + fi["address"], "ch %d" % ch, "rx 32"]
        else:
            setup = self._setup_for(s, s3, dict(cfg, channel=ch), longer=2)   # more of each frame
        key = an.to_bits(bytes.fromhex(cfg["key"])) if cfg.get("key") else None        # None: anchored captures
        est = s3.r["stages"].get("S5_framing", {}).get("estimated_frame_bits_from_airtime")
        steps, pooled = [], []
        skip_groups, seen_groups, rest_v, prev_v = {}, set(), None, None
        for name, text in self.steps:
            grp = step_group(name)
            if grp in skip_groups:
                steps.append({"step": name, "skipped": True, "auto_skipped": skip_groups[grp]})
                continue
            ans = self.ask("GUIDED %s: %s Press Enter when holding it (or type s to skip)." % (name, text))
            if ans.strip().lower() == "s":
                steps.append({"step": name, "skipped": True})
                continue
            aid, lines, _, rec = s.acquire(self.inst[0], "B4", setup, self.guided_s, None, "guided %s" % name)
            st = {"step": name, "operator_label": ans.strip(), "acquisition": aid, "device": rec["outcome"]}
            if kind == "xn297":
                vals = [bytes.fromhex(l.split()[3]) for l in lines if l.startswith("@rx") and "crc=ok" in l]
                st["_bitv"] = [an.to_bits(v) for v in vals]
                st["_bytes"] = vals
            else:
                caps = an.parse_raw(lines)
                al = an.align_family(caps, key)
                st["family_captures"] = len(al)
                st["alignment_shifts"] = dict(Counter(c["_alignment_shift"] for c in al))
                lim = int(est) if est and est > 0 else None
                st["_bitv"] = [c["_bits"][c["_start"]:(c["_start"] + lim) if lim else None] for c in al]
                st["_caps"] = al
                pooled += al
                if cfg.get("cell"):
                    fr = an.frames_with(cfg["cell"], [dict(c) for c in al])
                    st["_bytes"] = [bytes(int("".join(map(str, f["covered"][i:i + 8])), 2)
                                          for i in range(0, len(f["covered"]) - 7, 8)) for f in fr]
            st["frames"] = len(st["_bitv"])
            steps.append(st)
            # adaptive layout: a control whose FIRST step changes nothing observable is not exercised further
            if name == "rest":
                rest_v = st["_bitv"]
            elif rest_v is not None and grp not in ("rest", "matrix") and grp not in seen_groups:
                ch_ = self._bit_changes(rest_v, st["_bitv"], prev_v)
                if not ch_.get("no_consensus") and not ch_["changed_bit_ranges"] and not ch_["new_in_this_step"]:
                    skip_groups[grp] = ("no observable change in '%s' (frames %d): the control may not exist or not "
                                        "be transmitted; its remaining steps were skipped" % (name, st["frames"]))
                    s.progress("B4 guided", "adaptive: %s" % skip_groups[grp])
            seen_groups.add(grp)
            prev_v = st["_bitv"]
            s.progress("B4 guided", "%s: %d family frames" % (name, st["frames"]))
        res = {"channel": ch, "configuration": setup, "eligibility": s3.r.get("outcome"), "steps": []}
        # framing hypotheses discriminated with the pooled guided captures (contents now differ)
        cell = cfg.get("cell")
        if kind != "xn297" and not cell and pooled:
            rep_frames = self.repeated_frames(pooled, frame_bits=int(est) if est and est > 0 else None)
            stp = an.structure([dict(c) for c in pooled])
            if stp["structured"] and len(rep_frames) >= 3:
                cs = an.crc_search(rep_frames)
                res["framing_hypotheses_with_guided_frames"] = {
                    "distinct_frames": cs["distinct_frames"], "configurations_tried": cs["cells_tried"],
                    "accepted": cs["accepted"][:3],
                    "result": "frame check VALIDATED by the guided captures" if cs["accepted"] else
                              "still no standard CRC beyond chance (unknown check, scrambling, FEC or line code)"}
                if cs["accepted"]:
                    cell = cs["accepted"][0]
                    for st in steps:
                        if st.get("_caps"):
                            fr = an.frames_with(cell, [dict(c) for c in st["_caps"]])
                            st["_bytes"] = [bytes(int("".join(map(str, f["covered"][i:i + 8])), 2)
                                                  for i in range(0, len(f["covered"]) - 7, 8)) for f in fr]
        rest = next((x for x in steps if x["step"] == "rest" and not x.get("skipped")), None)
        prev = rest
        counts, nsteps = Counter(), 0
        for x in steps:
            if x.get("skipped") or x["step"] == "rest" or not rest:
                res["steps"].append({k: v for k, v in x.items() if not k.startswith("_")})
                continue
            row = {k: v for k, v in x.items() if not k.startswith("_")}
            row["requested"] = dict(self.steps)[x["step"]]
            row["bits"] = self._bit_changes(rest["_bitv"], x["_bitv"], prev["_bitv"] if prev else None)
            if row["bits"] and row["bits"]["new_in_this_step"]:
                nsteps += 1
                counts.update({i for a, b in row["bits"]["new_in_this_step"] for i in range(a, b)})
            if rest.get("_bytes") and x.get("_bytes"):
                row["bytes"] = self._byte_changes(rest["_bytes"], x["_bytes"], prev.get("_bytes") if prev else None)
            row["label"] = ("OBSERVED changes against rest and against the previous step; the mapping request -> field "
                            "is INFERRED from co-occurrence")
            res["steps"].append(row)
            prev = x
        always = {i for i, n in counts.items() if nsteps >= 3 and n >= 0.75 * nsteps}
        if always:
            srt = sorted(always)
            rngs = []
            for i in srt:
                if rngs and rngs[-1][1] == i:
                    rngs[-1][1] = i + 1
                else:
                    rngs.append([i, i + 1])
            res["bits_changing_with_every_control"] = {"ranges": rngs, "steps_with_changes": nsteps,
                                                       "rule": "bit changed (new) in >= 75 % of the steps that changed anything",
                                                       "hypothesis": "checksum / integrity field (or "
                                                       "scrambling that spreads every change); INFERRED"}
        res["bit_positions_note"] = ("bit positions count from the start of the family's reference alignment (the sync "
                                     "word as found); the preamble/sync boundary is uncertain by a few bits")
        self.r["states"]["B4_guided"] = res

    @staticmethod
    def _byte_changes(rest, step, prev):
        n = min(min(len(v) for v in rest), min(len(v) for v in step))
        rest_sets = [set(v[i] for v in rest) for i in range(n)]
        moving = [i for i in range(n) if len(rest_sets[i]) > 3]
        out = []
        for i in range(n):
            if i in moving:
                continue
            vs = [v[i] for v in step]
            new = [v for v in vs if v not in rest_sets[i]]
            if len(new) >= max(1, len(vs) // 2):
                pset = set(v[i] for v in prev) if prev else set()
                out.append({"byte": i, "rest": ["%02x" % v for v in sorted(rest_sets[i])],
                            "observed": ["%02x" % v for v, _ in Counter(vs).most_common(3)],
                            "min": "%02x" % min(vs), "max": "%02x" % max(vs),
                            "carried_over_from_previous_step": bool(pset) and Counter(vs).most_common(1)[0][0] in pset})
        return {"changing_at_rest": moving, "changed": out,
                "new_in_this_step": [c["byte"] for c in out if not c["carried_over_from_previous_step"]]}

    # ------------------------------------------------------------------ run
    def run(self):
        try:
            self.off, ok = self.b0_baseline()
            if not ok:
                self.r["outcome"] = "INSTRUMENT ERROR during the baseline survey"
                return self.r
            self.ask("TRANSMITTER ON now (receiver stays OFF). Press Enter as you switch it on, then leave the "
                     "controls alone.")
            s1 = self.session("tx_only", self.budget_tx, off=self.off)
            s1.power_on_t = time.monotonic()
            self.r["states"]["B1_tx_only"] = {k: v for k, v in s1.run().items() if k not in ("acquisitions", "progress")}
            self.b1r_restart(s1)
            self.b2_binding(s1)
            self.ask("Wait until the transmitter and receiver show an established link (status light), leave the controls "
                     "at rest, then press Enter.")
            hint = s1.r["stages"].get("S4_phy_search", {}).get("posterior")
            s3 = self.session("link", self.budget_link, off=self.off, hint=hint)
            self.r["states"]["B3_link"] = {k: v for k, v in s3.run().items() if k not in ("acquisitions", "progress")}
            if getattr(s3, "_found", None) and "SPREAD" not in str(s3.r.get("outcome", "")):
                self.b4_guided(s3)          # eligible on a repeatable structured family, decoded or not
            else:
                self.r["states"]["B4_guided"] = {"done": False, "reason": "no repeatable structured packet family in "
                                                 "the link state: " + str(s3.r.get("outcome"))}
            self.r["outcome"] = {k: (v.get("outcome") if isinstance(v, dict) else None)
                                 for k, v in self.r["states"].items() if k in ("B1_tx_only", "B3_link")}
        except KeyboardInterrupt:
            self.r["outcome"] = "INTERRUPTED by the operator"
        self.r["elapsed_s"] = round(time.monotonic() - self.t0, 1)
        self.r["metrics"] = self.metrics()
        return self.r

    def metrics(self):
        acq = self.r["acquisitions"]
        by = Counter(a.get("state") for a in acq)
        dev_err = [a["id"] for a in acq if a["outcome"] != "completed"]
        s4 = []
        for st in ("B1_tx_only", "B3_link"):
            v = self.r["states"].get(st, {})
            if isinstance(v, dict):
                s4 += v.get("stages", {}).get("S4_phy_search", {}).get("tests", [])
        return {"acquisitions": len(acq), "acquisitions_by_state": dict(by), "device_errors": dev_err,
                "phy_tests": len(s4), "phy_tests_negative": sum(1 for t in s4 if t.get("positive") is False),
                "operator_interventions": len(self.r["operator_interventions"]),
                "operator_wait_s": round(sum(x["wait_s"] for x in self.r["operator_interventions"]), 1),
                "elapsed_s": self.r.get("elapsed_s")}
