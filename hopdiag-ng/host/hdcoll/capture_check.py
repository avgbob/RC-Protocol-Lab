"""Per-recording capture validation for guided contributor sessions (format hdng-capture-check/1).

Each guided step asks one question. A recording is judged on two separate axes:

  integrity    is the file intact and readable: a known capture format, few malformed lines, not cut off, packets present
  information  does it answer the step's question, compared with the recordings already accepted in this session

and gets one verdict:

  valid               answers the question (limits of the instrument that do not stop it are listed, nothing is repeated)
  insufficient        intact or not, it does not hold what the question needs; repeating it the same way, done as the
                      instruction says, would fix that
  contradictory       it holds something that conflicts with what the step was meant to record or with the session
                      (another emitter, the same file again, the wrong control, the wrong state)
  instrument-limited  the question cannot be answered with this capture tool in this mode; repeating the same capture
                      would not help (the instruction says what would, or nothing when nothing practical would)

Every verdict but valid carries ONE plain instruction. Nothing here knows or tests a protocol: the checks are counts,
identities the capture tool reported (address) or the frames show (length), sustained byte values, channels and
intervals. A transmitter unlike the F35 is judged by the same rules (tested on other recordings). Thresholds are in
THRESHOLDS; how they were set is in docs/contributors/CAPTURE_VALIDATION.md."""
from __future__ import annotations

import hashlib
import json
import os
import statistics
import sys
from collections import Counter

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "imports"))
import formats  # noqa: E402

FORMAT = "hdng-capture-check/1"
THRESHOLDS = {
    "min_packets": 30,            # contrib_steps sufficiency.min_frames_per_step
    "max_malformed_share": 0.05,  # malformed / record lines
    "min_channels_hop": 3,        # contrib_steps sufficiency.min_channels
    "min_intervals": 10,          # positive intervals needed for a timing statement
    "sustain": 5,                 # a byte value counts as held when it occurs in at least this many frames
    "counter_change_share": 0.5,  # a byte changing between more than half of consecutive frames is a counter
    "min_regime_frames": 5,       # frames of each identity needed to show a change of identity (bind)
    "same_frames_share": 0.9,     # this share of identical frame sequence = the same recording again
}
STEPS = ("tx_alone", "bind", "link_rest", "control", "switches", "rx_alone")


# ---------------------------------------------------------------------- what a recording holds
def summarise(text):
    """protocol-free summary of one recording"""
    parser, _ = formats.detect(text)
    raw_sha = hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()
    if not parser:
        return {"format": None, "sha256": raw_sha, "records": [], "packets": 0, "quality": {}}
    d = parser.parse(text)
    recs = d["records"]
    seg_addr = {s["seg"]: (s.get("reported") or {}).get("address") for s in d.get("segments", [])}
    frames = []
    for r in recs:
        addr = seg_addr.get(r.get("seg"))
        dt = r.get("dt_us") if r.get("dt_us") is not None else r.get("printed_us")
        frames.append({"ch": r.get("ch"), "data": r["data"], "addr": addr, "dt": dt})
    last = text.rstrip("\n").rsplit("\n", 1)[-1] if text.strip() else ""
    cut = bool(text) and not text.endswith("\n") and bool(last) and recs and recs[-1].get("line") == len(text.splitlines()) \
        and not parser.parse(last + "\n")["records"]
    return {"format": d["format"], "level": d.get("level"), "sha256": raw_sha, "frames": frames, "packets": len(frames),
            "quality": d.get("quality", {}), "channel_table": any("channel-order" in n for n in d.get("quality", {}).get("notes", [])),
            "ends_mid_line": bool(cut)}


