#!/usr/bin/env python3
"""Detection rates of the diagnostic's pre-registered verdicts under simulated receivers (default 12 rounds), with
between-window drift of the reply probability (SD 0.016 per 1000 slots, as in the Dec 14 archive), through the radio script.
usage: power.py MODE MODEL EFFECT SEEDS [ROUNDS] [DRIFT_SD]"""
import sys, time
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sim_run as S
mode, model, eff, seeds = sys.argv[1], int(sys.argv[2]), float(sys.argv[3]), int(sys.argv[4])
rounds = int(sys.argv[5]) if len(sys.argv) > 5 else 12
drift = float(sys.argv[6]) if len(sys.argv) > 6 else 0.016
S.LIB.sim_drift.argtypes = [S.ctypes.c_double]
hist = {}
t0 = time.time()
for sd in range(seeds):
    r = S.Radio(seed=1000 + sd, model=model, effect=eff)
    S.LIB.sim_drift(drift)
    S.run_session(r, mode, rounds, max_min=120)
    v = S.VNAME[S.LIB.sim_verdict()]
    hist[v] = hist.get(v, 0) + 1
print(f"mode {mode} model {model} effect {eff*100:.0f} pp rounds {rounds} drift {drift}: {hist}")
