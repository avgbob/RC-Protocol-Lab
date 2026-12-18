#!/usr/bin/env python3
"""Regression tests reproducing, on REAL hardware logs, every failure found in the first blind hardware campaign
(frozen run BLIND_20261218_120011), and checking the generic corrections. Fixtures:
  tests/fixtures/hw_blind_20261218_120011/      verbatim acquisitions + blind_result.json + FREEZE.txt of the run
  tests/fixtures/manual_auto_scan_01_subset/    verbatim windows of the manual capture series (read after the freeze)
Expected values below come from those logs; nothing here is used by the engine."""
import hashlib
import json
import os
import sys

H = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(H, ".."), os.path.join(H, "..", "blindrf"), os.path.join(H, "..", "instruments")]
import analysis as an  # noqa: E402
import session as bs  # noqa: E402
import staged as sg  # noqa: E402

FX = os.path.join(H, "..", "..", "tests", "fixtures", "hw_blind_20261218_120011")
MX = os.path.join(H, "..", "..", "tests", "fixtures", "manual_auto_scan_01_subset")
fails = 0


def check(ok, what):
    global fails
    print("ok  " if ok else "FAIL", what)
    fails += not ok


def acq(aid):
    return open(os.path.join(FX, "acquisitions", aid + ".txt")).read().splitlines()


def manual(name):
    """transcript lines '<ts> <ns> < @raw ...' -> bench lines"""
    out = []
    for l in open(os.path.join(MX, name + ".log")).read().splitlines():
        p = l.split(" ", 3)
        if len(p) == 4 and p[2] == "<":
            out.append(p[3])
    return out


R = json.load(open(os.path.join(FX, "blind_result.json")))
B1 = R["states"]["B1_tx_only"]["stages"]
B3 = R["states"]["B3_link"]["stages"]

# 0. the fixture copies match the frozen run's hashes
fz = {l.split("  ", 1)[1]: l.split()[0] for l in open(os.path.join(FX, "FREEZE.txt")).read().splitlines()[3:] if l.strip()}
okh = all(hashlib.sha256(open(os.path.join(FX, p), "rb").read()).hexdigest() == fz[p]
          for p in ["blind_result.json"] + ["acquisitions/" + f for f in os.listdir(os.path.join(FX, "acquisitions"))])
check(okh, "fixtures are byte-identical to the frozen run (FREEZE.txt hashes)")

# 1. startup discovery never tried 250 kbit/s: the prior used a median over all candidates (noise) and was hard zero
old_median = B1["S2_traces"]["burst_us_median_all"]
nbytes_250k = old_median * 250000 / 8e6
check(old_median < 100 and nbytes_250k < 3, "REPRODUCED: B1 airtime basis %s us (median over candidates) -> %.1f bytes at "
      "250k, below the old hard cut of 3 bytes" % (old_median, nbytes_250k))
check(B1["S4_phy_search"]["prior"]["250k"] == 0.0, "REPRODUCED: frozen B1 prior for 250k was exactly 0")
# corrected: classes of the strongest channel, from the verbatim trace of that channel
bursts = bs.parse_bursts(acq("A003"))                                         # B1 trace of the strongest channel
cls = bs.length_classes([b[1] for b in bursts])
pri = bs.airtime_prior(cls, B1["S3_bandwidth"]["width_10db_mhz"])
check(cls and cls[0]["length_us"] > 1000, "strongest channel's dominant burst class %.0f us (credible bursts only)" % cls[0]["length_us"])
top2 = sorted(pri, key=lambda k: -pri[k])[:2]
check("250k" in top2 and pri["250k"] >= 0.25 * max(pri.values()),
      "corrected prior keeps 250k among the two most likely rates: %s" % {k: round(v, 3) for k, v in pri.items()})
check(min(bs.airtime_prior(86).values()) > 0, "no rate ever gets a zero prior (floor)")
# planner going quiet is not the end: coverage sweep still reaches every untested rate
pl = bs.RatePlanner({r["id"]: (1.0 if r["id"] in ("1M", "500k", "2M") else 0.0) for r in bs.RATES})
for t, pos in ((("pre16", "500k"), False), (("pre16", "1M"), False), (("pre8", "500k"), False), (("pre8", "1M"), False)):
    pl.observe(t, pos)
pl.refused(("pre8", "2M"), "radio init")
seen = set()
while True:
    c = pl.choose() or pl.coverage_next()
    if not c or c["test"] in seen:
        break
    seen.add(c["test"])
    pl.observe(c["test"], False)
check(("pre8", "250k") in seen, "coverage sweep tests pre8 at 250k even with a zero-prior start (tests: %d)" % len(seen))

