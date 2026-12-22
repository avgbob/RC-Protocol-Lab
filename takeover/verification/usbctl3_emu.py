#!/usr/bin/env python3
"""USBCTL3 test driver: executes a COMPILED control image (c1, c2, c3x r1..r5, c4 ...) in Unicorn with a
libmaple-faithful USB boundary and an Update_All/protocol_init radio model. Written for the R-01..R-05 test matrix
(takeover/verification/test_usbctl3_matrix.py). No fixed addresses: everything is located through the ELF's symbols,
and every injected interrupt reports whether it fired.

USB boundary (board package 1.3.1, cores/maple/libmaple/usb/stm32f1/usb_cdcacm.c):
  * RX ring of 256 bytes. A host OUT packet (<= 64 bytes) is accepted only while the OUT endpoint is VALID; libmaple
    re-validates it only while unread <= 192 (cdc:628 and usb_cdcacm_rx). Host writes are split into 64-byte packets
    and never coalesced across writes. `deliver()` models the USB frames between two service calls.
  * usb_cdcacm_data_available() is the ring count with no host or DTR condition (cdc:447).
  * USBSerial::operator bool = connected && configured && DTR (usb_serial.cpp:214).
  * SET_CONTROL_LINE_STATE stores DTR, then calls the interface hook in the USB interrupt (cdc:756). If the image has
    its own hook (c3x/c4 `p51ctl_iface_hook`), that compiled code is executed as the ISR.
  * usbReset (a USB bus reset) calls SetDeviceAddress(0) and then empties RX and TX rings; it does NOT clear DTR and
    calls no CDC hook (cdc:664-711). If the image wraps SetDeviceAddress (c4 `__wrap_SetDeviceAddress`), that compiled
    code is executed as the ISR first. `configured` drops until the host enumerates again.
  * TX: model 'cap' = usb_cdcacm_tx accepts at most `rate` bytes per call (the host's read capacity per service call);
    model 'ring' = a 255-byte TX ring the host drains by `rate` bytes per service call (usb_cdcacm_tx accepts free space).

Radio model (Multiprotocol.ino of the control trees):
  * one idle pass = Update_All() then `svc_per_pass` p51_service() calls (loop(): up to two, each guarded by 1,500 us);
  * Update_All: radio events queued for this pass (model change, bind channel, autobind), then, if CHANGE_PROTOCOL_FLAG
    is set, protocol_init(): with WAIT_FOR_BIND + ENABLE_BIND_CH (compiled in) and autobind set, the bind channel low and
    no bind request it does `WAIT_BIND_on; return;` with the flag STILL SET and RF stopped (`remote_callback = 0`)
    (:1328-1334); otherwise WAIT_BIND_off, flag off, the protocol's init (compiled SGF22_init() for SGF22) and RF on.
Counts are instruction counts; any microsecond figure derived from them is an estimate."""
import re, struct, sys
from pathlib import Path
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_PC, UC_ARM_REG_LR, UC_ARM_REG_SP, UC_ARM_REG_R0, UC_ARM_REG_R1,
                               UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
                               UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11, UC_ARM_REG_R12, UC_ARM_REG_CPSR)
from elftools.elf.elffile import ELFFile

STOP = 0x0807FF00
IRQ_RET = 0x0807FE00
SAVE = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6,
        UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11, UC_ARM_REG_R12, UC_ARM_REG_SP,
        UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_CPSR)
PROTO_SGF22, SGF22_F35, PROTO_BAYANG = 97, 5, 14
F_CHANGE, F_AUTOBIND, F_BIND_DONE = 0x02, 0x10, 0x80          # protocol_flags bits 1, 4, 7
F2_BIND_CH_PREV, F2_WAIT_BIND = 0x40, 0x80                     # protocol_flags2 bits 6, 7
RX_RING, NAK_AT, PKT, TX_RING = 256, 192, 64, 255


def frame(body):
    x = 0
    for ch in body.encode(): x ^= ch
    return f"{body}*{x:02X}"


