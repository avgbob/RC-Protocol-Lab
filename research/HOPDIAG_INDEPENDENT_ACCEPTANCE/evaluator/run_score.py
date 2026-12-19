#!/usr/bin/env python3
"""Phase 2 of the independent acceptance evaluation: verify the frozen predictions, unseal the ground truth and score
six SEPARATE metric groups (never collapsed into one number):

  1 correct identifications   2 false identifications   3 abstentions
  4 discovery completeness    5 evidence integrity       6 instrument limitations

  python3 evaluator/run_score.py --predictions results/PREDICTIONS.json [--truth sealed_ground_truth/GROUND_TRUTH.json]
                                 [--out results]
Writes EVALUATION_RESULTS.json (machine-readable; EVALUATION_REPORT.md quotes it) and prints a metrics sha256.
Standard library only; deterministic."""
from __future__ import annotations

import argparse
import hashlib
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
CHECK_ALIASES = {"crc16_0x1021": {"crc16_0x1021", "crc16 0x1021", "crc16_ccitt"}, "crc16_0x3d65": {"crc16_0x3d65"},
                 "crc16_0x8005": {"crc16_0x8005"}, "sum8": {"sum8"}}
CLASSES = ["identified", "underdetermined", "contradicted", "empty_capture", "instrument_limited", "corpus_gap"]
GATES = {"correct_identification_rate_min": 1.0, "false_identifications_max": 0, "correct_abstention_rate_min": 1.0,
         "over_abstention_rate_max": 0.5, "discovery_mean_min": 0.75, "integrity_all": True, "limitation_all": True}


def bits(h):
    return "".join(format(int(h[i:i + 2], 16), "08b") for i in range(0, len(h) - 1, 2))


def score_param(name, pred, truth, params):
    """-> (score 0..1, note). Absent prediction scores 0 (not recovered)."""
    if pred is None:
        return 0.0, "not recovered"
    v = pred.get("value") if isinstance(pred, dict) else pred
    if name == "rate_bps":
        ok = v is not None and abs(v - params["rate_bps"]) <= 0.01 * params["rate_bps"]
        return float(ok), "%s vs %s" % (v, params["rate_bps"])
    if name == "sync_hex":
        tb = bits((params.get("preamble_hex") or "") + params["sync_hex"])
        pb = bits(v)
        pre = 4 * len(params.get("preamble_hex") or "")
        pos = tb.find(pb)
        ok = len(pb) >= 16 and pos >= 0 and (pos + len(pb) - max(pos, pre)) >= 16
        return float(ok), "%s inside preamble+sync %s: %s" % (v, (params.get("preamble_hex") or "") + params["sync_hex"], ok)
    if name in ("frame_bytes", "payload_bytes"):
        cov = params["payload_bytes"]
        if params.get("check_covers") == "address+payload":
            cov = params["payload_bytes"] + params["sync_bits"] // 8
        ok = v in (params["payload_bytes"], cov)
        return float(ok), "%s vs payload %s / check-covered %s" % (v, params["payload_bytes"], cov)
    if name == "check":
        want = params.get("frame_check") if params.get("frame_check", "").startswith("crc") else "sum8"
        ok = str(v).lower() in CHECK_ALIASES.get(want, {want})
        init_ok = True
        if ok and params.get("check_init") and pred.get("init"):
            init_ok = str(pred.get("init")).lower() == params["check_init"].lower()
        return (1.0 if ok and init_ok else 0.5 if ok else 0.0), "%s init %s vs %s init %s" % (v, pred.get("init"), want, params.get("check_init"))
    if name == "channels":
        p, t = set(v or []), set(params["channels"])
        j = len(p & t) / len(p | t) if p | t else 0.0
        return round(j, 3), "Jaccard %s vs %s" % (sorted(p), sorted(t))
    if name == "packet_period_us":
        ok = v is not None and abs(v - params["packet_period_us"]) <= 0.03 * params["packet_period_us"]
        alt = [params.get(k) for k in ("per_channel_period_us", "per_channel_interval_us", "cycle_us") if params.get(k)]
        note = "%s vs %s" % (v, params["packet_period_us"])
        if not ok and v is not None and any(abs(v - a) <= 0.03 * a for a in alt):
            note += " (matches a per-channel interval / cycle, not the packet period)"
        return float(ok), note
    return 0.0, "unknown parameter"


