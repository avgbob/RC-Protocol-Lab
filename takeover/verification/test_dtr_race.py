#!/usr/bin/env python3
"""DTR disconnect/reconnect races on the COMPILED USBCTL2 image (takeover/verification/DTR_RECONNECT_GUARANTEES.md).

The real host layer (hopdiag-ng/host/p51ctl_link.Link) talks to the compiled firmware's p51_service() in Unicorn,
through a libmaple-faithful USB stub: usb_cdcacm_data_available() is the ring count with no host/DTR condition, and
`host` is what USBSerial::operator bool returns (connected && configured && DTR). The firmware samples `host` once per
p51_service() call; anything that happens to DTR between two calls is invisible to it. Each test states a guarantee
(G*) or a documented non-guarantee (N*) and checks the compiled code against it.

    python3 takeover/verification/test_dtr_race.py --elf <USBCTL2 firmware.elf> --nm <arm-none-eabi-nm>
"""
import argparse, sys, unittest
from pathlib import Path

LAB = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(LAB / "hopdiag-ng" / "host"))
from repro_usbctl1 import Module, arm_validate  # noqa: E402
from emu_service import frame  # noqa: E402
import p51ctl_link as L  # noqa: E402

A = None
RING = 255          # libmaple CDC RX ring: 256 bytes, head == tail is empty (usb_cdcacm.c:264)
READ_MAX = 64       # bytes drained per p51_service() call while no host is attached (P51_usb_control.h)


class Mod(Module):
    """Module whose output is left for the transport (Link parses Z and P lines itself)."""
    raw = False

    def collect(self):
        if not self.raw:
            super().collect()

    def poll(self, host):
        """Exactly one p51_service() call with the given host state (no restart handling: tests that need restarts use
        service_pass)."""
        self.e.host = host
        self.t += 1; self.e.set_ms(self.t)
        self.e.call("p51_service()")

    def flushed(self):
        # p51ctl::S.flushed is not exported by name; count it from what is left in the ring instead
        return len(self.e.rx)


class EmuTransport:
    """Link transport over the emulated module: write fills the CDC ring, read runs one loop pass (two service calls,
    Update_All's restart) and returns everything the firmware sent."""

    def __init__(self, m):
        self.m = m; m.raw = True

    def write(self, data): self.m.e.rx += data
    def read(self):
        self.m.service_pass(ms=5)
        out = bytes(self.m.e.out); self.m.e.out.clear(); return out
    def now(self): return self.m.t / 1000.0
    def idle(self): pass
    def close(self): pass


def lines_of(bodies):
    return b"".join(frame(b).encode() + b"\r\n" for b in bodies)


