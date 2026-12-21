#!/usr/bin/env python3
"""The firmware's control core (P51_usb_control.h, compiled unchanged for the PC) against every requirement.
Offline logic tests: no timing on hardware is implied.   python3 test_p51ctl_firmware.py"""
import json, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fwctl import FW, fields, frame  # noqa: E402

PRE = "PMRF"


class Base(unittest.TestCase):
    def setUp(self):
        self.f = FW(); self.n = 0

    def c(self, body, t=None):
        self.n += 1
        return fields(self.f.cmd(f"{self.n} {body}", t))

    def armed(self, lease=60, t=1000):
        self.c("HELLO", t); return self.c(f"ARM n1 {lease} {PRE}", t)

    def apply(self, p=4, t=1000):
        self.c(f"SET preset RX{p:02d}", t); v = self.c("VALIDATE", t)
        return self.c(f"APPLY {self.f.hash(p)}", t), v


class Identity(Base):
    def test_ack_fields_and_checksum(self):
        a = self.c("PING")
        self.assertEqual((a["seq"], a["ok"], a["code"], a["fw"], a["exp"]), (1, True, "PING", "p51r2c1", "RX00"))
        self.assertEqual(a["cfg"], self.f.hash(0)); self.assertIn("s", a); self.assertIn("e", a)

    def test_caps_and_verbs(self):
        self.assertEqual(self.c("CAPS")["code"], "CAPS;p=1;pr=0-9;lm=120;lk=2000")
        self.assertIn("APPLY", self.c("VERBS")["code"])

    def test_reserved_verbs_unsupported(self):
        for v in ("BIND 1", "LOG 0", "EXP A", "PARAM x 1"):
            a = self.c(v); self.assertFalse(a["ok"]); self.assertEqual(a["code"], "UNSUPPORTED")

    def test_unknown_verb(self):
        self.armed(); self.assertEqual(self.c("THROTTLE 50")["code"], "UNKNOWN_VERB")

    def test_hash_rule(self):
        # FNV-1a 32 over [PROTO=1, index, high, low, a1, listen, grid, reconnect, cold]
        def fnv(b):
            h = 2166136261
            for x in b: h = ((h ^ x) * 16777619) & 0xFFFFFFFF
            return f"{h:08x}"
        tab = [(8, 0x14, 14, 0, 0, 0, 0), (9, 0x13, 28, 1, 1, 0, 0)]
        self.assertEqual(self.f.hash(0), fnv([1, 0, *tab[0]])); self.assertEqual(self.f.hash(4), fnv([1, 4, *tab[1]]))


