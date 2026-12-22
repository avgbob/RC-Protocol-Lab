#!/usr/bin/env python3
"""E4 evidence: for every compiled preset, the RF frame sequence (kind, channel, encoded frame) and callback periods of
  (a) the reference firmware c4 r3 running the preset (flight start: APPLY RXnn; bind: radio bind with receiver n)
  (b) the final Milestone E image running the immutable reference candidate through the runtime path (flight: APPLY of the candidate;
      bind: computer-initiated bind of the candidate)
are recorded and compared. Writes milestone-e/results/reference_equivalence_e3.json (the runs on the development images stay in reference_equivalence.json and _e2.json).
    python3 equivalence_evidence.py"""
import hashlib, json, sys
from collections import Counter
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent / "backend"))
import candidates as C          # noqa: E402
import test_milestone_e as T    # noqa: E402


def sha(rel): return hashlib.sha256(next((T.IMG / rel).glob('*.bin')).read_bytes()).hexdigest()[:8]


def summary(tr):
    frames, periods = tr
    h = hashlib.sha256(json.dumps([frames, periods]).encode()).hexdigest()
    kinds = Counter(k for k, _, _ in frames)
    fl = [ch for k, ch, _ in frames if k == "FL"]
    return {"sha256": h, "frames": len(frames), "kinds": dict(kinds), "flight_channels_first8": fl[:8],
            "a0_frame": next((raw for k, _, raw in frames if k == "A0"), None),
            "first_flight_frame": next((raw for k, _, raw in frames if k == "FL"), None),
            "callback_periods_us_distinct": sorted(set(periods))}


def flight(n):
    r4, b4 = T.mk(T.C4); c4 = T.Ctl(r4); c4.arm(); assert c4.preset(n) == f"APPLIED_RX{n:02d}"; a = T.rf(b4, 60)
    re, be = T.mk(T.E1); ce = T.Ctl(re); ce.arm(); assert ce.candidate(C.reference_candidate(n)) == "APPLIED_CU"; b = T.rf(be, 60)
    return a, b, ce.cfg()


def bind(n):
    r4, b4 = T.mk(T.C4, rx=n); r4.radio("model", bind=True); r4.pass_(); a = T.rf(b4)
    re, be = T.mk(T.E1); ce = T.Ctl(re); ce.arm()
    assert ce.candidate(C.reference_candidate(n), bind_s=20, passes=1) == "APPLIED_CU;bind=20"; re.pass_(); b = T.rf(be)
    return a, b, ce.cfg()


def main():
    out = {"format": "rc-lab-equivalence/1", "reference_image": "c4 r3 90b2833a (ctl-on-c4r3)",
           "candidate_image": "e3 " + sha("milestone-e-e3") + " (milestone-e-e3)", "callbacks": {"flight": 60, "bind": 140}, "presets": []}
    ok = True
    for n in range(10):
        row = {"preset": f"RX{n:02d}", "candidate": C.reference_candidate(n)["candidate_id"]}
        for path, fn in (("flight", flight), ("bind", bind)):
            a, b, cfg = fn(n)
            sa, sb = summary(a), summary(b); same = a == b; ok &= same
            exp = C.derived(C.reference_candidate(n))
            rb = cfg is not None and cfg["digest"] == exp["expected_digest"] and cfg["address"] == exp["address"] and cfg["hops"] == exp["hops"]
            ok &= rb
            row[path] = {"identical": same, "reference": sa, "candidate": sb if not same else {"sha256": sb["sha256"]},
                         "readback": {k: cfg[k] for k in ("src", "address", "hops", "bind_context", "digest")},
                         "readback_matches_independent_derivation": rb}
            print(f"RX{n:02d} {path:6} identical={same} frames={sa['frames']} kinds={sa['kinds']} readback={'OK' if rb else 'MISMATCH'} {cfg['digest']}")
        out["presets"].append(row)
    out["result"] = "EQUIVALENT" if ok else "DIFFERENCES"
    p = HERE.parent / "results" / "reference_equivalence_e3.json"; p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(out, indent=1) + "\n"); print("RESULT:", out["result"], "->", p)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
