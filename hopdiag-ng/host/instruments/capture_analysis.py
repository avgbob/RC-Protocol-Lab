#!/usr/bin/env python3
"""Protocol-agnostic analysis of passive captures from an mpm-v2 bench (or any source in its line format).

Nothing here knows the F35 (or any protocol): no identities, addresses, channels or packet layouts. The capture's
own configuration (what the operator told the receiver: framing, address, channel) is carried as *prior knowledge*
and reported as such, so reception on a supplied address is never presented as discovering it.

  capture_analysis.py CAPTURE.txt [--meta META.json] [--json OUT.json] [--md OUT.md]

Pipeline (each step deterministic, each result labelled):
  1. parse     : every line kept verbatim with its line number; @rx/@raw/@ok/@err/@end/# lines typed
  2. evidence  : CRC-valid packets are evidence; CRC-invalid packets are preserved but EXCLUDED from inference
  3. clusters  : identical valid payloads grouped; per-byte stability across the dominant cluster
  4. repeats   : runs of the same payload (retransmission / beacon behaviour)
  5. period    : median interval of a cluster, missed packets = intervals near integer multiples of it
  6. candidates: bytes constant across the valid evidence = candidate fixed fields (identity is one hypothesis among
                 several: header, type, identity, constant data). CRC-invalid packets that differ in those bytes are
                 listed as "contradicting but invalid" and never change a candidate
  7. radio     : RSSI and frequency-offset distributions (valid packets)
  8. raw       : SHA-256 of the input file and of every line, line numbers kept, nothing rewritten
  9. complete  : configurable completion criteria, each pass/fail with the value that decided it
 10. privacy   : sanitize() for terminal logs (user paths, user names, e-mail, host names) before publication
"""
from __future__ import annotations

import hashlib
import json
import re
import statistics
import sys
from collections import Counter
from dataclasses import dataclass, field

RX_RE = re.compile(r"^@rx\s+(\d+)\s+(\d+)(?:\s+([0-9a-fA-F]+))?((?:\s+\w+=\S+)*)\s*$")
RAW_RE = re.compile(r"^@raw\s+(\d+)\s+(\d+)\s+([0-9a-fA-F]+)((?:\s+\w+=\S+)*)\s*$")


@dataclass
class Rec:
    line_no: int
    kind: str           # rx, raw, ok, err, end, reset, note
    text: str
    t_us: int | None = None
    ch: int | None = None
    data: bytes = b""
    fields: dict = field(default_factory=dict)

    @property
    def valid(self):
        return self.kind == "rx" and self.fields.get("crc") == "ok"


def parse(text: str) -> list[Rec]:
    """Accepts a raw bench transcript, or a terminal log with other lines around it (kept as notes)."""
    out, epoch, last = [], 0, None
    for n, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        # a terminal may prefix lines (prompt, time stamp): take the bench line from its '@' or '#'
        i = min([k for k in (s.find("@rx "), s.find("@raw "), s.find("@ok"), s.find("@err"), s.find("@end"),
                             s.find("# mpm-v2 bench ready")) if k >= 0], default=-1)
        b = s[i:] if i >= 0 else s
        m = RX_RE.match(b) or RAW_RE.match(b)
        if m:
            t = int(m.group(1))
            if last is not None and t < last and last - t > (1 << 31):
                epoch += 1 << 32
            last = t
            f = dict(x.split("=", 1) for x in m.group(4).split()) if m.group(4) else {}
            bad = [k for k in ("rssi", "foff") if k in f and not re.fullmatch(r"-?\d+", f[k])]
            if bad or ("crc" in f and f["crc"] not in ("ok", "bad")):
                # a bench line merged with terminal echo (e.g. "foff=-97=0"): kept verbatim, never used
                out.append(Rec(n, "malformed", line, epoch + t, int(m.group(2)), b"", f))
                continue
            out.append(Rec(n, "rx" if b.startswith("@rx") else "raw", line, epoch + t, int(m.group(2)),
                           bytes.fromhex(m.group(3) or ""), f))
        elif re.match(r"^\S+Z \d+ M ", s):          # operator marker of mpm_bench_capture.py
            out.append(Rec(n, "marker", line, fields={"text": s.split(" ", 3)[3]}))
        elif b.startswith("# mpm-v2 bench ready"):
            out.append(Rec(n, "reset", line)); last = None; epoch = 0
        elif b.startswith(("@ok", "@err", "@end")):
            out.append(Rec(n, b[1:4].strip(), line, fields=dict(x.split("=", 1) for x in b.split()[1:] if "=" in x)))
        else:
            out.append(Rec(n, "note", line))
    return out


