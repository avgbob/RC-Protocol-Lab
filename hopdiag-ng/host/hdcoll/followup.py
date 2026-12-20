"""Missing-evidence follow-up: the RX side's capability-aware passive experiment planner (RX-TX commitment C5).

Ownership boundary (docs/contract/RX_TX_INTERFACE.md): the TX side states WHICH property is missing, as a passive
`hdng-acquisition-request/3` naming the property (observation id) it would resolve; it may leave every setting open.
The RX planner decides HOW, or whether, to observe it:

  1. settings left open (channel, bit rate, sync word, capture length, duration) are resolved ONLY from trustworthy
     existing evidence: MEASURED or DERIVED findings of the parent session's frozen result, each recorded with the
     finding it came from;
  2. where a setting cannot be resolved that way but a prerequisite observation can establish it (a channel from an
     energy survey, once rate and sync are known), the prerequisite is planned and run first;
  3. each property is mapped to the RX analysis that can actually produce it. A property no receive-only analysis can
     produce with this instrument is ABSTAINED with the reason; settings are never guessed;
  4. requests run in a NEW follow-up session: the parent's immutable captures are replayed read-only so the engine
     reaches the same state, the planned acquisitions are stored as new captures, the property's analysis is run on
     them, and a new frozen result (own analysis number and hash) is written. Nothing in the parent changes.

Some properties are resolved from existing evidence with no acquisition at all (the check coverage of a plain frame
follows from its validated framing); that is stated as such.
"""
import hashlib
import json
from collections import Counter

FORMAT = "hdng-followup-plan/2"
REQUEST_FORMAT = "hdng-acquisition-request/3"
KINDS = ("rssiscan", "rssitrace", "rxraw", "rx_protocol_decode", "import")

import os  # noqa: E402
import sys  # noqa: E402
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "instruments"))
import caps3  # noqa: E402  the one capability source (operation level)

MAX_SECONDS = 30.0
LIVE_MODES = ("irx4", "sim", "mpmv2")


def _rates_text(mode):
    return caps3.rates_text(mode)
TRUSTED = ("MEASURED", "DERIVED")
REBIND = "Switch the aircraft (its RECEIVER) off, wait 3 seconds, and switch it on again so it binds again; then leave both on."

# property (TX observation id) -> how the RX side can produce it
#   analysis: the RX analysis run on the follow-up evidence;  channel: where it is observed
#   from_existing: produced from the parent's findings without an acquisition
#   abstain: why no receive-only observation with these instruments can produce it
PROPERTIES = {
    "check_coverage": {"analysis": "check_coverage_from_framing", "from_existing": True},
    "inner_check": {"analysis": "inner_check", "channel": "link", "seconds": 8.0},
    "bind_transition": {"analysis": "bind_capture", "channel": "startup", "seconds": 20.0, "phase": "startup"},
    "frames_startup": {"analysis": "bind_capture", "channel": "startup", "seconds": 20.0, "phase": "startup"},
    "fields": {"analysis": "frames", "channel": "link", "seconds": 6.0},
    "byte_roles": {"analysis": "frames", "channel": "link", "seconds": 6.0},
    "link_channel": {"analysis": "frames", "channel": "survey", "seconds": 6.0},
    "membership_link_rest": {"analysis": "frames", "channel": "link", "seconds": 6.0},
    "timing": {"analysis": "frames", "channel": "link", "seconds": 8.0},
    "duplicates": {"abstain": "a second frame inside one dwell arrives within the instrument's capture busy time plus its "
                              "re-arm time (unmeasured); no passive capture these instruments can make shortens that window, "
                              "so a follow-up capture cannot decide whether duplicates are sent"},
    "failsafe": {"abstain": "failsafe is what the RECEIVER does when the link is lost; a receive-only RF instrument observes "
                            "only what is transmitted, so it cannot be established passively (it needs the operator to watch "
                            "the aircraft under safe, supervised conditions, recorded separately)"},
}


def _is_request(d):
    return isinstance(d, dict) and d.get("kind") in KINDS and (d.get("format") == REQUEST_FORMAT or "request_id" in d)


