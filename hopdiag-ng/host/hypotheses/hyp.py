"""Hypothesis layer: candidate explanations for a frozen blind result, and the experiment that best separates them.

Kept apart from the blind analysis: it reads a frozen result, never writes into it, and every statement says where it
comes from:
  capture   an observation in the frozen blind result (with its captures)
  tool      a setting printed by the capture tool (measurement metadata, not verified from the bytes)
  source    the fingerprint database built from DIY-Multiprotocol-TX-Module at a pinned commit, cited by file and line
  assumed   an assumption needed to compare the two (stated)

No probabilities are given: the database is not a census of transmitters and has no prior. A candidate is
CONTRADICTED (at least one observation is incompatible with the cited source), or CONSISTENT on k comparable features
with the rest not comparable. Missing evidence is neutral.

Experiment selection: for the candidates that are not contradicted, each experiment the IRX4 can run is described by
what every candidate predicts. The experiment whose predictions split the candidates most evenly (smallest expected
number of survivors) is proposed, with the possible outcomes, what each would eliminate, and what would be
inconclusive. If no experiment separates the candidates the layer abstains and says so."""
from __future__ import annotations

import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(HERE, "..", "third_party", "hopdiag_fingerprints_db", "protocol_fingerprints.json")
_DB = None


def db():
    global _DB
    if _DB is None:
        _DB = json.load(open(DB_PATH, encoding="utf-8"))
    return _DB


def protocols():
    p = db()["protocols"]
    return p if isinstance(p, list) else list(p.values())


def _cite(feat, meta):
    pv = (feat.get("provenance") or [{}])[0]
    return {"repository": meta.get("upstream_repository"), "commit": pv.get("commit") or meta.get("upstream_commit"),
            "file": pv.get("file"), "line": pv.get("line"), "function": pv.get("function"), "status_in_database": feat.get("status")}


def _val(p, name):
    f = p["features"].get(name) or {}
    return f.get("value"), f


SOLID = ("CONFIRMED_CONSTANT",)


def predictions(p):
    """what the cited source says this protocol does, per comparable feature (None = the source does not fix it)"""
    meta = db()["metadata"]
    out = {}
    v, f = _val(p, "packet_timing")
    if v and v.get("packet_lengths_bytes") and f.get("status") in SOLID:
        out["payload_bytes"] = (sorted(set(v["packet_lengths_bytes"])), _cite(f, meta))
    if v and v.get("periods_us") and f.get("status") in SOLID:
        out["packet_period_us"] = (sorted(set(v["periods_us"])), _cite(f, meta))
    v, f = _val(p, "modulation_phy")
    if v and v.get("bitrates_kbps") and f.get("status") in SOLID:
        out["bitrate"] = (sorted({int(b * 1000) for b in v["bitrates_kbps"]}), _cite(f, meta))
    v, f = _val(p, "frequency_hopping")
    if v and f.get("status") in SOLID and (v.get("channel_count_unique") or 0) >= 2 and v.get("channels"):
        out["channels"] = (sorted(set(v["channels"])), _cite(f, meta))
    v, f = _val(p, "binding")
    if v and v.get("bind_channels") and f.get("status") in SOLID:
        out["bind_channels"] = (sorted(set(v["bind_channels"])), _cite(f, meta))
    v, f = _val(p, "packet_framing_pid_seq")
    if v and v.get("framing_family"):
        out["framing_family"] = ([v["framing_family"]], _cite(f, meta))
    v, f = _val(p, "rf_chipset")
    if v:
        out["rf_chip"] = ([v], _cite(f, meta))
    return out


