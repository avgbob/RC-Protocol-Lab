#!/usr/bin/env python3
"""Alternative TIMER2 models for the compiled loop() scheduler (independent of hopdiag-usb-audit/tools/emu_scheduler.py).

Differences from the original emulator:
  * time is counted in CPU cycles (72 MHz), one timer tick = 36 cycles (PSC 35);
  * each instruction costs cycles by class (CYCLES below: loads/stores 2, multi-register transfers 1+n, taken
    branches 3, divisions 6, flash wait states folded in as +0 sequential / +2 on taken branches): a second
    cost model next to the original 'one sub-tick per instruction';
  * two compare semantics:
      EDGE   CC1IF is set when CNT changes to the CCR1 value (the original model's assumption)
      LEVEL  CC1IF is set on every cycle in which CNT == CCR1, so clearing it while CNT still equals CCR1, or
             writing CCR1 equal to CNT, sets it again at once
    The STM32F1 reference manual describes a match between counter and CCR1; whether a flag cleared during the
    matching tick is set again is not stated there. These two models bracket that uncertainty.
The callback stub returns the period and consumes 'work' cycles. Every scenario sweeps the work so that the new
deadline lands at every cycle position around the compare update."""
import argparse, json, re, subprocess
from pathlib import Path
from elftools.elf.elffile import ELFFile
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_LR, UC_ARM_REG_SP, UC_ARM_REG_R0

TIM2 = 0x40000000; CNT, SR, CCR1 = TIM2 + 0x24, TIM2 + 0x10, TIM2 + 0x34
STUB = 0x0807FE00; T = 36


def cost(ins):
    m = ins.mnemonic
    if m.startswith(("ldm", "stm", "push", "pop")): return 1 + max(1, ins.op_str.count(",") + 1)
    if m.startswith(("ldr", "str")): return 2
    if m.startswith(("udiv", "sdiv")): return 6
    if m.startswith(("b", "cb", "tb")) and m not in ("bic", "bics"): return 3     # assume taken (pipeline refill + flash)
    return 1


