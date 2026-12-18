#!/usr/bin/env python3
"""Held-out synthetic evaluation of the emitter / channel-role analysis: N random draws per scenario, accuracy per
scenario and a confusion table of channel roles. Exit status 1 if any scenario falls below its floor.
  test_emitters_synthetic.py [draws] [--json OUT]"""
import json
import zlib
import os
import random
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "passive"), os.path.join(HERE, "..", "..", "sim")]
import emitters as EM  # noqa: E402
import synthetic_emitters as SE  # noqa: E402

FLOOR = 0.90


def score(name, obs, truth):
    res = EM.analyse_session(obs)
    got = {}
    for f in res["families"].values():
        for r in f["roles"]:
            got.setdefault(r["channel"], r["role"])
    ok_roles = all(got.get(c) == ("primary" if r == "primary" else r) or (r == "primary" and got.get(c) == "primary")
                   for c, r in truth["roles"].items())
    ok_dev = len(res["devices"]["devices"]) == truth["devices"]
    ok_win = True
    if "window_period_us" in truth:
        f = list(res["families"].values())[0]
        wp = (f["windows"] or {}).get("window_period") if (f["windows"] or {}).get("periodic") else None
        ok_win = bool(wp and abs(wp["period_us"] / truth["window_period_us"] - 1) < 0.01)
    ok_gate = True
    if "gating_period_us" in truth:
        gp = [r["gating_period_us"] for f in res["families"].values() for r in f["roles"] if r.get("gating_period_us")]
        ok_gate = bool(gp) and all(abs(g / truth["gating_period_us"] - 1) < 0.01 for g in gp)
    conf = [(truth["roles"][c], got.get(c, "missing")) for c in truth["roles"]]
    return ok_roles and ok_dev and ok_win, {"roles": ok_roles, "devices": ok_dev, "windows": ok_win,
                                            "gating_period": ok_gate}, conf


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 60
    out = sys.argv[sys.argv.index("--json") + 1] if "--json" in sys.argv else None
    rep = {"draws_per_scenario": n, "scenarios": {}, "confusion": Counter()}
    bad = []
    for name, fn in SE.SCENARIOS.items():
        rnd = random.Random(zlib.crc32(name.encode()))
        okc, parts, fails = 0, Counter(), []
        for i in range(n):
            obs, truth = fn(rnd)
            ok, p, conf = score(name, obs, truth)
            okc += ok
            for k, v in p.items():
                parts[k] += v
            for t, g in conf:
                rep["confusion"][(t, g)] += 1
            if not ok and len(fails) < 3:
                fails.append({"draw": i, "parts": p, "truth": {k: v for k, v in truth.items() if k != "roles"},
                              "conf": conf})
        acc = okc / n
        rep["scenarios"][name] = {"accuracy": round(acc, 3), "parts": {k: round(v / n, 3) for k, v in parts.items()},
                                  "examples_failed": fails}
        print("%-16s accuracy %.3f  %s" % (name, acc, {k: round(v / n, 2) for k, v in parts.items()}))
        if acc < FLOOR:
            bad.append(name)
    rep["confusion"] = {"%s -> %s" % k: v for k, v in sorted(rep["confusion"].items())}
    print("role confusion (truth -> got):", rep["confusion"])
    if out:
        json.dump(rep, open(out, "w"), indent=1)
    print("FAIL" if bad else "PASS", bad)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
