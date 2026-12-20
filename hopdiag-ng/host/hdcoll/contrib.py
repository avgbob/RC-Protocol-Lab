"""The contributor recorder's view of a running (or finished) guided session: which profile step each engine prompt
and each capture belongs to, the quality of every attempt in plain words, and the state of every step.

Nothing here acquires or decides anything: the discovery engine runs the session (host/passive/engine.py and
extra_stages.py); this module only maps its phases and captures onto the profile's steps for the page."""
from __future__ import annotations

ARMED = "(the capture is already running)"

TEXT = {
    "useful": "Good recording: %(identity_frames)s frames from your transmitter.",
    "weak": "Only %(identity_frames)s frames from your transmitter.",
    "off_channel": "Your transmitter was not picked up (only other signals or noise).",
    "empty": "Nothing was received.",
    "no_change": "Received well, but the control did not move the frames (%(identity_frames)s frames).",
    "bind_seen": "Bind seen.",
    "bind_not_seen": "The bind was not seen in this recording.",
    "recorded": "Recorded (kept as raw evidence; no protocol identified yet).",
}
GOOD = ("useful", "bind_seen")


def integrity_problems(rec):
    """Unresolved capture loss cannot support an unqualified Good verdict."""
    out = []
    i = rec.get("integrity") or {}
    if i.get("lines_lost") or (i.get("usbdrop_bytes") or 0) > 0:
        out.append("module USB output loss")
    if i.get("checked") is False:
        out.append("module loss counters unavailable")
    ng = rec.get("capture_ng") or {}
    if ng:
        if not ng.get("ok"):
            out.append("capture boundary unresolved")
        else:
            a = (ng.get("segments") or {}).get("action") or {}
            loss = a.get("loss") or {}
            if not a.get("complete") or a.get("coverage", 0) < 1:
                out.append("action capture incomplete")
            if not loss.get("bracketed"):
                out.append("module loss counters unbracketed")
            if any((loss.get(k) or 0) > 0 for k in ("usbdrop", "drop", "ovf", "disconnects", "partials",
                                                        "malformed_records", "bad_byte_records", "timestamp_discontinuities")):
                out.append("action capture loss")
            if loss.get("epoch_changed"):
                out.append("connection epoch changed")
    return out


def prompt_kind(phase, text):
    if (text or "").endswith(ARMED) or (text or "").startswith("NOW:"):
        return "armed"
    for k in ("ready", "retry", "offer"):
        if (phase or "").startswith(k + "_"):
            return k
    return "confirm"


class Mapper:
    """phase -> profile step, with the little history it needs (tx_on before / after the bind, link_rest before /
    after the control steps)"""

    def __init__(self, profile):
        self.ctl = {c["id"]: c["step"] for c in profile["controls"]}
        self.startup = self.controls_started = self.fields_done = False

    def see(self, phase):
        p = phase or ""
        if p in ("startup", "rx_only"):
            self.startup = True
        if p.startswith(("ready_", "offer_", "retry_")) or (p.startswith("link_") and p != "link_rest"):
            self.controls_started = True
        if p == "link_rest" and self.controls_started:
            self.fields_done = True
        if p == "final_off":
            self.fields_done = True

    def step(self, phase, reason=""):
        p = phase or ""
        if "start-up" in (reason or "") or "bind" in (reason or "").split(" ")[:1]:
            return "bind"
        if p == "tx_off":
            return "final" if self.fields_done else "link" if self.startup else "baseline"
        if p == "final_off":
            return "final"
        if p == "tx_on":
            return "bind" if self.startup else "tx_alone"
        if p in ("startup", "rx_only"):
            return "bind" if not self.fields_done else "auto"
        if p == "link_rest":
            return "auto" if self.fields_done else "link"
        if p.startswith(("ready_", "retry_", "offer_", "link_")):
            c = p.split("_", 1)[1].split("_")[0]
            if c in self.ctl and not self.fields_done:
                return self.ctl[c]
        return "auto"


def attempt_text(q, rec):
    if not q:
        if rec.get("outcome") == "completed" and not rec.get("lines"):
            return "Listened (ch %s): nothing received there." % (rec.get("request") or {}).get("ch", "?")
        return "Saved (%d lines)." % (rec.get("lines") or 0) if rec.get("outcome") == "completed" else \
            "Not completed (%s)." % rec.get("outcome")
    if q.get("step") == "pre-action":
        return "Background while the instruction was read: %s frames from your transmitter (kept, not counted)." % q.get("identity_frames")
    if q.get("step") == "receiver alone":
        return "Receiver alone (transmitter off): %s receptions." % q.get("raw")
    if q.get("step") == "channel re-check":
        return "Channel check, ch %s: %s frames from your transmitter." % (q.get("ch"), q.get("identity_frames"))
    return TEXT.get(q.get("verdict"), q.get("verdict") or "") % q if "%(" in TEXT.get(q.get("verdict"), "") else \
        TEXT.get(q.get("verdict"), str(q.get("verdict")))


def positions_of(profile):
    """the positions each profile control must be recorded in (the engine's guided steps for its kind)"""
    import engine as E  # noqa: PLC0415
    return {c["step"]: [p for p, _ in E.CONTROL_STEPS.get(c["kind"], [])] for c in profile["controls"]}, \
        {c["step"]: c["id"] for c in profile["controls"]}


