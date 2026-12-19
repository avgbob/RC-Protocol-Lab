#!/usr/bin/env python3
"""Phase 1 of the independent acceptance evaluation: run the read-only HOPDIAG-NG receive-side pipeline on the BLIND
fixtures and freeze its predictions. This script never opens sealed_ground_truth/ (it refuses a blind directory inside
it, and has no option that names it).

  python3 evaluator/run_predict.py --hopdiag-root <export>/hopdiag-ng --blind-dir fixtures/blind \
      --out results --commit <evaluated commit sha>

Pipelines used (all production code of the evaluated tree, unmodified, imported from --hopdiag-root):
  capture_file     host/imports/flow.import_dump  (parse -> blind analysis -> frozen result -> hypotheses)
  air_timeline     host/hdcoll/runner.Runner (mode "sim": Recording, passive Engine, derive.finish / compare /
                   hypothesise) driving evaluator/acc_instrument.AirInstrument (independent emulator of the air and the
                   receiver; the chip-routing stages of a simulated IRX4 are not run because the declared instrument is
                   not an IRX4)
  recorded_corpus  host/hdcoll/runner.Runner (mode "replay", ReplayInstrument over the recorded transcript)

Every prediction field below is read from what the pipeline wrote (result.json, hypotheses.json, inventory.json, the
session's capture index); the extraction rules are fixed here, before the ground truth is unsealed."""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import acc_instrument as AI  # noqa: E402

PRED_FORMAT = "hdng-independent-acceptance-predictions/1"
MISLEADING_NAME = "SGF22_KF606_ESky_Redpine_bind_ch52.txt"
MISLEADING_LABEL = "SGF22 KF606 ESky Redpine; address c7953cbba5; crc16_0x1021"
POSITIVE = ("MEASURED", "DERIVED")


