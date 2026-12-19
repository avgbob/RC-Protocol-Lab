#!/usr/bin/env python3
"""Freezes the golden vectors of the capture-check specification from tools/eval_capture_check.py's cases.

  python3 tools/make_capture_check_golden.py            writes host/tests/vectors/capture_check_golden.json.gz
  python3 tools/make_capture_check_golden.py --check    compares the Python implementation with the stored vectors

A vector is written only if the Python verdict equals the case's hand-written expected verdict and the case's input is
inside the specification's formats. Changing a frozen field needs a new spec version (capture_check_spec.json)."""
import gzip
import hashlib
import json
import os
import sys

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(H, "tools"))
sys.path.insert(0, os.path.join(H, "host", "hdcoll"))
import eval_capture_check as E  # noqa: E402
import capture_check as CC  # noqa: E402

OUT = os.path.join(H, "host", "tests", "vectors", "capture_check_golden.json.gz")


def build():
    ctx, vec = {}, []
    for sess, cid, step, ctl, text, exp, why, keep in E.cases():
        r = CC.check(text, step, control=ctl, context=ctx.get(sess, []))
        if r["verdict"] != exp:
            raise SystemExit("case %s/%s: Python gives %s, expected %s: not frozen" % (sess, cid, r["verdict"], exp))
        if not r["in_spec"]:
            raise SystemExit("case %s/%s: input outside the specification's formats" % (sess, cid))
        if keep and r["verdict"] in ("valid", "instrument-limited"):
            ctx.setdefault(sess, []).append(r)
        vec.append({"session": sess, "case": cid, "step": step, "control": ctl, "add_to_context": keep, "why": why,
                    "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(), "text": text, "expect": CC.golden(r)})
    return {"format": "hdng-capture-check-golden/1", "spec_version": CC.SPEC["version"], "result_format": CC.FORMAT,
            "rule": "run the cases in order; a case with add_to_context true joins its session's context when its verdict is "
                    "valid or instrument-limited; every field of expect must be reproduced exactly", "cases": vec}


if __name__ == "__main__":
    if not E.available():
        print("SKIPPED: research recordings not in this copy"); sys.exit(0)
    g = build()
    if "--check" in sys.argv:
        old = json.load(gzip.open(OUT, "rt", encoding="utf-8"))
        bad = [(a["case"], a["expect"], b["expect"]) for a, b in zip(old["cases"], g["cases"]) if a["expect"] != b["expect"]]
        print("golden check: %d cases, %d differ, spec %s / stored %s" % (len(g["cases"]), len(bad), g["spec_version"], old["spec_version"]))
        for b in bad:
            print("  ", b)
        sys.exit(1 if bad or len(old["cases"]) != len(g["cases"]) else 0)
    with gzip.open(OUT, "wt", encoding="utf-8") as f:
        json.dump(g, f, sort_keys=False)
    print("wrote %s: %d cases" % (OUT, len(g["cases"])))
