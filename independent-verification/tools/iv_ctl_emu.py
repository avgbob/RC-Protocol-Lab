#!/usr/bin/env python3
"""Drive the COMPILED USBCTL1 image: p51_service() for USB traffic and the compiled SGF22_init() (which contains the
inlined F35_init / F35_initialize_identity / p51ctl::init_preset) for protocol restarts. Independent of the
hopdiag-usb-audit harnesses: nothing here uses P51_usb_control.h compiled for the PC or the Python model.

Stubbed at their entry addresses (radio and USB hardware only): usb_cdcacm_tx/rx/data_available,
USBSerial::operator bool, SGF22_RF_init, XN297_SetRXAddr, F35_start_flight. Everything else is the image's code.
The preset a restart selects is read back from RAM (p51_config, the 7-byte row copied from the R2 table)."""
import lzma, re, struct, tempfile
from pathlib import Path
from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_LR, UC_ARM_REG_SP, UC_ARM_REG_R0, UC_ARM_REG_R1

STOP_ADDR = 0x0807FF00
ROWS = [(0x08, 0x14, 14, 0, 0, 0, 0), (0x09, 0x13, 14, 0, 0, 0, 0), (0x09, 0x13, 28, 0, 0, 0, 0), (0x09, 0x13, 28, 1, 0, 0, 0),
        (0x09, 0x13, 28, 1, 1, 0, 0), (0x41, 0x0F, 14, 0, 0, 0, 0), (0x41, 0x0F, 28, 1, 1, 0, 0), (0x09, 0x13, 0, 0, 0, 1, 0),
        (0x08, 0x14, 0, 0, 0, 1, 0), (0x08, 0x14, 14, 0, 0, 0, 1)]
PROTO_SGF22 = None   # read from the image's multi_protocols table at load
F35 = 5


def frame(body):
    x = 0
    for c in body.encode():
        x ^= c
    return f"{body}*{x:02X}\r\n"