# 2. channel confirmation: random spikes were 'confirmed' as transmitter channels
noise_ch = {"A004": 56, "A005": 8, "A006": 61, "A007": 39, "A009": 66, "A010": 25}
nconf = 0
for a, ch in noise_ch.items():
    c2 = bs.length_classes([b[1] for b in bs.parse_bursts(acq(a))])
    nconf += bool(c2 and c2[0]["share"] >= 0.25 and c2[0]["count"] >= 3 and c2[0]["length_us"] >= bs.MIN_BURST_US
                  and len([b for b in bs.parse_bursts(acq(a)) if b[1] >= bs.MIN_BURST_US]) >= 3 and c2[0]["length_us"] > 200)
check(len(B1["S2_traces"]["confirmed"]) == 9, "REPRODUCED: frozen B1 confirmed 9 channels")
print("     noise-channel dominant classes:", {ch: (bs.length_classes([b[1] for b in bs.parse_bursts(acq(a))]) or [{}])[0]
                                              for a, ch in noise_ch.items()})

# 3. alignment reference: the 3-capture cluster became the reference and 399 frames were set aside
st = an.structure(an.parse_raw(acq("A036")))
counts = [a["count"] for a in st["alignments"]]
check(st["alignments"][0]["count"] == max(counts) and len(st["members"]) >= 400,
      "reference alignment is the largest cluster (%d members; alignments %s)" % (len(st["members"]), counts))
fz_s5 = B3["S5_framing"]
check(fz_s5["alignments"][0]["count"] < 10, "REPRODUCED: frozen reference alignment had %d members" % fz_s5["alignments"][0]["count"])

# 4. guided: frames changed in every step but the frozen analysis saw nothing
key = an.to_bits(bytes.fromhex(st["alignments"][0]["key_hex"]))
steps = ["A042", "A043", "A044", "A045", "A046", "A047", "A048", "A049", "A050", "A051", "A052", "A053"]
vec = {a: [c["_bits"][c["_start"]:] for c in an.align_family(an.parse_raw(acq(a)), key)] for a in steps}
frozen_steps = {x["step"]: x for x in R["states"]["B4_guided"]["steps"]}
check(all(not (x.get("bits") or {}).get("new_in_this_step") for x in frozen_steps.values() if "bits" in x),
      "REPRODUCED: frozen guided analysis reported no change in any step")
check(min(len(v) for v in vec.values()) > 500, "guided family frames per step now %d..%d (frozen: 2..9)" % (
    min(len(v) for v in vec.values()), max(len(v) for v in vec.values())))
from collections import Counter  # noqa: E402
dom = {a: Counter(tuple(x[:88]) for x in v).most_common(1)[0][0] for a, v in vec.items()}
agree = 0
for a in steps[1:]:
    expect_change = dom[a] != dom["A042"]
    got = sg.StagedValidation._bit_changes(vec["A042"], vec[a], None)
    agree += (bool(got["changed_bit_ranges"]) == expect_change)
check(agree == len(steps) - 1, "consensus bit changes agree with the exact dominant contents in %d/%d steps" % (agree, len(steps) - 1))

# 5. '42 constant bits of about 36 on air'
check("42 constant bits of about 36" in fz_s5["label"], "REPRODUCED: frozen label '%s...'" % fz_s5["label"][:70])
c52 = bs.length_classes([b[1] for b in bs.parse_bursts(acq("A023"))])
fe = bs.frame_estimate(c52, B3["S2_traces"]["burst_us_median_all"], 250000, 41, 8 * 12)
check(fe["verdict"] in ("capture_too_short", "inconsistent") and fe["estimated_frame_bits_from_airtime"] > 200,
      "corrected: frame ~%d bits from the %s us class; verdict '%s' (not 'identical')" % (
          fe["estimated_frame_bits_from_airtime"], fe["airtime_basis"]["burst_class_us"], fe["verdict"]))

# 6. repeat period 3436.95 us vs ~5000 us
check(abs(B3["S7_timing"]["repeat_period_decoded"]["period_us"] - 3436.95) < 0.1, "REPRODUCED: frozen period 3436.95 us")
fam = an.align_family(an.parse_raw(acq("A040")), key)
pe = an.period_estimate([c["t"] for c in fam])
check(pe and 4900 < pe["period_us"] < 5100, "corrected repeat period %.1f us (typical start interval, not minimum)" % (
    pe["period_us"] if pe else -1))
