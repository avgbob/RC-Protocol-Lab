if not hasattr(__import__("os"), "openpty"):
    print("SKIPPED: needs a POSIX pseudo-terminal (os.openpty) for the emulated serial device; not available on this platform")
    raise SystemExit(0)
#!/usr/bin/env python3
"""P0-2 (Grok roadmap delta audit 8ddbc95): every serial port and transcript file a session opens is closed, on
normal completion, on an exception, on a stop by the operator, when the instrument fails to identify, and across
consecutive sessions on the same port. SIMULATED: the MPM-v2 bench EMULATOR (sim/bench_emulator.py) behind a
pseudo-terminal, and the IRX4 simulator; no device is opened.

The emulator's pty accepts one client at a time the way a real serial port does on Windows, so a leaked handle shows
up as a second session that cannot run; besides that, each handle's closed state is checked directly."""
import gc
import os
import sys
import tempfile
import threading
import time

H = os.path.dirname(os.path.abspath(__file__))
R = os.path.abspath(os.path.join(H, "..", ".."))
sys.path[:0] = [os.path.join(R, "host", "hdcoll"), os.path.join(R, "sim")]
import bench_emulator as BE  # noqa: E402
import runner as RN  # noqa: E402
import store as ST  # noqa: E402
import synthetic_tx as STX  # noqa: E402

fails = 0
CTL = [("throttle", "oneway"), ("steering", "centred")]


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


def opened_handles(r):
    """what the runner opened, with its closed state: files by .closed, the bench by its serial port and reader"""
    out = []
    for kind, ok, err in r.released:
        out.append((kind, ok, err))
    return out


def bench_closed(r):
    b = getattr(r, "_bench", None)
    raw = getattr(b, "b", None)
    if raw is None:
        return None
    return (not raw.ser.is_open) and not raw._reader.is_alive()


def session(c, emu, world, **kw):
    s = c.new_session("mpmv2", {"kind": "mpmv2", "port": emu.port}, {"seconds": 1.0, "mode": "mpmv2"})
    r = RN.Runner(s, "mpmv2", controls=CTL, seconds=1.0, port=emu.port, auto_operator=True, budget=kw.pop("budget", 12), **kw)
    r._op_hook = lambda phase, prompt, controls: setattr(world, "tx_on", phase not in ("tx_off", "rx_only"))
    return s, r


T = tempfile.mkdtemp(prefix="hdng_handles_")
c = ST.Store(T).create("handles", controls=[list(x) for x in CTL])
world = STX.gfsk250k()
emu = BE.Emulator(world, speed=25.0, seed=7)
try:
    # 1. normal completion (short budget: the session ends when the budget is used)
    s1, r1 = session(c, emu, world)
    r1.run()
    kinds = sorted(k for k, ok, _ in r1.released)
    check(r1.status == "finished", "normal session finished (%s %s)" % (r1.status, r1.error))
    check(kinds == ["bench", "file"] and all(ok for _, ok, _ in r1.released), "normal completion: bench and transcript closed %s" % r1.released)
    check(bench_closed(r1), "normal completion: serial port closed and reader thread stopped")
    names = {s1.capture(e["id"])[0].get("instrument_name") for e in s1.index()}
    check(names == {"MPM-v2 bench EMULATOR"}, "DEF-15: capture records of the emulator name the emulator, not the ZBDongle-P (%s)" % names)
    # 2. consecutive session on the same port (fails with port-in-use if the first leaked)
    s2, r2 = session(c, emu, world)
    r2.run()
    check(r2.status == "finished" and bench_closed(r2), "a second consecutive session on the same port runs and closes (%s %s)" % (r2.status, r2.error))
    # 3. an exception inside the session (the engine raises after the bench is open)
    import engine as E  # noqa: E402
    orig = E.Engine.run

    def boom(self):
        self.acquire("Q1 energy", {"kind": "rssiscan", "rate": 1_000_000, "first": 0, "last": 83, "ms": 150, "min_dbm": -70}, "x")
        raise ValueError("injected failure after the first acquisition")
    E.Engine.run = boom
    try:
        s3, r3 = session(c, emu, world)
        r3.run()
    finally:
        E.Engine.run = orig
    check(r3.status == "error" and "injected" in (r3.error or ""), "the injected exception ends the session with an error (%s)" % r3.error)
    check(sorted(k for k, ok, _ in r3.released) == ["bench", "file"] and all(ok for _, ok, _ in r3.released) and bench_closed(r3),
          "exception path: bench and transcript closed %s" % r3.released)
    # 4. stop by the operator while the session runs
    s4, r4 = session(c, emu, world, budget=200)
    t = threading.Thread(target=r4.run)
    t.start()
    for _ in range(200):
        if r4.captures >= 2:
            break
        time.sleep(0.05)
    r4.stop()
    t.join(120)
    check(not t.is_alive() and r4.status in ("stopped", "finished"), "stopped by the operator (%s)" % r4.status)
    check(all(ok for _, ok, _ in r4.released) and "bench" in [k for k, _, _ in r4.released] and bench_closed(r4),
          "cancellation path: bench and transcript closed %s" % r4.released)
    # 5. the device does not identify as a bench: opening fails half-way, nothing stays open
    import mpmv2_bench_adapter as AD  # noqa: E402
    orig_id = AD.Mpmv2Bench.identify
    AD.Mpmv2Bench.identify = lambda self: (_ for _ in ()).throw(AD.GuardError("not an mpm-v2 bench (injected)"))
    try:
        s5, r5 = session(c, emu, world)
        r5.run()
    finally:
        AD.Mpmv2Bench.identify = orig_id
    check(r5.status == "error" and bench_closed(r5) and all(ok for _, ok, _ in r5.released),
          "identification failure: the port opened for it is closed again (%s, %s)" % (r5.error, r5.released))
    # 6. and the port still works afterwards
    s6, r6 = session(c, emu, world)
    r6.run()
    check(r6.status == "finished" and bench_closed(r6), "after all failure paths a new session on the same port runs (%s %s)" % (r6.status, r6.error))
    # 7. the transcript files of all sessions are closed (no open file object left)
    gc.collect()
    leaked = [o for o in gc.get_objects() if hasattr(o, "name") and hasattr(o, "closed") and isinstance(getattr(o, "name", None), str)
              and o.name.endswith("transcript.log") and not o.closed]
    check(not leaked, "no transcript file object left open (%d)" % len(leaked))
    # 8. the IRX4 simulator path closes its link and transcript too
    s7 = c.new_session("sim", {"kind": "irx4-sim", "world": "demo250k"}, {"seconds": 1.0})
    r7 = RN.Runner(s7, "sim", controls=CTL, seconds=1.0, world="demo250k", auto_operator=True, budget=8)
    r7.run()
    check(sorted(k for k, ok, _ in r7.released) == ["file", "link"] and all(ok for _, ok, _ in r7.released),
          "simulated IRX4: link and transcript closed %s" % r7.released)
finally:
    emu.stop_flag.set()
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