def read_requests(doc):
    """every acquisition request in a document, with the observation id it resolves (if stated). Accepts a list, one
    request, or any nested document (a protocol-spec report) in which requests appear; a `resolves` / `observation_id`
    key on the request or on the object holding it is kept."""
    out, seen = [], set()

    def walk(x, holder_obs=None):
        if isinstance(x, dict):
            obs = x.get("resolves") or x.get("observation_id") or x.get("missing_observation") or holder_obs
            if _is_request(x):
                key = json.dumps(x, sort_keys=True)
                if key not in seen:
                    seen.add(key)
                    out.append({"request": x, "resolves": x.get("resolves") or x.get("observation_id") or holder_obs})
                return
            for v in x.values():
                walk(v, obs)
        elif isinstance(x, list):
            for v in x:
                walk(v, holder_obs)

    walk(doc)
    return out


def _num(v, default=None):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def evidence(findings, k=None):
    """trustworthy settings from MEASURED / DERIVED findings, each with the finding it came from"""
    F = {f["id"]: f for f in findings}
    ok = lambda i: i in F and F[i].get("label") in TRUSTED  # noqa: E731
    val = lambda i: F[i].get("value") if isinstance(F[i].get("value"), dict) else {}  # noqa: E731
    ev = {}
    if ok("rate") and val("rate").get("rate"):
        ev["rate"] = (int(val("rate")["rate"]), "rate")
    if (k or {}).get("sync") and ok("framing"):
        ev["sync"] = (k["sync"], "framing (the sync its validated frames follow)")
    else:
        m = __import__("re").search(r"re-anchored to the 32 bits before the checked region: ([0-9a-f]{8})",
                                    F["framing"]["statement"]) if ok("framing") else None
        if m:
            ev["sync"] = (m.group(1), "framing (re-anchored sync)")
        elif ok("sync") and val("sync").get("sync"):
            ev["sync"] = (val("sync")["sync"], "sync")
        elif (k or {}).get("sync") and ok("fast_framing") and ((k or {}).get("cell") or {}).get("kind") == "xn297":
            # XN297 chip-family framing: frames are captured after the chip preamble and decoded with the session's
            # validated cell (first hardware session: the loop abstained from every experiment without this)
            ev["sync"] = (k["sync"], "fast_framing (XN297 chip preamble; frames checked with the validated cell)")
    if ok("link_channel") and val("link_channel").get("ch") is not None:
        ev["link_ch"] = (int(val("link_channel")["ch"]), "link_channel")
    elif ok("membership_link_rest") and val("membership_link_rest").get("hop_set"):
        ev["link_ch"] = (int(sorted(val("membership_link_rest")["hop_set"])[0]), "membership_link_rest")
    st = (k or {}).get("caps_startup")
    if st and ok("energy_tx_on"):
        ev["startup_ch"] = (int(st[0]), "energy_tx_on (the channel the start-up capture was taken on)")
    elif ok("energy_tx_on") and val("energy_tx_on").get("candidates"):
        ev["startup_ch"] = (int(val("energy_tx_on")["candidates"][0]["channel"]), "energy_tx_on (strongest channel)")
    if (k or {}).get("len_link"):
        ev["len"] = (int(k["len_link"]), "framing (block capture length)")
    return ev


