"""Per-recording capture validation for guided contributor sessions: Python reference implementation of the behavioural
specification capture_check_spec.json / docs/contributors/CAPTURE_CHECK_SPEC.md (hdng-capture-check/2).

The JavaScript implementation (contrib/web/capture_check.js, used inside the sniffer_web page) implements the same
specification; both must reproduce tests/vectors/capture_check_golden.json exactly (verdict, reason codes, repeat,
instruction, target identity, moved bytes). Stage numbers below are the specification's.

Scope of the specification: XN297Dump output (AUTO "RX on channel" lines and the fixed-channel "Enhanced" lines). For
other capture formats this module falls back to the importers in host/imports/formats.py; that path is a Python-only
extension, outside the specification and not mirrored in JavaScript."""
from __future__ import annotations

import json
import os
import re
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "imports"))
import formats  # noqa: E402

SPEC = json.load(open(os.path.join(HERE, "capture_check_spec.json"), encoding="utf-8"))
FORMAT = SPEC["result_format"]
THRESHOLDS = SPEC["thresholds"]
T = THRESHOLDS
STEPS = tuple(SPEC["steps"])
_ENH = re.compile(r"(?m)^RX:\s*\d+us C=\d+ Enhanced pid=")


# ---------------------------------------------------------------------- helpers with defined tie and median rules
def counts(items):
    """value -> count, in order of first appearance (ties keep that order)"""
    out = {}
    for x in items:
        out[x] = out.get(x, 0) + 1
    return out


def top(c):
    """the key with the largest count; on a tie the first seen"""
    best = None
    for k, v in c.items():
        if best is None or v > c[best]:
            best = k
    return best


# ---------------------------------------------------------------------- stage 1: parse
def detect(text):
    """spec stage 1: XN297Dump formats first; other formats only through the Python extension"""
    if _ENH.search(text[:400000]):
        return formats.XN297EnhancedText(), True
    x = formats.XN297DumpText()
    if x.sniff(text) >= 0.5:
        return x, True
    p, _ = formats.detect(text)
    return p, False


def summarise(text):
    parser, in_spec = detect(text)
    if not parser:
        return {"format": None, "in_spec": True, "text": text, "frames": [], "packets": 0, "quality": {}}
    d = parser.parse(text)
    seg_addr = {s["seg"]: (s.get("reported") or {}).get("address") for s in d.get("segments", [])}
    frames = []
    for r in d["records"]:
        dt = r.get("dt_us") if r.get("dt_us") is not None else r.get("printed_us")
        frames.append({"ch": r.get("ch"), "data": r["data"], "addr": seg_addr.get(r.get("seg")), "dt": dt})
    return {"format": d["format"], "in_spec": in_spec, "text": text, "frames": frames, "packets": len(frames),
            "quality": d.get("quality", {})}


