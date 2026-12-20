#!/usr/bin/env python3
"""Regression from the first C1 hardware session (19 Dec 2026): 42 real XN297 receptions of the F35 transmitter alone
(one constant bind payload) must be accepted by the chip-family stage. At 0.4.0 they were rejected for having fewer
than 3 distinct payloads, so the guided collection stopped before the bind step."""
import os
import sys

H = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
for d in ("passive", "blindrf", "xn297probe"):
    sys.path.insert(0, os.path.join(H, d))
import extra_stages as X  # noqa: E402

FIX = os.path.join(H, "..", "tests", "fixtures", "c1_hw_20261219", "A047_xn297_preamble_ch28.lines")
fails = 0


def check(ok, msg):
    global fails
    print(("PASS " if ok else "FAIL ") + msg)
    fails += not ok


class Eng:
    secs = 4.0

    def __init__(self, lines_for):
        self.findings = [{"id": "energy_tx_on", "label": "INFERRED", "value": {"candidates": [{"channel": 28}]}}]
        self.k, self.phase, self.lines_for, self.n = {}, "tx_on", lines_for, 0

    def set_phase(self, p, prompt, controls=None):
        self.phase = p
        return True

    def acquire(self, q, req, reason):
        self.n += 1
        return "A%03d" % self.n, self.lines_for(req), {"outcome": "completed"}

    def find(self, fid, label, text, value, ev):
        self.findings.append({"id": fid, "label": label, "statement": text, "value": value, "evidence": ev})


real = open(FIX).read().splitlines()
e = Eng(lambda req: real if req["rate"] == 1_000_000 else [])
X.fast_family(e)
F = {f["id"]: f for f in e.findings}
check(F.get("fast_family", {}).get("label") == "MEASURED", "real F35 bind receptions accepted: %s" % F.get("fast_family", {}).get("statement", "")[:160])
fr = F.get("fast_framing", {}).get("value", {})
check(fr.get("scrambled") is True and fr.get("enhanced") is True and fr.get("address_bytes") == 5,
      "framing read from the frames: scrambled, enhanced, 5-byte address (%s)" % {k: fr.get(k) for k in ("address", "payload_bytes")})
# negative: two receptions only, or random data, are not accepted
e2 = Eng(lambda req: real[:2] if req["rate"] == 1_000_000 else [])
X.fast_family(e2)
check({f["id"]: f for f in e2.findings}.get("fast_family", {}).get("label") == "UNRESOLVED", "2 receptions: not accepted")
import random  # noqa: E402
rnd = random.Random(1)
noise = ["@raw %d 28 %s rpd=1" % (1000 + i, bytes(rnd.randrange(256) for _ in range(32)).hex()) for i in range(200)]
e3 = Eng(lambda req: noise)
X.fast_family(e3)
check({f["id"]: f for f in e3.findings}.get("fast_family", {}).get("label") == "UNRESOLVED", "200 random captures: not accepted")
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
