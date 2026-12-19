#!/usr/bin/env python3
"""Informative cross-check: runs the spec oracle on the validator's own 25 development vectors
(hopdiag-ng/results/capture_check_vectors_20261219.json.gz) and reports where the canonical behaviour would differ
from the development expectations. Those cases are NOT part of the equivalence vectors and are not copied here.

  python3 crosscheck_dev_vectors.py --hopdiag-ng PATH/TO/hopdiag-ng [--out results/oracle_on_dev_vectors.json]"""
import argparse
import gzip
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import canonical_reference as C  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hopdiag-ng", required=True)
    ap.add_argument("--out")
    a = ap.parse_args()
    p = os.path.join(a.hopdiag_ng, "results", "capture_check_vectors_20261219.json.gz")
    raw = gzip.open(p).read()
    d = json.loads(raw)
    ctx, rows = {}, []
    for c in d["cases"]:
        sess = ctx.setdefault(c["session"], [])
        r = C.check(c["text"].encode("utf-8"), c["step"], c.get("control"), sess, head_boundary="unknown")
        rows.append({"session": c["session"], "case": c["case"], "step": c["step"], "dev_expected": c["expected"],
                     "oracle_verdict": r["verdict"], "oracle_reason": r["reason"], "same": r["verdict"] == c["expected"]})
        if c.get("added_to_context") and r["verdict"] in ("valid", "instrument-limited"):
            sess.append(r)
    out = {"format": "hdng-oracle-on-dev-vectors/1", "status": "emulator/simulated (recorded text replayed, no hardware)",
           "dev_vectors_sha256": hashlib.sha256(raw).hexdigest(),
           "same_verdict": sum(r["same"] for r in rows), "cases": len(rows), "rows": rows}
    s = json.dumps(out, indent=1, sort_keys=True) + "\n"
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        open(a.out, "w", encoding="utf-8", newline="\n").write(s)
    print("same verdict %d / %d" % (out["same_verdict"], out["cases"]))
    for r in rows:
        if not r["same"]:
            print(" differs:", r["session"], r["case"], r["dev_expected"], "->", r["oracle_verdict"], r["oracle_reason"])


if __name__ == "__main__":
    main()
