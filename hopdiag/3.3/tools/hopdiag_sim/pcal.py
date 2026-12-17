#!/usr/bin/env python3
"""Null p-value calibration of a mode's final tests: usage pcal.py MODE SEED0 N  (DRIFT env sets the drift SD)."""
import sys, xsm_run as X
X.L.sim_finp.restype = X.ctypes.c_int
mode, n0, n = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
p1s, p2s = [], []
for sd in range(n0, n0 + n):
    X.run(mode, 0, 0.0, 5000 + sd, 8, 12)
    p1s.append(X.L.sim_finp(0) / 10000); p2s.append(X.L.sim_finp(1) / 10000)
for nm, ps in (("p1 flipped", p1s), ("p2 generic", p2s)):
    print(nm, "P(p<.05)=%.3f P(p<.10)=%.3f P(p<.5)=%.3f n=%d" % (sum(p < .05 for p in ps) / len(ps), sum(p < .10 for p in ps) / len(ps), sum(p < .5 for p in ps) / len(ps), len(ps)))