# ---------------------------------------------------------------------- stage 2: identities
def identity(f):
    return ("addr", f["addr"]) if f.get("addr") else ("len", len(f["data"]) // 2)


def substantial(frames):
    """identity -> frame count for identities with at least min_regime_frames, in order of first appearance"""
    c = counts(identity(f) for f in frames)
    return {k: v for k, v in c.items() if v >= T["min_regime_frames"]}


def dominant(frames):
    s = substantial(frames)
    if not s:
        return None
    k = top(s)
    return k if s[k] >= T["dominance"] * sum(s.values()) else None


# ---------------------------------------------------------------------- stage 3: byte measures
def modal(frames):
    if not frames:
        return []
    n = top(counts(len(f["data"]) for f in frames))
    return [f for f in frames if len(f["data"]) == n and n]


def auto_bytes(frames):
    """byte positions that change without any control: counters and channel-fixed bytes"""
    frames = modal(frames)
    if len(frames) < 3:
        return set()
    out = set()
    for i in range(len(frames[0]["data"]) // 2):
        v = [int(f["data"][2 * i:2 * i + 2], 16) for f in frames]
        changes = sum(1 for a, b in zip(v, v[1:]) if a != b)
        if changes > T["counter_change_share"] * (len(frames) - 1):
            out.add(i)
            continue
        runs = [x for k, x in enumerate(v) if k == 0 or x != v[k - 1]]
        steps = counts((b - a) % 256 for a, b in zip(runs, runs[1:]))
        if len(runs) >= T["counter_min_runs"] and len(set(runs)) >= T["counter_min_values"] and steps and \
                steps[top(steps)] >= T["counter_step_share"] * (len(runs) - 1):
            out.add(i)
            continue
        by_ch = {}
        for f, x in zip(frames, v):
            if f.get("ch") is not None:
                d = by_ch.setdefault(f["ch"], {})
                d[x] = d.get(x, 0) + 1
        if len(by_ch) >= T["channel_byte_min_channels"]:
            tops = [top(c) for c in by_ch.values()]
            if len(set(tops)) == len(by_ch) and all(c[top(c)] >= T["channel_byte_share"] * sum(c.values()) for c in by_ch.values()):
                out.add(i)
    return out


def moving_bytes(frames):
    """positions (not automatic) holding at least two values, each in at least `sustain` frames"""
    m = modal(frames)
    if not m:
        return []
    skip = auto_bytes(m)
    out = []
    for i in range(len(m[0]["data"]) // 2):
        if i in skip:
            continue
        c = counts(f["data"][2 * i:2 * i + 2] for f in m)
        if sum(1 for v in c.values() if v >= T["sustain"]) >= 2:
            out.append(i)
    return out


def timing(frames):
    dts = [f["dt"] for f in frames if isinstance(f.get("dt"), (int, float)) and f["dt"] > 0]
    if len(dts) < T["min_intervals"]:
        return {"ok": False, "intervals": len(dts)}
    med = statistics.median(dts)
    near = sum(1 for x in dts if abs(x - med) <= T["near_median_tolerance"] * med) / len(dts)
    return {"ok": near >= T["near_median_share"], "intervals": len(dts), "median_us": med}


# ---------------------------------------------------------------------- the check
def _instr(code, fmt, control=None, other=None):
    r = SPEC["reasons"][code]
    xn = fmt and fmt.startswith("xn297dump") and "instruction_xn297dump" in r
    t = r["instruction_xn297dump"] if xn else r.get("instruction")
    if t:
        lab = SPEC.get("control_labels", {})
        t = t.replace("{control}", lab.get(control, control) if control else SPEC["control_default_name"]) \
             .replace("{other}", lab.get(other, other) if other else "")
    return t


def check(text, step, control=None, context=None):
    """text: the recording. step: one of STEPS. control: the control moved (control step). context: earlier results of
    this session (only valid and instrument-limited ones are used). Returns the result document."""
    if step not in STEPS:
        raise ValueError("unknown step %r" % step)
    s = summarise(text)
    ctx = [c for c in (context or []) if c.get("verdict") in ("valid", "instrument-limited")]
    detail = {}
    res = {"format": FORMAT, "spec_version": SPEC["version"], "step": step, "control": control, "verdict": "valid",
           "reasons": [], "repeat": False, "instruction": None, "in_spec": s["in_spec"], "target": None,
           "summary": {"format": s["format"], "packets": s["packets"]}, "detail": detail, "_s": s}

    def fail(code, other=None):
        r = SPEC["reasons"][code]
        res.update(verdict=r["verdict"], repeat=r["repeat"], instruction=_instr(code, s["format"], control, other))
        res["reasons"].append(code)
        return res

    # stage 4: integrity
    if not s["format"]:
        return fail("not_capture")
    q = s["quality"]
    mal = q.get("malformed", 0) / max(1, q.get("record_lines", 0))
    if mal > T["max_malformed_share"]:
        return fail("garbled")
    if s["packets"] < T["min_packets"] and step != "rx_alone":
        return fail("too_few_packets")
    frames = s["frames"]

    # stage 5: the same recording again
    for c in ctx:
        cf = c["_s"]["frames"]
        if c["_s"]["text"] == text or (frames and len(cf) == len(frames) and
                                       sum(1 for a, b in zip(cf, frames) if a["data"] == b["data"]) >= T["same_frames_share"] * len(frames)):
            return fail("same_recording")

    # stage 6: the session's identities
    link_ids, tx_ids = [], []
    for c in ctx:
        t = c.get("target")
        if not t:
            continue
        lst = tx_ids if c["step"] == "tx_alone" else link_ids if c["step"] in ("bind", "link_rest", "control", "switches") else None
        if lst is not None and t not in lst:
            lst.append(t)
    sub = substantial(frames)
    kinds = {k[0] for k in sub}
    link_known = [i for i in link_ids if i[0] in kinds]

    # stage 7: per step
    if step == "rx_alone":
        n = sum(v for k, v in counts(identity(f) for f in frames).items() if k in link_ids)
        return fail("rx_alone_tx_on") if n >= T["min_packets"] else res

    if step == "tx_alone":
        tgt = dominant(frames)
        if any(k in link_ids for k in sub) and (tgt is None or tgt in link_ids):
            return fail("tx_alone_link_present")
        if tgt is None:
            return fail("attribution_uncertain")
        res["target"] = tgt
        return res

    if step == "bind":
        ids = list(sub)
        if len(ids) < 2:
            if ids and ids[0] in tx_ids:
                return fail("bind_not_bound")
            if ids and any(k[0] == ids[0][0] for k in tx_ids):
                return fail("bind_started_late")
            return fail("bind_no_change")
        idx = {k: [n for n, f in enumerate(frames) if identity(f) == k] for k in ids}
        order = sorted(ids, key=lambda k: (statistics.median(idx[k]), ids.index(k)))
        a, b = order[0], order[-1]
        overlap = sum(1 for n in idx[a] if n > idx[b][0]) / len(idx[a])
        detail["bind_overlap"] = round(overlap, 4)
        if overlap > T["bind_overlap_max"]:
            return fail("attribution_uncertain")
        if b in tx_ids and a not in tx_ids:
            return fail("bind_reversed")
        res["target"] = b
        return res

    # link steps: link_rest, control, switches
    if link_known:
        present = [k for k in sub if k in link_known]
        if not present:
            return fail("other_emitter")
        tgt = present[0]
        for k in present:
            if sub[k] > sub[tgt]:
                tgt = k
    else:
        tgt = dominant(frames)
        if tgt is None:
            return fail("attribution_uncertain")
    res["target"] = tgt
    own = [f for f in frames if identity(f) == tgt]
    if len(own) < T["min_packets"]:
        return fail("too_few_packets")
    moving = moving_bytes(own)

    if step == "link_rest":
        chans = sorted({f["ch"] for f in own if f["ch"] is not None})     # the target's own frames only (033809)
        tm = timing(own)
        detail.update(channels=chans, timing=tm, moving_bytes=moving)
        if len(moving) > T["rest_moving_bytes_max"]:
            return fail("rest_moved")
        if len(chans) < T["min_channels_hop"]:
            return fail("rest_single_channel_tool" if s["format"] == "xn297dump-enhanced-text" else "rest_few_channels")
        if not tm["ok"] and tm["intervals"] < T["min_intervals"]:
            return fail("rest_few_intervals")
        if not tm["ok"]:
            return fail("rest_irregular_scanning")
        return res

    if not moving:
        return fail("control_not_moved" if step == "control" else "switches_not_changed")
    res["moved_bytes"] = moving
    if step == "control" and control:
        for c in ctx:
            if c["step"] == "control" and c.get("control") and c["control"] != control and c.get("moved_bytes") == moving:
                return fail("control_same_as_other", other=c["control"])
    return res


def _id(t):
    return ("%s:%s" % t) if t else None


def golden(r):
    """the fields both implementations must reproduce exactly"""
    return {"verdict": r["verdict"], "reasons": list(r["reasons"]), "repeat": r["repeat"], "instruction": r["instruction"],
            "target": _id(r.get("target")), "moved_bytes": r.get("moved_bytes")}


def public(r):
    out = {k: v for k, v in r.items() if k != "_s"}
    out["target"] = _id(out.get("target"))
    return out


if __name__ == "__main__":       # capture_check.py FILE STEP [CONTROL]
    t = open(sys.argv[1], encoding="utf-8", errors="replace", newline="").read()
    print(json.dumps(public(check(t, sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)), indent=1, default=str))


# ---------------------------------------------------------------------- live acquisitions (Python-only extension)
ACQ_FORMAT = "hdng-acquisition-quality/1"


def acquisition(lines, request):
    """quality of ONE host-controlled acquisition (an IRX4 / MPM-v2 capture), outside spec 2.1.0 and not mirrored in
    JavaScript. It reuses the specification's stage-4 integrity rules and stage-2 identity attribution, without a
    guided step: the session's experiment question is judged by the autonomous loop, not here.
    -> {"format", "verdict": useful-candidate | insufficient | undetermined | not-applicable, "reasons", "packets",
        "identities"}"""
    kind = (request or {}).get("kind")
    if kind != "rxraw":
        return {"format": ACQ_FORMAT, "verdict": "not-applicable", "reasons": [], "packets": None, "identities": {}}
    text = "\n".join(lines or []) + ("\n" if lines else "")
    p, _ = formats.detect(text) if lines else (None, None)
    if not p:
        return {"format": ACQ_FORMAT, "verdict": "insufficient", "reasons": ["too_few_packets"], "packets": 0, "identities": {}}
    d = p.parse(text)
    q = d.get("quality", {})
    frames = [{"ch": r.get("ch"), "data": r["data"], "addr": None, "dt": r.get("dt_us")} for r in d["records"]]
    out = {"format": ACQ_FORMAT, "packets": len(frames),
           "identities": {"%s:%s" % k: v for k, v in substantial(frames).items()}}
    if q.get("malformed", 0) / max(1, q.get("record_lines", 0)) > T["max_malformed_share"]:
        return dict(out, verdict="insufficient", reasons=["garbled"])
    if len(frames) < T["min_packets"]:
        return dict(out, verdict="insufficient", reasons=["too_few_packets"])
    if dominant(frames) is None:
        return dict(out, verdict="undetermined", reasons=["attribution_uncertain"])
    return dict(out, verdict="useful-candidate", reasons=[])
