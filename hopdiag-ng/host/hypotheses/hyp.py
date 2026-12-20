"""Hypothesis layer: candidate explanations for a frozen blind result, and the experiment that best separates them.

Kept apart from the blind analysis: it reads a frozen result, never writes into it, and every statement says where it
comes from:
  capture   an observation in the frozen blind result (with its captures)
  tool      a setting printed by the capture tool (measurement metadata, not verified from the bytes)
  source    the fingerprint database built from DIY-Multiprotocol-TX-Module at a pinned commit, cited by file and line
  assumed   an assumption needed to compare the two (stated)

No probabilities are given: the database is not a census of transmitters and has no prior. A candidate is
CONTRADICTED (at least one observation is incompatible with the cited source), or CONSISTENT; per feature the outcome
is support, contradiction or unknown, and a value the database does not confirm is neutral. A protocol is named only
when it is supported on two or more features including a distinctive one; an explicit alternative "not in the
database" is always kept open.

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


# observed check names (engine) -> the database mechanism names they are the same thing as
CHECK_MAP = {"crc16_0x8005": {"CC2500_HW_CRC16_0x8005"},
             "crc16_0x1021": {"XN297_CRC16_CCITT_0x1021", "NRF24_HW_CRC16_CCITT", "SSV7241_CRC16_CCITT_INIT_0x3C18"},
             "crc8": {"NRF24_HW_CRC8"}}
HW_CHECKS = set().union(*CHECK_MAP.values())          # frame-level checks the database names precisely
# the init each database check uses. The XN297 emulation's CRC runs over the on-air (scrambled) bytes with its own init
# and output XOR, so a plain decode cannot show it (None: never matched by a polynomial-and-init observation).
CHECK_INIT = {"NRF24_HW_CRC16_CCITT": "0xFFFF", "CC2500_HW_CRC16_0x8005": "0xFFFF", "SSV7241_CRC16_CCITT_INIT_0x3C18": "0x3C18",
              "XN297_CRC16_CCITT_0x1021": None, "NRF24_HW_CRC8": None}
SCRAMBLERS = {"XN297_LFSR_X7_X3_1_SEED_0x71", "CYRF6936_DSSS_PN_CODE", "RF2500_SCRAMBLE_TABLE", "HS6200_SCRAMBLE_TABLE",
              "SSV7241_XOR_TABLE_30B", "A7105_HARDWARE_WHITENING"}
# features too common to name a protocol on their own (a shared 250 kbit/s rate says little)
FRAMING_BLOCK = {"check", "fec", "whitening", "framing_family", "rf_chip", "frame_bytes"}
COARSE = {"bitrate", "framing_family", "rf_chip", "frame_bytes"}   # frame_bytes: compared within 1 byte, so shared by many
# Structural features fix how a protocol builds and schedules its frames: a check, a whitening or coding, a sync word,
# a packet period, the bind channels. Payload length and a channel subset are only consistency: many unrelated
# protocols share a length, and a few observed channels fit any large table. A protocol is NAMED only with a structural
# support (hypotheses/3); otherwise the uncontradicted ones are listed, ranked, never named.
STRUCTURAL = {"check", "whitening", "fec", "sync_word", "packet_period_us", "bind_channels"}
CHANCE_MAX = 0.02
MAX_PERIODS = 2          # a protocol citing many periods matches some interval by chance (DEF-02)
MIN_CHANNELS = 3         # two channels in a small table are not a corroboration (DEF-02)
ALL_FEATURES = ("bitrate", "framing_family", "rf_chip", "payload_bytes", "frame_bytes", "check", "whitening", "fec", "sync_word",
                "channels", "packet_period_us", "bind_channels")


def predictions(p):
    """what the cited source says this protocol does, per comparable feature. Only CONFIRMED_CONSTANT entries are
    used: an implementation assumption, a runtime-generated value or an unknown is no prediction (neutral)."""
    meta = db()["metadata"]
    out = {}

    def solid(name):
        v, f = _val(p, name)
        return (v, f) if v and f.get("status") in SOLID else (None, f)
    v, f = solid("packet_timing")
    if v and v.get("packet_lengths_bytes"):
        out["payload_bytes"] = (sorted(set(v["packet_lengths_bytes"])), _cite(f, meta))
        out["frame_bytes"] = (sorted(set(v["packet_lengths_bytes"])), _cite(f, meta))
    if v and v.get("periods_us"):
        out["packet_period_us"] = (sorted(set(v["periods_us"])), _cite(f, meta))
    v, f = solid("modulation_phy")
    if v and v.get("bitrates_kbps"):
        out["bitrate"] = (sorted({int(b * 1000) for b in v["bitrates_kbps"]}), _cite(f, meta))
    v, f = solid("frequency_hopping")
    # a single "constant" channel in the database is usually an extractor artefact (Bayang, Q303 hop on channels
    # derived from the ID at run time): only tables of two or more channels are used
    if v and (v.get("channel_count_unique") or 0) >= 2 and v.get("freqs_mhz"):
        out["channels"] = (sorted(set(v["freqs_mhz"])), _cite(f, meta))
    v, f = solid("binding")
    if v and v.get("bind_freqs_mhz"):
        out["bind_channels"] = (sorted(set(v["bind_freqs_mhz"])), _cite(f, meta))
    v, f = solid("packet_framing_pid_seq")
    if v and v.get("framing_family") and v["framing_family"] != "UNKNOWN":
        out["framing_family"] = ([v["framing_family"]], _cite(f, meta))
    v, f = solid("crc_checksum")
    if v and v.get("mechanisms"):
        out["check"] = (sorted(m for m in v["mechanisms"] if m), _cite(f, meta))
    v, f = solid("whitening_scrambling")
    if v and v.get("algorithms"):
        out["whitening"] = (sorted(a for a in v["algorithms"] if a), _cite(f, meta))
    v, f = solid("error_correction")
    if v and v.get("mechanisms"):
        out["fec"] = (sorted(m for m in v["mechanisms"] if m), _cite(f, meta))
    v, f = solid("preamble_sync")
    if v and (v.get("sync_word_hex") or v.get("id_code_hex")):
        out["sync_word"] = ([(v.get("sync_word_hex") or v.get("id_code_hex")).lower()], _cite(f, meta))
    v, f = _val(p, "rf_chipset")
    if v:
        out["rf_chip"] = ([v], _cite(f, meta))
    return out


RELIABLE = ("MEASURED", "DERIVED")


def observation(result, channel_base_mhz=2400):
    """comparable observations from a frozen blind result: {feature: {"values": [...], "from": capture|tool, "evidence": [...], "note"}}.
    Only findings labelled MEASURED or DERIVED are used; INFERRED and UNRESOLVED ones are not evidence here."""
    o = {}
    F = {f["id"]: f for f in result.get("findings", []) if f.get("label") in RELIABLE or f["id"] == "tool_reported_settings"}

    def put(k, vals, frm, ev, note=None):
        if vals:
            # evidence block: every feature read off the one framing decode (check, coding, whitening, family, chip,
            # length) is one piece of evidence, however many features it fills (Grok cfa5d7d)
            o[k] = {"values": sorted(set(vals)), "from": frm, "evidence": ev, "note": note,
                    "block": "framing" if k in FRAMING_BLOCK else k}
    fams = [f for f in result.get("findings", []) if f["id"].startswith("family_") and f["id"].count("_") == 1 and f["label"] in RELIABLE]
    put("payload_bytes", [f["value"]["bytes"] for f in fams if f["value"].get("level") == "payload"], "capture", sorted({e for f in fams for e in f["evidence"]}),
        "payload bytes as printed by the dump tool; whether a protocol's source counts the same bytes is an assumption")
    mhz = lambda chs: [channel_base_mhz + c for c in chs]
    ch = F.get("channels")
    if ch:
        put("channels", mhz(ch["value"]["channels"]), "capture", ch["evidence"],
            "MHz = %d + channel number; channels on which packets were received; a scan can miss channels (lower bound)" % channel_base_mhz)
    rep = F.get("tool_reported_settings")
    if rep:
        put("bitrate", [s["bitrate"] for s in rep["value"]["segments"] if isinstance(s.get("bitrate"), int)], "tool", rep["evidence"])
        if rep["value"].get("format") == "xn297dump-text":
            put("framing_family", ["XN297"], "tool", rep["evidence"], "the dump tool prints only frames that passed its XN297 check; it does not tell XN297 from XN297L or the enhanced form")
    if "rate" in F and isinstance(F["rate"]["value"], dict) and F["rate"]["value"].get("rate"):
        put("bitrate", [F["rate"]["value"]["rate"]], "capture", F["rate"]["evidence"])
    pc = F.get("packet_period_candidate")
    if pc and pc["value"].get("period_us"):
        put("packet_period_us", [pc["value"]["period_us"]], "tool-interval", pc["evidence"],
            "shortest recurring interval between packets the dump tool received; a match with a cited period supports, a "
            "mismatch is neutral (the tool's reception shapes the intervals)")
    ht = F.get("hop_timing")
    if ht and ht["value"].get("packet_period_us"):
        put("packet_period_us", [round(ht["value"]["packet_period_us"])], "capture", ht["evidence"], "packet period from the transmitter-alone burst repetition")
    mem = [f for f in result.get("findings", []) if f["id"].startswith("membership_") and f["label"] in RELIABLE]
    if mem and mem[-1]["value"].get("hop_set"):
        put("channels", mhz(mem[-1]["value"]["hop_set"]), "capture", mem[-1]["evidence"],
            "MHz = %d + channel number; hop channels found (lower bound)" % channel_base_mhz)
    if "fast_family" in F:
        put("framing_family", ["XN297"], "capture", F["fast_family"]["evidence"], "XN297 preamble capture validated by the XN297 frame check")
    fr = F.get("framing")
    if fr:
        v, ev = fr["value"], fr["evidence"]
        crc = v.get("crc")
        ti_fec = v.get("family") == "ti_fec_pn9_interleaved" or "coded_bytes" in v
        if crc:
            if ti_fec and crc != "crc16_0x8005":
                put("check", ["software:" + crc], "capture", ev, "a %s inside FEC-coded frames: not the CC2500's own CRC (0x8005), so computed by the "
                    "transmitter's software" % crc)
            else:
                # the measurement includes the init: a polynomial alone does not identify a check (Grok cfa5d7d, M3)
                init = str(v.get("init") or v.get("effective_init") or "").upper().replace("0X", "0x")
                put("check", [crc + ("@" + init if init else "")], "capture", ev, "frame check validated on the captured frames "
                    "(polynomial and init)")
        if ti_fec:
            put("rf_chip", ["CC2500"], "capture", ev, "TI convolutional FEC with interleaving and PN9 is produced by the CC2500 packet engine; "
                "an nRF24L01, XN297, A7105 or CYRF6936 cannot send it")
            put("fec", ["TI_CONV_FEC_INTERLEAVED"], "capture", ev)
            put("whitening", ["PN9"], "capture", ev)
            put("framing_family", ["CC2500_NATIVE"], "capture", ev, "TI packet engine with FEC and PN9: CC2500 native framing")
            if v.get("plaintext_bytes"):
                put("frame_bytes", [v["plaintext_bytes"]], "capture", ev, "decoded bytes after FEC; the source's packet length may count a length byte or address differently (compared within 1 byte)")
        elif v.get("kind") == "plain":
            put("fec", ["NONE"], "capture", ev)
            t = (v.get("transform") or "none").lower()
            put("whitening", ["PN9" if "pn9" in t else "NONE" if t in ("none", "plain", "") else t.upper()], "capture", ev)
            if crc == "crc16_0x8005" and "pn9" in t:
                put("framing_family", ["CC2500_NATIVE"], "capture", ev, "CRC-16 0x8005 init 0xFFFF with PN9 whitening is the CC2500 packet engine's own framing")
                put("rf_chip", ["CC2500"], "capture", ev, "the CC2500 packet engine's own CRC and PN9 whitening: a transmitter with another chip "
                    "would have to reproduce both in software")
            if v.get("covered_bits"):
                n = v["covered_bits"] // 8
                variants = [f2["value"]["covered_bits"] // 8 for f2 in result.get("findings", [])
                            if f2["id"].startswith("frame_length_variant_") and f2["label"] in RELIABLE and f2["value"].get("covered_bits")]
                put("frame_bytes", [n] + variants, "capture", ev + [e for f2 in result.get("findings", []) if f2["id"].startswith("frame_length_variant_") for e in f2["evidence"]],
                    "bytes covered by the validated check (length byte included when present); compared within 1 byte")
        sy = F.get("sync_reanchored") or F.get("sync")
        sv = (sy["value"].get("sync") if sy else None)
        txt = fr["statement"]
        m = __import__("re").search(r"re-anchored to the 32 bits before the checked region: ([0-9a-f]{8})", txt)
        if m:
            sv = m.group(1)
        if sv:
            put("sync_word", [sv.lower()], "capture", (sy or fr)["evidence"], "sync word the validated frames follow; a 16-bit CC2500 sync is compared with its last 16 bits")
    return o


def _near(a, b, tol):
    return abs(a - b) <= tol


def _compare(feature, obs, pred):
    """-> 'support' | 'contradiction' | None (not comparable: neutral)"""
    ov, pv = set(obs["values"]), set(pred)
    if feature in ("payload_bytes", "bitrate"):
        return "support" if ov & pv else "contradiction"
    if feature == "frame_bytes":
        if any(_near(a, b, 1) for a in ov for b in pv):
            return "support"
        return "contradiction" if all(abs(a - b) > 2 for a in ov for b in pv) else None
    if feature == "channels":
        return "support" if all(any(_near(a, b, 0.6) for b in pv) for a in ov) else "contradiction"
    if feature == "bind_channels":       # a transmitter alone need not be in bind mode: a mismatch is not a contradiction
        return "support" if any(_near(a, b, 0.6) for a in ov for b in pv) else None
    if feature == "packet_period_us" and obs.get("from") == "tool-interval":
        return "support" if any(abs(a - b) <= 0.03 * b for a in ov for b in pv) else None
    if feature == "packet_period_us":
        return "support" if any(abs(a - b) <= 0.03 * b for a in ov for b in pv) else "contradiction"
    if feature == "framing_family":
        norm = lambda x: x.split("_")[0].replace("XN297L", "XN297") if x.startswith("XN297") else x
        return "support" if {norm(x) for x in ov} & {norm(x) for x in pv} else "contradiction"
    if feature == "rf_chip":
        # the observation comes from a chip's own packet engine (TI FEC / CC2500 CRC+PN9): a protocol written for any
        # other chip, including the XN297 emulations that run on either an nRF24L01 or a CC2500, cannot produce it
        return "support" if next(iter(ov)) in pv else "contradiction"
    if feature == "check":
        if any(x.startswith("software:") for x in ov):
            if pv & {"SOFTWARE_CRC"}:
                return None           # the database does not give the polynomial of a software CRC: neutral
            return "contradiction" if pv & {"CC2500_HW_CRC16_0x8005"} and not (pv - {"CC2500_HW_CRC16_0x8005", "NONE_OR_HW_DEFAULT"}) else None
        same, poly_only = set(), set()
        for x in ov:
            poly, _, init = x.partition("@")
            for mech in CHECK_MAP.get(poly, set()):
                want = CHECK_INIT.get(mech)
                (same if init and want and init.upper() == want.upper() else poly_only).add(mech)
        if same & pv:
            return "support"                           # polynomial AND init
        if poly_only & pv:
            return None                                # polynomial only: not an identification (interim, pending the review)
        named = pv & HW_CHECKS
        return "contradiction" if named and "SOFTWARE_CRC" not in pv else None
    if feature == "whitening":
        if "NONE" in ov:
            if "XN297_UNSCRAMBLED" in pv:
                return "support"
            return "contradiction" if pv and pv <= SCRAMBLERS else None
        if "PN9" in ov:                  # CC2500 PN9 is not in the database's vocabulary: never a support, only a contradiction
            return "contradiction" if pv & (SCRAMBLERS | {"XN297_UNSCRAMBLED"}) else None
        return None
    if feature == "fec":
        if pv & {"CYRF_DSSS_SPREADING", "RF2500_4X_REDUNDANT_FEC"}:
            return "contradiction"       # a CC2500 or nRF24 demodulated it without de-spreading / the RF2500 code
        return None
    if feature == "sync_word":
        # DEF-02: only a sync word of the SAME length supports; a shorter cited word that matches the observed word's
        # tail is neutral (16 bits match by chance far too often to name a protocol); a tail that differs contradicts
        o = next(iter(ov))
        for q in pv:
            if len(q) == len(o):
                return "support" if o == q else "contradiction"
        for q in pv:
            if len(q) < len(o):
                return None if o[-len(q):] == q else "contradiction"
        return None
    return None


UNKNOWN = "UNKNOWN (not in the database)"


def rank(obs):
    """every database protocol against the observations, plus the explicit alternative that the transmitter is none of them.

    A protocol is CONTRADICTED by any incompatible observation. Among the rest it can be NAMED as a leading candidate only
    if it is supported on at least two features of which at least one is distinctive (not merely bit rate or chip family).
    Otherwise the layer abstains from naming a protocol; the consistent ones are listed, never ranked as likely."""
    cons, contra, untestable = [], [], []
    for p in protocols():
        pred = predictions(p)
        sup, con, unk = [], [], []
        for k, o in obs.items():
            if k not in pred:
                unk.append({"feature": k, "why": "the database has no confirmed value for this protocol (neutral)"})
                continue
            r = _compare(k, o, pred[k][0])
            item = {"feature": k, "observed": o["values"], "observed_from": o["from"], "evidence": o["evidence"], "assumption": o.get("note"),
                    "source_says": pred[k][0], "source": pred[k][1]}
            if r == "support":
                sup.append(item)
            elif r == "contradiction":
                con.append(item)
            else:
                unk.append({"feature": k, "why": "observed and cited values cannot be compared directly (neutral)", "source_says": pred[k][0], "source": pred[k][1]})
        dist = [x["feature"] for x in sup if x["feature"] not in COARSE]
        c = {"protocol": p["protocol_name"], "source_file": p.get("source_file"), "supports": sup, "contradictions": con,
             "unknown": unk, "not_comparable": [u["feature"] for u in unk], "distinctive_supports": dist,
             "summary": "supported on %d feature(s) (%d distinctive), contradicted on %d, unknown on %d"
                        % (len(sup), len(dist), len(con), len(unk))}
        (contra if con else cons if sup else untestable).append(c)
    key = lambda c: (-len([x for x in c["supports"] if x["feature"] in STRUCTURAL]), -len(c["distinctive_supports"]),
                     -len(c["supports"]), c["protocol"])
    cons.sort(key=key)
    contra.sort(key=lambda c: (len(c["contradictions"]), -len(c["supports"]), c["protocol"]))
    for c in cons:
        c["structural_supports"] = [x["feature"] for x in c["supports"] if x["feature"] in STRUCTURAL]
        # a structural support that the dump TOOL observed (an interval between packets it received) is weaker than one
        # measured on the capture: it counts only when an independent channel-table match corroborates it, and that
        # match must be improbable by chance (all k observed channels inside a table of n of the 84 channels:
        # (n/84)^k <= CHANCE_MAX)
        tool_only = [x for x in c["supports"] if x["feature"] in STRUCTURAL and x.get("observed_from") == "tool-interval"]
        if tool_only and len(tool_only) == len(c["structural_supports"]):
            ch = next((x for x in c["supports"] if x["feature"] == "channels"), None)
            per = next((x for x in c["supports"] if x["feature"] == "packet_period_us"), None)
            m = len(per["source_says"]) if per else 1          # cited periods: each is a chance to match (DEF-02)
            k = len(ch["observed"]) if ch else 0
            chance = min(1.0, m * (len(ch["source_says"]) / 84.0) ** k) if ch else 1.0      # clamped (DEF-22)
            c["corroboration"] = {"channels_support": bool(ch), "observed_channels": k, "cited_periods": m,
                                  "chance_of_channel_match": round(chance, 5), "max": CHANCE_MAX,
                                  "rule": "interim (pending the statistical review): at most %d cited periods, at least %d "
                                          "observed channels, m*(n/84)^k <= %g" % (MAX_PERIODS, MIN_CHANNELS, CHANCE_MAX)}
            if chance > CHANCE_MAX or m > MAX_PERIODS or k < MIN_CHANNELS:
                c["structural_supports"] = []
                c["structural_not_counted"] = ("the only structural support (%s) was observed by the dump tool and is not "
                                               "corroborated: chance %.3g (limit %g), %d cited period(s) (limit %d), %d observed "
                                               "channel(s) (minimum %d)" % (", ".join(x["feature"] for x in tool_only), chance,
                                                                             CHANCE_MAX, m, MAX_PERIODS, k, MIN_CHANNELS))
    for c in cons:
        c["independent_blocks"] = sorted({obs[x["feature"]].get("block", x["feature"]) for x in c["supports"] if x["feature"] not in COARSE})
    eligible = [c for c in cons if len(c["independent_blocks"]) >= 2 and c["structural_supports"]]
    lead = [c for c in eligible if key(c)[:3] == key(eligible[0])[:3]] if eligible else []
    distinct_obs = [k for k in obs if k not in COARSE]
    if not obs:
        why = "nothing in the blind result is comparable with the database"
    elif not lead and not distinct_obs:
        why = "evidence too thin: only coarse features (%s) were observed, and they are shared by many protocols" % ", ".join(sorted(obs))
    elif not lead and cons and not any(c["structural_supports"] for c in cons):
        why = ("no structural feature (check, whitening/coding, sync word, packet period, bind channels) supports any protocol: payload "
               "length and channels alone fit many protocols; the %d supported, uncontradicted protocol(s) are listed, none is named" % len(cons))
    elif not lead and cons:
        why = ("no protocol is supported by a structural feature and by a second, independent non-coarse observation (features "
               "read off one framing decode count once): the %d supported, uncontradicted protocol(s) are listed, none is named" % len(cons))
    elif not lead:
        why = "every protocol in the database with a comparable value is contradicted by at least one observation"
    else:
        why = None
    unknown = {"protocol": UNKNOWN, "status": "always open",
               "statement": "the transmitter may use a protocol that is not in this database (another firmware, a variant, a newer version); "
                            "it predicts nothing, so no observation can contradict it. It is %s." % (
                                ("the only remaining explanation among the protocols the database describes: every one with a comparable "
                                 "value is contradicted%s" % ("; %d more have no comparable value at all" % len(untestable) if untestable else ""))
                                if not cons else
                                "an open alternative beside the named candidate(s)" if lead else "an open alternative; no database protocol is named")}
    top = (len(lead[0]["supports"]), len(lead[0]["distinctive_supports"])) if lead else (0, 0)
    return {"format": "hdng-hypotheses/5",
            "database": {k: db()["metadata"].get(k) for k in ("upstream_repository", "upstream_commit", "protocol_count")},
            "observations": obs, "leading": [c["protocol"] for c in lead], "named": bool(lead),
            "consistent": cons, "contradicted": contra, "untestable": [{"protocol": c["protocol"], "not_comparable": c["not_comparable"]} for c in untestable],
            "unknown_alternative": unknown,
            "naming_rule": "a protocol is named only if it is uncontradicted and supported by at least two independent, non-coarse "
                           "evidence blocks (every feature read off one framing decode is one block; bit rate, chip family, framing "
                           "family and frame length are coarse), one of them structural (%s); a check matches only on polynomial "
                           "and init; payload length and channels alone never name a protocol; a structural support "
                           "observed only by a dump tool (packet intervals) counts only with a channel-table match whose chance "
                           "is at most %g" % (", ".join(sorted(STRUCTURAL)), CHANCE_MAX),
            "confidence_statement": "no probability is given: the database is a list of protocols in one firmware project, not a census of "
                                    "transmitters. " + ("%d protocol(s) named as leading candidate(s), supported on %d feature(s) (%d distinctive); "
                                                        % (len(lead), top[0], top[1]) if lead else "No protocol named: %s. " % why)
                                    + "%d supported and uncontradicted, %d contradicted, %d with no comparable value; the transmitter may also be "
                                      "outside the database." % (len(cons), len(contra), len(untestable)),
            "abstain": not lead, "abstain_reason": why}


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


def next_experiment(ranking, available=None, feasible=None, instrument="IRX4 Plus (hdng-rx)"):
    """the experiment that best separates the candidates from each other AND from the alternative that the transmitter is
    not in the database. `available`: features an existing recording can already answer (answered from the recording,
    not asked of the operator). `feasible`: {experiment id: feasibility text} for the selected instrument (None = the
    IRX4 table above); experiments the instrument cannot run are listed as such and never proposed."""
    if ranking.get("named"):
        cands = [c for c in ranking["consistent"] if c["protocol"] in ranking["leading"]]
    else:
        cands = ranking["consistent"][:12]
    names = [c["protocol"] for c in cands]
    P = {p["protocol_name"]: predictions(p) for p in protocols() if p["protocol_name"] in names}
    obs = ranking["observations"]
    table, best = [], None
    for eid, feat, what, secs, feas, safety in EXPERIMENTS:
        if feasible is not None:
            if eid not in feasible:
                table.append({"experiment": eid, "separates": False, "reason": "%s cannot run this experiment" % instrument})
                continue
            feas = feasible[eid]
        if feat in obs and feat != "channels":
            table.append({"experiment": eid, "separates": False, "reason": "already observed in this session"})
            continue
        buckets, unknown = {}, []
        for n in names:
            pr = P.get(n, {}).get(feat)
            if pr is None:
                unknown.append(n)
            else:
                buckets.setdefault(json.dumps(pr[0]), []).append(n)
        if not buckets:
            table.append({"experiment": eid, "separates": False, "cannot_predict": unknown,
                          "reason": "no candidate's source fixes this value, so no outcome could tell a candidate from the not-in-database alternative"})
            continue
        # outcomes: each predicted value (weight = number of candidates predicting it) and "none of the predictions"
        # (weight 1: the not-in-database alternative). Survivors of an outcome: the candidates predicting it, those
        # that predict nothing, and the not-in-database alternative.
        w_none, tot = 1, sum(len(b) for b in buckets.values()) + 1
        surv = [(len(b), len(b) + len(unknown) + 1) for b in buckets.values()] + [(w_none, len(unknown) + 1)]
        expected = sum(w * n for w, n in surv) / tot
        e = {"experiment": eid, "separates": True, "what": what, "seconds": secs, "feasibility": feas, "safety": safety,
             "instrument": instrument, "from_existing_recording": bool(available and feat in available),
             "predictions": [{"outcome": json.loads(k), "predicted_by": v,
                              "source": [P[n][feat][1] for n in v[:3]],
                              "if_observed": "keeps %s (and the not-in-database alternative); eliminates %s" % (
                                  v, [x for x in names if x not in v and x not in unknown] or "no other named candidate")}
                             for k, v in sorted(buckets.items(), key=lambda kv: -len(kv[1]))],
             "if_none_match": "every candidate with a prediction is eliminated; %s remain" % (
                 ("%s (no prediction) and the not-in-database alternative" % unknown) if unknown else "only the not-in-database alternative"),
             "cannot_predict": unknown, "expected_survivors": round(expected, 2), "candidates": len(names),
             "inconclusive_if": "the capture is refused, empty or too short to measure the value: then nothing is eliminated. A match keeps a "
                                "candidate but does not confirm it: a protocol outside the database could produce the same value"}
        table.append(e)
        if best is None or (e["from_existing_recording"], -e["expected_survivors"]) > (best["from_existing_recording"], -best["expected_survivors"]):
            best = e
    base = {"format": "hdng-next-experiment/2", "candidates": names, "alternative": UNKNOWN, "instrument": instrument, "considered": table}
    if not names:
        return dict(base, abstain=True, reason="no database protocol is consistent with the observations: only the not-in-database alternative remains; "
                                               "no experiment can tell it apart from nothing")
    if best is None and table and all("cannot run" in t.get("reason", "") for t in table):
        return dict(base, abstain=True, reason="%s cannot run any of the experiments that could test these candidates' predictions" % instrument)
    if best is None:
        return dict(base, abstain=True,
                    reason="no experiment %s can run distinguishes %s from the not-in-database alternative: their sources fix no further value it "
                           "can measure, or it is already measured" % (instrument, "the candidate" if len(names) == 1 else "these %d candidates" % len(names)))
    return dict(base, abstain=False, choice=best,
                why="smallest expected number of surviving explanations (%.2f of %d candidates plus the not-in-database alternative)%s" % (
                    best["expected_survivors"], len(names), "; an existing recording can answer it, so nothing is asked of the operator" if best["from_existing_recording"] else ""))