class _Demangler:
    """The part of the Itanium C++ name encoding that these images use: functions, namespaces, constructors, conversion
    operators, local statics, vtables, references, pointers, function pointers, substitutions, clone suffixes.
    test_elf_symbols.py compares it with `nm -C` on every stored image. An unknown form raises ValueError."""
    BUILTIN = {"v": "void", "b": "bool", "c": "char", "a": "signed char", "h": "unsigned char", "s": "short", "t": "unsigned short",
               "i": "int", "j": "unsigned int", "l": "long", "m": "unsigned long", "x": "long long", "y": "unsigned long long",
               "f": "float", "d": "double", "w": "wchar_t", "z": "..."}

    def __init__(self, s): self.s, self.i, self.subs = s, 0, []
    def at(self, t): return self.s.startswith(t, self.i)

    def eat(self, t):
        if self.at(t): self.i += len(t); return True
        return False

    def source(self):
        m = re.compile(r"\d+").match(self.s, self.i)
        if not m: raise ValueError(self.s)
        self.i = m.end() + int(m.group()); return self.s[m.end():self.i]

    def substitution(self):                             # after 'S'
        m = re.compile(r"([0-9A-Z]*)_").match(self.s, self.i)
        if not m: raise ValueError(self.s)
        self.i = m.end(); return self.subs[int(m.group(1), 36) + 1 if m.group(1) else 0]

    def nested(self):                                   # after 'N'
        self.eat("K"); parts = []; last = ""
        while not self.eat("E"):
            if self.eat("S"): parts = [self.substitution()]; last = parts[0].split("::")[-1]; continue
            self.eat("L")
            if self.at("C") and self.s[self.i + 1] in "123": self.i += 2; n = last
            elif self.at("D") and self.s[self.i + 1] in "012": self.i += 2; n = "~" + last
            elif self.eat("cv"): n = "operator " + self.type()
            else: n = last = self.source()
            parts.append(n)
            if not self.at("E"): self.subs.append("::".join(parts))
        return "::".join(parts)

    def type(self):
        c = self.s[self.i:self.i + 1]
        if c in self.BUILTIN: self.i += 1; return self.BUILTIN[c]
        if self.eat("S"): return self.substitution()
        if self.eat("P"): t = self.type(); t = t.replace("(*", "(**", 1) if "(*" in t else t.replace(" (", " (*)(", 1) if " (" in t else t + "*"
        elif self.eat("R"): t = self.type() + "&"
        elif self.eat("K"): t = self.type() + " const"
        elif self.eat("V"): t = self.type() + " volatile"
        elif self.eat("F"): r = self.type(); t = f"{r} ({self.params('E')})"
        elif self.eat("N"): t = self.nested()
        else: t = self.source()
        self.subs.append(t); return t

    def params(self, end=""):
        p = []
        while self.i < len(self.s) and not (end and self.at(end)): p.append(self.type())
        if end and not self.eat(end): raise ValueError(self.s)
        return "" if p == ["void"] else ", ".join(p)

    def encoding(self, end=""):
        if self.eat("TV"): return "vtable for " + self.type()
        if self.eat("Z"):
            f = self.encoding("E"); self.eat("L"); return f + "::" + self.source()
        if self.eat("N"): n = self.nested()
        else: self.eat("L"); n = self.source()
        if self.i >= len(self.s): return n              # a variable has no parameter types
        return f"{n}({self.params(end)})"


def demangle(name):
    """A C++ symbol name as `nm -C` prints it; any other name unchanged."""
    if not name.startswith("_Z"): return name
    base, *clones = re.split(r"(?=\.(?:part|isra|constprop|cold)\b)", name)
    try: return _Demangler(base[2:]).encoding() + "".join(f" [clone {c}]" for c in clones)
    except (ValueError, IndexError): return name


