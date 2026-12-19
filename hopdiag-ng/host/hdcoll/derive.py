"""Derived analyses of a session: engine result, inventory, next-best-capture advice, reports, and (separately)
the known-protocol comparison.

Order and separation:
  1. result.json            the blind engine's output, written first, hashed (result.sha256)
  2. inventory.json, next.json, report.{json,md,html}   derived from result.json and the capture index only
  3. comparison.json        known-protocol / family similarity. Computed from a COPY of the frozen result after its
                            hash was written; it records that hash and writes nothing else. Steps 1 and 2 never read it.
Everything here can be regenerated from the immutable captures (runner.reanalyse)."""
from __future__ import annotations

import copy
import hashlib
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
HOST = os.path.join(HERE, "..")
sys.path[:0] = [os.path.join(HOST, "passive"), os.path.join(HOST, "blindrf"), os.path.join(HOST, "third_party"), HOST]
import report as RP  # noqa: E402

SECTIONS = [
    ("rf", "Frequencies, channels and activity", ("energy_", "airtime_", "link_channel", "membership_", "offchannel", "receiver_emission", "devices_")),
    ("phy", "Bit rate and modulation", ("rate",)),
    ("framing", "Sync, framing, checks and coding", ("sync", "check_coverage", "framing", "frame_length_variant", "inner_check")),
    ("packets", "Packet types, fields and identities", ("frames_", "byte_roles", "fields", "identities", "link_identity", "state_")),
    ("timing", "Timing and hopping", ("timing", "duplicates", "receiver_windows", "hop")),
]


def _dump(path, obj):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, indent=1, sort_keys=True, default=lambda o: o.hex() if isinstance(o, (bytes, bytearray)) else str(o))


def _section_of(fid):
    best = ("other", 0)
    for key, _, prefixes in SECTIONS:
        for p in prefixes:
            if fid.startswith(p) and len(p) > best[1]:
                best = (key, len(p))
    return best[0]


def inventory(res, session):
    """the concise inventory: every statement keeps its label and the captures it rests on"""
    idx = session.index()
    by_id = {e["id"]: e for e in idx}
    sections = {k: {"title": t, "items": []} for k, t, _ in SECTIONS}
    sections["other"] = {"title": "Other findings", "items": []}
    unresolved = []
    for f in res.get("findings", []):
        ev = [a for a in (f.get("evidence") or []) if isinstance(a, str)]
        item = {"id": f["id"], "label": f["label"], "provenance": f.get("provenance"), "statement": f["statement"], "phase": f.get("phase"),
                "evidence": ev, "evidence_missing": [a for a in ev if a not in by_id]}
        v = f.get("value") if isinstance(f.get("value"), dict) else {}
        for k in ("p_chance_upper", "p_after_bonferroni", "p"):
            if isinstance(v.get(k), (int, float)):
                item["chance"] = v[k]
        (unresolved if f["label"] == "UNRESOLVED" else sections[_section_of(f["id"])]["items"]).append(item)
    # instrument: what was used, what it refused, what it cannot do (taken from the capture records, not from the engine)
    chips, refused, outcomes = {}, [], {}
    for e in idx:
        rec, _ = session.capture(e["id"])
        o = str(rec.get("outcome") or "unknown")
        outcomes[o] = outcomes.get(o, 0) + 1
        if rec.get("chip"):
            chips[rec["chip"]] = chips.get(rec["chip"], 0) + 1
        if rec.get("outcome") != "completed":
            refused.append({"capture": e["id"], "outcome": rec.get("outcome"), "note": rec.get("note"),
                            "request": {k: rec["request"].get(k) for k in ("kind", "rate", "ch", "sync", "len") if k in rec.get("request", {})}})
    classes = {}
    for e in idx:
        c = capture_class(*session.capture(e["id"]))
        classes[c] = classes.get(c, 0) + 1
    labels = {}
    for f in res.get("findings", []):
        labels[f["label"]] = labels.get(f["label"], 0) + 1
    return {"format": "hdng-inventory/1", "session": session.id, "labels": labels,
            "captures": {"total": len(idx), "distinct": len(idx) - sum(1 for e in idx if e.get("duplicate_of")),
                         "outcomes": outcomes, "classes": classes},
            "instrument": {"chips_used": chips, "not_completed": refused,
                           "limits": sorted({r["note"] for r in refused if r.get("note") and "instrument limit" in r["note"]})},
            "sections": sections, "unresolved": unresolved,
            "summary": RP.link_summary(res) if res.get("findings") else {}}


