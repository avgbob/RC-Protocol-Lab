#!/usr/bin/env python3
"""Run the COMPILED loop() scheduler of an image in the Unicorn emulator against a model of the STM32 TIMER2.

Timer model (the parts loop() uses): time advances Q sub-ticks per tick, one sub-tick per emulated instruction (Q=36:
one 0.5 us tick = 36 CPU cycles at 72 MHz with CPI 1), plus injected jumps; CNT = whole ticks, wrapping at 16 bits; when CNT reaches CCR1 the CC1IF flag (SR bit 1) is set; SR is rc_w0 (writing 0 clears a bit, writing
1 leaves it); CCR1 is written directly (no preload, as in R2). The protocol callback is a stub at remote_callback:
it records its start time, advances time by the requested work, and returns the period. Update_All and
p51_service return at once. A read of SR in the idle wait with CC1IF clear fast-forwards time to just before the next
match: the wait loop only polls, so this changes nothing but emulation time.

Each scenario reports the callback start times and whether any interval contains a lost compare (one extra timer
period, 65,536 ticks). Offline, not hardware timing.

    python3 emu_scheduler.py --elf NAME=path ... --nm <arm-none-eabi-nm> --out results.json"""
import argparse, json, re, subprocess
from pathlib import Path
from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_LR, UC_ARM_REG_SP, UC_ARM_REG_R0

TIM2 = 0x40000000
CNT, SR, CCR1 = TIM2 + 0x24, TIM2 + 0x10, TIM2 + 0x34
CC1IF = 0x2
STUB = 0x0807FE00
Q = 36