def plan(requests, mode, known=None, findings=None, k=None):
    """-> {"format", "mode", "actions", "refused" (cannot run on this instrument), "abstained" (no passive observation
    can produce it, or a needed setting cannot be established), "evidence_used"}. findings / k: the parent's findings
    and the engine state; known: plain settings (rate, sync, len) for callers without findings."""
    ev = evidence(findings or [], k)
    for key in ("rate", "sync", "len"):
        if (known or {}).get(key) and key not in ev:
            ev[key] = (known[key], "supplied")
    actions, refused, abstained = [], [], []
    for i, item in enumerate(requests):
        r = item["request"]
        rid = str(r.get("request_id") or "R%02d" % (i + 1))
        p = dict(r.get("params") or {})
        prop = item.get("resolves")
        base = {"request_id": rid, "resolves": prop, "kind": r.get("kind"), "operator_phase": r.get("operator_phase")}
        if mode not in LIVE_MODES:
            refused.append(dict(base, reason="the %s instrument only answers from stored captures; a follow-up needs a live or "
                                             "simulated instrument" % mode))
            continue
        kind = r.get("kind")
        if kind == "import":
            refused.append(dict(base, reason="an import is not an acquisition: add the file to the collection with Import instead"))
            continue
        if kind == "rx_protocol_decode":
            refused.append(dict(base, reason="on-instrument protocol decoding is not a receive-only capability of this "
                                             "instrument; ask for rxraw on the channel with the sync word and the frames are "
                                             "decoded on the PC"))
            continue
        spec = PROPERTIES.get(prop) if not p else None     # explicit settings are run as asked (validated below)
        changed, resolved = [], {}
        if spec and spec.get("abstain"):
            abstained.append(dict(base, reason=spec["abstain"]))
            continue
        if spec and spec.get("from_existing"):
            actions.append(dict(base, action={"engine": "none", "analysis": spec["analysis"]}, changed=[],
                                resolved_from={"note": "from the parent's frozen findings; no acquisition"}))
            continue
        if spec:
            missing = [x for x in ("rate", "sync") if x not in ev]
            if missing:
                abstained.append(dict(base, reason="no trustworthy %s in the parent result (a MEASURED or DERIVED finding is "
                                                   "needed); a raw capture cannot be set up without it and it is not guessed. "
                                                   "A full discovery session establishes it" % " and ".join(missing)))
                continue
            if not caps3.can_receive(mode, ev["rate"][0]):
                refused.append(dict(base, reason="the link's bit rate %d is not receivable by this instrument (%s)" % (
                    ev["rate"][0], _rates_text(mode))))
                continue
            key = {"link": "link_ch", "startup": "startup_ch"}.get(spec["channel"])
            ch, prereq = None, None
            if key and key in ev:
                ch, resolved["ch"] = ev[key][0], ev[key][1]
            elif spec["channel"] in ("link", "survey"):
                prereq = {"engine": "survey", "purpose": "find the strongest transmitting channel (no trustworthy link channel "
                                                         "in the parent result)"}
                resolved["ch"] = "prerequisite energy survey (strongest channel at run time)"
            else:
                abstained.append(dict(base, reason="no trustworthy %s channel in the parent result, and no prerequisite "
                                                   "observation establishes it" % spec["channel"]))
                continue
            n = min(max(int(ev.get("len", (32, None))[0]), 16), caps3.max_capture_bytes(mode, ev["rate"][0]))
            resolved.update(rate=ev["rate"][1], sync=ev["sync"][1], len=ev.get("len", (None, "instrument maximum"))[1])
            act = {"engine": "rxraw", "ch": ch, "rate": ev["rate"][0], "sync": ev["sync"][0], "len": n,
                   "seconds": spec.get("seconds", 6.0), "min_dbm": -75, "analysis": spec["analysis"]}
            if prereq:
                act["prerequisite"] = prereq
            if spec.get("phase"):
                base["operator_phase"] = spec["phase"]
                act["during"] = [spec["phase"], REBIND]
            actions.append(dict(base, action=act, changed=changed, resolved_from=resolved))
            continue
        if prop and not p and prop not in PROPERTIES:
            abstained.append(dict(base, reason="no targeted follow-up experiment exists for '%s': it comes out of the full "
                                               "discovery sequence (start a new capture session; a follow-up only adds "
                                               "observations to an established link). Nothing is guessed" % prop))
            continue
        # explicit settings: validate and run as asked
        secs = _num(p.get("seconds"), 4.0)
        if secs > MAX_SECONDS:
            changed.append("seconds %g -> %g (one capture is at most %g s; repeat the request for more)" % (secs, MAX_SECONDS, MAX_SECONDS))
            secs = MAX_SECONDS
        if kind == "rssiscan":
            act = {"engine": "survey", "ms": int(_num(p.get("dwell_ms"), 150)), "min_dbm": _num(p.get("min_dbm"), -70)}
        elif kind == "rssitrace":
            ch = p.get("ch")
            if ch is None or not 0 <= int(ch) <= 125:
                refused.append(dict(base, reason="an RSSI trace needs one channel (params.ch, 0-125)"))
                continue
            act = {"engine": "rssitrace", "ch": int(ch), "seconds": secs, "min_dbm": _num(p.get("min_dbm"), -75)}
        else:
            ch = p.get("ch")
            if ch is None or not 0 <= int(ch) <= 125:
                refused.append(dict(base, reason="a raw capture needs one channel (params.ch, 0-125)"))
                continue
            rate = int(p.get("rate_bps") or ev.get("rate", (0,))[0] or 0)
            if not rate or not caps3.can_receive(mode, rate):
                refused.append(dict(base, reason="bit rate %s is not receivable by this instrument (%s)" % (
                    rate or "unstated", _rates_text(mode))))
                continue
            sync = (p.get("sync_hex") or ev.get("sync", ("",))[0] or "").lower()
            if not sync or any(c not in "0123456789abcdef" for c in sync) or len(sync) % 2:
                refused.append(dict(base, reason="a raw capture needs a sync word (params.sync_hex) and none is known from the "
                                                 "parent result"))
                continue
            n = int(p.get("len_bytes") or ev.get("len", (32,))[0] or 32)
            lim = caps3.max_capture_bytes(mode, rate)
            if n > lim:
                changed.append("len_bytes %d -> %d (instrument limit at %d bit/s)" % (n, lim, rate))
                n = lim
            act = {"engine": "rxraw", "ch": int(ch), "rate": rate, "sync": sync, "len": n, "seconds": secs,
                   "min_dbm": _num(p.get("min_dbm"), -75), "analysis": (PROPERTIES.get(prop) or {}).get("analysis", "frames")}
        actions.append(dict(base, action=act, changed=changed, resolved_from={"note": "settings supplied by the request"}))
    doc = {"format": FORMAT, "mode": mode, "actions": actions, "refused": refused, "abstained": abstained,
           "evidence_used": {k2: {"value": v, "from_finding": s} for k2, (v, s) in ev.items()}}
    doc["plan_sha256"] = hashlib.sha256(json.dumps(doc, sort_keys=True, default=str).encode()).hexdigest()
    return doc


