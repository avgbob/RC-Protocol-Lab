#!/usr/bin/env python3
"""Execute the compiled F35 FLIGHT_SEND callback of a firmware ELF in a Cortex-M3 emulator (unicorn) and count
what runs between SGF22_callback() entry and the end of the payload write (the TX launch trigger: CE is held
active on the IRX4 Plus, so the radio starts transmitting when the payload write completes).

Counts: Thumb instructions executed, flash-resident instructions, SPI data-register writes (bytes clocked to the
radio), calls to micros(), and instructions per function. Peripherals are stubbed: SPI status always ready, timer
and SysTick advance with the instruction count. The radio work (SPI bytes) and the instruction path are what this
measures; it is not a cycle-accurate model of the STM32F103 (flash wait states, prefetch, SPI clock).

usage: send_path_emu.py ELF NAME [--measuring] [--pos 0|1] [--json]
"""
import argparse, bisect, json, sys
from elftools.elf.elffile import ELFFile
from elftools.elf.sections import SymbolTableSection
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0

MAGIC = 0x0807FFF0
SPI_BASES = (0x40013000, 0x40003800, 0x40003C00)


def load(path):
    f = open(path, 'rb'); elf = ELFFile(f)
    syms = {}
    for s in elf.iter_sections():
        if isinstance(s, SymbolTableSection):
            for y in s.iter_symbols():
                if y['st_value'] and y.name:
                    syms.setdefault(y.name, (y['st_value'], y['st_size'], y['st_info']['type']))
    segs = [(p['p_vaddr'], p.data()) for p in elf.iter_segments() if p['p_type'] == 'PT_LOAD' and p['p_filesz']]
    funcs = sorted((v[0] & ~1, v[1], n) for n, v in syms.items() if v[2] == 'STT_FUNC' and v[1])
    return syms, segs, funcs


def demangle_guess(n):
    return n


def find(syms, *names):
    for n in names:
        for k, v in syms.items():
            if k == n or (n.startswith('_Z') is False and (k.endswith(n) or n in k)):
                return k, v
    raise KeyError(names)