def capture_class(rec, lines):
    """one class per capture, so that different kinds of 'nothing useful' are never merged"""
    o = rec.get("outcome")
    if o != "completed":
        return {"refused": "refused setting", "no_response": "no response", "host_refused": "host refused",
                "corpus_gap": "not recorded"}.get(o, "device error")
    k = rec.get("request", {}).get("kind")
    if k == "import":
        return "imported packets" if lines else "imported, no packets"
    if k == "rxraw":
        raws = [l.split()[3] for l in lines if l.startswith("@raw") and len(l.split()) > 3]
        if not raws:
            return "no sync"
        keys = {}
        for h in raws:
            keys[h[:6]] = keys.get(h[:6], 0) + 1
        return "frames" if max(keys.values()) >= 3 else "noise only" if len(raws) >= 3 else "inconclusive"
    if k == "rssiscan":
        return "survey"
    return "energy trace" if lines else "no bursts"


# ---------------------------------------------------------------------- next best capture
def next_captures(res, inv):
    """Deterministic advice from what is still open. Each entry says what to do, why, how long, which uncertainty it
    reduces (alternatives, and bits = log2 of them as an upper bound), and what outcome would change the analysis."""
    F = {f["id"]: f for f in res.get("findings", [])}
    out = []

    def add(rank, title, action, operator, seconds, reduces, alternatives, changes, basis):
        out.append({"rank": rank, "title": title, "action": action, "operator": operator, "seconds": seconds,
                    "reduces": reduces, "alternatives": alternatives,
                    "information_bits_upper": round(math.log2(alternatives), 2) if alternatives and alternatives > 1 else None,
                    "would_change": changes, "basis": basis})

    limits = " ".join(inv["instrument"]["limits"])
    energy = [f for f in res.get("findings", []) if f["id"].startswith("energy_") and f["label"] != "UNRESOLVED"]
    if not energy:
        add(1, "Repeat the energy survey closer to the transmitter", "Full-band energy survey, transmitter off then on, at about 30 cm",
            "Hold the transmitter about 30 cm from the module antenna; switch it off, then on, when asked.", 60,
            "whether the transmitter radiates in 2400-2485 MHz at all, and where", 2,
            "Energy that follows the on/off switch gives the channels to examine; none again means another band or a transmitter that only radiates when bound.",
            ["no energy finding"])
    if "rate" not in F or F["rate"]["label"] == "UNRESOLVED":
        if "24 bits" in limits or "receives" in limits:
            add(2, "Fast link: capture with the XN297 chip-family preamble as the sync", "nRF24L01 capture at 1 Mbit/s with the XN297 preamble 71 0F 55 as a 24-bit sync on the strongest channel",
                "Transmitter on, same position.", 20, "whether the link is an XN297-family link at 1 Mbit/s", 3,
                "Frames with a common structure confirm the family and the rate; none leaves nRF24-native, 2 Mbit/s or a non-GFSK modulation, which this module cannot capture blind.",
                ["rate unresolved", "instrument limit at 1 or 2 Mbit/s"])
            add(3, "Supply an address if one is known from another source (not implemented)", "nRF24L01 capture with an operator-supplied 3 to 5 byte address",
                "Enter the address in the session setup (it is recorded as SUPPLIED, never as discovered).", 20,
                "content of a 1 or 2 Mbit/s link", 2, "Frames received on the supplied address are preserved raw and analysed offline.",
                ["instrument limit: the nRF24L01 needs a sync of at least 24 bits"])
        else:
            add(2, "Longer energy trace on the strongest channel", "Energy trace of 3 s on the strongest candidate",
                "Transmitter on.", 10, "burst length, which bounds the bit rate", 4,
                "A clear burst length narrows the rate; irregular bursts point to Wi-Fi or Bluetooth rather than the transmitter.", ["rate unresolved"])
    for f in inv["unresolved"]:
        i, st = f["id"], f["statement"]
        if i.startswith("frames_"):
            add(4, "Re-acquire the %s state with the final sync" % i[7:], "Raw capture of that state after the re-anchored sync",
                "Put the devices in that state again when asked.", 30, "content and type of the frames in that state", 2,
                "Decoded frames show whether that state uses its own frame type or identity.", [i])
        elif i == "duplicates":
            add(6, "Look for a second copy of each frame", "Timing capture with the shortest length that holds the frame, on the link channel, 20 s",
                "Link running, controls at rest.", 25, "whether each frame is sent twice", 2,
                "A second arrival inside one period shows a repeat and its spacing; none within the instrument's re-arm time leaves it open.", [i])
        elif i == "fields":
            add(5, "Declare the controls and hold each one", "Guided capture: each declared control held at two positions",
                "Add the transmitter's controls to the collection setup, then run a new session.", 120,
                "which bytes follow which control", 4, "Bytes that change with exactly one control are assigned to it.", [i])
        elif i == "sync_ambiguity":
            add(7, "Bit-alignment test of the sync word", "Capture after the rotated sync words",
                "Link running.", 20, "which of the bit rotations of the sync is the transmitter's own", 8,
                "A rotation with the same yield is an equivalent alignment, not a different address.", [i])
        elif i.startswith("framing_open"):
            add(3, "More varied frames for the check search", "Captures while a control is moved slowly over its range",
                "Move one control slowly end to end during the capture.", 40, "frame check and coding", 6,
                "Frames that differ in few bits let a check be validated; if none validates, the framing is outside the tested families.", [i])
        elif i == "budget":
            add(8, "Continue in a new session", "The acquisition budget of this session was used up",
                "Start another session in the same collection.", 0, "the questions that were not reached", 2, "", [i])
        elif i == "timing":
            add(6, "Longer capture for the period", "Raw capture of 20 s on one link channel", "Link running.", 25,
                "frame period and hop tour", 2, "A stable period gives the slot time; several periods indicate hopping.", [i])
        else:
            add(9, "Open: %s" % i, st, "", 0, i, None, "", [i])
    roles = ((F.get("membership_link_rest") or {}).get("value") or {}).get("roles") or {}
    if isinstance(roles, list):
        roles = {str(r.get("channel")): r.get("role") for r in roles if isinstance(r, dict)}
    un = [c for c, r in roles.items() if r == "unresolved"]
    if un:
        add(6, "Longer dwell on channels with an unresolved role", "Raw capture of 10 s on channel(s) %s" % ", ".join(map(str, un)),
            "Link running.", 10 * len(un), "hop channel or off-channel copy", 2,
            "Frames at other times on the same slot grid mean a hop channel; weaker copies in step with the main channel mean leakage.", ["membership_link_rest"])
    out.sort(key=lambda x: (x["rank"], x["title"]))
    return {"format": "hdng-next-capture/1", "method": "fixed dependency order of the engine's questions; alternatives counted explicitly; "
            "bits are log2(alternatives), an upper bound, not a measured gain", "items": out}