def identity(f):
    """what tells one emitter from another without knowing its protocol: the address the tool reported, else the length"""
    return ("addr", f["addr"]) if f.get("addr") else ("len", len(f["data"]) // 2)


def _ids(frames):
    return Counter(identity(f) for f in frames)


def modal(frames):
    """the frames of the most common length (zero-length and short side frames left out of byte analysis)"""
    if not frames:
        return []
    n = Counter(len(f["data"]) for f in frames).most_common(1)[0][0]
    return [f for f in frames if len(f["data"]) == n and n]


def _counters(frames):
    """byte positions that change without any control: counters (every frame, or a constant step with resent packets)
    and bytes fixed by the channel"""
    frames = modal(frames)
    if len(frames) < 3:
        return set()
    n = min(len(f["data"]) for f in frames) // 2
    out = set()
    for i in range(n):
        v = [int(f["data"][2 * i:2 * i + 2], 16) for f in frames]
        ch = sum(1 for a, b in zip(v, v[1:]) if a != b)
        if ch > THRESHOLDS["counter_change_share"] * (len(frames) - 1):
            out.add(i)                                   # changes on most frames
            continue
        runs = [x for k, x in enumerate(v) if k == 0 or x != v[k - 1]]
        steps = Counter((b - a) % 256 for a, b in zip(runs, runs[1:]))
        if len(runs) >= 8 and len(set(runs)) >= 6 and steps and steps.most_common(1)[0][1] >= 0.6 * (len(runs) - 1):
            out.add(i)                                   # steps by a constant amount, each value repeated (resent packets)
            continue
        by_ch = {}
        for f, x in zip(frames, v):
            if f.get("ch") is not None:
                by_ch.setdefault(f["ch"], Counter())[x] += 1
        if len(by_ch) >= 3 and len({c.most_common(1)[0][0] for c in by_ch.values()}) == len(by_ch) and \
                all(c.most_common(1)[0][1] >= 0.9 * sum(c.values()) for c in by_ch.values()):
            out.add(i)                                   # fixed by the channel (a channel index), not by a control
    return out


def held_values(frames, skip=()):
    """byte position -> set of values held (occurring in at least `sustain` frames)"""
    frames = modal(frames)
    if not frames:
        return {}
    n = min(len(f["data"]) for f in frames) // 2
    out = {}
    for i in range(n):
        if i in skip:
            continue
        c = Counter(f["data"][2 * i:2 * i + 2] for f in frames)
        out[i] = {v for v, k in c.items() if k >= THRESHOLDS["sustain"]}
    return out


def _timing(frames):
    dts = [f["dt"] for f in frames if isinstance(f.get("dt"), (int, float)) and f["dt"] > 0]
    if len(dts) < THRESHOLDS["min_intervals"]:
        return {"ok": False, "intervals": len(dts)}
    med = statistics.median(dts)
    near = sum(1 for x in dts if abs(x - med) <= 0.05 * med) / len(dts)
    return {"ok": near >= 0.3, "intervals": len(dts), "median_us": med, "share_near_median": round(near, 3)}


def _instrument(s):
    """what this capture tool in this mode can and cannot show, from the file alone"""
    fmt = s.get("format") or ""
    chans = {f["ch"] for f in s["frames"] if f["ch"] is not None}
    fixed = fmt == "xn297dump-enhanced-text" or (fmt.startswith("mpmv2") and len(chans) <= 1)
    return {"tool": fmt, "fixed_channel": fixed, "channels_seen": sorted(chans),
            "hop_order": "not with this tool mode (it listens on one channel)" if fixed else "possible"}


# ---------------------------------------------------------------------- the check
def check(text, step, control=None, context=None, seconds=None):
    """text: the recording. step: contrib_steps id. control: the control moved (control step). context: list of earlier
    ACCEPTED results of this session (what check() returned, with their summaries). Returns the verdict document."""
    if step not in STEPS:
        raise ValueError("unknown step %r" % step)
    s = summarise(text)
    ctx = [c for c in (context or []) if c.get("verdict") in ("valid", "instrument-limited")]
    inst = _instrument(s) if s.get("format") else {"tool": None}
    integ, info, reasons = [], [], []
    T = THRESHOLDS

    def out(verdict, instruction, repeat):
        return {"format": FORMAT, "step": step, "control": control, "verdict": verdict, "repeat": repeat,
                "instruction": instruction, "integrity": integ, "information": info, "reasons": reasons,
                "instrument": inst, "summary": {k: s[k] for k in ("format", "sha256", "packets") if k in s},
                "_s": s}

    # ---------------- integrity
    q = s.get("quality", {})
    integ.append({"check": "format", "ok": bool(s["format"]), "detail": s["format"] or "not a capture file this tool reads"})
    if not s["format"]:
        reasons.append("the file is not a capture recording")
        return out("insufficient", "This file is not a recording from the capture tool. Record the step again with the tool running.", True)
    mal = q.get("malformed", 0) / max(1, q.get("record_lines", 0))
    integ.append({"check": "malformed", "ok": mal <= T["max_malformed_share"], "detail": "%.1f%% of packet lines unreadable" % (100 * mal)})
    integ.append({"check": "complete", "ok": not s["ends_mid_line"], "detail": "ends in the middle of a line" if s["ends_mid_line"] else "ends cleanly"})
    empty_ok = step == "rx_alone"
    integ.append({"check": "packets", "ok": s["packets"] >= T["min_packets"] or empty_ok,
                  "detail": "%d packets (at least %d needed)" % (s["packets"], T["min_packets"])})
    if mal > T["max_malformed_share"]:
        reasons.append("too many unreadable lines")
        return out("insufficient", "The recording is garbled. Close other programs that use the device, then record this step again.", True)
    if s["packets"] < T["min_packets"] and not empty_ok:
        reasons.append("too few packets")
        why = "stopped early" if s["ends_mid_line"] else "nothing much was received"
        return out("insufficient", "Too few packets were received (%s). Keep the transmitter about 1 m from the device, switched on, "
                   "and record this step again for the full time." % why, True)

    frames = s["frames"]
    ids = _ids(frames)
    main_id = ids.most_common(1)[0][0] if ids else None

    # ---------------- the same recording again (any step)
    for c in ctx:
        cs = c["_s"]
        if cs["sha256"] == s["sha256"] or (frames and len(cs["frames"]) == len(frames)
                                           and sum(a["data"] == b["data"] for a, b in zip(cs["frames"], frames)) >= T["same_frames_share"] * len(frames)):
            reasons.append("same frames as the accepted recording of step %s" % c["step"])
            info.append({"question": "new observation", "ok": False, "detail": "identical to step %s" % c["step"]})
            return out("contradictory", "This is the same recording as an earlier step. Record this step again as a new recording.", True)

    # ---------------- the session's emitter (link identities established by earlier accepted steps)
    link_ids = set()
    for c in ctx:
        if c["step"] in ("link_rest", "control", "switches"):
            link_ids |= set(_ids(c["_s"]["frames"]))
        elif c["step"] == "bind" and c.get("bound_identity"):
            link_ids.add(tuple(c["bound_identity"]))
    kinds = {i[0] for i in ids} & {i[0] for i in link_ids}      # an address can only be compared with an address
    if step in ("link_rest", "control", "switches") and kinds and not (set(ids) & link_ids):
        reasons.append("no packet from the transmitter recorded in earlier steps")
        info.append({"question": "same transmitter as the session", "ok": False, "detail": "identities %s, session %s" % (dict(ids), sorted(link_ids))})
        return out("contradictory", "These packets come from another device, not your transmitter. Switch off other 2.4 GHz devices "
                   "nearby, keep your transmitter about 1 m from the capture device, and record this step again.", True)

    res = out("valid", None, False)
    tm = _timing(frames)
    chans = {f["ch"] for f in frames if f["ch"] is not None and identity(f) == main_id}   # the transmitter's own frames

    if step == "tx_alone":
        info.append({"question": "what the transmitter sends alone", "ok": True, "detail": "%d packets, identity %s" % (s["packets"], main_id)})
        if link_ids and main_id in link_ids:
            reasons.append("the packets are the bound link's")
            res.update(verdict="contradictory", repeat=True,
                       instruction="The aircraft seems to be on already. Switch the aircraft OFF, then record this step again with only the transmitter on.")
    elif step == "bind":
        order = []
        for f in frames:
            i = identity(f)
            if not order or order[-1][0] != i:
                order.append([i, 0])
            order[-1][1] += 1
        firsts = {}
        for i, n in order:
            firsts[i] = firsts.get(i, 0) + n
        regimes = [i for i in dict.fromkeys(i for i, _ in order) if firsts[i] >= T["min_regime_frames"]]
        before = [c for c in ctx if c["step"] == "tx_alone"]
        tx_ids = set().union(*(set(_ids(c["_s"]["frames"])) for c in before)) if before else set()
        if len(regimes) >= 2:
            res["bound_identity"] = list(regimes[-1])
            info.append({"question": "change from searching to bound", "ok": True, "detail": "identities in order %s" % regimes})
        elif tx_ids and regimes and regimes[0] in tx_ids:
            info.append({"question": "change from searching to bound", "ok": False, "detail": "only the searching identity %s" % (regimes,)})
            reasons.append("the aircraft never bound during the recording")
            res.update(verdict="insufficient", repeat=True, instruction="The aircraft did not bind while recording. Start recording, "
                       "then switch the aircraft on and keep recording until it is bound (its light stops flashing).")
        else:
            info.append({"question": "change from searching to bound", "ok": False, "detail": "one identity only %s" % (regimes,)})
            reasons.append("no change of identity: the recording began after the bind" if not tx_ids or regimes[0] not in tx_ids else "")
            res.update(verdict="insufficient", repeat=True, instruction="The recording started too late. Switch the aircraft off, "
                       "start recording first, and only then switch the aircraft on.")
    elif step == "link_rest":
        info.append({"question": "neutral frames", "ok": True, "detail": "%d packets" % s["packets"]})
        info.append({"question": "packet timing", "ok": tm["ok"], "detail": tm})
        hop_ok = len(chans) >= T["min_channels_hop"]
        info.append({"question": "channels and hop order", "ok": hop_ok, "detail": "%d channel(s) %s" % (len(chans), sorted(chans)[:12])})
        own = [f for f in frames if identity(f) == main_id]
        cnt = _counters(own)
        moving = sorted(i for i, v in held_values(own, cnt).items() if len(v) >= 2)
        info.append({"question": "controls left alone", "ok": len(moving) < 2, "detail": {"bytes_with_several_held_values": moving}})
        if len(moving) >= 2:
            reasons.append("several bytes changed: controls were moved during the rest step")
            res.update(verdict="contradictory", repeat=True, instruction="Something was moved during this step. Put the throttle at "
                       "the bottom, do not touch any control, and record this step again.")
        elif not hop_ok and inst.get("fixed_channel"):
            reasons.append("the tool listened on one channel")
            res.update(verdict="instrument-limited", repeat=False,
                       instruction=("Optional: on the radio choose XN297Dump sub-protocol AUTO and record this step once more, so "
                                    "the channels can be seen." if s["format"].startswith("xn297dump") else None))
        elif not hop_ok:
            reasons.append("too few channels for the hop order")
            res.update(verdict="insufficient", repeat=True, instruction="Packets came from too few channels. Record this step "
                       "again for the full time, without touching the controls.")
        elif not tm["ok"] and tm["intervals"] < T["min_intervals"]:
            reasons.append("too few packet intervals")
            res.update(verdict="insufficient", repeat=True, instruction="The packet timing could not be measured. Record this step again for the full time.")
        elif not tm["ok"]:
            # intervals exist but are irregular: a channel-scanning tool hears the link only while it sits on the right
            # channel, so its intervals are not the packet period; recording again the same way would not change that
            reasons.append("intervals irregular for a channel-scanning tool: packet period not measurable with it")
            res.update(verdict="instrument-limited", repeat=False, instruction=None)
    elif step in ("control", "switches"):
        # movement is judged inside the recording: a comparison with the rest recording mixes in state that differs
        # between sessions (seen on the F35: a byte offset between days, with no control moved)
        own = [f for f in frames if identity(f) == main_id]
        cnt = _counters(own)
        moved = sorted(i for i, v in held_values(own, cnt).items() if len(v) >= 2)
        what = control or "the control"
        info.append({"question": "bytes that follow %s" % what, "ok": bool(moved), "detail": {"bytes": moved, "counters": sorted(cnt)}})
        if not moved:
            reasons.append("no byte held a second value: the control did not move, or not far or long enough")
            res.update(verdict="insufficient", repeat=True, instruction=(
                "No movement was seen. Move %s all the way to one end and hold it there for 10 seconds, back to the middle for "
                "10 seconds, then the other end for 10 seconds, while recording." % what) if step == "control" else
                "No change was seen. Press or flip each switch once, 5 seconds apart, while recording.")
        else:
            res["moved_bytes"] = moved
            for c in ctx:
                if c["step"] == "control" and c.get("control") != control and c.get("moved_bytes") == moved and control:
                    reasons.append("the same bytes moved as for %s" % c.get("control"))
                    res.update(verdict="contradictory", repeat=True, instruction="This looks like the same control as %s. Move only "
                               "%s this time and record this step again." % (c.get("control"), what))
                    break
    elif step == "rx_alone":
        tx_like = link_ids and (set(ids) & link_ids) and sum(ids[i] for i in set(ids) & link_ids) >= T["min_packets"]
        info.append({"question": "does the aircraft transmit alone", "ok": not tx_like, "detail": "%d packets, identities %s" % (s["packets"], dict(ids))})
        if tx_like:
            reasons.append("the transmitter's own packets were recorded")
            res.update(verdict="contradictory", repeat=True, instruction="The transmitter seems to be still on. Switch the transmitter OFF, leave the aircraft on, and record this step again.")
    return res


def public(r):
    """the document without the internal summary (what is stored and shown)"""
    return {k: v for k, v in r.items() if k != "_s"}


if __name__ == "__main__":       # capture_check.py FILE STEP [CONTROL]
    t = open(sys.argv[1], encoding="utf-8", errors="replace").read()
    print(json.dumps(public(check(t, sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)), indent=1, default=str))
