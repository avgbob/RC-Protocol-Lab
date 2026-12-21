#!/usr/bin/env python3
"""RF transaction trace of a COMPILED image (Milestone E equivalence and candidate tests).

The nRF24L01 register layer and the XN297 receive helpers are replaced, at their entry addresses (located by symbol),
by a scripted radio:
  * NRF24L01_WriteReg / WriteRegisterMulti / WritePayload / Strobe / Flush* / SetTxRxMode / SetPower: recorded;
  * NRF24L01_ReadReg(STATUS) reports TX_DS (a transmission always completes);
  * XN297_IsRX / XN297_ReadEnhancedPayload / XN297_ReceivePayload: a scripted aircraft (acknowledges an A0 after
    `ack_after` beacons; never answers A1 unless `a1_reply`);
  * micros(): virtual time, +1 us per call and advanced by each callback's returned period; delayMicroseconds: advance.
Everything else (identity derivation, packet construction, the bind state machine, hop selection) is the image's own
machine code. Each transmitted payload is recorded as (mode, RF channel, plaintext `packet` bytes, TX address).
This is not RF: it is what the firmware asked the radio to do."""
import struct, sys
from pathlib import Path
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_PC, UC_ARM_REG_LR
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "takeover/verification"))
from usbctl3_emu import Board, Radio  # noqa: E402


class TraceBoard(Board):
    def __init__(self, elf, nm, ack_after=3, a1_reply=False, **kw):
        super().__init__(elf, nm, **kw)
        self.vt = 0; self.reg = {}; self.trace = []; self.mode = None; self.txaddr = b""
        self.ack_after, self.a1_reply = ack_after, a1_reply
        self.a0_seen = 0; self.rx_armed = False
        stubs = {
            "NRF24L01_WriteReg(unsigned char, unsigned char)": self._wreg,
            "NRF24L01_WriteRegisterMulti(unsigned char, unsigned char*, unsigned char)": self._wmulti,
            "NRF24L01_WritePayload(unsigned char*, unsigned char)": self._wpayload,
            "NRF24L01_ReadReg(unsigned char)": self._rreg,
            "NRF24L01_Strobe(unsigned char)": self._nop, "NRF24L01_FlushTx()": self._nop, "NRF24L01_FlushRx()": self._nop,
            "NRF24L01_SetTxRxMode(TXRX_State)": self._mode, "NRF24L01_SetPower()": self._nop,
            "NRF24L01_Initialize()": self._nop, "NRF24L01_Reset()": self._one,
            "XN297_IsRX()": self._isrx, "XN297_ReadEnhancedPayload(unsigned char*, unsigned char)": self._readenh,
            "XN297_ReceivePayload(unsigned char*, unsigned char)": self._recv,
            "micros()": self._micros, "delayMicroseconds(unsigned long)": self._delay,
        }
        missing = [k for k in stubs if k not in self.sym]
        if missing: raise SystemExit(f"symbols missing in image: {missing}")
        for k, f in stubs.items():
            self.stub[self.sym[k]] = (k, f)

    def _nop(self, uc): return 0
    def _one(self, uc): return 1
    def _micros(self, uc): self.vt += 1; return self.vt
    def _delay(self, uc): self.vt += uc.reg_read(UC_ARM_REG_R0); return 0
    def _wreg(self, uc):
        r, v = uc.reg_read(UC_ARM_REG_R0) & 0x1F, uc.reg_read(UC_ARM_REG_R1) & 0xFF
        self.reg[r] = v; return 0
    def _wmulti(self, uc):
        r, p, n = uc.reg_read(UC_ARM_REG_R0) & 0x1F, uc.reg_read(UC_ARM_REG_R1), uc.reg_read(UC_ARM_REG_R2) & 0xFF
        data = bytes(uc.mem_read(p, n))
        if r == 0x10: self.txaddr = data
        return 0
    def _mode(self, uc): self.mode = uc.reg_read(UC_ARM_REG_R0); return 0
    def _wpayload(self, uc):
        n = uc.reg_read(UC_ARM_REG_R1) & 0xFF
        raw = bytes(uc.mem_read(uc.reg_read(UC_ARM_REG_R0), n))   # the encoded XN297 frame as written to the radio
        pk = bytes(self.u.mem_read(self.sym["packet"], 12))
        kind = {0xA0: "A0", 0xA1: "A1"}.get(pk[0], "FL")
        if kind == "A0": self.a0_seen += 1
        self.trace.append({"t": self.vt, "kind": kind, "ch": self.reg.get(0x05), "n": n,
                           "plain": pk[:9 if kind == "FL" else 8].hex(), "raw": raw.hex(), "txaddr": self.txaddr.hex()})
        self.rx_armed = True
        return 0
    def _rreg(self, uc):
        r = uc.reg_read(UC_ARM_REG_R0) & 0x1F
        return 0x20 if r == 0x07 else self.reg.get(r, 0)       # STATUS: TX_DS
    def _isrx(self, uc):
        last = self.trace[-1]["kind"] if self.trace else None
        if last == "A0" and self.a0_seen >= self.ack_after: return 1
        if last == "A1" and self.a1_reply: return 1
        return 0
    def _readenh(self, uc): return 0                         # an empty ACK payload
    def _recv(self, uc): return 0

    def run_callbacks(self, n):
        out = []
        for _ in range(n):
            self.call("SGF22_callback()")
            period = self.u.reg_read(UC_ARM_REG_R0) & 0xFFFF
            self.vt += period; out.append(period)
        return out