# ---------------------------------------------------------------------- write the derived files
PROVENANCE = {"sim": ("SIMULATED", "Every value comes from a simulated transmitter and a simulated module. Nothing here was received by "
                              "hardware. The label under it says what kind of evidence it would be on real captures."),
              "replay": ("RECORDED", "Replay of captures recorded earlier with another instrument; not captured by the IRX4."),
              "import": ("RECORDED", "Imported capture file, recorded by someone else's tool; origin as stated in its provenance record. "
                                     "Not captured by this application, and not evidence that the IRX4 capture path works."),
              "irx4": ("LIVE-UNVALIDATED", "Captured by the IRX4 module with firmware that has not been validated on hardware."),
              "mpmv2": ("LIVE-UNVALIDATED", "Captured live by the optional MPM-v2 bench (Sonoff ZBDongle-P, mpm-v2 firmware), not by the IRX4. "
                                            "The bench itself has been used on hardware before; this application's path to it has not been "
                                            "validated on hardware.")}

# experiments each instrument can run (hypothesis layer): None = the IRX4 table in hyp.EXPERIMENTS
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "instruments"))
import caps3 as _C3  # noqa: E402  single operation-level capability source
FEASIBLE = {
    "mpmv2": ("MPM-v2 bench (Sonoff ZBDongle-P)", {
        "payload_bytes": "rxraw after the known sync, up to 1400 air bytes, sync of 1 to 4 bytes (capability descriptor: upstream-measured)",
        "bitrate": "rxraw at the bench presets (" + _C3.rates_text("mpmv2") + "); the CC2652P alone, no second chip",
        "channels": "test each channel with the validated framing, one channel at a time",
        "packet_period_us": "rssitrace (13 us samples, up to 600 bursts) then the revisit time of one link channel",
        "bind_channels": "rssiscan survey with the transmitter alone (128 us window per channel)"}),
}
INSTRUMENT_LABEL = {"irx4": "IRX4 Plus (hdng-rx)", "sim": "IRX4 Plus (simulated)", "replay": "IRX4 Plus (for the next live session)",
                    "import": "IRX4 Plus (for the next live session)"}


