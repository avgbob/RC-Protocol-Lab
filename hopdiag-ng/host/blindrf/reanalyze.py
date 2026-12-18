#!/usr/bin/env python3
"""Post-freeze re-analysis of a frozen blind run with the CURRENT engine (host-side only, no hardware).

The frozen run is read, never modified: its FREEZE.txt hashes are verified first and cited in the output. Every
capture test and the guided steps are re-analysed from the verbatim acquisition files. Results go to a separate
folder and are labelled as a re-analysis, distinct from the frozen blind result.

  python reanalyze.py <frozen BLIND_... folder> <new output folder> [engine_commit]"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import analysis as an  # noqa: E402
import staged as sg  # noqa: E402


def verify(run):
    rows = [l for l in open(os.path.join(run, "FREEZE.txt"), encoding="utf-8").read().splitlines()[3:] if l.strip()]
    bad = []
    for l in rows:
        h, p = l.split("  ", 1)
        if hashlib.sha256(open(os.path.join(run, p), "rb").read()).hexdigest() != h:
            bad.append(p)
    return len(rows), bad, hashlib.sha256(open(os.path.join(run, "FREEZE.txt"), "rb").read()).hexdigest()


def lines(run, aid):
    return open(os.path.join(run, "acquisitions", aid + ".txt"), encoding="utf-8").read().splitlines()


def main(run, out, commit="unknown"):
    n, bad, fz = verify(run)
    if bad:
        raise SystemExit("frozen run altered: %s" % bad)
    r = json.load(open(os.path.join(run, "blind_result.json"), encoding="utf-8"))
    acq = {a["id"]: a for a in r["acquisitions"]}
    rep = {"format": "hdng-reanalysis/1", "label": "POST-FREEZE RE-ANALYSIS with the current engine; the frozen blind "
           "result is unchanged and remains the record of what the engine concluded during the run",
           "frozen_run": os.path.basename(os.path.normpath(run)), "frozen_files_verified": n,
           "freeze_sha256": fz, "engine_commit": commit, "tests": [], "guided": None}
    # capture tests (S4 / S6) in their states
    for a in r["acquisitions"]:
        if a["stage"] not in ("S4", "S6") or a["outcome"] != "completed" or "sync 0c710f55" in a["setup"]:
            continue
        caps = an.parse_raw(lines(run, a["id"]))
        st = an.structure(caps)
        row = {"acquisition": a["id"], "state": a.get("state"), "purpose": a["purpose"], "captures": len(caps),
               "structured": st["structured"], "structured_yield": st.get("structured_yield", 0),
               "alignments": st.get("alignments"), "constant_prefix_bits": st.get("constant_prefix_bits"),
               "constant_prefix_hex": st.get("constant_prefix_hex"), "other_families": st.get("other_families")}
        if st["structured"]:
            row["distinct_contents_main_family"] = len({tuple(c["_bits"][c["_start"]:]) for c in st["members"]})
        rep["tests"].append(row)
    # guided steps
    gsteps = [a for a in r["acquisitions"] if a["stage"] == "B4" and a["outcome"] == "completed"]
    if gsteps:
        caps_by = {a["id"]: an.parse_raw(lines(run, a["id"])) for a in gsteps}
        pooled = [dict(c) for v in caps_by.values() for c in v]
        st = an.structure(pooled)
        g = {"family_reference_key": (st.get("alignments") or [{}])[0].get("key_hex"), "steps": []}
        if st["structured"]:
            key = an.to_bits(bytes.fromhex(g["family_reference_key"]))
            frames = {}
            for a in gsteps:
                al = an.align_family(caps_by[a["id"]], key)
                frames[a["id"]] = al
            allf = [c for v in frames.values() for c in v]
            rep_frames = sg.StagedValidation.repeated_frames(allf)
            g["repeated_contents"] = len(rep_frames)
            cs = an.crc_search(rep_frames) if len(rep_frames) >= 3 else {"accepted": [], "distinct_frames": 0, "cells_tried": 0}
            g["framing_with_guided_frames"] = {"distinct_frames": cs["distinct_frames"], "configurations_tried": cs["cells_tried"],
                                               "accepted": cs["accepted"][:3]}
            L = min(len(c["_bits"]) - c["_start"] for c in allf)
            vec = {aid: [c["_bits"][c["_start"]:c["_start"] + L] for c in v] for aid, v in frames.items()}
            # dominant content per step (bits), and changes against the first step and the previous step
            rest_id = gsteps[0]["id"]
            prev = rest_id
            for a in gsteps:
                v = vec[a["id"]]
                dom = Counter(an.bits_hex(x) for x in v).most_common(2)
                row = {"step": a["purpose"].replace("guided ", ""), "acquisition": a["id"], "family_frames": len(v),
                       "dominant_contents": dom}
                if a["id"] != rest_id:
                    row["bits"] = sg.StagedValidation._bit_changes(vec[rest_id], v, vec[prev])
                    prev = a["id"]
                g["steps"].append(row)
        rep["guided"] = g
    os.makedirs(out, exist_ok=False)
    with open(os.path.join(out, "REANALYSIS.json"), "x", encoding="utf-8") as f:
        json.dump(rep, f, indent=1, default=str)
    with open(os.path.join(out, "REANALYSIS.txt"), "x", encoding="utf-8") as f:
        f.write(to_text(rep) + "\n")
    return rep


def to_text(rep):
    L = ["POST-FREEZE RE-ANALYSIS (current engine %s) of %s" % (rep["engine_commit"], rep["frozen_run"]),
         "Frozen files verified: %d; FREEZE.txt sha256 %s" % (rep["frozen_files_verified"], rep["freeze_sha256"]),
         "The frozen blind result is unchanged; this is a separate analysis of the same verbatim captures.", ""]
    for t in rep["tests"]:
        L.append("%s %-8s %-28s captures %5d  structured %-5s yield %4d  const prefix %s bits%s" % (
            t["acquisition"], t["state"], t["purpose"], t["captures"], t["structured"], t["structured_yield"],
            t.get("constant_prefix_bits"), ("  distinct %s" % t["distinct_contents_main_family"]) if t.get("distinct_contents_main_family") else ""))
        for f in (t.get("other_families") or [])[:2]:
            L.append("      other family key %s: %d captures, %d distinct, constant lead %d / tail %d bits, %d varying, rssi %s" % (
                f["key_hex"], f["count"], f["distinct_contents"], f["constant_leading_bits"], f["constant_trailing_bits"],
                f["varying_bits"], f["rssi_median"]))
    g = rep.get("guided")
    if g:
        L += ["", "Guided steps (family key %s; bit positions from the key start):" % g["family_reference_key"]]
        fw = g.get("framing_with_guided_frames") or {}
        L.append("  frame check with %s repeated contents (%s configurations): %s" % (
            g.get("repeated_contents"), fw.get("configurations_tried"),
            fw.get("accepted") or "no standard CRC beyond chance"))
        for s_ in g["steps"]:
            b = s_.get("bits") or {}
            L.append("  %-13s consensus %s (kept/frames %s of %d)  changed vs rest %s" % (
                s_["step"], b.get("step_consensus_hex") or s_["dominant_contents"][0][0], b.get("step_frames_kept", "-"),
                s_["family_frames"], b.get("changed_bit_ranges", "-")))
    return "\n".join(L)


if __name__ == "__main__":
    rep = main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "unknown")
    print(json.dumps({k: rep[k] for k in ("label", "frozen_files_verified", "freeze_sha256")}, indent=1))
