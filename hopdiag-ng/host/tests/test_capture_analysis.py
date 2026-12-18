#!/usr/bin/env python3
"""Tests of capture_analysis on a SYNTHETIC capture (generated here, labelled synthetic) shaped like a bind beacon:
one repeated payload, a fixed period, one missed packet, CRC-invalid packets of which two differ in otherwise
constant bytes. Payload bytes are arbitrary test values: the analysis must not depend on them.
When the real hardware capture is in tests/fixtures/, test_hw_fixture.py checks it the same way."""
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "instruments"))
import capture_analysis as ca  # noqa: E402

fails = 0


def check(c, w):
    global fails
    print(("ok   " if c else "FAIL ") + w)
    fails += not c


rnd = random.Random(1)
P = bytes.fromhex("5a01020304a1b2c3")        # arbitrary, not a real protocol's payload
lines = ["PS C:\\Users\\someone\\bench> python mpm_bench.py -p COM7 shell", "> info",
         "@ok bench=1 sniffer=13 dev=cc2652p", "@ok rx len=9 sync=12345678 syncthr=0x1f var=2"]
t = 4_294_000_000                             # crosses the 32-bit wrap
n_valid = 0
for k in range(1003):
    t = (t + 12000 + int(rnd.gauss(0, 1.5))) % (1 << 32)
    if k == 500:
        continue                              # one missed packet
    if k in (100, 300, 700, 800, 900):
        bad = bytearray(P)
        if k in (100, 300):
            bad[5] ^= 0x40                    # apparent identity change, CRC invalid
        else:
            bad[1] ^= 0x01
        lines.append("@rx %d 28 %s crc=bad rssi=-61 foff=3" % (t, bad.hex()))
        continue
    lines.append("@rx %d 28 %s crc=ok rssi=%d foff=%d" % (t, P.hex(), -40 + rnd.randint(-3, 3), 12 + rnd.randint(-2, 2)))
    n_valid += 1
lines.append("@ok stop tx=0 rx=1002 err=5 ok=997 nok=5 buf_full=0")
text = "\n".join(lines) + "\n"
r = ca.analyse(text, {"prior_knowledge": {"framing": "test", "address": "supplied", "channel": 28}})

check(r["counts"]["crc_valid"] == n_valid == 997 and r["counts"]["crc_invalid"] == 5, "1. parse: 997 valid, 5 invalid")
check(r["counts"]["other_lines"] == 2, "1. parse: terminal lines kept as notes, not packets")
check(r["clusters"][0]["payload"] == P.hex() and r["clusters"][0]["count"] == 997 and len(r["clusters"]) == 1,
      "3. clustering: one cluster of valid packets (invalid ones not clustered)")
check(r["repeats"]["all_identical"] and r["repeats"]["longest_run"] == 997, "4. repeated-packet detection")
p = r["period"]
check(abs(p["median_us"] - 12000) < 3 and p["missed_total"] == 1 and p["received_invalid_in_gaps"] == 5,
      "5. period ~12000 us across the 32-bit wrap: 1 missed, 5 expected slots held CRC-invalid packets")
check(p["sd_single_us"] is not None and p["sd_single_us"] < 3, "5. single-interval SD %.2f us" % p["sd_single_us"])
f = r["fields"]
check(f["constant_positions"] == list(range(8)), "6. all 8 bytes constant in the valid evidence")
items = r["invalid_contradictions"]["items"]
check(r["invalid_contradictions"]["count"] == 5 and sum(i["differs_at"] == [5] for i in items) == 2
      and f["constant_values"][5] == P[5], "6. CRC-invalid packets contradicting constants listed (2 at byte 5), candidates unchanged")
check(r["rssi_dbm"]["n"] == 997 and -43 <= r["rssi_dbm"]["median"] <= -37 and r["foff_khz"]["median"] in range(10, 15),
      "7. RSSI and frequency-offset statistics over valid packets")
check(len(r["input_sha256"]) == 64 and r["lines"] == len(lines), "8. raw input hashed, every line accounted for")
check(r["completion"]["complete"], "9. completion criteria met (valid count, invalid share, SD, missed, tx=0, no reset)")
r2 = ca.analyse(text.replace("tx=0", "tx=3"))
check(not r2["completion"]["complete"], "9. an instrument that transmitted fails completion")
r3 = ca.analyse("\n".join(lines[:60]))
check(not r3["completion"]["complete"], "9. too few packets fails completion")
s, k = ca.sanitize(text, ["someone"])
check("someone" not in s and k >= 1 and "@rx" in s and s.count("@rx") == text.count("@rx"),
      "10. privacy: user path removed, bench lines byte-identical")
check(all(x in s for x in [l for l in lines if l.startswith("@rx")][:50]), "10. bench lines unchanged by sanitize")
check("prior" in r["prior_note"].lower() or "supplied" in r["prior_note"], "prior knowledge reported as supplied")
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