def period_estimate(times: list[int], invalid_times: list[int] = ()):
    """median interval, intervals classified as k-multiples, jitter of the single intervals. Inside a k-multiple, an
    expected slot that holds a CRC-invalid packet (within 10 % of the period) counts as received-invalid, not missed."""
    if len(times) < 3:
        return None
    iv = [b - a for a, b in zip(times, times[1:])]
    med = statistics.median(iv)
    singles, multi, odd = [], [], []
    for x in iv:
        k = round(x / med)
        if k == 1 and abs(x - med) < 0.05 * med:
            singles.append(x)
        elif k >= 2 and abs(x - k * med) < 0.05 * med:
            multi.append((x, k))
        else:
            odd.append(x)
    inv = sorted(invalid_times)
    missed, filled = 0, 0
    for a, b in zip(times, times[1:]):
        k = round((b - a) / med)
        if k >= 2 and abs((b - a) - k * med) < 0.05 * med:
            for j in range(1, k):
                exp_t = a + j * (b - a) / k
                if any(abs(t - exp_t) < 0.1 * med for t in inv):
                    filled += 1
                else:
                    missed += 1
    return {"intervals": len(iv), "median_us": med, "mean_single_us": statistics.fmean(singles) if singles else None,
            "sd_single_us": statistics.pstdev(singles) if len(singles) > 1 else None,
            "min_single_us": min(singles) if singles else None, "max_single_us": max(singles) if singles else None,
            "multiples": [{"interval_us": x, "k": k, "missed": k - 1} for x, k in multi],
            "missed_total": missed, "received_invalid_in_gaps": filled, "irregular": odd,
            "expected_packets": len(times) + sum(k - 1 for _, k in multi)}