def elf_symbols(elf):
    """{demangled name: address} from the ELF's own symbol table, as `nm -C` lists it: no undefined, section, file or ARM
    mapping symbols; the Thumb bit of functions cleared; of several symbols with one name, the first in nm's order."""
    with open(elf, "rb") as f:
        rows = []
        for s in ELFFile(f).get_section_by_name(".symtab").iter_symbols():
            t = s["st_info"]["type"]
            if not s.name or s["st_shndx"] == "SHN_UNDEF" or t in ("STT_SECTION", "STT_FILE") or re.match(r"\$[atd](\.|$)", s.name): continue
            rows.append((s.name, s["st_value"] & ~1 if t == "STT_FUNC" else s["st_value"]))
    sym = {}
    for n, v in sorted(rows, key=lambda r: r[0]): sym.setdefault(demangle(n), v)
    return sym


def nm_symbols(elf, nm=None):
    """The image's symbols. They are read from the ELF itself, so no toolchain is needed; `nm` is ignored and stays only
    for callers that still pass it."""
    return elf_symbols(elf)


class Board:
    """The compiled image plus the USB boundary. Radio-side state is in protocol_flags / protocol_flags2 / RX_num."""

    def __init__(self, elf, nm=None, tx_model="cap", rate=64, svc_per_pass=2):
        self.sym = nm_symbols(elf, nm)
        self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        for base, size in ((0x08000000, 0x80000), (0x20000000, 0x10000), (0x40000000, 0x30000), (0xE0000000, 0x100000)):
            self.u.mem_map(base, size)
        with open(elf, "rb") as f:
            for s in ELFFile(f).iter_segments():
                if s["p_type"] == "PT_LOAD" and s["p_filesz"]:
                    self.u.mem_write(s["p_vaddr"], s.data())
        # USB state
        self.ring = bytearray(); self.host_q = []          # host_q: list of pending OUT packets (bytes)
        self.connected = self.configured = self.dtr = True
        self.tx_model, self.rate = tx_model, rate
        self.txring = bytearray(); self.host_in = bytearray()   # host_in: bytes the host has read
        self.svc_per_pass = svc_per_pass
        # instrumentation
        self.count = 0; self.svc_counts = []; self.primask = 0
        self.pending_irq = []                                   # [(predicate, action, label)] injected inside calls
        self.fired = []; self.irq_ctx = None
        stubs = {"usb_cdcacm_tx": self._tx, "usb_cdcacm_rx": self._rx, "usb_cdcacm_data_available": self._avail,
                 "USBSerial::operator bool()": self._bool, "usb_cdcacm_get_dtr": self._getdtr,
                 "SetDeviceAddress": self._setaddr}
        self.stub = {self.sym[k]: (k, f) for k, f in stubs.items() if k in self.sym}
        self.rx_calls = 0
        self.hook_handle = self.u.hook_add(UC_HOOK_CODE, self._code)   # kept so a subclass can replace it
        self.ms = 1000; self.set_ms(1000)
        # USB EP1R reads as an idle IN endpoint (STAT_TX = NAK, no CTR_TX): usb_cdcacm_tx is stubbed in this model,
        # so the driver is always idle; c4 r3 checks the register before every hand-over (DriverBoard runs the real one)
        self.u.mem_write(0x40005C04, struct.pack("<I", 0x0021))
        self.req_addr = 0x2000FF00                               # scratch byte for the hook's `req` argument
        self.hook_iface = self.sym.get("p51ctl_iface_hook(unsigned int, void*)")
        self.hook_reset = self.sym.get("__wrap_SetDeviceAddress")

    # ---- stubs ----------------------------------------------------------------------------------------------------
    def _code(self, uc, addr, size, _):
        if self.irq_ctx is not None and addr == IRQ_RET:
            for r, v in zip(SAVE, self.irq_ctx): uc.reg_write(r, v)
            self.irq_ctx = None
            if getattr(self, "_post_reset", False):      # usbReset empties the rings after SetDeviceAddress(0) returns
                self._post_reset = False; self.ring.clear(); self.txring.clear(); self.configured = False; self.rx_nak = False
            return
        self.count += 1
        it_now = getattr(self, "it_left", 0)                     # instructions of an IT block still to run, this one included
        if it_now: self.it_left = it_now - 1
        if size == 2:
            hw = struct.unpack("<H", uc.mem_read(addr, 2))[0]
            if hw == 0xB672: self.primask = 1
            elif hw == 0xB662: self.primask = 0
            elif hw & 0xFF00 == 0xBF00 and hw & 0x000F:      # IT: 4 - (trailing zeros of the mask) conditional instructions
                m = hw & 0xF; self.it_left = 4 - ((m & -m).bit_length() - 1)
        # An interrupt is not injected at an instruction inside an IT block: unicorn keeps the IT state outside CPSR,
        # so a handler entered there would run conditionally. It is taken at the first instruction after the block
        # (at most 4 instructions later); the hardware would take it inside and restore the IT state on return.
        if self.pending_irq and self.irq_ctx is None and it_now:     # this instruction is inside the block
            for item in self.pending_irq:
                pred = item[0]
                if not getattr(pred, "ready", False) and pred(addr): pred.ready = True
            hit = self.stub.get(addr)
            if hit:
                name, f = hit
                uc.reg_write(UC_ARM_REG_R0, f(uc) & 0xFFFFFFFF)
                uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
            return
        if self.pending_irq and self.irq_ctx is None:
            # predicates see every instruction (masked or not); a ready interrupt is taken at the first unmasked one,
            # as the NVIC holds a pending interrupt until PRIMASK clears
            for i, item in enumerate(self.pending_irq):
                pred, action, label = item
                if not getattr(pred, "ready", False) and pred(addr): pred.ready = True
                if getattr(pred, "ready", False) and not self.primask:
                    del self.pending_irq[i]; self.fired.append(label)
                    fn = action()                                # python side effects; may return an ISR address + r0
                    if fn:
                        isr, r0, r1 = fn
                        self.irq_ctx = [uc.reg_read(r) for r in SAVE]
                        uc.reg_write(UC_ARM_REG_SP, (self.irq_ctx[13] - 0x80) & ~7)
                        uc.reg_write(UC_ARM_REG_R0, r0); uc.reg_write(UC_ARM_REG_R1, r1)
                        uc.reg_write(UC_ARM_REG_LR, IRQ_RET | 1); uc.reg_write(UC_ARM_REG_PC, isr | 1)
                        return
                    break
        hit = self.stub.get(addr)
        if hit:
            name, f = hit
            uc.reg_write(UC_ARM_REG_R0, f(uc) & 0xFFFFFFFF)
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

    def _tx(self, uc):
        p, n = uc.reg_read(UC_ARM_REG_R0), uc.reg_read(UC_ARM_REG_R1)
        if not (self.connected and self.configured): return n     # libmaple: copies into the ring regardless; lost
        if self.tx_model == "cap":
            k = min(n, self.rate); self.host_in += uc.mem_read(p, k); return k
        k = min(n, TX_RING - len(self.txring)); self.txring += uc.mem_read(p, k); return k

    def _rx(self, uc):
        self.rx_calls += 1
        p, n = uc.reg_read(UC_ARM_REG_R0), uc.reg_read(UC_ARM_REG_R1)
        k = min(n, len(self.ring)); uc.mem_write(p, bytes(self.ring[:k])); del self.ring[:k]
        if len(self.ring) <= 64: self.rx_nak = False      # usb_cdcacm_rx (cdc:474-477): re-enabled at <= 64 unread
        return k

    def _avail(self, uc): return len(self.ring)
    def _bool(self, uc): return 1 if (self.connected and self.configured and self.dtr) else 0
    def _getdtr(self, uc): return 1 if self.dtr else 0
    def _setaddr(self, uc): return 0                              # the real SetDeviceAddress writes USB registers only

    # ---- memory helpers -------------------------------------------------------------------------------------------
    def w8(self, name, v): self.u.mem_write(self.sym[name], bytes([v & 0xFF]))
    def r8(self, name): return self.u.mem_read(self.sym[name], 1)[0]
    def w16(self, name, v): self.u.mem_write(self.sym[name], struct.pack("<H", v & 0xFFFF))
    def r16(self, name): return struct.unpack("<H", self.u.mem_read(self.sym[name], 2))[0]
    def r32(self, name): return struct.unpack("<I", self.u.mem_read(self.sym[name], 4))[0]
    def set_ms(self, ms):
        self.ms = ms; self.u.mem_write(self.sym["systick_uptime_millis"], struct.pack("<I", ms & 0xFFFFFFFF))

    def call(self, name, *args):
        a = self.sym[name]
        for r, v in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), args): self.u.reg_write(r, v)
        self.u.reg_write(UC_ARM_REG_SP, 0x20004FF0); self.u.reg_write(UC_ARM_REG_LR, STOP | 1)
        self.count = 0; self.primask = 0
        self.u.emu_start(a | 1, STOP, count=3_000_000)
        assert self.irq_ctx is None, "an injected ISR did not return"
        return self.count

    def run_isr(self, addr, r0=0, r1=0):
        """An interrupt between two loop calls (PRIMASK is clear there)."""
        saved = self.count
        self.u.reg_write(UC_ARM_REG_SP, 0x20004F00); self.u.reg_write(UC_ARM_REG_LR, STOP | 1)
        self.u.reg_write(UC_ARM_REG_R0, r0); self.u.reg_write(UC_ARM_REG_R1, r1)
        self.u.emu_start(addr | 1, STOP, count=200_000); self.count = saved

    # ---- host / USB events ----------------------------------------------------------------------------------------
    def host_write(self, data):
        """One host write: split into 64-byte packets (a short final packet ends the transfer)."""
        data = data.encode() if isinstance(data, str) else bytes(data)
        for i in range(0, len(data), PKT): self.host_q.append(data[i:i + PKT])

    def deliver(self, max_packets=8):
        """USB frames between two loop calls: OUT packets enter the ring while the endpoint is VALID."""
        k = 0
        while self.host_q and k < max_packets and self.connected and self.configured and not getattr(self, "rx_nak", False):
            self.ring += self.host_q.pop(0); k += 1
            if len(self.ring) >= RX_RING - PKT: self.rx_nak = True   # vcomDataRxCb (cdc:626-630): VALID only while < 192
        if self.tx_model == "ring" and self.connected and self.configured:
            take = min(self.rate, len(self.txring)); self.host_in += self.txring[:take]; del self.txring[:take]

    def _line_state_effect(self, dtr):
        self.dtr = dtr; self.u.mem_write(self.req_addr, b"\x22")
        if self.hook_iface: return (self.hook_iface, 2, self.req_addr)
        return None

    def line_state(self, dtr):
        """SET_CONTROL_LINE_STATE between loop calls."""
        fn = self._line_state_effect(dtr)
        if fn: self.run_isr(*fn)

    def _bus_reset_effect(self):
        fn = (self.hook_reset, 0, 0) if self.hook_reset else None
        if fn: self.run_isr(*fn)                    # SetDeviceAddress(0) runs before the ring is emptied (cdc:705-710)
        self.ring.clear(); self.txring.clear(); self.configured = False; self.rx_nak = False
        return None

    def bus_reset(self):
        self._bus_reset_effect()

    def enumerate(self, dtr_zero_first=False):
        """The host enumerates again (SET_ADDRESS, SET_CONFIGURATION). Optionally the driver sends
        SET_CONTROL_LINE_STATE(0) at enumeration (unknown for Windows usbser / Linux cdc-acm: review U-4)."""
        self.configured = True; self.connected = True
        if dtr_zero_first: self.line_state(False)

    # ---- injection inside a service call --------------------------------------------------------------------------
    def inject_at_rx(self, nth, action, label):
        """Fire `action` as an interrupt at the entry of the nth usb_cdcacm_rx() call from now (located by symbol)."""
        rx = self.sym["usb_cdcacm_rx"]; state = {"n": 0}
        def pred(addr):
            if addr == rx:
                state["n"] += 1
                return state["n"] == nth
            return False
        self.pending_irq.append((pred, action, label))

    def inject_dtr(self, nth_rx, dtr, label):
        self.inject_at_rx(nth_rx, lambda: self._line_state_effect(dtr), label)

    def inject_bytes(self, nth_rx, data, label):
        def act():
            self.ring += data.encode() if isinstance(data, str) else data; return None
        self.inject_at_rx(nth_rx, act, label)

    def inject_bus_reset(self, nth_rx, label):
        def act():
            if self.hook_reset:
                # the compiled wrap runs as the ISR; the ring is emptied when it returns (see deliver/_code ordering)
                self._post_reset = True
                return (self.hook_reset, 0, 0)
            self.ring.clear(); self.txring.clear(); self.configured = False; return None
        self.inject_at_rx(nth_rx, act, label)


