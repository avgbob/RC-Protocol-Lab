#!/usr/bin/env python3
"""Measures the capture validator (host/hdcoll/capture_check.py) on real recordings and on degraded copies of them.

  python3 tools/eval_capture_check.py [--out results.json]

Cases: real F35 recordings in the order of a guided session (the context grows with each accepted step), degraded or
mislabeled copies evaluated against that context, and recordings of OTHER transmitters (SGF22 family, another XN297
transmitter) that a validator tuned to the F35 could wrongly reject. Expected verdicts were written from what each file
holds (README_CAPTURE_INDEX.md, the file contents) and the degradation applied, before the run. The P-51 is not used.

"useful" = valid or instrument-limited without a required repeat; "rejected" = a repeat is required."""
import json
import os
import re
import sys
import zipfile

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(H, "host", "hdcoll"))
import capture_check as CC  # noqa: E402

ROOT = os.path.dirname(H)
CENSUS = os.path.join(ROOT, "research", "UPSTREAM_MOD4_CENSUS", "NEWLY_RECOVERED_PRIMARY_CAPTURES")
F35Z = os.path.join(CENSUS, "user_own_f35_public_attachments", "1196_33471553_SAYZON_F35_REDISCOVERED_XN297DUMP_LOGS_20261002-03.zip")
TX1 = os.path.join(CENSUS, "user_own_f35_public_attachments", "1231_36495742_TX1_080092_XN297Dump_AUTO_2026-10-02.1.txt")
FAM = os.path.join(CENSUS, "in_family_stock")


def available():
    return os.path.isfile(F35Z) and os.path.isdir(FAM)


def f35(stamp):
    return zipfile.ZipFile(F35Z).read("original_uploads/Pasted text(%s).txt" % stamp).decode("utf-8", "replace")


def fam(name):
    return open(os.path.join(FAM, name), encoding="utf-8", errors="replace").read()


# ------------------------------------------------------------------ degradations (applied to text, nothing else changed)
def head(t, n):
    return "\n".join(t.splitlines()[:n]) + "\n"


def lines_part(t, a, b):
    L = t.splitlines()
    return "\n".join(L[int(a * len(L)):int(b * len(L))]) + "\n"


def cut_mid_line(t, frac):
    k = int(len(t) * frac)
    return t[:k].rstrip("\n")[:-7]


def drop_before(t, needle):
    L = t.splitlines()
    i = next(k for k, l in enumerate(L) if needle in l)
    return "\n".join(L[i:]) + "\n"


PAY = re.compile(r"(P\(\d+\)=)((?: [0-9A-Fa-f]{2})+)")


def hold_bytes(t, positions):
    """every packet's bytes at `positions` replaced by that position's most common value: the control never moved"""
    from collections import Counter
    vals = {p: Counter() for p in positions}
    for m in PAY.finditer(t):
        b = m.group(2).split()
        for p in positions:
            if p < len(b):
                vals[p][b[p]] += 1
    mode = {p: c.most_common(1)[0][0] for p, c in vals.items() if c}

    def fix(m):
        b = m.group(2).split()
        for p, v in mode.items():
            if p < len(b):
                b[p] = v
        return m.group(1) + " " + " ".join(b)
    return PAY.sub(fix, t)


