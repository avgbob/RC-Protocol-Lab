#!/usr/bin/env python3
"""Stage 4: the receive-only OTA checker, validated on REAL frames from the owner's stock transmitter (CH52 dwell of
the sealed HOP_CHANNEL_VALIDATION log) and on synthetic frames generated from the profile. Nothing transmits."""
import os
import sys

H = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(H, ".."), os.path.join(H, "..", "blindrf")]
from encoding.profile import Profile, default_profile_path  # noqa: E402
from encoding import verify_ota as V  # noqa: E402
import analysis as an  # noqa: E402

FX = os.path.join(H, "..", "..", "tests", "fixtures", "ota_checker", "stock_tx_ch52_dwell.log")
fails = 0


def check(ok, what):
    global fails
    print("ok  " if ok else "FAIL", what)
    fails += not ok


pr = Profile.load(default_profile_path())
r = V.verify(FX, pr, [{"throttle": t, "steering": 128} for t in range(4)])
check(r["decoded"] > 1000 and not r["valid_but_unexpected"], "real stock-TX frames: %d decoded, all match profile frames" % r["decoded"])
tm = r["timing"][52]
check(abs(tm["period_us"] - 5003) <= 60, "real period %.1f +- %.1f us within tolerance of the profile's 5003 us" % (
    tm["period_us"], tm["period_se_us"]))
check(isinstance(r["pass"]["duplicate_spacing_within_tol"], str) and "NOT OBSERVABLE" in r["pass"]["duplicate_spacing_within_tol"],
      "duplicate spacing reported NOT OBSERVABLE with 40-byte captures (not a failure)")
check(r["verdict"].startswith("PASS"), "verdict: %s" % r["verdict"])
# a frame the profile does not produce is reported, not silently accepted
r2 = V.verify(FX, pr, [{"throttle": 0, "steering": 128}])
check(r2["verdict"].startswith("FAIL") and r2["valid_but_unexpected"], "unexpected valid frames make the check FAIL")
# synthetic: frames generated from the profile, captured with a short capture length -> duplicates observable
import tempfile  # noqa: E402
n = V.min_capture_bytes(pr, "e7e7e7e7")
fr = pr.frame("operational", {"throttle": 0, "steering": 128})
sched = pr.schedule("operational", 300_000, lambda k: fr)
lines = ["2026-12-18T00:00:00Z 0 > sync e7e7e7e7", "2026-12-18T00:00:00Z 0 > ch 52", "2026-12-18T00:00:00Z 0 > rxraw %d 70" % n]
air = an.to_bits(fr["on_air"])
start = 8 + 32                     # after preamble and the 4 address bytes matched by the sync
cap = air[start:start + 8 * n]
cap += [0] * (8 * n - len(cap))
hexs = bytes(int("".join(map(str, cap[i:i + 8])), 2) for i in range(0, len(cap), 8)).hex()
for t, ch, _ in sched:
    lines.append("2026-12-18T00:00:00Z 0 < @raw %d %d %s rssi=-40" % (int(t), ch, hexs))
p = tempfile.mktemp(suffix=".log")
open(p, "w").write("\n".join(lines) + "\n")
r3 = V.verify(p, pr, [{"throttle": 0, "steering": 128}])
check(r3["observability"]["duplicate_observable"], "%d-byte captures (derived from the profile): duplicates observable" % n)
check(r3["verdict"] == "PASS" and abs(r3["timing"][52]["duplicate_spacing_us"] - 1312) <= 1,
      "synthetic profile schedule: period and 1312 us duplicate spacing verified (%s)" % r3["verdict"])
print("FAILURES:", fails)
sys.exit(1 if fails else 0)