def observation(result):
    """comparable observations from a frozen blind result: {feature: {"values": [...], "from": capture|tool, "evidence": [...], "note"}}"""
    o = {}
    F = {f["id"]: f for f in result.get("findings", [])}

    def put(k, vals, frm, ev, note=None):
        if vals:
            o[k] = {"values": sorted(set(vals)), "from": frm, "evidence": ev, "note": note}
    fams = [f for f in result.get("findings", []) if f["id"].startswith("family_") and f["id"].count("_") == 1 and f["label"] != "UNRESOLVED"]
    put("payload_bytes", [f["value"]["bytes"] for f in fams if f["value"].get("level") == "payload"], "capture", sorted({e for f in fams for e in f["evidence"]}),
        "payload bytes as printed by the dump tool; whether a protocol's source counts the same bytes is an assumption")
    ch = F.get("channels")
    if ch and ch["label"] != "UNRESOLVED":
        put("channels", ch["value"]["channels"], "capture", ch["evidence"], "channels on which packets were received; a scan can miss channels (lower bound)")
    rep = F.get("tool_reported_settings")
    if rep:
        put("bitrate", [s["bitrate"] for s in rep["value"]["segments"] if isinstance(s.get("bitrate"), int)], "tool", rep["evidence"])
        if rep["value"].get("format") == "xn297dump-text":
            put("framing_family", ["XN297"], "tool", rep["evidence"], "the dump tool prints only frames that passed its XN297 check; it does not tell XN297 from XN297L or the enhanced form")
    if "rate" in F and F["rate"]["label"] != "UNRESOLVED" and isinstance(F["rate"]["value"], dict) and F["rate"]["value"].get("rate"):
        put("bitrate", [F["rate"]["value"]["rate"]], "capture", F["rate"]["evidence"])
    ht = F.get("hop_timing")
    if ht and ht["label"] != "UNRESOLVED" and ht["value"].get("packet_period_us"):
        put("packet_period_us", [round(ht["value"]["packet_period_us"])], "capture", ht["evidence"])
    mem = [f for f in result.get("findings", []) if f["id"].startswith("membership_")]
    if mem and mem[-1]["value"].get("hop_set"):
        put("channels", mem[-1]["value"]["hop_set"], "capture", mem[-1]["evidence"], "hop channels found (lower bound)")
    if "fast_family" in F and F["fast_family"]["label"] != "UNRESOLVED":
        put("framing_family", ["XN297"], "capture", F["fast_family"]["evidence"])
    return o


def _compare(feature, obs, pred):
    """-> 'support' | 'contradiction' | None (not comparable)"""
    ov, pv = set(obs["values"]), set(pred)
    if feature in ("payload_bytes", "bitrate"):
        return "support" if ov & pv else "contradiction"
    if feature == "channels":
        return "support" if ov <= pv else "contradiction"
    if feature == "packet_period_us":
        return "support" if any(abs(a - b) <= 0.03 * b for a in ov for b in pv) else "contradiction"
    if feature == "framing_family":
        fam = {x.split("_")[0].replace("XN297L", "XN297") for x in pv}
        return "support" if {x.replace("XN297L", "XN297") for x in ov} & fam else "contradiction"
    return None


def rank(obs):
    """every database protocol against the observations. Returns {"consistent": [...], "contradicted": [...], ...}"""
    cons, contra = [], []
    for p in protocols():
        pred = predictions(p)
        sup, con, unk = [], [], []
        for k, o in obs.items():
            if k not in pred:
                unk.append(k)
                continue
            r = _compare(k, o, pred[k][0])
            item = {"feature": k, "observed": o["values"], "observed_from": o["from"], "evidence": o["evidence"], "assumption": o.get("note"),
                    "source_says": pred[k][0], "source": pred[k][1]}
            (sup if r == "support" else con if r == "contradiction" else unk).append(item if r else k)
        c = {"protocol": p["protocol_name"], "source_file": p.get("source_file"), "supports": sup, "contradictions": con,
             "not_comparable": [u if isinstance(u, str) else u["feature"] for u in unk],
             "summary": "consistent on %d of %d comparable features" % (len(sup), len(sup) + len(con))}
        (contra if con else cons).append(c)
    cons.sort(key=lambda c: (-len(c["supports"]), c["protocol"]))
    contra.sort(key=lambda c: (len(c["contradictions"]), -len(c["supports"]), c["protocol"]))
    top = len(cons[0]["supports"]) if cons else 0
    lead = [c for c in cons if len(c["supports"]) == top and top > 0]
    return {"format": "hdng-hypotheses/1",
            "database": {k: db()["metadata"].get(k) for k in ("upstream_repository", "upstream_commit", "protocol_count")},
            "observations": obs, "leading": [c["protocol"] for c in lead], "consistent": cons, "contradicted": contra,
            "confidence_statement": "no probability is given: the database is a list of protocols in one firmware project, not a census of "
                                    "transmitters, and an unknown transmitter may use none of them. %d protocol(s) share the largest number of supporting "
                                    "features (%d); %d are contradicted by at least one observation; a transmitter outside the database remains possible."
                                    % (len(lead), top, len(contra)),
            "abstain": top == 0 or not obs}


