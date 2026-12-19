"""Structured discovery report (format hdng-discovery-report/1): JSON for machines, Markdown and a self-contained
HTML page for people. Built from an engine result, optionally with the evaluation against the manual investigation
and benchmark results. Labels are carried through unchanged; interpretations are kept in their own section."""
from __future__ import annotations

import html
import json
import time

FORMAT = "hdng-discovery-report/1"
ORDER = ["energy_tx_on", "airtime_ch50", "rate", "sync", "sync_reanchored", "framing", "check_coverage", "inner_check",
         "link_channel", "frames_tx_on", "frames_startup", "startup_rare_frames", "advertised_channels", "fields",
         "timing", "duplicates", "sync_shift_artifact", "receiver_emission", "receiver_windows", "offchannel_copies",
         "devices_rx_phase", "identities", "link_identity"]


def _get(res, fid):
    return next((f for f in res["findings"] if f["id"] == fid), None)


def link_summary(res):
    """the discovered link as one structured record (what a profile author needs), each value with its label"""
    g = lambda fid: _get(res, fid)
    s = {}
    if g("rate") and isinstance(g("rate")["value"], dict) and g("rate")["value"].get("rate"):
        s["bit_rate"] = {"value": g("rate")["value"]["rate"], "label": g("rate")["label"]}
    if g("check_coverage"):
        s["address_before_block"] = {"value": g("check_coverage")["value"]["covered_hex"].upper(), "label": "DERIVED"}
    if g("sync_reanchored"):
        s["sync_word"] = {"value": g("sync_reanchored")["value"]["sync"], "label": "DERIVED"}
    if g("framing"):
        v = g("framing")["value"]
        if "coded_bytes" in v:
            s["coding"] = {"value": {"fec": "rate-1/2 K=3 conv + 4x4 interleave + PN9", "pn9_bit_reversed": v["pn9_bit_reversed"],
                                     "coded_bytes": v["coded_bytes"], "plaintext_bytes": v["plaintext_bytes"],
                                     "outer_check": "%s %s-endian, effective init %s" % (v["crc"], v["crc_field"], v["effective_init"])},
                           "label": "DERIVED"}
        else:                              # uncoded frame with a validated check
            s["coding"] = {"value": {"fec": "none", "whitening": v.get("transform"), "check": v.get("crc"), "init": v.get("init"),
                                     "covered_bits": v.get("covered_bits")}, "label": g("framing")["label"]}
    if g("inner_check"):
        v = g("inner_check")["value"]
        if v.get("present") is False:           # follow-up result: none of the tested forms holds (INFERRED)
            s["inner_check"] = {"value": {"present": False, "distinct_frames": v.get("distinct_frames")},
                                "label": g("inner_check")["label"]}
        else:
            s["inner_check"] = {"value": {"crc": v["crc"], "hi": v["hi"], "lo": v["lo"], **(v.get("standard_form") or {})},
                                "label": g("inner_check")["label"]}
    if g("fields") and "assigned" in g("fields")["value"]:
        s["fields"] = {"value": g("fields")["value"]["assigned"], "label": g("fields")["label"]}
    ch = {}
    for fid, role in (("energy_tx_on", "transmitter alone (bind)"), ("link_channel", "link (operational)"),
                      ("receiver_emission", "receiver alone")):
        f = g(fid)
        if f and f["label"] != "UNRESOLVED" and (fid == "energy_tx_on" or "ch" in f["value"]):
            c = f["value"]["candidates"][0]["channel"] if fid == "energy_tx_on" else f["value"]["ch"]
            ch[str(c)] = {"role": role, "label": f["label"]}
    if g("offchannel_copies"):
        for c in g("offchannel_copies")["value"]["copies"]:
            ch.setdefault(str(c["channel"]), {"role": "off-channel copy (not an emitter)", "label": "MEASURED"})
    s["channels"] = ch
    if g("timing") and "period" in g("timing")["value"]:
        s["link_period_us"] = {"value": round(g("timing")["value"]["period"]["period_us"], 1),
                               "label": "MEASURED (instrument clock)"}
    if g("receiver_windows") and "windows" in g("receiver_windows")["value"]:
        w = g("receiver_windows")["value"]["windows"]
        s["receiver_windows"] = {"value": {"period_us": round(w["window_period"]["period_us"], 1),
                                           "silent_us": w["silent_us_median"]}, "label": "MEASURED"}
    if g("identities"):
        s["identity_relations"] = {"value": g("identities")["value"]["relations"][:2], "label": "DERIVED (one pairing)"}
    return s


