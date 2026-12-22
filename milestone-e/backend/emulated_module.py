"""The emulated module for the Workbench backend: the compiled image in Unicorn (takeover/verification/usbctl3_emu.py,
milestone-e/tests/rf_trace_emu.py). Imported only when an emulated or a virtual-port session is opened (G-10, CF-42): a
session on the module's real port needs neither unicorn nor nm."""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for _p in (HERE, HERE.parent / "tests", ROOT / "takeover" / "verification"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from unicorn import UC_HOOK_CODE              # noqa: E402
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_PC, UC_ARM_REG_LR  # noqa: E402
from usbctl3_emu import Board, Radio, frame  # noqa: E402


from rf_trace_emu import TraceBoard          # noqa: E402


class FastBoard(TraceBoard):
    """The RF-trace board (USB model of usbctl3_emu.Board; radio chip, XN297 and micros/delay stubbed, so the compiled
    SGF22 RF callback runs) without the per-instruction Python hook: instruction counts and interrupt injection are
    test tools, not needed here. Only the stubbed functions are hooked, each at its own address, so the image runs at
    native emulator speed. The aircraft never answers (aircraft off): a bind runs until its window or the radio ends it."""

    def __init__(self, elf, nm, **kw):
        super().__init__(elf, nm, ack_after=10 ** 9, **kw)
        self.u.hook_del(self.hook_handle)
        for addr, (name, f) in self.stub.items():
            self.u.hook_add(UC_HOOK_CODE, self._stub_cb, user_data=f, begin=addr, end=addr)
        self.rf_us = 0

    def rf(self, ms):
        """Run the protocol callback for `ms` of radio time (periods as the firmware returns them)."""
        self.rf_us += ms * 1000; n = 0
        while self.rf_us > 0 and n < 4000:
            self.rf_us -= max(50, self.run_callbacks(1)[0]); n += 1
        self.trace.clear()

    @staticmethod
    def _stub_cb(uc, addr, size, f):
        uc.reg_write(UC_ARM_REG_R0, f(uc) & 0xFFFFFFFF)
        uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))


NM = os.environ.get("NM") or str(Path(os.environ.get("GCC_BIN", "/home/claude/tc/xpack-arm-none-eabi-gcc-8.3.1-1.4/bin")) / "arm-none-eabi-nm")
STEP_MS = 500


class EmulatedModule:
    """The emulated module and a minimal protocol-1 host: sequence numbers, replies, unsolicited notices."""

    def __init__(self, elf, edgetx_rx=0):
        self.b = FastBoard(elf, NM, tx_model="cap", rate=64)
        self.r = Radio(self.b, rx=edgetx_rx)
        self.seq = 0; self.seen = 0; self.notices = []; self.p_lines = []
        self.t_wall = time.monotonic()

    def _collect(self):
        new = self.r.lines[self.seen:]; self.seen = len(self.r.lines)
        for l in new:
            if Radio.seq(l) == 0:
                self.notices.append((Radio.code(l), l))
        return new

    def pass_(self, ms=10):
        self.r.pass_(ms=ms); self.b.rf(ms)

    def cmd(self, body, passes=3):
        """Send one command; return its reply line (or None)."""
        self.seq = self.seq % 60000 + 1; s = self.seq
        self.sent = getattr(self, "sent", []); self.sent.append(body)        # every line the host gave the module (tests)
        self.b.host_write(frame(f"{s} {body}").encode() + b"\r\n")
        for _ in range(passes + 6):
            self.pass_(10)
            for l in self._collect():
                if Radio.seq(l) == s:
                    return l
        return None

    def passes(self, n, ms=10):
        for _ in range(n):
            self.pass_(ms)
        self._collect()

    def advance(self, keepalive):
        """Bring the firmware's clock up to the wall clock; PING at every step while the computer holds control."""
        now = time.monotonic(); dt = int((now - self.t_wall) * 1000); self.t_wall = now
        while dt > 0:
            step = min(dt, STEP_MS); dt -= step
            if keepalive():
                self.seq = self.seq % 60000 + 1
                self.b.host_write(frame(f"{self.seq} PING").encode() + b"\r\n")
            self.pass_(step)
            self._collect()

    @staticmethod
    def code(line):
        return Radio.code(line) if line else None

    @staticmethod
    def ok(line):
        return bool(line) and line.split(",")[2] == "OK"
