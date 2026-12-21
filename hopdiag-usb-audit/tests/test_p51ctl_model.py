#!/usr/bin/env python3
"""Phase H requirements checked against the reference model tools/p51ctl_model.py. Also writes the shared vectors.

    python3 test_p51ctl_model.py [--write-vectors]"""
import json, sys, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "tools"))
import p51ctl_model as M  # noqa: E402

PRE = "".join(M.PREREQ_ALL)


class Auth(unittest.TestCase):
    def mk(self, option=M.OPTION_PERMIT, preset=0):
        m = M.Module(edgetx_preset=preset, option=option); self.n = 0; return m

    def send(self, m, body, t):
        self.n += 1
        return m.line(M.frame(f"{self.n} {body}"), t)

    def arm_apply(self, m, p=4, t=0, lease=60):
        self.send(m, "HELLO", t); self.send(m, f"ARM n1 {lease} {PRE}", t); self.send(m, f"SET preset RX{p:02d}", t)
        self.send(m, "VALIDATE", t); return self.send(m, f"APPLY {m.cfg_hash(p)}", t)

    def test_disabled_by_default_and_after_reset(self):
        m = self.mk(option=0)
        self.assertIn("ERR,OPTION_NOT_PERMIT", self.send(m, f"ARM n 60 {PRE}", 0))
        m = self.mk(); self.arm_apply(m); m.reset()
        self.assertFalse(m.armed); self.assertEqual(m.active, m.edgetx_preset)
        self.assertIn("ERR,NOT_ARMED", self.send(m, "SET preset RX04", 0))

    def test_rf_change_only_after_validate_and_matching_apply(self):
        m = self.mk(); self.send(m, f"ARM n 60 {PRE}", 0); self.send(m, "SET preset RX04", 0)
        self.assertIn("APPLY_REFUSED", self.send(m, f"APPLY {m.cfg_hash(4)}", 0))     # not validated
        self.send(m, "VALIDATE", 0)
        self.assertIn("APPLY_REFUSED", self.send(m, "APPLY deadbeef", 0))             # wrong hash
        self.assertEqual(m.reinits, 0)
        self.assertIn("OK,ACTIVE_RX04", self.send(m, f"APPLY {m.cfg_hash(4)}", 0)); self.assertEqual(m.reinits, 1)

    def test_bounded_lease_and_no_silent_extension(self):
        m = self.mk()
        self.assertIn("LEASE_RANGE", self.send(m, f"ARM n {M.LEASE_MAX_S + 1} {PRE}", 0))
        self.send(m, f"ARM n 10 {PRE}", 0)
        self.assertIn("ALREADY_ARMED", self.send(m, f"ARM n 100 {PRE}", 1000))
        for t in range(0, 9000, 1000):
            self.send(m, "PING", t); m.tick(t)                    # traffic does not extend the lease
        m.tick(10000); self.assertFalse(m.armed)
        self.assertIn(("REVOKE", "lease"), m.events)

    def test_renew_needs_nonce(self):
        m = self.mk(); self.send(m, f"ARM n1 10 {PRE}", 0)
        self.assertIn("RENEW_REFUSED", self.send(m, "RENEW wrong 10", 5000))
        self.assertIn("OK,RENEWED", self.send(m, "RENEW n1 10", 5000)); self.assertIn(("RENEW", 10), m.events)

    def test_expired_or_invalid_commands_cannot_start_rf(self):
        m = self.mk(); self.send(m, f"ARM n 5 {PRE}", 0); self.send(m, "SET preset RX04", 0)
        self.assertIn("NOT_ARMED", self.send(m, "VALIDATE", 6000)); self.assertEqual(m.reinits, 0)
        self.assertIn("BAD_CHECKSUM", m.line("99 APPLY x*00", 0))
        m2 = self.mk(); self.send(m2, f"ARM n 60 {PRE}", 0)
        self.assertIn("PRESET_RANGE", self.send(m2, "SET preset RX10", 0)); self.assertEqual(m2.reinits, 0)

    def test_operator_prerequisites_required(self):
        m = self.mk()
        self.assertIn("PREREQ_MISSING", self.send(m, "ARM n 60 PM", 0)); self.assertFalse(m.armed)

    def test_emergency_stop_reverts_to_transmitter_config(self):
        m = self.mk(preset=1); self.arm_apply(m, 4)
        self.assertEqual(m.active, 4)
        self.assertIn("OK,STOPPED", self.send(m, "STOP", 0))
        self.assertFalse(m.armed); self.assertEqual(m.active, 1)

    def test_stop_with_reused_seq_still_executes(self):
        m = self.mk(); self.arm_apply(m, 4)
        self.assertIn("OK,STOPPED", m.line(M.frame(f"{self.n} STOP"), 0)); self.assertFalse(m.armed)

    def test_disconnect_watchdog(self):
        m = self.mk(preset=0); self.arm_apply(m, 4, lease=120)
        m.tick(M.LINK_TIMEOUT_MS + 1); self.assertFalse(m.armed); self.assertEqual(m.active, 0)

    def test_transmitter_option_veto(self):
        m = self.mk(); self.arm_apply(m, 4); m.option = 0; m.tick(10)
        self.assertFalse(m.armed); self.assertEqual(m.active, 0)

    def test_reused_seq_different_command_rejected_not_false_ok(self):
        m = self.mk(); m.line(M.frame("7 PING"), 0)
        self.assertIn("ERR,SEQ_REUSED", m.line(M.frame("7 CAPS"), 0))
        self.assertIn("OK,PING", m.line(M.frame("7 PING"), 0))                     # true retransmission replays

    def test_framing_errors_echo_seq(self):
        m = self.mk()
        self.assertTrue(m.line("12 PING*00", 0).startswith("Z,12,ERR,BAD_CHECKSUM"))

    def test_ack_fields(self):
        a = self.mk().line(M.frame("1 PING"), 0)
        for f in ("fw=", "exp=RX", "cfg=", "s=", "e="):
            self.assertIn(f, a)

    def test_no_channel_or_throttle_verbs(self):
        m = self.mk(); self.send(m, f"ARM n 60 {PRE}", 0)
        for v in ("THROTTLE 10", "INIT AUTO", "BIND 1", "ROW 2", "SR 0 0 0 16"):
            self.assertIn("UNKNOWN_VERB", self.send(m, v, 0))


def vectors():
    m = M.Module(edgetx_preset=0, option=M.OPTION_PERMIT); out = []
    seq = ["1 HELLO", f"2 ARM n1 60 {PRE}", "3 SET preset RX04", "4 VALIDATE", f"5 APPLY {m.cfg_hash(4)}", "5 CAPS", "6 STOP"]
    for i, b in enumerate(seq):
        line = M.frame(b); out.append({"t_ms": i * 100, "in": line, "out": m.line(line, i * 100)})
    out.append({"t_ms": 999, "in": "9 PING*00", "out": m.line("9 PING*00", 999)})
    return out


if __name__ == "__main__":
    if "--write-vectors" in sys.argv:
        (HERE / "vectors.json").write_text(json.dumps(vectors(), indent=1) + "\n"); sys.argv.remove("--write-vectors")
    unittest.main(verbosity=1)
