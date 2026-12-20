#!/usr/bin/env python3
"""Offline re-analysis of a stored XN297 guided session (receive-only recordings; nothing is acquired). The original
analysis is never changed: the result goes to OUT_DIR.

  python3 tools/reanalyse_xn297_session.py SESSION_DIR OUT_DIR [--address HEX] [--compare OTHER_SESSION_DIR ...]

For every stored capture: the XN297 frames (host/xn297probe, the project's frame check), grouped by identity and
payload-length class; the operational class by the engine's rule (most distinct payloads, engine.operational_class).
The transcript gives the host time of every line and of every operator prompt, so the action captures are split into
before NOW / transition (the first TRANSITION_S after NOW) / held / and the pre-action background.

Sections: integrity; identities and frame classes; bind frames; per-channel inventory (link phases); control positions
(held vs transition distributions per byte); field assignment with confidence labels; acquisition settings; frame
timing; comparison with other sessions (inventory and settings)."""
import argparse
import hashlib
import json
import os
import statistics
import sys
from collections import Counter, defaultdict

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(H, "host", d) for d in ("xn297probe", "passive", "blindrf")]
import xn297_py  # noqa: E402
import engine as E  # noqa: E402

TRANSITION_S = 1.5      # after the NOW prompt: movement into position (kept, labelled, not used for held positions)


def load_captures(sd):
    idx = [json.loads(l) for l in open(os.path.join(sd, "captures", "index.jsonl"))]
    out = []
    for r in idx:
        meta = json.load(open(os.path.join(sd, "captures", r["id"] + ".json")))
        raw = open(os.path.join(sd, "captures", r["id"] + ".lines"), "rb").read()
        out.append({"id": r["id"], "meta": meta, "ok": hashlib.sha256(raw).hexdigest() == r["lines_sha256"],
                    "lines": raw.decode().splitlines()})
    return out


def transcript_times(sd, caps):
    """host time of every @raw line and every operator marker, assigned to captures in request order"""
    p = os.path.join(sd, "transcript.log")
    if not os.path.isfile(p):
        return None, []
    reqs, markers, cur = [], [], None
    for l in open(p, encoding="utf-8", errors="replace"):
        parts = l.rstrip("\n").split(" ", 3)
        if len(parts) < 4:
            continue
        t, d, txt = float(parts[1]), parts[2], parts[3]
        if d == "M" and " request " in txt:
            cur = {"t": t, "raw_times": []}
            reqs.append(cur)
        elif d == "M":
            markers.append((t, txt))
        elif d == "<" and txt.startswith("@raw") and cur is not None:
            cur["raw_times"].append(t)
    return reqs, markers


def frames(lines):
    out = []
    for l in lines:
        w = l.split()
        if not w or w[0] != "@raw" or len(w) < 4:
            continue
        try:
            d = bytes.fromhex(w[3])
        except ValueError:
            continue
        r = next(iter(xn297_py.probe(d, max_out=4)), None)
        out.append({"t_dev": int(w[1]), "ch": int(w[2]), "rpd": "rpd=1" in l, "addr": r and r["addr"],
                    "payload": bytes.fromhex(r["payload"]) if r else None})
    return out


