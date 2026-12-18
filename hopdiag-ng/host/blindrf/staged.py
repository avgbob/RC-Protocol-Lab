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


class StagedValidation:
    def __init__(self, instruments, operator, progress, budget_tx=600.0, budget_link=600.0, guided_s=5.0, bind_s=25.0):
        self.inst, self.op, self.progress_cb = instruments, operator, progress
        self.budget_tx, self.budget_link, self.guided_s, self.bind_s = budget_tx, budget_link, guided_s, bind_s
        self.t0 = time.monotonic()
        self.shared = {"acq": [], "progress": [], "lines": {}, "t0": self.t0,
                       "unwrap": {i.id: bs.Unwrap() for i in instruments}}
        self.r = {"format": "hdng-blind-staged/1", "supplied": "nothing about the transmitter or receiver",
                  "acquisitions": self.shared["acq"], "progress": self.shared["progress"], "states": {},
                  "operator_interventions": []}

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
        return {"test": f["test"], "channel": f["channel"], "key": (f["hit"]["top_clusters"][0]["key_hex"]
                                                                    if f["test"][0] != "xn297" else None),
                "prefix": prefix[:64] if prefix else None,
                "cell": (getattr(s, "_framing", {}) or {}).get("cell")}

    def b2_binding(self, s1):
        cfg = self._config_of(s1)
        s = self.session("binding", 300)
        out = {"watched": None}
        if cfg:
            rid, kind, ch = cfg["test"][1], cfg["test"][0], cfg["channel"]
            burst = s1.r["stages"]["S2_traces"]["burst_us_median_all"]
            r = s._rate(rid)
            nbytes = int(min(255, max(12, (burst or 500) * r["rate"] / 8e6 + 3)))
            setup = s._raw_setup(rid, "xn297" if kind == "xn297" else kind, ch, 48 if kind == "xn297" else nbytes)
            out["watched"] = {"channel": ch, "configuration": setup}
            self.ask("Get ready to power the RECEIVER. Press Enter, then switch the receiver ON within 3 seconds. "
                     "The engine records for %d s." % self.bind_s)
            s.power_on_t = time.monotonic() + 1.5
            aid, lines, _, rec = s.acquire(self.inst[0], "B2", setup, self.bind_s, None,
                                           "watch ch %d while the receiver powers up" % ch)
            out.update(acquisition=aid, device=rec["outcome"], readback=rec.get("readback"))
            caps = an.parse_raw(lines)
            t_first = None
            bins = defaultdict(Counter)
            other = []
            for c in caps:
                if "data" not in c:
                    continue
                t_first = c["t"] if t_first is None else t_first
                b = int((c["t"] - t_first) / 1e6)
                if kind == "xn297":
                    ms = xn297probe.probe(c["data"]) if xn297probe else []
                    enh = [m for m in ms if m["enhanced"]]
                    lab = ("xn297 " + enh[0]["addr"]) if enh else "no valid frame"
                else:
                    bits = an.to_bits(c["data"])
                    st = an.preamble_end(bits)
                    k = an.bits_hex(bits[st:st + an.KEY_BITS])
                    pre = cfg["prefix"] or []
                    if k != cfg["key"]:
                        lab = "other"
                    elif bits[st:st + len(pre)] == pre:
                        lab = "as before"
                    else:
                        lab = "same start, new content"
                    if lab != "as before":
                        other.append(c)
                bins[b][lab] += 1
            out["timeline_per_s"] = {b: dict(v) for b, v in sorted(bins.items())}
            # segments: consecutive seconds with the same set of capture classes (and similar rates)
            segs = []
            for b, v in sorted(bins.items()):
                top = max(v.values())
                # classes below 20 % of the busiest one in that second are noise-level: presence only, no rate
                sig = tuple(sorted((lab, round(n, -2) if n >= 0.2 * top else "<20%") for lab, n in v.items() if n >= 3))
                if segs and segs[-1]["sig"] == sig and segs[-1]["to_s"] == b - 1:
                    segs[-1]["to_s"] = b
                else:
                    segs.append({"from_s": b, "to_s": b, "sig": sig})
            out["timeline_segments"] = [{"from_s": x["from_s"], "to_s": x["to_s"], "per_s": dict(x["sig"])}
                                        for x in segs]
            if other:
                st = an.structure([dict(c) for c in other])
                info = {"captures": st["captures"], "structured": st["structured"], "top_clusters": st["top_clusters"][:3]}
                if st["structured"]:
                    info["constant_prefix_hex"] = st["constant_prefix_hex"]
                    cs = an.crc_search(st["members"])
                    info["crc_accepted"] = cs["accepted"][:2]
                    info["crc_cells_tried"] = cs["cells_tried"]
                out["new_structure_on_watched_channel"] = info
            # a weaker second emitter answering on the same channel
            lv = Counter((c.get("rssi") or -127) // 5 * 5 for c in caps if "data" in c)
            out["capture_levels_dbm_5db_bins"] = dict(sorted(lv.items()))
            s.progress("B2 binding", "ch %d watched %d s: %d captures, %s" % (
                ch, self.bind_s, len(caps), "new structure seen" if other and out["new_structure_on_watched_channel"]
                .get("structured") else "no new structure"))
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
    def b4_guided(self, s3):
        cfg = self._config_of(s3)
        m = s3.r["stages"].get("S6_membership", {})
        per = m.get("per_channel", {})
        if not cfg or not per:
            self.r["states"]["B4_guided"] = {"done": False, "reason": "no decoded frames in the link state"}
            return
        ch = max(per, key=lambda c: (per[c].get("crc_valid") or 0))
        rid, kind = cfg["test"][1], cfg["test"][0]
        s = self.session("guided", 900)
        if kind == "xn297":
            a = s3.r["stages"]["S5_framing"]
            fi = a if "address" in a else a.get("family_interpretation", {})
            setup = ["xn 1 %d %d 0 %d" % (fi["scrambled"], rid == "250k", fi["enhanced"]), bs.PLAN_1M,
                     "xaddr " + fi["address"], "ch %d" % ch, "rx 32"]
        else:
            burst = s3.r["stages"]["S2_traces"]["burst_us_median_all"]
            r = s._rate(rid)
            nbytes = int(min(255, max(12, (burst or 500) * r["rate"] / 8e6 + 3)))
            setup = s._raw_setup(rid, kind, ch, nbytes)
        steps = []
        for name, text in GUIDED_STEPS:
            ans = self.ask("GUIDED %s: %s Press Enter when holding it (or type s to skip)." % (name, text))
            if ans.strip().lower() == "s":
                steps.append({"step": name, "skipped": True})
                continue
            aid, lines, _, rec = s.acquire(self.inst[0], "B4", setup, self.guided_s, None, "guided %s" % name)
            if kind == "xn297":
                vals = [bytes.fromhex(l.split()[3]) for l in lines if l.startswith("@rx") and "crc=ok" in l]
            else:
                caps = an.parse_raw(lines)
                fr = an.frames_with(cfg["cell"], caps) if cfg["cell"] else []
                vals = [bytes(int("".join(map(str, f["covered"][i:i + 8])), 2) for i in range(0, len(f["covered"]) - 7, 8))
                        for f in fr]
            steps.append({"step": name, "operator_label": ans.strip(), "acquisition": aid, "frames": len(vals),
                          "_vals": vals})
            s.progress("B4 guided", "%s: %d CRC-valid frames" % (name, len(vals)))
        rest = next((x for x in steps if x["step"] == "rest" and not x.get("skipped")), None)
        res = {"channel": ch, "configuration": setup, "steps": []}
        if rest and rest["_vals"]:
            n = min(len(v) for x in steps if not x.get("skipped") and x["_vals"] for v in x["_vals"])
            rest_sets = [set(v[i] for v in rest["_vals"]) for i in range(n)]
            moving_at_rest = [i for i in range(n) if len(rest_sets[i]) > 3]
            prev_vals = {"vals": rest["_vals"]}
            res["bytes_changing_at_rest"] = moving_at_rest
            for x in steps:
                if x.get("skipped") or not x["_vals"] or x["step"] == "rest":
                    res["steps"].append({k: v for k, v in x.items() if k != "_vals"})
                    continue
                changed = []
                prev = prev_vals.get("vals")
                for i in range(n):
                    if i in moving_at_rest:
                        continue
                    vs = [v[i] for v in x["_vals"]]
                    new = [v for v in vs if v not in rest_sets[i]]
                    if len(new) >= max(1, len(vs) // 2):
                        pset = set(v[i] for v in prev) if prev else set()
                        carried = bool(pset) and Counter(vs).most_common(1)[0][0] in pset
                        changed.append({"byte": i, "rest": ["%02x" % v for v in sorted(rest_sets[i])],
                                        "observed": ["%02x" % v for v, _ in Counter(vs).most_common(3)],
                                        "min": "%02x" % min(vs), "max": "%02x" % max(vs),
                                        "carried_over_from_previous_step": carried})
                prev_vals["vals"] = x["_vals"]
                res["steps"].append({**{k: v for k, v in x.items() if k != "_vals"},
                                     "requested": dict(GUIDED_STEPS)[x["step"]],
                                     "observed_changed_bytes": changed,
                                     "new_changes_in_this_step": [c["byte"] for c in changed
                                                                  if not c["carried_over_from_previous_step"]],
                                     "label": "OBSERVED (byte changes against rest; the request is the operator's "
                                              "action, the mapping is INFERRED from co-occurrence)"})
        else:
            res["note"] = "no CRC-valid frames at rest: no comparison possible"
            res["steps"] = [{k: v for k, v in x.items() if k != "_vals"} for x in steps]
        self.r["states"]["B4_guided"] = res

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
            self.b2_binding(s1)
            self.ask("Wait until the transmitter and receiver show an established link (status light), leave the controls "
                     "at rest, then press Enter.")
            hint = s1.r["stages"].get("S4_phy_search", {}).get("posterior")
            s3 = self.session("link", self.budget_link, off=self.off, hint=hint)
            self.r["states"]["B3_link"] = {k: v for k, v in s3.run().items() if k not in ("acquisitions", "progress")}
            if str(s3.r.get("outcome", "")).startswith("DECODED"):
                self.b4_guided(s3)
            else:
                self.r["states"]["B4_guided"] = {"done": False, "reason": "link state not decoded: " + str(s3.r.get("outcome"))}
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
