#!/usr/bin/env python3
"""c3x adversarial reconnect suite on the COMPILED image, with libmaple's REAL receive path.

Unlike the other emulated suites, usb_cdcacm_rx / usb_cdcacm_peek / usb_cdcacm_data_available are NOT stubbed: the
compiled libmaple code runs on its own 256-byte ring (vcomBufferRx, rx_head, rx_tail). Only what the USB interrupt
does is injected, the way libmaple does it:
  * packet arrival = vcomDataRxCb: copy <= 64 bytes at rx_head; the endpoint is re-armed only while < 192 bytes are
    unread, or once usb_cdcacm_rx has drained to <= 64 (until then the host holds its data);
  * bus reset = usbReset: rx_head = rx_tail = 0 (line_dtr_rts is NOT reset);
  * SET_CONTROL_LINE_STATE = store line_dtr_rts, call the installed iface hook (test_reconnect_latch_c3x.Usb).
An interrupt is simulated at chosen instruction boundaries of loop code only while CPSR.I is clear (masked windows
defer it), to test the latch against every interleaving with the loop's masked byte take.

    python3 takeover/verification/test_c3x_adversarial.py --elf <c3x elf> [--r1 <c3x r1 elf>] --nm <nm>
"""
import argparse, struct, sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_dtr_race import Mod, lines_of, L  # noqa: E402
from test_reconnect_latch_c3x import Usb, stop_at_iwdg  # noqa: E402
from unicorn import UC_HOOK_CODE  # noqa: E402
from unicorn.arm_const import UC_ARM_REG_CPSR  # noqa: E402

A = None
FW = "p51r2c3x"


class Ring(Mod):
    """Module with libmaple's real CDC receive code; the host's unsent data waits in self.host_q."""

    def __init__(self, elf, nm, head=0):
        super().__init__(elf, nm)
        s = self.e.sym
        for name in ("usb_cdcacm_rx", "usb_cdcacm_data_available"):
            self.e.stub.pop(s[name], None)
        self.host_q = bytearray(); self.ep_valid = True
        self.set_ring(head, head)
        stop_at_iwdg(self.e)

    def r32(self, n): return struct.unpack("<I", self.e.u.mem_read(self.e.sym[n], 4))[0]
    def w32(self, n, v): self.e.u.mem_write(self.e.sym[n], struct.pack("<I", v & 0xFFFFFFFF))
    def set_ring(self, h, t): self.w32("rx_head", h); self.w32("rx_tail", t)
    def unread(self): return (self.r32("rx_head") - self.r32("rx_tail")) & 255

    def deliver(self):
        """The host's pending OUT packets, as far as libmaple's endpoint accepts them."""
        while self.host_q and (self.ep_valid or self.unread() <= 64):
            pkt = self.host_q[:64]; del self.host_q[:64]
            h = self.r32("rx_head"); base = self.e.sym["vcomBufferRx"]
            for b in pkt:
                self.e.u.mem_write(base + h, bytes([b])); h = (h + 1) & 255
            self.w32("rx_head", h)
            self.ep_valid = self.unread() < 256 - 64

    def bus_reset(self): self.set_ring(0, 0); self.host_q.clear()

    def send(self, *bodies, seqs=None, passes=3):
        n0 = len(self.lines); self.host_q += lines_of(list(bodies)); self.deliver()
        for _ in range(passes): self.service_pass()
        return self.lines[n0:]


    def call_service(self):
        self.deliver(); self.t += 1; self.e.set_ms(self.t); n = self.e.call("p51_service()"); self.deliver(); return n

    def service_pass(self, ms=5):
        self.deliver(); super().service_pass(ms); self.deliver()


def reconnect(m, u, twice=False):
    """Old host closes (its undelivered data is discarded by its OS: assumption H1), new host opens."""
    m.host_q.clear(); u.line_state(0); u.line_state(1)
    if twice: u.line_state(0); u.line_state(1)

class RingTransport:
    def __init__(self, m): self.m = m; m.raw = True
    def write(self, data): self.m.host_q += data; self.m.deliver()
    def read(self):
        self.m.service_pass(); out = bytes(self.m.e.out); self.m.e.out.clear(); return out
    def now(self): return self.m.t / 1000.0
    def idle(self): pass
    def close(self): pass