def build(res, evaluation=None, benchmarks=None, title="HOPDIAG-NG passive discovery report"):
    order = {k: i for i, k in enumerate(ORDER)}
    fs = sorted(res["findings"], key=lambda f: (f["label"] == "INFERRED", order.get(f["id"], 99), f["id"]))
    rep = {"format": FORMAT, "title": title, "generated": time.strftime("%Y-%m-%d %H:%M:%S"),
           "engine": res.get("format"), "supplied": res.get("supplied"),
           "link": link_summary(res),
           "findings": [f for f in fs if f["label"] != "INFERRED"],
           "interpretations": [f for f in fs if f["label"] == "INFERRED"],
           "unresolved": [f for f in fs if f["label"] == "UNRESOLVED"],
           "instrument_model": res.get("instrument_model"),
           "decisions": res.get("decisions"), "acquisitions": res.get("acquisitions"), "phases": res.get("phases"),
           "effort": res.get("effort"), "replay": res.get("replay"),
           "evaluation": evaluation, "benchmarks": benchmarks or {}}
    return rep


def to_markdown(rep):
    L = ["# " + rep["title"], "", "Generated %s by %s. Receive-only." % (rep["generated"], rep["engine"]), ""]
    if rep.get("replay"):
        L += ["Replay of the acceptance corpus `%s` (recorded acquisitions; requests the recordings cannot answer are "
              "listed as corpus gaps)." % rep["replay"]["corpus"], ""]
    L += ["## Discovered link", "", "| Item | Value | Label |", "|---|---|---|"]
    for k, v in rep["link"].items():
        if k == "channels":
            for c, r in sorted(v.items(), key=lambda kv: int(kv[0])):
                L.append("| channel %s | %s | %s |" % (c, r["role"], r["label"]))
        else:
            L.append("| %s | `%s` | %s |" % (k, json.dumps(v["value"]), v["label"]))
    L += ["", "## Findings", "", "| Finding | Label | Statement | Evidence |", "|---|---|---|---|"]
    for f in rep["findings"]:
        L.append("| %s | %s | %s | %s |" % (f["id"], f["label"], f["statement"].replace("|", "/"), ", ".join(
            str(e) for e in f["evidence"] if e)))
    if rep["interpretations"]:
        L += ["", "## Interpretations (INFERRED, not measured)", ""]
        L += ["- " + f["statement"] for f in rep["interpretations"]]
    m = rep.get("instrument_model") or {}
    L += ["", "## Instrument model and limitations", ""]
    L.append("- largest raw capture accepted: %s bytes" % (m.get("max_raw_bytes_accepted") or {}).get("value"))
    r = m.get("rearm") or {}
    L.append("- capture re-arm: %s us ASSUMED; upper bound from data: %s us" % (r.get("assumed_us"), r.get("upper_bound_us")))
    for o in m.get("offchannel_response", []):
        L.append("- off-channel response %+d ch: %.0f dB (n=%d), mechanism %s" % (o["delta_channels"], o["delta_db_median"],
                                                                              o["n"], o["mechanism"]))
    for s in m.get("sync_equivalence", []):
        L.append("- sync %s = %s shifted %d bit(s)" % (s["sync_b"], s["sync_a"], s["shift_bits"]))
    for w in m.get("capture_window_limits", []):
        L.append("- capture window: %s bytes needed, %s available (%s)" % (w["needed_bytes"], w["captured_bytes"], w["evidence"]))
    L.append("- clock: %s" % (m.get("clock") or {}).get("absolute_accuracy"))
    gaps = m.get("blocked") or []
    if gaps:
        L.append("- %d requests not answerable (corpus gaps / refusals), e.g.: %s" % (
            len(gaps), "; ".join(sorted({g["why"] for g in gaps if g.get("why")}))[:400]))
    if rep.get("evaluation"):
        ev = rep["evaluation"]
        L += ["", "## Against the manual investigation", "", "Tally: %s. Engine effort: %s." % (ev["tally"], ev["engine_effort"]),
              "", "| Manual finding | Verdict | Detail | Engine had it after | Manual |", "|---|---|---|---|---|"]
        for r in ev["rows"]:
            e = r["engine_effort"] or {}
            L.append("| %s | %s | %s | %s acq / %s s | %s |" % (r["manual"], r["verdict"], r["detail"].replace("|", "/"),
                                                              e.get("acquisitions"), e.get("instrument_s"),
                                                              r["manual_established"]))
    for name, b in (rep.get("benchmarks") or {}).items():
        L += ["", "## Benchmark: " + name, "", "```", json.dumps(b, indent=1, default=str)[:6000], "```"]
    L += ["", "## Decision trail", "", "| # | Question | Phase | Choice | Reason |", "|---|---|---|---|---|"]
    for d in rep["decisions"] or []:
        L.append("| %d | %s | %s | %s | %s |" % (d["n"], d["question"], d["phase"], d["choice"], d["reason"].replace("|", "/")))
    L += ["", "## Acquisitions", "", "| Id | Question | Phase | Setup | Outcome | Lines | Note |", "|---|---|---|---|---|---|---|"]
    for a in rep["acquisitions"] or []:
        L.append("| %s | %s | %s | `%s` | %s | %s | %s |" % (a["id"], a["question"], a["phase"], " / ".join(a.get("setup") or []),
                                                            a["outcome"], a["lines"], (a.get("note") or "").replace("|", "/")))
    return "\n".join(L) + "\n"


