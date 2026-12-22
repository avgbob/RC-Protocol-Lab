#!/usr/bin/env python3
"""DriverBoard: usbctl3_emu.Board with the libmaple CDC **transmit path executed from the compiled image** (RA-01).

What runs as compiled code (board package 1.3.1, cores/maple/libmaple/usb/stm32f1/usb_cdcacm.c):
  * usb_cdcacm_tx()            copies into the static 256-byte ring vcomBufferTx (tx_head/tx_tail), kicks the IN
                               endpoint through vcomDataTxCb() when `transmitting` < 0 (cdc:417-443);
  * vcomDataTxCb()             the IN-completion callback (cdc:565-600): ring -> packet memory, ZLP bookkeeping;
  * usb_cdcacm_get_pending(), usb_cdcacm_is_transmitting()   (cdc:451-457);
  * usbReset()                 the bus-reset handler (cdc:664-712): endpoint set-up, SetDeviceAddress(0) (the image's
                               __wrap_SetDeviceAddress when present), then rx/tx indices zeroed, transmitting = -1.
What is modelled:
  * the USB peripheral: EPnR write semantics (RM0008 23.5.2: CTR_RX/CTR_TX write-0-clear, DTOG/STAT write-1-toggle,
    SETUP read-only, the rest plain), packet memory (512 bytes, 16-bit halves at 32-bit stride), BTABLE entries;
  * the host: an IN transaction happens only while EP1 STAT_TX is VALID and the host polls; it copies COUNT1_TX bytes,
    the hardware sets STAT_TX to NAK, and the completion callback vcomDataTxCb() runs as the interrupt;
  * the receive side as in Board (ring model), cleared after a bus reset as usbReset does.
Interrupts are taken at instruction granularity: inject_at_instr(k, ...) fires at the first instruction with PRIMASK
clear after k instructions of the current call (the NVIC holds a pending interrupt while PRIMASK is set).
Written from the driver source and RM0008 for the c4 r3 corrective work; independent of the reviewer's rv_emu.py."""
import struct
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0
from usbctl3_emu import Board

USB, PMA = 0x40005C00, 0x40006000
EP_TOGGLE, EP_PLAIN, EP_CTR = 0x7070, 0x070F, 0x8080
STAT_TX_SHIFT, STAT_NAK, STAT_VALID = 4, 2, 3
TX_EP = 1