class Machine:
    def __init__(self, elf, semantics, weighted):
        self.sem, self.weighted = semantics, weighted
        self.u = u = Uc(UC_ARCH_ARM, UC_MODE_THUMB); self.md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
        for b, s in ((0x08000000, 0x80000), (0x20000000, 0x10000), (0x40000000, 0x30000), (0xE0000000, 0x100000)): u.mem_map(b, s)
        self.sym = {}
        with open(elf, "rb") as f:
            e = ELFFile(f)
            for s in e.iter_segments():
                if s["p_type"] == "PT_LOAD" and s["p_filesz"]: u.mem_write(s["p_vaddr"], s.data())
            for s in e.get_section_by_name(".symtab").iter_symbols():
                if s.name: self.sym.setdefault(s.name, s["st_value"] & ~1 if s["st_info"]["type"] == "STT_FUNC" else s["st_value"])
        u.mem_write(self.sym["remote_callback"], (STUB | 1).to_bytes(4, "little"))
        u.mem_write(self.sym["protocol_flags2"], bytes([1 << 5])); u.mem_write(self.sym["protocol_flags"], bytes([0x80]))
        self.ret = {self.sym[n] for n in ("_Z10Update_Allv", "_Z11p51_servicev") if n in self.sym}
        self.ccost = {}
        u.hook_add(UC_HOOK_CODE, self._code)
        u.hook_add(UC_HOOK_MEM_READ, self._rd, begin=TIM2, end=TIM2 + 0x100)
        u.hook_add(UC_HOOK_MEM_WRITE, self._wr, begin=TIM2, end=TIM2 + 0x100)

    # -------- timer
    def cnt(self, c=None): return ((self.c if c is None else c) // T) & 0xFFFF

    def advance(self, n):
        a, b = self.c, self.c + n
        if self.sem == "EDGE":
            ta, tb = a // T, b // T
            if tb > ta and ((self.ccr - ta - 1) & 0xFFFF) < tb - ta: self.sr |= 2
        else:  # LEVEL: any cycle in (a, b] with CNT == CCR1
            if b // T - a // T >= 0x10000 or self.cnt(a) == self.ccr or ((self.ccr - self.cnt(a)) & 0xFFFF) <= (b // T - a // T): self.sr |= 2
        self.c = b

    def _code(self, uc, addr, size, _):
        if addr == STUB:
            k = len(self.starts); self.starts.append(self.c // T)
            if k >= self.n: uc.emu_stop(); return
            self.advance(self.work[k] if k < len(self.work) else 100 * T)
            uc.reg_write(UC_ARM_REG_R0, self.period); uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR)); return
        if addr in self.ret:
            uc.reg_write(UC_ARM_REG_R0, 0); uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR)); return
        if self.weighted:
            c = self.ccost.get(addr)
            if c is None:
                ins = next(self.md.disasm(bytes(uc.mem_read(addr, size)), addr, 1), None); c = self.ccost[addr] = cost(ins) if ins else 1
        else: c = T // T   # one cycle per instruction
        if self.inject and self.after is not None:
            self.after += 1
            j = self.inject.get(self.after)
            if j: self.advance(j)
        self.advance(c)

    def _rd(self, uc, access, addr, size, value, _):
        if addr == CNT: uc.mem_write(CNT, self.cnt().to_bytes(4, "little"))
        elif addr == SR:
            if not self.sr & 2:      # idle wait: jump to just before the next match
                d = (self.ccr - self.cnt()) & 0xFFFF or 0x10000
                tgt = ((self.c // T) + d) * T - 2 * T
                if tgt > self.c: self.c = tgt
            uc.mem_write(SR, self.sr.to_bytes(4, "little"))
        elif addr == CCR1: uc.mem_write(CCR1, self.ccr.to_bytes(4, "little"))

    def _wr(self, uc, access, addr, size, value, _):
        if addr == CCR1:
            self.ccr = value & 0xFFFF
            if self.sem == "LEVEL" and self.cnt() == self.ccr: self.sr |= 2
        elif addr == SR:
            self.sr &= value
            if self.sem == "LEVEL" and self.cnt() == self.ccr: self.sr |= 2

    def run(self, n, work=(), t0=0, period=3500, inject=None):
        self.c = t0 * T; self.ccr = (t0 + 50) & 0xFFFF; self.sr = 0; self.starts = []; self.n = n; self.work = list(work)
        self.period = period; self.inject = inject; self.after = None
        if inject:
            orig = self.advance
        self.u.reg_write(UC_ARM_REG_SP, 0x20004FF0)
        self.u.emu_start(self.sym["loop"] | 1, 0, count=20_000_000)
        return [b - a for a, b in zip(self.starts, self.starts[1:])]


def lost(iv): return [i for i, d in enumerate(iv) if d > 60000]


def study(elf, semantics, weighted):
    m = Machine(elf, semantics, weighted); P = 3500; PT = 2 * P; N = [100 * T] * 3; r = {}
    iv = m.run(30); r["normal_intervals"] = sorted(set(iv[2:])); r["normal_starts"] = m.starts
    cases = 0; bad = 0
    for w in range((PT - 6) * T, (PT + 2) * T):
        iv = m.run(7, N + [w]); cases += 1; bad += bool(lost(iv))
    r["race_sweep"] = {"cases": cases, "lost": bad}
    cases = 0; bad = 0
    for t0 in (65536 - 7000 * 3 - 70, 65536 - 7000 * 3 - 53):
        for w in range((PT - 6) * T, (PT + 2) * T, 3):
            iv = m.run(7, N + [w], t0=t0); cases += 1; bad += bool(lost(iv))
    r["wraparound"] = {"cases": cases, "lost": bad}
    iv = m.run(10, N + [int(1.5 * PT) * T]); r["late_recovery"] = {"lost": lost(iv), "phase_kept": sum(iv[3:8]) == 5 * PT}
    # long callbacks (period >= 0x8000 ticks, as HOPDIAG frozen gaps of up to 30 ms) made late by 1..40 ticks
    cases = 0; bad = 0
    for late in range(0, 40 * T, 7):
        iv = m.run(6, [100 * T] * 3 + [30000 * 2 * T + late], period=30000); cases += 1; bad += bool([d for d in iv if d > 60000 + 65536 - 1000])
    r["overrun_of_long_period_30ms"] = {"cases": cases, "lost": bad, "note": "callback overruns its own >=16.4 ms period: 16-bit late detection disabled (pre-existing MULTI limitation)"}
    return r


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--elf", action="append", required=True); ap.add_argument("--out", required=True)
    a = ap.parse_args(); res = {}
    for spec in a.elf:
        n, p = spec.split("=", 1)
        for sem in ("EDGE", "LEVEL"):
            for w in (False, True):
                k = f"{n}/{sem}/{'weighted' if w else 'cpi1'}"; res[k] = study(p, sem, w)
                print(k, {x: y for x, y in res[k].items() if x not in ("normal_starts",)})
    Path(a.out).write_text(json.dumps(res, indent=1) + "\n")


if __name__ == "__main__":
    main()