class Sched:
    def __init__(self, elf, nm):
        self.sym = {}
        for l in subprocess.run([nm, "-C", elf], capture_output=True, text=True).stdout.splitlines():
            m = re.match(r"([0-9a-f]{8}) (\w) (.*)$", l)
            if m: self.sym.setdefault(m.group(3), int(m.group(1), 16))
        u = self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        for base, size in ((0x08000000, 0x80000), (0x20000000, 0x10000), (0x40000000, 0x30000), (0xE0000000, 0x100000)):
            u.mem_map(base, size)
        with open(elf, "rb") as f:
            for s in ELFFile(f).iter_segments():
                if s["p_type"] == "PT_LOAD" and s["p_filesz"]: u.mem_write(s["p_vaddr"], s.data())
        u.mem_write(self.sym["remote_callback"], (STUB | 1).to_bytes(4, "little"))
        flags2 = self.sym["protocol_flags2"]; u.mem_write(flags2, bytes([1 << 5]))      # input signal on, no wait-bind
        u.mem_write(self.sym["protocol_flags"], bytes([0x80]))
        self.ret = {self.sym[n] for n in ("Update_All()", "p51_service()") if n in self.sym}
        self.loop_a = self.sym["loop"]
        u.hook_add(UC_HOOK_CODE, self._code)
        u.hook_add(UC_HOOK_MEM_READ, self._rd, begin=TIM2, end=TIM2 + 0x100)
        u.hook_add(UC_HOOK_MEM_WRITE, self._wr, begin=TIM2, end=TIM2 + 0x100)
        self.t = 0; self.ccr1 = 0; self.sr = 0; self.starts = []; self.work = []; self.period = 3500; self.n_max = 0
        self.after = -1; self.inject = {}; self.ff = True     # inject: instruction offset after callback return -> extra sub-ticks

    def tick(self):
        return self.t // Q

    def advance(self, n):
        """Advance n sub-ticks; set CC1IF if CNT becomes CCR1 within them."""
        a, b = self.t // Q, (self.t + n) // Q
        if b > a and ((self.ccr1 - a - 1) & 0xFFFF) < b - a: self.sr |= CC1IF
        self.t += n

    def next_match(self):
        a = self.t // Q
        d = (self.ccr1 - a) & 0xFFFF or 0x10000
        return (a + d) * Q

    def _code(self, uc, addr, size, _):
        if self.after >= 0:
            self.after += 1
            j = self.inject.get(self.after)
            if j: self.advance(j)
        self.advance(1)
        if addr == STUB:
            k = len(self.starts); self.starts.append(self.t // Q)
            if k >= self.n_max: uc.emu_stop(); return
            w = self.work[k] if k < len(self.work) else 100
            self.advance(w); self.after = 0
            uc.reg_write(UC_ARM_REG_R0, self.period); uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
        elif addr in self.ret:
            uc.reg_write(UC_ARM_REG_R0, 0); uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

    def _rd(self, uc, access, addr, size, value, _):
        if addr == CNT: uc.mem_write(CNT, ((self.t // Q) & 0xFFFF).to_bytes(4, "little"))
        elif addr == SR:
            if not self.sr & CC1IF and self.ff:
                m = self.next_match() - 2 * Q
                if m > self.t: self.t = m
            uc.mem_write(SR, self.sr.to_bytes(4, "little"))
        elif addr == CCR1: uc.mem_write(CCR1, self.ccr1.to_bytes(4, "little"))

    def _wr(self, uc, access, addr, size, value, _):
        if addr == CCR1: self.ccr1 = value & 0xFFFF
        elif addr == SR: self.sr &= value

    def run(self, n, work=(), t0=0, inject=None, period=3500):
        self.t = t0 * Q; self.ccr1 = (t0 + 50) & 0xFFFF; self.sr = 0; self.starts = []; self.work = list(work); self.n_max = n
        self.inject = inject or {}; self.after = -1; self.period = period
        self.u.reg_write(UC_ARM_REG_SP, 0x20004FF0)
        self.u.emu_start(self.loop_a | 1, 0, count=50_000_000)
        return [b - a for a, b in zip(self.starts, self.starts[1:])]


def lost(iv, period_ticks, work=()):
    """Indices of intervals that contain one extra timer revolution beyond what the work explains."""
    out = []
    for i, d in enumerate(iv):
        w = work[i] if i < len(work) else 100
        if d >= max(period_ticks, w) + 60000: out.append(i)
    return out


def scenarios(elf, nm):
    s = Sched(elf, nm); P = 3500; PT = 2 * P; res = {}
    N = [100 * Q] * 3
    # 1 normal scheduling
    iv = s.run(40); res["normal"] = {"intervals": sorted(set(iv[2:])), "lost": lost(iv, PT), "starts": s.starts}
    # 2 race sweep: one callback whose work puts the new deadline at every sub-tick offset around the CCR1 update
    sweep = []
    for w in range((PT - 6) * Q, (PT + 2) * Q):
        iv = s.run(7, work=N + [w]); L = lost(iv, PT, [100, 100, 100, w // Q])
        sweep.append((w, bool(L)))
    lc = [w for w, l in sweep if l]
    res["race_sweep"] = {"cases": len(sweep), "lost": len(lc), "lost_work_subticks": [min(lc), max(lc)] if lc else []}
    # 3 wraparound: the same sweep (coarser) at start phases that put CCR1 across 0xFFFF -> 0
    wrap = []
    for t0 in (65536 - 7000 * 3 - 70, 65536 - 7000 * 3 - 53, 65536 - 7000 * 2 - 61):
        for w in range((PT - 6) * Q, (PT + 2) * Q, 3):
            iv = s.run(7, work=N + [w], t0=t0); wrap.append(bool(lost(iv, PT, [100, 100, 100, w // Q])))
    res["wraparound"] = {"cases": len(wrap), "lost": sum(wrap)}
    # 4 late callback recovery: work 1.5 periods, then normal; the schedule keeps its phase
    iv = s.run(10, work=N + [int(1.5 * PT) * Q])
    res["late_recovery"] = {"intervals": iv, "lost": lost(iv, PT, [100, 100, 100, int(1.5 * PT)]),
                            "deadline_phase_kept": sum(iv[3:8]) == 5 * PT}
    # 5 interrupt timing: a delay injected at every instruction offset of the scheduling block, deadlines near CNT
    inj = []
    for w in range((PT - 3) * Q, (PT + 1) * Q, 7):
        for off in range(1, 32):
            for j in (5, 18, 40, 90):
                iv = s.run(6, work=N + [w], inject={off: j}); inj.append(bool(lost(iv, PT, [100, 100, 100, w // Q])))
    res["interrupt_injection"] = {"cases": len(inj), "lost": sum(inj)}
    # 6 zero difference
    res["zero_diff"] = zero_diff(s, PT)
    return res


def zero_diff(s, PT):
    """Sub-tick offsets where diff (CCR1 - CNT, computed after the CCR1 update) is exactly 0, and their outcome."""
    hits = []; N = [100 * Q] * 3
    for w in range((PT - 6) * Q, (PT + 2) * Q):
        cap = {}

        def wr(uc, access, addr, size, value, _):
            if addr == CCR1 and len(s.starts) == 4: cap["ccr"] = value & 0xFFFF

        def rd(uc, access, addr, size, value, _):
            if addr == CNT and "ccr" in cap and "cnt" not in cap: cap["cnt"] = (s.t // Q) & 0xFFFF
        h1 = s.u.hook_add(UC_HOOK_MEM_WRITE, wr, begin=CCR1, end=CCR1); h2 = s.u.hook_add(UC_HOOK_MEM_READ, rd, begin=CNT, end=CNT)
        iv = s.run(6, work=N + [w])
        s.u.hook_del(h1); s.u.hook_del(h2)
        if cap.get("cnt") is not None and cap["cnt"] == cap["ccr"]:
            hits.append(bool(lost(iv, PT, [100, 100, 100, w // Q])))
    return {"cases": len(hits), "lost": sum(hits)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--elf", action="append", required=True); ap.add_argument("--nm", required=True); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    res = {}
    for spec in a.elf:
        n, p = spec.split("=", 1); res[n] = scenarios(p, a.nm)
    res["_note"] = "Compiled loop() executed in Unicorn with a TIMER2 model (1 tick per instruction). Offline; not hardware timing."
    Path(a.out).write_text(json.dumps(res, indent=1) + "\n")
    for n, r in res.items():
        if n.startswith("_"): continue
        print(n, json.dumps({k: (v if k != "late_recovery" else {"lost": v["lost"], "phase": v["deadline_phase_kept"]}) for k, v in r.items()}))


if __name__ == "__main__":
    main()
