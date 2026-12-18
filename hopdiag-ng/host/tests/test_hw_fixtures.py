#!/usr/bin/env python3
"""Hardware regression fixtures (real captures, sanitized): the protocol-agnostic analysis must reproduce the stored
results exactly; then, separately and only here, the known F35 protocol is used as ground truth to validate what the
generic analysis reported (nothing of it is in the analysis code)."""
import json
import os
import sys

H = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(H, "..", "instruments"))
import capture_analysis as ca  # noqa: E402
import f35_observe as fo  # noqa: E402   (ground truth, test only)
from clockmap import f35_key  # noqa: E402

FIX = os.path.join(H, "..", "..", "tests", "fixtures")
fails = 0


def check(c, w):
    global fails
    print(("ok   " if c else "FAIL ") + w)
    fails += not c


d = os.path.join(FIX, "sonoff_f35_stock_flight_ch27_20261218")
text = open(os.path.join(d, "capture_sanitized.txt"), newline="").read()
meta = json.load(open(os.path.join(d, "META.json")))
exp = json.load(open(os.path.join(d, "EXPECTED.json")))
import hashlib  # noqa: E402
check(hashlib.sha256(text.encode()).hexdigest() == meta["sanitized_sha256"], "fixture bytes unchanged (SHA-256)")
r = ca.analyse(text)
check(r["counts"] == exp["counts"], "1/2 record parsing and CRC split reproduce: %s" % r["counts"])
got_cls = {str(L): {k: v[k] for k in ("count", "distinct_payloads", "constant_positions", "values_per_position")}
           for L, v in r["classes"]["by_length"].items()}
exp_cls = {L: {k: v[k] for k in ("count", "distinct_payloads", "constant_positions", "values_per_position")}
           for L, v in exp["classes"].items()}
check(got_cls == exp_cls, "3/4 frame classes and per-byte variability reproduce")
check(abs(r["slots"]["slot_period_us"] - exp["slots"]["slot_period_us"]) < 1e-6 and
      r["slots"]["observation_pattern"] == exp["slots"]["observation_pattern"], "5 slot period and missed observations reproduce")
check(r["responses"] == exp["responses"], "response detection reproduces")
check(r["counts"]["malformed"] == 1, "the merged terminal line is isolated as malformed, never used")
check(not r["completion"]["complete"] and not [c for c in r["completion"]["criteria"] if c["check"].startswith("instrument")][0]["pass"],
      "9 completion correctly refused: the transcript has no instrument counters (tx, overruns)")
import re  # noqa: E402
check(not re.search(r"Users\\(?!<user>)", text) and "Users\\<user>" in text, "10 privacy: user name removed, bench lines unchanged")

# ---- ground truth (F35, known protocol) applied to what the generic analysis found
addr, hops = fo.flight_from_identity(0x08, 0x00, 0xB1)            # TX2 identity of the earlier bind captures
recs = [x for x in ca.parse(text) if x.valid and len(x.data) == 9]
keys = [f35_key(x.data, 27, hops) for x in recs]
check(27 in hops and all(k is not None and (k >> 1) & 3 == hops.index(27) for k in keys),
      "every 9-byte packet decodes to a packet counter whose hop index is channel 27's (%d of %s)" % (hops.index(27), hops))
pairs = sum(1 for a, b in zip(recs, recs[1:]) if 3900 < b.t_us - a.t_us < 4100)
seq_ok = sum(1 for a, b in zip(recs, recs[1:]) if 3900 < b.t_us - a.t_us < 4100 and f35_key(b.data, 27, hops) == f35_key(a.data, 27, hops) + 1)
check(pairs > 2000 and seq_ok == pairs, "the two packets of each dwell carry consecutive counters (%d pairs)" % pairs)
check({x.data[5] for x in recs} <= {0x10, 0x14, 0x18} and {x.data[7] for x in recs} == {0x10} and {x.data[8] for x in recs} == {0x42},
      "byte 5 in {10,14,18}, bytes 7-8 = 10 42: the stock layout matches the V13 packet builder's")
check(addr.hex() == "550800b1fd", "ground-truth flight address for identity 08 00 B1 = 55 08 00 B1 FD (the operator's setting)")
ail = {}
for x in recs:
    ail.setdefault(x.data[5], []).append(x.data[4])
check(sorted(ail) == [0x10, 0x14, 0x18] and all(min(v) == 0x01 and max(v) == 0xFF and 0x7F in v for v in ail.values()),
      "aileron (byte 4, TREA) spans 0x01..0xFF with centre 0x7F in all three flight-mode values")

bind = os.path.join(FIX, "sonoff_f35_stock_bind_ch28_20261218")
bm = json.load(open(os.path.join(bind, "META.json")))
if os.path.exists(os.path.join(bind, "capture_sanitized.txt")):
    rb = ca.analyse(open(os.path.join(bind, "capture_sanitized.txt"), newline="").read())
    check(rb["counts"]["crc_valid"] == 997 and rb["counts"]["crc_invalid"] == 5, "bind fixture: 997 valid / 5 invalid")
    check(rb["fields"]["constant_positions"] == list(range(8)), "bind fixture: identity candidates from valid packets only")
else:
    print("skip bind fixture: %s" % bm["status"])
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
