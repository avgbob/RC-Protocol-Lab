#!/usr/bin/env python3
"""HOPDIAG3.4.1 simulator regression and new-feature checks (simulator only; not hardware verification).

  regress341.py LIB OUTDIR            run the scenario set with LIB, write logs and a JSON summary
  regress341.py --compare DIR34 DIR341  compare logs line by line, ignoring the records 3.4.1 adds (F, L), the J status
                                      tail it extends, and version strings

Scenarios cover the existing 3.4 functions: modes X, S (Compl 1, Compl 2 with frozen gaps, advancing blackouts and
probes), P, M, A with the 64 ms reacquisition gap, plus the 3.4.1 checks (row override, wake chunks)."""
import ctypes, json, os, sys

SC = [
    # name, mode, ident, rounds, order, gap, comp, host commands before start
    ('X_refs', 8, 12, 2, 2, 0, 0, []),
    ('S1_92', 9, 1, 3, 2, 0, 1, []),
    ('S2_frozen16', 9, 1, 3, 2, 0, 2, ['TMAP 8 8 8 8', 'SR 0 0 0 16']),
    ('S2_frozen31', 9, 1, 3, 2, 0, 2, ['TMAP 8 8 8 8', 'SR 0 0 0 31']),
    ('S2_frozen33', 9, 1, 3, 2, 0, 2, ['TMAP 8 8 8 8', 'SR 0 0 0 33']),
    ('S2_frozen61', 9, 1, 3, 2, 0, 2, ['TMAP 8 8 8 8', 'SR 0 0 0 61']),
    ('S2_frozen128', 9, 1, 3, 2, 0, 2, ['TMAP 8 8 8 8', 'SR 0 0 0 128']),
    ('S2_adv12', 9, 1, 3, 2, 0, 2, ['TMAP 8 8 8 8', 'SR 12 0 0 0']),
    ('S2_probe3', 9, 1, 3, 2, 0, 2, ['TMAP 2 3 0 1', 'SR 504 0 3 0']),
    ('P_own', 11, 0, 2, 2, 0, 0, []),
    ('M_refs', 10, 12, 1, 2, 0, 0, []),
    ('A_gap64', 1, 1, 2, 2, 2, 0, []),
]


def lib(path):
    L = ctypes.CDLL(path)
    L.sim_init.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double,
                           ctypes.c_int, ctypes.c_double, ctypes.c_double, ctypes.c_double]
    L.sim_step.argtypes = [ctypes.c_int, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint16, ctypes.POINTER(ctypes.c_uint32), ctypes.c_int]
    L.sim_logfile.argtypes = [ctypes.c_char_p]; L.sim_host.argtypes = [ctypes.c_char_p, ctypes.c_int]; L.sim_drift.argtypes = [ctypes.c_double]
    if hasattr(L, 'sim_gapstat'): L.sim_gapstat.restype = ctypes.c_long
    return L


BUF = (ctypes.c_uint32 * 4096)()


def host(L, seq, cmd):
    body = f'{seq} {cmd}'; x = 0
    for c in body: x ^= ord(c)
    line = f'{body}*{x:02X}\n'.encode()
    L.sim_host(line, len(line))
    for _ in range(4): L.sim_step(40, 0, 0, 0, 0, BUF, 4096)


def run(L, name, mode, ident, rounds, order, gap, comp, cmds, outdir, seed=7, model=15):
    L.sim_init(seed, model, 0.0, 0.92, 0.0, 0.97, 3, 0.0, 0.0, 0.0)
    L.sim_drift(0.0); L.sim_sticks(0)
    if hasattr(L, 'sim_gapreset'): L.sim_gapreset()
    L.sim_logfile(os.path.join(outdir, name + '.log').encode())
    for i, c in enumerate(cmds): host(L, 100 + i, c)
    L.sim_direct(mode, ident, rounds, order, gap, comp, 1)
    t = 0
    while t < 90 * 60000:
        L.sim_step(1000, 0, 0, 0, 0, BUF, 4096); t += 1000
        if L.sim_state() == 8: break
    L.sim_logclose()
    r = dict(name=name, state=L.sim_state(), verdict=L.sim_verdict(), trials=L.sim_trials(), minutes=t / 60000)
    if hasattr(L, 'sim_gapstat'):
        r['gap'] = dict(zip(['gaps', 'txto_post_gap', 'txto_other', 'wake_chunks', 'resume_err_max_us', 'lead_min_us', 'lead_max_us', 'seq_advanced'],
                            [L.sim_gapstat(k) for k in range(8)]))
    return r


def filt(path):
    out = []
    for ln in open(path, errors='replace'):
        b = ln.split(',', 1)[0]
        if b in ('F', 'L', 'H'): continue
        if b == 'J': ln = ln.split(',id=')[0]
        if b == 'Z': ln = ln.replace('hopdiag 3.4.1-usb', 'VER').replace('hopdiag 3.4-usb', 'VER')
        f = ln.rsplit('*', 1)[0].split(',')
        out.append(','.join(f[:1] + f[2:]))        # record counter dropped (3.4.1 adds F and L records)
    return out


def main():
    if sys.argv[1] == '--compare':
        a, b = sys.argv[2], sys.argv[3]; res = {}
        for name, *_ in SC:
            la, lb = filt(os.path.join(a, name + '.log')), filt(os.path.join(b, name + '.log'))
            diff = next((i for i, (x, y) in enumerate(zip(la, lb)) if x != y), None)
            res[name] = dict(lines_34=len(la), lines_341=len(lb), identical=(la == lb), first_diff=diff,
                             sample=(la[diff], lb[diff]) if diff is not None else None)
        print(json.dumps(res, indent=1)); return
    L = lib(sys.argv[1]); outdir = sys.argv[2]; os.makedirs(outdir, exist_ok=True)
    rs = [run(L, *s, outdir) for s in SC]
    json.dump(rs, open(os.path.join(outdir, 'summary.json'), 'w'), indent=1)
    for r in rs: print(r)


if __name__ == '__main__':
    main()
