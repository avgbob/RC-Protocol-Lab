#!/usr/bin/env python3
"""The firmware's control core (P51_usb_control.h, compiled unchanged for the PC) against every requirement.
Offline logic tests: no timing on hardware is implied.   python3 test_p51ctl_firmware.py"""
import json, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fwctl import FW, fields, frame, VARIANT  # noqa: E402
FW_ID = {"c3x": "p51r2c3x", "c4": "p51r2c4", "c4r3": "p51r2c4r3"}.get(VARIANT, "p51r2c2")
C4 = VARIANT in ("c4", "c4r3")   # USBCTL3: CONTROL_PROTOCOL.md §3.2 changes four expectations below, each marked "c4"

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
        self.assertEqual((a["seq"], a["ok"], a["code"], a["fw"], a["exp"]), (1, True, "PING", FW_ID, "RX00"))   # c2: new identity; c1 (510b8ec1) is superseded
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
        if C4:   # c4 §3.2.3 item 6: a bind at the radio revokes in tick(), before the line is read
            out = self.f.cmd(f"{self.n + 1} APPLY {self.f.hash(4)}"); self.n += 1
            self.assertEqual([fields(l)["code"] for l in out.split("\n")], ["REVOKED_BIND", "NOT_ARMED"]); return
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


class C2Corrections(Base):
    """Independent regressions for IV-F001/F002/F003/F012 and the bind case, in the firmware core with the c2 glue.
    pass_() is what compiled loop() does per idle pass: TWO service calls, then Update_All's restart (IV-F009)."""

    def pass_(self, t=None):
        if t is not None: self.f.at(t)
        out = self.f.service() + self.f.service()
        if self.f.L.h_flag(): self.f.init()
        return out

    def validated(self, p="RX04"):
        self.armed(); self.c(f"SET preset {p}"); v = self.c("VALIDATE"); return v["code"].rsplit("_", 1)[1]

    def test_F001_revocation_in_same_pass_withdraws_restart(self):
        for rev in ("STOP", "DISARM", "HELLO"):
            with self.subTest(rev):
                self.setUp(); h = self.validated(); r0 = self.f.L.h_restarts(); e0 = self.f.st("active")
                self.n += 1; raw = frame(f"{self.n} APPLY {h}") + "\n" + frame(f"{self.n + 1} {rev}") + "\n"; self.n += 1
                self.f.L.h_feed(raw.encode("latin-1"), len(raw))
                self.pass_(); self.pass_(); self.pass_()
                self.assertFalse(self.f.L.h_flag()); self.assertEqual(self.f.st("active"), e0)
                if C4:   # c4 §3.2.2: the revocation is processed before the release, so nothing is raised or withdrawn
                    self.assertEqual((self.f.L.h_restarts() - r0, self.f.L.h_withdrawn(), self.f.st("releases"), self.f.st("staged")),
                                     (0, 0, 0, 255))
                else:
                    self.assertGreaterEqual(self.f.L.h_withdrawn(), 1)

    def test_F001_apply_alone_still_restarts_once(self):
        h = self.validated(); r0 = self.f.L.h_restarts()
        self.c(f"APPLY {h}"); self.pass_(); self.pass_()
        self.assertEqual(self.f.st("active"), 4); self.assertEqual(self.f.L.h_restarts() - r0, 1)

    def test_F001_radio_restart_never_withdrawn(self):
        # a radio request is raised and consumed inside Update_All: the control glue never sees it pending
        h = self.validated(); self.c(f"APPLY {h}")
        self.f.L.h_radio_restart(); self.f.init()          # radio model change consumed together with ours
        self.pass_(); self.assertFalse(self.f.L.h_flag()); self.assertEqual(self.f.L.h_withdrawn(), 0)

    def test_F002_out_of_scope_refused_and_never_restarted(self):
        self.f.set(scope=0); self.c("HELLO")
        a = self.c("ARM n1 60 PMRF"); self.assertEqual((a["ok"], a["code"]), (False, "NOT_P51"))
        r0 = self.f.L.h_restarts()
        for t in range(10): self.pass_(2000 + t * 10)
        self.assertEqual(self.f.L.h_restarts(), r0)

    def test_F002_scope_loss_while_armed_revokes_and_stops_storm(self):
        h = self.validated(); self.c(f"APPLY {h}"); self.pass_(); self.assertEqual(self.f.st("active"), 4)
        self.f.set(scope=0); self.f.L.h_radio_restart(); self.f.init()   # radio switched to another protocol
        r0 = self.f.L.h_restarts(); out = ""
        for t in range(50): out += self.pass_(5000 + t * 10)
        self.assertEqual(self.f.L.h_restarts(), r0)                         # c1: one restart per pass
        self.assertIn("REVOKED_SCOPE", out); self.assertFalse(self.f.st("armed"))

    def test_F003_replay_has_current_fields(self):
        h = self.validated(); self.n += 1; s = self.n
        a = fields(self.f.cmd(f"{s} APPLY {h}")); self.pass_(); self.pass_()
        b = fields(self.f.cmd(f"{s} APPLY {h}")); st = self.c("STATUS")
        self.assertEqual(b["code"], "APPLIED_RX04;rep=1")
        for k in ("exp", "cfg", "e"): self.assertEqual(b[k], st[k], k)
        self.assertNotEqual(a["e"], b["e"])

    def test_F003_readonly_retransmission_is_fresh(self):
        # The SAME line twice in a row (a true retransmission), with a radio-side change in between: the second
        # STATUS must be re-executed (fresh content, current epoch), not replayed.
        self.armed(); self.n += 1; s = self.n
        a = fields(self.f.cmd(f"{s} STATUS"))
        self.f.L.h_radio_restart(); self.f.init()                     # radio restart: new epoch, no host command
        b = fields(self.f.cmd(f"{s} STATUS"))
        self.assertNotIn("rep=1", b["code"]); self.assertNotEqual(a["e"], b["e"]); self.assertEqual(self.f.st("lines"), 4)   # HELLO, ARM, STATUS, STATUS

    def test_F012_queued_input_discarded_after_reconnect(self):
        self.armed(); self.c("STOP")
        raw = frame(f"{self.n + 1} ARM n2 60 PMRF") + "\n"; self.f.L.h_feed(raw.encode(), len(raw))
        self.f.set(host=0); self.pass_(); self.f.set(host=1)
        out = "".join(self.pass_() for _ in range(3))
        self.assertNotIn("ARMED", out); self.assertFalse(self.f.st("armed"))
        self.assertIn("SESSION", self.f.cmd(f"{self.n + 5} HELLO"))         # the new host works normally

    def test_F012_new_host_first_line_not_discarded(self):
        # the reconnect race found by the IV differential: a new host's first line, written right after it attaches,
        # must execute (stale bytes were drained while no host was attached)
        raw = frame(f"{self.n + 1} PING") + "\n"; self.f.L.h_feed(raw.encode(), len(raw))
        self.f.set(host=0); self.pass_(); self.f.set(host=1)
        raw = frame("1 HELLO") + "\n" + frame("2 CAPS") + "\n"; self.f.L.h_feed(raw.encode(), len(raw))
        out = "".join(self.pass_() for _ in range(3))
        self.assertIn("SESSION", out); self.assertIn("CAPS;p=1", out); self.assertNotIn("PING,", out)

    def test_bind_after_apply_radio_wins(self):
        h = self.validated(); self.c(f"APPLY {h}")
        self.f.set(bind=1); self.f.L.h_radio_restart()
        a = self.f.init()                                                     # the radio's bind restart
        self.assertEqual(a, 0); out = self.pass_()
        self.assertIn("REVOKED_BIND", out); self.assertFalse(self.f.st("armed")); self.assertFalse(self.f.L.h_flag())

    def test_receiver_change_lease_stop_reconnect(self):
        for case in ("rx", "lease", "stop", "usb"):
            with self.subTest(case):
                self.setUp(); h = self.validated(); self.c(f"APPLY {h}"); self.pass_(); self.assertEqual(self.f.st("active"), 4)
                if case == "rx": self.f.set(tx=7)
                if case == "stop": self.c("STOP")
                if case == "usb": self.f.set(host=0)
                t0 = self.f.t
                for k in range(80 if case == "lease" else 3): self.pass_(t0 + 1000 * (k + 1) if case == "lease" else t0 + 10 * (k + 1))
                if case == "usb": self.f.set(host=1); self.pass_()
                if case == "rx": self.f.L.h_radio_restart(); self.f.init(); self.pass_()
                self.assertFalse(self.f.st("armed")); self.assertNotEqual(self.f.st("active"), 4, case)