def run(path, measuring, pos, state=4):
    syms, segs, funcs = load(path)
    fstarts = [f[0] for f in funcs]
    def fname(pc):
        i = bisect.bisect_right(fstarts, pc) - 1
        if i >= 0 and funcs[i][0] <= pc < funcs[i][0] + funcs[i][1]:
            return funcs[i][2]
        return '?'
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    uc.mem_map(0x08000000, 0x80000); uc.mem_map(0x20000000, 0x10000)
    uc.mem_map(0x40000000, 0x30000); uc.mem_map(0xE0000000, 0x100000)
    for va, data in segs:
        uc.mem_write(va, data)
    def w8(name, v):
        a = syms[name][0]; uc.mem_write(a, bytes([v & 0xFF]))
    def w16(name, v):
        a = syms[name][0]; uc.mem_write(a, int(v).to_bytes(2, 'little'))
    def sym(sub):
        c = [k for k in syms if k.endswith(sub)]
        return c[0] if c else None
    w8('sub_protocol', 5)                      # SGF22_F35
    w8(sym('9F35_state'), state)               # 4 = F35_FLIGHT_SEND, 5 = F35_FLIGHT_WAIT_TX
    w8('packet_count', pos)
    w16('bind_counter', 0xFFFF)
    if measuring:
        if sym('13F35C_run_left'):
            w16(sym('13F35C_run_left'), 1000); w8(sym('9F35C_meas'), 1)
        if sym('16F35_cal_run_left'):
            w16(sym('16F35_cal_run_left'), 1000)
    st = dict(n=0, spi_w=0, micros=0, per={}, pre={}, t=0, trig=None, in_pay=0, pay_lr=None, pay_n=0, spi_w_pay=0)
    mic_set = {v[0] & ~1 for k, v in syms.items() if 'micros' in k and 'delay' not in k.lower() and v[2] == 'STT_FUNC'}
    pay = [k for k in syms if 'XN297_WriteEnhancedPayload' in k][0]
    pay_a = syms[pay][0] & ~1

    def code(uc, addr, size, _):
        st['n'] += 1
        fn = fname(addr); st['per'][fn] = st['per'].get(fn, 0) + 1
        if st['trig'] is None: st['pre'][fn] = st['pre'].get(fn, 0) + 1
        if addr in mic_set: st['micros'] += 1
        if addr == pay_a and st['pay_lr'] is None:
            st['pay_lr'] = uc.reg_read(UC_ARM_REG_LR) & ~1; st['pay_n0'] = st['n']; st['spi0'] = st['spi_w']
        if st['pay_lr'] is not None and st['trig'] is None and addr == st['pay_lr']:
            st['trig'] = st['n']; st['spi_trig'] = st['spi_w']; st['pay_n'] = st['n'] - st['pay_n0']
            st['spi_w_pay'] = st['spi_w'] - st['spi0']
        if addr == MAGIC:
            uc.emu_stop()
        if st['n'] > 2_000_000:
            uc.emu_stop()

    def rd(uc, access, addr, size, value, _):
        t = st['n'] * 4 // 3                     # ~1.33 cycles per instruction
        base = addr & ~0xFF
        off = addr & 0xFF
        if base in SPI_BASES and off == 0x08:
            uc.mem_write(addr, (0x0003).to_bytes(4, 'little'))      # TXE | RXNE, not busy
        elif base in SPI_BASES and off == 0x0C:
            uc.mem_write(addr, (0x0E).to_bytes(4, 'little'))
        elif addr in (0x40000024, 0x40000424, 0x40012C24, 0x40000824):  # timer CNT: 0.5 us ticks
            uc.mem_write(addr, ((t // 36) & 0xFFFF).to_bytes(4, 'little'))
        elif addr == 0xE000E018:                                     # SysTick VAL (down-counter, 72 MHz / 1 ms)
            uc.mem_write(addr, (71999 - (t % 72000)).to_bytes(4, 'little'))
        elif addr == 0xE000ED04:
            uc.mem_write(addr, b'\0\0\0\0')

    def wr(uc, access, addr, size, value, _):
        if (addr & ~0xFF) in SPI_BASES and (addr & 0xFF) == 0x0C:
            st['spi_w'] += 1
            if st.get('first_spi') is None: st['first_spi'] = st['n']

    uc.hook_add(UC_HOOK_CODE, code)
    uc.hook_add(UC_HOOK_MEM_READ, rd, begin=0x40000000, end=0x4002FFFF)
    uc.hook_add(UC_HOOK_MEM_READ, rd, begin=0xE0000000, end=0xE00FFFFF)
    uc.hook_add(UC_HOOK_MEM_WRITE, wr, begin=0x40000000, end=0x4002FFFF)
    cb = syms['_Z14SGF22_callbackv'][0]
    uc.reg_write(UC_ARM_REG_SP, 0x2000FF00); uc.reg_write(UC_ARM_REG_LR, MAGIC | 1)
    uc.mem_write(MAGIC, b'\x00\xbf\x00\xbf')
    uc.emu_start(cb | 1, MAGIC, count=3_000_000)
    ret = uc.reg_read(UC_ARM_REG_R0) & 0xFFFF
    top = sorted(((v, k) for k, v in st['per'].items()), reverse=True)
    return dict(state=state, instr_to_first_spi_write=st.get('first_spi'), elf=path, measuring=measuring, packet_count=pos, instr_to_trigger=st['trig'],
                instr_in_payload_write=st['pay_n'], instr_before_payload_write=(st['trig'] or 0) - st['pay_n'],
                spi_bytes_to_trigger=st.get('spi_trig'), spi_bytes_in_payload_write=st['spi_w_pay'],
                micros_calls=st['micros'], instr_total=st['n'], returned=ret,
                per_function=[(k, v) for v, k in top[:25]], per_function_to_trigger=dict(st['pre']))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('elf'); ap.add_argument('--measuring', action='store_true')
    ap.add_argument('--pos', type=int, default=0); ap.add_argument('--json', action='store_true')
    ap.add_argument('--state', type=int, default=4, help='4 = FLIGHT_SEND (default), 5 = FLIGHT_WAIT_TX (first check)')
    a = ap.parse_args()
    r = run(a.elf, a.measuring, a.pos, a.state)
    if a.json:
        print(json.dumps(r, indent=1))
    else:
        print({k: v for k, v in r.items() if k != 'per_function'})
        for k, v in r['per_function']:
            print(f'  {v:6d}  {k}')