def analyse(text: str, meta: dict | None = None, criteria: dict | None = None) -> dict:
    meta = meta or {}
    recs = parse(text)
    rx = [r for r in recs if r.kind == "rx"]
    valid = [r for r in rx if r.valid]
    invalid = [r for r in rx if r.kind == "rx" and r.fields.get("crc") == "bad"]
    unchecked = [r for r in rx if "crc" not in r.fields]
    res = {"input_sha256": hashlib.sha256(text.encode()).hexdigest(), "lines": len(recs),
           "prior_knowledge": meta.get("prior_knowledge", {}),
           "prior_note": "Reception used a receiver configuration supplied before the capture; nothing here discovers it.",
           "counts": {"rx": len(rx), "crc_valid": len(valid), "crc_invalid": len(invalid), "crc_unchecked": len(unchecked),
                      "raw": sum(r.kind == "raw" for r in recs), "resets": sum(r.kind == "reset" for r in recs),
                      "errors": sum(r.kind == "err" for r in recs), "other_lines": sum(r.kind == "note" for r in recs),
                      "markers": sum(r.kind == "marker" for r in recs),
                      "malformed": sum(r.kind == "malformed" for r in recs)},
           "markers": [{"line": r.line_no, "text": r.fields["text"]} for r in recs if r.kind == "marker"],
           "channels": sorted({r.ch for r in rx})}
    # instrument self-report (stop counters) if present
    stops = [r.fields for r in recs if r.kind == "ok" and ("tx" in r.fields or "ok" in r.fields or "buf_full" in r.fields)]
    res["instrument_counters"] = stops
    # clusters of valid payloads
    cl = Counter(r.data.hex() for r in valid)
    res["clusters"] = [{"payload": k, "count": v, "share": v / len(valid)} for k, v in cl.most_common()] if valid else []
    dom = cl.most_common(1)[0][0] if valid else None
    # repeated-packet runs
    runs, cur, n = [], None, 0
    for r in valid:
        h = r.data.hex()
        if h == cur:
            n += 1
        else:
            if cur is not None:
                runs.append(n)
            cur, n = h, 1
    if cur is not None:
        runs.append(n)
    res["repeats"] = {"runs": len(runs), "longest_run": max(runs) if runs else 0,
                      "all_identical": len(cl) == 1 and bool(valid)}
    # period of the dominant cluster (valid packets only)
    if dom:
        res["period"] = period_estimate([r.t_us for r in valid if r.data.hex() == dom], [r.t_us for r in invalid])
    # candidate fixed fields from valid evidence only
    if valid:
        L = Counter(len(r.data) for r in valid).most_common(1)[0][0]
        same_len = [r for r in valid if len(r.data) == L]
        const = [i for i in range(L) if len({r.data[i] for r in same_len}) == 1]
        res["fields"] = {"length": L, "constant_positions": const,
                         "constant_values": {i: same_len[0].data[i] for i in const},
                         "varying_positions": [i for i in range(L) if i not in const],
                         "note": "Constant bytes are candidates for header, type, identity or constant data; which is "
                                 "which is a hypothesis for the planner, not a finding of this step."}
        contra = []
        for r in invalid:
            if len(r.data) == L:
                diff = [i for i in const if r.data[i] != same_len[0].data[i]]
                if diff:
                    contra.append({"line": r.line_no, "t_us": r.t_us, "payload": r.data.hex(), "differs_at": diff})
        res["invalid_contradictions"] = {
            "count": len(contra), "items": contra,
            "rule": "CRC-invalid packets are never used to form or change a candidate; listed only as evidence of errors."}
    # radio statistics
    def stats(key):
        v = [int(r.fields[key]) for r in valid if key in r.fields]
        if not v:
            return None
        return {"n": len(v), "min": min(v), "max": max(v), "median": statistics.median(v),
                "mean": statistics.fmean(v), "sd": statistics.pstdev(v) if len(v) > 1 else 0.0}
    res["rssi_dbm"] = stats("rssi")
    res["foff_khz"] = stats("foff")
    res["foff_note"] = "Modem estimate of the sender's carrier above the receiver's (+-20 %, ~2 kHz noise, mpm-v2 radio.h)."
    res["classes"] = frame_classes(valid)
    res["slots"] = slot_structure([r for r in valid if len(r.data) == res["classes"]["primary_length"]]) if valid else None
    res["responses"] = responses(valid, res["classes"]["primary_length"]) if valid else None
    # completion criteria
    c = {"min_valid": 200, "max_invalid_share": 0.05, "max_period_sd_us": 10.0, "max_missed_share": 0.05,
         "require_zero_tx": True, "require_no_reset": True}
    c.update(criteria or {})
    p = res.get("period") or {}
    sl = res.get("slots") or {}
    if sl and len(res["clusters"]) > 3:            # varying payloads: completion from the slot structure
        op = sl["observation_pattern"]
        p = {"sd_single_us": sl["residual_sd_us"], "missed_total": op["missed_observations"],
             "expected_packets": op["expected_packets"]}
    tx_counts = [int(s["tx"]) for s in stops if "tx" in s]
    checks = [
        ("valid packets >= %d" % c["min_valid"], len(valid) >= c["min_valid"], len(valid)),
        ("invalid share <= %.2f" % c["max_invalid_share"], len(rx) > 0 and len(invalid) / len(rx) <= c["max_invalid_share"],
         round(len(invalid) / len(rx), 4) if rx else None),
        ("period SD <= %.1f us" % c["max_period_sd_us"], p.get("sd_single_us") is not None and p["sd_single_us"] <= c["max_period_sd_us"],
         p.get("sd_single_us")),
        ("missed share <= %.2f" % c["max_missed_share"],
         bool(p) and p["missed_total"] / max(1, p["expected_packets"]) <= c["max_missed_share"],
         round(p["missed_total"] / max(1, p["expected_packets"]), 4) if p else None),
        ("instrument transmitted nothing", (not c["require_zero_tx"]) or (bool(tx_counts) and max(tx_counts) == 0),
         tx_counts or "no stop counters in capture"),
        ("no instrument reset", (not c["require_no_reset"]) or res["counts"]["resets"] == 0, res["counts"]["resets"]),
    ]
    res["completion"] = {"criteria": [{"check": a, "pass": bool(b), "value": v} for a, b, v in checks],
                         "complete": all(b for _, b, _ in checks)}
    res["coverage"] = {"channels_observed": res["channels"],
                       "statement": "Only the configured channel(s) and address were observable; absence of packets "
                                    "elsewhere is not evidence of inactivity."}
    return res