class Authorisation(Base):
    def test_disabled_by_default(self):
        self.f.set(option=0); a = self.c(f"ARM n 60 {PRE}")
        self.assertEqual(a["code"], "OPTION_NOT_PERMIT"); self.assertFalse(self.f.st("armed"))
        self.f.set(option=2); self.assertEqual(self.c("SET preset RX04")["code"], "NOT_ARMED")

    def test_prereq_lease_and_double_arm(self):
        self.assertEqual(self.c("ARM n 60 PMR")["code"], "PREREQ_MISSING")
        self.assertEqual(self.c(f"ARM n 121 {PRE}")["code"], "LEASE_RANGE")
        self.assertEqual(self.c(f"ARM n 0 {PRE}")["code"], "LEASE_RANGE")
        self.assertTrue(self.c(f"ARM n 10 {PRE}")["ok"])
        self.assertEqual(self.c(f"ARM n 100 {PRE}")["code"], "ALREADY_ARMED")

    def test_traffic_does_not_extend_lease(self):
        self.armed(lease=10, t=1000)
        for t in range(1500, 10900, 500): self.c("PING", t)
        self.f.at(11000); self.f.service(); self.assertFalse(self.f.st("armed"))

    def test_renew_needs_nonce_and_bound(self):
        self.armed(lease=10)
        for t in range(1500, 5000, 500): self.c("PING", t)
        self.assertEqual(self.c("RENEW bad 10", 5000)["code"], "RENEW_REFUSED")
        self.assertEqual(self.c("RENEW n1 121", 5000)["code"], "RENEW_REFUSED")
        self.assertTrue(self.c("RENEW n1 10", 5000)["ok"])
        for t in range(5500, 14000, 500): self.c("PING", t)
        self.f.at(14000); self.f.service(); self.assertTrue(self.f.st("armed"))

    def test_select_validate_apply(self):
        self.armed()
        self.assertEqual(self.c("APPLY 00000000")["code"], "APPLY_REFUSED")
        self.assertEqual(self.c("VALIDATE")["code"], "NOTHING_TO_VALIDATE")
        self.assertEqual(self.c("SET preset RX10")["code"], "PRESET_RANGE")
        self.assertEqual(self.c("SET preset RX04")["code"], "REQUESTED_RX04")
        self.assertEqual(self.f.st("restart_req"), 0)
        v = self.c("VALIDATE"); self.assertEqual(v["code"], f"PENDING_RX04_{self.f.hash(4)}")
        self.assertEqual(self.c("APPLY deadbeef")["code"], "APPLY_REFUSED")
        self.assertEqual(self.f.st("restart_req"), 0)
        a = self.c(f"APPLY {self.f.hash(4)}"); self.assertEqual(a["code"], "APPLIED_RX04")
        self.assertEqual(self.f.L.h_flag(), 1); self.assertEqual(self.f.st("effective"), 4); self.assertEqual(self.f.st("active"), 0)
        self.assertEqual(self.f.init(), 4); self.assertEqual(self.f.st("active"), 4)
        self.assertEqual(self.c("PING")["exp"], "RX04")

    def test_set_after_validate_clears_pending(self):
        self.armed(); self.c("SET preset RX04"); self.c("VALIDATE"); self.c("SET preset RX03")
        self.assertEqual(self.c(f"APPLY {self.f.hash(4)}")["code"], "APPLY_REFUSED")

    def test_apply_same_preset_no_restart(self):
        self.armed(); a, _ = self.apply(0); self.assertTrue(a["ok"]); self.assertEqual(self.f.L.h_flag(), 0)

    def test_apply_refused_while_binding(self):
        self.armed(); self.c("SET preset RX04"); self.c("VALIDATE"); self.f.set(bind=1)
        self.assertEqual(self.c(f"APPLY {self.f.hash(4)}")["code"], "BIND_ACTIVE")


class Revocation(Base):
    def running(self, lease=60):
        self.armed(lease); self.apply(4); self.f.init(); self.assertEqual(self.f.st("active"), 4)

    def reverted(self, why):
        out = self.f.service() + self.f.service()
        self.assertFalse(self.f.st("armed")); self.assertEqual(self.f.L.h_flag(), 1); self.assertEqual(self.f.init(), 0)
        if why: self.assertIn(f"REVOKED_{why}", out)

    def test_stop(self):
        self.running(); self.assertEqual(self.c("STOP")["code"], "STOPPED"); self.reverted(None)

    def test_stop_with_reused_seq(self):
        self.running(); a = fields(self.f.cmd(f"{self.n} STOP")); self.assertEqual(a["code"], "STOPPED"); self.reverted(None)

    def test_disarm(self):
        self.running(); self.c("DISARM"); self.reverted(None)

    def test_lease(self):
        self.running(lease=5); self.f.at(1000 + 5000); self.reverted("LEASE")

    def test_link_watchdog(self):
        self.running(lease=120); self.f.at(1000 + 2001); self.reverted("LINK")

    def test_usb_disconnect(self):
        self.running(); self.f.set(host=0); self.f.service(); self.f.set(host=1); self.reverted("USB")

    def test_option_veto(self):
        self.running(); self.f.set(option=0); self.reverted("OPTION")

    def test_transmitter_model_change(self):
        self.running(); self.f.set(tx=1); self.f.service()
        self.assertFalse(self.f.st("armed")); self.assertEqual(self.f.init(), 1)

    def test_transmitter_bind_wins_at_init(self):
        self.armed(); self.apply(4); self.f.set(bind=1)
        self.assertEqual(self.f.init(), 0)                   # protocol init during a bind uses the radio's preset
        self.assertFalse(self.f.st("armed")); self.assertIn("REVOKED_BIND", self.f.service())

    def test_revoke_before_restart_cancels_it(self):
        self.armed(); self.apply(4); self.c("STOP")
        self.assertEqual(self.f.st("restart_req"), 0); self.assertEqual(self.f.init(), 0)

    def test_reset_state(self):
        self.running(); self.f.L.h_reset()
        self.assertFalse(self.f.st("armed")); self.assertEqual(self.f.st("override"), 255)