def module(head=0, elf=None):
    m = Ring(elf or A.elf, A.nm, head=head); u = Usb(m, wrapped=True); u.line_state(1)    # host attached
    return m, u


def stale_lines(n0, n):
    return lines_of([f"{s} STATUS" for s in range(n0, n0 + n)])


def link(m):
    return L.Link(RingTransport(m), expect_fw=FW, legacy_fw=FW, arm_without_nonce=True)


def stale_seen(lk, lo=100):
    return sorted({r.seq for r in lk.replies if r.seq >= lo})


class Adversarial(unittest.TestCase):
    def test_A1_ring_wraparound(self):
        """Stale bytes that wrap the 256-byte ring, then a fast reconnect: none executes, the new host is served."""
        for head in (0, 130, 200, 250, 255):
            m, u = module(head)
            m.host_q += stale_lines(100, 9); m.deliver()                 # 9 x 15 B = 135 B across index 255 -> 0
            u.line_state(0); u.line_state(1)
            lk = link(m); info = lk.open()
            self.assertEqual(stale_seen(lk), [], head); self.assertEqual(info["fw"], FW)

    def test_A2_full_ring_and_waiting_host_data(self):
        """255 stale bytes (endpoint NAKing), reconnect, new host's lines wait in the host: all stale discarded, all new served."""
        m, u = module(77)
        m.host_q += stale_lines(100, 30)[:400]; m.deliver()
        self.assertGreaterEqual(m.unread(), 192)
        reconnect(m, u)
        lk = link(m); lk.open()
        self.assertEqual(stale_seen(lk), [])
        self.assertTrue(lk.status() is not None)

    def test_A3_repeated_rapid_reconnects(self):
        """20 reconnects, each with stale input, some with two rises before a poll and some during a discard."""
        m, u = module(13)
        for k in range(20):
            m.host_q += stale_lines(100 + 10 * k, 3) + b"55 ARM n"; m.deliver()
            reconnect(m, u, twice=k % 3 == 0)
            if k % 4 == 1: m.call_service()                               # mid-discard
        lk = link(m); lk.open()
        self.assertEqual(stale_seen(lk, 55), [])

    def test_A4_partial_command_across_the_boundary(self):
        m, u = module()
        m.host_q += b"57 ARM n1 60 PM"; m.deliver()
        u.line_state(0); u.line_state(1)
        lk = link(m); lk.open()
        self.assertEqual(stale_seen(lk, 50), []); self.assertEqual(lk.bad_lines, 0)

    def test_A5_pending_apply_in_ring_and_restart_pending(self):
        """APPLY still in the ring: never runs. APPLY already executed with its restart pending: the boundary revokes."""
        from repro_usbctl1 import arm_validate
        m, u = module(); h = arm_validate(m); r0 = m.restarts
        m.raw = True; m.host_q += lines_of([f"5 APPLY {h}"]); m.deliver()
        u.line_state(0); u.line_state(1)
        lk = link(m); lk.open(); st = lk.status()
        self.assertEqual(m.restarts - r0, 0); self.assertEqual(st["act"], "RX00"); self.assertFalse(st.get("arm"))
        m2, u2 = module(); h2 = arm_validate(m2); r2 = m2.restarts
        m2.raw = True; m2.host_q += lines_of([f"5 APPLY {h2}"]); m2.deliver()
        m2.call_service()                                                 # APPLY executes; restart not yet consumed
        u2.line_state(0); u2.line_state(1)
        lk2 = link(m2); lk2.open(); st2 = lk2.status()
        self.assertIn(m2.restarts - r2, (0, 2)); self.assertEqual((st2["act"], st2["eff"]), ("RX00", "RX00"))

    def test_A6_pending_reply_not_delivered_to_new_host(self):
        """r2: a reply formatted for the old host (host not reading) is dropped at the new connection."""
        m, u = module(); m.raw = True
        m.e.tx_accept = 0
        m.host_q += lines_of(["71 HELLO", "77 STATUS"]); m.deliver()
        for _ in range(6): m.call_service()
        u.line_state(0); u.line_state(1); m.e.tx_accept = 64; m.e.out.clear()
        lk = link(m); lk.open()
        self.assertEqual(stale_seen(lk, 70), [], [r.code for r in lk.replies])

    def test_A7_stale_hello_cannot_open_a_session(self):
        m, u = module(); m.raw = True
        m.host_q += lines_of(["1 HELLO"]); m.deliver()
        u.line_state(0); u.line_state(1)
        lk = link(m)
        r = lk.command("ARM", "n1", 60, "PMRF")
        self.assertEqual(r.code, "NEED_HELLO")

    def test_A8_new_session_bytes_are_never_discarded(self):
        """New host writes immediately after the rise, before any poll, in several packets: every line is answered."""
        m, u = module(240); m.raw = True
        m.host_q += stale_lines(100, 5); m.deliver()
        u.line_state(0); u.line_state(1)
        new = lines_of(["1 HELLO"] + [f"{s} PING" for s in range(2, 20)])
        m.host_q += new; m.deliver()
        got = set()
        for _ in range(40):
            m.service_pass(); got |= {int(l.split(",")[1]) for l in bytes(m.e.out).decode().split("\n") if l.startswith("Z,")}
            m.e.out.clear()
        self.assertTrue(set(range(1, 20)) <= got, sorted(got)); self.assertFalse(got & set(range(100, 105)))

    def test_A9_bus_reset_with_a_pending_stale_claim(self):
        """r3: rise latched with stale bytes, bus reset clears the ring before the poll, the host re-enumerates and opens
        (DTR=1 while libmaple still holds DTR=1). The new host's bytes must not be eaten as stale."""
        m, u = module(); m.raw = True
        m.host_q += stale_lines(100, 8); m.deliver()
        u.line_state(0); u.line_state(1)                                  # stale claim pending
        m.bus_reset(); m.e.host = False
        for _ in range(4): m.call_service()                                # unplugged: loop sees no host
        m.e.host = True; u.line_state(1)                                   # re-enumerated, port opened: DTR=1 again
        lk = link(m); info = lk.open()
        self.assertEqual(info["fw"], FW); self.assertEqual(stale_seen(lk), [])

    def test_A10_r1_lacks_the_r2_fix(self):
        """Negative control: c3x r1 (27309597) delivers the old host's pending reply to the new host."""
        if not A.r1:
            self.skipTest("--r1 not given")
        m, u = module(elf=A.r1); m.raw = True; m.e.tx_accept = 0
        m.host_q += lines_of(["71 HELLO", "77 STATUS"]); m.deliver()
        for _ in range(6): m.call_service()
        u.line_state(0); u.line_state(1); m.e.tx_accept = 64; m.e.out.clear()
        lk = link(m); lk.open()
        self.assertEqual(stale_seen(lk, 70), [71], "r1 sends the old HELLO's pending reply to the new host")


