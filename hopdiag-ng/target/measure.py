#!/usr/bin/env python3
"""Instruction counts and stack depth per callback, Cortex-M3 Thumb-2 code built by the MULTI-Module's compiler,
executed in an emulator (unicorn). EMULATION, not hardware: instruction counts are exact for the code path taken;
time is only an estimate (72 MHz, 1 to 2 cycles per instruction for STM32F103 flash with prefetch).

  measure.py ENGINE_ELF REFERENCE_ELF OUT.md

Same scripted radio inputs for both images: TX complete at first poll, a reply on every second listen (F35 status
byte), legacy telemetry replies, F35 bind acknowledged after 3 A0 packets."""
import sys
from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_R0, UC_ARM_REG_R1

RET = 0x08000100            # inside the mapped gap below the image: return trap
SP0 = 0x20005000


class Image:
    def __init__(self, path):
        self.f = ELFFile(open(path, "rb"))
        self.sym = {s.name: s["st_value"] for s in self.f.get_section_by_name(".symtab").iter_symbols() if s.name}
        self.mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        self.mu.mem_map(0x08000000, 0x20000)
        self.mu.mem_map(0x20000000, 0x5000)
        for seg in self.f.iter_segments():
            if seg["p_type"] == "PT_LOAD" and seg["p_filesz"]:
                self.mu.mem_write(seg["p_paddr"], seg.data())
        self.count = 0
        self.min_sp = SP0
        self.mu.hook_add(UC_HOOK_CODE, self._hook)

    def _hook(self, mu, addr, size, _):
        self.count += 1
        sp = mu.reg_read(UC_ARM_REG_SP)
        if sp < self.min_sp:
            self.min_sp = sp

    def call(self, name, *args):
        mu = self.mu
        for i, a in enumerate(args):
            mu.reg_write(UC_ARM_REG_R0 + i, a)
        mu.reg_write(UC_ARM_REG_SP, SP0)
        mu.reg_write(UC_ARM_REG_LR, RET | 1)
        self.count, self.min_sp = 0, SP0
        mu.emu_start(self.sym[name] | 1, RET, count=2_000_000)
        return mu.reg_read(UC_ARM_REG_R0), self.count, SP0 - self.min_sp

    def poke(self, name, data):
        self.mu.mem_write(self.sym[name], bytes(data))


def scenario(img, which, bind, n=1200):
    """returns per returned-delay class (instructions list), load cost, max stack"""
    _, load_ins, load_stack = img.call("t_load", which, bind)
    img.poke("io_flags", [1, 0, 0, 0])
    per, stack, listens, a0 = [], 0, 0, 0
    for k in range(n):
        # replies: F35 bind ack after the 3rd A0 listen, then a status byte on every second listen; legacy every 4th
        rx = 0
        if which == 0:
            listens += 1
            rx = 2 if (listens % 2 == 0) else 0
            img.poke("io_rxlen", [1 if listens > 12 else 0])
            img.poke("io_rx", [0x81])
        else:
            rx = 2 if k % 16 == 0 else 0
            img.poke("io_rxlen", [3])
            img.poke("io_rx", [0x2F, 0x6A, 0])
        img.poke("io_flags", [1 | rx, 0, 0, 0])
        d, ins, st = img.call("t_cb")
        per.append((d, ins))
        stack = max(stack, st)
    return per, load_ins, load_stack, stack


def main():
    eng, ref, out = Image(sys.argv[1]), Image(sys.argv[2]), sys.argv[3]
    rows = []
    for which, name, bind in ((0, "F35 V13 (bind, then flight)", 1), (0, "F35 V13 (no bind)", 0),
                              (1, "SGF22 F22 (autobind, then data)", 1), (2, "SGF22 J20", 1)):
        pe, le, se, ste = scenario(eng, which, bind)
        pr, lr, sr, str_ = scenario(ref, which, bind)
        ie = [i for _, i in pe]
        ir = [i for _, i in pr]
        same_delays = [d for d, _ in pe] == [d for d, _ in pr]
        rows.append((name, max(ie), sum(ie) / len(ie), max(ir), sum(ir) / len(ir), le, lr, ste, str_, same_delays))
    with open(out, "w") as f:
        f.write("# Target measurements (Cortex-M3 emulation, not hardware)\n\n"
                "Compiler: arm-none-eabi-gcc 8.3.1 (the MULTI-Module board package), -Os, Thumb-2, Cortex-M3. "
                "Emulator: unicorn. Counts are instructions executed per callback, exact for the path taken; "
                "time estimated at 72 MHz with 1 to 2 cycles per instruction. 1200 callbacks per scenario. "
                "XN297 functions are volatile-memory stand-ins in BOTH images (no SPI): the real radio calls add the same "
                "cost to both.\n\n")
        f.write("| scenario | engine max instr | engine mean | driver max instr | driver mean | engine max est. us | "
                "init/decode instr (engine / driver) | stack bytes (engine / driver) | identical delay sequence |\n"
                "|---|---|---|---|---|---|---|---|---|\n")
        for r in rows:
            f.write("| %s | %d | %.0f | %d | %.0f | %.1f-%.1f | %d / %d | %d / %d | %s |\n" % (
                r[0], r[1], r[2], r[3], r[4], r[1] / 72, 2 * r[1] / 72, r[5], r[6], r[7], r[8], "yes" if r[9] else "NO"))
    print(open(out).read())


if __name__ == "__main__":
    main()
