#!/usr/bin/env python3
"""PROVISIONAL contract check: every stored capture of every instrument kind projects into Grok's proposed observation
envelope (hdng-observation/1, docs/contract/proposed_grok_f642a18/) widened only by the documented deviations, and the
projection keeps the distinctions that matter: post-sync bytes vs payload bytes, provenance, clock domain, native
outcome. Stored captures are not changed (hashes verified after projection)."""
import glob
import json
import os
import shutil
import sys
import tempfile

H = os.path.dirname(os.path.abspath(__file__))
R = os.path.abspath(os.path.join(H, "..", ".."))
sys.path[:0] = [os.path.join(R, "host", d) for d in ("hdcoll", "imports", "hypotheses", "passive")] + [os.path.join(R, "sim")]
try:
    import jsonschema  # noqa: E402
except ImportError:
    raise SystemExit("Required dependency missing: install requirements-test.txt")
import contract as C  # noqa: E402
import runner as RN  # noqa: E402
import store as ST  # noqa: E402

fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


schema = json.load(open(os.path.join(R, "docs", "contract", "proposed_grok_f642a18", "hdng-observation-envelope-v1.schema.json"), encoding="utf-8"))
wide = C.proposed_schema_with_deviations(schema)
T = tempfile.mkdtemp(prefix="hdng_ctr_")
c = ST.Store(T).create("contract", controls=[["throttle", "oneway"], ["steering", "centred"]])
ctl = [("throttle", "oneway"), ("steering", "centred")]
sessions = {}
s = c.new_session("sim", {"kind": "sim", "world": "demo250k"}, {"seconds": 3.0})
RN.Runner(s, "sim", controls=ctl, seconds=3.0, world="demo250k", auto_operator=True).run()
sessions["sim"] = s
s = c.new_session("replay", {"kind": "replay", "corpus": "20261218"}, {"seconds": 3.0})
RN.Runner(s, "replay", controls=ctl, seconds=3.0, corpus=os.path.join(R, "tests", "acceptance_corpus", "20261218"), auto_operator=True).run()
sessions["replay"] = s
import contract as _CT  # noqa: E402
_gaps = [e["id"] for e in s.index() if e.get("outcome") == "corpus_gap"]
_env = [_CT.envelope(s, g) for g in _gaps[:5]]
check(_gaps and all(e["outcome"] == "corpus_gap" and e["outcome_native"] == "corpus_gap" for e in _env),
      "P1-2: %d corpus-gap captures project as corpus_gap, never as no_response" % len(_gaps))
if "--projection-only" not in sys.argv:
    import bench_emulator as BE  # noqa: E402
    import synthetic_tx as STX  # noqa: E402
    w = STX.gfsk250k()
    emu = BE.Emulator(w, speed=25.0, seed=5)
    s = c.new_session("mpmv2", {"kind": "mpmv2", "port": emu.port}, {"seconds": 2.0, "mode": "mpmv2"})
    r = RN.Runner(s, "mpmv2", controls=ctl, seconds=2.0, port=emu.port, auto_operator=True, budget=25)
    r._op_hook = lambda phase, prompt, controls: setattr(w, "tx_on", phase not in ("tx_off", "rx_only"))
    r.run()
    emu.stop_flag.set()
    sessions["mpmv2-emulator"] = s
else:
    print("MPM-v2 PTY integration requires POSIX os.openpty; testing sim/replay/import schema projections")
import flow  # noqa: E402
dump = os.path.join(R, "tests", "fixtures", "historical_xn297dump", "801_10367910_J20.log")
sessions["import"] = flow.import_dump(c, dump)

before = c.verify()
for kind, s in sessions.items():
    envs = [C.envelope(s, x["id"]) for x in s.index()]
    errs = []
    for e in envs:
        try:
            jsonschema.validate(e, wide)
        except jsonschema.ValidationError as x:
            errs.append("%s: %s" % (e["capture_id"], x.message[:120]))
    recs = [r for e in envs for r in e["records"]]
    levels = sorted({r.get("data_level") for r in recs if r.get("data_level")})
    check(envs and not errs, "%s: %d captures project into the proposed envelope (+deviations) %s" % (kind, len(envs), errs[:2]))
    prov = sorted({e["provenance"] for e in envs})
    clocks = sorted({e["clock_domain_id"] for e in envs})
    print("     provenance %s, clock %s, data levels %s, outcomes %s" % (prov, clocks, levels, sorted({(e["outcome_native"], e["outcome"]) for e in envs})))
    want = {"sim": (["SIMULATED"], ["sim_device_us"]), "replay": (["RECORDED"], ["cc2652_rf_timer_1us"]),
            "mpmv2-emulator": (["SIMULATED"], ["cc2652_rf_timer_1us"]), "import": (["RECORDED"], ["tool_delta_us"])}[kind]
    check((prov, clocks) == want, "%s: provenance and clock domain as expected %s" % (kind, want))
    if kind == "import":
        check(levels == ["payload_bytes"], "imported dump: payload bytes only, never called air bits")
    elif recs and any(r["record_type"] == "raw_frame" for r in recs):
        check("post_sync_bytes" in levels and "raw_air_bits" not in levels, "%s: @raw lines are post-sync bytes, never raw air bits" % kind)
after = c.verify()
check(before["ok"] and after["ok"] and before["captures"] == after["captures"], "projection changed no stored capture (%d captures verify before and after)" % after["captures"])
# the strict proposal (no deviations) rejects post-sync bytes and the simulator clock: the deviations are real and needed
env = C.envelope(sessions["sim"], next(x["id"] for x in sessions["sim"].index() if C.envelope(sessions["sim"], x["id"])["records"]))
try:
    jsonschema.validate(dict(env, format="hdng-observation/1"), schema)
    strict = True
except jsonschema.ValidationError:
    strict = False
check(not strict, "the unmodified proposal cannot express a simulated post-sync capture (documented deviations needed)")
shutil.rmtree(T, ignore_errors=True)
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
