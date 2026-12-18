#!/usr/bin/env python3
"""Regression on Grok's 41-observation channel-confidence corpus (RC-Protocol-Lab 4eb1dee, vendored unmodified,
hash-checked) with HOPDIAG-NG's emitter analysis.

  RAW    observations whose verbatim logs are in the acceptance corpus (CH51 sweep: 7; HOP_CHANNEL_VALIDATION =
         cumulative segments 1-9): decoded from the logs and classified by host/passive/emitters.py, which derives
         every period itself. Grok's labels are compared AFTER classification.
  FEATURE the other 25 (logs not available here): classified from the corpus's level / count features only; the
         corpus's 'rayleigh_r_102_4ms' is NOT used (a statistic at a fixed period is not a general rule).

Pass criteria: no RAW observation contradicted (equal, or 'unresolved' with a stated reason); the derived quantities
of the CH51 recording reproduce (superframe ~109.7 ms with a ~38.8 ms silence, copies gated at a derived ~102.4 ms
period) -- these are regression EXPECTATIONS for this corpus, not classification rules."""
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
sys.path[:0] = [os.path.join(HERE, "..", "passive")]
import corpus as cp  # noqa: E402
import emitters as EM  # noqa: E402
import obs_from_logs as OL  # noqa: E402

GROK = os.path.join(HERE, "..", "third_party", "grok_4eb1dee")
CORPUS_SHA = "6c6493d5b4437b093bd44c18cef45cecf55f6b4f36cb467c08d6976822c3e060"
MAP = {"primary": "true_tx_continuous", "hop_channel": "true_tx_continuous",
       "off_channel_copy": "gated_off_channel_bleedthrough", "empty": "zero_packet_control"}
# the validated configuration (from discovery; vectors elsewhere): rate-1/2 K=3 + 4x4 + PN9 bit-reversed,
# CRC-16/CCITT effective init 0x130F, block after the 24 header bits E7E7E7
CELL = {"coded_bytes": 30, "pn9_bit_reversed": True, "crc_poly": "0x1021", "crc_reflected": False,
        "crc_field": "big", "effective_init": "0x130F", "anchor_bits": "111001111110011111100111"}


def raw_observations():
    man, segs = cp.load_corpus(os.path.join(ROOT, "tests", "acceptance_corpus", "20261218"))
    sweep = [s for s in segs if s.source.startswith("RX_BEACON_0") and s.kind == "rxraw"]
    hop = [s for s in segs if s.source == "HOP_CHANNEL_VALIDATION" and s.kind == "rxraw"]
    ids = {}
    for i, s in enumerate(sweep):
        ids[(s.source, s.index)] = "ch51_sweep_seg%02d_ch%d" % (i + 1, s.config["ch"])
    for i, s in enumerate(hop):
        ids[(s.source, s.index)] = "cum_seg%02d_ch%d" % (i + 1, s.config["ch"])
    return sweep, hop, ids


def classify_raw(segs, ids):
    obs = OL.observations(segs, CELL)
    res = EM.analyse_session([o for o in obs])
    role = {}
    for f in res["families"].values():
        for r in f["roles"]:
            role.setdefault(r["channel"], (r["role"], r.get("why", ""), r.get("gating_period_us")))
    out = {}
    for s, o in zip(segs, obs):
        oid = ids[(s.source, s.index)]
        if not o["frames"]:
            out[oid] = ("empty", "no valid frame (%d raw captures)" % o["raw"], None) if o["raw"] == 0 else \
                ("unresolved", "%d raw captures, none valid: content cannot be attributed" % o["raw"], None)
        else:
            out[oid] = role.get(s.config["ch"], ("unresolved", "family below the frame minimum", None))
    return out, res


def classify_feature(o):
    if o["raw_packets"] == 0:
        return "empty", "no capture"
    if not o["valid_packets"]:
        return "unresolved", "%d raw, none valid" % o["raw_packets"]
    d = o["delta_rssi_from_session_peak_db"]
    if d is not None and d == 0:
        return "primary", "strongest channel of its family in the session"
    if d is not None and d <= -EM.COPY_DB:
        return "off_channel_copy", "%.0f dB below the family's strongest channel" % d
    return "unresolved", "level %s dB: comparable level needs timing evidence (raw arrivals)" % d


def main():
    c = json.load(open(os.path.join(GROK, "validation", "channel_confidence_corpus.json"), encoding="utf-8"))
    h = hashlib.sha256(open(os.path.join(GROK, "validation", "channel_confidence_corpus.json"), "rb").read()).hexdigest()
    assert h == CORPUS_SHA, "vendored corpus altered"
    assert len(c["observations"]) == 41
    sweep, hop, ids = raw_observations()
    raw_sw, res_sw = classify_raw(sweep, ids)
    raw_hop, res_hop = classify_raw(hop, ids)
    raw = {**raw_sw, **raw_hop}
    rows, contra, agree, unres = [], [], 0, 0
    for o in c["observations"]:
        oid, truth = o["observation_id"], o["ground_truth_class"]
        if oid in raw:
            mine, why, g = raw[oid]
            how = "RAW"
        else:
            (mine, why), g, how = classify_feature(o), None, "FEATURE"
        m = MAP.get(mine)
        if m == truth:
            agree += 1
            v = "agree"
        elif mine == "unresolved":
            unres += 1
            v = "unresolved"
        else:
            contra.append(oid)
            v = "CONTRADICTS"
        rows.append({"observation": oid, "basis": how, "grok": truth, "hdng": mine, "verdict": v, "why": why,
                     "derived_gating_period_us": g})
    # derived quantities of the CH51 recording
    fam = [f for f in res_sw["families"].values() if f["primary"] == 51][0]
    wp = fam["windows"]["window_period"]["period_us"]
    sil = fam["windows"]["silent_us_median"]
    gates = [r["gating_period_us"] for r in fam["roles"] if r.get("gating_period_us")]
    checks = {"ch51_superframe_us": round(wp, 1), "ch51_silence_us": sil, "copy_gating_periods_us": gates,
              "superframe_ok": 109300 <= wp <= 110000, "silence_ok": 37500 <= sil <= 40000,
              "gating_ok": bool(gates) and all(101900 <= g <= 102900 for g in gates)}
    raw_rows = [r for r in rows if r["basis"] == "RAW"]
    rep = {"corpus": "Grok 4eb1dee channel_confidence_corpus.json (41 observations)", "rows": rows,
           "raw_observations": len(raw_rows), "feature_observations": len(rows) - len(raw_rows),
           "agree": agree, "unresolved": unres, "contradicted": contra, "derived": checks,
           "interpretations": EM.interpretations(res_sw)}
    for r in rows:
        print("%-30s %-7s grok=%-31s hdng=%-17s %-11s %s" % (r["observation"], r["basis"], r["grok"], r["hdng"],
                                                               r["verdict"], r["why"][:90]))
    print("RAW %d / FEATURE %d: agree %d, unresolved %d, contradicted %s" % (len(raw_rows), len(rows) - len(raw_rows),
                                                                             agree, unres, contra))
    print("derived:", checks)
    if "--json" in sys.argv:
        json.dump(rep, open(sys.argv[sys.argv.index("--json") + 1], "w"), indent=1)
    ok = not contra and checks["superframe_ok"] and checks["silence_ok"] and checks["gating_ok"]
    print("PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