def provenance(session):
    m = session.meta()
    ident = m.get("instrument_identity") or {}
    if m.get("mode") == "mpmv2" and ident.get("simulated"):
        return ("SIMULATED", "Captured from the MPM-v2 bench EMULATOR (%s): the adapter and the line protocol are real, the bench and the "
                             "air are simulated. Nothing here was received by hardware." % ident.get("device"))
    if m.get("mode") == "import":
        d = (m.get("instrument") or {}).get("declared_provenance")
        if d == "SIMULATED":
            return ("SIMULATED", "Imported file that the importer declared SIMULATED (written by an emulator or generator, not "
                                 "received from a transmitter). Nothing here was received by hardware.")
        if d is None:
            return ("RECORDED", PROVENANCE["import"][1] + " The importer did not declare the file's origin, and a dump carries no "
                                "marker of it: RECORDED is the file format's claim, not a verified one.")
    return PROVENANCE.get(m.get("mode"), ("UNKNOWN", "origin of the captures not recorded"))


def _stamp_labels(o, tag):
    """in a report structure: every evidence label gets the provenance in front, e.g. 'SIMULATED · MEASURED'"""
    if isinstance(o, dict):
        for k, v in o.items():
            if k == "label" and isinstance(v, str) and not v.startswith(tag):
                o[k] = "%s · %s" % (tag, v)
            else:
                _stamp_labels(v, tag)
    elif isinstance(o, list):
        for v in o:
            _stamp_labels(v, tag)


def finish(session, res, note=None):
    n, d = session.new_analysis()
    tag, why = provenance(session)
    res["provenance"] = {"tag": tag, "meaning": why}
    for f in res.get("findings", []):
        f["provenance"] = tag                 # the engine's evidence label stays in f["label"], underneath
    _dump(os.path.join(d, "result.json"), res)
    res = json.load(open(os.path.join(d, "result.json"), encoding="utf-8"))
    h = hashlib.sha256(open(os.path.join(d, "result.json"), "rb").read()).hexdigest()
    open(os.path.join(d, "result.sha256"), "w", encoding="utf-8").write(h + "  result.json\n")
    inv = inventory(res, session)
    inv["result_sha256"], inv["note"] = h, note
    _dump(os.path.join(d, "inventory.json"), inv)
    # capture advice presupposes a live instrument; an imported file gets its next step from the hypothesis layer
    _dump(os.path.join(d, "next.json"), next_captures(res, inv) if session.meta().get("mode") != "import" else
          {"format": "hdng-next-capture/1", "method": "not applicable to an imported file", "items": []})
    inv["provenance"] = {"tag": tag, "meaning": why}
    _dump(os.path.join(d, "inventory.json"), inv)
    try:
        rep = RP.build(res, None, title="%s: HOPDIAG-NG collection report: %s / %s. %s" % (tag, session.coll.meta()["name"], session.id, why))
        _stamp_labels(rep, tag)
        RP.write(rep, os.path.join(d, "report"))
    except Exception as e:  # noqa: BLE001  (a report failure must not lose the result)
        _dump(os.path.join(d, "report_error.json"), {"error": repr(e)})
    return n, d