class Transport(Base):
    def test_retransmission_replays_without_reexecution(self):
        # Contract change c2 (IV-F003): the replay carries the original code plus ";rep=1" and CURRENT state fields.
        # The c1 assertion a == b (byte-identical replay) was the defect itself, so it is replaced.
        self.armed(); a = fields(self.f.cmd(f"{self.n + 1} SET preset RX04")); b = fields(self.f.cmd(f"{self.n + 1} SET preset RX04"))
        self.assertEqual(b["code"], a["code"] + ";rep=1"); self.assertEqual(b["ok"], a["ok"]); self.assertEqual(self.f.st("lines"), 4)
        self.assertEqual(self.f.st("requested"), 4)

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
        if C4:   # c4 §3.2.4: line 2 is read while reply 1 waits (queue room); both replies queued, in order
            self.assertEqual((self.f.L.h_pending_in(), self.f.st("formatted")), (0, 2))
        else:
            self.assertEqual(self.f.L.h_pending_in(), left); self.assertGreater(left, 0)
        out = "".join(self.f.service() for _ in range(3))
        self.assertEqual([fields(l)["seq"] for l in out.strip().split("\n")], [1, 2])

def write_vectors(path):
    f = FW(); out = []
    script = [(1000, "1 HELLO"), (1000, "2 CAPS"), (1000, f"3 ARM n1 60 {PRE}"), (1000, "4 SET preset RX04"), (1000, "4 SET preset RX04"), (1000, "5 VALIDATE"),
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
        import re
        def norm(s):    # c3x answers with its own identity; everything else in every reply must be identical
            return re.sub(r"fw=p51r2c3x(,[^*]*)\*[0-9A-F]{2}", r"fw=p51r2c2\1*XX", re.sub(r"fw=p51r2c2(,[^*]*)\*[0-9A-F]{2}", r"fw=p51r2c2\1*XX", s))
        got, want = p.read_text(), (Path(__file__).parent / "fw_vectors.json").read_text()
        if VARIANT == "c3x":
            got, want = norm(got), norm(want)
        if C4:   # c4 replies differ from the c2 fixture only by identity and the STATUS stage field (§3.2.2)
            got = norm(re.sub(r"fw=p51r2c4(r3)?", "fw=p51r2c2", re.sub(r";stg=RX(--|\d\d)", "", got))); want = norm(want)
        self.assertEqual(json.loads(got), json.loads(want))


if __name__ == "__main__":
    if "--write-vectors" in sys.argv:
        write_vectors(Path(__file__).parent / "fw_vectors.json"); sys.argv.remove("--write-vectors")
    unittest.main(verbosity=1)
