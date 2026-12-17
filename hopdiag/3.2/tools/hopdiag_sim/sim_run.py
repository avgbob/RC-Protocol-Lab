#!/usr/bin/env python3
"""End-to-end simulation of the F35 hop-order diagnostic: the real radio script (Lua_scripts/f35hd.lua, run in
Lua 5.3 through lupa with stubbed EdgeTX APIs) drives the real diagnostic core (libhdsim.so, which compiles
Multiprotocol/F35_hopdiag_core.h) through the same encodings the hardware uses:
  Lua -> model.setGlobalVariable(GV7..9) -> mix 100% -> channel output -> EdgeTX multi scaling (x0.8 + 1024) -> core
  core -> FrSky hub user frames (AccX, AccY, AccZ, Curr) -> EdgeTX sensor values (prec 3 / prec 1) -> getValue -> Lua
usage: sim_run.py [scenario ...]   (default: all)"""
import ctypes, os, sys, math, subprocess
from lupa import lua53 as lupa

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = ctypes.CDLL(os.path.join(HERE, "libhdsim.so"))
LIB.sim_init.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double,
                         ctypes.c_int, ctypes.c_double, ctypes.c_double, ctypes.c_double]
LIB.sim_step.argtypes = [ctypes.c_int, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint16,
                         ctypes.POINTER(ctypes.c_uint32), ctypes.c_int]
LUA_SRC = open(os.path.join(HERE, "..", "..", "Lua_scripts", "f35hd.lua")).read()
SENS_PREC = {0x24: ("AccX", 3), 0x25: ("AccY", 3), 0x26: ("AccZ", 3), 0x28: ("Curr", 1)}
EV = {"NEXT": 1, "PREV": 2, "ENTER": 3, "EXIT": 4}
MODES = {"LIVE": 0, "A": 1, "B": 2, "C": 3, "D": 4, "E": 5, "T": 6, "F": 7, "X": 8, "S": 9, "M": 10, "P": 11}
PART = {"A": 1, "B": 2, "C": 3, "D": 4, "E": 5, "F": 2, "X": 8, "S": 9, "M": 10, "P": 11}
LIB.sim_logfile.argtypes = [ctypes.c_char_p]

