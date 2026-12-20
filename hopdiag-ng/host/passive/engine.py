"""HOPDIAG-NG passive discovery engine (receive-only, deterministic, no AI at run time).

The engine keeps a list of OPEN QUESTIONS about the unknown link and, at every step, takes the first question (in
dependency order) that has an acquisition worth making, chooses that acquisition by stated rules or expected
information gain, runs it, analyses it, and records the decision with its reason. Operator actions (power a
transmitter, move a control) are requests the engine makes when a question needs a new operating phase.

  Q1 energy        where is RF energy that the operator's action switches on        (rssiscan, phase on vs off)
  Q2 airtime       burst lengths / repetition on the strongest candidates           (rssitrace)
  Q3 rate          which bit rate demodulates into bit-synchronous structure        (RatePlanner: information gain)
  Q4 sync          a long sync word derived from the constant bits; alignment ambiguity of that word (rotations)
  Q5 length        capture length from the burst airtime and, once known, the coded block (instrument model)
  Q6 framing       plain CRC search; FEC (conv + interleave + PN9) search with exhaustive fallback; what the check
                   covers; embedded second check
  Q7 variation     identical frames cannot validate a check: ask for another operating phase (bind, link, controls)
  Q8 transfer      a validated configuration is applied to the other phases' frames (pre-specified hypothesis)
  Q9 fields        guided control steps -> bytes that follow each control
  Q10 timing       repeat period / frames per dwell with the shortest capture that holds the frame
  Q11 emitters     receiver-only phase: does the receiver transmit, where, what; off-channel copies
  Q12 relations    identity bytes of different emitters/phases and simple arithmetic relations between them
  Q13 consistency  does the RF content agree with what the operator declared

Every conclusion carries a label (MEASURED / DERIVED / INFERRED / UNRESOLVED) and the acquisitions it rests on."""
from __future__ import annotations

import itertools
import math
import os
import statistics
import sys
import time
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "blindrf"), os.path.join(HERE, "..", "third_party")]
import analysis as an  # noqa: E402


def _capture_ng():
    """capture_ng.engine_bridge, or None when the package is not there (engine copies without it keep working)"""
    d = os.path.join(HERE, "..", "capture_ng")
    if not os.path.isdir(d):
        return None
    if d not in sys.path:
        sys.path.append(d)
    import engine_bridge  # noqa: PLC0415
    return engine_bridge
import fec_search as fs  # noqa: E402
import session as bs  # noqa: E402
from calibration import InstrumentModel  # noqa: E402
import emitters as EM  # noqa: E402
import byte_roles  # noqa: E402
from hopdiag_fingerprints.decoders.cc2500_fec import decode_cc2500_fec_interleaved  # noqa: E402  (Grok, reused)

ENGINE_VERSION = "hdng-passive/1"
RATE_ID = {r["id"]: r["rate"] for r in bs.RATES}
PRE8 = ("aa", "55")
PRE16 = ("aaaa", "5555")

# guided control steps (operator statement of which controls exist; used only to choose steps)
CONTROL_STEPS = {
    "centred": [("left", "full LEFT"), ("right", "full RIGHT")],
    "oneway": [("half", "HALF"), ("full", "FULL")],
    # held switch positions, named physically (what each position does is not assumed)
    "switch3": [("p1", "to position 1 (all the way to one end)"), ("p2", "to position 2 (the middle)"),
                ("p3", "to position 3 (all the way to the other end)")],
    # momentary actions: done while the capture runs (armed before the action)
    "press": [("press", "press it briefly and let go. Wait about 2 seconds, then press it briefly once more.")],
    "hold": [("hold", "press it and keep it pressed for about 3 seconds, then let go.")],
    "trim": [("away", "press it 4 times in ONE direction, about 1 second apart."),
             ("back", "press it 4 times in the OTHER direction, about 1 second apart, so it ends where it started.")],
    "free": [("any", "press or flip each of them once, about 5 seconds apart, in any order.")],
}
MOMENTARY = ("press", "hold", "trim", "free")
# capture length of one guided step of an XN297 link, by control kind (s); the action is asked for 1 s after the start
STEP_SECONDS = {"centred": 6, "oneway": 6, "switch3": 6, "press": 8, "hold": 8, "trim": 10, "free": 25}
# display names of controls given by an operator profile (cname -> noun phrase); empty unless a profile sets them
LABELS = {}


# operator wording for control positions. Positions are recorded under fixed keys (left / right / half / full ...);
# the operator is told the stick movement in plain words. A self-centring control whose stick moves up/down
# (elevator / pitch) is told FORWARD / BACK instead of LEFT / RIGHT.
_UPDOWN = ("ele", "elev", "elevator", "pitch")
_NAMES = {"ail": "AILERON", "ail.": "AILERON", "ele": "ELEVATOR", "elev": "ELEVATOR", "rud": "RUDDER", "thr": "THROTTLE",
          "ms": "MODE SWITCH", "sh": "SWITCH SH"}
_POS_TEXT = {"left": "all the way to the LEFT (end of its travel)", "right": "all the way to the RIGHT (end of its travel)",
             "half_left": "halfway to the LEFT (about half of its travel from the centre)",
             "half_right": "halfway to the RIGHT (about half of its travel from the centre)",
             "full": "all the way UP (end of its travel)", "half": "halfway UP (about half of its travel)",
             "quarter": "a quarter of the way UP (about a quarter of its travel)"}
_UD_TEXT = {"left": "all the way FORWARD (stick pushed away from you, end of its travel)",
            "right": "all the way BACK (stick pulled towards you, end of its travel)",
            "half_left": "halfway FORWARD (pushed away from you, about half of its travel)",
            "half_right": "halfway BACK (pulled towards you, about half of its travel)"}


def state_text(phase):
    """what the operator's devices should be doing in a phase, in plain words (repeated in every prompt that only asks
    for a position change, so that a distance prompt never leaves the power state to guess)"""
    p = phase or ""
    if p == "tx_off":
        return "Transmitter OFF, aircraft OFF."
    if p == "tx_on":
        return "Transmitter ON, aircraft OFF."
    if p == "startup":
        return "Transmitter ON, aircraft ON (binding)."
    if p == "rx_only":
        return "Transmitter OFF, aircraft ON."
    if p == "final_off":
        return "Transmitter OFF, aircraft OFF."
    if p.startswith(("ready_", "retry_", "offer_")):
        return "Transmitter and aircraft both ON and bound."
    if p.startswith("link_"):
        rest = p[5:]
        if rest in ("rest", "settle", "") or rest.rsplit("_", 1)[-1] in ("press", "hold", "away", "back", "any"):
            return "Transmitter and aircraft both ON and bound, sticks centred, throttle at minimum."
        return "Transmitter and aircraft both ON and bound, %s held where the last instruction put it." % control_name(
            rest.split("_")[0])
    return "Leave everything as it is now."


_STICKS = ("throttle", "rudder", "elevator", "aileron", "ail", "ele", "elev", "rud", "thr", "pitch", "steering")


def control_name(cname):
    if cname in LABELS:
        return LABELS[cname]
    n = _NAMES.get(cname.lower(), cname.upper())
    return "the %s stick" % n if cname.lower() in _STICKS else "the %s control" % n


_ONEWAY_OTHER = {"full": "all the way to the end OPPOSITE its rest position (end of its travel)",
                 "half": "halfway between its rest position and the other end",
                 "quarter": "a quarter of the way from its rest position towards the other end"}


def step_text(cname, pos, default):
    """the operator's wording for one control position"""
    if cname.lower() in _UPDOWN and pos in _UD_TEXT:
        return _UD_TEXT[pos]
    if pos in _ONEWAY_OTHER and cname.lower() not in ("throttle", "thr"):
        return _ONEWAY_OTHER[pos]          # a one-way control that is not a throttle: no up/down assumed
    return _POS_TEXT.get(pos, default)


def move_prompt(cname, pos, default):
    return "Move %s %s, and hold it there until the next instruction." % (control_name(cname), step_text(cname, pos, default))


def action_prompt(cname, kind, pos, default):
    """the operator's wording for one guided step of any control kind"""
    if kind in MOMENTARY:
        n = control_name(cname)
        return "%s: %s" % (n[0].upper() + n[1:], default[0].upper() + default[1:])
    if kind == "switch3":
        return "Move %s %s, and leave it there until the next instruction." % (control_name(cname), default)
    return move_prompt(cname, pos, default)


def frame_classes(pts):
    """payloads of one identity grouped by length: {length: {"frames": n, "distinct": n}}"""
    out = {}
    for p in pts:
        c = out.setdefault(len(p), {"frames": 0, "_d": set()})
        c["frames"] += 1
        c["_d"].add(bytes(p))
    return {k: {"frames": v["frames"], "distinct": len(v["_d"])} for k, v in sorted(out.items())}


def operational_class(pts, min_frames=3):
    """the operational (control) frame class of one identity: the payload length whose frames carry the most distinct
    payloads (a control frame changes with sticks, counters and checks; an acknowledgement or a status frame repeats a
    few values). Ties: more frames. No length is assumed (not the longest, not a fixed size). Returns the length or
    None when no class has min_frames frames. The other classes are kept by the caller as separate observations."""
    cl = {k: v for k, v in frame_classes(pts).items() if v["frames"] >= min_frames}
    if not cl:
        return None
    return max(cl, key=lambda k: (cl[k]["distinct"], cl[k]["frames"]))


def link_quality(caps, st):
    """one guided capture of a link, judged on the frames of the link's own identity (frames of other transmitters and
    receptions that do not close the check are not counted): useful >= 10, weak 1..9, off_channel = receptions but none
    of this link, empty = nothing received"""
    ident = st.get("op_frames", st.get("valid", 0))
    raw = len(caps)
    return {"raw": raw, "identity_frames": ident, "other_addresses": sum((st.get("other_addresses") or {}).values()),
            "all_identity_frames": st.get("valid", 0), "frame_classes": st.get("by_len"), "op_len": st.get("op_len"),
            "distinct_payloads": st.get("distinct_plaintexts"),
            "verdict": "empty" if not raw else "useful" if ident >= 10 else "weak" if ident else "off_channel"}


def corrective(q):
    """one clear corrective instruction for a capture that is not useful"""
    v = q["verdict"]
    if v == "no_change":
        return ("Your transmitter was received well, but the recording does not show the control moving. When the page "
                "says NOW, move it all the way to the requested position and hold it there until the recording ends. Then "
                "record this step again (or continue and keep what was recorded).")
    if v == "empty":
        t = ("Nothing was received in that recording. Check that the transmitter and the aircraft are both still ON and "
             "bound, and that the transmitter is about 1 m from the module.")
    elif v == "off_channel":
        t = ("Your transmitter was not picked up in that recording (only other signals or noise). The module has checked "
             "again which channel to listen on. Keep the transmitter and the aircraft ON and bound, about 1 m from the "
             "module.")
    else:
        t = ("Only %d frames from your transmitter were received. Bring the transmitter to about 50 cm to 1 m from the "
             "module and keep the control steady for the whole recording." % q["identity_frames"])
    return t + " Then record this step again (or continue and keep what was recorded)."


def family_keys(pts, share=0.9):
    """content-family key per plaintext: the bytes at positions that are constant in >= 90 % of the frames (a
    counter or a control byte varies; identity and type bytes do not)"""
    if not pts:
        return {}
    n = min(len(p) for p in pts)
    const = [i for i in range(n) if Counter(p[i] for p in pts).most_common(1)[0][1] >= share * len(pts)]
    return {p: bytes(p[i] for i in const).hex() + "@" + ",".join(map(str, const)) for p in set(pts)}


def bits_of(h):
    return an.to_bits(bytes.fromhex(h)) if h else []


def bhex(bits):
    return fs._bytes(bits).hex()


