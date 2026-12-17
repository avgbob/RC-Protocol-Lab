#!/usr/bin/env python3
"""Direct-drive simulation of the receiver-interrogation modes (X, S, M) of the F35 diagnostic core, without the radio
script (the radio path is covered by sim_run.py). Each run configures the core directly, lets it run autonomously to
its verdict, and optionally writes the machine-readable log for the analyzer cross-check.
usage: xsm_run.py MODE MODEL EFFECT SEEDS [ROUNDS] [IDENT] [LOGDIR]
  MODE X|S|M, IDENT 12 = both stock identities (default), 1 = 08 00 92, 2 = 08 00 B1"""
import ctypes, os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
L = ctypes.CDLL(os.path.join(HERE, "libhdsim.so"))
L.sim_init.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double,
                       ctypes.c_int, ctypes.c_double, ctypes.c_double, ctypes.c_double]
L.sim_step.argtypes = [ctypes.c_int, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint16,
                       ctypes.POINTER(ctypes.c_uint32), ctypes.c_int]
L.sim_logfile.argtypes = [ctypes.c_char_p]
MODE = {"X": 8, "S": 9, "M": 10, "P": 11}
PART = {"X": 8, "S": 9, "M": 10, "P": 11}
VN = {11: "P_DIFFERENCES", 12: "P_ALL_EQUIVALENT", 13: "P_INCONCLUSIVE", 14: "P_INVALID", 15: "X_RESPONSIVE", 16: "X_NONE", 17: "X_INCONCLUSIVE", 18: "X_INVALID",
      19: "M_FACTORY_CONSISTENT", 20: "M_CONTRADICTS_FACTORY", 21: "M_GENERIC", 22: "M_NO_SIGNAL", 23: "M_INCONCLUSIVE",
      24: "M_INVALID", 25: "M_DIR_ASC", 26: "M_DIR_DESC",
      27: "S_IDENTITY_DEPENDENT", 28: "S_GENERIC", 29: "S_EQUIVALENT", 30: "S_INCONCLUSIVE", 31: "S_INVALID", 0: "NONE"}
BUF = (ctypes.c_uint32 * 4096)()
NEUTRAL = 1024   # CH14..16 centre: no command levels decoded (level 8 needs 3 stable samples of a new sequence, never)

L.sim_drift.argtypes = [ctypes.c_double]
DRIFT = float(os.environ.get("DRIFT", 0.016))          # between-window drift SD of the reply probability (per 1000 slots), as in the Dec 14 archive

def run(mode, model, effect, seed, rounds, ident=12, log=None, p_ovr=0.0, p_txto=0.0, p_migr=0.0, max_min=240):
    L.sim_init(seed, model, effect, 0.81, p_migr, 0.97, 60, p_ovr, p_txto, 0.0)
    L.sim_drift(DRIFT)
    L.sim_sticks(int(os.environ.get("WIGGLE", 0)))
    if log: L.sim_logfile(log.encode())
    L.sim_direct(MODE[mode], ident if mode != "P" or ident != 12 else 0, rounds, 2, 0, int(os.environ.get("COMP", 0)), 1)
    t = 0
    while t < max_min * 60000:
        L.sim_step(1000, 0, 0, 0, 204, BUF, 4096)
        t += 1000
        if L.sim_state() == 8 and L.sim_vpart(PART[mode], 0):   # S_DONE with the mode verdict
            break
    if log: L.sim_logclose()
    return L.sim_vpart(PART[mode], 0), L.sim_vpart(PART[mode], 1), t / 60000

if __name__ == "__main__":
    mode, model, eff, seeds = sys.argv[1], int(sys.argv[2]), float(sys.argv[3]), int(sys.argv[4])
    rounds = int(sys.argv[5]) if len(sys.argv) > 5 else {"X": 4, "S": 8, "M": 3, "P": 10}[mode]
    ident = int(sys.argv[6]) if len(sys.argv) > 6 else 12
    logdir = sys.argv[7] if len(sys.argv) > 7 else None
    hist, t0, mins = {}, time.time(), []
    for sd in range(int(os.environ.get("SEED0", 0)), int(os.environ.get("SEED0", 0)) + seeds):
        log = os.path.join(logdir, f"{mode}_{model}_{sd}.log") if logdir else None
        v, f, m = run(mode, model, eff, 2000 + sd, rounds, ident, log)
        hist[VN.get(v, v)] = hist.get(VN.get(v, v), 0) + 1; mins.append(m)
    print(f"mode {mode} model {model} effect {eff} rounds {rounds} ident {ident} drift {DRIFT}: {hist}  "
          f"(simulated session {sum(mins)/len(mins):.1f} min)")
