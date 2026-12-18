#!/usr/bin/env python3
"""Pure-Python XN297 recovery == mpm-v2 frame.c recovery (via xn297_probe.c), on random frames of every mode and
on random noise. MPMV2_DIR must point at the pinned mpm-v2 checkout (frame.c is compiled from it)."""
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "xn297probe"))
import xn297probe as c  # noqa: E402
import xn297_py as p  # noqa: E402

rnd = random.Random(20261218)
n = bad = found = 0
for k in range(4000):
    L = rnd.choice((3, 4, 5))
    enh, scr = rnd.random() < 0.5, rnd.random() < 0.7
    ln = rnd.randrange(0 if enh else 1, 33 if enh else 33)
    if L + ln + 2 > 39:
        ln = 39 - L - 2
    addr = bytes(rnd.getrandbits(8) for _ in range(L))
    air = c.encode(addr, enh, scr, bytes(rnd.getrandbits(8) for _ in range(ln)), pid=rnd.randrange(4))
    air += bytes(rnd.getrandbits(8) for _ in range(rnd.randrange(0, 12)))
    if k % 5 == 0:
        air = bytes(rnd.getrandbits(8) for _ in range(rnd.randrange(8, 48)))      # noise
    a, b = c.probe(air), p.probe(air)
    key = lambda m: (m["addr"], m["enhanced"], m["scramble"], m["payload"])
    n += 1
    found += bool(a)
    if sorted(map(key, a)) != sorted(map(key, b)):
        bad += 1
        if bad < 5:
            print("DIFF", air.hex(), a, b)
print("cases %d, with frames %d, differences %d" % (n, found, bad))
sys.exit(1 if bad else 0)