longest = max(c["length_us"] for c in c52 if c["share"] >= 0.1)
caps40 = an.parse_raw(acq("A040"))
fam_ids = {id(c) for c in caps40} & set()
famt = [c["t"] for c in fam]
other_t = [c["t"] for c in caps40 if "data" in c and c["data"][:2] != bytes.fromhex(st["alignments"][0]["key_hex"])[:2]
           and c.get("rssi", -127) > -45]
fs = an.fragment_share(famt, other_t, longest)
check(fs is not None and fs > 0.8, "the strong 'second family' starts inside the family's %.0f us packets (%.0f %%): "
      "intra-packet re-sync, not another emitter" % (longest, 100 * (fs or 0)))

# 7. channel 63 vs 52
def info(aid):
    f = an.drop_fragments(an.align_family(an.parse_raw(acq(aid)), key), 1100)
    rs = sorted(c["rssi"] for c in f)
    return {"family_rssi_median": rs[len(rs) // 2], "_consensus": bs.consensus_hex([c["_bits"][c["_start"]:] for c in f]),
            "n": len(f)}
i52, i63 = info("A040"), info("A041")
sus = bs.off_channel_duplicates({52: i52, 63: i63}, [52, 63])
check(63 in sus and sus[63]["db_weaker"] >= 15 and sus[63]["conclusion"].startswith("UNRESOLVED"), "ch 63: identical content, %d dB weaker -> %s" % (
    i52["family_rssi_median"] - i63["family_rssi_median"], (sus.get(63) or {}).get("conclusion")))

# 8. synchronisation-word discovery from the recurring prefix (8..32 bits), on frozen and manual captures
cands = an.sync_candidates(st["constant_prefix"])
best = an.choose_bench_sync(cands)
check(len(cands) == 25 and best and best["bits"] == 32 and best["unique_in_prefix"],
      "derived %d candidates (8..32 bits); chosen %d-bit %s" % (len(cands), best["bits"], best["hex_left_aligned"]))
sc = an.score_sync(an.parse_raw(acq("A036")), best["pattern_bits"], "10101010")
check(sc["share"] > 0.5 and len(sc["offsets"]) <= 2, "offline: chosen word in %.0f %% of captures at one offset %s" % (
    100 * sc["share"], sc["offsets"]))
mcaps = an.parse_raw(manual("startup_ch50_sync_aa55"))
mst = an.structure(mcaps)
mbest = an.choose_bench_sync(an.sync_candidates(mst["constant_prefix"])) if mst["structured"] else None
check(mst["structured"] and mbest and mbest["bits"] == 32, "manual startup window: structure and a derived 32-bit word (%s)" %
      (mbest or {}).get("hex_left_aligned"))
anc = an.structure(an.parse_raw(manual("ch52_sync_cfcfcfcf")), anchored=True)
check(anc["structured"] and anc["captures"] > 2000, "anchored structure on captures after a long sync (%d)" % anc["captures"])

# 9. unsupported configurations are not retried
class FakeB:
    def __init__(self):
        import queue
        self.events = queue.Queue()


class FakeInst:
    id, info = "fake", {}

    def __init__(self):
        self.b, self.calls = FakeB(), []

    def cmd(self, l):
        self.calls.append(l)
        if l.startswith("preset nrf2mble"):
            raise RuntimeError("COM7: 'preset nrf2mble' -> radio init status=0x0002")
        return "ok"

    def mark(self, t):
        pass

    def events(self, s):
        return iter(())


fi = FakeInst()
sess = bs.BlindSession([fi], lambda t: "", lambda r: None)
import time  # noqa: E402
sess.t0 = time.monotonic()
sess.r["stages"]["S2_traces"] = {"burst_us_p90_all": 300}
r1, _, _ = sess.run_test(("pre16", "2M"), 52, 300, 50)
n1 = fi.calls.count("preset nrf2mble")
r2, _, _ = sess.run_test(("pre8", "2M"), 52, 300, 50)
check(r1["device"] == "device_error" and r2["device"] == "skipped_known_refusal" and fi.calls.count("preset nrf2mble") == n1,
      "a refused PHY setting is not retried (second test: %s)" % r2["device"])

# 10. adaptive control layouts
lay = sg.LAYOUTS
check({"two_channel_aircraft", "car", "boat", "tank_dual_stick"} <= set(lay), "layouts available: %s" % sorted(lay))
names = [n for n, _ in sg.build_steps(lay["car"])]
check("m_throttle_a_steering_b" in names, "two centred controls get a combined matrix (car)")
same = [[0, 1] * 20] * 10
check(not sg.StagedValidation._bit_changes(same, same, same)["changed_bit_ranges"], "no-change step detected (adaptive skip)")

print("FAILURES:", fails)
sys.exit(1 if fails else 0)