EXPERIMENTS = [   # (id, feature it measures, what the operator and the module do, seconds, feasibility on the IRX4, safety)
    ("payload_bytes", "payload_bytes", "capture frames after the known sync and count the payload bytes", 20,
     "feasible when a sync of 24 bits or more is known (nRF24L01) or the link is at or below 500 kbit/s (CC2500)", "receive only"),
    ("bitrate", "bitrate", "blind rate search on the strongest channel", 30, "feasible up to 500 kbit/s (CC2500); above that only through a chip-family preamble capture", "receive only"),
    ("channels", "channels", "test every channel that shows the link's energy with the validated framing", 60, "feasible; one channel at a time, so a slow hop tour needs a longer dwell", "receive only"),
    ("packet_period_us", "packet_period_us", "energy trace of the transmitter alone on its strongest channel, then the revisit time of one link channel", 30,
     "feasible with the CC2500 (level in dBm); period resolution limited by the polling loop (not measured on hardware)", "receive only"),
    ("bind_channels", "bind_channels", "energy survey while the transmitter is switched on alone (receiver off)", 40,
     "feasible; asks the operator to power the receiver off and the transmitter on", "receive only; the aircraft stays unpowered"),
]


def next_experiment(ranking, available=None):
    """the experiment that best separates the uncontradicted leading candidates. `available`: features that an existing
    recording in the collection can already answer (those are answered from the recording, not asked of the operator)."""
    cands = [c for c in ranking["consistent"] if c["protocol"] in ranking["leading"]] or ranking["consistent"][:12]
    names = [c["protocol"] for c in cands]
    P = {p["protocol_name"]: predictions(p) for p in protocols() if p["protocol_name"] in names}
    obs = ranking["observations"]
    table, best = [], None
    for eid, feat, what, secs, feas, safety in EXPERIMENTS:
        if feat in obs and feat != "channels":
            continue                                      # already observed: more of the same does not separate anything
        buckets, unknown = {}, []
        for n in names:
            pr = P.get(n, {}).get(feat)
            if pr is None:
                unknown.append(n)
            else:
                buckets.setdefault(json.dumps(pr[0]), []).append(n)
        known = sum(len(b) for b in buckets.values())
        if len(buckets) < 2:
            table.append({"experiment": eid, "separates": False, "reason": "every candidate with a prediction predicts the same outcome" if buckets else
                          "no candidate's source fixes this value", "cannot_predict": unknown})
            continue
        expected = (sum(len(b) ** 2 for b in buckets.values()) + len(unknown) * len(names)) / len(names)
        e = {"experiment": eid, "separates": True, "what": what, "seconds": secs, "feasibility": feas, "safety": safety,
             "from_existing_recording": bool(available and feat in available),
             "predictions": [{"outcome": json.loads(k), "predicted_by": v,
                              "source": [P[n][feat][1] for n in v[:3]], "if_observed": "keeps %s; eliminates the other %d with a prediction" % (v, known - len(v))}
                             for k, v in sorted(buckets.items(), key=lambda kv: -len(kv[1]))],
             "cannot_predict": unknown, "expected_survivors": round(expected, 2), "candidates": len(names),
             "inconclusive_if": "the outcome matches none of the predictions (a transmitter outside the database, or a source value that is not "
                                "what the stock transmitter does), or the capture is refused or empty: then no candidate is eliminated"}
        table.append(e)
        if best is None or (e["from_existing_recording"], -e["expected_survivors"]) > (best["from_existing_recording"], -best["expected_survivors"]):
            best = e
    if len(names) < 2:
        return {"format": "hdng-next-experiment/1", "abstain": True, "reason": "fewer than two candidates to separate" if names else "no candidate is consistent with the observations",
                "candidates": names, "considered": table}
    if best is None:
        return {"format": "hdng-next-experiment/1", "abstain": True, "candidates": names, "considered": table,
                "reason": "the %d leading candidates make the same prediction, or none, for every experiment this module can run: no capture would "
                          "change their ranking" % len(names)}
    return {"format": "hdng-next-experiment/1", "abstain": False, "candidates": names, "choice": best, "considered": table,
            "why": "smallest expected number of surviving candidates (%.2f of %d)%s" % (
                best["expected_survivors"], len(names), "; an existing recording can answer it, so nothing is asked of the operator" if best["from_existing_recording"] else "")}