class Transport(Base):
    def test_retransmission_replays_without_reexecution(self):
        self.armed(); a = self.f.cmd(f"{self.n + 1} SET preset RX04"); b = self.f.cmd(f"{self.n + 1} SET preset RX04")
        self.assertEqual(a, b); self.assertEqual(self.f.st("lines"), 4)

    def test_reused_seq_different_text(self):
        self.c("PING"); a = fields(self.f.cmd(f"{self.n} CAPS")); self.assertEqual(a["code"], "SEQ_REUSED"); self.assertFalse(a["ok"])

    def test_hello_allows_sequence_restart(self):
        self.c("PING"); self.c("PING"); fields(self.f.cmd("1 HELLO"))
        self.assertEqual(fields(self.f.cmd("1 PING"))["code"], "PING")         # HELLO cleared the duplicate memory
        self.assertEqual(fields(self.f.cmd("1 CAPS"))["code"], "SEQ_REUSED")

    def test_framing_errors_echo_seq(self):
        self.assertEqual(fields(self.f.raw("12 PING*00\n"))["seq"], 12)
        a = fields(self.f.raw("13 PING\n")); self.assertEqual((a["seq"], a["code"]), (13, "NO_CHECKSUM"))
        self.assertEqual(fields(self.f.raw(frame("0 PING") + "\n"))["code"], "SYNTAX")
        self.assertEqual(fields(self.f.raw(frame("x PING") + "\n"))["seq"], 0)

    def test_lowercase_checksum_rejected(self):
        b = "5 PING"; x = 0
        for ch in b.encode(): x ^= ch
        self.assertEqual(fields(self.f.raw(f"{b}*{x:02x}\n"))["code"], "BAD_CHECKSUM" if f"{x:02x}" != f"{x:02X}" else "PING")

    def test_overlong_line(self):
        self.assertEqual(fields(self.f.raw("7 PING " + "A" * 80 + "*00\n"))["code"], "LINE_TOO_LONG")
        self.assertTrue(self.c("PING")["ok"])

    def test_bounded_work_per_poll(self):
        burst = "".join(frame(f"{i} PING") + "\n" for i in range(1, 30))
        self.f.L.h_feed(burst.encode(), len(burst))
        out = self.f.service()
        self.assertEqual(out.count("\n"), 1)
        self.assertLessEqual(self.f.st("max_bytes_poll"), 64)
        replies = out
        for _ in range(200): replies += self.f.service()
        self.assertEqual(replies.count("Z,"), 29)

    def test_backpressure_holds_input(self):
        two = frame("1 PING") + "\n" + frame("2 PING") + "\n"
        self.f.L.h_feed(two.encode(), len(two))
        self.f.L.h_poll_only(); left = self.f.L.h_pending_in()
        for _ in range(5): self.f.L.h_poll_only()             # reply 1 not taken: line 2 must stay unread
        self.assertEqual(self.f.L.h_pending_in(), left); self.assertGreater(left, 0)
        out = "".join(self.f.service() for _ in range(3))
        self.assertEqual([fields(l)["seq"] for l in out.strip().split("\n")], [1, 2])

def write_vectors(path):
    f = FW(); out = []
    script = [(1000, "1 HELLO"), (1000, "2 CAPS"), (1000, f"3 ARM n1 60 {PRE}"), (1000, "4 SET preset RX04"), (1000, "5 VALIDATE"),
              (1000, f"6 APPLY {f.hash(4)}"), ("init", None), (1100, "7 STATUS"), (1100, "7 STATUS"), (1100, "7 PING"),
              (1200, "8 BIND 1"), (1200, "9 STOP"), ("init", None), (1300, "10 STATUS"), (1300, "raw:11 PING*00")]
    for t, b in script:
        if t == "init":
            out.append({"protocol_init": f.init()}); continue
        line = b[4:] if b.startswith("raw:") else frame(b)
        r = f.raw(line + "\n", t).strip()
        out.append({"t_ms": t, "in": line, "out": r.split("\n")})
    Path(path).write_text(json.dumps({"option": 2, "edgetx_preset": 0, "steps": out}, indent=1) + "\n")


class Vectors(unittest.TestCase):
    def test_vectors_current(self):
        import tempfile
        p = Path(tempfile.mkstemp()[1]); write_vectors(p)
        self.assertEqual(json.loads(p.read_text()), json.loads((Path(__file__).parent / "fw_vectors.json").read_text()))


if __name__ == "__main__":
    if "--write-vectors" in sys.argv:
        write_vectors(Path(__file__).parent / "fw_vectors.json"); sys.argv.remove("--write-vectors")
    unittest.main(verbosity=1)