class Races(unittest.TestCase):
    def mod(self):
        return Mod(A.elf, A.nm)

    def test_G1_absence_seen_for_enough_polls_drains_everything(self):
        """G1: with the host absent for ceil(U/64) consecutive service calls, all U stale bytes are discarded; none runs."""
        m = self.mod(); arm_validate(m); m.raw = True
        stale = lines_of([f"{s} STATUS" for s in range(10, 30)])[:RING]          # a full ring of stale input
        m.e.rx += stale; self.assertEqual(len(m.e.rx), RING)
        need = -(-RING // READ_MAX)
        for _ in range(need - 1): m.poll(False)
        self.assertGreater(len(m.e.rx), 0, "one call short of ceil(U/64) leaves bytes")
        m.poll(False); self.assertEqual(len(m.e.rx), 0)
        m.e.host = True
        link = L.Link(EmuTransport(m), legacy_fw=L.ACCEPTED_FW, arm_without_nonce=True); info = link.open()
        self.assertEqual(link.stale_replies, 0)
        self.assertFalse(any(r.seq >= 10 for r in link.replies), "no stale line executed")
        self.assertEqual(info["fw"], "p51r2c2")

    def test_G2_absence_seen_once_revokes_ownership(self):
        """G2: a single observed absent call revokes control (W_USB) and clears the partial line."""
        m = self.mod(); arm_validate(m)                 # HELLO, ARM, SET, VALIDATE: armed with a pending preset
        m.raw = True; m.poll(False); m.e.host = True
        link = L.Link(EmuTransport(m), legacy_fw=L.ACCEPTED_FW, arm_without_nonce=True); link.open()
        st = link.status(); self.assertFalse(st.get("arm"))
        self.assertTrue(any(r.code == "REVOKED_USB" for r in link.revocations), [r.code for r in link.replies])

    def test_N1_reconnect_between_two_service_calls_is_invisible(self):
        """N1 (non-guarantee): DTR low then high between two calls is never seen. Ownership persists until the new
        host's HELLO; stale complete lines still in the ring execute first, in the old session; the new host's open()
        still gets its own SESSION, CAPS and VERBS (host-side stale-reply rule) and the current session number."""
        m = self.mod(); arm_validate(m)                 # armed (ARMED_60 at seq 2)
        m.raw = True
        # the old host wrote its opening lines again (a retry) and a STATUS, then closed; a new host opened at once
        m.e.rx += lines_of(["1 HELLO", "2 CAPS", "7 STATUS"])
        m.e.host = False; m.e.host = True              # both edges between two p51_service() calls: no call sees False
        link = L.Link(EmuTransport(m), legacy_fw=L.ACCEPTED_FW, arm_without_nonce=True); info = link.open()
        seq1 = [r for r in link.replies if r.seq == 1]
        self.assertGreaterEqual(len(seq1), 2, "the stale HELLO executed and replied before the new one")
        self.assertTrue(any(r.seq == 7 for r in link.replies), "stale STATUS executed after the reconnect")
        last = link.replies[-1]
        self.assertEqual(info["session"], last.session, "open() reports the current session, not the stale one")
        st = link.status(); self.assertFalse(st.get("arm"), "the new host's HELLO revoked the old ownership")

    def test_N1_host_rule_is_needed(self):
        """Mutation of the host rule: without reply-kind checking, a stale reply with the HELLO's seq is accepted.
        Here the stale line is a STATUS with seq 1 (another client's numbering): its reply would be taken as HELLO's."""
        m = self.mod(); m.raw = True
        m.e.rx += lines_of(["1 STATUS"])
        m.e.host = True
        saved = dict(L.EXPECT)
        try:
            L.EXPECT.clear()
            bad = L.Link(EmuTransport(m), legacy_fw=L.ACCEPTED_FW, arm_without_nonce=True); h = bad.command("HELLO", retries=0)
            self.assertNotEqual(h.code, "SESSION", "without the rule the stale STATUS reply is taken as HELLO's")
        finally:
            L.EXPECT.update(saved)
        m2 = self.mod(); m2.raw = True; m2.e.rx += lines_of(["1 STATUS"])
        good = L.Link(EmuTransport(m2), legacy_fw=L.ACCEPTED_FW, arm_without_nonce=True); h2 = good.command("HELLO", retries=0)
        self.assertEqual(h2.code, "SESSION"); self.assertEqual(good.stale_replies, 1)

    def test_N2_absence_seen_for_too_few_calls_leaves_a_residual(self):
        """N2 (non-guarantee): the drain is bounded (64 bytes per call). U stale bytes and k observed absent calls leave
        max(0, U - 64k) bytes, which the next host's input follows in the ring. Their complete lines execute first; the
        partial last line is ended by the new host's blank line and refused (one ERR); the new host is then served."""
        m = self.mod(); m.raw = True
        stale = lines_of([f"{s} STATUS" for s in range(10, 30)])[:200]
        m.e.rx += stale
        m.poll(False)
        self.assertEqual(len(m.e.rx), 200 - READ_MAX)
        m.e.host = True
        link = L.Link(EmuTransport(m), legacy_fw=L.ACCEPTED_FW, arm_without_nonce=True); link.open()
        parts = stale[READ_MAX:].split(b"\r\n")
        complete = [int(l.split()[0]) for l in parts[1:-1] if l]        # parts[0]: tail of the cut line
        partial = int(parts[-1].split()[0])
        ok = sorted(r.seq for r in link.replies if r.seq >= 10 and r.ok)
        self.assertEqual(ok, complete, "exactly the complete stale lines after the cut ran")
        self.assertTrue(any(r.seq == partial and not r.ok for r in link.replies), "the partial line was refused")
        self.assertIsNotNone(link.caps)

    def _stale_apply(self, hello_delay_passes):
        m = self.mod(); h = arm_validate(m)
        r0 = m.restarts
        m.raw = True
        m.e.rx += lines_of([f"5 APPLY {h}"])
        m.e.host = False; m.e.host = True              # invisible reconnect
        for _ in range(hello_delay_passes): m.service_pass(ms=5)
        link = L.Link(EmuTransport(m), legacy_fw=L.ACCEPTED_FW, arm_without_nonce=True); link.open()
        for _ in range(5): link.transport.read()
        st = link.status()
        return m.restarts - r0, link, st

    def test_N1_stale_apply_bounded(self):
        """Bound on N1's effect. An authorised APPLY the old host wrote just before an invisible reconnect executes in
        the old session. If the new host's HELLO is in the same loop pass, the c2 same-pass rule withdraws the restart
        (0 restarts); if it comes later, the computer preset runs until HELLO revokes and restores the EdgeTX preset
        (2 restarts). Never 1: the module never stays on the computer preset after a new host's HELLO."""
        for delay, want in ((0, 0), (3, 2)):
            n, link, st = self._stale_apply(delay)
            self.assertTrue(any(r.seq == 5 and r.ok for r in link.replies), f"delay {delay}: stale APPLY executed")
            self.assertEqual(n, want, f"delay {delay}: restarts")
            self.assertFalse(st.get("arm"))
            self.assertEqual((st.get("act"), st.get("eff")), ("RX00", "RX00"), f"delay {delay}: EdgeTX preset in effect")


class HostOpenRate(unittest.TestCase):
    def test_G5_no_repository_tool_opens_the_module_at_1200_baud(self):
        """G5 depends on this: libmaple resets the MCU (IWDG) on a DTR falling edge while the CDC line coding is
        1200 baud (usb_serial.cpp ifaceSetupHook). Every repository tool that opens the module uses 115200."""
        import re
        roots = [LAB / "hopdiag-ng/host", LAB / "hopdiag-usb-audit/host", LAB / "p51-v13"]
        found = []
        for root in roots:
            for f in root.rglob("*.py"):
                if "vendor" in f.parts or "third_party" in f.parts or "mpmv2" in str(f):
                    continue
                src = f.read_text(errors="ignore")
                for m in re.finditer(r"serial\.Serial\(([^)]*)\)", src):
                    found.append((f.relative_to(LAB).as_posix(), m.group(1), src))
        self.assertGreaterEqual(len(found), 6, [x[:2] for x in found])
        for f, args, src in found:
            if "115200" in args:
                continue
            # a parameterised rate: its default must be 115200 and nothing in the file may pass 1200
            self.assertRegex(src, r"baud(rate)?\s*=\s*115200", f"{f}: {args}")
            self.assertNotRegex(src, r"baud(rate)?\s*=\s*1200\b", f"{f}: {args}")


def main():
    global A
    ap = argparse.ArgumentParser(); ap.add_argument("--elf", required=True); ap.add_argument("--nm", required=True)
    A, rest = ap.parse_known_args()
    unittest.main(argv=[sys.argv[0]] + rest, verbosity=2)


if __name__ == "__main__":
    main()
