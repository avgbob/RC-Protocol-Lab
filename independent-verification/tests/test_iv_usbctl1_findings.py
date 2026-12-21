#!/usr/bin/env python3
"""Regression fixtures for the independent USBCTL1 findings, run against the COMPILED image (Unicorn).
Each test asserts the SPECIFIED behaviour. On ac04210 the IV-F001..F003 tests fail (expectedFailure documents the
defect); when a corrected image passes them, remove the decorator. Usage:
    python3 test_iv_usbctl1_findings.py [--elf <firmware.elf(.xz)>] [--fixed]"""
import argparse, sys, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "tools"))
from iv_ctl_emu import Fw, frame          # noqa: E402
from iv_spec_model import cfg             # noqa: E402
_ap = argparse.ArgumentParser(); _ap.add_argument("--elf", default=str(HERE.parent / "fixtures/usbctl1_510b8ec1.elf.xz"))
_ap.add_argument("--fixed", action="store_true")
A, _REST = _ap.parse_known_args()


def defect(f):
    return f if A.fixed else unittest.expectedFailure(f)


def armed_pending(f, preset=4):
    for i, b in enumerate(["HELLO", "ARM n 60 PMRF", f"SET preset RX{preset:02d}", "VALIDATE"], 1):
        f.send(frame(f"{i} {b}")); f.service(3)
    f.replies()


class Findings(unittest.TestCase):
    def fw(self): return Fw(A.elf)

    @defect
    def test_F012_stale_input_never_runs_and_new_host_is_served(self):
        """IV-F012: a line left in the CDC ring by a vanished host must not execute after a DTR-only reconnect,
        and the new host's first lines must (libmaple-faithful USB stub)."""
        f = self.fw(); armed_pending(f); f.send(frame("5 STOP")); f.service(3); f.replies()
        f.send(frame("6 ARM n2 60 PMRF"))                     # old host wrote, then vanished before it was read
        f.host = False; f.service(4)
        f.host = True; f.send(frame("1 HELLO") + frame("2 CAPS")); f.service(6)
        codes = [r["code"] for r in f.replies()]
        self.assertFalse(any(c.startswith("ARMED") for c in codes), codes)
        self.assertIn("SESSION", codes); self.assertTrue(any(c.startswith("CAPS;") for c in codes), codes)

    @defect
    def test_F001_revocation_before_restart_causes_no_restart(self):
        """CONTROL_PROTOCOL.md s3: 'An APPLY whose restart has not yet happened is cancelled without any restart.'"""
        for rev in ("STOP", "DISARM", "HELLO"):
            f = self.fw(); armed_pending(f)
            f.send(frame(f"5 APPLY {cfg(4)}") + frame(f"6 {rev}")); f.service(2)   # two service calls in one idle pass
            self.assertFalse(f.restart_pending(), rev)

    @defect
    def test_F002_no_rf_effect_outside_sgf22_f35(self):
        f = self.fw(); f.protocol(14)            # Bayang selected at the radio, option 2
        armed_pending(f); f.send(frame(f"5 APPLY {cfg(4)}")); f.service(3)
        self.assertFalse(f.restart_pending())

    @defect
    def test_F003_replayed_reply_does_not_carry_stale_state(self):
        f = self.fw(); armed_pending(f)
        f.send(frame(f"5 APPLY {cfg(4)}")); f.service(3); f.replies(); f.protocol_init()
        f.send(frame(f"5 APPLY {cfg(4)}")); f.service(3)
        r = f.replies()[-1]["raw"]
        self.assertTrue("exp=RX04" in r or ";rep" in r, r)    # either current state or an explicit replay marker

    def test_old_configuration_cannot_be_applied(self):
        f = self.fw(); armed_pending(f, 4)
        f.send(frame("5 SET preset RX03") + frame("6 VALIDATE") + frame(f"7 APPLY {cfg(4)}")); f.service(9)
        self.assertEqual([r["code"] for r in f.replies()][-1], "APPLY_REFUSED"); self.assertFalse(f.restart_pending())

    def test_no_command_executes_after_lease(self):
        f = self.fw()
        for i, b in enumerate(["HELLO", "ARM n 2 PMRF", "SET preset RX04", "VALIDATE"], 1):
            f.send(frame(f"{i} {b}")); f.service(3)
        f.set_ms(f.ms + 1500); f.send(frame("5 PING")); f.service(3)
        f.set_ms(f.ms + 600); f.send(frame(f"6 APPLY {cfg(4)}")); f.service(3)
        self.assertEqual([r["code"] for r in f.replies()][-1], "NOT_ARMED"); self.assertFalse(f.restart_pending())

    def test_radio_wins_at_restart(self):
        for env in ("rx", "bind"):
            f = self.fw(); armed_pending(f); f.send(frame(f"5 APPLY {cfg(4)}")); f.service(3)
            f.rx(1) if env == "rx" else f.bind(True)
            self.assertEqual(f.protocol_init(), 1 if env == "rx" else 0, env)

    def test_seq_wraparound(self):
        f = self.fw()
        for s in (65535, 1, 2): f.send(frame(f"{s} PING")); f.service(3)
        self.assertEqual([r["code"] for r in f.replies()], ["PING"] * 3)

    def test_bind_paths_leave_no_stale_restart(self):
        """Bind-state specification (IV-F001 residual): APPLY is refused while binding, and every way a bind can START
        raises and consumes its own restart in Update_All(). So after APPLY the bind bit can change only through a
        restart that already ran; no control-raised restart may survive into it."""
        f = self.fw(); armed_pending(f)
        f.send(frame(f"5 APPLY {cfg(4)}")); f.service(1)
        f.bind(True); f.radio_change(rx=0)          # radio bind start: flag raised and consumed in the same Update_All
        self.assertEqual(f.inits[-1], 0)            # the radio's preset runs (bind wins)
        f.send(frame("6 STOP")); f.service(3)
        self.assertFalse(f.restart_pending())       # nothing pending after the radio's own restart and the STOP

    def test_bind_refused_states(self):
        f = self.fw(); f.bind(True)
        f.send(frame("1 HELLO") + frame("2 ARM n 60 PMRF")); f.service(6)
        self.assertEqual([r["code"] for r in f.replies()][-1], "BIND_ACTIVE")

    def test_F004_hello_then_retransmitted_arm_rearms(self):
        """Documented weakness (improvement): HELLO clears duplicate memory, so a host retransmission of an ARM from
        before HELLO re-arms without new operator confirmations. Asserts current behaviour."""
        f = self.fw()
        for b in ("1 HELLO", "2 ARM n 60 PMRF", "3 STOP", "1 HELLO", "2 ARM n 60 PMRF"):
            f.send(frame(b)); f.service(3)
        self.assertEqual([r["code"] for r in f.replies()][-1], "ARMED_60")


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]] + _REST, verbosity=1)