def readiness(s, need, cid):
    """complete: every required position has a sufficient recording of its own (a good capture of one position never
    stands in for another); partial: some positions do; insufficient: recordings exist, none sufficient; skipped;
    pending"""
    real = [a for a in s["attempts"] if not a["check"]]
    if need:
        good = {p for p in need if any(a["good"] and a["position"] == "%s=%s" % (cid, p) for a in real)}
        s["positions"] = {p: ("complete" if p in good else "unchecked" if any(a["position"] == "%s=%s" % (cid, p) and a["verdict"] == "recorded" for a in real)
                              else "insufficient" if any(a["position"] == "%s=%s" % (cid, p) for a in real)
                              else "pending") for p in need}
        if s["skipped"] and not real:
            return "skipped"
        if not real:
            return "pending"
        if not good and all(a["verdict"] == "recorded" for a in real if a["position"]):
            return "unchecked"          # recorded, but no decoded link to judge it by (protocol not identified)
        return "complete" if len(good) == len(need) else "partial" if good else "insufficient"
    if s["skipped"] and not real:
        return "skipped"
    if not real:
        return "pending"
    return "complete" if any(a["good"] for a in real) else "insufficient"


def view(runner, profile):
    """the page's state of the guided session"""
    eng = runner.engine
    need_pos, step_ctl = positions_of(profile)
    m = Mapper(profile)
    steps = {s["id"]: dict(s, status="pending", attempts=[], skipped=False) for s in profile["steps"]}
    visits = list(eng.phases_visited) if eng else []
    acq = list(eng.acq) if eng else []
    vi = 0
    for i, rec in enumerate(acq):
        while vi < len(visits) and visits[vi]["after_acquisitions"] <= i:
            v = visits[vi]
            m.see(v["phase"])
            sid = m.step(v["phase"])
            if v["phase"].startswith("offer_") and not v["answered"]:
                steps[sid]["skipped"] = True
            vi += 1
        sid = m.step(rec.get("phase"), rec.get("reason", ""))
        q = rec.get("link_quality")
        problems = integrity_problems(rec)
        text = attempt_text(q, rec)
        if problems and (q or {}).get("verdict") in GOOD:
            text = "Capture needs review (%s). " % ", ".join(problems) + text
        steps[sid]["attempts"].append({"capture": rec["id"], "verdict": "integrity_unresolved" if problems and (q or {}).get("verdict") in GOOD else (q or {}).get("verdict") or rec.get("outcome"),
                                       "identity_frames": (q or {}).get("identity_frames"), "raw": (q or {}).get("raw"),
                                       "check": (q or {}).get("step") in ("channel re-check", "pre-action", "receiver alone"),
                                       "good": not problems and ((q is None and rec.get("outcome") == "completed") or (q or {}).get("verdict") in GOOD
                                       or (q or {}).get("step") == "channel re-check"),
                                       "text": text, "position": (q or {}).get("step"), "integrity_problems": problems,
                                       # a listen on a channel where nothing was received: kept, shown neutrally
                                       "neutral": q is None and rec.get("outcome") == "completed" and not rec.get("lines")})
    while vi < len(visits):
        v = visits[vi]
        m.see(v["phase"])
        sid = m.step(v["phase"])
        if v["phase"].startswith("offer_") and not v["answered"]:
            steps[sid]["skipped"] = True
        vi += 1
    pr = runner.prompt
    cur_step = None
    prompt = None
    if pr:
        cur_step = m.step(pr["phase"])
        prompt = {"phase": pr["phase"], "text": pr["text"], "since": pr.get("since"), "kind": prompt_kind(pr["phase"], pr["text"]), "step": cur_step,
                  "optional": cur_step in steps and bool(steps[cur_step].get("optional"))}
    cap = None
    if runner.current:
        req = runner.current["request"]
        cap_step = m.step(eng.phase if eng else None, runner.current.get("reason", "")) if eng else None
        cap = {"step": cur_step or cap_step, "seconds": req.get("seconds"), "kind": req.get("kind"), "segment": req.get("segment"),
               "running_s": round(__import__("time").time() - runner.current["since"], 1)}
        cur_step = cur_step or cap_step
    for sid, s in steps.items():
        real = [a for a in s["attempts"] if not a["check"]]
        s["status"] = s["readiness"] = readiness(s, need_pos.get(sid), step_ctl.get(sid))
        if real:
            s["last"] = real[-1]["text"]
        if sid == cur_step and runner.status not in ("finished", "stopped", "error"):
            s["status"] = "current"
    if steps.get("bind") and not steps["bind"]["attempts"] and steps.get("link", {}).get("readiness") == "complete":
        steps["bind"]["readiness"] = "unchecked"      # the link was found after the bind, the bind itself not observed
        if steps["bind"]["status"] != "current":
            steps["bind"]["status"] = "unchecked"
    required = [s for s in steps.values() if not s.get("optional") and s["id"] != "auto"]
    return {"status": runner.status, "error": runner.error, "collection": runner.session.coll.id,
            "session": runner.session.id, "prompt": prompt, "capture": cap, "current_step": cur_step,
            "steps": [steps[s["id"]] for s in profile["steps"]],
            "complete": all(s["readiness"] == "complete" for s in required),
            "incomplete_required": [{"id": s["id"], "title": s["title"], "readiness": s["readiness"]} for s in required
                                    if s["readiness"] != "complete"],
            "captures": len(acq), "findings": [{"id": f["id"], "label": f["label"], "statement": f["statement"]}
                                               for f in (eng.findings if eng else [])][-60:]}