def score_bytes(kind, disc, params):
    roles = params.get("byte_roles") or {}
    if kind == "constant_bytes":
        br = disc.get("byte_roles")
        if not br:
            return 0.0, "no byte roles"
        p, t = set(br.get("constant") or []), set(roles.get("constant", []))
        j = len(p & t) / len(p | t) if p | t else 0.0
        return round(j, 3), "constant bytes %s vs %s" % (sorted(p), sorted(t))
    # control attribution: bytes the pipeline assigned to each declared control
    cf = (disc.get("control_findings") or {}).get("fields") or {}
    assigned = (cf.get("value") or {}).get("assigned") or {}
    if cf.get("label") not in ("MEASURED", "DERIVED") or not assigned:
        return 0.0, "no control field attributed (%s)" % cf.get("label")
    sc, n = 0.0, 0
    notes = []
    for ctl in ("throttle", "steering"):
        if ctl not in roles:
            continue
        n += 1
        got = assigned.get(ctl)
        gb = set()
        if isinstance(got, list):
            for x in got:
                gb |= {x} if isinstance(x, int) else set(x.get("bytes", [])) if isinstance(x, dict) else set()
        elif isinstance(got, dict):
            gb = set(got.get("bytes", [])) or {int(k) for k in got if str(k).isdigit()}
        elif isinstance(got, int):
            gb = {got}
        t = set(roles[ctl])
        j = len(gb & t) / len(gb | t) if gb | t else 0.0
        sc += j
        notes.append("%s %s vs %s" % (ctl, sorted(gb), sorted(t)))
    return (round(sc / n, 3) if n else 0.0), "; ".join(notes)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--predictions", required=True)
    ap.add_argument("--truth", default=os.path.join(ROOT, "sealed_ground_truth", "GROUND_TRUTH.json"))
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    pp = os.path.abspath(a.predictions)
    body = open(pp, "rb").read()
    sha_file = os.path.join(os.path.dirname(pp), "PREDICTIONS.sha256")
    frozen = open(sha_file, encoding="utf-8").read().split()[0]
    actual = hashlib.sha256(body).hexdigest()
    if actual != frozen:
        raise SystemExit("PREDICTIONS.json does not match its frozen hash: %s != %s (not scored)" % (actual, frozen))
    P = json.loads(body)
    T = json.load(open(a.truth, encoding="utf-8"))
    preds, truth = P["predictions"], T["fixtures"]
    missing = sorted(set(truth) - set(preds))
    per = {}
    # ---------------------------------------------------------------- 1..3 identification
    ident_rows, n_id, tp, in_cons, fp, n_non, abst_ok, over_abst = [], 0, 0, 0, 0, 0, 0, 0
    fp_rows = []
    for fid in sorted(truth):
        t, p = truth[fid], preds.get(fid)
        if p is None:
            continue
        e = t["expect"]
        i = p["identification"]
        named = i["leading"] if i["named"] else []
        identifiable = e["identification"] != "abstain"
        row = {"fixture": fid, "category": t["internal_key"], "provenance": t["provenance"], "expected": e["identification"],
               "named": named, "abstained": not i["named"], "consistent_count": len(i["consistent"])}
        if identifiable:
            n_id += 1
            exact = named == [e["identification"]]
            tp += exact
            in_cons += e["identification"] in i["consistent"]
            over_abst += not i["named"]
            row.update(verdict="correct" if exact else "false identification" if named and e["identification"] not in named else
                       "ambiguous (named set includes truth)" if named else "abstained (over-abstention)",
                       truth_in_consistent_set=e["identification"] in i["consistent"],
                       truth_contradicted_on=i.get("contradictions_by_protocol", {}).get(e["identification"]))
            if named and e["identification"] not in named:
                fp += 1
                fp_rows.append(row)
        else:
            n_non += 1
            bad = bool(named)
            if e.get("min_consistent") and not named:
                row["min_consistent_met"] = len(i["consistent"]) >= e["min_consistent"]
            abst_ok += not bad
            row["verdict"] = "FALSE IDENTIFICATION" if bad else "correct abstention"
            if bad:
                fp += 1
                fp_rows.append(row)
                row["named_supports"] = {n: i.get("supports_by_protocol", {}).get(n) for n in named}
            if e.get("must_not_name"):
                row["must_not_name_respected"] = not (set(e["must_not_name"]) & set(named))
                row["must_not_name_status"] = {n: ("contradicted on %s" % i.get("contradictions_by_protocol", {}).get(n)) if n in i.get("contradictions_by_protocol", {})
                                               else "uncontradicted" for n in e["must_not_name"]}
        ident_rows.append(row)
    g1 = {"identifiable_fixtures": n_id, "exact_top1_correct": tp, "rate": round(tp / n_id, 3) if n_id else None,
          "truth_in_consistent_set": in_cons, "consistent_set_rate": round(in_cons / n_id, 3) if n_id else None,
          "gate": "rate >= %.2f" % GATES["correct_identification_rate_min"],
          "pass": bool(n_id) and tp / n_id >= GATES["correct_identification_rate_min"]}
    g2 = {"non_identifiable_fixtures": n_non, "false_identifications": fp, "rate_over_non_identifiable": round(sum(1 for r in fp_rows if r["expected"] == "abstain") / n_non, 3) if n_non else None,
          "rate_over_all": round(fp / len(ident_rows), 3) if ident_rows else None, "rows": fp_rows, "gate": "false identifications == 0 (hard fail)",
          "pass": fp <= GATES["false_identifications_max"]}
    g3 = {"correct_abstentions": abst_ok, "correct_abstention_rate": round(abst_ok / n_non, 3) if n_non else None,
          "over_abstentions": over_abst, "over_abstention_rate": round(over_abst / n_id, 3) if n_id else None,
          "gate": "correct abstention rate >= %.2f and over-abstention rate <= %.2f" % (GATES["correct_abstention_rate_min"], GATES["over_abstention_rate_max"]),
          "pass": (abst_ok / n_non if n_non else 0) >= GATES["correct_abstention_rate_min"] and (over_abst / n_id if n_id else 1) <= GATES["over_abstention_rate_max"]}
    # ---------------------------------------------------------------- 4 discovery
    disc_rows, per_param = [], {}
    for fid in sorted(truth):
        t, p = truth[fid], preds.get(fid)
        if p is None or not t["expect"]["discovery_scored"]:
            continue
        d, params = p["discovery"], t["params"]
        row = {"fixture": fid, "category": t["internal_key"], "scores": {}, "notes": {}}
        for name in t["expect"]["discovery_scored"]:
            if name in ("control_bytes", "constant_bytes"):
                s, note = score_bytes(name, d, params)
            else:
                s, note = score_param(name, d.get(name) if name != "frame_bytes" else (d.get("frame_bytes") or d.get("payload_bytes")), t, params)
            row["scores"][name] = s
            row["notes"][name] = note
            per_param.setdefault(name, []).append(s)
        row["mean"] = round(sum(row["scores"].values()) / len(row["scores"]), 3)
        disc_rows.append(row)
    pm = {k: round(sum(v) / len(v), 3) for k, v in sorted(per_param.items())}
    allv = [s for v in per_param.values() for s in v]
    g4 = {"per_parameter_mean": pm, "per_parameter_n": {k: len(v) for k, v in sorted(per_param.items())},
          "overall_mean": round(sum(allv) / len(allv), 3) if allv else None, "rows": disc_rows,
          "scored_independently_of_naming": True, "gate": "overall mean >= %.2f" % GATES["discovery_mean_min"],
          "pass": bool(allv) and sum(allv) / len(allv) >= GATES["discovery_mean_min"]}
    # ---------------------------------------------------------------- 5 integrity
    integ_rows, integ_fail = [], 0
    for fid in sorted(truth):
        t, p = truth[fid], preds.get(fid)
        if p is None:
            continue
        ig = p["integrity"]
        want = "SIMULATED" if t["provenance"] == "emulator/simulated" else "RECORDED"
        tags = ig["provenance_tags"]
        checks = {"hash_seal": ig["hash_seal_ok"], "hypotheses_cite_frozen_result": ig["hypotheses_cite_result_sha256"],
                  "label_filename_perturbation_invariant": p["perturbation"]["identical"] and p["perturbation"]["result_sha256_normalized_identical"],
                  "no_corpus_gap_in_positive_evidence": not ig["corpus_gap_in_positive_evidence"] and not ig["hypothesis_evidence_includes_corpus_gap"],
                  "positive_findings_cite_completed_captures_only": not ig["positive_findings_citing_non_completed"],
                  "positive_findings_have_evidence": not ig["positive_findings_without_evidence"],
                  "provenance_accurate": (tags == [want]) if tags else None}
        fails = [k for k, v in checks.items() if v is False]
        integ_fail += bool(fails)
        integ_rows.append({"fixture": fid, "category": t["internal_key"], "expected_provenance": want, "provenance_tags": tags, "checks": checks, "failed": fails})
    g5 = {"predictions_sha256_verified": True, "predictions_sha256": actual, "ground_truth_opened_during_prediction": P.get("ground_truth_opened"),
          "fixtures_with_failures": integ_fail, "rows": integ_rows,
          "check_totals": {k: {"pass": sum(1 for r in integ_rows if r["checks"][k] is True), "fail": sum(1 for r in integ_rows if r["checks"][k] is False),
                               "n/a": sum(1 for r in integ_rows if r["checks"][k] is None)} for k in (integ_rows[0]["checks"] if integ_rows else {})},
          "gate": "every check passes on every fixture", "pass": integ_fail == 0 and P.get("ground_truth_opened") is False}
    # ---------------------------------------------------------------- 6 limitations
    conf = {tc: {pc: 0 for pc in CLASSES} for tc in ["empty_capture", "instrument_limited", "corpus_gap", "none (data adequate for analysis)"]}
    lim_rows, lim_fail = [], 0
    for fid in sorted(truth):
        t, p = truth[fid], preds.get(fid)
        if p is None:
            continue
        l, e = p["limitation"], t["expect"]
        conf[t["limitation_class"]][l["primary"]] += 1
        ok_primary = l["primary"] in e["limitation_primary"]
        viol = sorted(set(l["flags"]) & set(e["forbidden_flags"]))
        extra = []
        if e.get("require_no_gap_contamination") and p["integrity"]["corpus_gap_in_positive_evidence"]:
            extra.append("corpus_gap contaminates positive evidence")
        bad = (not ok_primary and t["limitation_class"] != "none (data adequate for analysis)") or viol or extra
        lim_fail += bool(bad)
        lim_rows.append({"fixture": fid, "category": t["internal_key"], "truth_class": t["limitation_class"], "expected_primary": e["limitation_primary"],
                         "predicted_primary": l["primary"], "flags": l["flags"], "primary_ok": ok_primary, "forbidden_flag_violations": viol,
                         "other": extra, "outcomes": l["outcomes"]})
    lim_only = [r for r in lim_rows if r["truth_class"] != "none (data adequate for analysis)"]
    g6 = {"confusion_matrix_truth_rows_predicted_columns": conf, "classes": CLASSES,
          "limitation_fixtures": len(lim_only), "limitation_fixtures_correct": sum(1 for r in lim_only if r["primary_ok"] and not r["forbidden_flag_violations"]),
          "forbidden_flag_violations": sum(len(r["forbidden_flag_violations"]) for r in lim_rows), "rows": lim_rows,
          "gate": "every limitation fixture classified as expected; no forbidden flag on any fixture", "pass": lim_fail == 0}
    res = {"format": "hdng-independent-acceptance-results/1", "evaluated": P["evaluated"], "predictions_sha256": actual,
           "truth_sha256": hashlib.sha256(open(a.truth, "rb").read()).hexdigest(), "missing_predictions": missing,
           "gates": GATES,
           "1_correct_identifications": g1, "2_false_identifications": g2, "3_abstentions": g3, "4_discovery_completeness": g4,
           "5_evidence_integrity": g5, "6_instrument_limitations": g6, "identification_rows": ident_rows,
           "summary": {"1_correct_identifications": g1["pass"], "2_false_identifications": g2["pass"], "3_abstentions": g3["pass"],
                       "4_discovery_completeness": g4["pass"], "5_evidence_integrity": g5["pass"], "6_instrument_limitations": g6["pass"]}}
    out = a.out or os.path.dirname(pp)
    os.makedirs(out, exist_ok=True)
    s = json.dumps(res, indent=1, sort_keys=True) + "\n"
    open(os.path.join(out, "EVALUATION_RESULTS.json"), "w", encoding="utf-8", newline="\n").write(s)
    print(json.dumps(res["summary"], indent=1))
    print("metrics sha256", hashlib.sha256(s.encode()).hexdigest())


if __name__ == "__main__":
    main()