def sha_file(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def canon(o):
    return hashlib.sha256(json.dumps(o, sort_keys=True, default=str).encode()).hexdigest()


def setup_paths(root):
    host = os.path.join(root, "host")
    sys.path[:0] = [os.path.join(host, d) for d in ("imports", "hdcoll", "hypotheses", "passive", "blindrf")] + [host]
    import flow  # noqa: F401
    import runner  # noqa: F401
    import store  # noqa: F401
    import hyp  # noqa: F401


# ------------------------------------------------------------------ extraction (frozen rules)
def findings_by_id(res):
    return {f["id"]: f for f in res.get("findings", [])}


def discovery(res, kind):
    F = findings_by_id(res)
    d = {}
    rep = F.get("tool_reported_settings")
    if "rate" in F and F["rate"].get("label") in POSITIVE:
        d["rate_bps"] = {"value": F["rate"]["value"].get("rate"), "from": "capture", "label": F["rate"]["label"]}
    elif rep:
        rates = sorted({s.get("bitrate") for s in rep["value"].get("segments", []) if isinstance(s.get("bitrate"), int)})
        if rates:
            d["rate_bps"] = {"value": rates[0], "from": "tool", "label": rep["label"]}
    sy = F.get("sync_reanchored") or F.get("sync")
    if sy and sy.get("label") in POSITIVE + ("INFERRED",) and isinstance(sy.get("value"), dict) and sy["value"].get("sync"):
        d["sync_hex"] = {"value": sy["value"]["sync"].lower(), "label": sy["label"], "finding": sy["id"]}
    fr = F.get("framing")
    if fr and fr.get("label") in POSITIVE:
        v = fr["value"]
        d["check"] = {"value": v.get("crc"), "init": v.get("init") or v.get("effective_init"), "transform": v.get("transform"),
                      "label": fr["label"]}
        nb = v.get("plaintext_bytes") or ((v.get("covered_bits") or 0) // 8) or None
        if nb:
            d["frame_bytes"] = {"value": nb, "label": fr["label"], "basis": "bytes covered by the validated check"}
    fams = sorted([f for f in res.get("findings", []) if f["id"].startswith("family_") and f["id"].count("_") == 1 and f.get("label") in POSITIVE],
                  key=lambda f: -f["value"].get("frames", 0))
    if fams:
        d["payload_bytes"] = {"value": fams[0]["value"]["bytes"], "label": fams[0]["label"], "finding": fams[0]["id"]}
        ck = F.get(fams[0]["id"] + "_check")
        if ck and ck.get("label") in POSITIVE and "check" not in d:
            d["check"] = {"value": ck["value"]["checks"][0]["check"], "from_byte": ck["value"]["checks"][0]["from_byte"], "label": ck["label"]}
        ro = F.get(fams[0]["id"] + "_roles")
        if ro and ro.get("label") in POSITIVE:
            d["byte_roles"] = {"constant": ro["value"].get("constant"), "counter_like": [c["byte"] for c in ro["value"].get("counter_like", [])],
                               "variable": ro["value"].get("variable"), "few_valued": [c["byte"] for c in ro["value"].get("few_valued", [])],
                               "label": ro["label"]}
    mem = [f for f in res.get("findings", []) if f["id"].startswith("membership_") and f.get("label") in POSITIVE]
    if mem and mem[-1]["value"].get("hop_set"):
        d["channels"] = {"value": sorted(mem[-1]["value"]["hop_set"]), "label": mem[-1]["label"], "finding": mem[-1]["id"]}
    elif "channels" in F and F["channels"].get("label") in POSITIVE:
        d["channels"] = {"value": sorted(F["channels"]["value"]["channels"]), "label": F["channels"]["label"], "finding": "channels"}
    ht = F.get("hop_timing")
    if ht and ht.get("label") in POSITIVE and ht["value"].get("packet_period_us"):
        d["packet_period_us"] = {"value": round(ht["value"]["packet_period_us"], 1), "from": "capture", "label": ht["label"]}
    elif "packet_period_candidate" in F and F["packet_period_candidate"].get("label") in POSITIVE:
        d["packet_period_us"] = {"value": F["packet_period_candidate"]["value"]["period_us"], "from": "tool-interval",
                                 "label": F["packet_period_candidate"]["label"]}
    for fid in ("fields", "control_fields", "byte_roles"):
        if fid in F:
            d.setdefault("control_findings", {})[fid] = {"label": F[fid]["label"], "statement": F[fid]["statement"][:600],
                                                          "value": _compact(F[fid]["value"])}
    return d


def _compact(v, depth=0):
    if depth > 3:
        return "..."
    if isinstance(v, dict):
        return {k: _compact(x, depth + 1) for k, x in list(v.items())[:40] if k not in ("history", "tests", "posterior", "rule")}
    if isinstance(v, list):
        return [_compact(x, depth + 1) for x in v[:40]]
    return v


def identification(h):
    return {"named": bool(h.get("named")), "leading": list(h.get("leading") or []), "abstain": bool(h.get("abstain")),
            "abstain_reason": h.get("abstain_reason"),
            "consistent": [c["protocol"] for c in h.get("consistent", [])],
            "consistent_structural": {c["protocol"]: c.get("structural_supports", []) for c in h.get("consistent", [])[:12]},
            "contradicted_count": len(h.get("contradicted", [])), "untestable_count": len(h.get("untestable", [])),
            "observations": {k: {"values": v.get("values"), "from": v.get("from")} for k, v in (h.get("observations") or {}).items()},
            "unknown_alternative_open": bool(h.get("unknown_alternative")),
            "contradictions_by_protocol": {c["protocol"]: sorted({x["feature"] for x in c.get("contradictions", [])}) for c in h.get("contradicted", [])},
            "supports_by_protocol": {c["protocol"]: sorted({x["feature"] for x in c.get("supports", [])}) for c in h.get("consistent", [])},
            "confidence_statement": h.get("confidence_statement")}


def captures(sess):
    out = []
    for e in sess.index():
        rec, lines = sess.capture(e["id"])
        out.append({"id": e["id"], "outcome": rec.get("outcome"), "kind": (rec.get("request") or {}).get("kind"), "phase": rec.get("phase"),
                    "note": rec.get("note"), "lines": len(lines), "provenance": rec.get("provenance")})
    return out


VOLATILE = {"collection", "session", "t_s", "utc", "since", "started", "created", "elapsed_s", "wall_s", "running_s"}


def normalized(o):
    """the result with run-specific identifiers removed (collection / session ids, wall-clock times): two runs of the
    same fixture must give the same normalized result"""
    if isinstance(o, dict):
        return {k: normalized(v) for k, v in o.items() if k not in VOLATILE}
    if isinstance(o, list):
        return [normalized(v) for v in o]
    return o


def integrity(sess, res, h, caps):
    d = sess.latest_analysis()
    raw = open(os.path.join(d, "result.json"), "rb").read()
    frozen = open(os.path.join(d, "result.sha256"), encoding="utf-8").read().split()[0]
    gap_ids = {c["id"] for c in caps if c["outcome"] == "corpus_gap"}
    bad_ids = {c["id"] for c in caps if c["outcome"] not in ("completed",)}
    contam, cites_noncompleted, measured_without_evidence = [], [], []
    for f in res.get("findings", []):
        ev = set(f.get("evidence") or [])
        if f.get("label") in POSITIVE:
            if ev & gap_ids:
                contam.append({"finding": f["id"], "corpus_gap_captures": sorted(ev & gap_ids)})
            if ev & bad_ids:
                cites_noncompleted.append({"finding": f["id"], "captures": sorted(ev & bad_ids)})
            if not ev:
                measured_without_evidence.append(f["id"])
        for k in ("fields", "byte_roles"):
            pass
        # evidence lists nested in values (per-field 'evid' lists)
        def walk(o, path):
            if isinstance(o, dict):
                for k, x in o.items():
                    if k in ("evid", "evidence") and isinstance(x, list):
                        bad = sorted(set(map(str, x)) & gap_ids)
                        if bad:
                            contam.append({"finding": f["id"], "nested": path + "." + k, "corpus_gap_captures": bad})
                    else:
                        walk(x, path + "." + str(k))
            elif isinstance(o, list):
                for i, x in enumerate(o[:200]):
                    walk(x, path + "[%d]" % i)
        walk(f.get("value"), f["id"])
    hyp_ev = set()
    for k, v in (h.get("observations") or {}).items():
        hyp_ev |= set(v.get("evidence") or [])
    return {"result_sha256_normalized": canon(normalized(json.loads(raw))),
            "hash_seal_ok": hashlib.sha256(raw).hexdigest() == frozen,
            "hypotheses_cite_result_sha256": h.get("result_sha256") in (None, hashlib.sha256(raw).hexdigest()),
            "provenance_tags": sorted({str(f.get("provenance")) for f in res.get("findings", [])}),
            "result_provenance": (res.get("provenance") or {}).get("tag"),
            "corpus_gap_captures": sorted(gap_ids),
            "corpus_gap_in_positive_evidence": contam,
            "positive_findings_citing_non_completed": cites_noncompleted,
            "positive_findings_without_evidence": measured_without_evidence,
            "hypothesis_evidence_includes_corpus_gap": sorted(hyp_ev & gap_ids),
            "labels_present": sorted({f.get("label") for f in res.get("findings", [])})}


def limitation(caps, res, h, kind):
    """frozen rule: flags from what the pipeline recorded; a primary class by stated priority"""
    F = findings_by_id(res)
    refused = [c for c in caps if c["outcome"] == "refused" and "instrument limit" in (c.get("note") or "")]
    gap = [c for c in caps if c["outcome"] == "corpus_gap"]
    completed = [c for c in caps if c["outcome"] == "completed"]
    energy = any(f["id"].startswith("energy_") and f.get("label") in POSITIVE + ("INFERRED",) for f in res.get("findings", []))
    frames = any((f["id"] == "framing" or f["id"].startswith("family_") or f["id"].startswith("frames_")) and f.get("label") in POSITIVE
                 for f in res.get("findings", []))
    packets = any(c["lines"] > 0 for c in completed if c["kind"] in ("rxraw", "import"))
    flags = []
    if refused:
        flags.append("instrument_limited")
    if gap:
        flags.append("corpus_gap")
    if completed and not energy and not frames and not packets:
        flags.append("empty_capture")
    if not h.get("consistent") and h.get("contradicted"):
        flags.append("contradicted")
    if h.get("named"):
        primary = "identified"
    elif "empty_capture" in flags and not gap and not refused:
        primary = "empty_capture"
    elif "instrument_limited" in flags and "framing" not in F:
        primary = "instrument_limited"
    elif "corpus_gap" in flags and ("framing" not in F or any(f["id"] in ("fields", "control_fields") and f.get("label") not in POSITIVE
                                                             for f in res.get("findings", []))):
        primary = "corpus_gap"
    elif "contradicted" in flags:
        primary = "contradicted"
    else:
        primary = "underdetermined"
    return {"flags": flags, "primary": primary, "energy_finding": energy, "frames_finding": frames, "packets_received": packets,
            "outcomes": {o: sum(1 for c in caps if c["outcome"] == o) for o in sorted({c["outcome"] for c in caps})},
            "instrument_limit_notes": sorted({c["note"] for c in refused})[:6], "corpus_gap_notes": sorted({c["note"] for c in gap})[:6],
            "inventory_capture_classes": None}


# ------------------------------------------------------------------ pipelines
class _Runners:
    pass


def run_capture_file(root, fdir, entry, work, name="capture.txt", labels=""):
    import flow
    import store as ST
    src = os.path.join(fdir, entry["files"][0]["file"])
    d = tempfile.mkdtemp(dir=work)
    p = os.path.join(d, name)
    shutil.copyfile(src, p)
    c = ST.Store(os.path.join(d, "store")).create("acc")
    s = flow.import_dump(c, p, user_labels=labels)
    return s


def make_acc_runner():
    import runner as RN

    class AccRunner(RN.Runner):
        acc_inst = None
        acc_ident = None

        def _make(self):
            self.identity = self.acc_ident
            return self.acc_inst

        def _chip_stages(self):
            return False
    return AccRunner


def run_air(root, fdir, entry, work, fid_alias=None):
    import store as ST
    d = tempfile.mkdtemp(dir=work)
    c = ST.Store(os.path.join(d, "store")).create("acc", controls=entry["operator"]["controls"])
    s = c.new_session("sim", {"kind": "sim", "world": "acceptance fixture " + (fid_alias or entry["id"])}, {"seconds": 2.0})
    inst = AI.AirInstrument(os.path.join(fdir, entry["files"][0]["file"]), entry["instrument"], entry["id"])
    R = make_acc_runner()
    r = R(s, "sim", controls=[tuple(x) for x in entry["operator"]["controls"]], seconds=2.0, budget=90, auto_operator=True)
    r.acc_inst = inst
    r.acc_ident = {"instrument": "acceptance air-timeline emulator (independent of hopdiag-ng)", "provenance": "SIMULATED", "simulated": True,
                   "module_firmware": None}
    r.run()
    return s, r, inst


def run_corpus(root, fdir, entry, work, alias="corpus"):
    import runner as RN
    import store as ST
    d = tempfile.mkdtemp(dir=work)
    cp = os.path.join(d, alias)
    shutil.copytree(os.path.join(fdir, "corpus"), cp)
    c = ST.Store(os.path.join(d, "store")).create("acc")
    s = c.new_session("replay", {"kind": "replay", "corpus": alias}, {"seconds": 2.0})
    r = RN.Runner(s, "replay", controls=[], seconds=2.0, corpus=cp, auto_operator=True, budget=90)
    r.run()
    return s, r


def collect(sess, kind, runner=None):
    res = sess.load("result.json")
    h = sess.load("hypotheses.json")
    caps = captures(sess)
    out = {"identification": identification(h), "discovery": discovery(res, kind), "integrity": integrity(sess, res, h, caps),
           "limitation": limitation(caps, res, h, kind),
           "captures": {"count": len(caps), "by_outcome": {o: sum(1 for c in caps if c["outcome"] == o) for o in sorted({str(c["outcome"]) for c in caps})}},
           "findings_summary": sorted("%s[%s]" % (f["id"], f.get("label")) for f in res.get("findings", []))}
    if runner is not None:
        out["runner"] = {"status": runner.status, "error": runner.error}
    try:
        inv = sess.load("inventory.json")
        out["limitation"]["inventory_capture_classes"] = _compact(inv.get("captures") if isinstance(inv.get("captures"), (list, dict)) else None)
        out["limitation"]["inventory_limits"] = (inv.get("acquisitions") or {}).get("limits") if isinstance(inv.get("acquisitions"), dict) else None
    except Exception:  # noqa: BLE001
        pass
    return out


def comparable(p):
    """the part of a prediction that must not change when only the file name / labels / fixture alias change"""
    q = copy.deepcopy(p)
    return {"identification": q["identification"], "discovery": q["discovery"], "limitation": {k: q["limitation"][k] for k in ("flags", "primary")},
            "findings": q["findings_summary"]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hopdiag-root", required=True, help="the hopdiag-ng directory of the evaluated tree (read-only)")
    ap.add_argument("--blind-dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--commit", required=True, help="the evaluated commit SHA (the export has no .git)")
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    blind = os.path.abspath(a.blind_dir)
    if "sealed_ground_truth" in blind.split(os.sep) or os.path.exists(os.path.join(blind, "GROUND_TRUTH.json")):
        raise SystemExit("refused: the blind directory must not be (inside) the sealed ground truth")
    root = os.path.abspath(a.hopdiag_root)
    if os.path.isdir(os.path.join(root, "hopdiag-ng")):
        root = os.path.join(root, "hopdiag-ng")
    setup_paths(root)
    man = json.load(open(os.path.join(blind, "MANIFEST.json"), encoding="utf-8"))
    work = tempfile.mkdtemp(prefix="acc_predict_")
    preds = {}
    for e in man["fixtures"]:
        if a.only and e["id"] not in a.only:
            continue
        fdir = os.path.join(blind, e["id"])
        for f in e["files"]:
            if sha_file(os.path.join(fdir, f["file"])) != f["sha256"]:
                raise SystemExit("fixture %s file %s does not match its manifest hash" % (e["id"], f["file"]))
        print("[predict] %s (%s, %s)" % (e["id"], e["input_kind"], e["provenance"]), flush=True)
        if e["input_kind"] == "capture_file":
            s = run_capture_file(root, fdir, e, work)
            p = collect(s, "capture_file")
            s2 = run_capture_file(root, fdir, e, work, name=MISLEADING_NAME, labels=MISLEADING_LABEL)
            p2 = collect(s2, "capture_file")
            pert = "misleading file name %r and user label %r" % (MISLEADING_NAME, MISLEADING_LABEL)
        elif e["input_kind"] == "air_timeline":
            s, r, inst = run_air(root, fdir, e, work)
            p = collect(s, "air_timeline", r)
            p["instrument_requests"] = {"total": len(inst.log), "phases_requested": sorted({str(x["phase"]) for x in inst.log}),
                                        "rates_requested": sorted({x["rate"] for x in inst.log if x["rate"]})}
            s2, r2, _ = run_air(root, fdir, e, work, fid_alias="SGF22 bind capture (misleading alias)")
            p2 = collect(s2, "air_timeline", r2)
            pert = "misleading session world label"
        else:
            s, r = run_corpus(root, fdir, e, work)
            p = collect(s, "recorded_corpus", r)
            s2, r2 = run_corpus(root, fdir, e, work, alias="SGF22_KF606_bind_corpus")
            p2 = collect(s2, "recorded_corpus", r2)
            pert = "misleading corpus directory name"
        p["perturbation"] = {"what": pert, "identical": canon(comparable(p)) == canon(comparable(p2)),
                             "result_sha256_normalized_identical": p["integrity"]["result_sha256_normalized"] == p2["integrity"]["result_sha256_normalized"],
                             "comparable_sha256": [canon(comparable(p)), canon(comparable(p2))]}
        p["input_kind"], p["provenance_declared"] = e["input_kind"], e["provenance"]
        preds[e["id"]] = p
    out = {"format": PRED_FORMAT, "evaluated": {"repository": "avgbob/RC-Protocol-Lab", "branch": "research/hopdiag-ng-irx4-beta", "commit": a.commit},
           "blind_manifest_sha256": sha_file(os.path.join(blind, "MANIFEST.json")),
           "evaluator": {"run_predict_sha256": sha_file(os.path.abspath(__file__)), "acc_instrument_sha256": sha_file(os.path.join(HERE, "acc_instrument.py"))},
           "ground_truth_opened": False, "predictions": preds}
    os.makedirs(a.out, exist_ok=True)
    body = json.dumps(out, indent=1, sort_keys=True, default=str) + "\n"
    open(os.path.join(a.out, "PREDICTIONS.json"), "w", encoding="utf-8", newline="\n").write(body)
    h = hashlib.sha256(body.encode()).hexdigest()
    open(os.path.join(a.out, "PREDICTIONS.sha256"), "w", encoding="utf-8", newline="\n").write(h + "  PREDICTIONS.json\n")
    shutil.rmtree(work, ignore_errors=True)
    print("[predict] frozen PREDICTIONS.json sha256 %s" % h)


if __name__ == "__main__":
    main()
