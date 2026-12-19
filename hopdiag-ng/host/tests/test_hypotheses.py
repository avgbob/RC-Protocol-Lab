#!/usr/bin/env python3
"""Hypothesis layer (hdng-hypotheses/5) regression tests.

Cases
  1. one-feature overlap: a shared 250 kbit/s rate alone never names a protocol (the S06 / Q303 defect)
  2. S06, the operator's simulated session (frozen result, SIMULATED): every measured feature is compared; Q303 is
     contradicted; nothing is named; the not-in-database alternative is present
  3. the same simulated world run now (SIMULATED) gives the same verdict
  4. the real 18 Dec corpus replayed (RECORDED, not in the database at the pinned commit): nothing is named
  5. a real positive: an SGF22-family XN297Dump capture from the upstream project (RECORDED) names SGF22.
     No real Q303 capture exists in the repository (searched: none), so the Q303-positive case is SYNTHETIC
     (observations written from Q303's cited source values) and is labelled so
  6. unknown-protocol abstention: observations that contradict every protocol leave only the alternative
  7. experiment selection against the alternative: a single named candidate gets an experiment whose outcomes either
     keep it or leave only the alternative; candidates with no prediction give a stated reason
  8. instrument restriction: an instrument that can run none of the experiments gets none proposed
  9. simulator provenance: the simulator never reports module firmware; the session record names the simulator
"""
import glob
import json
import os
import shutil
import sys
import tempfile

H = os.path.dirname(os.path.abspath(__file__))
R = os.path.abspath(os.path.join(H, "..", ".."))
sys.path[:0] = [os.path.join(R, "host", d) for d in ("hypotheses", "hdcoll", "passive", "irx4")] + [os.path.join(R, "sim")]
import hyp  # noqa: E402

fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


def O(v, frm="capture"):
    return {"values": v, "from": frm, "evidence": ["A001"], "note": None}


def find(rk, name):
    return next(c for c in rk["consistent"] + rk["contradicted"] if c["protocol"] == name)


# 1 ------------------------------------------------------------------ one feature
rk = hyp.rank({"bitrate": O([250000])})
check(not rk["named"] and rk["leading"] == [] and "too thin" in rk["abstain_reason"],
      "250 kbit/s alone: no protocol named (%s)" % rk["abstain_reason"])
check(rk["unknown_alternative"]["protocol"].startswith("UNKNOWN"), "the not-in-database alternative is always listed")
check("probability" in rk["confidence_statement"] and "confirm" not in rk["confidence_statement"].lower(), "no probability, no confirmation")
q = find(rk, "Q303")
check(q in rk["consistent"] and q["distinctive_supports"] == [], "Q303 stays merely uncontradicted on the rate (%s)" % q["summary"])

# 2 ------------------------------------------------------------------ S06 frozen result (SIMULATED)
s06 = json.load(open(os.path.join(H, "data", "hypotheses", "S06_demo250k_result_SIMULATED.json"), encoding="utf-8"))
check({f.get("provenance") for f in s06["findings"]} == {"SIMULATED"}, "S06 fixture is a SIMULATED result")
obs = hyp.observation(s06)
want = {"bitrate", "frame_bytes", "sync_word", "check", "whitening", "fec", "channels", "packet_period_us", "framing_family", "rf_chip"}
check(want <= set(obs), "S06: every reliably measured feature is compared (%s)" % sorted(obs))
rk = hyp.rank(obs)
q = find(rk, "Q303")
check(q in rk["contradicted"] and {"check", "whitening", "framing_family", "rf_chip"} <= {x["feature"] for x in q["contradictions"]},
      "S06: Q303 contradicted on %s" % [(x["feature"], x["observed"], x["source_says"]) for x in q["contradictions"]])
check(all(x["source"]["file"] and x["source"]["commit"] for x in q["contradictions"]), "every contradiction cites the source file and commit")
check(not rk["named"], "S06: no protocol named (%s)" % rk["abstain_reason"])
check(all(c["distinctive_supports"] == [] for c in rk["consistent"]), "S06: the uncontradicted protocols (%s) have no distinctive support" %
      [c["protocol"] for c in rk["consistent"]])
check(all(u["why"] for c in rk["consistent"] for u in c["unknown"]), "S06: every unknown feature says why it is neutral")
ne = hyp.next_experiment(rk)
check(ne["abstain"] and ne["reason"], "S06: no experiment proposed, with the reason: %s" % ne["reason"])

# 3 ------------------------------------------------------------------ the same world run now (SIMULATED)
import runner as RN  # noqa: E402
import store as ST  # noqa: E402
T = tempfile.mkdtemp(prefix="hdng_hyp_")
c = ST.Store(T).create("hyp", controls=[["throttle", "oneway"], ["steering", "centred"]])
s = c.new_session("sim", {"kind": "sim", "world": "demo250k"}, {"seconds": 4.0})
r = RN.Runner(s, "sim", controls=[("throttle", "oneway"), ("steering", "centred")], seconds=4.0, world="demo250k", auto_operator=True)
r.run()
h = s.load("hypotheses.json")
check(r.status == "finished" and h["format"] == "hdng-hypotheses/5" and not h["named"] and "Q303" in [x["protocol"] for x in h["contradicted"]],
      "demo250k now: nothing named, Q303 contradicted (%s)" % h["abstain_reason"])