def logger_after_fast_reconnect(elf):
    """Old host takes only 7 bytes of a P line, then DTR falls and rises between two service calls. Returns the lines
    the NEW host receives."""
    m, u = module(elf=elf); m.raw = True
    for _ in range(8): m.call_service()
    m.e.out.clear()
    for k in range(4): m.e.record(1, k, 2, 3)
    m.e.tx_accept = 7; m.call_service(); m.e.out.clear()               # a partial P line went to the old host
    u.line_state(0); u.line_state(1)                                    # fast reconnect, unseen by any service call
    m.e.tx_accept = 64
    for _ in range(8): m.call_service()
    return [l for l in bytes(m.e.out).decode("latin-1").split("\n") if l.strip()]


class LoggerBoundary(unittest.TestCase):
    """Evidence-stream integrity (not control safety): r5 ends the logger session at a new connection."""

    def test_E1_new_host_stream_starts_with_session_and_has_no_fragment(self):
        lines = logger_after_fast_reconnect(A.elf)
        self.assertTrue(lines and lines[0].startswith("P,") and ",SESSION," in lines[0], lines[:3])
        self.assertEqual([l for l in lines if not l.startswith(("P,", "Z,"))], [], "no fragment of the old line")
        self.assertTrue(any(",A0_SEND," in l or ",IDENT," in l for l in lines), "queued records still delivered")

    def test_E2_r4_lacks_it(self):
        """Negative control: r4 continues the old partial line to the new host and emits no SESSION marker."""
        if not A.r4:
            self.skipTest("--r4 not given")
        lines = logger_after_fast_reconnect(A.r4)
        self.assertTrue([l for l in lines if not l.startswith(("P,", "Z,"))] or not any(",SESSION," in l for l in lines), lines[:3])


