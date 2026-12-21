"""Reviewer's own emulator for the P51 control images. Independent of takeover/verification/usbctl3_emu.py.

Differences that matter: the libmaple USB code is NOT modelled. The image's compiled usb_cdcacm_rx/tx/peek/
data_available, vcomDataRxCb, vcomDataTxCb, usbNoDataSetup, usbReset and USBSerial::operator bool are executed; only
the USB peripheral (endpoint STAT toggles, packet memory) and the host are modelled. Interrupts can be taken at ANY
instruction boundary where PRIMASK is clear. Radio side: Update_All/protocol_init are modelled from
Multiprotocol.ino:852-972, 1250-1340, 1498-1526 (they poll a serial DMA buffer and the RF chip); SGF22_init() is the
compiled function. Counts are instructions, never time."""
import re, struct, subprocess, os
from unicorn import Uc, UcError, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_INVALID
from unicorn.arm_const import *
from elftools.elf.elffile import ELFFile
NM = os.environ['NM']; RET = 0x0807FF00; SP0 = 0x20004F00
F_CHANGE, F_AUTOBIND, F_BINDDONE, F2_PREV, F2_WAIT = 0x02, 0x10, 0x80, 0x40, 0x80
CFGHASH = {0: 'fb75353a', 1: '09b284ef', 4: '8ac7be0a'}

def frame(b, end='\r\n'):
    x = 0
    for c in b.encode(): x ^= c
    return (f'{b}*{x:02X}' + end).encode()

_sym = {}
def symbols(elf):
    if elf not in _sym:
        d = {}
        for l in subprocess.run([NM, '-C', elf], capture_output=True, text=True, check=True).stdout.splitlines():
            m = re.match(r'([0-9a-f]{8}) (\w) (.*)$', l)
            if m: d.setdefault(m[3], []).append((int(m[1], 16), m[2]))
        _sym[elf] = d
    return _sym[elf]

