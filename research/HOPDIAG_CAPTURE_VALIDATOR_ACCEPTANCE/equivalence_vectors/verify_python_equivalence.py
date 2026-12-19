#!/usr/bin/env python3
"""Runs the public equivalence vectors against (1) the spec oracle and (2) a hopdiag-ng Python capture validator.

  python3 verify_python_equivalence.py --hopdiag-ng PATH/TO/hopdiag-ng [--label 97f4a55] [--out results/....json]

Stdlib only. The validator under test is imported from PATH/host/hdcoll/capture_check.py and called exactly as its
documentation says: check(text, step, control, context), context = earlier accepted results of the session.
Its free-text reasons are mapped to the canonical reason codes of SHARED_VALIDATOR_BEHAVIORAL_SPEC.md S11 by the
table PY_REASON below (the mapping is part of this file's public record). Status: emulator/simulated."""
import argparse
import base64
import hashlib
import importlib.util
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import canonical_reference as C  # noqa: E402

# free-text reason prefix (hdng-capture-check/1 as of 97f4a55) -> canonical reason code
PY_REASON = [
    ("the file is not a capture recording", "INS_NOT_A_CAPTURE"),
    ("too many unreadable lines", "INS_GARBLED"),
    ("too few packets", "INS_TOO_FEW_PACKETS"),
    ("same frames as the accepted recording", "CON_REPEATED_RECORDING"),
    ("no packet from the transmitter recorded in earlier steps", "CON_FOREIGN_EMITTER"),
    ("the packets are the bound link's", "CON_TX_ALONE_LINK_PRESENT"),
    ("the aircraft never bound", "INS_BIND_NEVER_BOUND"),
    ("no change of identity", "INS_BIND_STARTED_LATE"),
    ("several bytes changed", "CON_REST_MOVEMENT"),
    ("the tool listened on one channel", "LIM_FIXED_CHANNEL"),
    ("too few channels for the hop order", "INS_TOO_FEW_CHANNELS"),
    ("too few packet intervals", "INS_TOO_FEW_INTERVALS"),
    ("intervals irregular", "LIM_IRREGULAR_SCAN_TIMING"),
    ("no byte held a second value", "INS_NO_MOVEMENT"),
    ("the same bytes moved as for", "CON_SAME_BYTES_AS_OTHER_CONTROL"),
    ("the transmitter's own packets were recorded", "CON_RX_ALONE_TX_ON"),
]


def py_reason(res):
    if res["verdict"] == "valid":
        return "VALID"
    for r in res.get("reasons") or []:
        for pre, code in PY_REASON:
            if r.startswith(pre):
                if code == "INS_NO_MOVEMENT" and res.get("step") == "switches":
                    return "INS_NO_SWITCH_CHANGE"
                return code
    if res.get("step") == "bind" and res["verdict"] == "insufficient" and "too late" in (res.get("instruction") or ""):
        return "INS_BIND_STARTED_LATE"            # 97f4a55 can append an empty reason string on this branch
    return "UNMAPPED"