class DriverBoard(Board):
    def __init__(self, elf, nm, rate=64, **kw):
        super().__init__(elf, nm, tx_model="driver", rate=rate, **kw)
        for k in ("usb_cdcacm_tx", "SetDeviceAddress"):          # executed, not stubbed
            a = self.sym.get(k)
            if a in self.stub: del self.stub[a]
        self.reg = {}
        self.u.mem_unmap(0x40005000, 0x1000)
        self.u.mmio_map(0x40005000, 0x1000, self._rd, None, self._wr, None)
        # pointers the USB core sets in USB_Init (usb.c); usbReset dereferences them
        self.u.mem_write(self.sym["pInformation"], struct.pack("<I", self.sym["Device_Info"]))
        self.u.mem_write(self.sym["pProperty"], struct.pack("<I", self.sym["Device_Property"]))
        # usb_cdcacm.c's statics: tx_head/tx_tail also exist as 1-byte globals of another object, so take the local
        # ('b') 4-byte pair that sits next to `transmitting` (same object, same section)
        import re, subprocess
        loc = {}
        for l in subprocess.run([nm, "-C", elf], capture_output=True, text=True, check=True).stdout.splitlines():
            m = re.match(r"([0-9a-f]{8}) b (tx_head|tx_tail|transmitting)$", l)
            if m: loc.setdefault(m.group(2), []).append(int(m.group(1), 16))
        tr = loc["transmitting"][0]
        self.drv = {k: min(v, key=lambda x: abs(x - tr)) for k, v in loc.items()}
        self.in_packets = 0; self.reset_isrs = 0
        self.isr_reset = self.sym["usbReset"]; self.isr_txcb = self.sym["vcomDataTxCb"]
        self.run_isr(self.isr_reset); self.reset_isrs += 1        # enumeration reset at power-up: transmitting = -1

    # ---- speed: phases without injection or counting need only the stubbed addresses hooked ---------------------------
    def fast(self, on):
        """on: hook only the stubbed functions (same stubs, no per-instruction Python); off: Board's full hook, needed
        for interrupt injection, PRIMASK tracking and instruction counts. Same guest execution either way."""
        if on == bool(getattr(self, "_fast", None)): return
        if on:
            self.u.hook_del(self.hook_handle)
            def cb(uc, addr, size, f):
                uc.reg_write(UC_ARM_REG_R0, f(uc) & 0xFFFFFFFF); uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
            self._fast = [self.u.hook_add(UC_HOOK_CODE, cb, f, a, a) for a, (_, f) in self.stub.items()]
        else:
            for h in self._fast: self.u.hook_del(h)
            self._fast = None; self.hook_handle = self.u.hook_add(UC_HOOK_CODE, self._code)
        self.u.ctl_flush_tb()

    # ---- peripheral ----------------------------------------------------------------------------------------------
    def _rd(self, uc, off, size, ud): return self.reg.get(off, 0)

    def _wr(self, uc, off, size, v, ud):
        if 0xC00 <= off < 0xC20:
            o = self.reg.get(off, 0)
            self.reg[off] = ((o ^ v) & EP_TOGGLE) | (v & EP_PLAIN) | (o & v & EP_CTR) | (o & 0x0800)
        else:
            self.reg[off] = v

    def ep(self, n): return self.reg.get(0xC00 + 4 * n, 0)
    def stat_tx(self, n=TX_EP): return (self.ep(n) >> STAT_TX_SHIFT) & 3
    def _set_stat_tx(self, n, s):
        o = self.ep(n); self.reg[0xC00 + 4 * n] = (o & ~(3 << STAT_TX_SHIFT)) | (s << STAT_TX_SHIFT)

    def _btable(self): return self.reg.get(0xC50, 0)
    def _pma16(self, off): return struct.unpack("<H", self.u.mem_read(PMA + 2 * off, 2))[0]

    def ring_state(self):
        """(bytes in libmaple's TX ring, transmitting) read from the image's own variables."""
        h = struct.unpack("<I", self.u.mem_read(self.drv["tx_head"], 4))[0]
        t = struct.unpack("<I", self.u.mem_read(self.drv["tx_tail"], 4))[0]
        tr = struct.unpack("<b", self.u.mem_read(self.drv["transmitting"], 1))[0]
        return (h - t) & 255, tr

    def in_transaction(self):
        """One IN token from the host: data only while STAT_TX is VALID."""
        if self.stat_tx() != STAT_VALID: return False
        bt = self._btable() + 8 * TX_EP
        addr, cnt = self._pma16(bt), self._pma16(bt + 2) & 0x3FF
        raw = self.u.mem_read(PMA + 2 * addr, 4 * ((cnt + 1) // 2))
        data = b"".join(bytes(raw[i:i + 2]) for i in range(0, len(raw), 4))[:cnt]
        self.host_in += data; self.in_packets += 1
        self._set_stat_tx(TX_EP, STAT_NAK)                        # hardware: STAT_TX -> NAK, CTR_TX set
        self.reg[0xC00 + 4 * TX_EP] = self.ep(TX_EP) | 0x0080
        self.run_isr(self.isr_txcb)                               # USB_LP: CTR_TX on EP1 -> vcomDataTxCb()
        self.reg[0xC00 + 4 * TX_EP] = self.ep(TX_EP) & ~0x0080
        return True

    def deliver(self, max_packets=8):
        k = 0
        while self.host_q and k < max_packets and self.connected and self.configured and not getattr(self, "rx_nak", False):
            self.ring += self.host_q.pop(0); k += 1
            if len(self.ring) >= 192: self.rx_nak = True       # as Board.deliver (cdc:626-630, 474-477)
        # the host reads `rate` bytes' worth of IN transactions (rate 0: the host is not reading)
        if self.connected and self.configured and self.rate:
            for _ in range(max(1, self.rate // 64) * 2):        # a data packet and the ZLP that may follow it
                bud = getattr(self, "read_budget", None)        # the host stops reading after this many more packets
                if bud is not None and bud <= 0: break
                if not self.in_transaction(): break
                if bud is not None: self.read_budget = bud - 1

    def loaded_packet(self):
        """The packet loaded in the IN endpoint now (what the next IN token would take), or b''."""
        if self.stat_tx() != STAT_VALID: return b""
        bt = self._btable() + 8 * TX_EP
        addr, cnt = self._pma16(bt), self._pma16(bt + 2) & 0x3FF
        raw = self.u.mem_read(PMA + 2 * addr, 4 * ((cnt + 1) // 2))
        return b"".join(bytes(raw[i:i + 2]) for i in range(0, len(raw), 4))[:cnt]

    # ---- bus reset: the compiled usbReset (which calls the image's SetDeviceAddress wrap) --------------------------
    def bus_reset(self):
        self.run_isr(self.isr_reset); self.reset_isrs += 1
        self.ring.clear(); self.configured = False; self.rx_nak = False

    def inject_reset_at_instr(self, k, label="reset"):
        """A bus reset taken as an interrupt inside the current call after k instructions (PRIMASK honoured)."""
        st = {"n": 0}
        def pred(addr):
            st["n"] += 1
            return st["n"] >= k
        def act():
            self._post_reset = True; self.reset_isrs += 1        # Board clears the RX model ring when the ISR returns
            return (self.isr_reset, 0, 0)
        self.pending_irq.append((pred, act, label))


# ---- snapshots: replay one prepared state many times (interrupt-position sweeps) -------------------------------------
_SKIP = {"u", "sym", "stub", "drv", "hook_handle", "_fast"}


def snapshot(radio):
    """Everything that changes while the image runs: CPU context, RAM, packet memory, peripheral and Python state."""
    import copy
    b = radio.b
    return (b.u.context_save(), bytes(b.u.mem_read(0x20000000, 0x10000)), bytes(b.u.mem_read(PMA, 0x400)),
            {k: copy.deepcopy(v) for k, v in vars(b).items() if k not in _SKIP},
            {k: copy.deepcopy(v) for k, v in vars(radio).items() if k != "b"})


def restore(radio, snap):
    import copy
    ctx, ram, pma, bs, rs = snap; b = radio.b; b.fast(False)
    b.u.context_restore(ctx); b.u.mem_write(0x20000000, ram); b.u.mem_write(PMA, pma)
    for k in [k for k in vars(b) if k not in _SKIP and k not in bs]: delattr(b, k)
    for k, v in bs.items(): setattr(b, k, copy.deepcopy(v))
    for k, v in rs.items(): setattr(radio, k, copy.deepcopy(v))
