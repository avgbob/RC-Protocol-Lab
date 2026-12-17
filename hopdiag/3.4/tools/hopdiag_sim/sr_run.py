#!/usr/bin/env python3
"""3.3 retain-one (Mode S, Compl 1) direct-drive simulation.
usage: sr_run.py MODEL IDENT ORDER ROUNDS SEED LOGFILE   (IDENT 0 own 08 00 92, 1 = 92, 2 = B1; ORDER 0 asc, 2 table, 5 desc)"""
import ctypes, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import xsm_run as X
L = X.L
def run(model, ident, order, rounds, seed, log, p_migr=0.0):
    L.sim_init(seed, model, 0.0, 0.95, p_migr, 0.97, 3, 0.0, 0.0, 0.0)
    L.sim_drift(0.0); L.sim_sticks(0); L.sim_logfile(log.encode())
    L.sim_direct(9, ident, rounds, order, 0, 1, 1)
    t = 0
    while t < 60 * 60000:
        L.sim_step(1000, 0, 0, 0, 204, X.BUF, 4096); t += 1000
        if L.sim_state() == 8: break
    L.sim_logclose()
    return L.sim_vpart(9, 0), t / 60000
if __name__ == '__main__':
    a = sys.argv[1:]
    print(run(int(a[0]), int(a[1]), int(a[2]), int(a[3]), int(a[4]), a[5]))
