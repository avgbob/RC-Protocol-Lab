"""Run the reference suite twice in-process and write results/reference_test_results.json.

Usage (from math_spec_reference/ or anywhere):  python3 run_reference_tests.py
The JSON holds, per run, every test id and status plus the numeric reference vectors the tests captured, and a
SHA-256 over the canonical JSON of each run; determinism = the two digests are equal. No timings, paths or host
details are written.
"""
from __future__ import annotations

import hashlib
import importlib
import io
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


class _Collect(unittest.TextTestResult):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.status = {}

    def addSuccess(self, test):
        super().addSuccess(test)
        self.status[test.id()] = "PASS"

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.status[test.id()] = "FAIL"

    def addError(self, test, err):
        super().addError(test, err)
        self.status[test.id()] = "ERROR"

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self.status[test.id()] = "SKIP"


def one_run():
    for m in ("test_math_spec_reference", "hierarchical_open_set", "period_inference", "eig_planner", "epistemic_state"):
        sys.modules.pop(m, None)
    mod = importlib.import_module("test_math_spec_reference")
    suite = unittest.defaultTestLoader.loadTestsFromModule(mod)
    runner = unittest.TextTestRunner(stream=io.StringIO(), resultclass=_Collect, verbosity=0)
    res = runner.run(suite)
    body = {"tests": dict(sorted(res.status.items())), "vectors": json.loads(json.dumps(mod.VECTORS, sort_keys=True))}
    canon = json.dumps(body, sort_keys=True, separators=(",", ":"))
    return body, hashlib.sha256(canon.encode()).hexdigest()


def main():
    r1, h1 = one_run()
    r2, h2 = one_run()
    counts = {}
    for s in r1["tests"].values():
        counts[s] = counts.get(s, 0) + 1
    src = {}
    for f in ("period_inference.py", "hierarchical_open_set.py", "eig_planner.py", "epistemic_state.py",
              "test_math_spec_reference.py", "data/fingerprint_predictions_85810ab2.json"):
        with open(os.path.join(HERE, f), "rb") as fh:
            src[f] = hashlib.sha256(fh.read()).hexdigest()
    out = {"format": "hdng-math-spec-reference-results/1",
           "provenance": "emulator/simulated (synthetic records and frames; Set 1 failure modes re-constructed "
                         "synthetically from published parameters; no fixture file read; no hardware validation)",
           "python": "%d.%d" % sys.version_info[:2],
           "test_count": len(r1["tests"]), "counts": counts,
           "run1_sha256": h1, "run2_sha256": h2, "deterministic": h1 == h2 and r1 == r2,
           "source_sha256": src, "run1": r1}
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    with open(os.path.join(HERE, "results", "reference_test_results.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1, sort_keys=True)
        f.write("\n")
    print("tests=%d counts=%s deterministic=%s run_sha256=%s" % (out["test_count"], counts, out["deterministic"], h1))
    return 0 if counts.get("PASS") == out["test_count"] and out["deterministic"] else 1


if __name__ == "__main__":
    sys.exit(main())