def analyse(sd, address=None):
    caps = load_captures(sd)
    reqs, markers = transcript_times(sd, caps)
    rx = [c for c in caps if (c["meta"].get("request") or {}).get("kind") == "rxraw"]
    timed = reqs is not None and len(reqs) == len(caps)
    if timed:
        # a capture continued from the previous one (no stop between them): the lines that arrived around the boundary
        # are split by the stored line counts (the pre-action capture keeps the first ones)
        for i in range(1, len(caps)):
            if (caps[i]["meta"].get("request") or {}).get("continue_previous"):
                pool = reqs[i - 1]["raw_times"] + reqs[i]["raw_times"]
                n = sum(1 for l in caps[i - 1]["lines"] if l.startswith("@raw"))
                reqs[i - 1]["raw_times"], reqs[i]["raw_times"] = pool[:n], pool[n:]
    for i, c in enumerate(caps):
        c["frames"] = frames(c["lines"]) if c in rx else []
        if timed:
            rt = reqs[i]["raw_times"]
            c["t_req"] = reqs[i]["t"]
            if len(rt) == len(c["frames"]):
                for f, t in zip(c["frames"], rt):
                    f["t_host"] = t
    ids = Counter((f["addr"], len(f["payload"])) for c in rx for f in c["frames"] if f["addr"])
    if address is None:
        per_addr = Counter()
        for (a, _l), n in ids.items():
            per_addr[a] += n
        address = per_addr.most_common(1)[0][0] if per_addr else None
    link_pts = [f["payload"] for c in rx for f in c["frames"] if f["addr"] == address]
    op_len = E.operational_class(link_pts)
    res = {"session": os.path.basename(os.path.normpath(sd)), "captures": len(caps), "rxraw_captures": len(rx),
           "hashes_ok": all(c["ok"] for c in caps), "transcript_timing": timed, "address": address, "op_len": op_len,
           "rule": "operational class = payload length with the most distinct payloads (engine.operational_class)"}
    res["identities"] = {"%s/%d" % k: n for k, n in sorted(ids.items(), key=lambda kv: -kv[1])[:20]}
    res["frame_classes"] = {str(k): v for k, v in E.frame_classes(link_pts).items()}
    # bind / start-up frames: other identities and the link identity's non-operational classes in start-up captures
    startup = [c for c in rx if c["meta"].get("phase") in ("startup", "tx_on", "rx_only")]
    bind = Counter()
    for c in startup:
        for f in c["frames"]:
            if f["addr"]:
                bind[(c["id"], f["addr"], f["payload"].hex())] += 1
    res["startup_frames"] = [{"capture": a, "address": ad, "payload": p, "n": n} for (a, ad, p), n in sorted(bind.items())
                             if not (p and Counter(x[2] for x in bind) [p] > 20)][:40]
    # per-channel inventory over the link phases (after the first frame of the link identity)
    first = next((i for i, c in enumerate(rx) if any(f["addr"] == address for f in c["frames"])), len(rx))
    inv = defaultdict(lambda: {"captures": 0, "seconds": 0.0, "raw": 0, "op": 0, "short": 0, "other_classes": Counter(),
                               "other_ids": 0, "op_dev_t": []})
    for c in rx[first:]:
        q = c["meta"]["request"]
        ch = q["ch"]
        if q.get("rate") != 1_000_000:
            continue
        v = inv[ch]
        v["captures"] += 1
        v["seconds"] += float(q.get("seconds") or 0) if q.get("segment") != "pre-action" else \
            (c["frames"][-1]["t_host"] - c["t_req"] if c["frames"] and "t_host" in c["frames"][-1] else 0.0)
        for f in c["frames"]:
            v["raw"] += 1
            if f["addr"] != address:
                v["other_ids"] += bool(f["addr"])
            elif op_len is not None and len(f["payload"]) == op_len:
                v["op"] += 1
                v["op_dev_t"].append((c["id"], f["t_dev"]))
            elif op_len is not None and len(f["payload"]) < op_len:
                v["short"] += 1
            else:
                v["other_classes"][len(f["payload"])] += 1
    chans = {}
    for ch, v in sorted(inv.items()):
        gaps = []
        for (a1, t1), (a2, t2) in zip(v["op_dev_t"], v["op_dev_t"][1:]):
            if a1 == a2 and 0 < t2 - t1 < 2_000_000:
                gaps.append(round((t2 - t1) / 1000))
        chans[str(ch)] = {"captures": v["captures"], "seconds": round(v["seconds"], 1), "raw": v["raw"], "op_frames": v["op"],
                          "short_frames": v["short"], "other_classes": dict(v["other_classes"]), "other_identities": v["other_ids"],
                          "op_per_s": round(v["op"] / v["seconds"], 2) if v["seconds"] else None,
                          "short_per_s": round(v["short"] / v["seconds"], 2) if v["seconds"] else None,
                          "op_gap_ms_classes": Counter(gaps).most_common(6),
                          "neighbours_tested": [n for n in (ch - 2, ch - 1, ch + 1, ch + 2) if n in inv]}
    res["channels"] = chans
    res["untested_link_channels"] = [c for c in range(85) if c not in inv]
    # control positions: action captures (Q9 fields / evidence) split by host time around the NOW prompt
    now_marks = [(t, txt) for t, txt in markers if "NOW:" in txt]
    pos = []
    for c in rx:
        ph = c["meta"].get("phase") or ""
        q = c["meta"]["request"]
        if not (ph.startswith(("link_", "ready_", "retry_")) and q.get("segment") in ("action", None) and q.get("seconds", 0) >= 6):
            continue
        name = "_".join(ph.split("_")[1:3]) if ph.startswith("link_") else None
        t_now = next((t for t, txt in now_marks if t >= c.get("t_req", 0)), None)
        nm = next((txt for t, txt in now_marks if t == t_now), "")
        ctl = nm.split("[")[1].split("]")[0] if "[" in nm else ph
        if not ctl.startswith("link_") or "_" not in ctl[5:]:
            continue
        rec = {"capture": c["id"], "position": ctl[5:], "ch": q["ch"], "op": 0, "held": [], "transition": [], "before_now": []}
        for f in c["frames"]:
            if f["addr"] != address or op_len is None or len(f["payload"]) != op_len:
                continue
            rec["op"] += 1
            dt = (f.get("t_host") - t_now) if (t_now is not None and "t_host" in f) else None
            slot = "held" if dt is not None and dt >= TRANSITION_S else "transition" if dt is not None and dt >= 0 else "before_now"
            rec[slot].append(f["payload"].hex())
        pos.append(rec)
    res["positions"] = []
    by_pos = defaultdict(list)
    for r in pos:
        by_pos[r["position"]].append(r)
        res["positions"].append({k: (v if not isinstance(v, list) else len(v)) for k, v in r.items()})
    # per-byte distributions of the held frames per position, and assignment against the rest reference
    rest = [bytes.fromhex(p) for c in rx for f in c["frames"] if f["addr"] == address and op_len and len(f["payload"]) == op_len
            and c["meta"].get("phase") == "link_rest" for p in [f["payload"].hex()]]
    rest_mode = [Counter(p[i] for p in rest).most_common(1)[0][0] for i in range(op_len)] if rest and op_len else []
    dist = {}
    for name, rs in sorted(by_pos.items()):
        held = [bytes.fromhex(h) for r in rs for h in r["held"]]
        trans = [bytes.fromhex(h) for r in rs for h in r["transition"] + r["before_now"]]
        dist[name] = {"held_frames": len(held), "transition_or_before_frames": len(trans), "captures": [r["capture"] for r in rs],
                      "bytes_held": {str(i): dict(Counter("%02x" % p[i] for p in held).most_common(5)) for i in range(op_len or 0)
                                     if held and (not rest_mode or Counter(p[i] for p in held).most_common(1)[0][0] != rest_mode[i]
                                                  or len(set(p[i] for p in held)) > 1)}}
    res["rest_mode"] = "".join("%02x" % b for b in rest_mode)
    res["position_distributions"] = dist
    # assignment: a byte follows a control when its held value differs from rest in a held position of that control;
    # MEASURED = both positions of a two-position control differ from rest in opposite directions; INFERRED = one; else
    assign, drift = {}, {}
    # a byte that differs from the rest value in the held frames of three or more different controls changed over
    # the session (a mode / state byte, or a rest reference taken at another time): not attributed to any control
    dev = defaultdict(set)
    for n, d in dist.items():
        for i, vals in d["bytes_held"].items():
            top = max(vals, key=vals.get)
            if rest_mode and int(top, 16) != rest_mode[int(i)] and vals[top] / max(1, d["held_frames"]) >= 0.5:
                dev[int(i)].add(n.split("_")[0])
    drift = {i: sorted(c) for i, c in dev.items() if len(c) >= 3}
    res["drift_bytes"] = {str(i): c for i, c in drift.items()}
    for ctl in sorted({n.split("_")[0] for n in dist}):
        ps = {n.split("_", 1)[1]: d for n, d in dist.items() if n.split("_")[0] == ctl}
        cand = defaultdict(dict)
        for p, d in ps.items():
            for i, vals in d["bytes_held"].items():
                top = max(vals, key=vals.get)
                share = vals[top] / max(1, d["held_frames"])
                if rest_mode and int(top, 16) != rest_mode[int(i)] and share >= 0.5 and d["held_frames"] >= 3 and int(i) not in drift:
                    cand[int(i)][p] = {"value": top, "share": round(share, 2), "held_frames": d["held_frames"]}
        for i, v in cand.items():
            vals = {int(x["value"], 16) for x in v.values()}
            lab = "MEASURED" if len(v) >= 2 and len(vals) >= 2 else "INFERRED"
            assign.setdefault(ctl, []).append({"byte": i, "label": lab, "positions": v, "rest": "%02x" % rest_mode[i]})
    res["assignments"] = assign
    # settings per capture kind
    sett = Counter()
    for c in rx:
        sett[(c["meta"].get("phase", "")[:5], " / ".join(c["meta"].get("setup") or [])[:120])] += 1
    res["settings"] = [{"phase": k[0], "setup": k[1], "captures": n} for k, n in sett.most_common(12)]
    res["integrity"] = {"usbdrop_bytes": sum((c["meta"].get("integrity") or {}).get("usbdrop_bytes") or 0 for c in caps),
                        "firmware_discards": sum((c["meta"].get("integrity") or {}).get("firmware_discards") or 0 for c in caps),
                        "fifo_overflows": sum((c["meta"].get("integrity") or {}).get("fifo_overflows") or 0 for c in caps)}
    return res