class Radio:
    """The module: Update_All + protocol_init model around a Board. Counts every completed protocol restart."""

    def __init__(self, board, protocol=PROTO_SGF22, sub=SGF22_F35, option=2, rx=0, autobind=False):
        self.b = board; self.t = 1000; self.restarts = 0; self.rf = True; self.radio_restarts = 0
        for k, v in (("protocol", protocol), ("sub_protocol", sub), ("option", option), ("RX_num", rx)):
            board.w8(k, v)
        board.w8("protocol_flags", F_BIND_DONE | (F_AUTOBIND if autobind else 0)); board.w8("protocol_flags2", 0)
        self.events = []; self.lines = []; self.passes = 0
        self.radio_bind = False                 # the radio's bind request bit (cur_protocol[1] & 0x80)
        self.set_flags(on=F_CHANGE)             # power-up: the model selection raises the restart
        self.init_protocol()

    def flags(self): return self.b.r8("protocol_flags")
    def flags2(self): return self.b.r8("protocol_flags2")
    def change_pending(self): return bool(self.flags() & F_CHANGE)
    def wait_bind(self): return bool(self.flags2() & F2_WAIT_BIND)
    def set_flags(self, on=0, off=0): self.b.w8("protocol_flags", (self.flags() | on) & ~off)
    def set_flags2(self, on=0, off=0): self.b.w8("protocol_flags2", (self.flags2() | on) & ~off)

    def init_protocol(self, radio=False):
        """protocol_init() as compiled (Multiprotocol.ino:1250-1340)."""
        # its CRC defaults (CF-40): without them every XN297 CRC is computed with polynomial 0 and accepts damaged replies
        if "crc16_polynomial" in self.b.sym: self.b.w16("crc16_polynomial", 0x1021)
        if "crc8_polynomial" in self.b.sym: self.b.w8("crc8_polynomial", 0x31)
        f, f2 = self.flags(), self.flags2()
        if (f & F_AUTOBIND) and not (f2 & F2_BIND_CH_PREV) and not self.radio_bind:
            # :1329 autobind active, bind channel low, no bind requested by the radio: WAIT_BIND_on; return (flag stays set)
            self.rf = False; self.set_flags2(on=F2_WAIT_BIND); return False
        self.set_flags2(off=F2_WAIT_BIND); self.set_flags(off=F_CHANGE)
        if self.b.r8("protocol") == PROTO_SGF22:
            self.b.call("SGF22_init()")
        self.rf = True; self.restarts += 1
        if radio: self.radio_restarts += 1
        return True

    # ---- radio-side events applied inside the next Update_All -----------------------------------------------------
    def radio(self, kind, **kw): self.events.append((kind, kw))

    def _radio_bind_bit(self, on):
        """update_serial_data() copies the radio's frame to cur_protocol; bit 7 of byte 1 is the radio's bind request."""
        if "cur_protocol" in self.b.sym:
            a = self.b.sym["cur_protocol"] + 1; v = self.b.u.mem_read(a, 1)[0]
            self.b.u.mem_write(a, bytes([v | 0x80 if on else v & 0x7F]))

    def update_all(self):
        radio = False
        for kind, kw in self.events:
            if kind == "model":                     # new model selected (update_serial_data :1503-1517)
                for k in ("protocol", "sub_protocol", "RX_num"):
                    if k in kw: self.b.w8(k, kw[k])
                if "autobind" in kw: self.set_flags(on=F_AUTOBIND) if kw["autobind"] else self.set_flags(off=F_AUTOBIND)
                self.set_flags(on=F_CHANGE); self.set_flags2(off=F2_WAIT_BIND)
                self.radio_bind = bool(kw.get("bind"))
                self._radio_bind_bit(self.radio_bind)
                if self.flags() & F_AUTOBIND or kw.get("bind"): self.set_flags(off=F_BIND_DONE)
                else: self.set_flags(on=F_BIND_DONE)
                radio = True
            elif kind == "bind_ch_up":              # Update_All :946-951 (autobind only)
                if self.flags() & F_AUTOBIND and not self.flags2() & F2_BIND_CH_PREV:
                    self.set_flags(on=F_CHANGE, off=F_BIND_DONE); self.set_flags2(on=F2_BIND_CH_PREV); radio = True
            elif kind == "bind_end":                # bind channel down (:952): BIND_CH_PREV_off; End_Bind()
                self.set_flags(on=F_BIND_DONE); self.set_flags2(off=F2_BIND_CH_PREV)
            elif kind == "binding":                 # a bind in progress, as seen by the control (IS_BIND_IN_PROGRESS)
                self.set_flags(off=F_BIND_DONE) if kw["on"] else self.set_flags(on=F_BIND_DONE)
                if not kw["on"]: self.radio_bind = False; self._radio_bind_bit(False)
            elif kind == "option":
                self.b.w8("option", kw["v"])
            elif kind == "autobind":                # the radio's model autobind setting (protocol_flags bit 4)
                self.set_flags(on=F_AUTOBIND) if kw["on"] else self.set_flags(off=F_AUTOBIND)
        self.events = []
        if self.change_pending():
            self.init_protocol(radio=radio)

    def service(self):
        self.b.deliver()
        n = self.b.call("p51_service()"); self.b.svc_counts.append(n); self.collect()
        return n

    def pass_(self, ms=10, between=None):
        """One idle pass: Update_All, then svc_per_pass service calls; `between(i)` runs before service call i."""
        self.t += ms; self.b.set_ms(self.t); self.passes += 1
        self.update_all()
        for i in range(self.b.svc_per_pass):
            if between: between(i)
            self.service()

    def run(self, n=1, ms=10):
        for _ in range(n): self.pass_(ms)

    def collect(self):
        while b"\n" in self.b.host_in:
            l, _, rest = bytes(self.b.host_in).partition(b"\n"); self.b.host_in = bytearray(rest)
            l = l.decode("latin-1").strip()
            if "Z," in l: self.lines.append(l[l.index("Z,"):])

    # ---- protocol helpers -----------------------------------------------------------------------------------------
    @staticmethod
    def code(line): return line.split(",")[3]
    @staticmethod
    def seq(line): return int(line.split(",")[1])
    @staticmethod
    def field(line, k):
        for kv in line.rpartition("*")[0].split(",")[4:]:
            if kv.startswith(k + "="): return kv.split("=", 1)[1]
        return None

    def send(self, *bodies, passes=3):
        n0 = len(self.lines)
        self.b.host_write(b"".join(frame(x).encode() + b"\r\n" for x in bodies))
        self.run(passes)
        return self.lines[n0:]

    def handshake(self, preset="RX04", seq0=1, lease=60):
        self.send(f"{seq0} HELLO"); self.send(f"{seq0+1} ARM n1 {lease} PMRF"); self.send(f"{seq0+2} SET preset {preset}")
        v = self.send(f"{seq0+3} VALIDATE")
        assert v and self.code(v[-1]).startswith("PENDING_"), v
        return self.code(v[-1]).rsplit("_", 1)[1]

    def fw(self):
        for l in reversed(self.lines):
            f = self.field(l, "fw")
            if f: return f
        return None


if __name__ == "__main__":
    elf, nm = sys.argv[1], sys.argv[2]
    r = Radio(Board(elf, nm)); h = r.handshake(); print(r.lines, h)