def hypothesise(session):
    """candidate explanations and the separating experiment for the latest frozen result -> hypotheses.json (own file)"""
    sys.path.insert(0, os.path.join(HOST, "hypotheses"))
    import hyp  # noqa: PLC0415
    d = session.latest_analysis()
    raw = open(os.path.join(d, "result.json"), "rb").read()
    rk = hyp.rank(hyp.observation(json.loads(raw)))
    rk["result_sha256"] = hashlib.sha256(raw).hexdigest()
    mode = session.meta().get("mode")
    if mode == "stored":
        mode = (session.meta().get("instrument") or {}).get("kind", mode)
    if mode in FEASIBLE:
        name, feas = FEASIBLE[mode]
        rk["next_experiment"] = hyp.next_experiment(rk, feasible=feas, instrument=name)
    else:
        rk["next_experiment"] = hyp.next_experiment(rk, instrument=INSTRUMENT_LABEL.get(mode, "IRX4 Plus (hdng-rx)"))
    _dump(os.path.join(d, "hypotheses.json"), rk)
    with open(os.path.join(session.dir, "hypotheses_history.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps({"analysis": os.path.basename(d), "leading": rk["leading"], "consistent": len(rk["consistent"]),
                            "contradicted": len(rk["contradicted"]), "result_sha256": rk["result_sha256"]}) + "\n")
    return rk


def compare(session):
    """Known-protocol / family similarity for the latest analysis. Reads the frozen result, writes comparison.json
    only. A ranking is a similarity, never a confirmation."""
    d = session.latest_analysis()
    if not d:
        return None
    raw = open(os.path.join(d, "result.json"), "rb").read()
    h = hashlib.sha256(raw).hexdigest()
    frozen = open(os.path.join(d, "result.sha256"), encoding="utf-8").read().split()[0]
    if h != frozen:
        raise RuntimeError("the blind result changed after it was frozen: no comparison")
    res = copy.deepcopy(json.loads(raw))
    F = {f["id"]: f for f in res.get("findings", [])}
    s = RP.link_summary(res) if res.get("findings") else {}
    ops = sorted(int(c) for c, v in (s.get("channels") or {}).items() if "link" in v.get("role", ""))
    starts = sorted(int(c) for c, v in (s.get("channels") or {}).items() if "bind" in v.get("role", ""))
    fr = (F.get("framing") or {}).get("value") or {}
    obs = {"capture_id": "%s/%s" % (session.coll.id, session.id),
           "startup_freqs_mhz": [2400.0 + c for c in starts], "operational_freqs_mhz": [2400.0 + c for c in ops],
           "bitrate_kbps": s["bit_rate"]["value"] / 1000.0 if s.get("bit_rate") else None,
           "operational_period_us": (s.get("link_period_us") or {}).get("value"),
           "raw_prefix_hex": (s.get("address_before_block") or s.get("sync_word") or {}).get("value"),
           "detected_crc": fr.get("crc"), "detected_scrambling": fr.get("transform") if fr.get("transform") not in (None, "plain") else None,
           "detected_fec": "conv_k3_r12+interleave4x4" if fr.get("coded_bytes") else None,
           "signal_disappears_on_tx_off": True if any(k.startswith("energy_") for k in F) else None}
    out = {"format": "hdng-known-protocol-comparison/1", "result_sha256": h,
           "label": "Similarity to known protocols and chip families. Computed after the blind result was frozen. "
                    "A high rank is NOT a confirmation: missing evidence is neutral, incompatible evidence is listed as a contradiction.",
           "observation": obs}
    try:
        from hopdiag_fingerprints import api  # noqa: PLC0415
        db = json.load(open(os.path.join(HOST, "third_party", "hopdiag_fingerprints_db", "protocol_fingerprints.json"), encoding="utf-8"))
        rep = api.query_similarity(obs, db=db, top_k=8)
        out["report"] = rep
        out["status"] = "compared"
    except Exception as e:  # noqa: BLE001
        out["status"] = "comparison not available: %r" % e
    _dump(os.path.join(d, "comparison.json"), out)
    if hashlib.sha256(open(os.path.join(d, "result.json"), "rb").read()).hexdigest() != h:
        raise RuntimeError("blind result modified during comparison")
    return out