def md(r, cmp_):
    L = ["# Re-analysis of %s (offline, from the stored recordings)" % r["session"], "",
         "Captures: %d (%d raw captures); hashes %s; transcript timing %s." % (
             r["captures"], r["rxraw_captures"], "all verify" if r["hashes_ok"] else "MISMATCH", "used" if r["transcript_timing"] else "not available"),
         "Link identity %s; operational class: %s-byte payloads (%s)." % (r["address"], r["op_len"], r["rule"]),
         "Frame classes of the identity: %s" % r["frame_classes"], "", "## Per-channel inventory (link phases, 1 Mbit/s)", "",
         "| ch | captures | s | raw | op frames | op/s | short | short/s | other classes | other ids | op gaps (ms: n) |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for ch, v in sorted(r["channels"].items(), key=lambda kv: -kv[1]["op_frames"]):
        L.append("| %s | %d | %.1f | %d | %d | %s | %d | %s | %s | %d | %s |" % (ch, v["captures"], v["seconds"], v["raw"], v["op_frames"],
                 v["op_per_s"], v["short_frames"], v["short_per_s"], v["other_classes"] or "", v["other_identities"],
                 ", ".join("%s: %d" % g for g in v["op_gap_ms_classes"])))
    L += ["", "Channels never captured in the link phases: %s" % r["untested_link_channels"], "",
          "## Control positions (operational frames; held = %.1f s or more after NOW)" % TRANSITION_S, "",
          "| position | captures | held | transition / before NOW | held byte values differing from rest %s |" % r["rest_mode"], "|---|---|---|---|---|"]
    for n, d in r["position_distributions"].items():
        L.append("| %s | %s | %d | %d | %s |" % (n, ",".join(d["captures"]), d["held_frames"], d["transition_or_before_frames"],
                 "; ".join("b%s: %s" % (i, v) for i, v in d["bytes_held"].items())))
    L += ["", "## Field assignment (held frames against the rest value)", ""]
    for ctl, a in r["assignments"].items():
        for x in a:
            L.append("- %s: byte %d [%s], rest %s, %s" % (ctl, x["byte"], x["label"], x["rest"],
                     {p: "%s (%.0f%% of %d)" % (v["value"], 100 * v["share"], v["held_frames"]) for p, v in x["positions"].items()}))
    L += ["", "Bytes not attributed (held value differs from rest under %s controls or more: changed over the session): %s" % (3, r.get("drift_bytes"))]
    L += ["", "## Settings of the raw captures", ""] + ["- %s x%d: %s" % (s["phase"], s["captures"], s["setup"]) for s in r["settings"]]
    L += ["", "Integrity totals: %s" % r["integrity"]]
    for c in cmp_:
        L += ["", "## Comparison: %s (identity %s, operational class %s)" % (c["session"], c["address"], c["op_len"]), "",
              "| ch | s | op frames | op/s | short/s | op gaps |", "|---|---|---|---|---|---|"]
        for ch, v in sorted(c["channels"].items(), key=lambda kv: -kv[1]["op_frames"])[:8]:
            L.append("| %s | %.1f | %d | %s | %s | %s |" % (ch, v["seconds"], v["op_frames"], v["op_per_s"], v["short_per_s"],
                     ", ".join("%s: %d" % g for g in v["op_gap_ms_classes"][:4])))
        L += [""] + ["- %s x%d: %s" % (s["phase"], s["captures"], s["setup"]) for s in c["settings"][:6]]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("session")
    ap.add_argument("out")
    ap.add_argument("--address")
    ap.add_argument("--compare", nargs="*", default=[])
    a = ap.parse_args()
    r = analyse(a.session, a.address)
    cmp_ = [analyse(c, r["address"]) for c in a.compare]
    os.makedirs(a.out, exist_ok=True)
    json.dump({"session": r, "compare": cmp_}, open(os.path.join(a.out, "reanalysis.json"), "w"), indent=1, default=str)
    open(os.path.join(a.out, "REANALYSIS.md"), "w").write(md(r, cmp_))
    print(md(r, cmp_))