# 9 ------------------------------------------------------------------ simulator provenance
meta = s.meta()
ident = meta.get("instrument_identity") or {}
check(ident.get("instrument") == "simulator" and ident.get("provenance") == "SIMULATED" and ident.get("module_firmware") is None
      and "fw" not in ident and ident.get("simulator_name") == "hdrx-pysim" and ident.get("models_firmware_source"),
      "simulated session names the simulator %s %s (models firmware source %s), module firmware none" % (
          ident.get("simulator_name"), ident.get("simulator_version"), ident.get("models_firmware_source")))
tr = open(s.transcript_path(), encoding="utf-8").read()
import re  # noqa: E402
check("fw=none" in tr and "sim=hdrx-pysim" in tr and not re.search(r"(^| )fw=[0-9]", tr, re.M), "the simulator's own info line says fw=none sim=hdrx-pysim")
res = s.load("result.json")
check({f.get("provenance") for f in res["findings"]} == {"SIMULATED"} and res["session"]["simulated"] and not res["session"]["hardware"],
      "every finding SIMULATED; the result says simulated, not hardware")
import link as L  # noqa: E402
import pysim  # noqa: E402
import instrument as IN  # noqa: E402
import demo_worlds as dw  # noqa: E402


class Port:                       # a "module" port that is really the simulator
    pass


rr = RN.Runner(c.new_session("irx4", {"kind": "irx4", "port": "SIM"}, {}), "irx4", controls=[], seconds=1.0, port="SIM", auto_operator=True)
orig = L.SerialTransport
L.SerialTransport = lambda port: pysim.PySim(dw.DemoWorld())
try:
    rr._open_irx4()
    refused = False
except RuntimeError as e:
    refused = "simulator" in str(e)
finally:
    L.SerialTransport = orig
check(refused, "a simulator answering on a module port is refused for a module session (no silent mixing)")

# 4 ------------------------------------------------------------------ real 18 Dec corpus (RECORDED)
corpus = os.path.join(R, "tests", "acceptance_corpus", "20261218")
s = c.new_session("replay", {"kind": "replay", "corpus": "20261218"}, {"seconds": 4.0})
r = RN.Runner(s, "replay", controls=[("throttle", "oneway"), ("steering", "centred")], seconds=4.0, corpus=corpus, auto_operator=True)
r.run()
h = s.load("hypotheses.json")
res = s.load("result.json")
check(r.status == "finished" and {f.get("provenance") for f in res["findings"]} == {"RECORDED"}, "18 Dec replay finished, findings RECORDED")
check(not h["named"], "18 Dec link (not in the database commit): nothing named (%s; uncontradicted: %s)" % (
    h["abstain_reason"], [x["protocol"] for x in h["consistent"]][:8]))
check(not any(x["protocol"] in ("NCC1701", "FY326", "V2x2") for x in h["consistent"]),
      "nRF24 protocols cannot explain CC2500 FEC frames: contradicted on the chip")

# 5 ------------------------------------------------------------------ positives
dump = glob.glob(os.path.join(R, "..", "research", "UPSTREAM_MOD4_CENSUS", "NEWLY_RECOVERED_PRIMARY_CAPTURES", "in_family_stock", "*J20TX*"))
if dump:
    sys.path.insert(0, os.path.join(R, "host", "imports"))
    import flow  # noqa: E402
    si = flow.import_dump(c, dump[0])
    h = si.load("hypotheses.json")
    # hypotheses/4: the dump tool's shortest recurring packet interval (1550 us) is a structural support only because an
    # improbable channel-table match corroborates it; then SGF22 is named, the not-in-database alternative stays open
    sg = find(h, "SGF22")
    check(h["named"] and h["leading"] == ["SGF22"] and "packet_period_us" in sg["structural_supports"]
          and sg["corroboration"]["chance_of_channel_match"] <= 0.02 and h["unknown_alternative"]["status"] == "always open",
          "real SGF22-family dump (RECORDED, payload level): SGF22 named on its packet period corroborated by its channel table "
          "(chance %s); the not-in-database alternative stays open (%s)" % (sg["corroboration"]["chance_of_channel_match"],
                                                                           [x["feature"] for x in sg["supports"]]))
    ne = h["next_experiment"]
    check(ne["abstain"] or ne["choice"]["if_none_match"],
          "a named candidate is still tested against the not-in-database alternative (%s)" % (ne.get("reason") or ne["choice"]["experiment"]))
    # the same rule must NOT name on a tool-observed period without that corroboration
    O2 = lambda v, frm="tool-interval": {"values": v, "from": frm, "evidence": ["x"], "note": None}
    rk = hyp.rank({"payload_bytes": O2([9], "capture"), "bitrate": O2([250000], "tool"), "packet_period_us": O2([3950])})
    check(not rk["named"], "a dump-tool interval alone (no channel corroboration) names nothing (would have named %s)" % [
        x["protocol"] for x in rk["consistent"][:2]])
