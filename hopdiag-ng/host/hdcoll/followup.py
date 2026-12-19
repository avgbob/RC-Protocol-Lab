"""Missing-evidence follow-up (RX side of the RX-TX interface, commitment C5).

The TX side (Codex) states which protocol properties are still missing as acquisition requests in the passive
`hdng-acquisition-request/3` shape, each naming the observation id it would resolve. This module

  1. reads those requests from any document that carries them (a protocol-spec draft, a list, a single request),
  2. plans them: each request becomes an engine action the selected instrument can actually run, or is refused with
     a reason (never silently dropped, never widened into transmission),
  3. runs them in a NEW follow-up session of the same collection. The parent session's immutable captures are replayed
     first (read-only, by reference), so the engine reaches the same state; then the requested acquisitions run on the
     instrument, are stored as new immutable captures, and a new frozen result (its own analysis number and hash) is
     written for reassessment. Nothing in the parent session is changed.

The planner still chooses the acquisition parameters it can honour (rate the instrument supports, longest capture it
can make, duration); what it changed is recorded per request.
"""
import hashlib
import json

FORMAT = "hdng-followup-plan/1"
REQUEST_FORMAT = "hdng-acquisition-request/3"
KINDS = ("rssiscan", "rssitrace", "rxraw", "rx_protocol_decode", "import")

# what each instrument kind can receive (receive-only operations only)
RATES = {"irx4": (250_000, 1_000_000, 2_000_000), "sim": (250_000, 1_000_000, 2_000_000),
         "mpmv2": (250_000, 1_000_000)}
MAX_LEN = {"irx4": 32, "sim": 32, "mpmv2": 32}
MAX_SECONDS = 30.0
LIVE_MODES = tuple(RATES)


def _is_request(d):
    return isinstance(d, dict) and d.get("kind") in KINDS and (d.get("format") == REQUEST_FORMAT or "request_id" in d)