class FW:
    def __init__(s, elf, autobind=False, host_reads=True, rx=0, option=2):
        s.elf = elf; s.d = symbols(elf); s.host_reads = host_reads
        u = s.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS); u.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_M3)
        u.mem_map(0x08000000, 0x80000); u.mem_map(0x20000000, 0x5000); u.mem_map(0x40000000, 0x5000)
        u.mmio_map(0x40005000, 0x1000, s._rd, None, s._wr, None); u.mem_map(0x40006000, 0x2A000)
        u.mem_map(0x22000000, 0x02000000); u.mem_map(0x42000000, 0x02000000)       # bit-band aliases (written, not mirrored)
        s.tick = 0; u.mmio_map(0xE000E000, 0x1000, s._scs, None, lambda *a: None, None)   # SysTick counts down per read
        with open(elf, 'rb') as f:
            for g in ELFFile(f).iter_segments():
                if g['p_type'] == 'PT_LOAD' and g['p_filesz']: u.mem_write(g['p_vaddr'], g.data())
        u.mem_write(0x40003808, b'\x03\0\0\0')        # SPI2 SR: TXE | RXNE, so RF-chip transfers complete
        s.regs = {}; s.n = 0; s.maxn = 0; s.minsp = SP0; s.inj = None; s.fired = 0
        u.hook_add(UC_HOOK_CODE, s._step)
        u.hook_add(UC_HOOK_MEM_INVALID, s._bad)
        s.host = bytearray(); s.outq = []; s.lines = []; s.raw = bytearray(); s.other = 0
        s.t = 1000; s.ms(1000); s.restarts = 0; s.ctl_restarts = 0; s.rf = True; s.events = []; s.log = []
        s.w32('pInformation', s.a('Device_Info', 'B')); s.w32('pProperty', s.a('Device_Property', 'V'))
        s.wb('transmitting', 0xFF, 'b')
        reg = '__wrap_usb_cdcacm_set_hooks' if '__wrap_usb_cdcacm_set_hooks' in s.d else 'usb_cdcacm_set_hooks'
        s.call(reg, 2, s.a('ifaceSetupHook(unsigned int, void*)') | 1)
        s.isr('usbReset'); s.configure(); s.line_state(1)
        for k, v in (('protocol', 97), ('sub_protocol', 5), ('option', option), ('RX_num', rx)): s.wb(k, v)
        s.wb('protocol_flags', F_BINDDONE | F_CHANGE | (F_AUTOBIND if autobind else 0)); s.wb('protocol_flags2', 0)
        s.bindreq = False; s.protocol_init()
    # -- memory
    def a(s, n, t=None):
        L = s.d[n]
        if t: L = [q for q in L if q[1] == t] or L
        return L[0][0]
    def r(s, n, k=1, t=None, off=0): return int.from_bytes(s.u.mem_read(s.a(n, t)+off, k), 'little')
    def wb(s, n, v, t=None): s.u.mem_write(s.a(n, t), bytes([v & 255]))
    def w32(s, n, v, t=None): s.u.mem_write(s.a(n, t), struct.pack('<I', v & 0xFFFFFFFF))
    def ms(s, t): s.t = t; s.w32('systick_uptime_millis', t)
    # -- USB peripheral: EPnR write semantics (STAT/DTOG toggle, CTR write-0-clear)
    def _rd(s, u, off, size, d): return s.regs.get(off, 0)
    def _scs(s, u, off, size, d): s.tick += 720; return (71999 - s.tick % 72000) if off == 0x18 else 0
    def _wr(s, u, off, size, v, d):
        if 0xC00 <= off < 0xC20:
            o = s.regs.get(off, 0); s.regs[off] = ((o ^ v) & 0x7070) | (v & 0x070F) | (o & v & 0x8080)
        else: s.regs[off] = v
    def stat(s, ep, rx): return (s.regs.get(0xC00+4*ep, 0) >> (12 if rx else 4)) & 3
    def setstat(s, ep, rx, v):
        sh = 12 if rx else 4; o = s.regs.get(0xC00+4*ep, 0); s.regs[0xC00+4*ep] = o & ~(3 << sh) | v << sh
    def _bad(s, u, acc, addr, size, v, d):
        s.bad = (hex(addr), hex(u.reg_read(UC_ARM_REG_PC))); print('unmapped', s.bad); return False
    # -- execution
    def _step(s, u, addr, size, _):
        s.n += 1
        if s.inj and s.n > s.inj[0] and not u.reg_read(UC_ARM_REG_PRIMASK): u.emu_stop()
        sp = u.reg_read(UC_ARM_REG_SP)
        if not s.inisr and sp < s.minsp: s.minsp = sp          # main-loop stack only
    def _run(s, addr, args=(), sp=SP0):
        u = s.u
        for q, v in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2), args): u.reg_write(q, v)
        u.reg_write(UC_ARM_REG_SP, sp); u.reg_write(UC_ARM_REG_LR, RET | 1); u.emu_start(addr | 1, RET, count=4_000_000)
    def call(s, name, *args, inject=None):
        """inject = (k, fn): take fn() as an interrupt at the first unmasked boundary after k instructions."""
        u = s.u; s.n = 0; s.inj = inject; s._run(s.a(name), args)
        pc = u.reg_read(UC_ARM_REG_PC) & ~1
        if s.inj and pc != RET:
            fn = s.inj[1]; s.inj = None; n = s.n; ctx = u.context_save(); sp = u.reg_read(UC_ARM_REG_SP); s._isp = (sp-0x20) & ~7
            fn(); s._isp = None; u.context_restore(ctx); s.n = n; s.fired += 1
            u.emu_start(pc | 1, RET, count=4_000_000)
        s.inj = None
        assert u.reg_read(UC_ARM_REG_PC) & ~1 == RET, hex(u.reg_read(UC_ARM_REG_PC))
        return s.n
    _isp = None; inisr = False
    def isr(s, name, *args): n = s.n; j = s.inj; s.inj = None; s.inisr = True; s._run(s.a(name), args, s._isp or SP0-0x800); s.inisr = False; s.n = n; s.inj = j
    # -- USB events
    def state(s): return s.u.mem_read(s.r('USBLIB', 4)+12, 1)[0]
    def configure(s): s.u.mem_write(s.r('USBLIB', 4)+12, b'\x05')
    def bus_reset(s): s.isr('usbReset'); s.outq.clear()
    def line_state(s, v):
        i = s.a('Device_Info', 'B'); s.u.mem_write(i, bytes([0x21, 0x22, v, v])); s.isr('usbNoDataSetup', 0x22)
    def write(s, data):
        data = data if isinstance(data, (bytes, bytearray)) else data.encode()
        s.outq += [data[i:i+64] for i in range(0, len(data), 64)]
    def out_packet(s):
        """one OUT transaction, accepted only if the endpoint is VALID; the hardware then sets NAK"""
        if not s.outq or s.stat(3, True) != 3 or s.state() != 5: return False
        p = s.outq.pop(0); s.u.mem_write(0x40006000+2*(3*8+6), struct.pack('<I', len(p)))
        q = p+b'\0'; s.u.mem_write(0x40006000+2*0x110, b''.join(q[i:i+2]+b'\0\0' for i in range(0, len(p), 2)))
        s.setstat(3, True, 2); s.isr('vcomDataRxCb'); return True
    def in_packet(s):
        """one IN transaction: only when the host polls and the endpoint is VALID"""
        if s.stat(1, False) != 3 or s.state() != 5: return False
        n = struct.unpack('<I', s.u.mem_read(0x40006000+2*(1*8+2), 4))[0] & 0x3FF
        b = s.u.mem_read(0x40006000+2*0xC0, 4*((n+1)//2)); s.host += b''.join(bytes(b[i:i+2]) for i in range(0, len(b), 4))[:n]
        s.setstat(1, False, 2); s.isr('vcomDataTxCb'); return True
    def usb(s, k=6):
        for _ in range(k):
            a = s.out_packet(); b = s.host_reads and s.in_packet()
            if not a and not b: break
        s.take()
    def take(s):
        while b'\n' in s.host:
            l, _, rest = bytes(s.host).partition(b'\n'); s.host = bytearray(rest); l = l.decode('latin-1').strip('\r')
            if l.startswith('Z,'): s.lines.append(l)
            elif 'Z,' in l: s.lines.append(l[l.index('Z,'):]); s.other += 1
    # -- radio
    def fl(s, on=0, off=0): s.wb('protocol_flags', (s.r('protocol_flags') | on) & ~off)
    def fl2(s, on=0, off=0): s.wb('protocol_flags2', (s.r('protocol_flags2') | on) & ~off)
    def protocol_init(s):
        f, f2 = s.r('protocol_flags'), s.r('protocol_flags2')
        s.rf = False
        if f & F_AUTOBIND and not f2 & F2_PREV and not s.bindreq: s.fl2(on=F2_WAIT); return
        s.fl2(off=F2_WAIT); s.fl(off=F_CHANGE)
        if s.r('protocol') == 97: s.call('SGF22_init()')
        s.rf = True; s.restarts += 1
    def update_all(s):
        radio = bool(s.events)
        for e, v in s.events:
            if e == 'model':
                for k in ('protocol', 'sub_protocol', 'RX_num'):
                    if k in v: s.wb(k, v[k])
                if 'autobind' in v: s.fl(on=F_AUTOBIND) if v['autobind'] else s.fl(off=F_AUTOBIND)
                s.bindreq = bool(v.get('bind')); s.fl(on=F_CHANGE); s.fl2(off=F2_WAIT)
                s.fl(off=F_BINDDONE) if s.bindreq or s.r('protocol_flags') & F_AUTOBIND else s.fl(on=F_BINDDONE)
            elif e == 'bind': s.bindreq = True; s.fl(on=F_CHANGE, off=F_BINDDONE)
            elif e == 'bind_end': s.bindreq = False; s.fl(on=F_BINDDONE)
            elif e == 'option': s.wb('option', v)
        s.events = []
        if s.r('protocol_flags') & F_CHANGE:
            s.log.append(('restart', 'radio' if radio else 'control', s.t)); s.ctl_restarts += not radio; s.protocol_init()
    def service(s, inject=None):
        n = s.call('p51_service()', inject=inject); s.maxn = max(s.maxn, n); return n
    def idle(s, k=1, ms=4, svc=2):
        for _ in range(k):
            s.ms(s.t+ms); s.update_all()
            if s.r('protocol_flags2') & F2_WAIT or not s.rf: s.usb(); continue      # loop() spins in Update_All: no service
            for _ in range(svc): s.usb(); s.service()
        s.usb()
    # -- control helpers
    def S(s): return s.a('p51ctl::S')
    @staticmethod
    def code(l): return l.split(',')[3]
    def codes(s, i=0): return [s.code(l) for l in s.lines[i:]]
    def cmd(s, *b, k=4, end='\r\n'): i = len(s.lines); s.write(b''.join(frame(q, end) for q in b)); s.idle(k); return s.codes(i)
    def arm(s, preset=4, seq=1, lease=60):
        c = s.cmd(f'{seq} HELLO', k=6)+s.cmd(f'{seq+1} ARM n {lease} PMRF')+s.cmd(f'{seq+2} SET preset RX{preset:02d}')+s.cmd(f'{seq+3} VALIDATE')
        assert c[-1].startswith('PENDING'), c
        s.h = c[-1].split('_')[-1]; return seq+4
    def status(s, q=900):
        i = len(s.lines); s.cmd(f'{q} STATUS', k=8); L = [l for l in s.lines[i:] if s.code(l).startswith('STATUS')]
        return dict(p.split('=') for p in s.code(L[-1]).split(';')[1:]) if L else None
