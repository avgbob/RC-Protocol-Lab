"""Is a contributor's collection sufficient for offline analysis, and what passive capture is still needed?

Blind by construction: it reads only the collection's frozen results (frames, channels, timing found by the blind
analysis), the capture index (which guided state each capture was taken in) and the contributor's statement of which
step an imported file belongs to. It never reads the protocol database, the hypotheses or a file name's protocol label,
so a known-protocol assumption cannot make a collection look complete. Steps come from contrib_steps.json.

-> hdng-readiness/1: per step done / too short / missing with the frames found; channel and timing coverage; integrity;
and the next passive acquisitions in plain words for both pathways (XN297Dump file import, or an instrument session).
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
FORMAT = "hdng-readiness/1"


def steps_spec():
    with open(os.path.join(HERE, "contrib_steps.json"), encoding="utf-8") as f:
        return json.load(f)


# engine phases of a guided instrument session -> contributor step
PHASE_STEP = {"tx_on": "tx_alone", "startup": "bind", "link_rest": "link_rest", "link_settle": "link_rest", "link": "link_rest",
              "rx_only": "rx_alone", "rx_only_declared": "rx_alone"}


def _findings(s):
    try:
        r = s.load("result.json") or {}
    except Exception:  # noqa: BLE001
        r = {}
    return {f["id"]: f for f in r.get("findings", [])}


def _frames_of_lines(lines):
    return sum(1 for l in lines if l.startswith(("@raw ", "@pkt ", "@rx ")))


def assess(coll):
    spec = steps_spec()
    controls = [c[0] if isinstance(c, (list, tuple)) else c for c in (coll.meta().get("controls") or [])]
    need = spec["sufficiency"]
    per = {}                       # step key -> {"frames", "sessions": set}
    channels, timing = set(), []

    def add(key, frames, sid):
        e = per.setdefault(key, {"frames": 0, "sessions": set()})
        e["frames"] += frames
        e["sessions"].add(sid)

    for s in coll.sessions():
        m = s.meta()
        F = _findings(s)
        if m.get("mode") == "import":
            st = (m.get("settings") or {}).get("contributor_step")
            q = ((F.get("import_parse") or {}).get("value") or {}).get("quality") or {}
            if st:
                key = st if st != "control" else "control:%s" % ((m.get("settings") or {}).get("control") or "?")
                add(key, int(q.get("parsed") or 0), s.id)
            ch = (F.get("channels") or {}).get("value") or {}
            channels |= set(ch.get("channels") or [])
            if F.get("intervals") and F["intervals"].get("label") in ("MEASURED", "DERIVED"):
                timing.append({"session": s.id, "finding": "intervals", "statement": F["intervals"]["statement"][:120]})
            continue
        for e in s.index():                    # instrument sessions: the guided phase of each capture
            ph = e.get("phase") or ""
            if ph.startswith("link_") and ph not in PHASE_STEP:
                parts = ph.split("_")
                key = "control:%s" % parts[1] if len(parts) >= 3 else "link_rest"
            else:
                key = PHASE_STEP.get(ph)
            if not key or e.get("kind") != "rxraw" or e.get("outcome") != "completed":
                continue
            try:
                _, lines = s.capture(e["id"])
            except Exception:  # noqa: BLE001
                continue
            add(key, _frames_of_lines(lines), s.id)
        mem = [f for i, f in F.items() if i.startswith("membership_") and f.get("label") in ("MEASURED", "DERIVED")]
        for f in mem:
            channels |= set((f.get("value") or {}).get("hop_set") or [])
        for tid in ("timing", "hop_timing"):
            if F.get(tid) and F[tid].get("label") in ("MEASURED", "DERIVED"):
                timing.append({"session": s.id, "finding": tid, "statement": F[tid]["statement"][:120]})
    rows = []
    wanted = []
    for st in spec["steps"]:
        if st.get("per_control"):
            for c in (controls or ["(name the controls of this collection)"]):
                wanted.append((st, "control:%s" % c, "%s: %s" % (st["title"], c)))
        else:
            wanted.append((st, st["id"], st["title"]))
    for st, key, title in wanted:
        e = per.get(key, {"frames": 0, "sessions": set()})
        status = "done" if e["frames"] >= need["min_frames_per_step"] else ("too short" if e["sessions"] else "missing")
        rows.append({"step": key, "title": title, "required": st["required"], "status": status, "frames": e["frames"],
                     "sessions": sorted(e["sessions"]), "why": st["why"], "instruction": st["instruction"]})
    v = coll.verify()
    checks = [
        {"check": "channels", "ok": len(channels) >= need["min_channels"], "value": sorted(channels)[:40],
         "detail": "%d channel(s) with packets; at least %d are needed to see the hopping" % (len(channels), need["min_channels"])},
        {"check": "timing", "ok": bool(timing), "value": timing[:4],
         "detail": "packet timing measured" if timing else "no packet timing measured yet (a longer capture of the bound link gives it)"},
        {"check": "integrity", "ok": v["ok"], "value": {k: v[k] for k in ("altered", "missing", "unindexed", "index_problems", "analysis_problems") if v.get(k)},
         "detail": "every capture and frozen result matches its hash" if v["ok"] else "the collection fails its integrity check"},
    ]
    todo = [r for r in rows if r["required"] and r["status"] != "done"]
    nxt = []
    for r in todo:
        what = "record it" if r["status"] == "missing" else "record it again for longer (%d frames so far, %d needed)" % (
            r["frames"], need["min_frames_per_step"])
        nxt.append({"step": r["step"], "title": r["title"], "do": r["instruction"], "how": {
            "xn297dump": "%s with XN297Dump AUTO into a new log file, then Import it as step '%s'." % (what.capitalize(), r["step"]),
            "instrument": "Start a capture session: HOPDIAG-NG prompts this step."}})
    if not checks[0]["ok"] and not any(n["step"] == "link_rest" for n in nxt):
        nxt.append({"step": "link_rest", "title": "Longer bound capture", "do": "Record the bound link at rest for 2 minutes.",
                    "how": {"xn297dump": "XN297Dump AUTO scans all channels; a longer log covers more of them.",
                            "instrument": "A capture session surveys the channels itself."}})
    sufficient = not todo and all(c["ok"] for c in checks)
    return {"format": FORMAT, "collection": coll.id, "sufficient": sufficient, "steps": rows, "checks": checks, "next": nxt,
            "controls": controls, "blind": "reads only frozen findings, the capture index and the contributor's step "
                                            "statements; no protocol database, hypothesis or file-name label",
            "statement": ("This collection holds every required step with enough frames, packets on at least %d channels "
                          "and packet timing: ready for offline analysis." % need["min_channels"]) if sufficient else
                         ("Not yet sufficient: %d required step(s) missing or too short%s." % (
                             len(todo), "; " + ", ".join(c["check"] for c in checks if not c["ok"]) + " not met" if any(not c["ok"] for c in checks) else ""))}


def contribution(coll):
    """the bundle a contributor sends: the collection export (raw files unchanged, SHA-256 sums, verify result) with this
    readiness assessment and the privacy scan in EXPORT.json. It is made even when captures are missing or the scan finds
    something: the contributor sees both before deciding to send it. Nothing is uploaded."""
    r = assess(coll)
    path = coll.export(privacy=True, extra={"contribution": {
        "format": "hdng-contribution/1", "readiness": r,
        "note": "receive-only captures of the contributor's own transmitter and aircraft; statements (steps, controls, notes) "
                "are the contributor's and are not read by the blind analysis"}})
    found = getattr(coll, "last_export_privacy", [])
    return {"file": os.path.basename(path), "folder": os.path.dirname(path), "sufficient": r.get("sufficient"),
            "missing": r.get("next", []), "privacy_findings": [{"file": f, "kind": k, "excerpt": e} for f, k, e in found],
            "send": ("ready to send" if r.get("sufficient") and not found else
                     "check the privacy findings before sending" if found else
                     "can be sent, but more captures are needed for an analysis (see missing)")}
