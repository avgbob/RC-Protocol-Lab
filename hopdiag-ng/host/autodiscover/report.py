"""AUTO DISCOVER report: structured JSON + an XN297Dump-style text summary.
Every field carries a label (MEASURED / DERIVED / INFERRED / UNRESOLVED) and evidence references (instrument,
channel, raw line numbers). Nothing missing is filled in: absent fields say UNRESOLVED and why."""
from __future__ import annotations

import os
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import hdpipeline  # noqa: E402,F401
from hdpipeline import controls  # noqa: E402
from hopdiag_discovery.models import ExperimentCost, ExperimentSpec, Hypothesis  # noqa: E402
from hopdiag_discovery.planner import MinimaxSeparationPlanner  # noqa: E402
from hopdiag_discovery import sequence  # noqa: E402
import capture_analysis as ca  # noqa: E402

from . import match as sigmatch  # noqa: E402


def L(label, value, **ev):
    return {"label": label, "value": value, **({"evidence": ev} if ev else {})}


def packet_families(per_channel_lines: dict):
    """per channel: decoded records -> families by length; reply inference by response window"""
    fam = {}
    for ch, lines in per_channel_lines.items():
        a = ca.analyse("\n".join(lines))
        recs = [r for r in ca.parse("\n".join(lines)) if r.valid]
        prim = a["classes"]["primary_length"] if recs else None
        for r in recs:
            k = len(r.data)
            f = fam.setdefault(k, {"length": k, "count": 0, "channels": set(), "payloads": Counter(), "lines": [],
                                   "rssi": [], "foff": []})
            f["count"] += 1
            f["channels"].add(ch)
            f["payloads"][r.data.hex()] += 1
            if len(f["lines"]) < 20:
                f["lines"].append((ch, r.line_no))
            if "rssi" in r.fields:
                f["rssi"].append(int(r.fields["rssi"]))
            if "foff" in r.fields:
                f["foff"].append(int(r.fields["foff"]))
        if a.get("responses") and a["responses"].get("responses"):
            for k in {len(bytes.fromhex(x)) if x != "<empty>" else 0 for x in a["responses"]["response_payloads"]}:
                if k in fam:
                    fam[k]["role"] = "receiver response (INFERRED: follows a %d-byte packet within %d us)" % (
                        prim, a["responses"]["latency_us"]["max"])
                    fam[k]["latency_us"] = a["responses"]["latency_us"]
        if prim in fam and "role" not in fam[prim]:
            fam[prim]["role"] = "initiator (control/beacon), INFERRED from dominant length and response structure"
    for f in fam.values():
        f["channels"] = sorted(f["channels"])
        med = lambda v: sorted(v)[len(v) // 2] if v else None
        f["rssi_median"], f["foff_median"] = med(f["rssi"]), med(f["foff"])
        del f["rssi"], f["foff"]
    return fam


def identity_candidates(address_hex: str, payloads):
    """generic: positions where the payload carries bytes of the over-the-air address, in the same order"""
    a = bytes.fromhex(address_hex)
    out = []
    if not payloads:
        return out
    L_ = min(len(p) for p in payloads)
    for n in (4, 3, 2):
        for i in range(len(a) - n + 1):
            sub = a[i:i + n]
            for j in range(L_ - n + 1):
                if all(p[j:j + n] == sub for p in payloads):
                    out.append({"payload_positions": [j, j + n], "address_bytes": [i, i + n], "value": sub.hex()})
        if out:
            break
    return out


def build(res: dict, instruments: list, ground_truth_withheld=True):
    st = res["steps"]
    rep = {"format": "hdng-autodiscover-report/1", "mode": res.get("mode", "AUTO Discover"),
           "ground_truth_withheld_from_engine": ground_truth_withheld,
           "instruments": instruments, "outcome": res.get("outcome"),
           "timing_of_discovery": res.get("metrics", {})}
    A = st.get("A_survey", {})
    rep["detected_frequencies"] = L("MEASURED", [{"channel": c["channel"], "mhz": 2400 + c["channel"], "rise_db": c["rise_db"],
                                                  "busy_gain": c["busy_gain"]} for c in A.get("candidates", [])],
                                    method="rssiscan transmitter off vs on (energy only)")
    rep["survey"] = L("MEASURED", {"off": A.get("off", {}), "on": A.get("on", {})}, method="rssiscan busy share and peak dBm per channel")
    B = st.get("B_timing", {})
    rep["energy_only_not_confirmed"] = B.get("survey_only_not_confirmed", [])
    rep["burst_timing"] = L("MEASURED", B.get("per_channel", {}))
    C = st.get("C_framing", {})
    rep["phy_framing_attempts"] = C.get("tried", [])
    rep["ambiguous_configurations"] = C.get("ambiguous", False)
    D = st.get("D_address")
    if not D:
        rep["framing"] = L("UNRESOLVED", None, reason="no CRC-valid frame with the testable families")
        rep["text"] = to_text(rep)
        return rep
    main = max(D["addresses"], key=lambda a: a["frames"])
    rep["framing"] = L("MEASURED", {"family": D["family"], "enhanced": main["enhanced"], "scrambled": main["scrambled"],
                                    "crc": "CRC-16 checked on every accepted frame"},
                       basis="sync matched + frame CRC valid on %d raw captures" % main["frames"])
    rep["rf_addresses"] = L("MEASURED", [{"address": a["address"], "frames": a["frames"], "status": a["status"]}
                                         for a in D["addresses"]], basis="recovered from frame bits, not supplied")
    E = st.get("E_membership", {})
    rep["hop_membership"] = L("MEASURED", E.get("members"), per_channel=E.get("per_channel"),
                              untested=E.get("not_tested"))
    F = st.get("F_structure", {})
    per = F.get("per_channel", {})
    rep["frame_period_us"] = L("MEASURED", {ch: v["slot_period_us"] for ch, v in per.items()})
    pats = [v["pattern"] for v in per.values() if v.get("pattern")]
    rep["packets_per_dwell"] = L("MEASURED", pats[0]["observed_per_cycle"] if pats else None,
                                 slots_per_cycle=pats[0]["slots_per_cycle"] if pats else None)
    co = F.get("channel_order") or {}
    rep["chronological_traversal"] = L("INFERRED" if co.get("valid") else "UNRESOLVED", co.get("order"),
                                       detail=co)
    lines = res.get("_member_lines", {})
    fam = packet_families(lines)
    for v in fam.values():          # raw evidence: the verbatim instrument lines behind each family
        v["raw_samples"] = [{"channel": ch, "line": ln, "text": lines[ch][ln - 1]} for ch, ln in v["lines"][:10]
                            if ch in lines and 0 < ln <= len(lines[ch])]
    rep["packet_families"] = {k: {kk: (dict(vv.most_common(5)) if isinstance(vv, Counter) else vv) for kk, vv in v.items()}
                              for k, v in fam.items()}
    prim_len = max(fam, key=lambda k: fam[k]["count"]) if fam else None
    prim_payloads = []
    for ch, ls in lines.items():
        prim_payloads += [r.data for r in ca.parse("\n".join(ls)) if r.valid and len(r.data) == prim_len]
    if prim_payloads:
        cl = controls.classify_bytes(prim_payloads)
        rep["payload_fields"] = L("MEASURED", [{k: c[k] for k in ("byte", "kind", "distinct", "min", "max")} for c in cl])
        seqc = [s for s in sequence.recover_sequence_counters(prim_payloads) if s.kind != "linear_mod" or s.step % max(1, s.modulus)]
        rep["sequence_fields"] = L("INFERRED" if seqc else "UNRESOLVED", [s.description for s in seqc],
                                   note="counter fields are hard to recover when one receiver sees one channel at a time")
        rep["identity_candidates"] = L("INFERRED", identity_candidates(main["address"], prim_payloads),
                                       rule="payload bytes equal to address bytes at a fixed position")
    rep["pid_behaviour"] = L("MEASURED" if main["pids_seen"] else "UNRESOLVED", main["pids_seen"])
    obs = {"phy": {"rate": "1m" if "1m" in D["family"] else "250k", "scrambled": main["scrambled"], "crc": True,
                   "enhanced": main["enhanced"]},
           "addresses": [a["address"] for a in D["addresses"]],
           "bind_seen": res.get("bind_seen"), "bind_channel": res.get("bind_channel"),
           "bind_payloads": res.get("bind_payloads", []),
           "data_payloads": [p.hex() for p in prim_payloads[:400]] if not res.get("bind_payloads") else [],
           "period_us": next(iter(rep["frame_period_us"]["value"].values()), None) if rep["frame_period_us"]["value"] else None,
           "packets_per_dwell": rep["packets_per_dwell"]["value"]}
    m = sigmatch.match(obs)
    rep["multiprotocol_matches"] = [x for x in m if x["level"] != "no_match"][:6]
    rep["contradictions"] = [{"signature": x["signature"], "differs_in": x["differ"]} for x in m
                             if x["level"] in ("related_variant",)]
    rep["recommended_next_experiment"] = plan_next(rep["multiprotocol_matches"],
                                                   done={"bind_capture"} if res.get("bind_seen") else {"data_capture", "timing_capture"})
    unresolved = []
    for k, v in rep.items():
        if isinstance(v, dict) and v.get("label") == "UNRESOLVED":
            unresolved.append(k)
    if not res.get("bind_seen"):
        unresolved.append("bind exchange (not observed in this session)")
    rep["unresolved"] = unresolved
    rep["text"] = to_text(rep)
    return rep


def plan_next(matches, done=frozenset()):
    """Grok's prior-free planner over the candidate signatures: which passive capture separates them best"""
    cands = [m for m in matches if m["level"] in ("exact_known", "consistent_known_incomplete", "related_variant", "compatible_framing")]
    if len(cands) <= 1:
        return {"experiment": "independent confirmation capture" if cands else "survey with longer dwell",
                "rationale": "one or no candidate left"}
    sigs = {s["id"]: s for s in sigmatch.load()}
    feats = {"bind_capture": "bind_channel", "timing_capture": "period_us", "data_capture": "payload_len"}
    hyps = [Hypothesis(m["signature"], "signature", m["signature"], {},
                       (lambda e, s=sigs[m["signature"]]: (str(s.get(feats[e.exp_id])),)))
            for m in cands]
    exps = [ExperimentSpec("bind_capture", "passive", "transmitter on, aircraft off: survey + raw capture",
                           {}, ExperimentCost(60, 2, 1, 1, 1.0), (), ("bench_only", "motors_disconnected")),
            ExperimentSpec("timing_capture", "passive", "framed capture on one member channel, 20 s",
                           {}, ExperimentCost(30, 1, 0, 1, 0.5), (), ("bench_only", "motors_disconnected")),
            ExperimentSpec("data_capture", "passive", "framed capture, all member channels",
                           {}, ExperimentCost(40, 1, 0, 1, 0.5), (), ("bench_only", "motors_disconnected"))]
    exps = [e for e in exps if e.exp_id not in done]          # already observed in this session
    p = MinimaxSeparationPlanner(hyps, exps, set())
    s = p.propose_next()
    return {"experiment": s.selected_experiment.exp_id if s.selected_experiment else None,
            "rationale": s.explanation.rationale if s.explanation else s.status.value,
            "candidates": [m["signature"] for m in cands]}


def to_text(rep):
    """XN297Dump-style summary (MULTI-Module XN297Dump AUTO output layout where it applies)"""
    o = ["------------------------", "HOPDIAG-NG AUTO DISCOVER (%s)" % rep["mode"],
         "Ground truth withheld from the engine: %s" % ("yes" if rep["ground_truth_withheld_from_engine"] else "no")]
    for i in rep["instruments"]:
        o.append("Instrument: %s" % i)
    df = rep.get("detected_frequencies", {}).get("value") or []
    o.append("Energy detected (TX off/on survey): " + ", ".join("%d(+%ddB)" % (d["channel"], d["rise_db"]) for d in df))
    if rep.get("energy_only_not_confirmed"):
        o.append("  not confirmed by burst trace: %s" % rep["energy_only_not_confirmed"])
    fr = rep.get("framing", {})
    if fr.get("label") != "MEASURED":
        o.append("Packet decoding: UNRESOLVED (%s)" % fr.get("evidence", {}).get("reason"))
        return "\n".join(o)
    v = fr["value"]
    addr = rep["rf_addresses"]["value"][0]["address"]
    fam = rep.get("packet_families", {})
    for k in sorted(fam, key=lambda k: -fam[k]["count"]):
        f = fam[k]
        top = max(f["payloads"], key=f["payloads"].get) if f["payloads"] else ""
        o.append("Packet detected: bitrate=%s C=%s %sS=%s A= %s P(%d)= %s  [x%d, %s]" % (
            "1M" if "1m" in v["family"] else "250K", ",".join(map(str, f["channels"])), "Enhanced " if v["enhanced"] else "",
            "Y" if v["scrambled"] else "N", " ".join(addr[i:i + 2].upper() for i in range(0, len(addr), 2)), k,
            " ".join(top[i:i + 2].upper() for i in range(0, len(top), 2)), f["count"], f.get("role", "")))
    mem = rep.get("hop_membership", {}).get("value") or []
    per = rep.get("hop_membership", {}).get("evidence", {}).get("per_channel", {})
    o.append("%d RF channels identified: %s" % (len(mem), " ".join("%d[%d]" % (c, per.get(c, per.get(str(c), {})).get("crc_valid", 0)) for c in mem)))
    tr = rep.get("chronological_traversal", {})
    if tr.get("label") == "INFERRED":
        ph = tr["evidence"]["detail"]["phase_slots"]
        slot = tr["evidence"]["detail"]["slot_us"]
        first = tr["value"][0]
        o.append("Channel order (INFERRED from slot phase):")
        for c in tr["value"]:
            o.append("%d: %5dus" % (c, round((ph[c] if c in ph else ph[str(c)]) * slot - (ph[first] if first in ph else ph[str(first)]) * slot)))
    else:
        o.append("Channel order: UNRESOLVED")
    pp = rep.get("frame_period_us", {}).get("value") or {}
    if pp:
        o.append("Frame period: %s us; packets per dwell: %s" % (
            ", ".join("%s:%.1f" % (c, p) for c, p in pp.items() if p), rep["packets_per_dwell"]["value"]))
    for m in rep.get("multiprotocol_matches", [])[:3]:
        o.append("MultiProtocol: %-12s %-18s agree=%s differ=%s unobserved=%s" % (
            m["signature"], m["level"], ",".join(m["agree"]), ",".join(m["differ"]) or "-", ",".join(m["unobserved"]) or "-"))
    o.append("Unresolved: %s" % "; ".join(rep.get("unresolved", [])))
    ne = rep.get("recommended_next_experiment", {})
    o.append("Next: %s (%s)" % (ne.get("experiment"), ne.get("rationale")))
    o.append("------------------------")
    return "\n".join(o)


def write_csv(rep, member_lines, packets_path, families_path):
    """CSV exports: every decoded instrument line (verbatim plus parsed columns) and one row per packet stream."""
    import csv
    with open(packets_path, "x", newline="") as f:
        w = csv.writer(f)
        w.writerow(["channel", "line", "t_us", "payload_hex", "crc", "rssi_dbm", "foff_khz", "raw"])
        for ch in sorted(member_lines):
            for n, text in enumerate(member_lines[ch], 1):
                tok = text.split()
                kv = dict(t.split("=", 1) for t in tok if "=" in t)
                isrx = tok[:1] == ["@rx"] and len(tok) >= 4
                w.writerow([ch, n, tok[1] if isrx else "", tok[3] if isrx else "", kv.get("crc", ""),
                            kv.get("rssi", ""), kv.get("foff", ""), text])
    with open(families_path, "x", newline="") as f:
        w = csv.writer(f)
        w.writerow(["length", "count", "channels", "role", "most_common_payload", "rssi_median", "foff_median"])
        for fam in sorted(rep.get("packet_families", {}).values(), key=lambda v: -v["count"]):
            w.writerow([fam["length"], fam["count"], " ".join(map(str, fam["channels"])), fam.get("role", ""),
                        next(iter(fam.get("payloads", {})), ""), fam.get("rssi_median", ""), fam.get("foff_median", "")])