class Fw:
    def __init__(self, elf_xz):
        data = lzma.decompress(Path(elf_xz).read_bytes()) if str(elf_xz).endswith(".xz") else Path(elf_xz).read_bytes()
        self.sym = {}
        with tempfile.NamedTemporaryFile(suffix=".elf", delete=False) as t:
            t.write(data); self.path = t.name
        u = self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        for b, s in ((0x08000000, 0x80000), (0x20000000, 0x10000), (0x40000000, 0x30000), (0xE0000000, 0x100000)):
            u.mem_map(b, s)
        with open(self.path, "rb") as f:
            e = ELFFile(f)
            for s in e.iter_segments():
                if s["p_type"] == "PT_LOAD" and s["p_filesz"]: u.mem_write(s["p_vaddr"], s.data())
            for s in e.get_section_by_name(".symtab").iter_symbols():
                if s.name: self.sym.setdefault(s.name, s["st_value"] & ~1 if s["st_info"]["type"] == "STT_FUNC" else s["st_value"])
        def f(prefix): return next(v for k, v in self.sym.items() if k.startswith(prefix))
        self.stub = {f("usb_cdcacm_tx"): self._tx, f("usb_cdcacm_rx"): self._rx, f("usb_cdcacm_data_available"): self._avail,
                     f("_ZN9USBSerialcvbEv"): lambda uc: int(self.host)}
        for p in ("_ZL13SGF22_RF_initv", "_ZL15XN297_SetRXAddrPKhh", "_ZL16F35_start_flightv"):
            self.stub[f(p)] = lambda uc: 0
        u.hook_add(UC_HOOK_CODE, self._code)
        self.host, self.inbuf, self.out, self.tx_accept = True, bytearray(), bytearray(), 64
        self.ms = 1000; self.set_ms(1000)
        self.w8("protocol_flags", 0x80)          # bit 7 set: bind done; bit 1 clear: no restart pending
        self.w8("protocol", 97); self.w8("sub_protocol", F35); self.w8("option", 2); self.w8("RX_num", 0)   # PROTO_SGF22 = 97
        self.inits = []
        self.protocol_init()                    # power-on: protocol init with the radio's preset

    def _code(self, uc, addr, size, _):
        fn = self.stub.get(addr)
        if fn:
            uc.reg_write(UC_ARM_REG_R0, fn(uc) & 0xFFFFFFFF); uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

    def _tx(self, uc):
        p, n = uc.reg_read(UC_ARM_REG_R0), uc.reg_read(UC_ARM_REG_R1); k = min(n, self.tx_accept)
        self.out += uc.mem_read(p, k); return k

    def _rx(self, uc):
        p, n = uc.reg_read(UC_ARM_REG_R0), uc.reg_read(UC_ARM_REG_R1); k = min(n, len(self.inbuf))
        uc.mem_write(p, bytes(self.inbuf[:k])); del self.inbuf[:k]; return k

    # libmaple usb_cdcacm_data_available() is the ring count with NO host/DTR condition (usb_cdcacm.c:447, board
    # 1.3.1). The earlier stub returned 0 without a host, which hid stale bytes from any drain (found 2026-12-21,
    # SELF-CHECK continuation; same error in hopdiag-usb-audit/tools/emu_service.py).
    def _avail(self, uc): return len(self.inbuf)

    def w8(self, n, v): self.u.mem_write(self.sym[n], bytes([v & 0xFF]))
    def r8(self, n): return self.u.mem_read(self.sym[n], 1)[0]
    def set_ms(self, ms):
        self.ms = ms; self.u.mem_write(self.sym["systick_uptime_millis"], struct.pack("<I", ms & 0xFFFFFFFF))

    def call(self, name):
        self.u.reg_write(UC_ARM_REG_SP, 0x20004FF0); self.u.reg_write(UC_ARM_REG_LR, STOP_ADDR | 1)
        self.u.emu_start(self.sym[name] | 1, STOP_ADDR, count=3_000_000)

    # ---- the firmware's two entry points
    def service(self, n=1):
        for _ in range(n): self.call("_Z11p51_servicev")

    def restart_pending(self): return bool(self.r8("protocol_flags") & 2)

    def protocol_init(self):
        """What protocol_init() does for SGF22/F35 that matters here: clear the flag, then the compiled SGF22_init()."""
        self.w8("protocol_flags", self.r8("protocol_flags") & ~2)
        self.call("_Z10SGF22_initv")
        row = tuple(self.u.mem_read(self.sym["_ZL10p51_config"], 7))
        p = ROWS.index(row) if row in ROWS else None
        self.inits.append(p); return p

    # ---- environment
    def radio_change(self, rx=None, sgf22=None):
        """What Update_All() does on a model change from the radio: update_serial_data() updates RX_num / protocol and
        cur_protocol[], raises the flag, and protocol_init() runs in the same call. Returns the preset, or None if the
        new protocol is not SGF22/F35."""
        if rx is not None: self.w8("RX_num", rx)
        if sgf22 is not None: self.w8("protocol", 97 if sgf22 else 14)
        cp = self.sym["cur_protocol"]
        self.u.mem_write(cp, bytes([0x40 if self.r8("protocol") == 97 else 0x01, self.r8("protocol") & 0x1F, (F35 << 4) | self.r8("RX_num")]))
        self.w8("protocol_flags", self.r8("protocol_flags") | 2)
        if self.r8("protocol") == 97: return self.protocol_init()
        self.w8("protocol_flags", self.r8("protocol_flags") & ~2); return None

    def option(self, v): self.w8("option", v)
    def rx(self, v): self.w8("RX_num", v)
    def bind(self, on): self.w8("protocol_flags", (self.r8("protocol_flags") & ~0x80) | (0 if on else 0x80))
    def protocol(self, v): self.w8("protocol", v)

    def send(self, raw): self.inbuf += raw.encode("latin-1")

    def replies(self):
        r = [l for l in self.out.decode("latin-1").split("\n") if l.startswith("Z,")]
        self.out.clear()
        return [dict(zip(("seq", "ok", "code"), (int(l.split(",")[1]), l.split(",")[2] == "OK", l.split(",")[3]))) | {"raw": l} for l in r]