def garble(t, every=8):
    L = t.splitlines()
    return "\n".join(l[: len(l) // 3] + "#~" if i % every == 0 and l.startswith("RX") else l for i, l in enumerate(L)) + "\n"


def cases():
    """[(session, id, step, control, text, expected, why, accept_into_context)]"""
    c = []
    b034 = f35("20261002-034930")
    tx_alone = lines_part(f35("20261002-035844"), 0, 0.5)
    rest = f35("20261002-032949")          # every byte constant (the only fixed-channel file besides 033809)
    thr = f35("20261003-141518")
    S = "F35"
    c += [(S, "tx_alone", "tx_alone", None, tx_alone, "valid", "bind beacon (c795...) alone", True),
          (S, "bind", "bind", None, b034, "valid", "c795... then 5508... (README: clear A0 to A1 transition)", True),
          (S, "rest_fixed_channel", "link_rest", None, rest, "instrument-limited", "still frames on C=24 only: hop order not observable with this tool mode", True),
          (S, "throttle", "control", "throttle", thr, "valid", "README: stick/trim capture with varying payload", True),
          (S, "steering", "control", "steering", f35("20261003-143145"), "valid", "another byte varies", True)]
    # degraded / mislabeled / uninformative, each against the context above (not added to it)
    c += [(S, "control_not_moved_real", "control", "aileron", f35("20261002-033809"), "insufficient", "real recording, every byte constant", False),
          (S, "rest_with_movement", "link_rest", None, f35("20261002-145444"), "contradictory", "bytes 3-6 take many values: controls moved", False),
          (S, "control_not_moved_held", "control", "aileron", hold_bytes(f35("20261003-141227"), [2, 7, 8]), "insufficient",
           "a real control recording with its moving bytes held: clean packets, no movement", False),
          (S, "bind_started_late", "bind", None, drop_before(b034, "A= 55 08 00 92 14"), "insufficient", "bind recording begun after the bind", False),
          (S, "bind_never_bound", "bind", None, lines_part(f35("20261002-035844"), 0.5, 1.0), "insufficient", "README: A0 only, no A1: aircraft never bound", False),
          (S, "repeat_identical", "link_rest", None, rest, "contradictory", "the link_rest file submitted again", False),
          (S, "unrelated_emitter", "link_rest", None, fam("542_hexwell_GiornoMessed_AUTO_dump.txt"), "contradictory", "another transmitter's link", False),
          (S, "mislabeled_control", "control", "steering", lines_part(thr, 0.5, 1.0), "contradictory", "throttle recording labelled steering", False),
          (S, "truncated_short", "control", "aileron", head(thr, 20), "insufficient", "stopped after 20 lines", False),
          (S, "garbled", "link_rest", None, garble(rest), "insufficient", "every 8th line cut short", False),
          (S, "not_a_capture", "link_rest", None, zipfile.ZipFile(F35Z).read("original_uploads/Pasted markdown(20261003-142209).md").decode("utf-8", "replace"),
           "insufficient", "notes, not a recording", False),
          (S, "rx_alone_tx_still_on", "rx_alone", None, f35("20261002-150133"), "contradictory", "the link is still in the air", False),
          (S, "tx_alone_aircraft_on", "tx_alone", None, f35("20261002-150133"), "contradictory", "bound link frames in the transmitter-alone step", False),
          (S, "rest_cut_mid_line", "link_rest", None, cut_mid_line(rest, 0.6), "instrument-limited",
           "stopped mid-line but still thousands of packets: only the fixed channel limits it", False)]
    # other transmitters: an unfamiliar protocol must not be rejected
    T = "SGF22-family"
    c += [(T, "tx_alone", "tx_alone", None, fam("655_31069818_Dump.5.-.only.TX.powered.on.txt"), "valid", "only TX powered on", True),
          (T, "controls", "control", "all", fam("655_31052922_Dump.3.-.all.controls.moved.once.Id.txt"), "valid", "all controls moved once", True)]
    c += [("other-1", "link_rest", "link_rest", None, fam("1097_19523986_TX+airplane+VV.txt"), "valid", "4 channels, regular timing", True),
          ("other-2", "link_rest", "link_rest", None, fam("944_15003015_new.3.txt"), "instrument-limited", "8 channels; a scanning tool's intervals are irregular", True),
          ("other-3", "tx_alone", "tx_alone", None, open(TX1, encoding="utf-8", errors="replace").read(), "valid", "F35 transmitter, AUTO mode", True),
          ("other-3", "rx_alone_nothing", "rx_alone", None, head(open(TX1, encoding="utf-8", errors="replace").read(), 12) .replace("Bad frame RX\n", ""),
           "valid", "tool output, no packets: nothing transmitted, as can be", True)]
    return c


def run():
    ctx, rows = {}, []
    for sess, cid, step, ctl, text, exp, why, keep in cases():
        r = CC.check(text, step, control=ctl, context=ctx.get(sess, []))
        if keep and r["verdict"] in ("valid", "instrument-limited"):
            ctx.setdefault(sess, []).append(r)
        useful_exp = exp in ("valid", "instrument-limited")
        rows.append({"session": sess, "case": cid, "step": step, "control": ctl, "expected": exp, "verdict": r["verdict"],
                     "match": r["verdict"] == exp, "expected_useful": useful_exp, "accepted": not r["repeat"],
                     "instruction": r["instruction"], "reasons": r["reasons"], "why": why, "packets": r["summary"].get("packets")})
    n = len(rows)
    m = {"cases": n, "verdict_exact": sum(x["match"] for x in rows),
         "useful_accepted": sum(x["expected_useful"] and x["accepted"] for x in rows),
         "useful_total": sum(x["expected_useful"] for x in rows),
         "insufficient_rejected": sum((not x["expected_useful"]) and not x["accepted"] for x in rows),
         "insufficient_total": sum(not x["expected_useful"] for x in rows)}
    m["false_rejections"] = m["useful_total"] - m["useful_accepted"]
    m["false_acceptances"] = m["insufficient_total"] - m["insufficient_rejected"]
    return {"format": "hdng-capture-check-eval/1", "validator": CC.FORMAT, "thresholds": CC.THRESHOLDS, "metrics": m, "rows": rows}


if __name__ == "__main__":
    if not available():
        print("SKIPPED: research recordings not in this copy"); sys.exit(0)
    res = run()
    for x in res["rows"]:
        print("%-3s %-13s %-24s %-10s exp %-18s got %-18s %s" % ("ok" if x["match"] else "XX", x["session"], x["case"], x["step"],
                                                                 x["expected"], x["verdict"], (x["instruction"] or "")[:70]))
    print(json.dumps(res["metrics"]))
    if "--vectors" in sys.argv:     # the same cases for another implementation (a JavaScript port in sniffer_web)
        import hashlib, gzip
        vec = [{"session": se, "case": ci, "step": st, "control": ct, "expected": ex, "added_to_context": k,
                "text_sha256": hashlib.sha256(t.encode("utf-8", "replace")).hexdigest(), "text": t}
               for se, ci, st, ct, t, ex, why, k in cases()]
        with gzip.open(sys.argv[sys.argv.index("--vectors") + 1], "wt", encoding="utf-8") as g:
            json.dump({"format": "hdng-capture-check-vectors/1", "validator": CC.FORMAT, "thresholds": CC.THRESHOLDS,
                       "rule": "cases in order; a case with added_to_context true joins its session's context when its "
                               "verdict is valid or instrument-limited", "cases": vec}, g)
    if "--out" in sys.argv:
        json.dump(res, open(sys.argv[sys.argv.index("--out") + 1], "w"), indent=1)
