"""Label-agnostic import of a capture dump into a collection.

Order (each step only reads what the earlier ones froze):
  1. the original file is copied unchanged into the session (read-only, SHA-256 recorded)
  2. labels (file name, anything the user typed) are stored apart as UNVERIFIED; nothing below reads them until step 5
  3. the content is parsed by format (host/imports/formats.py); settings printed by the capture tool are kept as
     tool-reported measurement metadata
  4. blind analysis of the bytes -> result.json, frozen and hashed (derive.finish)
  5. hypotheses from the frozen result and the cited protocol database; then the labels are compared with it
     -> hypotheses.json, label_comparison.json. A label never changes the blind result.
Provenance of everything from an imported file: RECORDED (by whoever made the file, with their tool)."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "hdcoll"), os.path.join(HERE, "..", "hypotheses")]
import derive as AN  # noqa: E402
import hyp as HY  # noqa: E402
import formats as FM  # noqa: E402

ENGINE = "hdng-import-blind/1"
MIN_FRAMES = 8


def _roles(frames):
    """byte roles of a list of equal-length byte strings"""
    n = len(frames[0])
    const, few, counter, var = [], [], [], []
    for i in range(n):
        col = [f[i] for f in frames]
        vals = set(col)
        if len(vals) == 1:
            const.append(i)
            continue
        steps = [(b - a) & 0xFF for a, b in zip(col, col[1:]) if a != b]
        top = max(set(steps), key=steps.count) if steps else None
        if len(vals) >= 8 and steps and steps.count(top) >= 0.6 * len(steps) and top not in (0,):
            counter.append({"byte": i, "step": top})
        elif len(vals) <= 4:
            few.append({"byte": i, "values": ["%02x" % v for v in sorted(vals)]})
        else:
            var.append(i)
    return {"constant": const, "few_valued": few, "counter_like": counter, "variable": var}


def _crc8(data, poly, init):
    c = init
    for b in data:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ poly) & 0xFF if c & 0x80 else (c << 1) & 0xFF
    return c


CHECKS = [("sum8", lambda d: sum(d) & 0xFF), ("sum8 complement", lambda d: (-sum(d)) & 0xFF), ("xor8", lambda d: __import__("functools").reduce(lambda a, b: a ^ b, d, 0))] + \
         [("crc8 poly 0x%02X init 0x%02X" % (p, i), (lambda p_, i_: lambda d: _crc8(d, p_, i_))(p, i)) for p in (0x07, 0x31, 0xD5, 0x9B) for i in (0x00, 0xFF)]


def _check(frames):
    """a check in the last byte over bytes [s:-1], s in 0..2. Accepted only when it holds on every distinct frame and
    there are at least MIN_FRAMES of them with a varying last byte; near misses are kept as candidates, not accepted."""
    distinct = list(dict.fromkeys(frames))
    if len(distinct) < MIN_FRAMES or len({f[-1] for f in distinct}) < 3:
        return {"status": "not testable", "reason": "fewer than %d distinct frames, or the last byte hardly varies" % MIN_FRAMES, "tried": 0}
    res = []
    for s in (0, 1, 2):
        for name, fn in CHECKS:
            k = sum(1 for f in distinct if fn(f[s:-1]) == f[-1])
            res.append((k, name, s))
    res.sort(reverse=True)
    full = [r for r in res if r[0] == len(distinct)]
    near = [{"check": n, "from_byte": s, "holds_on": k, "of": len(distinct)} for k, n, s in res if 0.8 * len(distinct) <= k < len(distinct)][:3]
    if full:
        return {"status": "accepted", "checks": [{"check": n, "from_byte": s} for _, n, s in full], "distinct_frames": len(distinct), "tried": len(res),
                "chance": "below %.0e per hypothesis (2^-8 per frame, %d frames, %d hypotheses tried)" % (2.0 ** (-8 * min(len(distinct), 30)) * len(res), len(distinct), len(res)),
                "note": "several entries = the same check written differently" if len(full) > 1 else None}
    return {"status": "none accepted", "near_misses": near, "distinct_frames": len(distinct), "tried": len(res)}


def blind(norm, cap_of_seg):
    """evidence-only analysis of normalised records. Returns an engine-style result (findings with evidence)."""
    F, recs, q = [], norm["records"], norm["quality"]

    def find(fid, label, statement, value, ev):
        F.append({"id": fid, "label": label, "statement": statement, "value": value, "evidence": ev, "phase": "imported"})
    allcaps = sorted(set(cap_of_seg.values()))
    find("import_parse", "MEASURED" if recs else "UNRESOLVED",
         "format %s: %d packet lines parsed, %d malformed, %d other lines; timing: %s; level: %s" % (norm["format"], q["parsed"], q["malformed"], q["other"], q["timing"], q["level"])
         if recs else "no packet could be parsed from this file (%d lines): nothing to analyse; the limit is the file, not the transmitter" % q["lines"],
         {"quality": q, "possible": norm["possible"], "not_possible": norm["not_possible"], "level": norm["level"]}, allcaps)
    if not recs:
        return {"format": ENGINE, "findings": F, "decisions": [], "acquisitions": []}
    rep = [dict(s["reported"], seg=s["seg"]) for s in norm["segments"] if s["reported"]]
    if rep:
        find("tool_reported_settings", "INFERRED", "settings printed by the capture tool (not verified from the bytes): %s" % (
            "; ".join(", ".join("%s=%s" % kv for kv in sorted(r.items()) if kv[0] != "seg") for r in rep[:4]) + (" ..." if len(rep) > 4 else "")),
            {"segments": rep, "format": norm["format"]}, allcaps)
    elif norm["format"] == "xn297dump-text":
        find("tool_reported_settings", "INFERRED", "the file is XN297Dump output without a settings line: bit rate, address and scrambling were not printed",
             {"segments": [], "format": norm["format"]}, allcaps)
    # families: tool-reported address (when printed) and frame length; never merged across lengths
    seg_addr = {s["seg"]: s["reported"].get("address") for s in norm["segments"]}
    fam = {}
    for r in recs:
        fam.setdefault((seg_addr.get(r["seg"]), len(r["data"]) // 2), []).append(r)
    order = sorted(fam.items(), key=lambda kv: -len(kv[1]))
    for k, ((addr, n), rs) in enumerate(order[:8], 1):
        frames = [bytes.fromhex(r["data"]) for r in rs]
        ev = sorted({cap_of_seg[r["seg"]] for r in rs})
        chs = sorted({r["ch"] for r in rs if r["ch"] is not None})
        base = {"bytes": n, "frames": len(frames), "distinct": len(set(frames)), "channels": chs, "tool_reported_address": addr, "level": norm["level"],
                "lines": [r["line"] for r in rs[:5]]}
        if len(frames) < MIN_FRAMES:
            find("family_%d" % k, "UNRESOLVED", "%d frame(s) of %d bytes%s: too few to analyse (fewer than %d)" % (len(frames), n, " after address %s" % addr if addr else "", MIN_FRAMES), base, ev)
            continue
        find("family_%d" % k, "MEASURED", "%d frames of %d bytes (%d distinct) on channel(s) %s%s" % (
            len(frames), n, len(set(frames)), chs[:20], "; address %s as printed by the tool" % addr if addr else ""), base, ev)
        ro = _roles(frames)
        find("family_%d_roles" % k, "MEASURED", "byte roles: constant %s; counter-like %s; few values %s; variable %s" % (
            ro["constant"], [c["byte"] for c in ro["counter_like"]], [f["byte"] for f in ro["few_valued"]], ro["variable"]), dict(ro, byte_range=[0, n - 1]), ev)
        ck = _check(frames)
        if ck["status"] == "accepted":
            find("family_%d_check" % k, "DERIVED", "last byte = %s over bytes %d..%d on all %d distinct frames" % (
                ck["checks"][0]["check"], ck["checks"][0]["from_byte"], n - 2, ck["distinct_frames"]), dict(ck, byte_range=[ck["checks"][0]["from_byte"], n - 1]), ev)
        elif ck["status"] == "none accepted":
            find("family_%d_check" % k, "UNRESOLVED", "no in-payload check accepted in the last byte (%d hypotheses)%s" % (
                ck["tried"], "; near misses kept as competing candidates: %s" % ck["near_misses"] if ck.get("near_misses") else ""), ck, ev)
    if len(order) > 8:
        find("families_not_analysed", "UNRESOLVED", "%d further length/address groups were not analysed" % (len(order) - 8), {"groups": len(order) - 8}, allcaps)
    chs = sorted({r["ch"] for r in recs if r["ch"] is not None})
    per = {}
    for r in recs:
        if r["ch"] is not None:
            per[r["ch"]] = per.get(r["ch"], 0) + 1
    if chs:
        find("channels", "MEASURED", "packets received on %d channel(s): %s. A lower bound: the tool may have scanned or dwelt on some channels only" % (len(chs), chs[:40]),
             {"channels": chs, "packets_per_channel": {str(c): n for c, n in sorted(per.items())}, "tool_channel_order": norm.get("channel_order") or None}, allcaps)
    dts = [r["dt_us"] for r in recs if r.get("dt_us")]
    if not dts:
        ts = [(r["seg"], r["ch"], r["t_us"]) for r in recs if r.get("t_us") is not None]
        dts = [(b[2] - a[2]) & 0xFFFFFFFF for a, b in zip(ts, ts[1:]) if a[0] == b[0] and a[1] == b[1]]
    dts = [d for d in dts if d > 0]            # identical timestamps are not an interval (DEF-21)
    if len(dts) >= MIN_FRAMES:
        cls = {}
        for d in dts:
            cls[round(d / 50) * 50] = cls.get(round(d / 50) * 50, 0) + 1
        top = sorted(cls.items(), key=lambda kv: -kv[1])[:6]
        find("intervals", "MEASURED", "intervals between received packets (us: count): %s. These are intervals between packets the tool received, "
             "not the transmitter's packet period: missed packets and channel changes lengthen them" % ", ".join("%d: %d" % t for t in top),
             {"classes_us": top, "n": len(dts)}, allcaps)
        # a candidate packet period: the SHORTEST interval class that recurs often (consecutive packets the tool
        # received back to back). Missed packets only lengthen intervals, so the shortest frequent one is the best
        # bound; it is still a tool-observed interval, not a measured transmitter period
        rec = [(d, n) for d, n in sorted(cls.items()) if 300 <= d <= 30000 and n >= MIN_FRAMES and n >= 0.15 * len(dts)]
        if rec:
            d, n = rec[0]
            mult = [d2 for d2, n2 in cls.items() if d2 > d and n2 >= 2 and any(abs(d2 - k * d) <= 0.03 * k * d for k in range(2, 9))]
            find("packet_period_candidate", "DERIVED", "shortest recurring interval between received packets: %d us (%d of %d intervals%s). "
                 "Read as the transmitter's packet period only as a candidate: the tool's own reception and channel changes "
                 "shape these intervals" % (d, n, len(dts), "; multiples of it also occur: %s" % sorted(mult)[:4] if mult else ""),
                 {"period_us": d, "count": n, "of": len(dts), "multiples_seen": sorted(mult)[:8]}, allcaps)
    return {"format": ENGINE, "findings": F, "decisions": [], "acquisitions": []}


def label_tokens(name, user):
    toks = [t for t in re.split(r"[^A-Za-z0-9]+", os.path.splitext(name)[0]) if len(t) >= 3 and not t.isdigit()]
    return {"file_name": name, "from_file_name": toks, "from_user": [t.strip() for t in (user or "").split(",") if t.strip()]}


def compare_labels(session, labels, ranking):
    """after the freeze: what the labels claim against the blind result and the cited database"""
    names = {p["protocol_name"].casefold(): p["protocol_name"] for p in HY.protocols()}
    out = []
    for src in ("from_user", "from_file_name"):
        for t in labels[src]:
            pn = names.get(t.casefold())
            if not pn:
                out.append({"label": t, "source": src, "verdict": "not a protocol name in the database: cannot be checked" if src == "from_user" else "not a protocol name in the database"})
                continue
            c = next((x for x in ranking["consistent"] + ranking["contradicted"] if x["protocol"] == pn), None)
            if c and c["contradictions"]:
                out.append({"label": t, "source": src, "protocol": pn, "verdict": "CONFLICT with the blind result",
                            "contradictions": c["contradictions"], "supports": c["supports"]})
            elif c and c["supports"]:
                out.append({"label": t, "source": src, "protocol": pn, "verdict": "consistent with the blind result on %d feature(s); not a confirmation" % len(c["supports"]),
                            "supports": c["supports"], "not_comparable": c["not_comparable"],
                            "also_consistent": [x for x in ranking["leading"] if x != pn][:10]})
            else:
                out.append({"label": t, "source": src, "protocol": pn, "verdict": "unresolved: nothing in the blind result is comparable with this protocol's source"})
    return {"format": "hdng-label-comparison/1", "labels": labels, "status_of_labels": "UNVERIFIED metadata; read only after the blind result was frozen",
            "result_sha256": open(os.path.join(session.latest_analysis(), "result.sha256"), encoding="utf-8").read().split()[0], "comparison": out,
            "summary": {"conflict": sum("CONFLICT" in o["verdict"] for o in out), "consistent": sum(o["verdict"].startswith("consistent") for o in out),
                        "unchecked": sum("database" in o["verdict"] or "unresolved" in o["verdict"] for o in out)}}


def _text_of(path, data):
    """the text to parse: the file itself, or the single text member of a contributor zip (the sniffer page saves
    one .txt inside a .zip). -> (text, member name or None)"""
    if path.lower().endswith(".zip"):
        import io  # noqa: PLC0415
        import zipfile  # noqa: PLC0415
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            members = [n for n in z.namelist() if n.lower().endswith(".txt") and not n.endswith("/")]
            if len(members) != 1:
                raise ValueError("the zip holds %d text files; import one recording file at a time" % len(members))
            if z.getinfo(members[0]).file_size > 256 << 20:
                raise ValueError("the recording inside the zip is larger than 256 MB")
            raw = z.read(members[0])
        member = members[0]
    else:
        raw, member = data, None
    try:
        return raw.decode("utf-8"), member
    except UnicodeDecodeError:
        return raw.decode("latin-1"), member


def _declared(p):
    if p is None or p == "":
        return None
    p = str(p).upper()
    if p not in ("RECORDED", "SIMULATED"):
        raise ValueError("provenance must be RECORDED or SIMULATED, not %r" % p)
    return p


def import_dump(coll, path, user_labels="", source_note="", step=None, control=None, provenance=None):
    """provenance: the importer's declaration of where the file came from, RECORDED (a real transmitter received by the
    tool) or SIMULATED (an emulator or generator wrote it). A dump file carries no marker of its own, so without a declaration
    the label stays RECORDED and the record says it was not declared (Grok cfa5d7d: emulated imports tagged RECORDED).
    step / control: the contributor's statement of which guided step (contrib_steps.json) the file records; kept in the
    session settings for the readiness check, never read by the blind analysis"""
    data = open(path, "rb").read()
    sha = hashlib.sha256(data).hexdigest()
    name = os.path.basename(path)
    text, member = _text_of(path, data)
    parser, scores = FM.detect(text)
    s = coll.new_session("import", {"kind": "import", "file": name, "sha256": sha, "format": parser.name if parser else None,
                                    "format_scores": scores, "source_note": source_note,
                                    "declared_provenance": _declared(provenance)},
                         dict({"mode": "import"}, **({"contributor_step": step} if step else {}), **({"control": control} if control else {})))
    od = os.path.join(s.dir, "imports")
    os.makedirs(od)
    dst = os.path.join(od, re.sub(r"[^A-Za-z0-9._+-]", "_", name))
    shutil.copyfile(path, dst)
    os.chmod(dst, stat.S_IREAD | stat.S_IRGRP | stat.S_IROTH)
    labels = label_tokens(name, user_labels)
    with open(os.path.join(od, "labels.json"), "w", encoding="utf-8") as f:
        json.dump({"status": "UNVERIFIED: not read by the blind analysis", "labels": labels,
                   "original": {"file": os.path.basename(dst), "sha256": sha, "bytes": len(data), "member": member,
                                "member_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest() if member else None},
                   "source_note": source_note}, f, indent=1)
    norm = parser.parse(text) if parser else {"format": "unrecognised", "level": None, "records": [], "segments": [], "markers": [],
                                              "quality": {"lines": len(text.splitlines()), "parsed": 0, "malformed": 0, "other": len(text.splitlines()),
                                                          "timing": "n/a", "level": "n/a", "notes": ["no parser recognises this file: %s" % scores]},
                                              "possible": [], "not_possible": ["everything: the format is not recognised"]}
    # the recording's own annotations (operator prompts, steps, the tool's header, bench answers): kept beside the
    # captures for the record; the blind analysis does not read them (they are statements, not measurements)
    with open(os.path.join(od, "annotations.json"), "w", encoding="utf-8") as f:
        json.dump({"format": "hdng-import-annotations/1", "parser": norm["format"], "status": "not read by the blind analysis",
                   "source_header": norm.get("source_header") or {}, "segments": norm["segments"],
                   "markers": norm.get("markers") or [], "counts": norm.get("counts")}, f, indent=1)
    cap_of_seg = {}
    segs = norm["segments"] or [{"seg": 0, "line": 1, "reported": {}}]
    for sg in segs:
        rs = [r for r in norm["records"] if r["seg"] == sg["seg"]]
        lines = ["@pkt %s %s %s line=%d%s" % (r["t_us"] if r["t_us"] is not None else ("+%d" % r["dt_us"] if r.get("dt_us") is not None else "-"),
                                            r["ch"] if r["ch"] is not None else "-", r["data"], r["line"],
                                            " rssi=%d" % r["level_dbm"] if r.get("level_dbm") is not None else "") for r in rs]
        e = s.add_capture({"request": {"kind": "import", "segment": sg["seg"], "first_line": sg["line"], "tool_reported": sg["reported"]},
                           "outcome": "completed", "path": "import:" + norm["format"], "phase": "imported", "instrument": "file:" + sha[:12]}, lines)
        cap_of_seg[sg["seg"]] = e["id"]
    res = blind(norm, cap_of_seg)
    res["acquisitions"] = [{"id": e["id"], "outcome": e["outcome"], "request": {"kind": "import"}} for e in s.index()]
    res["session"] = {"collection": coll.id, "session": s.id, "mode": "import", "receive_only": True, "original_sha256": sha, "format": norm["format"]}
    n, d = AN.finish(s, res, note="imported file: %s" % "; ".join(norm["quality"].get("notes") or []) or None)
    frozen = json.load(open(os.path.join(d, "result.json"), encoding="utf-8"))
    ranking = HY.rank(HY.observation(frozen))
    ranking["result_sha256"] = open(os.path.join(d, "result.sha256"), encoding="utf-8").read().split()[0]
    ranking["next_experiment"] = HY.next_experiment(ranking)
    AN._dump(os.path.join(d, "hypotheses.json"), ranking)
    with open(os.path.join(s.dir, "hypotheses_history.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps({"analysis": n, "leading": ranking["leading"], "consistent": len(ranking["consistent"]), "contradicted": len(ranking["contradicted"]),
                            "result_sha256": ranking["result_sha256"]}) + "\n")
    AN._dump(os.path.join(d, "label_comparison.json"), compare_labels(s, labels, ranking))
    if hashlib.sha256(open(os.path.join(d, "result.json"), "rb").read()).hexdigest() != ranking["result_sha256"]:
        raise RuntimeError("blind result changed after it was frozen")
    s.set_status("finished", analysis=n, captures=len(s.index()))
    return s
