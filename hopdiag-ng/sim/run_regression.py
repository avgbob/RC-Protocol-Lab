#!/usr/bin/env python3
"""HOPDIAG-NG simulator regression: the production SGF22 driver (compiled unmodified) against the HOPDIAG-NG engine
running compiled profiles loaded at run time, on identical scripted stimuli. Compares the complete event streams:
every radio call in order with its arguments (configuration, addresses, modes, channels, power, payload bytes,
resends), every returned delay (so the timing of each step), and the telemetry state after every callback.

  run_regression.py SGF22_SOURCE OUTDIR

One engine binary runs every profile (no rebuild between protocols). Results: OUTDIR/REGRESSION.md, traces of
failing scenarios, SHA-256 of every trace. Simulation only: nothing here says how a radio or an aircraft behaves.
"""
import hashlib
import os
import random
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SAN = ["-O1", "-g", "-fsanitize=address,undefined", "-fno-sanitize-recover=all", "-Wall", "-Wno-unused-function"]


def sh(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode:
        sys.exit("FAILED: %s\n%s%s" % (" ".join(cmd), r.stdout, r.stderr))
    return r


def main():
    src, out = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
    os.makedirs(out, exist_ok=True)
    b = os.path.join(out, "bin")
    os.makedirs(b, exist_ok=True)
    sh(["g++"] + SAN + ['-DSGF22_SRC="%s"' % src, "-I", HERE, os.path.join(HERE, "oracle_host.cpp"), "-o", b + "/oracle"])
    sh(["g++"] + SAN + ["-DHDNG_HOST", "-DHDNG_TRANSPARENT_TEST", "-I", HERE, os.path.join(HERE, "engine_host.cpp"),
        os.path.join(ROOT, "firmware", "hdng.c"), "-o", b + "/engine"])
    sh(["g++"] + SAN + ["-DHDNG_HOST", "-I", HERE, os.path.join(HERE, "engine_host.cpp"),
        os.path.join(ROOT, "firmware", "hdng.c"), "-o", b + "/engine_gated"])
    prof = {}
    for name, sub in (("f35_v13", 5), ("sgf22_f22", 0), ("sgf22_j20", 2)):
        p = os.path.join(b, name + ".hdp")
        sh([sys.executable, os.path.join(ROOT, "host", "hdprof.py"), "compile",
            os.path.join(ROOT, "profiles", name + ".json"), "-o", p])
        prof[name] = (p, sub)

    rnd = random.Random(20261218)
    s1 = ["00002F6A", "00002F6B", "00002F6C", "00002F6D"]           # S1.0 identities (RX 50..53 on the bench radio)
    ids = s1 + ["%08X" % rnd.getrandbits(32) for _ in range(40)]
    # (profile, bind, n, plane, ack_after, bind_end_at, txfail, consume, what)
    cases = []
    for i in ids:
        cases += [("f35_v13", 1, 2500, 1, 3, -1, 1, 9, "bind, ack after 3 A0, TX completion faults, telemetry"),
                  ("f35_v13", 0, 1500, 1, 0, -1, 1, 7, "no bind (radio already bound)")]
    for i in s1:
        cases += [("f35_v13", 1, 600, 0, 0, 40, 0, 0, "never acknowledged, radio ends bind (End_Bind) -> flight"),
                  ("f35_v13", 1, 600, 1, 5, 9, 0, 0, "acknowledged, radio ends bind during the A1 burst"),
                  ("f35_v13", 1, 300, 0, 0, -1, 1, 0, "acquisition only, no aircraft, TX faults")]
    for name in ("sgf22_f22", "sgf22_j20"):
        for i in ids:
            cases += [(name, 1, 2000, 1, 0, -1, 0, 9, "autobind 50, telemetry replies (good, wrong id, short)"),
                      (name, 1, 400, 0, 0, 20, 0, 0, "radio ends bind early (counter clamped to 2)")]
    rows, fails, n = [], 0, 0
    for k, (name, bind, steps, plane, ack, bend, txf, cons, what) in enumerate(cases):
        i = (ids * 4)[k % len(ids)] if name == "f35_v13" and k < 2 * len(ids) else ids[k % len(ids)]
        p, sub = prof[name]
        args = [str(sub), i, str(bind), str(steps), str(plane), str(ack), str(bend), str(txf), str(cons)]
        o = sh([b + "/oracle"] + args).stdout
        e = sh([b + "/engine", p] + args).stdout
        n += 1
        same = o == e
        ho = hashlib.sha256(o.encode()).hexdigest()[:16]
        if not same:
            fails += 1
            open(os.path.join(out, "FAIL_%03d_oracle.txt" % k), "w").write(o)
            open(os.path.join(out, "FAIL_%03d_engine.txt" % k), "w").write(e)
        rows.append((k, name, i, " ".join(args), len(o.splitlines()), o.count(" TXE ") + o.count(" TX "), ho, same, what))
    # negative controls: deliberately wrong profiles must be detected (the comparison is not vacuous)
    import copy, json
    neg = []
    base = {nm: json.load(open(os.path.join(ROOT, "profiles", nm + ".json"))) for nm in ("f35_v13", "sgf22_f22")}

    def mutant(nm, what, fn):
        pj = copy.deepcopy(base[nm]); fn(pj)
        jp = os.path.join(b, "neg_%d.json" % len(neg)); hp = jp[:-5] + ".hdp"
        json.dump(pj, open(jp, "w"))
        sh([sys.executable, os.path.join(ROOT, "host", "hdprof.py"), "compile", jp, "-o", hp])
        sub = prof[nm][1]
        args = [str(sub), "00002F6A", "1", "2500", "1", "3" if sub == 5 else "0", "-1", "1", "9"]
        o = sh([b + "/oracle"] + args).stdout
        e = sh([b + "/engine", hp] + args).stdout
        first = next((i for i, (x, y) in enumerate(zip(o.splitlines(), e.splitlines())) if x != y), None)
        neg.append((nm, what, o != e, first))

    def st(pj, name):
        return next(x for x in pj["states"] if x["name"] == name)
    mutant("f35_v13", "flight slot period 3970 -> 3971 us (listen state)", lambda pj: st(pj, "LISTEN_F").update(period=3971))
    mutant("f35_v13", "TX timeout 600 -> 595 us", lambda pj: st(pj, "WAIT_F").update(d2=595))
    mutant("f35_v13", "A1 burst 14 -> 13", lambda pj: pj["programs"]["ack_check"].__setitem__(2, "setbc 13"))
    mutant("f35_v13", "traversal permutation 1 = 0,3,2,1 instead of 0,3,1,2",
           lambda pj: pj["tables"].update(hopperm=[0, 1, 2, 3, 0, 3, 2, 1, 0, 2, 1, 3, 0, 3, 2, 1]))
    mutant("f35_v13", "telemetry cooldown 26 -> 25", lambda pj: pj["programs"]["f_status"].__setitem__(
        pj["programs"]["f_status"].index("ldi cool, 26"), "ldi cool, 25"))
    mutant("sgf22_f22", "telemetry loss after > 251 instead of > 252", lambda pj: pj["programs"]["d1_post"].__setitem__(
        pj["programs"]["d1_post"].index("cmpgei t0, tc, 253        ; telem_count > 4*63"), "cmpgei t0, tc, 252"))
    mutant("sgf22_f22", "RX window 7300 -> 7299 us", lambda pj: st(pj, "RX").update(d1=7299))
    fails += sum(1 for x in neg if not x[2])
    # motor gate: the firmware build of the engine (no transparent option) never sends a throttle above the safe value
    gate = []
    for name, pos, flight in (("f35_v13", 1, lambda b: len(b) == 9), ("sgf22_f22", 4, lambda b: b[0] == 0x1B)):
        p, sub = prof[name]
        args = [str(sub), "00002F6A", "1", "2500", "1", "3", "-1", "0", "0"]
        e = sh([b + "/engine_gated", p] + args).stdout
        o = sh([b + "/oracle"] + args).stdout
        def thr(trace):
            pk = [bytes(int(x, 16) for x in l.split()[3:]) for l in trace.splitlines() if l.split()[1] == "TXE"]
            return [b[pos] for b in pk if flight(b)]     # flight packets only (bind packets carry no sticks)
        thr_e, thr_o = thr(e), thr(o)
        gate.append((name, len(thr_e), max(thr_e), max(thr_o)))
        fails += max(thr_e) != 0
    with open(os.path.join(out, "REGRESSION.md"), "w") as f:
        f.write("# HOPDIAG-NG simulator regression\n\nSimulation only. Reference: production `SGF22_nrf24l01.ino` "
                "compiled unmodified (sha256 %s). Engine: `firmware/hdng.c` with profiles loaded from files at run "
                "time by one binary. Sanitizers: address, undefined.\n\n" % hashlib.sha256(open(src, "rb").read()).hexdigest())
        same_n = sum(1 for r in rows if r[7])
        f.write("**%d scenarios, %d identical event streams, %d differing; motor gate %s.**\n\n"
                % (n, same_n, n - same_n, "held" if all(g[2] == 0 for g in gate) else "VIOLATED"))
        f.write("| # | profile | identity | args | events | packets | sha256(trace) | identical | scenario |\n|---|---|---|---|---|---|---|---|---|\n")
        for r in rows:
            f.write("| %d | %s | %s | `%s` | %d | %d | %s | %s | %s |\n" % (r[0], r[1], r[2], r[3], r[4], r[5], r[6], "yes" if r[7] else "**NO**", r[8]))
        f.write("\n## Motor gate (firmware build, no INIT window)\n\n| profile | flight packets | max throttle byte sent | max throttle in the driver's packets |\n|---|---|---|---|\n")
        for g in gate:
            f.write("| %s | %d | %d | %d |\n" % g)
        f.write("\n## Negative controls (wrong profiles must differ)\n\n| profile | mutation | detected | first differing event line |\n|---|---|---|---|\n")
        for x in neg:
            f.write("| %s | %s | %s | %s |\n" % (x[0], x[1], "yes" if x[2] else "**NO**", x[3]))
    print("scenarios %d, failures %d" % (n, fails))
    for x in neg:
        print("negative control", x)
    for g in gate:
        print("gate", g)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