def read_requests(doc):
    """every acquisition request in a document, with the observation id it resolves (if stated). Accepts a list, one
    request, or any nested document (a protocol-spec draft) in which requests appear; a `resolves` / `observation_id`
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


def plan(requests, mode, known=None):
    """-> {"format", "mode", "actions": [...], "refused": [...]}; known: the parent result's derived settings
    (rate, sync, length) used where a request leaves a parameter open"""
    known = known or {}
    actions, refused = [], []
    for i, item in enumerate(requests):
        r = item["request"]
        rid = str(r.get("request_id") or "R%02d" % (i + 1))
        p = dict(r.get("params") or {})
        base = {"request_id": rid, "resolves": item.get("resolves"), "kind": r.get("kind"),
                "operator_phase": r.get("operator_phase")}

        def refuse(why):
            refused.append(dict(base, reason=why))

        if mode not in LIVE_MODES:
            refuse("the %s instrument only answers from stored captures; a follow-up needs a live or simulated instrument" % mode)
            continue
        if r.get("command_log"):
            # a command log is a record of what an instrument did, not an instruction to repeat
            base["command_log_ignored"] = True
        k = r.get("kind")
        if k == "import":
            refuse("an import is not an acquisition: add the file to the collection with Import instead")
            continue
        if k == "rx_protocol_decode":
            refuse("on-instrument protocol decoding is not a receive-only capability of this instrument; ask for rxraw "
                   "on the channel with the sync word and the frames are decoded on the PC")
            continue
        changed = []
        secs = _num(p.get("seconds"), None)
        if secs is None:
            secs = 4.0
        if secs > MAX_SECONDS:
            changed.append("seconds %g -> %g (one capture is at most %g s; repeat the request for more)" % (secs, MAX_SECONDS, MAX_SECONDS))
            secs = MAX_SECONDS
        if k == "rssiscan":
            act = {"engine": "survey", "ms": int(_num(p.get("dwell_ms"), 150)), "min_dbm": _num(p.get("min_dbm"), -70)}
        elif k == "rssitrace":
            ch = p.get("ch")
            if ch is None or not 0 <= int(ch) <= 125:
                refuse("an RSSI trace needs one channel (params.ch, 0-125)")
                continue
            act = {"engine": "rssitrace", "ch": int(ch), "seconds": secs, "min_dbm": _num(p.get("min_dbm"), -75)}
        else:  # rxraw
            ch = p.get("ch")
            if ch is None or not 0 <= int(ch) <= 125:
                refuse("a raw capture needs one channel (params.ch, 0-125)")
                continue
            rate = int(p.get("rate_bps") or known.get("rate") or 0)
            if rate not in RATES[mode]:
                refuse("bit rate %s is not receivable by this instrument (it supports %s)" % (
                    rate or "unstated", ", ".join("%d kbit/s" % (x // 1000) for x in RATES[mode])))
                continue
            sync = (p.get("sync_hex") or known.get("sync") or "").lower()
            if not sync or any(c not in "0123456789abcdef" for c in sync) or len(sync) % 2:
                refuse("a raw capture needs a sync word (params.sync_hex) and none is known from the parent result")
                continue
            n = int(p.get("len_bytes") or known.get("len") or 32)
            if n > MAX_LEN[mode]:
                changed.append("len_bytes %d -> %d (instrument limit)" % (n, MAX_LEN[mode]))
                n = MAX_LEN[mode]
            act = {"engine": "rxraw", "ch": int(ch), "rate": rate, "sync": sync, "len": n, "seconds": secs,
                   "min_dbm": _num(p.get("min_dbm"), -75)}
        actions.append(dict(base, action=act, changed=changed))
    doc = {"format": FORMAT, "mode": mode, "actions": actions, "refused": refused}
    doc["plan_sha256"] = hashlib.sha256(json.dumps(doc, sort_keys=True).encode()).hexdigest()
    return doc


def _summ(caps):
    good = [c for c in caps if c.get("data") is not None]
    return {"frames": len(good), "malformed": len(caps) - len(good), "captured_bytes": sorted({len(c["data"]) for c in good})[:6],
            "rssi_dbm_median": sorted(c["rssi"] for c in good if c.get("rssi") is not None)[len(good) // 2] if any(
                c.get("rssi") is not None for c in good) else None}


def execute(eng, fplan, prompt=None):
    """run the planned actions on the engine (after its own run) and record a finding per request"""
    out = []
    for a in fplan["actions"]:
        act, q = a["action"], "F:" + a["request_id"]
        try:
            if a.get("operator_phase"):
                eng.set_phase(a["operator_phase"], (prompt or "Follow-up for %s: put the transmitter in state '%s', then press Done.")
                              % (a.get("resolves") or a["request_id"], a["operator_phase"]))
            reason = "missing evidence %s (request %s)" % (a.get("resolves") or "unnamed", a["request_id"])
            if act["engine"] == "survey":
                aid, pts, res = eng.survey(q, reason, ms=act["ms"], dbm=act["min_dbm"])
                summ = {"channels_with_energy": len(pts) if hasattr(pts, "__len__") else None}
            elif act["engine"] == "rssitrace":
                aid, lines, res = eng.acquire(q, {"kind": "rssitrace", "rate": 1_000_000, "ch": act["ch"],
                                                  "ms": int(act["seconds"] * 1000), "min_dbm": act["min_dbm"], "gap": 30}, reason)
                summ = {"lines": len(lines)}
            else:
                aid, caps, res = eng.raw(q, act["ch"], act["sync"], act["len"], reason, rate=act["rate"],
                                         seconds=act["seconds"], min_dbm=act["min_dbm"])
                if caps:
                    eng.pool_add(caps)
                summ = _summ(caps)
            ok = res.get("outcome") == "completed"
            out.append({"request_id": a["request_id"], "resolves": a.get("resolves"), "acquisition": aid,
                        "outcome": res.get("outcome"), "note": res.get("note"), "summary": summ,
                        "changed": a.get("changed"), "evidence_obtained": bool(ok and any(summ.values()))})
        except Exception as e:  # noqa: BLE001  (budget exhausted, stop, instrument error): recorded, not hidden
            out.append({"request_id": a["request_id"], "resolves": a.get("resolves"), "outcome": "not_run",
                        "note": "%s: %s" % (type(e).__name__, e), "evidence_obtained": False})
            if type(e).__name__ == "BudgetExhausted":
                break
    got = sum(1 for o in out if o["evidence_obtained"])
    eng.find("followup_evidence", "MEASURED" if got else "UNRESOLVED",
             "follow-up for missing evidence: %d of %d requested acquisitions obtained data, %d refused before running"
             % (got, len(fplan["actions"]), len(fplan["refused"])),
             {"plan_sha256": fplan["plan_sha256"], "results": out, "refused": fplan["refused"]},
             [o.get("acquisition") for o in out if o.get("acquisition")])
    return out


def known_from_result(result):
    """the settings a parent result derived (used to fill parameters a request leaves open)"""
    k = {}
    for f in (result or {}).get("findings", []):
        v = f.get("value")
        if f["id"] == "rate" and isinstance(v, (int, float)):
            k["rate"] = int(v)
        elif f["id"] == "rate" and isinstance(v, dict) and v.get("rate"):
            k["rate"] = int(v["rate"])
        elif f["id"] == "sync" and isinstance(v, str):
            k["sync"] = v
        elif f["id"] == "sync" and isinstance(v, dict) and v.get("sync"):
            k["sync"] = v["sync"]
    return k