def load_validator(root):
    path = os.path.join(root, "host", "hdcoll", "capture_check.py")
    spec = importlib.util.spec_from_file_location("capture_check_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod, hashlib.sha256(open(path, "rb").read()).hexdigest()


def data_of(transport):
    return b"".join(base64.b64decode(x) for x in transport["chunks"])


def run_py(mod, v):
    ctx, notes = [], []
    for c in v["context"]:
        r = mod.check(data_of(c["transport"]).decode("utf-8", "replace"), c["step"], c.get("control"), ctx)
        code = py_reason(r)
        if code != c["expected_reason"]:
            notes.append("context %s: %s (spec %s)" % (c["label"], code, c["expected_reason"]))
        if r["verdict"] in ("valid", "instrument-limited"):
            ctx.append(r)
    r = mod.check(data_of(v["transport"]).decode("utf-8", "replace"), v["step"], v["control"], ctx)
    s = r.get("_s", {})
    frames = s.get("frames", [])
    return {"verdict": r["verdict"], "reason": py_reason(r), "repeat": bool(r.get("repeat")),
            "instruction_text": r.get("instruction"), "reasons_text": r.get("reasons"),
            "observed": {"format": s.get("format"), "packets": s.get("packets"),
                         "malformed": (s.get("quality") or {}).get("malformed"),
                         "frame_lengths": sorted({len(f["data"]) // 2 for f in frames}),
                         "channels": sorted({f["ch"] for f in frames if f.get("ch") is not None}),
                         "ends_mid_line": s.get("ends_mid_line")}, "context_notes": notes}


def run_oracle(v):
    ctx = []
    for c in v["context"]:
        ctx.append(C.check(data_of(c["transport"]), c["step"], c.get("control"), ctx))
    return C.check(data_of(v["transport"]), v["step"], v["control"], ctx, head_boundary=v["head_boundary"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hopdiag-ng", required=True)
    ap.add_argument("--label", default="under-test")
    ap.add_argument("--out")
    a = ap.parse_args()
    vec_path = os.path.join(HERE, "vectors.json")
    raw = open(vec_path, "rb").read()
    doc = json.loads(raw)
    mod, val_sha = load_validator(a.hopdiag_ng)
    rows, oracle_ok, agree_verdict, agree_reason, agree_repeat = [], 0, 0, 0, 0
    for v in doc["vectors"]:
        o = run_oracle(v)
        exp = v["expected"]
        o_ok = (o["verdict"], o["reason"], o["instruction"]) == (exp["verdict"], exp["reason"], exp["instruction"])
        oracle_ok += o_ok
        p = run_py(mod, v)
        same_v = p["verdict"] == exp["verdict"]
        same_r = p["reason"] == exp["reason"]
        same_rep = p["repeat"] == (exp["verdict"] in ("insufficient", "contradictory"))
        agree_verdict += same_v
        agree_reason += same_r
        agree_repeat += same_rep
        if same_v and same_r:
            cls = "AGREE"
        elif exp["verdict"] in ("insufficient", "contradictory") and p["verdict"] in ("valid", "instrument-limited"):
            cls = "GAP_FALSE_ACCEPTANCE"
        elif exp["verdict"] in ("valid", "instrument-limited") and p["verdict"] in ("insufficient", "contradictory"):
            cls = "GAP_UNNECESSARY_REPEAT"
        elif same_v:
            cls = "GAP_REASON_OR_INSTRUCTION"
        else:
            cls = "GAP_VERDICT_CLASS"
        rows.append({"id": v["id"], "title": v["title"], "step": v["step"],
                     "spec_expected": exp, "oracle_matches_spec": o_ok, "python": p, "classification": cls})
    out = {"format": "hdng-capture-equivalence-results/1", "status": "emulator/simulated",
           "validator_label": a.label, "validator_sha256": val_sha,
           "vectors_sha256": hashlib.sha256(raw).hexdigest(), "behaviour": doc["behaviour"],
           "summary": {"vectors": len(rows), "oracle_matches_spec": oracle_ok, "python_same_verdict": agree_verdict,
                       "python_same_reason": agree_reason, "python_same_repeat_flag": agree_repeat,
                       "classification": {k: sum(1 for r in rows if r["classification"] == k) for k in sorted({r["classification"] for r in rows})}},
           "rows": rows}
    s = json.dumps(out, indent=1, sort_keys=True, default=str) + "\n"
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        with open(a.out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(s)
    print(json.dumps(out["summary"], sort_keys=True))
    for r in rows:
        print("%s %-26s spec=%-32s python=%s/%s" % (r["id"], r["classification"], r["spec_expected"]["reason"],
                                                     r["python"]["verdict"], r["python"]["reason"]))
    print("results sha256", hashlib.sha256(s.encode()).hexdigest())
    return 0 if oracle_ok == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main())
