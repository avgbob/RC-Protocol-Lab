#!/usr/bin/env python3
"""Runs test_math_continuation.py twice in separate interpreter processes and writes
results/continuation_test_results.json (per-test outcome, per-run digest, determinism verdict). Stdlib only.

  python3 run_tests.py"""
import hashlib
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CHILD = r'''
import json, os, sys, unittest
sys.path.insert(0, os.getcwd())
import test_math_continuation as T
import identity_model as IM, sufficiency_eig as SE
res = {}
class R(unittest.TextTestResult):
    def addSuccess(self, t): super().addSuccess(t); res[t.id().split(".", 1)[1]] = "pass"
    def addFailure(self, t, e): super().addFailure(t, e); res[t.id().split(".", 1)[1]] = "fail"
    def addError(self, t, e): super().addError(t, e); res[t.id().split(".", 1)[1]] = "error"
suite = unittest.defaultTestLoader.loadTestsFromModule(T)
unittest.TextTestRunner(stream=open(os.devnull, "w"), resultclass=R).run(suite)
g = IM.modular_progression(8, 40, 2); S = sorted(g.table((7, 3)))
probe = {
 "affine_pair_20_23": IM.generator_evidence(IM.affine_pair(), {20, 23}, 84),
 "modular_k1_k3_k8": [IM.generator_evidence(g, S[:k], 42) for k in (1, 3, 8)],
 "control_moved": SE.control_position_question(8, [1]), "control_not_moved": SE.control_position_question(8, []),
 "caps": {c: SE.expected_repeats(c, a, 3.0, 1.5) for c, a in (("OTHER_EMITTER", "repeat_remove_devices"),
          ("OPERATOR_NO_MOVEMENT", "repeat_with_instruction"), ("TRANSPORT_LOSS", "repeat_page_in_front"))},
}
print(json.dumps({"tests": dict(sorted(res.items())), "probe": probe}, sort_keys=True, default=lambda x: round(x, 12)))
'''


def run_once():
    p = subprocess.run([sys.executable, "-c", CHILD], cwd=HERE, capture_output=True, text=True, check=True)
    body = p.stdout.strip().splitlines()[-1]
    return json.loads(body), hashlib.sha256(body.encode()).hexdigest()


def main():
    (r1, d1), (r2, d2) = run_once(), run_once()
    tests = r1["tests"]
    n_pass = sum(1 for v in tests.values() if v == "pass")
    files = {f: hashlib.sha256(open(os.path.join(HERE, f), "rb").read()).hexdigest()
             for f in ("identity_model.py", "sufficiency_eig.py", "test_math_continuation.py")}
    out = {"format": "hdng-math-continuation-tests/1", "status": "emulator/simulated (constructed inputs; no hardware, no RF)",
           "tests_total": len(tests), "tests_passed": n_pass, "all_passed": n_pass == len(tests),
           "run_digests": [d1, d2], "deterministic": d1 == d2 and r1 == r2, "source_sha256": files,
           "tests": tests, "probe_values": r1["probe"]}
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    with open(os.path.join(HERE, "results", "continuation_test_results.json"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(out, indent=1, sort_keys=True) + "\n")
    print("%d/%d passed, deterministic=%s, digest %s" % (n_pass, len(tests), out["deterministic"], d1))
    return 0 if out["all_passed"] and out["deterministic"] else 1


if __name__ == "__main__":
    sys.exit(main())