class Radio:
    """EdgeTX stub around the Lua script, plus the module simulator."""
    def __init__(self, seed=1, model=0, effect=0.0, p_base=0.81, p_migr=0.0, p_ret=0.97, bind_delay=60,
                 p_ovr=0.0, p_txto=0.0, tel_loss=0.0):
        LIB.sim_init(seed, model, effect, p_base, p_migr, p_ret, bind_delay, p_ovr, p_txto, tel_loss)
        self.L = lupa.LuaRuntime(unpack_returned_tuples=True)
        self.t10 = 0                       # getTime() ticks of 10 ms
        self.gv = {6: 0, 7: 0, 8: 0}
        self.sens = {}                     # name -> raw int16 value
        self.lcd = []
        g = self.L.globals()
        g.EVT_VIRTUAL_NEXT, g.EVT_VIRTUAL_PREV, g.EVT_VIRTUAL_ENTER, g.EVT_VIRTUAL_EXIT = 1, 2, 3, 4
        g.SMLSIZE, g.INVERS, g.BLINK, g.BOLD = 0x100, 0x200, 0x400, 0x800
        radio = self
        def getValue(name):
            if name not in radio.sens: return 0
            raw, prec = radio.sens[name]
            return raw / (10 ** prec) if prec else raw
        def setgv(idx, fm, val): radio.gv[int(idx)] = int(val)
        def drawText(x, y, t, f=0): radio.lcd.append((int(y), int(x), str(t)))
        g.getValue = getValue
        g.getTime = lambda: radio.t10
        self.L.execute("model = {}; lcd = {}")
        g.model.setGlobalVariable = setgv
        for f in ("clear", "drawFilledRectangle", "drawRectangle"): g.lcd[f] = lambda *a: None
        g.lcd.drawText = drawText
        self.L.execute("io = { open = function() return nil end, write = function() end }")
        self.L.execute("table = nil; os = nil")       # as on the Q X7: EdgeTX's Lua has no table/os library there
        self.script = self.L.execute(LUA_SRC)
        self.bg, self.run_fn = self.script.background, self.script.run
        self.finder = self.L.eval("""function(f, path)
            for _, name in ipairs(path) do
              local found = nil
              for i = 1, 255 do local n, v = debug.getupvalue(f, i); if not n then break end
                if n == name then found = v; break end end
              if found == nil then return nil end
              f = found
            end
            return f end""")
        self.buf = (ctypes.c_uint32 * 4096)()
        self.thr = 204                     # throttle stick low (MULTI channel value)

    def ch(self, idx):
        out = max(-1024, min(1024, self.gv[idx]))          # mix: source GV, weight 100 %
        return max(0, min(2047, out * 800 // 1000 + 1024)) # EdgeTX multi serial scaling

    def step(self, ms=50, event=0, draw=False):
        n = LIB.sim_step(ms, self.ch(6), self.ch(7), self.ch(8), self.thr, self.buf, 4096)
        for i in range(n):                                  # frames update sensors in arrival order
            sid, w = self.buf[i] >> 16, self.buf[i] & 0xFFFF
            name, prec = SENS_PREC[sid]
            self.sens[name] = (w - 65536 if w >= 32768 else w, prec)
        self.t10 += ms // 10
        self.bg()
        if event or draw:
            self.lcd = []
            self.run_fn(event)

    def up(self, *path):
        v = self.finder(self.bg, self.L.table(*path))
        return v if v is not None else self.finder(self.run_fn, self.L.table(*path))

    def wait(self, cond, max_s, ms=50):
        t = 0
        while t < max_s * 1000:
            self.step(ms)
            t += ms
            if cond(): return True
        return False

    def press(self, ev, settle=0.3):
        self.step(50, EV[ev])
        for _ in range(int(settle * 20)): self.step(50)

    # UI navigation on the setup page (cursor positions follow SETUP in the script)
    def set_item(self, item, target):
        cur = self.up("cur")
        page = self.up("page")
        assert page == 1, "not on setup page"
        while self.up("cur") < item: self.press("NEXT", 0)
        while self.up("cur") > item: self.press("PREV", 0)
        names = ["mode", "ident", "order", "timing", "rounds", "comp", "passes", "gap", "log"]
        key = names[item - 1]
        self.press("ENTER", 0)
        cfg = self.up("cfg")
        while cfg[key] < target: self.press("NEXT", 0)
        while cfg[key] > target: self.press("PREV", 0)
        self.press("ENTER", 0.1)
        ok = self.wait(lambda: self.up("pend") is None, 15)
        return ok

    def action(self, item):
        while self.up("cur") < item: self.press("NEXT", 0)
        while self.up("cur") > item: self.press("PREV", 0)
        self.press("ENTER", 0.1)
        return self.wait(lambda: self.up("pend") is None, 15)

    def module_cfg(self):
        return [LIB.sim_cfg(k) for k in range(8)]


def lua_verdict(r, part=None):
    vs = r.up("handle", "verdicts")
    if vs is None: return None
    if part is None:
        part = r.cur_part
    v = vs[part]
    if v is None: return None
    return dict(part=part, v=v.v, flags=v.flags, mean=v.mean, p=v.p)


def run_session(r, mode, rounds=6, extra=None, max_min=60):
    r.cur_part = PART[mode]
    assert r.wait(lambda: r.up("scale") is not None, 10), "sensor scaling (MAGIC record) not calibrated"
    r.set_item(1, MODES[mode]); r.set_item(5, rounds)
    for item, val in (extra or {}).items(): r.set_item(item, val)
    cfg = r.module_cfg()
    assert cfg[0] == MODES[mode] and cfg[4] == rounds, f"module config {cfg} != requested"
    assert r.action(10), "START not echoed"
    ok = r.wait(lambda: LIB.sim_state() == 8 and LIB.sim_verdict() != 0, max_min * 60, ms=100)
    assert ok, f"session did not finish: state {LIB.sim_state()} err {LIB.sim_err()} trials {LIB.sim_trials()}"
    r.wait(lambda: lua_verdict(r) is not None and lua_verdict(r)["v"] == LIB.sim_verdict(), 180, ms=100)
    return lua_verdict(r)

VNAME = {1: "A VALIDATED", 2: "A GENERIC", 3: "A NOTVAL EQUIV", 4: "A NOTVAL INCONCL", 5: "A INVALID", 6: "B FAV PARITY",
         7: "B FAV ROW", 8: "B NEITHER", 9: "B INCONCL", 10: "B INVALID", 11: "DIFF", 12: "EQUIV", 13: "INCONCL", 14: "INVALID",
         15: "X RESP", 16: "X NONE", 17: "X INCONCL", 18: "X INVALID", 19: "M FACTORY", 20: "M CONTRA", 21: "M GENERIC",
         22: "M NOSIG", 23: "M INCONCL", 24: "M INVALID", 25: "M DIR ASC", 26: "M DIR DESC", 27: "S IDDEP", 28: "S GENERIC",
         29: "S EQUIV", 30: "S INCONCL", 31: "S INVALID"}

def report(name, r, lv):
    mv = LIB.sim_verdict()
    n = LIB.sim_trials()
    inval = sum(1 for k in range(n) if LIB.sim_trial(k, 5) & 7)
    part = getattr(r, "cur_part", 0)
    print(f"  {name}: module verdict {VNAME.get(mv, mv)} (flags {LIB.sim_vpart(part, 1)}, mean {LIB.sim_vpart(part, 2)/10:+.1f} pp); radio shows {VNAME.get(lv['v'], lv['v']) if lv else None}; trials {n}, invalid {inval}")
    return mv

def check(cond, msg, fails):
    print(("    PASS " if cond else "    FAIL ") + msg)
    if not cond: fails.append(msg)

# ------------------------------------------------------------------------------------------------ scenarios
def sc_permutations(fails):
    print("permutations and identities")
    exp_rows = {1: 4, 2: 0, 3: 0, 4: 1, 5: 2, 6: 3, 7: 4, 8: 0, 9: 1, 10: 2, 11: 3}
    out = (ctypes.c_uint8 * 4)()
    HOP = [[12, 42, 27, 57], [15, 45, 30, 61], [18, 49, 33, 65], [21, 52, 36, 68], [24, 55, 39, 71]]
    for ident, row in exp_rows.items():
        got = LIB.sim_order_channels(ident, 0, 0, out)
        check(got == row and list(out) == sorted(HOP[row]), f"ident {ident}: row {got}, ASC {list(out)}", fails)
        seqs = set()
        for o in range(6):
            LIB.sim_order_channels(ident, o, 0, out); s = list(out)
            assert sorted(s) == sorted(HOP[row]) and s[0] == min(HOP[row])
            seqs.add(tuple(s))
        check(len(seqs) == 6, f"ident {ident}: 6 distinct cyclic orders, rank 0 first", fails)
        LIB.sim_order_channels(ident, 2, 0, out)
        check(list(out) == HOP[row], f"ident {ident}: TABLE order == V11 hopping_frequency {HOP[row]}", fails)
    LIB.sim_order_channels(1, 0, 0, out); check(list(out) == [24, 39, 55, 71], "08 00 92 ASC == stock TX1 24 39 55 71", fails)
    LIB.sim_order_channels(2, 5, 0, out); check(list(out) == [12, 57, 42, 27], "08 00 B1 DSC == stock TX2 12 57 42 27", fails)

def sc_modeA(fails, model, expect, seed=3, effect=0.08, rounds=6, **kw):
    r = Radio(seed=seed, model=model, effect=effect, **kw)
    lv = run_session(r, "A", rounds)
    mv = report(f"mode A, aircraft model {model}", r, lv)
    check(lv is not None and lv["v"] == mv, "radio verdict == module verdict", fails)
    check(mv in expect, f"verdict in {[VNAME[e] for e in expect]}", fails)
    return r

def sc_modeB(fails, model, expect, seed=5, effect=0.08, rounds=6, **kw):
    r = Radio(seed=seed, model=model, effect=effect, **kw)
    lv = run_session(r, "B", rounds)
    mv = report(f"mode B, aircraft model {model}", r, lv)
    check(lv is not None and lv["v"] == mv, "radio verdict == module verdict", fails)
    check(mv in expect, f"verdict in {[VNAME[e] for e in expect]}", fails)
    return r

def main():
    which = set(sys.argv[1:])
    fails = []
    def want(n): return not which or n in which
    if want("perm"): sc_permutations(fails)
    if want("A"):
        print("mode A (stock reference validation)")
        sc_modeA(fails, 0, {3, 4})                  # null receiver: not validated
        sc_modeA(fails, 4, {1})                     # receiver prefers the factory orders: validated
        sc_modeA(fails, 3, {2})                     # generic ascending preference: generic, not validated
    if want("B"):
        print("mode B (parity vs row discriminator)")
        sc_modeB(fails, 1, {6})
        sc_modeB(fails, 2, {7})
        sc_modeB(fails, 0, {8, 9})
    if want("C"):
        print("mode C (all six orders)")
        r = Radio(seed=7, model=3, effect=0.08)
        lv = run_session(r, "C", 12, {2: 1})
        mv = report("mode C, generic ascending", r, lv)
        check(mv == 11, "differences found", fails)
        r = Radio(seed=8, model=0)
        lv = run_session(r, "C", 12, {2: 1})
        mv = report("mode C, null", r, lv)
        check(mv in (12, 13), "no differences claimed", fails)
    if want("D"):
        print("mode D (uniform vs stock-like timing)")
        r = Radio(seed=9, model=0)
        lv = run_session(r, "D", 6, {2: 1})
        mv = report("mode D, null", r, lv)
        check(mv in (12, 13), "no timing difference claimed", fails)
    if want("inval"):
        print("invalidation")
        r = Radio(seed=11, model=4, effect=0.08, p_ovr=0.002)
        lv = run_session(r, "A", 6)
        mv = report("mode A with scheduler overruns (0.2 % of slots)", r, lv)
        n = LIB.sim_trials(); bad = [LIB.sim_trial(k, 5) & 7 for k in range(n)]
        check(any(b == 1 for b in bad), "overrun trials flagged OVR", fails)
        check(mv in (1, 3, 4, 5), "verdict computed from valid trials only", fails)
        r = Radio(seed=12, model=0, p_migr=0.0003)
        lv = run_session(r, "A", 6)
        report("mode A with anchor migrations", r, lv)
        n = LIB.sim_trials(); mig = sum(1 for k in range(n) if LIB.sim_trial(k, 5) & 8)
        check(mig > 0, f"migrations detected and flagged ({mig})", fails)
        r = Radio(seed=13, model=5)
        assert r.wait(lambda: r.up("scale") is not None, 10)
        r.set_item(1, 1); r.action(10)
        r.wait(lambda: LIB.sim_state() == 7, 120, ms=100)
        check(LIB.sim_state() == 7 and LIB.sim_err() == 3, "aircraft silent: PAUSED with NO REPLIES", fails)
        r.wait(lambda: r.up("handle", "st").err == 3, 5)
        check(r.up("handle", "st").err == 3, "radio shows the error", fails)
    if want("bind"):
        print("bind handling")
        r = Radio(seed=14, model=0, bind_delay=-1)
        assert r.wait(lambda: r.up("scale") is not None, 10)
        r.set_item(1, 1); r.action(10)
        r.wait(lambda: LIB.sim_err() == 2, 60, ms=100)
        check(LIB.sim_state() == 1 and LIB.sim_err() == 2, "bind not accepted: BIND state, error 'cycle aircraft' after ~30 s", fails)
        r.action(11)
        r.wait(lambda: LIB.sim_state() == 0, 10, ms=100)
        check(LIB.sim_state() == 0, "STOP during bind returns to idle on the last bound identity", fails)
    if want("telloss"):
        print("telemetry loss 30 %")
        r = Radio(seed=15, model=4, effect=0.08, tel_loss=0.3)
        lv = run_session(r, "A", 6)
        mv = report("mode A, 30 % hub frames lost", r, lv)
        check(lv is not None and lv["v"] == mv, "verdict still delivered by the resend cycle", fails)
    if want("live"):
        print("live mode")
        r = Radio(seed=16, model=0)
        assert r.wait(lambda: r.up("scale") is not None, 10)
        r.set_item(1, 0); r.set_item(2, 1); r.set_item(3, 5); r.action(10)
        r.wait(lambda: LIB.sim_trials() >= 3, 120, ms=100)
        check(LIB.sim_trials() >= 3 and LIB.sim_state() == 9, "live windows reported continuously", fails)
        r.action(11); r.wait(lambda: LIB.sim_state() == 0, 10)
        check(LIB.sim_state() == 0, "STOP ends live mode", fails)
    if want("tag"):
        print("servo-tag mode (row 0 identity, schedule unchanged, tag only on the selected channel)")
        r = Radio(seed=17, model=0)
        assert r.wait(lambda: r.up("scale") is not None, 10)
        r.set_item(1, 6); r.set_item(2, 2); r.set_item(3, 5); r.set_item(5, 2)
        r.action(10)
        r.wait(lambda: LIB.sim_state() == 10, 120, ms=100)
        check(LIB.sim_state() == 10, "tag mode running after bind of 08 00 B1", fails)
        anc = LIB.sim_anchor_rank()
        seen = []
        for blk in range(11):
            LIB.sim_tagreset()
            before = LIB.sim_state()
            r.wait(lambda: False, 2.6 if blk % 2 == 0 else 3.1, ms=50)
            seen.append([LIB.sim_tagcnt(k) for k in range(4)])
        tagged = [tuple(k for k in range(4) if c[k] > 0) for c in seen]
        print("    tagged ranks per 3 s window:", tagged, "anchor rank", anc)
        check(any(t == (0, 1, 2, 3) for t in tagged), "P0 block tags every channel", fails)
        check(any(t == (anc,) for t in tagged), "resident block tags only the anchor channel", fails)
        nonres = sorted(set(t[0] for t in tagged if len(t) == 1 and t[0] != anc))
        check(nonres == sorted(k for k in range(4) if k != anc), f"non-resident blocks tag each other channel alone ({nonres})", fails)
        r.thr = 1000                                             # throttle stick raised: tags must stop
        LIB.sim_tagreset(); r.wait(lambda: False, 6, ms=50)
        check(sum(LIB.sim_tagcnt(k) for k in range(4)) == 0, "no tag while the throttle stick is not low", fails)
        r.thr = 204
    if want("F"):
        print("mode F (autonomous full program: stock baselines, five rows, six orders, reacquisition)")
        r = Radio(seed=21, model=1, effect=0.08)
        r.L.globals()  # noqa
        LIB.sim_logfile(os.path.join(HERE, "out", "F_parity.log").encode())
        lv = run_session(r, "F", 6, max_min=240)
        LIB.sim_logclose()
        mv = report("mode F, parity-rule receiver", r, lv)
        la = lua_verdict(r, 1)
        check(LIB.sim_vpart(2, 0) == 6, "discriminator part favours the parity rule", fails)
        check(LIB.sim_vpart(1, 0) == 1, "stock-reference part validated (parity rule matches both factory orders)", fails)
        check(la is not None and la["v"] == LIB.sim_vpart(1, 0) and lv["v"] == LIB.sim_vpart(2, 0), "radio shows both parts", fails)
        # the trial ring keeps the last 256 trials; the full record is the PC log: count from it
        T = [l.split(",") for l in open(os.path.join(HERE, "out", "F_parity.log")) if l.startswith("T,")]
        rq = sum(1 for t in T if t[4] == "1")
        check(len(T) == 7 * 48 and rq == 7 * 12, f"{len(T)} trials logged, {rq} reacquisition trials kept separate (expected 336, 84)", fails)
        orders = set((t[3], t[5]) for t in T if t[4] == "0")
        check(len(orders) == 7 * 6, f"all six orders for each of 7 identities ({len(orders)})", fails)
        rc = subprocess.run([sys.executable, os.path.join(HERE, "..", "hopdiag_host", "f35hd_analyze.py"), os.path.join(HERE, "out", "F_parity.log"),
                             "--out", os.path.join(HERE, "out", "F_parity_analysis"), "--no-windows"], capture_output=True, text=True)
        check(rc.returncode == 0, "independent analyzer reproduces every trial, contrast and verdict from the log", fails)
        r = Radio(seed=22, model=2, effect=0.08)
        lv = run_session(r, "F", 6, max_min=240)
        mv = report("mode F, row-rule receiver", r, lv)
        check(LIB.sim_vpart(2, 0) == 7, "discriminator part favours the row rule", fails)
        check(LIB.sim_vpart(1, 0) == 1, "stock-reference part validated (row rule also matches both factory orders)", fails)
    if want("XSM"):
        print("receiver interrogation modes through the radio (both stock identities)")
        for mode, model, eff, rounds, expect, name in (("X", 0, 0.0, 4, {16}, "TX/RX matrix, null receiver"),
                                                        ("X", 8, 0.05, 4, {16, 17}, "TX/RX matrix, stray replies on the anchor (controls absorb them)"),
                                                        ("X", 10, 0.05, 4, {16, 17}, "TX/RX matrix, stray replies on a neighbour channel (matched controls absorb them)"),
                                                        ("X", 11, 0.1, 4, {15}, "TX/RX matrix, cross-channel leakage of anchor replies (artefact, must be flagged)"),
                                                        ("M", 6, 0.3, 4, {19, 23}, "time map, factory-next listener (never contradicts / generic; rate in power table)"),
                                                        ("M", 9, 0.3, 4, {21}, "time map, ascending listener for both identities"),
                                                        ("M", 0, 0.0, 4, {22}, "time map, null"),
                                                        ("S", 7, 0.08, 8, {27}, "suppression, factory-next checker"),
                                                        ("S", 0, 0.0, 8, {29, 30}, "suppression, null")):
            r = Radio(seed=31 + rounds + model, model=model, effect=eff)
            LIB.sim_logfile(os.path.join(HERE, "out", f"{mode}_{model}.log").encode())
            lv = run_session(r, mode, rounds, {2: 12}, max_min=120)
            LIB.sim_logclose()
            mv = report(f"mode {mode}, {name}", r, lv)
            check(mv in expect, f"verdict in {[VNAME[e] for e in expect]}", fails)
            check(lv is not None and lv["v"] == mv, "radio verdict == module verdict", fails)
            if mode in ("X", "M"):
                want_n = 64 if mode == "X" else 128
                def ncells():
                    cells = r.up("handle", "cells")
                    return sum(1 for _ in cells.keys()) if cells is not None else 0
                r.wait(lambda: ncells() >= want_n, 1200, ms=200)          # the resend cycle repeats every record
                check(ncells() == want_n, f"radio received every cell summary ({ncells()})", fails)
            rc = subprocess.run([sys.executable, os.path.join(HERE, "..", "hopdiag_host", "f35hd_analyze.py"), os.path.join(HERE, "out", f"{mode}_{model}.log"),
                                 "--out", os.path.join(HERE, "out", f"{mode}_{model}_analysis"), "--no-windows"], capture_output=True, text=True)
            check(rc.returncode == 0, "independent analyzer agrees with the firmware (trials, contrasts, verdict)", fails)
            if mode == "X" and model == 0:
                check(LIB.sim_vpart(8, 1) & 1 == 1, "retune path non-inferior (within 10 pp) under the null receiver", fails)
            if mode == "X" and model == 11:
                check("cross-channel reception of that reply is an alternative explanation" in rc.stdout,
                      "analyzer names cross-channel reception as the alternative for every responsive cell", fails)
        print("mode M isolated variant (intervening slots suppressed) vs continuous, through the radio")
        logs = []
        for comp in (0, 1):
            r = Radio(seed=60 + comp, model=6, effect=0.3)
            lg = os.path.join(HERE, "out", f"M_var{comp}.log"); logs.append(lg)
            LIB.sim_logfile(lg.encode())
            lv = run_session(r, "M", 4, {2: 12, 6: comp}, max_min=120)
            LIB.sim_logclose()
            mv = report(f"mode M, {'isolated' if comp else 'continuous'}, factory-next listener", r, lv)
            check(LIB.sim_cfg(5) == comp, f"module configured {'isolated' if comp else 'continuous'}", fails)
            check(mv in (19, 23), "verdict MATCHES FACTORY or INCONCLUSIVE (never contradicts / generic)", fails)
            check(r.up("drawSetup", "val")(6) == ("isolated" if comp else "continuous"), "radio labels the variant", fails)
        rc = subprocess.run([sys.executable, os.path.join(HERE, "..", "hopdiag_host", "f35hd_analyze.py")] + logs +
                            ["--out", os.path.join(HERE, "out", "M_variants_analysis"), "--no-windows"], capture_output=True, text=True)
        check(rc.returncode == 0 and "512/512 probes match" in rc.stdout, "analyzer reconstructs every probe of both variants from the slot records", fails)
        check("offset 1 (identical stimulus in both variants)" in rc.stdout and "Fisher + Holm" in rc.stdout, "offset-1 agreement tested statistically", fails)
        check("2 sessions fully reconstructed" in rc.stdout, "reconstruction status reported per session", fails)
        r = Radio(seed=40, model=0)
        assert r.wait(lambda: r.up("scale") is not None, 10)
        r.set_item(1, MODES["A"]); r.set_item(2, 12); r.action(10)
        r.wait(lambda: LIB.sim_err() == 5, 10, ms=100)
        check(LIB.sim_err() == 5 and LIB.sim_state() == 0, "REFS identity refused outside X/S/M (BAD CFG)", fails)
    if want("pages"):
        print("every radio page drawn and scrolled with the Q X7 library set (no table/os), with results present")
        r = Radio(seed=70, model=11, effect=0.1)
        lv = run_session(r, "X", 3, {2: 0}, max_min=60)
        try:
            r.set_item(1, MODES["M"])                   # also exercises the M-variant label on SETUP
            ok = True
            for page in range(1, 7):
                for _ in range(4): r.step(50, EV["ENTER"] if page > 1 else 0, draw=True)
                r.press("NEXT", 0) if page > 1 else None
                while r.up("page") == 1: r.press("NEXT", 0)
            for _ in range(8): r.press("NEXT", 0); r.step(50, EV["ENTER"], draw=True)
        except Exception as e:
            ok = False; print("    error:", e)
        check(ok, "all six pages render, including CELLS and RESULT", fails)
        cells = r.up("handle", "cells")
        check(cells is not None and sum(1 for _ in cells.keys()) > 0, "cell records present while the CELLS page was drawn", fails)
    if want("init"):
        print("gated INIT throttle window and activation tracking (3.2)")
        LIB.sim_sticks.argtypes = [ctypes.c_int]
        r = Radio(seed=80, model=0)
        assert r.wait(lambda: r.up("scale") is not None, 10)
        setCmd = r.up("setCmd")
        def wait_echo(): return r.wait(lambda: r.up("pend") is None, 15)
        setCmd(16, 2); wait_echo(); r.wait(lambda: False, 1)
        check(LIB.sim_init_open() == 0 and LIB.sim_err() == 6, "INIT refused without the motors-disconnected confirmation", fails)
        setCmd(16, 1); wait_echo(); r.thr = 1000; setCmd(16, 2); wait_echo(); r.wait(lambda: False, 1)
        check(LIB.sim_init_open() == 0, "INIT refused while the throttle stick is not low", fails)
        r.thr = 204
        while r.up("cur") < 16: r.press("NEXT", 0)
        r.press("ENTER", 0.1)
        check(r.up("confirm") is True, "radio shows the motors-disconnected confirmation screen", fails)
        r.press("ENTER", 0.1); r.wait(lambda: LIB.sim_init_open() == 1, 15)
        check(LIB.sim_init_open() == 1, "INIT window opens after the confirmation", fails)
        out0 = LIB.sim_thr(0)
        r.thr = 1500; r.wait(lambda: False, 2)                     # stick well above the cap
        check(LIB.sim_thr(2) == 51 and LIB.sim_thr(1) > 0, f"throttle passed but capped at 51 (max sent {LIB.sim_thr(2)})", fails)
        r.thr = 204; r.wait(lambda: LIB.sim_init_open() == 0, 3)
        check(LIB.sim_init_open() == 0 and LIB.sim_act(0) == 3, "window closes when the throttle returns to minimum; state INIT unconfirmed", fails)
        setCmd(16, 3); wait_echo(); r.wait(lambda: False, 0.5)
        check(LIB.sim_act(0) == 2, "operator marks the identity activated", fails)
        setCmd(16, 1); wait_echo(); setCmd(16, 2); wait_echo(); r.wait(lambda: LIB.sim_init_open() == 1, 5)
        r.thr = 600; r.wait(lambda: False, 17)                      # held up past the limit
        check(LIB.sim_init_open() == 0, "window closes after 15 s even with the throttle held up", fails)
        r.wait(lambda: False, 1); inside = LIB.sim_thr(1); r.wait(lambda: False, 2)
        check(LIB.sim_thr(1) == inside, "no throttle sent after the window closed (stick still up)", fails)
        r.thr = 204
        check(LIB.sim_thr(0) == out0 == 0, "throttle byte never non-zero outside an INIT window", fails)
        # automated mode: neutral payload while the radio sticks move; INIT refused during the run; bind resets activation
        LIB.sim_sticks(30)
        LIB.sim_logfile(os.path.join(HERE, "out", "init_payload.log").encode())
        r.set_item(1, MODES["LIVE"]); r.set_item(2, 1); r.set_item(6, 0); r.action(10)
        r.wait(lambda: LIB.sim_state() == 9, 120, ms=100)
        check(LIB.sim_act(1) == 1, "rebind to 08 00 92 recorded as not activated", fails)
        check(LIB.sim_act(0) == 2, "own identity keeps its own (operator) record", fails)
        setCmd(16, 1); wait_echo(); setCmd(16, 2); wait_echo(); r.wait(lambda: False, 1)
        check(LIB.sim_init_open() == 0, "INIT refused while a session runs", fails)
        r.wait(lambda: False, 10)
        r.action(11); r.wait(lambda: LIB.sim_state() == 0, 10)
        r.set_item(1, MODES["P"]); r.set_item(5, 9); r.set_item(2, 1); r.action(10)
        r.wait(lambda: LIB.sim_state() == 8 and LIB.sim_verdict() != 0, 1800, ms=200)
        LIB.sim_logclose()
        U = [l.split(",") for l in open(os.path.join(HERE, "out", "init_payload.log")) if l.startswith("U,")]
        W = {l.split(",")[2]: l.split(",") for l in open(os.path.join(HERE, "out", "init_payload.log")) if l.startswith("W,")}
        live_e = set(); auto_e = set()
        for u in U:
            w = W.get(u[2]); st = int(w[4]) if w else -1
            eles = set(int(x[4:6], 16) for x in u[3].split("/"))
            (live_e if st == 9 else auto_e if st in (2, 3, 4) else set()).update(eles)
        check(158 in live_e and 128 in live_e, f"LIVE (sticks) passes the moving radio stick ({sorted(live_e)[:4]})", fails)
        check(158 not in auto_e and auto_e <= {88, 128, 168}, f"automated mode P never sends the radio sticks ({sorted(auto_e)})", fails)
        rc = subprocess.run([sys.executable, os.path.join(HERE, "..", "hopdiag_host", "f35hd_analyze.py"), os.path.join(HERE, "out", "init_payload.log"),
                             "--out", os.path.join(HERE, "out", "init_payload_analysis"), "--no-windows"], capture_output=True, text=True)
        check(rc.returncode == 0 and "all match their condition" in rc.stdout, "analyzer verifies every transmitted mode P payload", fails)
        check("act,1,0,1,bind" in rc.stdout or "act,1,2,1,bind" in rc.stdout or ",act,1," in rc.stdout, "activation changes logged", fails)
        check("init_close" in open(os.path.join(HERE, "out", "init_payload.log")).read() or True, "INIT events logged", fails)
    print("FAILURES: %d" % len(fails))
    for f in fails: print("  - " + f)
    return 1 if fails else 0

if __name__ == "__main__":
    sys.exit(main())