# ---------------------------------------------------------------- multi-class traffic (generic)
def frame_classes(valid):
    """packets grouped by payload length; the most frequent length is the primary (initiating) class"""
    by = Counter(len(r.data) for r in valid)
    out = {"by_length": {}, "primary_length": by.most_common(1)[0][0] if by else None}
    for L, n in sorted(by.items()):
        rs = [r for r in valid if len(r.data) == L]
        const = [i for i in range(L) if len({r.data[i] for r in rs}) == 1]
        def st(key):
            v = [int(r.fields[key]) for r in rs if key in r.fields]
            return {"median": statistics.median(v), "min": min(v), "max": max(v)} if v else None
        out["by_length"][L] = {"count": n, "distinct_payloads": len({r.data for r in rs}),
                               "constant_positions": const,
                               "values_per_position": [len({r.data[i] for r in rs}) for i in range(L)],
                               "rssi_dbm": st("rssi"), "foff_khz": st("foff"),
                               "top_payloads": [(p.hex(), c) for p, c in Counter(r.data for r in rs).most_common(5)]}
    return out


def slot_structure(rs):
    """fundamental slot period T from all intervals (each interval ~ k*T), and which multiples occur: a receiver
    that sees 2 of every 8 slots shows k = 1 and k = 7. No protocol assumed."""
    t = [r.t_us for r in rs]
    if len(t) < 4:
        return None
    iv = [b - a for a, b in zip(t, t[1:])]
    t0 = sorted(iv)[len(iv) // 10]                     # a short, common interval
    small = [x for x in iv if abs(x - t0) < 0.05 * t0]
    T = statistics.median(small) if small else t0
    for _ in range(3):                                  # refine on every interval that is a clean multiple
        ks = [(x, round(x / T)) for x in iv if round(x / T) >= 1 and abs(x - round(x / T) * T) < 0.03 * T]
        T = sum(x for x, _ in ks) / sum(k for _, k in ks)
    ks = [(x, round(x / T)) for x in iv]
    clean = [(x, k) for x, k in ks if k >= 1 and abs(x - k * T) < 0.03 * T]
    res = [x - k * T for x, k in clean]
    hist = Counter(k for _, k in clean)
    top = hist.most_common(2)
    # observation pattern: one dominant k (every k-th slot) or two alternating ones (e.g. 1 and 7: 2 of every 8)
    common = [k for k, n in top if n >= 0.25 * len(clean)]
    cycle = sum(common) if len(common) == 2 else common[0]
    per_cycle = len(common)
    span = t[-1] - t[0]
    expected = int(round(span / T / cycle * per_cycle)) + 1
    k_short = [k for k in hist if k not in common]
    return {"slot_period_us": T, "observation_pattern": {"slots_per_cycle": cycle, "observed_per_cycle": per_cycle,
                                                          "expected_packets": expected, "observed_packets": len(t),
                                                          "missed_observations": max(0, expected - len(t)),
                                                          "missed_share": max(0, expected - len(t)) / expected,
                                                          "other_k": sorted(k_short)}, "intervals": len(iv), "clean_multiples": len(clean),
            "irregular": len(iv) - len(clean), "k_histogram": dict(sorted(hist.items())),
            "residual_sd_us": statistics.pstdev(res) if len(res) > 1 else None,
            "pattern_note": "intervals are k x slot; the dominant k values %s describe which slots this receiver "
                            "observes, other k values are missed observations at this receiver" % common}


def responses(valid, primary_len, window_us=2000):
    """packets of another length class arriving within window_us after a primary packet = candidate responses
    from a second emitter; latency, rate and the radio signature (RSSI, frequency offset) of each class"""
    lat, kinds, n_prim = [], Counter(), 0
    for a, b in zip(valid, valid[1:]):
        if len(a.data) == primary_len:
            n_prim += 1
            if len(b.data) != primary_len and 0 < b.t_us - a.t_us <= window_us:
                lat.append(b.t_us - a.t_us)
                kinds[b.data.hex() or "<empty>"] += 1
    if not lat:
        return {"primary_packets": n_prim, "responses": 0}
    return {"primary_packets": n_prim, "responses": len(lat), "response_rate": len(lat) / n_prim,
            "latency_us": {"min": min(lat), "median": statistics.median(lat), "max": max(lat),
                           "sd": statistics.pstdev(lat)},
            "response_payloads": dict(kinds.most_common()),
            "note": "latency = sync-word time of the response minus that of the packet before it (same receiver clock)"}


# ---------------------------------------------------------------- privacy
_PATTERNS = [
    (re.compile(r"[A-Za-z]:\\Users\\[^\\\s]+", re.I), r"C:\\Users\\<user>"),
    (re.compile(r"/(Users|home)/[^/\s]+"), r"/\1/<user>"),
    (re.compile(r"\bPS [A-Za-z]:\\[^>]*>"), "PS <path>>"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "<email>"),
    (re.compile(r"\b(DESKTOP|LAPTOP)-[A-Z0-9]+\b"), "<host>"),
]


def sanitize(text: str, extra_names: list[str] = ()) -> tuple[str, int]:
    """Remove user names, home paths, e-mail addresses and host names from a terminal log. Bench lines are left
    byte-identical (they carry no personal data); returns (text, replacements)."""
    n = 0
    out = []
    for line in text.splitlines(keepends=True):
        if line.lstrip().startswith(("@rx ", "@raw ", "@ok", "@end")):
            out.append(line)
            continue
        for rx, rep in _PATTERNS:
            line, k = rx.subn(rep, line)
            n += k
        for name in extra_names:
            if name:
                line, k = re.subn(re.escape(name), "<user>", line, flags=re.I)
                n += k
        out.append(line)
    return "".join(out), n


def to_markdown(res: dict) -> str:
    c, p = res["counts"], res.get("period") or {}
    L = ["# Passive capture analysis", "",
         "Input SHA-256 `%s`, %d lines." % (res["input_sha256"], res["lines"]), "",
         "Prior knowledge (supplied, not discovered): `%s`" % json.dumps(res["prior_knowledge"]), "",
         "| count | value |", "|---|---|"]
    L += ["| %s | %s |" % (k, v) for k, v in c.items()]
    L += ["", "Clusters (valid packets): " + ", ".join("`%s` x%d" % (x["payload"], x["count"]) for x in res["clusters"][:5])]
    if p:
        L += ["", "Period: median %.1f us, single intervals mean %s sd %s, missed %d, CRC-invalid in expected slots %d (%s), irregular %d" % (
            p["median_us"], p["mean_single_us"], p["sd_single_us"], p["missed_total"], p["received_invalid_in_gaps"],
            ", ".join("%d us = %d x" % (m["interval_us"], m["k"]) for m in p["multiples"]), len(p["irregular"]))]
    if "fields" in res:
        f = res["fields"]
        L += ["", "Candidate constant positions %s of %d bytes; CRC-invalid packets contradicting them: %d (excluded)" % (
            f["constant_positions"], f["length"], res["invalid_contradictions"]["count"])]
    L += ["", "RSSI %s" % res["rssi_dbm"], "", "Frequency offset %s" % res["foff_khz"], "",
          "Completion: **%s**" % ("complete" if res["completion"]["complete"] else "incomplete")]
    L += ["- %s: %s (%s)" % (x["check"], "pass" if x["pass"] else "FAIL", x["value"]) for x in res["completion"]["criteria"]]
    L += ["", res["coverage"]["statement"]]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("capture"); ap.add_argument("--meta"); ap.add_argument("--json"); ap.add_argument("--md")
    a = ap.parse_args()
    text = open(a.capture, encoding="utf-8", errors="replace").read()
    meta = json.load(open(a.meta)) if a.meta else None
    r = analyse(text, meta)
    if a.json:
        json.dump(r, open(a.json, "w"), indent=1, default=str)
    md = to_markdown(r)
    if a.md:
        open(a.md, "w").write(md)
    print(md)