def _summ(caps):
    good = [c for c in caps if c.get("data") is not None]
    rssi = sorted(c["rssi"] for c in good if c.get("rssi") is not None)
    return {"frames": len(good), "malformed": len(caps) - len(good), "captured_bytes": sorted({len(c["data"]) for c in good})[:6],
            "rssi_dbm_median": rssi[len(rssi) // 2] if rssi else None, "frames_with_rssi": len(rssi)}


def _obtained(kind, summ):
    """data was actually obtained (DEF-05): valid frames for a raw capture, channels with energy for a survey, trace
    lines for a trace; malformed lines and a signal level alone are not evidence"""
    if kind == "rxraw":
        return (summ.get("frames") or 0) > 0
    if kind == "survey":
        return (summ.get("channels_with_energy") or 0) > 0
    if kind == "rssitrace":
        return (summ.get("lines") or 0) > 0
    return False


# ------------------------------------------------------------------ analyses run on the follow-up evidence
def _check_coverage_from_framing(eng):
    fr = next((f for f in eng.findings if f["id"] == "framing" and f["label"] in TRUSTED), None)
    v = (fr or {}).get("value") or {}
    if not fr or v.get("kind") != "plain" or not v.get("covered_bits"):
        return None, "no validated plain framing to derive the check coverage from"
    if v.get("init") not in ("0xFFFF", "0x0000", "0x1D0F") or v.get("start_rel_bits") not in (0, None):
        return None, "the check's init or start does not show that it covers the block alone"
    return eng.find("check_coverage", "DERIVED", "the frame check (%s, standard init %s) covers the %d bits of the block from "
                    "the sync on and no header bytes before it: a standard init has nothing folded in" % (
                        v.get("crc"), v.get("init"), v["covered_bits"]),
                    {"covered_hex": "", "prefix_hex": "", "covered_prefix_bytes": 0, "header_bits_seen": None,
                     "covered_bits": v["covered_bits"], "standard_init": v.get("init"), "derived_from": "framing"}, fr["evidence"]), None


def _inner_check(eng, caps, aid):
    pts = list((eng.families.get("link") or {}).get("plaintexts", {}).keys())
    if caps and eng.k.get("cell"):
        out, _ = eng.transfer(caps)
        pts += [o["plaintext"] for o in out]
    distinct = len(set(pts))
    inner = eng.inner_check(pts) if distinct >= 4 else None
    ev = [a for a in (aid, (eng.families.get("link") or {}).get("aid")) if a]
    if inner:
        sf = inner.get("standard_form") or {"cover": inner["cover"], "init": inner["effective_init"] + " (effective)"}
        return eng.find("inner_check", "DERIVED", "embedded check: %s over plaintext bytes %d..%d, init %s, stored at bytes %d "
                        "(hi) and %d (lo); consistent on %d distinct frames (follow-up)" % (
                            inner["crc"], sf["cover"][0], sf["cover"][1] - 1, sf["init"], inner["hi"], inner["lo"], inner["frames"]),
                        inner, ev)
    if distinct >= 8:
        return eng.find("inner_check", "INFERRED", "no embedded check found: none of the tested CRC-16 forms (any contiguous "
                        "cover, result in any two varying bytes) holds on %d distinct link frames (follow-up); an untested "
                        "form cannot be excluded" % distinct,
                        {"present": False, "distinct_frames": distinct, "tested": "CRC-16 variants of the frame-check search"}, ev)
    return None


def _bind_capture(eng, caps, aid):
    """start-up frames captured while the operator re-binds, decoded with the configuration they use"""
    bstage = eng.k.get("bind_stage")
    cell, sync = (bstage["cell"], bstage["sync"]) if bstage and bstage.get("cell") else (eng.k.get("cell"), eng.k.get("sync"))
    if not caps or not cell:
        return None
    out, stx = eng.transfer(caps, cell, sync)
    pts = Counter(o["plaintext"] for o in out)
    label = "DERIVED" if stx.get("p_chance_upper", 1) < 1e-3 else "INFERRED" if stx.get("valid") else "UNRESOLVED"
    ch = caps[0].get("ch")
    f1 = eng.find("frames_startup", label, "startup on ch %s (follow-up bind capture, sync %s): %d valid frames, %d distinct; "
                  "types %s" % (ch, sync, stx.get("valid", 0), stx.get("distinct_plaintexts", 0),
                                sorted({q[:1].hex() + ":" + str(len(q)) for q in pts})),
                  {"plaintexts": {q.hex(): v for q, v in pts.most_common(6)}, "followup": True, **stx}, [aid])
    lt = next((f for f in eng.findings if f["id"] == "link_transition"), None)
    if label in TRUSTED and lt and lt.get("label") in TRUSTED:
        changed = bool((lt.get("value") or {}).get("changed"))
        fx = next((f for f in eng.findings if f["id"] == "frames_tx_on"), None) or {}
        tx = set(((fx.get("value") or {}).get("plaintexts") or {}).keys())
        types = sorted({q[:1].hex() for q in pts})
        new = sorted(q.hex() for q in pts if q.hex() not in tx)
        eng.find("bind_transition", "DERIVED", "bind to link: %s; the re-bind on ch %s produced frame type(s) %s%s" % (
            "the operational link uses another configuration than the bind stage (%s)" % ", ".join(lt["value"].get("what") or [])
            if changed else "the bind-stage configuration also carries the operational link", ch, types,
            "; %d start-up frame(s) not seen with the transmitter alone" % len(new) if tx else ""),
                 {"configuration_changes": changed, "link_transition": lt["value"], "startup_frame_types": types,
                  "startup_channel": ch, "link_identity_hex": (eng.k.get("link_id") or b"").hex(), "new_startup_frames": new[:6]},
                 [aid] + list(lt.get("evidence") or []))
    return f1


def execute(eng, fplan, prompt=None, budget=24, session_id=None):
    """run the planned actions on the engine (after it replayed the parent) and their analyses; the finding
    `followup_evidence` records each request: settings and where they came from, capture, outcome, finding produced"""
    eng.budget_acq = max(eng.budget_acq, len(eng.acq) + budget)
    out = []
    for a in fplan["actions"]:
        act, q = a["action"], "F:" + a["request_id"]
        reason = "missing evidence %s (request %s)" % (a.get("resolves") or "unnamed", a["request_id"])
        row = {"request_id": a["request_id"], "resolves": a.get("resolves"), "resolved_from": a.get("resolved_from"),
               "changed": a.get("changed")}
        try:
            produced = None
            if act["engine"] == "none":
                f, why = _check_coverage_from_framing(eng)
                row.update(outcome="from existing evidence", acquisition=None, evidence_obtained=bool(f), note=why,
                           produced=f and {"id": f["id"], "label": f["label"]})
                out.append(row)
                continue
            if a.get("operator_phase") and not act.get("during"):
                import engine as _E  # noqa: PLC0415
                eng.set_phase(a["operator_phase"], prompt or ("Follow-up capture: set this state, then press Done. %s"
                                                              % _E.state_text(a["operator_phase"])))
            if act["engine"] == "survey":
                aid, pts, res = eng.survey(q, reason, ms=act["ms"], dbm=act["min_dbm"])
                summ = {"channels_with_energy": len(pts) if hasattr(pts, "__len__") else None}
            elif act["engine"] == "rssitrace":
                aid, lines, res = eng.acquire(q, {"kind": "rssitrace", "rate": 1_000_000, "ch": act["ch"],
                                                  "ms": int(act["seconds"] * 1000), "min_dbm": act["min_dbm"], "gap": 30}, reason)
                summ = {"lines": len(lines)}
            else:
                ch = act["ch"]
                if ch is None:
                    eng.set_phase("link_rest", "Both ON and bound, controls at rest.")
                    paid, pts, _ = eng.survey(q + " prerequisite", act["prerequisite"]["purpose"])
                    best = max(pts, key=lambda x: x[1]) if pts else None
                    if not best:
                        row.update(outcome="abstained", acquisition=paid, evidence_obtained=False,
                                   note="the prerequisite survey found no transmitting channel; nothing was guessed")
                        out.append(row)
                        continue
                    ch = int(best[0])
                    row["resolved_from"] = dict(row["resolved_from"] or {}, ch="prerequisite survey %s: strongest channel %d" % (paid, ch))
                during = tuple(act["during"]) if act.get("during") else None
                aid, caps, res = eng.raw(q, ch, act["sync"], act["len"], reason, rate=act["rate"], seconds=act["seconds"],
                                         min_dbm=act["min_dbm"], during=during)
                if during:
                    eng.set_phase("link_rest", "Both ON and bound, controls at rest.")
                for c in caps:
                    c.setdefault("ch", ch)
                summ = _summ(caps)
                if act.get("analysis") == "inner_check":
                    produced = _inner_check(eng, caps, aid)
                elif act.get("analysis") == "bind_capture":
                    produced = _bind_capture(eng, caps, aid)
                elif caps:
                    eng.pool_add(caps)
            ok = res.get("outcome") == "completed"
            row.update(acquisition=aid, outcome=res.get("outcome"), note=res.get("note"), summary=summ,
                       evidence_obtained=bool(ok and _obtained(act["engine"], summ)),
                       produced=produced and {"id": produced["id"], "label": produced["label"]})
        except Exception as e:  # noqa: BLE001  (budget exhausted, stop, instrument error): recorded, not hidden
            row.update(outcome="not_run", note="%s: %s" % (type(e).__name__, e), evidence_obtained=False)
            out.append(row)
            if type(e).__name__ == "BudgetExhausted":
                break
            continue
        out.append(row)
    got = sum(1 for o in out if o["evidence_obtained"])
    prod = [o["produced"] for o in out if o.get("produced")]
    prev = next((f for f in eng.findings if f["id"] == "followup_evidence"), None)
    earlier = []
    if prev:                                    # a chained follow-up keeps the record of the earlier ones (DEF-04)
        pv = dict(prev["value"])
        earlier = pv.pop("earlier_followups", []) + [dict(pv, evidence=prev["evidence"])]
    eng.find("followup_evidence", "MEASURED" if got else "UNRESOLVED",
             "follow-up for missing evidence: %d of %d planned observations obtained data; findings produced or updated: %s; "
             "%d refused, %d abstained" % (got, len(fplan["actions"]), ", ".join("%s %s" % (p["id"], p["label"]) for p in prod) or "none",
                                          len(fplan["refused"]), len(fplan.get("abstained", []))),
             {"session": session_id, "plan_sha256": fplan["plan_sha256"], "results": out, "refused": fplan["refused"],
              "abstained": fplan.get("abstained", []), "evidence_used": fplan.get("evidence_used"), "earlier_followups": earlier},
             [o.get("acquisition") for o in out if o.get("acquisition")])
    return out


def known_from_result(result):
    """the settings a parent result established (used to preview a plan before a session)"""
    ev = evidence((result or {}).get("findings", []))
    return {k: v for k, (v, _) in ev.items() if k in ("rate", "sync", "len")}


def preview(result, requests, mode):
    """the plan as it would be made from the parent's frozen findings (the GUI preview); the run re-plans from the
    replayed engine state, which can only add settings, never change a trusted one"""
    return plan(requests, mode, findings=(result or {}).get("findings", []))