CSS = """body{font:14px/1.5 system-ui,Segoe UI,sans-serif;max-width:1200px;margin:auto;padding:16px;color:#1c2230}
table{border-collapse:collapse;width:100%;font-size:12.5px;margin:8px 0}td,th{border-bottom:1px solid #dde1e8;padding:3px 6px;
text-align:left;vertical-align:top}code,pre{background:#eef1f5;border-radius:4px;font:12px Consolas,monospace}pre{padding:8px;
overflow:auto}h2{margin-top:28px}.MEASURED{background:#cffafe}.DERIVED{background:#e0e7ff}.INFERRED{background:#fef3c7}
.UNRESOLVED{background:#fee2e2}.lab{font-size:11px;font-weight:700;padding:1px 6px;border-radius:4px}
.REPRODUCED{background:#dcfce7}.PARTIAL{background:#fef9c3}.MISSED,.CONTRADICTED{background:#fee2e2}
@media(prefers-color-scheme:dark){body{background:#12151b;color:#e4e8ef}code,pre{background:#232a35}td,th{border-color:#2c3340}
.MEASURED,.DERIVED,.INFERRED,.UNRESOLVED,.REPRODUCED,.PARTIAL,.MISSED,.CONTRADICTED{color:#111}}"""


def to_html(rep):
    e = html.escape
    lab = lambda l: '<span class="lab %s">%s</span>' % (e(l.split()[0]), e(l))
    H = ['<!doctype html><html lang="en"><head><meta charset="utf-8"><title>%s</title><style>%s</style></head><body>'
         % (e(rep["title"]), CSS), "<h1>%s</h1><p>Generated %s by %s. Receive-only.</p>" % (e(rep["title"]), e(rep["generated"]),
                                                                                         e(str(rep["engine"])))]
    if rep.get("replay"):
        H.append("<p>Replay of the acceptance corpus <code>%s</code>: recorded acquisitions answer the engine's requests; "
                 "what the recordings cannot answer is listed as a corpus gap.</p>" % e(rep["replay"]["corpus"]))
    H.append("<h2>Discovered link</h2><table><tr><th>Item</th><th>Value</th><th>Label</th></tr>")
    for k, v in rep["link"].items():
        if k == "channels":
            for c, r in sorted(v.items(), key=lambda kv: int(kv[0])):
                H.append("<tr><td>channel %s</td><td>%s</td><td>%s</td></tr>" % (e(c), e(r["role"]), lab(r["label"])))
        else:
            H.append("<tr><td>%s</td><td><code>%s</code></td><td>%s</td></tr>" % (e(k), e(json.dumps(v["value"])), lab(v["label"])))
    H.append("</table><h2>Findings</h2><table><tr><th>Finding</th><th>Label</th><th>Statement</th><th>Evidence</th></tr>")
    for f in rep["findings"]:
        H.append("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (e(f["id"]), lab(f["label"]), e(f["statement"]),
                                                                       e(", ".join(str(x) for x in f["evidence"] if x))))
    H.append("</table>")
    if rep["interpretations"]:
        H.append("<h2>Interpretations (INFERRED, not measured)</h2><ul>%s</ul>" % "".join(
            "<li>%s</li>" % e(f["statement"]) for f in rep["interpretations"]))
    H.append("<h2>Instrument model and limitations</h2><pre>%s</pre>" % e(json.dumps(rep.get("instrument_model"), indent=1,
                                                                                    default=str)[:12000]))
    ev = rep.get("evaluation")
    if ev:
        H.append("<h2>Against the manual investigation</h2><p>Tally %s; engine effort %s.</p><table><tr><th>Manual finding"
                 "</th><th>Verdict</th><th>Detail</th><th>Engine had it after</th><th>Manual</th></tr>" % (
                     e(json.dumps(ev["tally"])), e(json.dumps(ev["engine_effort"]))))
        for r in ev["rows"]:
            x = r["engine_effort"] or {}
            H.append("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s acq / %s s</td><td>%s</td></tr>" % (
                e(r["manual"]), lab(r["verdict"]), e(r["detail"]), x.get("acquisitions"), x.get("instrument_s"),
                e(str(r["manual_established"]))))
        H.append("</table>")
    for name, b in (rep.get("benchmarks") or {}).items():
        H.append("<h2>Benchmark: %s</h2><pre>%s</pre>" % (e(name), e(json.dumps(b, indent=1, default=str)[:20000])))
    H.append("<h2>Decision trail</h2><table><tr><th>#</th><th>Question</th><th>Phase</th><th>Choice</th><th>Reason</th></tr>")
    for d in rep["decisions"] or []:
        H.append("<tr><td>%d</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (d["n"], e(d["question"]), e(str(d["phase"])),
                                                                                     e(d["choice"]), e(d["reason"])))
    H.append("</table><h2>Acquisitions</h2><table><tr><th>Id</th><th>Question</th><th>Phase</th><th>Setup</th><th>Outcome</th>"
             "<th>Lines</th><th>Note</th></tr>")
    for a in rep["acquisitions"] or []:
        H.append("<tr><td>%s</td><td>%s</td><td>%s</td><td><code>%s</code></td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
            a["id"], e(a["question"]), e(str(a["phase"])), e(" / ".join(a.get("setup") or [])), e(str(a["outcome"])),
            a["lines"], e(a.get("note") or "")))
    H.append("</table></body></html>")
    return "\n".join(H)


def write(rep, base):
    json.dump(rep, open(base + ".json", "w", encoding="utf-8"), indent=1, default=str)
    open(base + ".md", "w", encoding="utf-8").write(to_markdown(rep))
    open(base + ".html", "w", encoding="utf-8").write(to_html(rep))
    return [base + ".json", base + ".md", base + ".html"]