class Engine:
    def __init__(self, inst, operator, controls=None, progress=None, budget_acq=120, seconds=4.0):
        self.inst = inst
        self.op = operator
        self.controls = controls or []
        self.optional = set()          # controls the operator may skip (an operator profile marks them)
        self.step_seconds = dict(STEP_SECONDS)   # guided XN297 step lengths (a simulated session may shorten them)
        self.progress_cb = progress or (lambda r: None)
        self.budget_acq = budget_acq
        self.secs = seconds
        self.model = InstrumentModel(getattr(inst, "id", "inst0"))
        self.acq = []                  # every acquisition: request, outcome, served_by, reason
        self.decisions = []            # every planner decision: question, choice, reason
        self.findings = []
        self.phase = None
        self.phases_visited = []
        self.k = {}                    # knowledge accumulated (rate, sync, channels, cell, ...)
        self.families = {}             # name -> decoded family record
        self.t0 = time.monotonic()
        self.instrument_s = 0.0

    # ================================================================== infrastructure
    def log(self, stage, msg, **kw):
        rec = {"t_s": round(time.monotonic() - self.t0, 2), "phase": self.phase, "stage": stage, "msg": msg,
               "acquisitions": len(self.acq), **kw}
        self.progress_cb(rec)

    def decide(self, q, choice, reason, **kw):
        self.decisions.append({"n": len(self.decisions) + 1, "question": q, "phase": self.phase, "choice": choice,
                               "reason": reason, "after_acquisitions": len(self.acq), **kw})
        self.log(q, "%s -- %s" % (choice, reason))

    def find(self, fid, label, statement, value, evidence, **kw):
        f = {"id": fid, "label": label, "statement": statement, "value": value, "evidence": evidence,
             "phase": self.phase, "after_acquisitions": len(self.acq), **kw}
        self.findings = [x for x in self.findings if x["id"] != fid] + [f]
        self.log("finding", "%s [%s] %s" % (fid, label, statement))
        return f

    def set_phase(self, phase, prompt, controls=None):
        if self.phase == phase:
            return True
        self.phase = phase
        self.inst.phase = phase            # an operator back-end may map it (replay: to the recorded phase)
        # every phase prompt ends with the complete state of both devices, so no instruction leaves the other device's
        # power state to guess (operator feedback, first hardware sessions)
        st = state_text(phase)
        if st and st not in prompt:
            prompt = prompt.rstrip() + "  [State now: " + st + "]"
        ok = self.op(phase, prompt, controls)
        self.phases_visited.append({"phase": phase, "prompt": prompt, "answered": bool(ok),
                                    "after_acquisitions": len(self.acq)})
        return ok

    def acquire(self, q, req, reason):
        if len(self.acq) >= self.budget_acq:
            raise BudgetExhausted()
        req = dict(req)
        if req["kind"] == "rxraw":
            req.setdefault("seconds", self.secs)
            req.setdefault("min_dbm", -75)
        h0 = time.time()
        res = self.inst.acquire(req)
        h1 = time.time()
        aid = "A%03d" % (len(self.acq) + 1)
        dur = req.get("seconds") or (req.get("ms", 0) / 1000.0 * ((req.get("last", 0) - req.get("first", 0) + 1)
                                                                  if req["kind"] == "rssiscan" else 1))
        self.instrument_s += dur
        rec = {"id": aid, "question": q, "phase": self.phase, "request": req, "reason": reason,
               "outcome": res.get("outcome"), "note": res.get("note"), "setup": res.get("setup"),
               "served_by": res.get("served_by"), "lines": len(res.get("lines", [])), "instrument_s": dur,
               "host_start": round(h0, 3), "host_end": round(h1, 3)}
        if res.get("continuous"):
            rec["continuous"] = res["continuous"]
        if res.get("quality"):
            rec["quality"] = res["quality"]
        if res.get("integrity"):
            rec["integrity"] = res["integrity"]
        self.acq.append(rec)
        if res.get("outcome") == "corpus_gap":
            self.model.gap(q, res.get("note"), aid)
        if req["kind"] == "rxraw" and res.get("outcome") == "completed":
            self.model.setting("rxraw_len", req["len"], True, aid)
        self.log(q, "%s %s -> %s (%d lines)%s" % (aid, " / ".join(res.get("setup") or []), res.get("outcome"),
                                                 rec["lines"], (" note: " + res["note"]) if res.get("note") else ""))
        return aid, res.get("lines", []), res

    def raw(self, q, ch, sync, nbytes, reason, alt=None, rate=None, seconds=None, min_dbm=-75, during=None, extra=None):
        """rxraw; a corpus gap caused by a long sync is retried once with the sync shortened from the front to
        24 bits (a live bench answers the long one; the recording cannot).
        during=(phase, prompt): the operator action is requested AFTER the capture has started (arm, then prompt), so a
        transient that follows the action (a bind that completes in under a second) is inside the capture."""
        if alt is None and sync == self.k.get("sync"):
            alt = self.k.get("sync_alt")
        req = {"kind": "rxraw", "rate": rate or self.k["rate"], "ch": ch, "sync": sync, "alt": alt, "len": nbytes,
               "seconds": seconds or self.secs, "min_dbm": min_dbm, **(extra or {})}
        if during:
            aid, lines, res = self.acquire_during(q, req, reason, during)
        else:
            aid, lines, res = self.acquire(q, req, reason)
        used = sync
        if res.get("outcome") == "corpus_gap" and len(sync) > 6 and "shorter sync" in (res.get("note") or ""):
            used = sync[-6:]
            aid, lines, res = self.acquire(q, dict(req, sync=used, len=nbytes),
                                           "retry with the last 24 bits of the derived sync (recording window)")
        n2 = nbytes
        if res.get("outcome") == "refused" and 16 <= (res.get("max_len") or 0) < nbytes:
            # the instrument states the longest capture it can make with this setting: take that instead
            n2 = res["max_len"]
            aid, lines, res = self.acquire(q, dict(req, sync=used, len=n2),
                                           "retry %d bytes (instrument limit: %s)" % (n2, res.get("note")))
        while res.get("outcome") == "corpus_gap" and "too short" in (res.get("note") or "") and n2 > 32:
            n2 = max(32, n2 - 8)
            aid, lines, res = self.acquire(q, dict(req, sync=used, len=n2),
                                           "retry %d bytes (recording window shorter than requested)" % n2)
        if n2 != nbytes and res.get("outcome") == "completed":
            self.model.window(nbytes, n2, aid)
        caps = an.parse_raw(lines)
        for c in caps:
            c["_sync"] = used
            c["_alt"] = alt
            c["_aid"] = aid
        self.model.frame_levels([c.get("rssi") for c in caps])
        self.model.captures([c["t"] for c in caps if "t" in c], nbytes, req["rate"], aid)
        return aid, caps, res

    def acquire_during(self, q, req, reason, during):
        """start the capture, then ask for the operator action while it runs (live); a recording (replay) already
        contains the action, so there the phase is set first"""
        phase, prompt = during
        if not getattr(self.inst, "live", False) or getattr(self.inst, "virtual_time", False):
            self.set_phase(phase, prompt)
            return self.acquire(q, req, reason + " (operator action during the capture)")
        import threading
        nb = _capture_ng()
        ng = nb is not None and nb.store_of(self.inst) is not None
        if ng:      # continuous reader: the capture must still cover the full action after the prompt
            req = dict(req, seconds=(req.get("seconds") or self.secs) + nb.ARM_LEAD_S)
        box = {}
        th = threading.Thread(target=lambda: box.update(r=self.acquire(q, req, reason + " (armed before the operator action)")))
        th.start()
        time.sleep(1.0)
        self._now_host = nb.mark_prompt(self.inst, phase, prompt) if ng else None
        self.set_phase(phase, prompt + " (the capture is already running)")
        th.join()
        return box["r"]

    def ng_action(self, aid, ch, secs):
        """with the continuous reader: the action frames cut on the module clock from the prompt on (capture_ng), with
        the evidence state on the acquisition record; None on other instruments (the capture's own lines are used)"""
        nb = _capture_ng()
        now = getattr(self, "_now_host", None)
        self._now_host = None
        if nb is None or now is None:
            return None
        got = nb.action_segment(self.inst, now, secs, ch)
        if got is None:
            return None
        lines, pre_lines, ev = got
        rec = next((r for r in self.acq if r["id"] == aid), None)
        if rec is not None:
            rec["capture_ng"] = ev
            rec["lines_capture_flow"] = rec.get("lines")
            rec["lines"] = len(lines)
        caps = an.parse_raw(lines)
        for c in caps:
            c["_sync"] = self.k.get("sync")
            c["_alt"] = self.k.get("sync_alt")
            c["_aid"] = aid
        return caps

    # ================================================================== Q1 / Q2 energy
    SURVEYS = [  # (dwell ms, threshold dBm, operator instruction): the second is taken only if the first is unclear
        (150, -70, None),
        (300, -45, "Move the transmitter you are studying and the aircraft to about 30 cm from the module's antenna "
                   "(a closer survey). Do not switch anything on or off:"),
    ]

    def survey(self, q, reason, ms=150, dbm=-70):
        aid, lines, res = self.acquire(q, {"kind": "rssiscan", "rate": 1_000_000, "first": 0, "last": 83, "ms": ms,
                                           "min_dbm": dbm}, reason)
        return aid, bs.parse_rssiscan(lines), res

    @staticmethod
    def rank(cands):
        """a link transmits all the time: added BUSY TIME is the robust statistic; a max-hold rise alone can be one
        burst of another user (found on the real survey: a single -25 dBm spike on ch 39 outranked the transmitter)"""
        return sorted(cands, key=lambda c: (not c["quiet_when_off"], -(c["busy_gain"] >= 0.02),
                                            -c["busy_gain"], -c["rise_db"], c["channel"]))

    @staticmethod
    def clear(cands):
        """an unambiguous new emitter: >= 10 dB rise, >= 2 % more busy time, quiet when off"""
        return bool(cands) and cands[0]["rise_db"] >= 10 and cands[0]["busy_gain"] >= 0.02 and cands[0]["quiet_when_off"]

    def q_energy(self, on_phase, prompt):
        cands, used = [], None
        for k, (ms, dbm, extra) in enumerate(self.SURVEYS):
            key = ("off", ms, dbm)
            if key not in self.k and on_phase.startswith("link") and self.phase and self.phase.startswith("link"):
                # the link is up and a new baseline needs both devices off: say how to get the link back afterwards
                prompt = ("Switch the transmitter and the aircraft ON again and bind them as you did before (with the "
                          "aircraft's start-up step, for example a short throttle blip), then throttle down. " + prompt)
            if key not in self.k:
                self.set_phase("tx_off", "Baseline: switch the TRANSMITTER OFF and the aircraft OFF.")
                if extra:
                    self.op("tx_off", extra + " " + state_text("tx_off"), None)
                aid, off, res = self.survey("Q1 energy", "baseline: nothing of the operator's switched on (%d ms, %d dBm)"
                                            % (ms, dbm), ms, dbm)
                self.k[key] = (aid, off)
                self.model.survey_noise([v["max"] for v in off.values()])
            self.set_phase(on_phase, prompt)
            if extra:
                self.op(on_phase, extra + " " + state_text(on_phase), None)
            aid, on, res = self.survey("Q1 energy", "same survey with the operator's device switched on (%d ms, %d dBm)"
                                       % (ms, dbm), ms, dbm)
            offaid, off = self.k[key]
            cands = self.rank(bs.ranked_channels(off, on)) if on and off else []
            self.k.setdefault("surveys", {})[(on_phase, ms, dbm)] = (aid, on)
            used = (offaid, aid, ms, dbm)
            if self.clear(cands) or k == len(self.SURVEYS) - 1:
                break
            self.decide("Q1 energy", "close-range survey", "on/off contrast unclear at %d dBm (top: %s): Wi-Fi and other "
                        "users dominate; a closer device and a %d dBm threshold separate it" % (
                            dbm, ["%d:+%ddB" % (c["channel"], c["rise_db"]) for c in cands[:3]], self.SURVEYS[k + 1][1]))
        if used and used[3] != self.SURVEYS[0][1]:
            self.op(on_phase, "Move the transmitter and the aircraft back to about 1 m from the module, where they were for the "
                    "first survey. Do not switch anything on or off: " + state_text(on_phase), None)
            self.decide("Q1 energy", "restore normal distance", "close range was only for the energy survey: "
                        "demodulation captures are taken at the normal distance (level changes between captures "
                        "would otherwise be confounded with the link)")
        if not cands:
            self.decide("Q1 energy", "no new energy in phase %s" % on_phase, "surveys gave no candidate")
            return []
        top = [c["channel"] for c in cands[:4]]
        self.find("energy_" + on_phase, "MEASURED" if self.clear(cands) else "INFERRED",
                  "energy that appears in phase %s: channels %s (survey %d ms, %d dBm)" % (on_phase, top, used[2], used[3]),
                  {"candidates": cands[:6], "clear": self.clear(cands)}, [used[0], used[1]])
        return cands

    def q_airtime(self, ch):
        aid, lines, res = self.acquire("Q2 airtime", {"kind": "rssitrace", "rate": 1_000_000, "ch": ch, "ms": 3000,
                                                      "min_dbm": -70, "gap": 30},
                                       "burst lengths give the bit-rate prior; burst starts the repetition")
        bursts = bs.parse_bursts(lines)
        if not bursts:
            return aid, [], None
        strong, weak = bs.split_levels(bursts)
        cls = bs.length_classes([b[1] for b in strong])
        per = an.period_estimate([b[0] for b in strong])
        self.find("airtime_ch%d" % ch, "MEASURED", "ch %d bursts: %s us (largest classes); repetition %s" % (
            ch, [c["length_us"] for c in cls[:3]], round(per["period_us"], 1) if per else "n/a"),
            {"classes": cls[:4], "period": per, "weaker_population": len(weak)}, [aid])
        return aid, cls, per

    # ================================================================== Q3 rate
    def q_rate(self, ch, classes):
        planner = bs.RatePlanner(bs.airtime_prior(classes))
        self.k["planner"] = planner
        found = None
        for step in range(14):
            c = planner.choose() or planner.coverage_next()
            if not c:
                break
            kind, rid = c["test"]
            if kind == "xn297" or rid not in RATE_ID:
                planner.refused(c["test"], "family test not offered by this engine (generic framing only)")
                continue
            sync, alt = PRE8 if kind == "pre8" else PRE16
            self.decide("Q3 rate", "%s at %s" % (kind, rid), "expected information %s bits, P(positive) %s" % (
                c.get("info_bits"), c.get("p_positive")) if c.get("info_bits") is not None else c.get("reason", ""))
            aid, caps, res = self.raw("Q3 rate", ch, sync, 32, "preamble-synchronised capture at %s" % rid, alt=alt,
                                      rate=RATE_ID[rid])
            if res.get("outcome") == "corpus_gap":
                planner.refused(c["test"], "corpus gap: " + (res.get("note") or ""))
                continue
            if res.get("outcome") != "completed":
                planner.refused(c["test"], "instrument: " + (res.get("note") or res.get("outcome")))
                self.model.setting("rate", rid, False, aid)
                continue
            st = an.structure(caps)
            pos = bool(st.get("structured")) and st.get("structured_yield", 0) >= 5
            planner.observe(c["test"], pos, "%s: %d captures, structured yield %s" % (aid, len(caps), st.get("structured_yield")))
            if pos and (found is None or st["structured_yield"] > found[2]["structured_yield"]):
                found = (rid, aid, st, caps)
            top = max(planner.post.items(), key=lambda kv: kv[1])
            if found and top[0] == found[0] and top[1] >= 0.95:
                break
        if not found:
            self.find("rate", "UNRESOLVED", "no tested bit rate gave bit-synchronous structure",
                      {"history": planner.history}, [a["id"] for a in self.acq if a["question"] == "Q3 rate"])
            return None
        rid, aid, st, caps = found
        self.k["rate"] = RATE_ID[rid]
        self.k["rate_caps"] = caps
        self.k["rate_sync"] = PRE8 if caps and caps[0].get("_sync") == PRE8[0] else PRE16
        self.find("rate", "MEASURED", "%d bit/s: %d of %d captures share a %d-bit constant run" % (
            RATE_ID[rid], st["structured_yield"], st["captures"], st.get("constant_prefix_bits", 0)),
            {"rate": RATE_ID[rid], "posterior": {k: round(v, 3) for k, v in planner.post.items()},
             "tests": planner.history}, [aid])
        return st, caps, aid

    # ================================================================== Q4 sync
    def q_sync(self, st, aid, ch):
        const = st.get("constant_prefix") or []
        cands = an.sync_candidates(const)
        # the EARLIEST unique, non-preamble, bench-configurable word: a word that starts later may end inside the
        # data and cut off the first bits of what follows (seen on a held-out simulated transmitter); periodic
        # self-overlap is handled later by the rotation test
        ok = [c for c in cands if c["bench_configurable"] and c["unique_in_prefix"] and not c["preamble_like"]]
        ok.sort(key=lambda c: (-c["bits"], c["start_bit"]))
        best = ok[0] if ok else None
        if not best:
            self.find("sync", "UNRESOLVED", "no unique bench-configurable sync in the constant run", {"candidates": cands}, [aid])
            return None
        sync = best["hex_left_aligned"][:best["bits"] // 4]
        self.k["sync"] = sync
        self.k["const_hex"] = st.get("constant_prefix_hex")
        # alignment ambiguity: other windows of the run that equal the chosen word rotated by 1..7 bits
        pat = [int(x) for x in best["pattern_bits"]]
        rot = []
        for s in range(1, 8):
            for a in range(0, len(const) - len(pat) + 1):
                w = const[a:a + len(pat)]
                if w == pat[s:] + pat[:s]:
                    rot.append((s, bhex(w), a))
                    break
        self.find("sync", "DERIVED", "constant run %s; derived %d-bit sync %s (self-period %d bits)" % (
            st.get("constant_prefix_hex"), best["bits"], sync, best["self_period_bits"]),
            {"sync": sync, "constant_prefix_hex": st.get("constant_prefix_hex"), "rotations_in_run": rot[:3]}, [aid])
        self.k["sync_rotations"] = rot
        return sync

    def q_sync_ambiguity(self, ch, ref_caps, nbytes):
        """capture with a rotation of the derived sync: the same family, k bits later = alignment equivalence"""
        rot = self.k.get("sync_rotations") or []
        if not rot:
            return
        s, w, a = rot[0]
        self.decide("Q4 sync", "test rotated sync %s" % w, "the derived word repeats inside the constant run with a "
                    "%d-bit rotation: two configured words could select the same frames at different alignments" % s)
        aid, caps, res = self.raw("Q4 sync", ch, w, nbytes, "alignment-equivalence test")
        if res.get("outcome") != "completed" or not caps:
            self.find("sync_ambiguity", "UNRESOLVED", "rotation test not answered (%s)" % (res.get("note") or "no captures"), {}, [aid])
            return
        out, st = self.transfer(caps)
        if not out:
            self.find("sync_ambiguity", "MEASURED", "rotated sync %s gives no decodable frames" % w, {}, [aid])
            return
        # block start relative to the first captured bit: 0 with the re-anchored word; k < 0 = capture starts k bits late
        offs = Counter(o["data_bits_before"] for o in out)
        k, n = offs.most_common(1)[0]
        base = self.k.get("sync_offset_bits", 0)
        shift = base - k
        self.model.sync_equiv(self.k["sync"], w, shift, aid)
        self.find("sync_shift_artifact", "MEASURED", "sync %s selects the same frames as %s, %d bit(s) %s (%d of %d "
                  "decoded frames): configured words inside a repeated byte are alignment-equivalent" % (
                      w, self.k["sync"], abs(shift), "later" if shift > 0 else "earlier", n, len(out)),
                  {"configured": w, "equivalent": self.k["sync"], "shift_bits": shift, "valid_frames": len(out)}, [aid])

    # ================================================================== Q6 framing
    def fec(self, caps, const_bits, known=None, tag=""):
        vecs = [an.to_bits(c["data"]) for c in caps if "data" in c]
        r = fs.search_with_fallback(vecs, const_bits, known_inits=known, deadline_s=240)
        return r["result"]

    @staticmethod
    def isolate(caps, key_bits=24, min_n=3):
        """structural families of anchored captures: identical first key_bits after the sync. Captures after a long
        sync can still be sync false matches or other emitters (seen on hardware: 3 of 798 captures were the link's
        frames); framing is searched on a family, never on the mixture"""
        cl = defaultdict(list)
        for c in caps:
            if "data" in c:
                cl[tuple(an.to_bits(c["data"])[:key_bits])].append(c)
        fams = sorted((v for v in cl.values() if len(v) >= min_n), key=len, reverse=True)
        n = sum(len(v) for v in cl.values())
        return fams, n

    def pool_add(self, caps):
        """captures of structural families, per configured sync, kept for pooled validation"""
        fams, n = self.isolate(caps)
        for f in fams[:3]:
            self.k.setdefault("pool", defaultdict(list))[f[0].get("_sync")].extend(f)
        return fams, n

    def q_framing(self, name, caps, aid):
        fams, n = self.pool_add(caps)
        dom = fams[0] if fams else []
        share = len(dom) / n if n else 0.0
        self.k.setdefault("family_share", {})[name] = (len(dom), n)
        if fams and share < 0.9:
            self.decide("Q6 framing", "isolate the dominant family (%d of %d captures)" % (len(dom), n),
                        "the capture set is a mixture (sync false matches or other emitters): framing is searched on "
                        "a structural family, not on the mixture")
        caps = dom if fams else caps
        st = an.structure(caps, anchored=True)
        const_bits = st.get("constant_prefix_bits", 0)
        # plain check first (no coding): CRC-8/16 variants, plain / PN9 / inverted, coverage and position searched
        if st.get("members") and len(st["members"]) >= 3:
            pr = an.crc_search(st["members"], off_lo=0, off_hi=min(64, max(8, const_bits + 16)))
            if pr["accepted"]:
                cell = dict(pr["accepted"][0], kind="plain")
                self.k["cell"] = cell
                self.find("framing", "DERIVED", "uncoded frame, %s (%s) init %s over %d bits starting %d bits after the "
                          "sync; %d of %d distinct frames close, P<=%.1e" % (
                              cell["crc"], cell["transform"], cell["init"], cell["covered_bits"], cell["start_rel_bits"],
                              cell["distinct_frames_closing"], cell["distinct_frames"], cell["p_after_bonferroni"]),
                          {k: v for k, v in cell.items()}, [aid])
                self.k["len_link_bits"] = cell["frame_end_rel_bits"]
                return cell
        # plain check on the preamble-synchronised captures: they hold every bit after the preamble, so a derived
        # word that happens to end inside the data cannot hide the start of the checked region
        rc = self.k.get("rate_caps") or []
        if rc and not self.k.get("plain_tried_on_rate_caps"):
            self.k["plain_tried_on_rate_caps"] = True
            st_r = an.structure(rc)
            if st_r.get("members") and len(st_r["members"]) >= 3:
                pr = an.crc_search(st_r["members"], off_lo=-3, off_hi=min(96, st_r.get("constant_prefix_bits", 0) + 24))
                if pr["accepted"]:
                    c0 = pr["accepted"][0]
                    m = st_r["members"][0]
                    # the same check located on the preamble-synchronised captures themselves (kept to decode them later)
                    self.k["cell_on_rate_caps"] = dict(c0, kind="plain", align="preamble")
                    s0 = m["_start"] + c0["start_rel_bits"]
                    n = 32 if s0 >= 32 else 24 if s0 >= 24 else 0
                    if not n:
                        # the checked region starts right after the preamble: keep the preamble-type sync and align
                        # each capture at its preamble end (no longer word fits before the region)
                        sy, al = self.k.get("rate_sync", PRE8)
                        old = self.k["sync"]
                        self.k["sync"], self.k["sync_alt"] = sy, al
                        cell = dict(c0, kind="plain", align="preamble")
                        self.k["cell"] = cell
                        self.find("framing", "DERIVED", "uncoded frame, %s (%s) init %s over %d bits starting %+d bits "
                                  "from the preamble end; %d of %d distinct frames close, P<=%.1e; the checked region "
                                  "starts right after the preamble, so captures keep the preamble sync %s/%s (was %s)" % (
                                      c0["crc"], c0["transform"], c0["init"], c0["covered_bits"], c0["start_rel_bits"],
                                      c0["distinct_frames_closing"], c0["distinct_frames"], c0["p_after_bonferroni"],
                                      sy, al, old), dict(cell, found_on="preamble-synchronised captures"),
                                  [rc[0].get("_aid")])
                        return cell
                    if n:
                        old = self.k["sync"]
                        self.k["sync"] = bhex(m["_bits"][s0 - n:s0])
                        cell = dict(c0, kind="plain", start_rel_bits=0,
                                    frame_end_rel_bits=c0["covered_bits"] + c0["crc_bits"])
                        self.k["cell"] = cell
                        self.find("framing", "DERIVED", "uncoded frame, %s (%s) init %s over %d bits; %d of %d distinct "
                                  "frames close, P<=%.1e; sync re-anchored to the %d bits before the checked region: %s "
                                  "(was %s)" % (c0["crc"], c0["transform"], c0["init"], c0["covered_bits"],
                                               c0["distinct_frames_closing"], c0["distinct_frames"],
                                               c0["p_after_bonferroni"], n, self.k["sync"], old),
                                  dict(cell, found_on="preamble-synchronised captures"), [rc[0].get("_aid")])
                        self.k["sync_reanchored_plain"] = True
                        return cell
        res = self.fec(caps, const_bits)
        acc = res.get("accepted") or []
        if acc:
            return self._accept_fec(name, acc[0], res, caps, aid)
        clean = res.get("clean_but_unvalidated") or []
        # pooled validation: distinct plaintexts of every structural family taken after the SAME sync (the block's
        # position relative to the sync is a property of the link, not of one acquisition)
        pool = (self.k.get("pool") or {}).get(caps[0].get("_sync") if caps else None, [])
        if len({bytes(c["data"]) for c in pool}) > len({bytes(c["data"]) for c in caps}):
            rp = self.fec(pool, 0)
            if rp.get("accepted"):
                self.decide("Q6 framing", "pooled validation", "distinct frames of %d acquisitions taken after the same "
                            "sync, family-isolated" % len({c.get("_aid") for c in pool}))
                res, acc = rp, rp["accepted"]
                return self._accept_fec(name, acc[0], res, pool, aid)
            clean = rp.get("clean_but_unvalidated") or clean
        what = ("the dominant family (%d of %d captures) decodes cleanly but holds too few distinct frames to validate a "
                "check: needs content variation" % (len(dom), n)) if clean else (
            "no clean decode in the dominant family (%d of %d captures)" % (len(dom), n) if fams else
            "no structural family (%d captures, all different after the sync)" % n)
        self.find("framing_" + name, "UNRESOLVED", "no validated check in %s: %s" % (name, what),
                  {"clean_but_unvalidated": clean, "configs_tried": res.get("configs_tried"),
                   "family": len(dom), "captures": n, "pooled_frames": len(pool)}, [aid])
        self.k.setdefault("needs_variation", []).append(name)
        return None

    def reanchor(self, decoded):
        """With the block located, the header bits before it are known from the capture with the longest header.
        (a) what the check covers: CRC over the last k header bytes with a standard init = the effective init;
        (b) the sync is re-anchored to the 32 header bits right before the block (if unique there): the block then
            starts at the capture's first bit, so the shortest capture holds it; (c) rotations of that word that also
            occur in the header (alignment-equivalent configured words)."""
        best = max(decoded, key=lambda o: len(o["pre_bits"]), default=None)
        if not best:
            return
        pre = best["pre_bits"]
        cell = self.k["cell"]
        link = fs.prefix_link(cell, pre)
        if not link and best.get("alt_hex"):
            # a sync with an alternative: either pattern may have matched; the other one is a hypothesis too
            alt_pre = bits_of(best["alt_hex"]) + pre[len(bits_of(best["sync_hex"])):]
            link = fs.prefix_link(cell, alt_pre)
            if link:
                pre = alt_pre
                link["matched_sync"] = best["alt_hex"]
        cell["prefix_link"] = link
        if link:
            k = link["covered_prefix_bytes"]
            cov = bhex(pre[len(pre) - 8 * k:]) if k else ""
            self.k["address_hex"] = cov
            self.find("check_coverage", "DERIVED", "the outer check covers the %d header bytes %s before the block with "
                      "standard init %s (= effective init %s)" % (k, cov.upper(), link["standard_init"],
                                                                 cell["effective_init"]),
                      {"covered_hex": cov, "header_bits_seen": len(pre), **link}, [best.get("aid")])
        if len(pre) < 32:
            return
        w = pre[-32:]
        occ = sum(1 for j in range(len(pre) - 31) if pre[j:j + 32] == w)
        trans = sum(w[i] != w[i + 1] for i in range(31)) / 31
        if len(pre) >= 32 and occ == 1 and trans < 0.95:
            old = self.k["sync"]
            self.k["sync"] = bhex(w)
            self.k["sync_offset_bits"] = 0
            # the first block bits that every decoded frame shares are as constant as the header
            heads = [o["block_head"] for o in decoded if len(o["block_head"]) == 64]
            cbits = []
            for p in range(64):
                if heads and all(h[p] == heads[0][p] for h in heads):
                    cbits.append(heads[0][p])
                else:
                    break
            hdr = pre + cbits
            rot = []
            for s_ in range(1, 8):
                r = w[s_:] + w[:s_]
                for a in range(0, len(hdr) - 31):
                    if hdr[a:a + 32] == r:
                        rot.append((s_, bhex(r), a))
                        break
            self.k["sync_rotations"] = rot
            cell["anchor_bits"] = "".join(map(str, w[-24:]))
            self.find("sync_reanchored", "DERIVED", "sync re-anchored to the 32 bits before the block: %s (was %s); "
                      "rotations also present in the header: %s" % (self.k["sync"], old, [r[1] for r in rot]),
                      {"sync": self.k["sync"], "previous": old, "rotations": rot}, [best.get("aid")])

    @staticmethod
    def period_runs(times, gap_us=1_000_000):
        """period per CONTIGUOUS run of arrival times (a new run after a jump > gap or a clock step back: another
        recording, a device reset); the longest run with an estimate is reported, the others listed"""
        runs, cur = [], []
        for t in times:
            if cur and (t < cur[-1] or t - cur[-1] > gap_us):
                runs.append(cur)
                cur = []
            cur.append(t)
        if cur:
            runs.append(cur)
        ests = [(len(r), an.period_estimate(r)) for r in runs]
        ests = [(n, e) for n, e in ests if e]
        if not ests:
            return None, []
        ests.sort(key=lambda x: -x[0])
        return ests[0][1], [{"frames": n, "period_us": round(e["period_us"], 2), "se_us": round(e["se_us"], 2),
                             "per_dwell": e["packets_per_dwell"]} for n, e in ests]

    def block_capture_bytes(self, cell=None):
        """shortest capture (bytes after the configured sync) that holds the whole checked frame / coded block"""
        cell = cell or self.k["cell"]
        if cell.get("kind") == "xn297":
            # the nRF24's whole 32-byte window: the frame length was measured on the frames that established the framing
            # (often the transmitter alone / bind), and the bound link can send longer payloads (first hardware session:
            # an 8-byte bind payload; 12-byte link payloads are usual in this family). A shorter capture would cut them.
            return 32
        if cell.get("kind") == "plain":
            end = max([cell["frame_end_rel_bits"]] + [v["frame_end_rel_bits"] for v in self.k.get("cell_variants", [])])
            return self.model.min_capture_bytes(end + (8 if cell.get("align") == "preamble" else 0))
        return self.model.min_capture_bytes(self.k.get("sync_offset_bits", cell["offset_bits"]) + 8 * cell["coded_bytes"])

    def q_membership(self, cands, nb, extra=()):
        """the validated configuration on every energy candidate of this phase (and channels the frames themselves
        advertise): which channels carry the link's frames, and in which role (emitters.analyse_session)"""
        chans = []
        for c in [c["channel"] for c in cands[:10]] + list(extra):
            if c not in chans:
                chans.append(c)
        # the candidate list keeps one channel per local maximum, so a hop channel next to another one (within 2 MHz)
        # is hidden behind its neighbour. Channels beside a candidate that are about as strong (within 6 dB) cannot be
        # leakage of it and are tested too; every other channel that rose with the link is reported as not tested.
        sv = [(k, v) for k, v in (self.k.get("surveys") or {}).items() if k[0] == self.phase]
        on = sv[-1][1][1] if sv else {}
        off = self.k.get(("off", sv[-1][0][1], sv[-1][0][2]), (None, {}))[1] if sv else {}
        near = []
        for c in list(chans):
            for d in (-2, -1, 1, 2):
                n_ = c + d
                if n_ in on and c in on and n_ not in chans and n_ not in near and on[n_]["max"] >= on[c]["max"] - 6:
                    near.append(n_)
        chans += near[:12]
        rose = sorted(c for c, v in on.items() if v["max"] - off.get(c, {"max": -110})["max"] >= 6)
        self.decide("Q6 membership", "derived configuration on %s" % chans, "which energy candidates%s carry the same "
                    "frames, and whether they are hop channels or copies" % (
                        " and advertised channels %s" % list(extra) if extra else "") + (
                        "; %s added: beside a candidate and about as strong" % near[:12] if near else ""))
        obs, per, allout = [], {}, []
        for ch in chans:
            aid, caps, res = self.raw("Q6 membership", ch, self.k["sync"], nb, "membership", seconds=2)
            if res.get("outcome") != "completed":
                continue
            out, st = self.transfer(caps)
            for o in out:
                o["ch"] = ch
            allout += out
            obs.append({"channel": ch, "raw": len(caps), "duration_s": None, "_out": out})
            per[ch] = (aid, len(out))
        fk = family_keys([o["plaintext"] for o in allout])
        for ob in obs:
            ob["frames"] = [{"t": o["t"], "rssi": o.get("rssi"), "key": fk[o["plaintext"]], "verr": o["viterbi_errors"]}
                            for o in ob.pop("_out")]
        self.k.setdefault("decoded", {})["membership"] = allout
        if not obs:
            return None
        res = EM.analyse_session(obs, min_frames=3)
        roles = [r for f in res["families"].values() for r in f["roles"]]
        hop = sorted(r["channel"] for r in roles if r["role"] == "hop_channel")
        untested = [c for c in rose if c not in per]
        self.find("membership_" + str(self.phase), "MEASURED", "frames of the link on %s; roles %s; nothing on %s; channels whose "
                  "level rose with the link but were NOT tested: %s" % (
            sorted(c for c, v in per.items() if v[1]), {r["channel"]: r["role"] for r in roles},
            sorted(c for c, v in per.items() if not v[1]), untested or "none"),
            {"roles": roles, "hop_set": hop, "per_channel": {str(c): v[1] for c, v in per.items()},
             "tested": sorted(per), "added_beside_candidates": near[:12], "rose_not_tested": untested,
             "devices": res["devices"]}, [v[0] for v in per.values()])
        return res

    def framing_alternatives(self, link_ch, nb):
        """alternative framing experiments before a check is declared unresolved (each one recorded):
          A1 the preamble-type sync with the longest capture: the header and the block in one family, independent of
             the derived word;
          A2 a rotation of the derived word (alignment-equivalent configured word)"""
        sy, al = self.k.get("rate_sync", PRE8)
        self.decide("Q6 framing", "A1 preamble-sync 64-byte capture on ch %d" % link_ch, "framing not validated after "
                    "the derived word: capture header and block together after the preamble-type sync")
        aid, caps, res = self.raw("Q6 framing", link_ch, sy, 64, "alternative framing A1 (preamble sync)", alt=al)
        if res.get("outcome") == "completed" and caps:
            fams, n = self.isolate(caps, key_bits=24)
            if fams:
                old = self.k["sync"]
                self.k["sync"], self.k["sync_alt"] = sy, al
                cell = self.q_framing("link_preamble", fams[0], aid)
                if cell:
                    if cell.get("kind") != "plain":      # an uncoded cell is located by its own frame offsets
                        self.k["sync_offset_bits"] = cell["offset_bits"]
                    return cell
                self.k["sync"], self.k["sync_alt"] = old, None
        else:
            self.k.setdefault("framing_next", []).append("preamble-sync (%s/%s) 64-byte capture, link channel, controls "
                                                         "sweeping" % (sy, al))
        for s_, w, a in (self.k.get("sync_rotations") or [])[:1]:
            self.decide("Q6 framing", "A2 rotated word %s" % w, "alignment-equivalent configured word")
            aid, caps, res = self.raw("Q6 framing", link_ch, w, nb, "alternative framing A2 (rotated word)")
            if res.get("outcome") == "completed" and caps:
                cell = self.q_framing("link_rotated", caps, aid)
                if cell:
                    return cell
        self.k.setdefault("framing_next", []).append("capture during a control SWEEP on the link channel with the "
                                                     "derived word")
        return None

    def structural_continue(self, ch0, link_ch, sync, nb, caps_l):
        """without a validated check: timing from the dominant structural family, and the receiver-alone phase
        searched structurally (families that are not the transmitter's)"""
        fams, n = self.isolate(caps_l)
        if fams:
            per, runs = self.period_runs([c["t"] for c in fams[0]])
            if per:
                self.find("timing_structural", "MEASURED", "ch %d dominant family (%d of %d captures): period %.1f us, "
                          "%.2f per dwell (undecoded)" % (link_ch, len(fams[0]), n, per["period_us"],
                                                         per["packets_per_dwell"]), {"period": per, "runs": runs},
                          sorted({c.get("_aid") for c in fams[0] if c.get("_aid")}))       # cites its captures
        tx_keys = {tuple(an.to_bits(f[0]["data"])[:24]) for f in fams}
        self.set_phase("rx_only", "Transmitter OFF. Receiver (aircraft) ON, nothing else changed.")
        found, searched = {}, []
        for ch in sorted({c for x in (ch0, link_ch) for c in range(x - 2, x + 3) if 0 <= c <= 83}):
            aid, caps, res = self.raw("Q11 emitters", ch, sync, nb, "receiver search (structural)", seconds=3)
            if res.get("outcome") == "completed":
                searched.append(aid)
            fr, m = self.isolate(caps)
            other = [f for f in fr if tuple(an.to_bits(f[0]["data"])[:24]) not in tx_keys]
            if other:
                lv = statistics.median([c["rssi"] for c in other[0] if c.get("rssi") is not None] or [-127])
                found[ch] = (aid, len(other[0]), lv)
        if found:
            best = max(found, key=lambda c: (found[c][2], found[c][1]))
            self.find("receiver_emission_structural", "MEASURED", "with the transmitter off, a structural family not "
                      "seen from the transmitter: strongest on ch %d (%d captures, %s dBm); per channel %s (undecoded)"
                      % (best, found[best][1], found[best][2], {c: v[1:] for c, v in found.items()}),
                      {"channels": {str(c): v[1:] for c, v in found.items()}}, [v[0] for v in found.values()])
        else:
            # a negative result is a measurement only over the captures that completed; none completed -> unresolved
            self.find("receiver_emission_structural", "MEASURED" if searched else "UNRESOLVED",
                      ("no structural family with the receiver alone near ch %s (%d completed captures)" % (sorted({ch0, link_ch}), len(searched)))
                      if searched else "receiver-alone search made no completed capture", {"searched_captures": len(searched)}, searched)

    def _accept_fec(self, name, cell, res, caps, aid):
        pre = bits_of(self.k["sync"]) + an.to_bits(caps[0]["data"])[:cell["offset_bits"]]
        cell["anchor_bits"] = "".join(map(str, pre[-24:]))
        self.k["cell"] = cell
        self.find("framing", "DERIVED", "rate-1/2 K=3 conv + 4x4 interleave + PN9 (%s), %d coded / %d plaintext "
                  "bytes, %s %s, effective init %s; %d distinct frames valid, P<=%.1e" % (
                      "bit-reversed" if cell["pn9_bit_reversed"] else "normal", cell["coded_bytes"],
                      cell["plaintext_bytes"], cell["crc"], cell["crc_field"], cell["effective_init"],
                      cell["distinct_frames_valid"], cell["p_after_bonferroni"]),
                  {k: v for k, v in cell.items() if k != "examples"} | {"examples": cell["examples"][:2],
                                                                       "fallback_used": res.get("fallback_used")}, [aid])
        return cell

    # ================================================================== Q8 transfer
    def transfer(self, caps, cell=None, sync=None):
        """decode captures with an accepted configuration found elsewhere: the block is located after the anchor
        (the 24 bits before the block in the validated family) in (configured sync + captured bits)"""
        cell = cell or self.k["cell"]
        if cell.get("kind") == "xn297":
            return self.transfer_xn297(caps, cell)
        if cell.get("kind") == "plain":
            return self.transfer_plain(caps, cell, sync)
        anchor = [int(x) for x in cell["anchor_bits"]]
        nb, rev = cell["coded_bytes"], cell["pn9_bit_reversed"]
        poly, refl, eff = int(cell["crc_poly"], 16), cell["crc_reflected"], int(cell["effective_init"], 16)
        out, tested = [], set()
        for c in caps:
            if "data" not in c:
                continue
            bits = bits_of(c.get("_sync", "")) + an.to_bits(c["data"])
            best = None
            for i in range(0, min(96, len(bits) - 24)):
                if bits[i:i + 24] != anchor:
                    continue
                j = i + 24
                if len(bits) - j < 8 * nb:
                    continue
                blk = fs._bytes(bits[j:j + 8 * nb])
                tested.add(blk)
                fr = decode_cc2500_fec_interleaved(blk, pn9_bit_reversed=rev)
                if fr is None:
                    continue
                pt = bytes(fr.plaintext)
                rx = (pt[-2] << 8 | pt[-1]) if cell["crc_field"] == "big" else (pt[-1] << 8 | pt[-2])
                ok = fs._crc(pt[:-2], poly, eff, refl) == rx
                if ok and (best is None or fr.viterbi_errors < best[1]):
                    best = (pt, fr.viterbi_errors, bits[:j], j - 4 * len(c.get("_sync", "")), bits[j:j + 64])
            if best:
                out.append({**{k: v for k, v in c.items() if not k.startswith("_")}, "plaintext": best[0],
                            "viterbi_errors": best[1], "aid": c.get("_aid"), "pre_bits": best[2],
                            "sync_hex": c.get("_sync"), "alt_hex": c.get("_alt"), "data_bits_before": best[3],
                            "block_head": best[4]})
        distinct = len({o["plaintext"] for o in out})
        # chance: each DISTINCT block tested passes a 16-bit check by chance with 2^-16 (identical captures are one
        # test); h distinct valid plaintexts among T distinct tests: P <= C(T, h) 2^(-16 h)
        T = max(1, len(tested))
        try:
            p = min(1.0, math.comb(T, distinct) * 2.0 ** (-16 * distinct)) if distinct else 1.0
        except OverflowError:
            p = 0.0
        return out, {"captures": len(caps), "valid": len(out), "distinct_plaintexts": distinct, "distinct_blocks_tested": T,
                     "p_chance_upper": p, "hypothesis": "pre-specified (configuration validated on another family)"}

    ORDER_FRAME_TYPES = True      # tests switch this off to put frames of two lengths into the guided steps

    def transfer_xn297(self, caps, cell):
        """XN297 chip-family frames (captured after the chip preamble 71 0F 55): each capture is decoded with the
        family's own frame check (scrambled or not, plain or enhanced, address length as validated); a frame is kept
        when its check closes AND its address is the cell's address. Frames of other addresses that close the check
        are counted apart (another emitter, or this transmitter after a change of address). The plaintext is the
        payload (the check is the chip's and is not part of it)."""
        xp = os.path.join(HERE, "..", "xn297probe")
        if xp not in sys.path:
            sys.path.append(xp)
        import xn297_py  # noqa: PLC0415
        out, tested, other = [], 0, Counter()
        seen = set()
        for c in caps:
            if "data" not in c:
                continue
            tested += 1
            hit = None
            for r in xn297_py.probe(bytes(c["data"]), max_out=8):
                if r["scramble"] != cell["scrambled"] or r["enhanced"] != cell["enhanced"]:
                    continue
                if r["addr_len"] == cell["address_bytes"] and r["addr"] == cell["address"]:
                    hit = r
                    break
                if r["addr_len"] == cell["address_bytes"]:
                    other[r["addr"]] += 1
            if not hit:
                continue
            pt = bytes.fromhex(hit["payload"])
            seen.add(pt)
            out.append({"plaintext": pt, "t": c.get("t"), "rssi": c.get("rssi"), "aid": c.get("_aid"), "pre_bits": [],
                        "viterbi_errors": 0, "line": c.get("line"), "rpd": c.get("rpd")})
        # chance that random bits close the check under one of the probe's hypotheses AND carry the cell's address
        h = 2 * 3 * 33
        p1 = min(1.0, h * 2.0 ** -16 * 2.0 ** (-8 * cell["address_bytes"]))
        d = len(seen)
        # in logs: a long capture (thousands of frames) makes the binomial coefficient too large for a float
        n_ = max(tested, d)
        lp = (math.lgamma(n_ + 1) - math.lgamma(d + 1) - math.lgamma(n_ - d + 1) + d * math.log(p1)) if d and p1 > 0 else 0.0
        p = min(1.0, math.exp(min(0.0, lp))) if d else 1.0
        st = {"valid": len(out), "tested": tested, "distinct_plaintexts": d, "p_chance_upper": p,
              "hypothesis": "XN297 frame check, address %s (%d bytes)" % (cell["address"], cell["address_bytes"]),
              "other_addresses": dict(other.most_common(4)),
              "by_len": {str(k): v for k, v in sorted(Counter(len(o["plaintext"]) for o in out).items())}}
        if cell.get("op_len") is not None:
            # the operational (control) class of this identity: the frames that answer control questions; the other
            # classes (shorter replies, status frames) are counted apart and never stand in for it
            st["op_len"] = cell["op_len"]
            st["op_frames"] = sum(1 for o in out if len(o["plaintext"]) == cell["op_len"])
        return out, st

    def transfer_plain(self, caps, cell, sync=None):
        """uncoded frames: captures taken after the same sync (anchored), checked with the accepted CRC cell"""
        sync = sync or self.k.get("sync")
        same = [c for c in caps if "data" in c and c.get("_sync") == sync]
        fr, unmatched = [], []
        main = cell is self.k.get("cell")
        for rnd in (0, 1):
            cells = [cell] + (self.k.get("cell_variants", []) if main else [])
            if len(cells) > 1 and rnd == 0 and self.ORDER_FRAME_TYPES:
                # several frame types: a capture can close a shorter form by accident; the form that closes most
                # captures of this batch is tried first
                for c in same:
                    c["_bits"] = an.to_bits(c["data"])
                    c["_start"] = an.preamble_end(c["_bits"]) if cell.get("align") == "preamble" else 0
                score = [sum(1 for c in same if an.frames_with(cl, [c])) for cl in cells]
                cells = [cl for _, _, cl in sorted(zip([-x for x in score], range(len(cells)), cells), key=lambda t: t[:2])]
            unmatched = []
            for c in (same if rnd == 0 else todo):
                c["_bits"] = an.to_bits(c["data"])
                c["_start"] = an.preamble_end(c["_bits"]) if cell.get("align") == "preamble" else 0
                for cl in cells:
                    got = an.frames_with(cl, [c])
                    if got:
                        for f in got:
                            f["_aid"] = c.get("_aid")
                            fr.append(f)
                        break
                else:
                    unmatched.append(c)
            todo = unmatched
            # frames after the same sync that the validated check does not close: another frame TYPE of the same
            # framing (same check and transform, another length)? Searched over the length only.
            if rnd == 1 or not main or len({bytes(c["data"]) for c in unmatched}) < 6:
                break
            v = self.length_variant(cell, unmatched)
            if not v:
                break
            self.k.setdefault("cell_variants", []).append(v)
        out = []
        for f in fr:
            cov = f["covered"]
            pt = fs._bytes(cov + [0] * ((-len(cov)) % 8))
            out.append({**{k: v for k, v in f.items() if k != "_aid"}, "plaintext": pt, "viterbi_errors": 0,
                        "aid": f.get("_aid"), "pre_bits": [],
                        "sync_hex": self.k.get("sync"), "alt_hex": None, "data_bits_before": cell["start_rel_bits"],
                        "block_head": []})
        distinct = len({o["plaintext"] for o in out})
        T = max(1, len({bytes(c["data"]) for c in same}))
        try:
            p = min(1.0, math.comb(T, distinct) * 2.0 ** (-cell["crc_bits"] * distinct)) if distinct else 1.0
        except OverflowError:
            p = 0.0
        return out, {"captures": len(caps), "valid": len(out), "distinct_plaintexts": distinct,
                     "distinct_blocks_tested": T, "p_chance_upper": p,
                     "hypothesis": "pre-specified (configuration validated on another capture)"}

    def length_variant(self, cell, caps):
        """the accepted check with another covered length on captures it does not close. Only the length is free
        (byte steps), so few hypotheses are tried; accepted when at least half of the distinct captures (and >= 3)
        close and the Bonferroni-corrected chance is below 1e-3."""
        distinct = list({bytes(c["data"]): c for c in caps}.values())[:40]
        n, w = len(distinct), cell["crc_bits"]
        longest = min(len(c["_bits"]) - c["_start"] for c in distinct) - cell["start_rel_bits"] - w
        have = {cell["covered_bits"]} | {v["covered_bits"] for v in self.k.get("cell_variants", [])}
        tried, best = 0, None
        for L in range(cell["covered_bits"] % 8 or 8, longest + 1, 8):
            if L in have or L < 16:
                continue
            tried += 1
            h = len(an.frames_with(dict(cell, covered_bits=L), distinct))
            if best is None or h > best[0]:
                best = (h, L)
        if not best or best[0] < max(3, 0.5 * n) or an.binom_tail(n, 2.0 ** -w, best[0]) * tried >= 1e-3:
            return None
        h, L = best
        v = dict(cell, covered_bits=L, frame_end_rel_bits=cell["start_rel_bits"] + L + w, distinct_frames_closing=h,
                 distinct_frames=n, variant_of=cell["covered_bits"])
        self.find("frame_length_variant_%d" % L, "DERIVED", "a second frame type of the same framing: the validated check "
                  "(%s, %s, same start) closes over %d bits on %d of %d distinct captures that the %d-bit form does not "
                  "close; %d lengths tried" % (cell["crc"], cell["transform"], L, h, n, cell["covered_bits"], tried),
                  {"covered_bits": L, "closing": h, "distinct": n, "lengths_tried": tried},
                  sorted({c.get("_aid") for c in caps if c.get("_aid")}))
        return v

    # ================================================================== embedded check search
    def inner_check(self, pts):
        """second check inside the plaintext: CRC-16 variants over a contiguous range, result in two bytes
        (any positions outside the range); init solved per frame (affine), accepted when >= 3 distinct frames agree"""
        pts = sorted(set(pts))
        if len(pts) < 4:
            return None
        n = min(len(p) for p in pts)
        pts = [p[:n] for p in pts]
        varying = [i for i in range(n) if len({p[i] for p in pts}) > 1]     # a check byte varies with the content
        best = None
        for hi, lo in itertools.permutations(varying, 2):
            for a in range(0, n):
                for b in range(a + 2, n + 1):
                    if a <= hi < b or a <= lo < b:
                        continue
                    for name, poly, refl in fs.CRC_VARIANTS:
                        inits = Counter()
                        for p in pts:
                            i = fs.solve_init(p[a:b], p[hi] << 8 | p[lo], poly, refl)
                            if i is not None:
                                inits[i] += 1
                        if not inits:
                            continue
                        init, h = inits.most_common(1)[0]
                        if h >= 4 and h >= 0.97 * len(pts) and (best is None or (b - a) > best["cover_len"]):
                            best = {"hi": hi, "lo": lo, "cover": [a, b], "cover_len": b - a, "crc": name,
                                    "poly": poly, "refl": refl, "effective_init": "0x%04X" % init, "frames": h}
        if best:
            # constant leading bytes fold into the init: find the standard form (a later start with a standard init)
            a, b = best["cover"]
            for a2 in range(a, b - 1):
                for std in (0xFFFF, 0x0000):
                    if sum(fs._crc(p[a2:b], best["poly"], std, best["refl"]) == (p[best["hi"]] << 8 | p[best["lo"]])
                           for p in pts) >= 0.97 * len(pts):
                        best["standard_form"] = {"cover": [a2, b], "init": "0x%04X" % std}
                        break
                if "standard_form" in best:
                    break
        return best

    # ================================================================== Q9 fields
    def q_fields(self, ch, rest_pts):
        if not self.controls:
            self.find("fields", "UNRESOLVED", "no controls declared by the operator: guided steps skipped", {}, [])
            return
        nb = self.k["len_link"]
        per_step = {"rest": rest_pts}
        timed = []                      # (t, plaintext) over all guided steps, for byte roles
        evid, not_done = [], []
        guided = (self.k.get("cell") or {}).get("kind") == "xn297"
        skipped = []
        self.k["rest_ref"] = list(rest_pts or [])
        self.k["guided_prev"] = None
        for cname, kind in self.controls:
            steps = CONTROL_STEPS.get(kind, [])
            if guided and steps and cname in self.optional:
                n = control_name(cname)
                if not self.set_phase("offer_%s" % cname, "Optional: %s%s. Record it, or press Skip if your transmitter has "
                                      "no such control." % (n[0].upper(), n[1:])):
                    skipped.append(cname)
                    continue
            for pos, txt in steps:
                ctl = {cname: pos}
                phase = "link_%s_%s" % (cname, pos)
                if guided:
                    aid, caps, res, ch = self.guided_step(cname, kind, pos, txt, ch, nb)
                else:
                    self.set_phase(phase, move_prompt(cname, pos, txt), ctl)
                    aid, caps, res = self.raw("Q9 fields", ch, self.k["sync"], nb, "guided step %s=%s" % (cname, pos))
                if res.get("outcome") == "completed":
                    evid.append(aid)                 # positive evidence: only acquisitions that completed
                else:                                # a corpus gap / refusal is recorded, never cited as evidence
                    not_done.append({"step": "%s=%s" % (cname, pos), "capture": aid, "outcome": res.get("outcome"),
                                     "note": res.get("note")})
                out, st = self.transfer(caps)
                kept = self.step_frames(out, rest_pts)
                timed += [(o["t"], o["plaintext"]) for o in kept if "t" in o]
                per_step["%s=%s" % (cname, pos)] = [o["plaintext"] for o in kept]
        # attribution by CONTRAST BETWEEN THE POSITIONS OF ONE CONTROL (total-variation distance of each byte's value
        # distribution between e.g. LEFT and RIGHT): robust to a rest reference taken at another time and to frames
        # of other emitters mixed into a step (both seen on the real corpus)
        # FEC plaintexts end with the two check bytes; uncoded plaintexts are the covered bytes only
        L = min((len(p) for v in per_step.values() for p in v), default=2) - (0 if self.k["cell"].get("kind") in ("plain", "xn297") else 2)

        def tvd(a, b, i):
            ca, cb = Counter(p[i] for p in a), Counter(p[i] for p in b)
            na, nb_ = sum(ca.values()) or 1, sum(cb.values()) or 1
            return 0.5 * sum(abs(ca[k] / na - cb[k] / nb_) for k in set(ca) | set(cb))
        # frames of another length can be mixed into a step (another frame type, or a chance closure of a shorter
        # form): the comparison uses the frames of the most common length only, and says how many it left out
        lens = Counter(len(p) for v in per_step.values() for p in v)
        mixed = {}
        if len(lens) > 1:
            keep_len = lens.most_common(1)[0][0]
            mixed = {"kept_length": keep_len, "left_out": {str(k): n for k, n in lens.items() if k != keep_len}}
            per_step = {k: [p for p in v if len(p) == keep_len] for k, v in per_step.items()}
            L = keep_len - (0 if self.k["cell"].get("kind") in ("plain", "xn297") else 2)

        def separate(a, b, i):
            """do the two held positions sit at different values? A hand on a stick jitters and a step can include the
            movement into position (both seen on the real corpus), so each position is a cluster with a tail, not one
            value; a counter or check byte is spread over the whole range in both. Separate = the medians differ by at
            least half of the wider interquartile range."""
            st = []
            for src in (a, b):
                v = sorted(p[i] for p in src)
                if not v:
                    return False
                n = len(v) - 1
                st.append((v[n // 2], v[(3 * n) // 4] - v[n // 4]))
            d = abs(st[0][0] - st[1][0])
            return d > 0 and d >= 0.5 * max(st[0][1], st[1][1])
        ctl_steps = defaultdict(list)
        for k, v in per_step.items():
            if k != "rest" and v:
                ctl_steps[k.split("=")[0]].append(v)
        contrast = {}
        rest = per_step.get("rest") or []
        single = sorted(c for c, v in ctl_steps.items() if len(v) == 1 and rest)
        for i in range(max(0, L)):
            contrast[i] = {c: round(tvd(v[0], v[1], i), 3) for c, v in ctl_steps.items() if len(v) >= 2}
            # a control with ONE answered position is contrasted with rest (weaker: rest may be from another time)
            contrast[i].update({c: round(tvd(ctl_steps[c][0], rest, i), 3) for c in single})
        assigned, checks, unsteady = {}, [], []
        for i, d in contrast.items():
            hi = [c for c, x in d.items() if x >= 0.5]
            # a byte that follows a HELD control sits in a different value range in each position. A counter or sequence
            # byte also differs between two captures (other values at another time) but fills the same range in both.
            if len(hi) == 1:
                c = hi[0]
                pair = ctl_steps[c][:2] if len(ctl_steps[c]) >= 2 else [ctl_steps[c][0], rest]
                if not separate(pair[0], pair[1], i):
                    unsteady.append(i)
                    hi = []
            if len(hi) == 1:
                assigned.setdefault(hi[0], []).append(i)
            elif len(hi) > 1:
                checks.append(i)
        label = "UNRESOLVED" if not assigned else "INFERRED" if any(c in single for c in assigned) else "MEASURED"
        self.find("fields", label, "bytes following each control: %s; bytes changing with several controls (checks / "
                  "mixes): %s%s%s%s" % (assigned, checks, "; %s contrasted with rest only (one position answered)" % single
                                         if single else "",
                                         "; bytes %s differ between two captures but are spread over the same values in both (counter-like): not attributed" % unsteady
                                         if unsteady else "",
                                         "; %d frames of another length left out" % sum(mixed["left_out"].values()) if mixed else ""),
                  {"assigned": assigned, "multi_control_bytes": checks, "varying_not_attributed": unsteady, "mixed_lengths": mixed,
                   "rule": "a byte is assigned to a control when its value distribution differs between two held positions "
                           "(total variation >= 0.5) and the medians of the two positions differ by at least half of the wider "
                           "interquartile range; bytes that change with more than one control are listed as checks/mixes",
                   "contrast_tvd": {str(i): d for i, d in contrast.items() if any(x >= 0.2 for x in d.values())},
                   "frames_per_step": {k: len(v) for k, v in per_step.items()}, "steps_not_completed": not_done,
                   **({"skipped_by_operator": skipped} if skipped else {})}, list(evid))
        self.control_fields(ch, nb, per_step, L, list(evid))
        # byte roles over the whole guided sequence: constant / state / dominant-with-episodic-variants / variable
        if len(timed) >= 30:
            roles = byte_roles.classify(timed)
            flagged = {i: r for i, r in roles.items() if r["role"] in ("state", "dominant")}
            self.find("byte_roles", "MEASURED" if flagged else "INFERRED",
                      byte_roles.summary(roles) + ("" if flagged else " (no held-state bytes seen during this sequence)"),
                      {"roles": {str(i): r for i, r in roles.items()}, "frames": len(timed)}, list(evid))
        self.set_phase("link_rest", "All controls back to rest: sticks centred, throttle at minimum. Transmitter and aircraft stay ON.")

    def step_frames(self, out, rest_pts):
        """the frames of a guided step that belong to the link. XN297: the transfer kept only frames that close the chip
        check AND carry the link's address (validated framing + transmitter identity); the frame class is the payload
        length, unified later by the length rule. No constant first byte is assumed: a sequence byte can sit there (S03
        A062: a first-byte filter kept 5 of 105 validated link frames). Other framings have no address in the cell: the
        first byte of the rest frames stays the discriminator there."""
        cell = self.k.get("cell") or {}
        if cell.get("kind") == "xn297":
            op = cell.get("op_len")
            return [o for o in out if op is None or len(o["plaintext"]) == op]
        if not rest_pts:
            return list(out)
        lead = rest_pts[0][:1]
        return [o for o in out if o["plaintext"][:1] == lead]

    @staticmethod
    def movement(step, rest, share=0.4):
        """did the requested control change the frames? Bytes that are steady at rest (one value in >= 80 % of the rest
        frames, at most 4 values) and take another value in >= `share` of the step's frames (and in at least 3 frames:
        a momentary action shows in a few frames only). Bytes that vary at rest
        (sequence, counter, check over them) are not evidence of a movement."""
        if not step or not rest:
            return None
        n = min(min(map(len, step)), min(map(len, rest)))
        out = []
        for i in range(n):
            rc = Counter(p[i] for p in rest)
            top, cnt = rc.most_common(1)[0]
            if len(rc) > 4 or cnt < 0.8 * len(rest):
                continue
            if sum(p[i] != top for p in step) >= max(3, share * len(step)):
                out.append(i)
        return out

    PRE_MAX_S = 90          # bound of one continuous pre-action recording (operator reading the instruction)

    def _continuous(self):
        inner = getattr(self.inst, "inner", self.inst)
        return inner if hasattr(inner, "stop_when") and not getattr(self.inst, "virtual_time", True) else None

    def waiting_prompt(self, phase, prompt, ch, nb, label, controls=None):
        """an instruction the operator reads before an action. On a live module the link keeps being recorded while it
        is shown (pre-action / neutral interval, kept as its own labelled capture, never counted as the action), and
        the capture is left running so the action's capture continues it without a gap. Returns (answer, continuing)."""
        inner = self._continuous()
        if inner is None:
            return self.set_phase(phase, prompt, controls), False
        import threading  # noqa: PLC0415
        ev, box = threading.Event(), {}
        inner.stop_when = ev.is_set
        req = {"kind": "rxraw", "rate": self.k["rate"], "ch": ch, "sync": self.k["sync"], "alt": None, "len": nb,
               "seconds": self.PRE_MAX_S, "min_dbm": -75, "keep_running": True, "segment": "pre-action"}
        th = threading.Thread(target=lambda: box.update(r=self.acquire("Q9 pre-action", req, "%s: recording while the "
                                                                       "instruction is read (pre-action, controls as before)" % label)))
        th.start()
        time.sleep(0.3)
        try:
            ok = self.set_phase(phase, prompt, controls)
        finally:
            ev.set()
            th.join()
            inner.stop_when = None
        aid, lines, res = box.get("r", (None, [], {}))
        if aid:
            caps = an.parse_raw(lines)
            out, st = self.transfer(caps)
            rec = next((r for r in self.acq if r["id"] == aid), None)
            if rec is not None:
                rec["link_quality"] = dict(link_quality(caps, st), step="pre-action", label=label, ch=ch)
        return ok, bool(res.get("continuous", {}).get("left_running"))

    def guided_step(self, cname, kind, pos, txt, ch, nb):
        """one guided step of an XN297 link: the capture is armed BEFORE the action is asked for; the capture is judged on
        the link's own identity frames; a capture that is not useful gets a channel re-check (off-channel / empty), one
        corrective instruction and the choice to record it again (at most 2 repeats). Every attempt is kept as a raw
        capture; the attempt with the most identity frames is used."""
        instr = action_prompt(cname, kind, pos, txt)
        secs = max(self.secs, self.step_seconds.get(kind, 6))
        prev = self.k.get("guided_prev")
        back = ""
        if prev and prev[0] != cname:
            # the preceding control goes back to neutral before the next one is moved
            back = "First put %s back to %s. " % (control_name(prev[0]), "its rest position, all the way down" if prev[1] == "oneway"
                                                 else "the centre and let go" if prev[1] == "centred"
                                                 else "where it was at the start" if prev[1] in ("switch3", "trim") else "rest")
            if prev[1] in ("press", "hold", "free"):
                back = ""
        self.k["guided_prev"] = (cname, kind)
        _ok, cont = self.waiting_prompt("ready_%s_%s" % (cname, pos), "%sNext: %s Press Record: the recording starts first, "
                                        "then this page says NOW." % (back, instr), ch, nb, "%s=%s" % (cname, pos), {cname: pos})
        best, attempt = None, 0
        while True:
            aid, caps, res = self.raw("Q9 fields", ch, self.k["sync"], nb, "guided step %s=%s (attempt %d)" % (cname, pos, attempt + 1),
                                      seconds=secs, during=("link_%s_%s" % (cname, pos), "NOW: " + instr),
                                      extra={"continue_previous": True, "segment": "action"} if cont else None)
            ng_caps = self.ng_action(aid, ch, secs)
            if ng_caps is not None:
                caps = ng_caps
            out, st = self.transfer(caps)
            q = dict(link_quality(caps, st), ch=ch, step="%s=%s" % (cname, pos), attempt=attempt + 1)
            # does the recording answer the experiment: did the requested control change the frames?
            mv = self.movement([o["plaintext"] for o in self.step_frames(out, self.k.get("rest_ref"))], self.k.get("rest_ref") or [],
                               0.4 if kind in ("centred", "oneway", "switch3") else 0.0)
            q["changed_bytes"] = mv
            if mv is not None and not mv and q["verdict"] == "useful" and kind in ("centred", "oneway"):
                q["verdict"] = "no_change"
            rec = next((r for r in self.acq if r["id"] == aid), None)
            if rec is not None:
                rec["link_quality"] = q
            if best is None or (q["verdict"] == "useful", q["identity_frames"]) > (best[3]["verdict"] == "useful", best[3]["identity_frames"]):
                best = (aid, caps, res, q)
            if q["verdict"] == "useful" or attempt >= 2 or res.get("outcome") not in ("completed", None):
                break
            if q["verdict"] in ("off_channel", "empty"):
                ch = self.recheck_channel(ch, nb)
            attempt += 1
            ok, cont = self.waiting_prompt("retry_%s_%s_%d" % (cname, pos, attempt), corrective(q), ch, nb,
                                           "%s=%s retry %d" % (cname, pos, attempt), {cname: pos})
            if not ok:
                break
        self.decide("Q9 step quality", "%s=%s: %s" % (cname, pos, best[3]["verdict"]),
                    "%d identity frames in the best of %d attempt(s) on ch %d" % (best[3]["identity_frames"], attempt + 1, ch))
        return best[0], best[1], best[2], ch

    def recheck_channel(self, ch, nb):
        """reception got worse: short captures on the best-ranked link channels (membership), keep the channel with the
        most identity frames"""
        rank = [c for c in (self.k.get("link_rank") or []) if c != ch][:3]
        counts = {}
        for c in [ch] + rank:
            aid, caps, res = self.raw("Q9 channel re-check", c, self.k["sync"], nb, "channel re-check after a poor capture",
                                      seconds=1.5)
            out, st = self.transfer(caps)
            counts[c] = st.get("op_frames", st.get("valid", 0))      # operational-class frames only
            rec = next((r for r in self.acq if r["id"] == aid), None)
            if rec is not None:
                rec["link_quality"] = dict(link_quality(caps, st), ch=c, step="channel re-check")
        best = max(counts, key=lambda c: (counts[c], c == ch))
        self.decide("Q9 channel re-check", "guided steps on ch %d" % best, "identity frames in 1.5 s: %s" % counts)
        return best if counts[best] else ch

    def control_fields(self, ch, nb, per_step, L, evid):
        """sub-byte attribution (control_attrib): packed / signed / inverted / multi-byte values, mixes, flags,
        counters and checks. When the evidence cannot decide (two positions; adjacent fields that may be one value; a
        field seen once), the next discriminating control experiment is run (intermediate positions, a move away and
        back), within the acquisition budget, and the analysis is repeated once."""
        import control_attrib as CA  # noqa: PLC0415
        rest_ref = per_step.get("rest") or next((v for v in per_step.values() if v), [])
        fd = {f["id"]: f for f in self.findings}
        ic = (fd.get("inner_check") or {}).get("value") or {}
        known = [{"bytes": [ic["hi"], ic["lo"]], "check": ic.get("crc"), "source": "inner_check finding"}] if "hi" in ic else []
        bf = ((fd.get("fields") or {}).get("value") or {}).get("assigned") or {}
        akw = {"known_checks": known, "byte_fields": bf}
        res = CA.analyse(per_step, self.controls, L, **akw)
        evid = list(evid)                       # own copy: the caller's evidence list is never changed here
        ran, failed = [], []
        if res["requests"] and len(self.acq) + 6 < self.budget_acq:
            kinds = dict(self.controls)
            for q in res["requests"]:
                for pos in q["positions"]:
                    txt = dict(CA.EXTRA_STEPS.get(kinds[q["control"]], [])).get(pos) or pos.upper()
                    key = "%s=%s" % (q["control"], pos)
                    if q["action"] == "repeat_position":
                        self.set_phase("link_rest", "All controls back to rest: sticks centred, throttle at minimum. Transmitter and aircraft stay ON.")
                        txt = {"full": "FULL", "right": "full RIGHT", "left": "full LEFT", "half": "HALF"}.get(pos, pos.upper())
                        key += "#2"
                    if key in per_step:
                        continue
                    self.decide("Q9b control experiment", "%s %s -> %s" % (q["action"], q["control"], pos), q["why"])
                    self.set_phase("link_%s_%s" % (q["control"], pos), move_prompt(q["control"], pos, txt),
                                   {q["control"]: pos})
                    aid, caps, r9 = self.raw("Q9b control experiment", ch, self.k["sync"], nb, "%s %s=%s" % (q["action"], q["control"], pos))
                    if r9.get("outcome") != "completed":
                        # an unsuccessful experiment (corpus gap, refusal, no response) is kept apart from the evidence
                        failed.append({"control": q["control"], "action": q["action"], "position": pos, "capture": aid,
                                       "outcome": r9.get("outcome"), "note": r9.get("note")})
                        continue
                    evid.append(aid)
                    out, _st = self.transfer(caps)
                    per_step[key] = [o["plaintext"] for o in self.step_frames(out, rest_ref)]
                    ran.append({"control": q["control"], "action": q["action"], "position": pos, "capture": aid,
                                "frames": len(per_step[key])})
            self.set_phase("link_rest", "All controls back to rest: sticks centred, throttle at minimum. Transmitter and aircraft stay ON.")
            if ran:
                res = CA.analyse(per_step, self.controls, L, **akw)
        conf = [f for f in res["fields"] if f["status"] == "REPRODUCED"]
        desc = "; ".join("%s: %d-bit %s%s%s at bit %d (bytes %s)%s" % (
            f["control"], f["width_bits"], "signed " if f["signed"] else "", "inverted " if f["inverted"] else "",
            f["bit_order"], f["start_bit"], f["bytes"], "" if f["status"] == "REPRODUCED" else " [%s]" % f["status"].lower())
            for f in res["fields"]) or "no field follows a control"
        extra = []
        if res["mixes"]:
            extra.append("mixes %s" % [(m["controls"], m["bytes"]) for m in res["mixes"]])
        if res["flags"]:
            extra.append("flags %s" % [(x["control"], "byte %d bit %d" % (x["bit"]["byte"], x["bit"]["bit"])) for x in res["flags"]])
        if res["counters"]:
            extra.append("counters at bytes %s" % [c["byte"] for c in res["counters"]])
        if res["checks"]:
            extra.append("checks %s" % [(c["byte"], c["check"]) for c in res["checks"]])
        if res["unresolved_encodings"]:
            extra.append("encoding not explained for %s" % [(u["control"], "bytes %s" % u["bytes"]) for u in res["unresolved_encodings"]])
        if res["repeats_not_independent"]:
            extra.append("%d repeat(s) not independent (same recording served twice)" % len(res["repeats_not_independent"]))
        if res["unexplained_varying_bytes"]:
            extra.append("varying bytes not explained %s" % res["unexplained_varying_bytes"])
        open_q = [q for q in res["requests"]]
        label = "MEASURED" if conf and len(conf) == len(res["fields"]) and not open_q and not res["unresolved_encodings"] else \
            "INFERRED" if res["fields"] else "UNRESOLVED"
        self.find("control_fields", label, desc + ("; " + "; ".join(extra) if extra else "") +
                  ("; control experiments run: %d" % len(ran) if ran else "") +
                  ("; experiments without data: %s" % [(x["control"], x["position"], x["outcome"]) for x in failed] if failed else "") +
                  ("; still needed: %s" % [(q["control"], q["action"]) for q in open_q] if open_q else ""),
                  dict(res, experiments_run=ran, experiments_not_completed=failed,
                       rule=CA.__doc__.strip().split("\n\n")[0]), evid)

    # ================================================================== Q10 timing
    def q_timing(self, ch):
        n = self.block_capture_bytes()
        self.decide("Q10 timing", "capture %d bytes on ch %d" % (n, ch),
                    "shortest capture holding the whole block (instrument model): least busy time, best chance to see "
                    "a second frame inside a dwell")
        aid, caps, res = self.raw("Q10 timing", ch, self.k["sync"], n, "timing capture", seconds=max(self.secs, 8))
        out, st = self.transfer(caps)
        out = self.step_frames(out, None)          # the operational class only (an XN297 link's replies are not its period)
        per, runs = self.period_runs([o["t"] for o in out])
        if not per:
            self.find("timing", "UNRESOLVED", "too few decoded frames for a period", {"valid": len(out)}, [aid])
            return
        self.model.period(per["period_us"], aid)
        busy = self.model.busy_us(n, self.k["rate"])
        cls = Counter(round(x / 50) * 50 for x in [b["t"] - a["t"] for a, b in zip(out, out[1:])] if x > 0)
        self.find("timing", "MEASURED", "ch %d: revisit time %.1f +- %.1f us (interval between frames on this ONE channel, "
                  "instrument clock; this is not the packet period when the link hops), %.2f decoded frames per "
                  "dwell; capture busy %.0f us" % (ch, per["period_us"], per["se_us"], per["packets_per_dwell"], busy),
                  {"period": per, "revisit_us": per["period_us"], "runs": runs, "capture_bytes": n, "busy_us": round(busy),
                   "interval_classes_us": cls.most_common(8),
                   "interval_classes_note": "intervals between consecutive decoded frames on this one channel: whole "
                                            "multiples of the transmitter's packet period when it hops, not the period itself",
                   "packet_period_us": None,
                   "rearm": self.model.rearm()}, [aid])
        self.hop_timing(ch, per["period_us"], aid)
        if per["packets_per_dwell"] < 1.2:
            self.find("duplicates", "UNRESOLVED", "no second frame observed inside a dwell with %d-byte captures: either "
                      "none is sent, or it falls within capture busy %.0f us + re-arm (ASSUMED %d us, unmeasured)" % (
                          n, busy, 200), {"capture_bytes": n, "busy_us": round(busy)}, [aid])

    def hop_timing(self, ch, revisit, aid):
        """three different quantities, kept apart: the revisit time of one channel (measured), the number of hop
        channels found (a lower bound), and the packet period (the transmitter's burst repetition measured by the
        energy trace while it was alone; or, only as an inference, revisit / channels)"""
        mem = next((f for f in reversed(self.findings) if f["id"].startswith("membership_")), None)
        hop = (mem["value"].get("hop_set") or []) if mem else []
        air = [f for f in self.findings if f["id"].startswith("airtime_") and (f["value"].get("period") or {}).get("period_us")]
        rep = air[-1]["value"]["period"]["period_us"] if air else None
        ev = [aid] + ([mem["evidence"][0]] if mem and mem.get("evidence") else []) + (air[-1]["evidence"][:1] if air else [])
        val = {"revisit_us": revisit, "revisit_channel": ch, "hop_channels_found": hop, "burst_repetition_us": rep}
        if rep and rep > 0:
            k = revisit / rep
            tour = round(k)
            val.update(ratio=round(k, 3), tour_slots=tour if abs(k - tour) < 0.05 * max(1, tour) else None)
        tour = val.get("tour_slots")
        if tour and tour >= 2:
            missing = tour - len(hop)
            self.find("hop_timing", "DERIVED", "packet period %.1f us (burst repetition, measured by the energy trace with the "
                      "transmitter alone); revisit time of channel %d is %.1f us = %d packet periods, so the hop tour has %d "
                      "slots; hop channels found: %d %s%s" % (
                          rep, ch, revisit, tour, tour, len(hop), hop,
                          "" if missing == 0 else "; %d slot(s) NOT accounted for: a hop channel was not found, or a channel is "
                          "used more than once per tour" % missing if missing > 0 else
                          "; more channels than slots: the tour is longer than one revisit, or a channel is an off-channel copy"),
                      dict(val, packet_period_us=rep, hop_count_lower_bound=len(hop), slots_unaccounted=max(0, missing)), ev)
        elif tour == 1 and len(hop) >= 2:
            # the burst repetition seen on one channel equals that channel's revisit time while the link uses several
            # channels: the trace measured the revisit, not the packet period (ACC-10). The period is NOT asserted.
            self.find("hop_timing", "UNRESOLVED", "the energy trace's burst repetition (%.1f us) equals the revisit time of "
                      "channel %d while %d hop channels are in use: it is the revisit time, not the packet period. "
                      "revisit / channels = %.1f us is an upper bound on the period (channels found are a lower bound)"
                      % (rep, ch, len(hop), revisit / len(hop)),
                      dict(val, period_upper_bound_us=round(revisit / len(hop), 1), hop_count_lower_bound=len(hop)), ev)
        elif tour == 1:
            self.find("hop_timing", "DERIVED", "packet period %.1f us = revisit time of channel %d: one channel, no hopping seen"
                      % (rep, ch), dict(val, packet_period_us=rep, hop_count_lower_bound=max(1, len(hop))), ev)
        else:
            self.find("hop_timing", "UNRESOLVED", "revisit time of channel %d is %.1f us; hop channels found: %d %s; the packet "
                      "period is not established (burst repetition from the energy trace: %s). revisit / channels = %.1f us "
                      "would be the packet period only if each channel is used once per tour" % (
                          ch, revisit, len(hop), hop, "%.1f us, not a whole fraction of the revisit time" % rep if rep else "none",
                          revisit / max(1, len(hop))), val, ev)

    # ================================================================== Q11 emitters
    def second_device_hints(self):
        """frames of the link's framing that match none of the transmitter's family signatures (the byte positions
        constant within each transmitter family, with their values) and arrive much weaker: a possible second device
        (planning hint only, INFERRED). Control and check bytes vary inside a family and are not part of a signature."""
        sigs = []
        for name in ("tx_on", "startup", "link"):
            pts = [o["plaintext"] for o in self.k.get("decoded", {}).get(name, [])]
            if len(pts) < 20:
                continue
            for fam, n in Counter(p[:1] + bytes([len(p)]) for p in pts).items():
                fp = [p for p in pts if p[:1] + bytes([len(p)]) == fam]
                if len(fp) < 20:
                    continue
                L = min(len(p) for p in fp)
                const = {i: Counter(p[i] for p in fp).most_common(1)[0][0] for i in range(L)
                         if Counter(p[i] for p in fp).most_common(1)[0][1] >= 0.9 * len(fp)}
                sigs.append(const)

        def is_tx(p):
            return any(sum(1 for i, v in sg.items() if i < len(p) and p[i] == v) >= 0.9 * len(sg) for sg in sigs if sg)
        hints = defaultdict(list)
        for name, recs in self.k.get("decoded", {}).items():
            levels = [o.get("rssi") for o in recs if o.get("rssi") is not None]
            top = max(levels) if levels else None
            for o in recs:
                if not is_tx(o["plaintext"]) and o.get("rssi") is not None and top is not None and o["rssi"] <= top - 15:
                    hints[o["plaintext"][:6].hex()].append((name, o.get("ch"), o["rssi"]))
        return hints

    def q_receiver(self, near):
        """Q11: does another device (the receiver) transmit? Seeds: channels where frames of a possible second
        device were seen; otherwise the link's channels. Search outward from the strongest level of that device until
        its strongest channel is bracketed (both neighbours +-1 and +-2 visited and weaker or empty)."""
        mode = getattr(self, "q11_seed_mode", "evidence")
        hints = self.second_device_hints() if mode == "evidence" else {}
        if mode == "table" and self.k.get("table"):
            seeds = list(self.k["table"])
        elif mode == "link_only":
            seeds = [near[-1]]
        else:
            seeds = sorted({h[1] for v in hints.values() for h in v if h[1] is not None}) or sorted(set(near))
        self.decide("Q11 emitters", "receiver-alone phase, search from ch %s" % seeds,
                    ("frames %s were decoded >= 15 dB below the transmitter with identities of no transmitter family "
                     "(possible second device)" % sorted(hints)) if hints else
                    "standing question: does the receiver transmit? (no hint yet; start at the link's channels)")
        self.set_phase("rx_only", "Transmitter OFF. Receiver (aircraft) ON, nothing else changed.")
        cands = self.q_energy("rx_only", "Transmitter OFF. Receiver (aircraft) ON, nothing else changed.")
        queue = [c["channel"] for c in cands[:2]] + seeds
        per, answered, obs, order = {}, [], [], []
        best = None

        def visit(ch):
            aid, caps, res = self.raw("Q11 emitters", ch, self.k["sync"], self.k["len_link"],
                                      "receiver search (level gradient)", seconds=3)
            order.append({"ch": ch, "aid": aid, "outcome": res.get("outcome")})
            if res.get("outcome") != "completed":
                return
            answered.append(ch)
            out, st = self.transfer(caps)
            obs.append({"channel": ch, "raw": len(caps), "duration_s": None, "_out": out, "_aid": aid})
            if out:
                per[ch] = {"aid": aid, "out": out, "stat": st,
                           "rssi": statistics.median([o["rssi"] for o in out if o.get("rssi") is not None])}
        steps = 0
        while steps < 14:
            if queue:
                ch = queue.pop(0)
            else:
                if not per:
                    nxt = [c for x in seeds for d in (1, -1, 2, -2, 3, -3) for c in [x + d] if 0 <= c <= 83
                           and c not in [o["ch"] for o in order]]
                else:
                    best = max(per, key=lambda c: (per[c]["rssi"], len(per[c]["out"])))
                    nxt = [best + d for d in (1, -1, 2, -2) if 0 <= best + d <= 83 and best + d not in [o["ch"] for o in order]]
                if not nxt:
                    break
                ch = nxt[0]
            if ch in [o["ch"] for o in order]:
                continue
            visit(ch)
            steps += 1
        self.k["q11_order"] = order
        if not per:
            if not answered:
                self.find("receiver_emission", "UNRESOLVED", "receiver-alone phase not answered (no capture of it: "
                          "corpus gaps / instrument errors on %s)" % [o["ch"] for o in order], {"visited": order},
                          [o["aid"] for o in order])
            else:
                self.find("receiver_emission", "MEASURED", "no frames of the link's framing with the receiver alone on %s"
                          % answered, {"visited": order}, [o["aid"] for o in order])
            return
        fk = family_keys([o["plaintext"] for v in per.values() for o in v["out"]])
        for ob in obs:
            ob["frames"] = [{"t": o["t"], "rssi": o.get("rssi"), "key": fk[o["plaintext"]], "verr": o["viterbi_errors"]}
                            for o in ob.pop("_out")]
        res = EM.analyse_session(obs)
        self.k["emitters_rx"] = res
        main = max(per, key=lambda c: (per[c]["rssi"], len(per[c]["out"])))
        m = per[main]
        pts = Counter(o["plaintext"] for o in m["out"])
        # consistency: frames identical to the TRANSMITTER's (same plaintexts) in a phase declared without it
        txp = set()
        for name in ("link", "tx_on", "startup", "membership"):
            outs = self.k.get("decoded", {}).get(name, [])
            lv = [o["rssi"] for o in outs if o.get("rssi") is not None]
            if lv:      # the transmitter's own frames: the strong population of each capture (weak ones may be others')
                txp |= {o["plaintext"] for o in outs if o.get("rssi") is not None and o["rssi"] >= max(lv) - 10}
        same = sum(n for p, n in pts.items() if p in txp)
        if txp and same >= 0.5 * sum(pts.values()):
            self.find("consistency_rx_only", "MEASURED", "phase declared 'transmitter OFF' but %d of %d frames on ch %d "
                      "are the transmitter's own frames: the declared state does not match the RF content; no receiver "
                      "emission is concluded" % (same, sum(pts.values()), main), {"ch": main, "same": same},
                      [m["aid"]])
            return
        fam = res["families"].get(fk[pts.most_common(1)[0][0]], {})
        w = fam.get("windows") or {}
        tp, _ = self.period_runs([o["t"] for o in m["out"]])
        self.families["receiver"] = {"ch": main, "plaintexts": pts, "aid": m["aid"]}
        self.find("receiver_emission", "MEASURED", "the receiver alone transmits on ch %d (%d valid frames, %s dBm, "
                  "frame interval %.0f us; P(chance) <= %.1e): %s; found at search step %d" % (
                      main, len(m["out"]), m["rssi"], fam.get("T0_us") or 0, m["stat"]["p_chance_upper"],
                      pts.most_common(1)[0][0].hex(), [o["ch"] for o in order].index(main) + 1),
                  {"ch": main, "period": tp, "plaintexts": {k.hex(): v for k, v in pts.most_common(4)},
                   "rssi_median": m["rssi"], "search_order": order}, [m["aid"]])
        if w.get("periodic"):
            self.find("receiver_windows", "MEASURED", "the receiver transmits in windows: every %.3f ms (R %.3f), "
                      "silent %.1f ms (%.2f frame intervals) between windows" % (
                          w["window_period"]["period_us"] / 1000, w["window_period"]["R"], w["silent_us_median"] / 1000,
                          w.get("silent_slots") or 0), {"windows": w}, [m["aid"]])
        for h in EM.interpretations(res):
            self.find("interpretation_" + h["family"][:12], "INFERRED", h["statement"], h, [m["aid"]])
        copies = []
        for f in res["families"].values():
            for r in f["roles"]:
                if r["role"] == "off_channel_copy":
                    copies.append(r)
                    if r.get("delta_db") is not None:
                        self.model.offchannel_copy(r["channel"] - main, r["delta_db"], per.get(r["channel"], {}).get("aid"))
        silent = [c for c in answered if c not in per]
        unanswered = [o["ch"] for o in order if o["ch"] not in answered]
        if copies:
            self.find("offchannel_copies", "MEASURED", "the same frames also arrive on ch %s (%s dB): off-channel copies "
                      "of one emission (%s), not further emitters; mechanism UNRESOLVED; nothing on %s; not answered %s"
                      % ([c["channel"] for c in copies], [c["delta_db"] for c in copies],
                         "; ".join(sorted({c["why"].split(";")[-1].strip() for c in copies}))[:200], silent, unanswered),
                      {"strong_ch": main, "copies": copies, "silent": silent, "not_answered": unanswered},
                      [per[c["channel"]]["aid"] for c in copies if c["channel"] in per])
        devs = res["devices"]["devices"]
        self.find("devices_rx_phase", "MEASURED", "%d transmitting device(s) in the receiver-alone phase: %s" % (
            len(devs), [(d["device"], d["primary_channels"], d["base_intervals_us"]) for d in devs]), res["devices"],
            [o["aid"] for o in order])

    # ================================================================== Q12 identities / relations
    def q_relations(self):
        fams = {k: v for k, v in self.families.items() if v.get("plaintexts")}
        triples = {}
        for name, f in fams.items():
            p = f["plaintexts"].most_common(1)[0][0]
            for i in range(0, len(p) - 4):
                t = p[i:i + 3]
                if len(set(t)) > 1 and 0x00 not in t and 0xFF not in t and max(t) > 83:
                    triples["%s@%d" % (name, i)] = t
        rel = []
        keys = sorted(triples)
        for a, b, c in itertools.permutations(keys, 3):
            if a.split("@")[0] == b.split("@")[0] == c.split("@")[0]:
                continue
            x, y, z = triples[a], triples[b], triples[c]
            if a < b and bytes((p + q) & 0xFF for p, q in zip(x, y)) == z:
                rel.append({"relation": "bytewise sum mod 256", "a": a, "b": b, "c": c, "hex": [x.hex(), y.hex(), z.hex()]})
            if a < b and bytes(p ^ q for p, q in zip(x, y)) == z:
                rel.append({"relation": "bytewise xor", "a": a, "b": b, "c": c, "hex": [x.hex(), y.hex(), z.hex()]})
        shared = []
        for a, b in itertools.combinations(keys, 2):
            if a.split("@")[0] != b.split("@")[0] and triples[a] == triples[b]:
                shared.append({"value": triples[a].hex(), "in": [a, b]})
        self.find("identities", "DERIVED" if rel else "MEASURED", "3-byte identity candidates %s; shared %s; relations %s" % (
            {k: v.hex() for k, v in triples.items()}, [s["value"] + " in " + "+".join(s["in"]) for s in shared],
            [r["relation"] + ": " + "+".join(r["hex"][:2]) + "=" + r["hex"][2] for r in rel] or "none"),
            {"candidates": {k: v.hex() for k, v in triples.items()}, "shared": shared, "relations": rel,
             "note": "a relation seen on one pairing is a hypothesis until a second, independent pairing confirms it"},
            [f["aid"] for f in fams.values()])

    # ================================================================== Q13 consistency
    def consistency(self, phase, caps_by_ch):
        link_id = self.k.get("link_id")
        for ch, (aid, out) in caps_by_ch.items():
            if not out or not link_id:
                continue
            n = sum(1 for o in out if o["plaintext"][:5] == link_id)
            if n and phase in ("tx_off", "rx_only", "rx_only_declared"):
                self.find("consistency_%s_ch%d" % (phase, ch), "MEASURED", "phase declared '%s' but %d transmitter link "
                          "frames were decoded on ch %d: the declared state does not match the RF content" % (phase, n, ch),
                          {"frames": n}, [aid])

    # ================================================================== the run
    def run(self):
        try:
            self._run()
        except BudgetExhausted:
            self.find("budget", "UNRESOLVED", "acquisition budget (%d) exhausted" % self.budget_acq, {}, [])
        return self.result()

    def _run(self):
        # ---- transmitter alone
        cands = self.q_energy("tx_on", "Switch the TRANSMITTER ON (throttle at minimum). Leave the aircraft OFF.")
        if not cands:
            return
        # chip-family test first (as XN297Dump's automatic mode): a few preamble captures on the energy channels settle
        # an XN297-family link before the long blind rate search; on success the guided collection continues there
        early = getattr(self, "early_family", None)
        if early is not None and early(self):
            return
        if early is not None and getattr(self, "skip_blind", False):
            # guided contributor workflow: the general blind search is not repeated here (it needs minutes and the
            # XN297 scan already covered every channel); the session continues with the bound-link discovery
            self.decide("Q2 airtime", "blind search skipped", "contributor workflow: XN297 discovery continues after the bind")
            return
        r = None
        for c in cands[:3]:
            ch0 = c["channel"]
            self.decide("Q2 airtime", "trace ch %d" % ch0, "next candidate: quiet when off, most added busy time")
            aid, cls, per = self.q_airtime(ch0)
            r = self.q_rate(ch0, cls)
            if r:
                break
        if not r:
            return
        st, caps, aid = r
        sync = self.q_sync(st, aid, ch0)
        if not sync:
            return
        # length: longest credible burst class at this rate minus what precedes the sync, capped by the instrument
        L = max([c["length_us"] for c in (cls or []) if c.get("share", 0) >= 0.1] or [0])
        frame_bytes = int(L * self.k["rate"] / 8e6) if L else 40
        # an energy trace sees only the part of a burst above its threshold: the burst length is a LOWER bound.
        # Framing captures take twice that (the block must be complete), up to 64 bytes; the timing step later
        # uses the shortest length that holds the block.
        nb = min(max(32, 2 * frame_bytes), 64)
        self.k["len_tx"] = nb
        self.decide("Q5 length", "%d bytes" % nb, "burst class %.0f us = %d bytes at this rate (lower bound: trace "
                    "threshold); framing captures take 2x, 32..64 bytes" % (L, frame_bytes))
        aid, caps_tx, res = self.raw("Q6 framing", ch0, sync, nb, "anchored capture after the derived sync")
        self.k["caps_tx"] = (ch0, aid, caps_tx)
        cell = self.q_framing("tx_on", caps_tx, aid) if caps_tx else None

        # ---- operating phases that vary the content (bind, link)
        self.decide("Q7 variation", "capture the bind on ch %d, armed before the receiver is powered" % ch0,
                    ("identical frames cannot validate a check; the bind changes the content" if not cell else
                     "bind frames for transfer decoding") + "; a bind can complete in under a second, so the capture "
                    "runs before and during the operator action")
        aid, caps_st, res = self.raw("Q7 variation", ch0, sync, nb, "bind / start-up capture", seconds=max(self.secs, 20),
                                     during=("startup", "BIND NOW: the transmitter stays ON. Switch the aircraft ON (plug in its battery) and bind it "
                                                        "the way you normally do, do its start-up step if it has one (for example one short "
                                                        "throttle blip), then throttle to minimum and leave both ON."))
        self.k["caps_startup"] = (ch0, aid, caps_st)
        cands_l = self.q_energy("link_rest", "Both ON and bound, controls at rest.")
        known = {ch0}
        link_ch = next((c["channel"] for c in cands_l if c["channel"] not in known), cands_l[0]["channel"] if cands_l else ch0)
        self.decide("Q7 variation", "link capture on ch %d" % link_ch, "strongest energy of the bound link (new channel "
                    "preferred)")
        self.k["len_link"] = nb
        aid, caps_l, res = self.raw("Q6 framing", link_ch, sync, nb, "anchored link capture")
        # ---- link transition: does the bind-stage configuration still explain the operational link?
        moved = self.link_transition(link_ch, caps_l, res, cell, cands_l)
        if moved:
            sync, cell, caps_l, aid = moved
            nb = self.k["len_tx"]
        if not cell:
            cell = self.q_framing("link", caps_l, aid)
        if not cell and self.controls:
            # content variation: a control SWEPT during the capture gives many distinct frames (a held position gives
            # one more); if the sweep cannot be answered (a recording without one), the held positions are used
            cname, kind = self.controls[0]
            self.decide("Q7 variation", "sweep %s during a capture" % cname, "frames at rest are identical: a control "
                        "moved continuously during the capture gives many distinct frames for check validation")
            aid2, caps_v, rs = self.raw("Q7 variation", link_ch, sync, nb, "capture during a control sweep",
                                        seconds=max(self.secs, 8),
                                        during=("link_%s_sweep" % cname, "Move %s SLOWLY back and forth over its whole "
                                                "range for the next 10 seconds." % cname.upper()))
            if rs.get("outcome") != "completed" or not caps_v:
                pos, txt = CONTROL_STEPS[kind][0]
                self.set_phase("link_%s_%s" % (cname, pos), move_prompt(cname, pos, txt),
                               {cname: pos})
                aid2, caps_v, _ = self.raw("Q7 variation", link_ch, sync, nb, "capture with a control held")
            self.set_phase("link_rest", "All controls back to rest: sticks centred, throttle at minimum. Transmitter and aircraft stay ON.")
            caps_l = caps_l + caps_v
            cell = self.q_framing("link_varied", caps_l, aid2)
        if not cell:
            cell = self.framing_alternatives(link_ch, nb)
        if not cell:
            # framing stays OPEN: questions that do not need decoding still run (structural mode)
            self.find("framing_open", "UNRESOLVED", "no check validated after variation, pooling and the alternative "
                      "framing experiments; continuing with structural analysis (undecoded)", {
                          "next_acquisitions": self.k.get("framing_next", [])}, [])
            self.k["structural"] = True
            self.structural_continue(ch0, link_ch, sync, nb, caps_l)
            return
        self.k["len_link"] = self.block_capture_bytes(cell) + 1
        if caps_l and all(c.get("_sync") != self.k["sync"] for c in caps_l) and cell.get("kind") == "plain":
            self.decide("Q6 framing", "re-capture the link on ch %d" % link_ch, "the sync was re-anchored after the "
                        "link capture; uncoded frames are checked only after the word they were validated with")
            # long enough for a longer frame type of the same framing (the first framing capture length)
            aid, caps_l, _ = self.raw("Q6 framing", link_ch, self.k["sync"], max(self.k["len_link"], nb), "link capture, new sync")
        out_l, st_l = self.transfer(caps_l)
        out_r, _ = self.transfer(self.k.get("rate_caps") or [])
        hdr = [o for o in out_r + out_l if len(o["pre_bits"]) >= 64]
        if not hdr and cell.get("kind") != "plain":
            sy, al = self.k.get("rate_sync", PRE8)
            nbh = min(64, (self.k.get("const_bits", 64) + 8 * cell["coded_bytes"]) // 8 + 4)
            self.decide("Q6 framing", "header capture on ch %d" % link_ch, "the block is known; a capture after the "
                        "preamble-type sync shows every header bit before it (what the check covers, best sync)")
            aidh, caps_h, _ = self.raw("Q6 framing", link_ch, sy, nbh, "header capture", alt=al)
            hdr, _ = self.transfer(caps_h)
        if cell.get("kind") != "plain":
            self.reanchor(hdr + out_r + out_l)
        self.k["len_link"] = self.block_capture_bytes(cell) + 1
        pts_l = [o["plaintext"] for o in out_l if o.get("aid") == aid] or [o["plaintext"] for o in out_l]
        self.families["link"] = {"ch": link_ch, "plaintexts": Counter(pts_l), "aid": aid}
        self.k["link_id"] = Counter(p[:5] for p in pts_l).most_common(1)[0][0] if pts_l else None
        for o in out_l:
            o["ch"] = link_ch
        self.k.setdefault("decoded", {})["link"] = out_l
        self.find("link_channel", "MEASURED", "bound link frames decode on ch %d (%d valid)" % (link_ch, len(out_l)),
                  {"ch": link_ch}, [aid])
        # one frame family: the most common constant identity bytes (other emitters' frames may be mixed in)
        lead = Counter(o["plaintext"][2:5] for o in out_l).most_common(1)[0][0] if out_l else b""
        inner = self.inner_check([o["plaintext"][:-2] for o in out_l if o["plaintext"][2:5] == lead])
        if inner:
            sf = inner.get("standard_form") or {"cover": inner["cover"], "init": inner["effective_init"] + " (effective)"}
            self.find("inner_check", "DERIVED", "embedded check: %s over plaintext bytes %d..%d, init %s, stored at bytes "
                      "%d (hi) and %d (lo); consistent on %d distinct frames" % (
                          inner["crc"], sf["cover"][0], sf["cover"][1] - 1, sf["init"], inner["hi"], inner["lo"],
                          inner["frames"]), inner, [aid])
        # transfer decode of the transmitter-alone and start-up frames
        bstage = self.k.get("bind_stage")
        for name, key in (("tx_on", "caps_tx"), ("startup", "caps_startup")):
            ch, a2, cps = self.k[key]
            if bstage:                           # bind-stage frames are decoded with the bind-stage configuration
                if not bstage.get("cell"):
                    self.find("frames_" + name, "UNRESOLVED", "%s capture on ch %d: the bind-stage framing was not "
                              "validated, so these frames are not decoded" % (name, ch), {}, [a2])
                    self.families[name] = {"ch": ch, "plaintexts": Counter(), "aid": a2}
                    continue
                src = "captures after sync %s" % bstage["sync"]
                if bstage["cell"].get("kind") == "plain" and cps and all(c.get("_sync") != bstage["sync"] for c in cps):
                    # the bind-stage sync was re-anchored after these captures: they cannot be decoded as taken. The
                    # transmitter-alone frames are also held by the preamble-synchronised rate captures
                    if name == "tx_on" and bstage.get("cell_on_rate_caps") and bstage.get("rate_caps"):
                        rc = bstage["rate_caps"]
                        cps, a2 = rc, rc[0].get("_aid") or a2
                        out, stx = self.transfer_plain(cps, bstage["cell_on_rate_caps"], rc[0].get("_sync"))
                        src = "preamble-synchronised captures"
                    else:
                        # missing evidence that only an operator action can produce: bind again, captured with the
                        # bind-stage word as now known
                        self.decide("Q7c bind re-capture", "re-capture the bind on ch %d with the bind-stage word %s" % (
                            ch, bstage["sync"]), "the start-up capture was taken before the bind-stage word was "
                            "re-anchored; the bind is repeated (receiver off and on again) to decode it")
                        n2 = max(self.k.get("len_tx", 32), self.block_capture_bytes(bstage["cell"]) + 1)
                        a3, cps3, r3 = self.raw("Q7c bind re-capture", ch, bstage["sync"], n2, "bind re-capture after "
                                                "re-acquisition", seconds=max(self.secs, 20),
                                                during=("startup", "Switch the aircraft (its RECEIVER) off, wait 3 seconds, and switch "
                                                                   "it on again so it binds again; then leave both on."))
                        self.set_phase("link_rest", "Both ON and bound, controls at rest.")
                        if r3.get("outcome") != "completed" or not cps3:
                            self.find("frames_" + name, "UNRESOLVED", "%s capture on ch %d was taken before the bind-stage "
                                      "sync was re-anchored; the bind re-capture gave %s" % (
                                          name, ch, r3.get("outcome")), {"stage": "bind", "next_acquisitions": [
                                          "bind re-capture on ch %d with sync %s while the receiver is switched off and on"
                                          % (ch, bstage["sync"])]}, [a2, a3])
                            self.families[name] = {"ch": ch, "plaintexts": Counter(), "aid": a2}
                            continue
                        cps, a2 = cps3, a3
                        out, stx = self.transfer(cps, bstage["cell"], bstage["sync"])
                        src = "bind re-captured after re-acquisition, sync %s" % bstage["sync"]
                else:
                    out, stx = self.transfer(cps, bstage["cell"], bstage["sync"])
                for o in out:
                    o["ch"] = ch
                self.k.setdefault("decoded", {})[name] = out
                pts = Counter(o["plaintext"] for o in out)
                self.families[name] = {"ch": ch, "plaintexts": pts, "aid": a2}
                label = "DERIVED" if stx["p_chance_upper"] < 1e-3 else "INFERRED" if stx["valid"] else "UNRESOLVED"
                self.find("frames_" + name, label, "%s on ch %d (bind-stage configuration, %s): %d valid frames, "
                          "%d distinct; types %s" % (name, ch, src, stx["valid"], stx["distinct_plaintexts"],
                                                     sorted({p[:1].hex() + ":" + str(len(p)) for p in pts})),
                          {"plaintexts": {k.hex(): v for k, v in pts.most_common(6)}, "stage": "bind", **stx}, [a2])
                continue
            if cps and cell.get("kind") == "plain" and all(c.get("_sync") != self.k["sync"] for c in cps):
                self.find("frames_" + name, "UNRESOLVED", "%s capture on ch %d was taken before the sync was "
                          "re-anchored; not decoded (not re-acquired)" % (name, ch), {}, [a2])
                self.families[name] = {"ch": ch, "plaintexts": Counter(), "aid": a2}
                continue
            out, stx = self.transfer(cps)
            for o in out:
                o["ch"] = ch
            self.k.setdefault("decoded", {})[name] = out
            pts = Counter(o["plaintext"] for o in out)
            self.families[name] = {"ch": ch, "plaintexts": pts, "aid": a2}
            # independent devices in this capture (content families with independent clocks)
            ob = [{"channel": ch, "raw": len(cps), "duration_s": None,
                   "frames": [{"t": o["t"], "rssi": o.get("rssi"), "key": o["plaintext"][:6].hex(), "verr": o["viterbi_errors"]}
                              for o in out]}]
            ra = EM.analyse_session(ob, min_frames=20)
            if len(ra["devices"]["devices"]) > 1:
                self.find("devices_" + name, "MEASURED", "%s capture on ch %d holds %d independent devices: %s" % (
                    name, ch, len(ra["devices"]["devices"]),
                    [(d["families"], d["base_intervals_us"]) for d in ra["devices"]["devices"]]), ra["devices"], [a2])
            label = "DERIVED" if stx["p_chance_upper"] < 1e-3 else "INFERRED" if stx["valid"] else "UNRESOLVED"
            self.find("frames_" + name, label, "%s on ch %d: %d valid frames, %d distinct (%s); types %s" % (
                name, ch, stx["valid"], stx["distinct_plaintexts"], stx["hypothesis"],
                sorted({p[:1].hex() + ":" + str(len(p)) for p in pts})),
                {"plaintexts": {k.hex(): v for k, v in pts.most_common(6)}, **stx}, [a2])
        st_types = self.families["startup"]["plaintexts"]
        tx_types = set(self.families["tx_on"]["plaintexts"])
        rare = {p: n for p, n in st_types.items() if p not in tx_types and p[:5] != (self.k["link_id"] or b"")}
        if rare:
            self.find("startup_rare_frames", "MEASURED", "start-up/bind frames not seen with the transmitter alone: %s" % (
                {p.hex(): n for p, n in rare.items()}), {"frames": {p.hex(): n for p, n in rare.items()}},
                [self.families["startup"]["aid"]])
        # advertised channel table: the maximal run of distinct channel-range bytes (0..83) that contains the link
        # channel; a run longer than the shortest one holding the link channel may include a neighbouring identity
        # byte whose value happens to be in range (stated, not resolved)
        for p in list(tx_types)[:3]:
            best = None
            i = 0
            while i < len(p) - 2:
                j = i
                while j < len(p) - 2 and p[j] <= 83 and p[j] not in p[i:j]:
                    j += 1
                if j - i >= 3 and link_ch in p[i:j] and (best is None or j - i > best[1] - best[0]):
                    best = (i, j)
                i = max(j, i + 1)
            if best:
                w = list(p[best[0]:best[1]])
                self.find("advertised_channels", "INFERRED", "frames sent before binding carry channel-range bytes %s "
                          "(bytes %d..%d) including the link channel %d%s" % (
                              w, best[0], best[1] - 1, link_ch, "; the run's ends may include identity bytes in range "
                              "(boundary not determined from one identity)" if len(w) > 4 else ""),
                          {"table": w, "bytes": [best[0], best[1] - 1]}, [self.families["tx_on"]["aid"]])
                self.k["table"] = w
                break
        self.q_membership(cands_l, self.k["len_link"], self.k.get("table") or ())
        self.q_sync_ambiguity(link_ch, caps_l, self.k["len_link"])
        self.q_fields(link_ch, pts_l)
        self.q_timing(link_ch)
        self.q_receiver(sorted({ch0, link_ch}))
        self.q_relations()
        self.find("link_identity", "MEASURED", "link frame leading bytes %s" % (self.k["link_id"] or b"").hex(),
                  {"lead_hex": (self.k["link_id"] or b"").hex()}, [self.families["link"]["aid"]])

    # ================================================================== link transition (bind -> operational)
    BIND_STAGE_IDS = ("rate", "sync", "framing", "check_coverage", "sync_reanchored", "sync_shift_artifact", "sync_ambiguity")

    def link_transition(self, link_ch, caps_l, res, cell, cands_l):
        """After binding, a link may use another sync/address, bit rate, framing or channel set than the frames the
        transmitter sent alone. Test whether the bind-stage configuration explains the operational link; if not,
        re-acquire rate, sync and framing on the link channel as a separate stage. The bind-stage findings are kept
        under bind_* ids; the operational link takes the canonical ids (rate, sync, framing, ...).
        Returns (sync, cell, link captures, capture id) of the operational link, or None when nothing changed."""
        energy = bool(cands_l)
        if res.get("outcome") not in ("completed", None):
            return None                          # the instrument could not capture: nothing to conclude
        if cell and cell.get("kind") == "plain" and caps_l and all(c.get("_sync") != self.k["sync"] for c in caps_l):
            # the bind-stage word was re-anchored after this capture: judge the link on a capture taken after the word
            # the bind-stage frames were validated with, not on one the decoder cannot use
            self.decide("Q7b link transition", "re-capture the link on ch %d after the re-anchored word %s" % (
                link_ch, self.k["sync"]), "the transition test needs a link capture after the word the bind-stage "
                "check was validated with")
            _, caps_l, res = self.raw("Q6 framing", link_ch, self.k["sync"], self.k.get("len_tx", 32),
                                      "link capture after the re-anchored bind-stage word")
            if res.get("outcome") not in ("completed", None):
                return None
        n = len(caps_l or [])
        expl, why = None, ""
        if n < 3 and energy:
            why = ("%d frame(s) after the bind-stage sync on link channel %d while the link is on air there: the "
                   "operational link does not follow the bind-stage sync/address, bit rate or framing" % (n, link_ch))
        elif cell and n >= 3:
            out, stx = self.transfer(caps_l)
            share = len(out) / max(1, n)
            if share >= 0.3:
                expl = share
            else:
                why = ("only %d of %d link captures decode with the bind-stage framing (%s): the operational link "
                       "changed its framing or content coding" % (len(out), n, cell.get("crc") or cell.get("kind")))
        if expl is not None or not why:
            if energy:
                self.find("link_transition", "MEASURED" if expl is not None else "INFERRED",
                          "the bind-stage configuration explains the operational link on ch %d (%s)" % (
                              link_ch, "%.0f%% of link captures decode" % (100 * expl) if expl is not None else
                              "frames captured with the bind-stage sync"), {"changed": False}, [self.acq[-1]["id"]])
            return None
        self.decide("Q7b link transition", "re-acquire rate, sync and framing on ch %d" % link_ch, why)
        bind = {k: self.k.get(k) for k in ("rate", "sync", "rate_caps", "rate_sync", "const_hex", "sync_rotations", "cell",
                                           "cell_on_rate_caps")}
        renamed = []
        for f in self.findings:                 # preserve the bind-stage findings under their own ids
            if f["id"] in self.BIND_STAGE_IDS or f["id"].startswith("framing_"):
                f["id"] = "bind_" + f["id"]
                f["stage"] = "bind"
                renamed.append(f["id"])
        self.k["bind_stage"] = bind
        self.k.pop("cell", None)
        self.k.pop("cell_on_rate_caps", None)
        self.k.pop("plain_tried_on_rate_caps", None)
        aidt, cls, per = self.q_airtime(link_ch)
        r = self.q_rate(link_ch, cls)
        if not r:
            self.find("link_transition", "UNRESOLVED", why + "; re-acquisition on ch %d found no bit rate with "
                      "bit-synchronous structure" % link_ch, {"changed": True, "bind_stage_findings": renamed}, [aidt])
            return None
        st, caps_r, aidr = r
        sync2 = self.q_sync(st, aidr, link_ch)
        if not sync2:
            self.find("link_transition", "UNRESOLVED", why + "; no sync derivable on ch %d" % link_ch,
                      {"changed": True, "bind_stage_findings": renamed}, [aidr])
            return None
        aid2, caps2, _ = self.raw("Q6 framing", link_ch, sync2, self.k["len_tx"], "link capture after re-acquisition")
        cell2 = self.q_framing("link", caps2, aid2) if caps2 else None
        changed = [k for k, a, b in (("bit rate", bind["rate"], self.k.get("rate")), ("sync", bind["sync"], sync2))
                   if a != b]
        if cell2 and bind.get("cell"):
            bc = bind["cell"]
            if (bc.get("kind"), bc.get("crc"), bc.get("transform")) != (cell2.get("kind"), cell2.get("crc"), cell2.get("transform")):
                changed.append("framing")
        self.find("link_transition", "DERIVED" if cell2 else "INFERRED",
                  "bind stage and operational link differ in %s (bind: rate %s, sync %s; link: rate %s, sync %s)%s" % (
                      ", ".join(changed) or "content only", bind["rate"], bind["sync"], self.k.get("rate"), sync2,
                      "" if cell2 else "; link framing not validated yet"),
                  {"changed": True, "what": changed, "bind": {"rate": bind["rate"], "sync": bind["sync"]},
                   "link": {"rate": self.k.get("rate"), "sync": sync2}, "bind_stage_findings": renamed},
                  [aid2, aidr])
        return sync2, cell2, caps2, aid2

    # ================================================================== result
    def contradictions(self):
        """claims an observation in this session contradicts (status `contradicted` in the RX-TX protocol spec):
        - an operator-declared state whose RF content says otherwise (consistency_* findings);
        - the bind-stage configuration as a description of the operational link (link_transition with changed=True):
          each bind_* finding stays MEASURED/DERIVED for the bind stage and is contradicted for the link.
        Nothing here is a probability; each entry names the finding that contradicts and its captures."""
        out = []
        for f in self.findings:
            if f["id"].startswith("consistency"):
                ph = f["id"].split("_", 1)[1].split("_ch")[0] if "_" in f["id"] else None
                out.append({"status": "contradicted", "claim": "operator-declared state '%s'" % ph, "subject": "operator_phase",
                            "by": f["id"], "statement": f["statement"], "evidence": f["evidence"]})
            if f["id"] == "link_transition" and isinstance(f["value"], dict) and f["value"].get("changed"):
                for bid in f["value"].get("bind_stage_findings") or []:
                    out.append({"status": "contradicted", "claim": "%s also describes the operational link" % bid,
                                "subject": bid[len("bind_"):], "scope": "operational link", "still_valid_for": "bind stage",
                                "by": "link_transition", "statement": f["statement"], "evidence": f["evidence"]})
        return out

    def result(self):
        return {"format": ENGINE_VERSION, "contradictions": self.contradictions(), "supplied": {"controls": self.controls,
                                                        "note": "operator statement of which controls exist; nothing "
                                                                "about the link"},
                "findings": self.findings, "decisions": self.decisions, "acquisitions": self.acq,
                "phases": self.phases_visited, "instrument_model": self.model.to_dict(),
                "effort": {"acquisitions": len(self.acq), "instrument_seconds": round(self.instrument_s, 1),
                           "operator_actions": len(self.phases_visited),
                           "corpus_gaps": sum(1 for a in self.acq if a["outcome"] == "corpus_gap"),
                           "wall_s": round(time.monotonic() - self.t0, 1)}}


class BudgetExhausted(Exception):
    pass
