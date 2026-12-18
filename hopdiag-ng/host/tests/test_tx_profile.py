#!/usr/bin/env python3
"""Stage 2: the experimental profile, through the generic primitives, reproduces the bind and operational vectors
byte-for-byte from profile DATA; timing parameters are independent; the advertised table is independent of the
operational schedule; the throttle interlock holds; unresolved items are carried in the profile."""
import json
import os
import sys

H = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(H, "..")]
from encoding.profile import Profile, default_profile_path  # noqa: E402

V = {v["name"]: v for v in json.load(open(os.path.join(H, "..", "..", "tests", "fixtures", "encoding_vectors",
                                                   "implementation_test_vectors.json")))["test_vectors"]}
fails = 0


def check(ok, what):
    global fails
    print("ok  " if ok else "FAIL", what)
    fails += not ok


pr = Profile.load(default_profile_path())
for kind, vec in (("bind_unpaired", "bind_beacon_unpaired_ch50"), ("bind_paired", "bind_beacon_paired_ch50")):
    f = pr.frame(kind)
    check(f["on_air"].hex().upper() == V[vec]["full_on_air_36b_hex"], "%s from profile data == vector %s (36 B on air)" % (kind, vec))
cases = {"op_neutral_baseline_ch52": {"throttle": 0, "steering": 128},
         "op_neutral_t0_ch52": {"throttle": 1, "steering": 128},
         "op_thr_half_center_ch52": {"throttle": 123, "steering": 128},
         "op_thr_full_left_ch52": {"throttle": 253, "steering": 15},
         "op_thr_full_right_ch52": {"throttle": 253, "steering": 243}}
for vec, ctl in cases.items():
    f = pr.frame("operational", ctl, init_window=True)
    check(f["on_air"].hex().upper() == V[vec]["full_on_air_36b_hex"], "operational %s == vector %s" % (ctl, vec))
# interlock: outside an INIT window the throttle is forced to rest whatever is requested
f = pr.frame("operational", {"throttle": 253, "steering": 15}, init_window=False)
check(f["plaintext"][5] == 0 and f["plaintext"][8] == 15, "interlock: throttle forced to rest outside INIT window, steering passes")
f = pr.frame("operational", {"throttle": 999, "steering": -5}, init_window=True)
check(f["plaintext"][5] == 255 and f["plaintext"][8] == 12, "control values clamped to the profile's endpoints")
# schedule: independent period / duplicates / spacing; fixed channel by default
fr = pr.frame("operational")
s = pr.schedule("operational", 50_000, lambda k: fr)
t = [x[0] for x in s]
check({x[1] for x in s} == {52}, "default operational schedule: fixed channel %s (no hopping assumed)" % {x[1] for x in s})
check(abs((t[2] - t[0]) - 5003) < 1e-6 and abs((t[1] - t[0]) - 1312) < 1e-6, "baseline 5003 us period, 1312 us duplicate spacing")
pr.raw["schedule"]["operational"].update(period_us=5450, duplicates=1)
s2 = pr.schedule("operational", 50_000, lambda k: fr)
check(abs(s2[1][0] - s2[0][0] - 5450) < 1e-6 and len(s2) == 10, "period and duplicate count changed independently")
pr.raw["schedule"]["operational"].update(mode="sequence", channels=[52, 55], period_us=5003, duplicates=2)
s3 = pr.schedule("operational", 20_000, lambda k: fr)
check([x[1] for x in s3][:6] == [52, 52, 55, 55, 52, 52], "explicit operator-supplied sequence honoured")
pr.raw["schedule"]["operational"]["mode"] = "adaptive"
try:
    pr.schedule("operational", 10_000, lambda k: fr)
    check(False, "unknown schedule mode refused")
except ValueError:
    check(True, "speculative / unknown schedule modes refused")
# the advertised table is a payload field, untouched by the operational schedule
pr2 = Profile.load(default_profile_path())
pr2.raw["schedule"]["operational"].update(channels=[40])
check(pr2.frame("bind_unpaired")["plaintext"][5:9] == bytes([52, 55, 77, 81]), "bind payload table independent of the operational channel")
check(len(pr2.unresolved()) >= 5 and any("5450" in u for u in pr2.unresolved()), "unresolved items carried in the profile")
print("FAILURES:", fails)
sys.exit(1 if fails else 0)