else:
    print("SKIP real positive: research folder not present (package without the research tree)")
def OB(v, block):
    o = O(v); o["block"] = block; return o
# hypotheses/5 (Grok cfa5d7d): a polynomial-only check match is neutral, and features read off one framing decode are one block
rk = hyp.rank({"bitrate": O([250000]), "framing_family": OB(["XN297"], "framing"), "check": OB(["crc16_0x1021"], "framing"),
               "bind_channels": O([2402])})
check(not rk["named"], "SYNTHETIC polynomial-only XN297 check + bind channel: not named (check neutral without its init)")
rk = hyp.rank({"bitrate": O([250000]), "frame_bytes": OB([13], "framing"), "whitening": OB(["XN297_LFSR_X7_X3_1_SEED_0x71"], "framing"),
               "check": OB(["crc16_0x1021@0xFFFF"], "framing")})
check(not rk["named"], "SYNTHETIC whitening and check from one framing decode, plus coarse features (the ACC-10 pattern): not named "
      "(would have named %s)" % [c["protocol"] for c in rk["consistent"][:2]])
rk = hyp.rank({"bitrate": O([250000]), "framing_family": OB(["XN297"], "framing"), "bind_channels": OB([2402], "bind_channels")})
check(not rk["named"], "SYNTHETIC Q303 values with one comparable block (its source lists both XN297 whitening states, so whitening "
      "is neutral): not named")
syn = {"bitrate": O([1000000]), "framing_family": OB(["XN297"], "framing"), "whitening": OB(["XN297_LFSR_X7_X3_1_SEED_0x71"], "framing"),
       "packet_period_us": OB([6100], "packet_period_us"), "bind_channels": OB([2439], "bind_channels")}
rk = hyp.rank(syn)
check(rk["named"] and "DM002" in rk["leading"], "SYNTHETIC DM002-positive (three independent blocks from DM002's cited source: "
      "decode, period, bind channel): DM002 named among %s" % rk["leading"])
rq = hyp.rank({"bitrate": O([250000]), "bind_channels": OB([2402], "bind_channels"), "channels": O([2402])})
check(all(x["feature"] not in ("channels",) for x in (find(rq, "Q303") or {"supports": []})["supports"]),
      "Q303's single 'constant' channel in the database is not used (extractor artefact; Q303 hops at run time)")

# 6 ------------------------------------------------------------------ everything contradicted
# SYNTHETIC: a chip no database protocol is written for
rk = hyp.rank({"rf_chip": O(["TEST_CHIP_NOT_IN_DATABASE"]), "bitrate": O([250000])})
check(not rk["consistent"] and not rk["named"] and "only remaining explanation" in rk["unknown_alternative"]["statement"],
      "SYNTHETIC observations no database protocol explains: only the not-in-database alternative remains (%d contradicted)" % len(rk["contradicted"]))
ne = hyp.next_experiment(rk)
check(ne["abstain"] and "only the not-in-database alternative" in ne["reason"], "and no experiment is proposed: %s" % ne["reason"])

# 7 ------------------------------------------------------------------ experiments against the alternative
rk = hyp.rank(syn)
ne = hyp.next_experiment(rk)
check(not ne["abstain"] and ne["alternative"].startswith("UNKNOWN") and ne["choice"]["if_none_match"]
      and all("not-in-database" in p["if_observed"] for p in ne["choice"]["predictions"]),
      "named candidates %s: experiment '%s'; each outcome keeps the alternative open; no match leaves %s" % (
          ne["candidates"], ne["choice"]["experiment"], ne["choice"]["if_none_match"]))
one = dict(rk, leading=["Q303"], consistent=[find(rk, "Q303")])
ne1 = hyp.next_experiment(one)
check(ne1["abstain"] and "not-in-database" in ne1["reason"] or not ne1["abstain"] and ne1["choice"]["candidates"] == 1,
      "a single candidate whose source fixes nothing else measurable: %s" % (ne1.get("reason") or ne1["choice"]["experiment"]))
check(all(t.get("reason") for t in ne["considered"] if not t["separates"]), "every experiment not proposed carries its reason")
# 8 ------------------------------------------------------------------ instrument restriction
ne = hyp.next_experiment(rk, feasible={}, instrument="test instrument")
check(ne["abstain"] and "cannot run" in ne["reason"], "an instrument that can run none of them gets none: %s" % ne["reason"])
ne = hyp.next_experiment(rk, feasible={"bind_channels": "energy survey only"}, instrument="survey-only")
check(ne["abstain"] or ne["choice"]["experiment"] == "bind_channels", "proposals are restricted to what the instrument can run")

shutil.rmtree(T, ignore_errors=True)
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
