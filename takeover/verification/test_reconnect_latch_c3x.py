#!/usr/bin/env python3
"""EXPERIMENTAL c3x (USB connection latch) on its COMPILED image, plus the bootloader-hook differential against USBCTL2.

Control requests are emulated as libmaple's USB interrupt performs them (usb_cdcacm.c usbNoDataSetup): store the new
line state in `line_dtr_rts`, then call the installed interface-setup hook (`iface_setup_hook`) with the request byte.
Hooks are installed as USBSerial::begin() does, by calling the image's usb_cdcacm_set_hooks symbol that begin() calls
(c3x: __wrap_usb_cdcacm_set_hooks, checked in the disassembly test). `host` (USBSerial::operator bool) follows DTR.

    python3 takeover/verification/test_reconnect_latch_c3x.py --elf <c3x elf> --c2 <USBCTL2 elf> --nm <nm>
"""
import argparse, subprocess, sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_dtr_race import Mod, EmuTransport, lines_of, L  # noqa: E402
from repro_usbctl1 import arm_validate  # noqa: E402

A = None
REQ = 0x2000F800          # scratch RAM for the request byte


class Usb:
    """libmaple control-request path on an emulated module."""

    def __init__(self, m, wrapped):
        self.m, self.e = m, m.e
        s = self.e.sym
        setter = "__wrap_usb_cdcacm_set_hooks" if wrapped else "usb_cdcacm_set_hooks"
        self.e.call(setter, 0x2, s["ifaceSetupHook(unsigned int, void*)"] | 1)   # as USBSerial::begin()
        self.e.call(setter, 0x1, s["rxHook(unsigned int, void*)"] | 1)
        self.baud(115200)

    def r32(self, name): return int.from_bytes(self.e.u.mem_read(self.e.sym[name], 4), "little")
    def baud(self, b): self.e.u.mem_write(self.e.sym["line_coding"], b.to_bytes(4, "little"))

    def line_state(self, dtr, rts=1):
        """One SET_CONTROL_LINE_STATE. Returns 'reset' if the hook entered the watchdog reset (iwdg_init)."""
        e = self.e
        e.u.mem_write(e.sym["line_dtr_rts"], bytes([(1 if dtr else 0) | (2 if rts else 0)]))
        e.u.mem_write(REQ, bytes([0x22]))
        hook = self.r32("iface_setup_hook")
        e.host = bool(dtr)
        if not hook:
            return None
        from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC
        e.u.reg_write(UC_ARM_REG_R0, 0x2); e.u.reg_write(UC_ARM_REG_R1, REQ)
        e.u.reg_write(UC_ARM_REG_SP, 0x20004FF0); e.u.reg_write(UC_ARM_REG_LR, 0x0807FF00 | 1)
        stop = e.sym["iwdg_init"]
        e.u.emu_start(hook | 1, 0x0807FF00, count=200000)
        pc = e.u.reg_read(UC_ARM_REG_PC)
        return "reset" if pc in (stop, stop | 1) else None

    def reset_state(self): return self.e.u.mem_read(self.e.sym["reset_state"], 1)[0]


def stop_at_iwdg(e):
    """Make iwdg_init the emulation end, so a reset attempt is observed instead of spinning forever."""
    from unicorn import UC_HOOK_CODE
    a = e.sym["iwdg_init"]
    e.u.hook_add(UC_HOOK_CODE, lambda uc, addr, size, _: uc.emu_stop(), begin=a, end=a)