class Concurrency(unittest.TestCase):
    def test_C1_latch_at_every_instruction_of_a_discarding_and_reading_poll(self):
        """A DTR rise at each instruction boundary of a service call that is discarding stale bytes and reading new ones:
        deferred while CPSR.I is set (the masked take), delivered otherwise. Invariant: no stale line executes and no
        byte present before the rise is read as input."""
        probe, _ = module(); probe.raw = True
        probe.host_q += stale_lines(100, 4); probe.deliver(); _.line_state(0); _.line_state(1)
        probe.host_q += lines_of(["1 HELLO"]); probe.deliver()
        n = probe.call_service()
        masked = 0; worst = 0
        for k in range(0, n, max(1, n // 240)):
            m, u = module(); m.raw = True
            m.host_q += stale_lines(100, 4); m.deliver(); u.line_state(0); u.line_state(1)
            olds = [("150 HELLO", 150), ("151 HELLO", 151), ("152 HELLO", 152)]   # each execution bumps the session
            base = m.r32("p51ctl_taken") + m.unread()
            ends, pos = {}, base
            for body, s in olds:
                pos += len(lines_of([body])); ends[s] = pos - 1        # executed when its '\r' is read; '\n' is blank
            m.host_q += lines_of([b for b, _ in olds]); m.deliver()
            state = {"i": 0, "pending": False, "done": False, "taken_at": None}

            def hook(uc, addr, size, _):
                state["i"] += 1
                if state["done"] or (state["i"] < k and not state["pending"]):
                    return
                if uc.reg_read(UC_ARM_REG_CPSR) & 0x80:                 # I set: masked, the interrupt waits
                    state["pending"] = True; return
                # interrupt: what the c3x hook does on a DTR rise (its own code is tested in test_reconnect_latch_c3x)
                taken = m.r32("p51ctl_taken"); state["taken_at"] = taken
                m.w32("p51ctl_cut", taken + m.unread()); m.w32("p51ctl_gen", m.r32("p51ctl_gen") + 1); state["done"] = True
            h = m.e.u.hook_add(UC_HOOK_CODE, hook)
            m.call_service(); m.e.u.hook_del(h)
            masked += state["pending"]
            m.host_q.clear()
            lk = link(m); lk.open()
            executed = lk.replies[-1].session - 1                        # sessions opened by stale HELLOs (+ ours)
            if state["done"]:
                # a line may run only if its last byte was taken before the interrupt; a line still (partly) in the
                # ring at the rise must never run. Replies are no evidence (r2 drops them): the session counter is.
                allowed = sum(1 for e in ends.values() if e <= state["taken_at"])
                self.assertLessEqual(executed, allowed, (k, executed, allowed, state))
                worst = max(worst, executed - allowed)
        self.assertGreater(masked, 0, "some interrupts fell inside a masked take and were deferred")

    def test_C2_take_is_masked_and_short(self):
        """Disassembly: p51ctl_take masks (cpsid i ... cpsie i) around usb_cdcacm_rx; the masked window, executed with the
        real libmaple code, is measured in instructions."""
        m, u = module(); m.raw = True
        m.host_q += b"x"; m.deliver()
        span = {"in": False, "n": 0, "max": 0}

        def hook(uc, addr, size, _):
            i = uc.reg_read(UC_ARM_REG_CPSR) & 0x80
            if i: span["n"] += 1; span["in"] = True
            elif span["in"]: span["max"] = max(span["max"], span["n"]); span["n"] = 0; span["in"] = False
        h = m.e.u.hook_add(UC_HOOK_CODE, hook)
        m.e.call("p51ctl_take()"); m.e.u.hook_del(h)
        print(f"\n  masked window of one byte take: {span['max']} instructions")
        A.masked_instr = span["max"]
        self.assertTrue(0 < span["max"] < 200)


def main():
    global A
    ap = argparse.ArgumentParser()
    ap.add_argument("--elf", required=True); ap.add_argument("--r1"); ap.add_argument("--r4"); ap.add_argument("--nm", required=True)
    A, rest = ap.parse_known_args()
    unittest.main(argv=[sys.argv[0]] + rest, verbosity=2)


if __name__ == "__main__":
    main()
