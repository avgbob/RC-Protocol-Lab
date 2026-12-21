#!/usr/bin/env python3
"""Adversarial driver for the COMPILED USBCTL2 (c2) and c3x images, written for this review.

Builds on the independent Unicorn driver of the IV branch (tools/iv_ctl_emu.py at commit 7cb16db, located by ivdeps.py) and adds what that
driver does not model:

* a libmaple-faithful USB layer: the 256-byte RX ring (usb_cdcacm_data_available counts unread bytes whether or not a
  host is attached), a separate "configured" state and DTR line (USBSerial::operator bool = connected && configured &&
  DTR, cores/maple/usb_serial.cpp:214), a TX acceptance limit;
* usbReset (libmaple usb_cdcacm.c:664): ring cleared, no user hook, line_dtr_rts NOT cleared;
* SET_CONTROL_LINE_STATE (usb_cdcacm.c:756): line_dtr_rts updated, then the IFACE_SETUP hook is called. On c3x the
  hook executed is the image's own compiled p51ctl_iface_hook (Maple's hook pointer is null in the emulator);
* interrupt injection: the compiled hook can be run as an interrupt at an exact instruction address inside
  p51_service(), with all registers saved and restored, so interleavings inside a service call are reproducible.

Nothing here edits firmware. Usage: imported by adv_cases.py."""
import struct, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ivdeps import iv_tools                              # noqa: E402
IV = iv_tools()                                         # pinned IV modules (see ivdeps.py)
from iv_ctl_emu import Fw, frame, STOP_ADDR             # noqa: E402,F401
from unicorn.arm_const import (UC_ARM_REG_PC, UC_ARM_REG_LR, UC_ARM_REG_SP, UC_ARM_REG_R0, UC_ARM_REG_R1,  # noqa: E402
                               UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R12, UC_ARM_REG_CPSR)

REQ_ADDR = 0x2000FF00          # scratch byte for the hook's request copy (top of emulated RAM, unused by the image)
IRQ_RET = 0x0807FE00           # magic return address of an injected interrupt
SAVED = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R12, UC_ARM_REG_LR, UC_ARM_REG_PC,
         UC_ARM_REG_SP, UC_ARM_REG_CPSR)


class AdvFw(Fw):
    def __init__(self, elf):
        self.connected, self.dtr, self.irq_at, self.irq_saved, self.irq_fired = True, True, None, None, 0
        self.primask = 0
        super().__init__(elf)
        self.c3x = "p51ctl_iface_hook" in "".join(self.sym)
        hook = next((v for k, v in self.sym.items() if k.startswith("_ZL17p51ctl_iface_hook")), None)
        self.hook_addr = hook
        dtr = next(v for k, v in self.sym.items() if k == "usb_cdcacm_get_dtr")
        self.stub[dtr] = lambda uc: int(self.dtr)
        self.stub[next(v for k, v in self.sym.items() if k.startswith("_ZN9USBSerialcvbEv"))] = \
            lambda uc: int(self.connected and self.dtr)
        if self.c3x:   # the image's dtr_prev starts 0; a host is attached at start, as if its DTR rose before the test
            self.line_state(True)

    # ---- libmaple USB model ------------------------------------------------------------------------------------
    def _avail(self, uc): return len(self.inbuf)   # ring content (libmaple counts it with or without a host)
    @property
    def host(self): return self.connected and self.dtr
    @host.setter
    def host(self, v): self.connected = self.dtr = bool(v)

    def usb_reset(self):
        """usbReset(): rx/tx ring indices to 0, no hook, line_dtr_rts unchanged."""
        self.inbuf.clear()

    def line_state(self, dtr):
        """SET_CONTROL_LINE_STATE from the host: libmaple stores DTR, then calls the IFACE_SETUP hook (USB interrupt)."""
        self.dtr = bool(dtr)
        if self.c3x: self._run_hook_now()

    def _hook_regs(self):
        self.u.mem_write(REQ_ADDR, bytes([0x22]))
        self.u.reg_write(UC_ARM_REG_R0, 2); self.u.reg_write(UC_ARM_REG_R1, REQ_ADDR)

    def _run_hook_now(self):
        self.u.reg_write(UC_ARM_REG_SP, 0x20004F00); self.u.reg_write(UC_ARM_REG_LR, STOP_ADDR | 1); self._hook_regs()
        self.u.emu_start(self.hook_addr | 1, STOP_ADDR, count=100_000)

    # ---- interrupt injected at an instruction address inside a service call ------------------------------------
    def irq_line_state_at(self, addr, dtr, skip=0):
        """At the (skip+1)-th execution of `addr` with interrupts enabled, run SET_CONTROL_LINE_STATE(dtr) as an ISR."""
        self.irq_at, self.irq_dtr, self.irq_skip = addr, dtr, skip

    def _code(self, uc, addr, size, _):
        if self.irq_saved is not None and addr == IRQ_RET:
            for r, v in zip(SAVED, self.irq_saved): uc.reg_write(r, v)
            self.irq_saved = None; return
        if self.irq_at is not None and addr == self.irq_at and self.irq_saved is None:
            primask = self._primask(uc)
            if not primask:
                if self.irq_skip: self.irq_skip -= 1
                else:
                    self.irq_saved = [uc.reg_read(r) for r in SAVED]
                    self.dtr = bool(self.irq_dtr); self.irq_at = None; self.irq_fired += 1
                    uc.reg_write(UC_ARM_REG_SP, (self.irq_saved[7] - 0x100) & ~7)
                    uc.reg_write(UC_ARM_REG_LR, IRQ_RET | 1); self._hook_regs()
                    uc.reg_write(UC_ARM_REG_PC, self.hook_addr | 1); return
        super()._code(uc, addr, size, _)

    def _primask(self, uc):
        # Unicorn does not expose PRIMASK as a register on all builds; track cpsid/cpsie by decoding the instruction.
        return self.primask

    def r32(self, name): return struct.unpack("<I", self.u.mem_read(self.sym[name], 4))[0]
    def w32(self, name, v): self.u.mem_write(self.sym[name], struct.pack("<I", v & 0xFFFFFFFF))
    def ctl(self, field_off, n=1): return self.u.mem_read(self.sym["_ZN6p51ctlL1SE"] + field_off, n)


def install_primask_tracker(fw):
    """Track CPSID i / CPSIE i (0xB672 / 0xB662) so injected interrupts honour masking, as on the Cortex-M3."""
    from unicorn import UC_HOOK_CODE

    def trk(uc, addr, size, _):
        if size == 2:
            hw = struct.unpack("<H", uc.mem_read(addr, 2))[0]
            if hw == 0xB672: fw.primask = 1
            elif hw == 0xB662: fw.primask = 0
    fw.u.hook_add(UC_HOOK_CODE, trk)
    return fw