class Latch(unittest.TestCase):
    def mod(self):
        m = Mod(A.elf, A.nm); m.raw = False; stop_at_iwdg(m.e)
        # usb_cdcacm_tx is stubbed in this emulator, so the IN endpoint is always idle: EP1R reads STAT_TX = NAK with no
        # CTR_TX (c4 r3 checks it before every hand-over; earlier images do not read it)
        m.e.u.mem_write(0x40005C04, (0x0021).to_bytes(4, "little"))
        return m, Usb(m, wrapped=True)

    def test_L0_begin_calls_the_wrapper(self):
        od = subprocess.run([A.nm.replace("-nm", "-objdump"), "-d", "-C", A.elf], capture_output=True, text=True).stdout
        begin = od.split("<USBSerial::begin()>:")[1].split("\n\n")[0]
        self.assertIn("<__wrap_usb_cdcacm_set_hooks>", begin)
        self.assertNotIn("<usb_cdcacm_set_hooks>", begin)

    def test_L1_reconnect_between_service_calls_executes_nothing_stale(self):
        m, u = self.mod(); h = arm_validate(m)
        m.raw = True; r0 = m.restarts
        m.e.rx += lines_of(["1 HELLO", "2 CAPS", f"5 APPLY {h}", "7 STATUS"])     # old host's unread lines
        u.line_state(0); u.line_state(1)                                          # both edges between two calls
        link = L.Link(EmuTransport(m), expect_fw=A.fw, legacy_fw=A.fw if A.fw in L.NO_NONCE_FW else None,
                      arm_without_nonce=A.fw in L.NO_NONCE_FW); link.open()
        for _ in range(5): link.transport.read()
        self.assertFalse([r for r in link.replies if r.seq in (5, 7)], "no stale line executed")
        self.assertEqual(link.stale_replies, 0, "no stale reply reached the new host")
        # the firmware reports the revocation. An image that echoes the nonce sends it before the echo, so the library
        # must receive it and hold it back (CONTROL_PROTOCOL.md 3.2.4, host rule); older images: attributed, as before
        got, other = (link.revocations, link.unattributed) if A.fw in L.NO_NONCE_FW else (link.unattributed, link.revocations)
        self.assertTrue(any(r.code == "REVOKED_USB" for r in got))
        self.assertFalse(any(r.code == "REVOKED_USB" for r in other))
        self.assertEqual(m.restarts - r0, 0, "the stale APPLY never ran: no restart at all")
        st = link.status(); self.assertFalse(st.get("arm")); self.assertEqual(st.get("act"), "RX00")

    def test_L2_partially_drained_ring_then_fast_reconnect(self):
        m, u = self.mod(); m.raw = True
        stale = lines_of([f"{s} STATUS" for s in range(10, 30)])[:200]
        m.e.rx += stale
        u.line_state(0); m.poll(False)                       # one call sees the host absent: 64 drained
        self.assertEqual(len(m.e.rx), 200 - 64)
        u.line_state(1)
        link = L.Link(EmuTransport(m), expect_fw=A.fw, legacy_fw=A.fw if A.fw in L.NO_NONCE_FW else None,
                      arm_without_nonce=A.fw in L.NO_NONCE_FW); link.open()
        self.assertFalse([r for r in link.replies if r.seq >= 10], "no stale line, complete or partial, executed")
        self.assertIsNotNone(link.caps)

    def test_L3_new_connection_requires_hello(self):
        m, u = self.mod(); arm_validate(m)
        m.raw = True; u.line_state(0); u.line_state(1)
        link = L.Link(EmuTransport(m), expect_fw=A.fw, legacy_fw=A.fw if A.fw in L.NO_NONCE_FW else None,
                      arm_without_nonce=A.fw in L.NO_NONCE_FW)
        r = link.command("STATUS"); self.assertTrue(r.ok, "read-only verbs are answered before HELLO")
        q = link.next_seq(); r = link.send_raw(L.frame(f"{q} ARM n2 60 PMRF"), q)      # raw: the library itself refuses
        self.assertEqual(r.code, "NEED_HELLO")                                         # ARM without a verified nonce
        link.open(); r = link.command("ARM", "n2", 60, "PMRF"); self.assertTrue(r.ok, r.code)

    def test_L4_line_change_without_dtr_rise_is_not_a_new_connection(self):
        m, u = self.mod(); m.raw = True
        u.line_state(1)                                     # the host opens the port: DTR rises once
        link = L.Link(EmuTransport(m), expect_fw=A.fw, legacy_fw=A.fw if A.fw in L.NO_NONCE_FW else None,
                      arm_without_nonce=A.fw in L.NO_NONCE_FW); link.open()
        gen = u.r32("p51ctl_gen"); self.assertEqual(gen, 1)
        u.line_state(1, rts=0); u.line_state(1, rts=1)        # RTS changes, DTR stays high (same host)
        self.assertEqual(u.r32("p51ctl_gen"), gen)
        link.transport.write(L.frame("4 PING").encode() + b"\r\n")
        r = link._await(4, 0, 1.0); self.assertTrue(r and r.ok)

    def test_L5_bytes_written_after_the_rise_are_kept(self):
        m, u = self.mod(); m.raw = True
        m.e.rx += lines_of(["9 STATUS"]); u.line_state(0); u.line_state(1)
        self.assertEqual(u.r32("p51ctl_cut") - u.r32("p51ctl_taken"), len(lines_of(["9 STATUS"])))
        link = L.Link(EmuTransport(m), expect_fw=A.fw, legacy_fw=A.fw if A.fw in L.NO_NONCE_FW else None,
                      arm_without_nonce=A.fw in L.NO_NONCE_FW); info = link.open()       # written after the rise: all of it is served
        self.assertEqual(info["fw"], A.fw)
        self.assertFalse([r for r in link.replies if r.seq == 9])


class Bootloader(unittest.TestCase):
    """Maple's bootloader resets behave identically with and without the c3x wrapper (same hook code, chained)."""

    SEQS = [[(1, 115200), (0, 115200), (1, 115200)], [(1, 115200), (0, 1200)], [(0, 1200)], [(1, 1200), (0, 1200)],
            [(1, 115200), (1, 115200), (0, 115200), (0, 115200), (1, 1200), (0, 1200)], [(0, 115200), (1, 115200)]]

    def run_seq(self, elf, wrapped, seq):
        m = Mod(elf, A.nm); stop_at_iwdg(m.e); u = Usb(m, wrapped)
        out = []
        for dtr, b in seq:
            u.baud(b); res = u.line_state(dtr)
            out.append((u.reset_state(), res))
            if res == "reset":
                break
        return out

    def test_B1_reset_state_and_1200_baud_reset_identical(self):
        for seq in self.SEQS:
            self.assertEqual(self.run_seq(A.elf, True, seq), self.run_seq(A.c2, False, seq), seq)
        self.assertEqual(self.run_seq(A.elf, True, [(1, 1200), (0, 1200)])[-1][1], "reset", "the 1200-baud reset fires")

    def test_B2_rx_hook_is_maple_unchanged(self):
        m = Mod(A.elf, A.nm); u = Usb(m, wrapped=True)
        self.assertEqual(u.r32("rx_hook") & ~1, m.e.sym["rxHook(unsigned int, void*)"] & ~1)
        self.assertEqual(u.r32("iface_setup_hook") & ~1, m.e.sym["p51ctl_iface_hook(unsigned int, void*)"] & ~1)


def main():
    global A
    ap = argparse.ArgumentParser()
    ap.add_argument("--elf", required=True); ap.add_argument("--c2", required=True); ap.add_argument("--nm", required=True)
    ap.add_argument("--fw", default="p51r2c3x", help="identity the latch image reports (c4: p51r2c4)")
    A, rest = ap.parse_known_args()
    unittest.main(argv=[sys.argv[0]] + rest, verbosity=2)


if __name__ == "__main__":
    main()
