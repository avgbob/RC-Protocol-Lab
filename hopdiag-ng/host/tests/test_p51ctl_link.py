#!/usr/bin/env python3
"""Shared protocol-1 host layer (hopdiag-ng/host/p51ctl_link.py).

Independence: lifecycle tests run against TWO devices, so a shared misunderstanding with one implementation does not
pass unnoticed:
  * ModelTransport: the Python model (hopdiag-usb-audit/tools/p51ctl_model.py);
  * FirmwareTransport: the firmware's own control core (P51_usb_control.h) compiled for the PC via
    hopdiag-usb-audit/tests/fwctl.py (needs g++).
Framing and parsing are checked against hopdiag-usb-audit/tests/fw_vectors.json, generated from the firmware core.
Nothing here opens a serial port or transmits RF.     python3 hopdiag-ng/host/tests/test_p51ctl_link.py"""
import io
import json
import shutil
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(ROOT / "hopdiag-usb-audit" / "tests"))
import p51ctl_link as L  # noqa: E402

VECTORS = json.loads((ROOT / "hopdiag-usb-audit/tests/fw_vectors.json").read_text())
ALL = {"P": True, "M": True, "R": True, "F": True}


class FirmwareTransport:
    """The compiled firmware control core as a device. Protocol restarts are run when the core requests one."""

    def __init__(self, option=2, edgetx=0, chunk=None):
        import fwctl
        self.fw = fwctl.FW(); self.option, self.edgetx, self.binding, self.host = option, edgetx, 0, 1
        self._env(); self.fw.init()
        self.t = 0.0; self.pending = b""; self.chunk = chunk; self.closed = False

    def _env(self):
        self.fw.set(self.option, self.edgetx, self.binding, self.host, getattr(self, "in_scope", 1))

    def write(self, data):
        self.fw.L.h_feed(data, len(data))

    def read(self):
        self.t += 0.01; self.fw.at(1000 + int(self.t * 1000)); self._env()
        self.pending += (self.fw.service() + self.fw.service()).encode("latin-1")   # loop(): two calls per pass
        if self.fw.L.h_flag():                                   # Update_All consumes the glue's flag
            self.fw.init()
        if self.chunk:
            b, self.pending = self.pending[:self.chunk], self.pending[self.chunk:]
        else:
            b, self.pending = self.pending, b""
        return b

    def now(self): return self.t
    def idle(self): pass
    def close(self): self.closed = True


def devices():
    out = [("model", lambda **k: L.ModelTransport(**k))]
    if shutil.which("g++"):
        out.append(("firmware-core", lambda **k: FirmwareTransport(**k)))
    return out


def env(t, **kw):
    m = getattr(t, "module", None)
    for k, v in kw.items():
        if m is not None:
            setattr(m, k, v)
        else:
            setattr(t, k, int(v) if isinstance(v, bool) else v)


class Framing(unittest.TestCase):
    def test_host_frames_equal_firmware_vectors(self):
        for s in VECTORS["steps"]:
            if "in" in s and "*" in s["in"] and s["in"].rpartition("*")[2].isupper() is not False:
                body, _, ck = s["in"].rpartition("*")
                if L.checksum_ok(s["in"]):
                    self.assertEqual(L.frame(body).strip(), s["in"])

    def test_every_firmware_reply_parses(self):
        n = 0
        for s in VECTORS["steps"]:
            for line in s.get("out", []):
                if not line:
                    continue
                r = L.parse_reply(line)
                self.assertIsNotNone(r, line); n += 1
                self.assertEqual(r.fw, L.ACCEPTED_FW)
                if r.code.startswith("STATUS;"):
                    st = L.parse_status(r.code)
                    self.assertIn("eff", st); self.assertIn("act", st)
        self.assertGreater(n, 10)

    def test_corruption_rejected(self):
        line = "Z,1,OK,SESSION,fw=p51r2c1,exp=RX00,cfg=fb75353a,s=1,e=1*3A"
        self.assertIsNotNone(L.parse_reply(line))
        for i in range(len(line) - 3):
            c = line[i]
            bad = line[:i] + ("X" if c != "X" else "Y") + line[i + 1:]
            self.assertIsNone(L.parse_reply(bad), bad)
        self.assertIsNone(L.parse_reply(line.replace("*3A", "*3a")))     # lowercase checksum is a mismatch
        self.assertIsNone(L.parse_reply("Z,1,OK*00"))

    def test_reassembly_at_every_chunk_size(self):
        lines = [x for s in VECTORS["steps"] for x in s.get("out", []) if x]
        stream = "".join(x + ("\r\n" if i % 3 == 0 else "\n") for i, x in enumerate(lines)).encode()
        stream = b"P,1,2,LOG_TIMING,1,2,3,*" + bytes(f"{L.xor(b'P,1,2,LOG_TIMING,1,2,3,'):02X}", "ascii") + b"\n" + stream
        for size in range(1, 40):
            a = L.LineAssembler(); got = []
            for i in range(0, len(stream), size):
                got += a.feed(stream[i:i + size])
            self.assertEqual(got[1:], lines, size); self.assertEqual(a.tail, b"")

    def test_partial_and_overlong_lines(self):
        a = L.LineAssembler()
        self.assertEqual(a.feed(b"Z,1,OK"), []); self.assertEqual(a.tail, b"Z,1,OK")
        a.feed(b"A" * (L.LINE_LIMIT + 1)); self.assertEqual(a.overlong, 1); self.assertEqual(a.tail, b"")
        self.assertEqual(a.feed(b"ok\n"), ["ok"])


class Lifecycle(unittest.TestCase):
    def link(self, make, **kw):
        t = make(**kw)
        return L.Link(t, raw_sink=io.BytesIO(), journal=io.StringIO(), legacy_fw=L.ACCEPTED_FW, arm_without_nonce=True), t

    def test_open_identity_caps_verbs(self):
        for name, make in devices():
            with self.subTest(name):
                k, _ = self.link(make)
                info = k.open()
                self.assertEqual(info["fw"], L.ACCEPTED_FW); self.assertTrue(info["control_permitted"])
                self.assertIn("APPLY", info["verbs"]); self.assertNotIn("BIND", info["verbs"])
                self.assertEqual(info["caps"]["lm"], 120); self.assertEqual(info["caps"]["presets"], list(range(10)))

    def test_reserved_verbs_refused_locally(self):
        for name, make in devices():
            with self.subTest(name):
                k, t = self.link(make); k.open(); n = len(k.raw_sink.getvalue())
                for v in ("BIND", "PARAM", "EXP", "LOG"):
                    with self.assertRaises(L.Unsupported):
                        k.command(v, "1")
                self.assertNotIn("BIND", k.journal.getvalue())

    def test_arm_requires_all_four_confirmations(self):
        for name, make in devices():
            with self.subTest(name):
                k, _ = self.link(make); k.open()
                for drop in "PMRF":
                    c = dict(ALL); c[drop] = False
                    with self.assertRaises(L.NotConfirmed):
                        k.arm("n1", 30, c)
                self.assertFalse(k.status()["arm"])
                with self.assertRaises(ValueError):
                    k.arm("n1", 121, ALL)

    def test_apply_confirms_effective_from_status_and_stop_reverts(self):
        for name, make in devices():
            with self.subTest(name):
                k, t = self.link(make); k.open()
                self.assertTrue(k.arm("n1", 30, ALL).ok)
                rec = k.apply_preset(4)
                self.assertTrue(rec["effective_confirmed"], rec)
                self.assertEqual(rec["status"]["tx"], "RX00"); self.assertEqual(rec["status"]["eff"], "RX04")
                k.pump(0.2)
                self.assertTrue(k.hold(3.0))                 # keepalive outlasts the 2 s link watchdog
                self.assertEqual(k.revocations, [])
                self.assertEqual(k.stop().code, "STOPPED")
                k.pump(0.2)
                st = k.status()
                self.assertEqual((st["eff"], st["act"], st["arm"]), ("RX00", "RX00", False))

    def test_radio_veto_option_and_rx_change(self):
        for name, make in devices():
            for veto in ("option", "rx"):
                with self.subTest(name, veto=veto):
                    k, t = self.link(make); k.open(); k.arm("n1", 30, ALL); k.apply_preset(4)
                    env(t, **({"option": 1} if veto == "option" else {"edgetx": 7}))
                    k.hold(0.3)
                    self.assertFalse(k.armed)
                    self.assertTrue(k.revocations, "unsolicited REVOKED expected")
                    self.assertEqual(k.revocations[-1].code, "REVOKED_OPTION" if veto == "option" else "REVOKED_TX")
                    k.pump(0.2)
                    st = k.status(); self.assertNotEqual(st["eff"], "RX04")

    def test_link_watchdog_without_keepalive(self):
        for name, make in devices():
            with self.subTest(name):
                k, t = self.link(make); k.open(); k.arm("n1", 30, ALL); k.apply_preset(4)
                k.pump(2.6)                                  # silence: no PING
                self.assertEqual([r.code for r in k.revocations], ["REVOKED_LINK"])

    def test_lease_expiry(self):
        for name, make in devices():
            with self.subTest(name):
                k, t = self.link(make); k.open(); k.arm("n1", 2, ALL)
                k.hold(3.0)
                self.assertIn("REVOKED_LEASE", [r.code for r in k.revocations])

    def test_apply_never_retried_and_unknown_forces_stop_on_close(self):
        for name, make in devices():
            with self.subTest(name):
                k, t = self.link(make); k.open(); k.arm("n1", 30, ALL)
                k.command("SET", "preset", "RX04"); v = k.command("VALIDATE")
                env(t, host=False)                           # USB host gone: no reply to APPLY
                sent = k.journal.getvalue().count(" APPLY ")
                r = k.command("APPLY", v.code.rsplit("_", 1)[1], timeout=0.3)
                self.assertIsNone(r); self.assertTrue(k.uncertain)
                self.assertEqual(k.journal.getvalue().count(" APPLY ") - sent, 1)
                env(t, host=True)
                k.close()
                self.assertIn(" STOP*", k.journal.getvalue())

    def test_idempotent_retransmission_is_replayed_not_reexecuted(self):
        for name, make in devices():
            with self.subTest(name):
                k, t = self.link(make); k.open()
                s0 = k.status()
                r = k.command("STATUS")
                again = k.command("STATUS")
                self.assertEqual(L.parse_status(r.code)["eff"], s0["eff"]); self.assertNotEqual(r.seq, again.seq)

    def test_chunked_device_output(self):
        for name, make in devices():
            for chunk in (1, 7, 63):
                with self.subTest(name, chunk=chunk):
                    k, t = self.link(make, chunk=chunk)
                    k.timeout = k.settle_s = 3.0                 # 1-byte chunks per 10 ms tick: ~100 B/s link
                    k.open(); k.arm("n1", 30, ALL)
                    self.assertTrue(k.apply_preset(1)["effective_confirmed"])
                    k.stop(); self.assertEqual(k.bad_lines, 0)

    def test_raw_bytes_preserved_before_parsing(self):
        k, t = self.link(devices()[0][1]); k.open(); k.status(); k.pump(0.1)
        raw = k.raw_sink.getvalue()
        lines = [x for x in raw.decode("latin-1").split("\n") if x]
        self.assertEqual(sum(1 for x in lines if x.startswith("Z,")), len(k.replies))

    def test_firmware_identity_change_is_fatal(self):
        k, t = self.link(devices()[0][1]); k.open()
        orig = t.module.ack
        def other(seq, ok, code):
            orig(seq, ok, code); body = t.module.out.rpartition("*")[0].replace(f"fw={L.ACCEPTED_FW}", "fw=other")
            t.module.out = f"{body}*{L.xor(body.encode()):02X}\n"
        t.module.ack = other
        with self.assertRaises(L.FirmwareChanged):
            k.status()

    def _answering_as(self, fw, **kw):
        """The model, reporting another identity and echoing the nonce, as an image from c4 r3 on does."""
        t = L.ModelTransport(); orig = t.module.ack; nonce = {}
        w = t.write
        def write(d):
            if b" HELLO " in d: nonce["n"] = d.split(b" HELLO ")[1].split(b"*")[0].decode()
            w(d)
        t.write = write
        def ack(seq, ok, code):
            before = t.module.out
            orig(seq, ok, f"SESSION;hn={nonce['n']}" if code == "SESSION" and nonce else code)
            body = t.module.out[len(before):].rpartition("*")[0].replace(f"fw={L.ACCEPTED_FW}", f"fw={fw}")
            t.module.out = f"{before}{body}*{L.xor(body.encode()):02X}\n"
        t.module.ack = ack
        k = L.Link(t, raw_sink=io.BytesIO(), journal=io.StringIO(), **kw); k.timeout = 0.3; return k

    def test_unknown_identity_is_refused_whatever_is_expected(self):
        """CF-20: also with expect_fw=None ("any image") and when the caller names the unknown identity itself."""
        for fw in ("p51r2e4", "p51r2e", "p51r2e33", "p51r2c4r4", "other"):
            for kw in ({}, {"expect_fw": None}, {"expect_fw": fw}):
                with self.subTest(fw=fw, kw=kw), self.assertRaises(L.UnknownFirmware):
                    self._answering_as(fw, **kw).open()

    def test_rebuilt_image_is_told_from_the_first_one(self):
        self.assertEqual(self._answering_as("p51r2e2", expect_fw="p51r2e2").open()["fw"], "p51r2e2")
        self.assertTrue(self._answering_as("p51r2e2", expect_fw=None).open()["nonce_verified"])
        with self.assertRaises(L.FirmwareSuperseded): self._answering_as("p51r2e1", expect_fw=None).open()
        with self.assertRaises(L.FirmwareSuperseded): self._answering_as("p51r2e1", expect_fw="p51r2e2").open()
        with self.assertRaises(L.FirmwareChanged): self._answering_as("p51r2c4r3", expect_fw="p51r2e2").open()

    def test_final_image_is_told_from_both_development_images(self):
        o = self._answering_as("p51r2e3", expect_fw="p51r2e3").open(); self.assertEqual((o["fw"], o["nonce_verified"]), ("p51r2e3", True))
        self.assertNotIn("p51r2e3", L.NO_NONCE_FW)
        with self.assertRaises(L.FirmwareChanged): self._answering_as("p51r2e2", expect_fw="p51r2e3").open()
        with self.assertRaises(L.FirmwareChanged): self._answering_as("p51r2e3", expect_fw="p51r2e2").open()
        with self.assertRaises(L.FirmwareSuperseded): self._answering_as("p51r2e1", expect_fw="p51r2e3").open()

    def test_cfg_and_cv_parsing(self):
        c = L.parse_cfg("CFG;src=CU;ad=55090013F1;row=3;ord=0;hop=15342444;a1=28;fl=3;ov=00;bd=0;dg=1A2B3C4D")
        self.assertEqual((c["src"], c["address"], c["row"], c["order"], c["hops"], c["a1_count"], c["flags"], c["overrides"], c["bind_context"], c["digest"]),
                         ("CU", "55090013F1", 3, 0, [21, 52, 36, 68], 28, 3, 0, 0, "1A2B3C4D"))
        self.assertEqual(L.parse_cfg("CFG;src=--"), {"src": None})
        for bad in ("STATUS;src=CU", "CFG", "CFG;src=CU", "CFG;src=CU;ad=55;row=3;ord=0;hop=15342444;a1=28;fl=3;ov=00;bd=0;dg=1A2B3C4D",
                    "CFG;src=CU;ad=55090013F1;row=x;ord=0;hop=15342444;a1=28;fl=3;ov=00;bd=0;dg=1A2B3C4D"):
            self.assertIsNone(L.parse_cfg(bad), bad)
        c = L.parse_caps("CAPS;p=1;pr=0-9;lm=120;lk=2000;cv=1;bw=30"); self.assertEqual((c["cv"], c["bw"]), (1, 30))
        c = L.parse_caps("CAPS;p=1;pr=0-9;lm=120;lk=2000"); self.assertEqual((c["cv"], c["bw"]), (0, 0))

    def test_cfg_is_refused_locally_on_an_image_without_it(self):
        k, t = self.link(devices()[0][1]); k.open(); n = k.seq
        with self.assertRaises(L.Unsupported): k.cfg()
        self.assertEqual(k.seq, n, "a line was sent")

    def test_seq_wraps_within_1_65535(self):
        k, t = self.link(devices()[0][1]); k.open(); k.seq = 65534
        a = k.command("PING"); b = k.command("PING")
        self.assertEqual((a.seq, b.seq), (65535, 1))


class C2Host(unittest.TestCase):
    """Host behaviour for USBCTL2 (c2)."""

    def link(self, make=None, **kw):
        t = (make or L.ModelTransport)(**kw)
        return L.Link(t, raw_sink=io.BytesIO(), journal=io.StringIO(), legacy_fw=L.ACCEPTED_FW, arm_without_nonce=True), t

    def test_superseded_c1_refused_by_name(self):
        k, t = self.link()
        orig = t.module.ack
        def as_c1(seq, ok, code):
            orig(seq, ok, code); body = t.module.out.rpartition("*")[0].replace(f"fw={L.ACCEPTED_FW}", "fw=p51r2c1")
            t.module.out = f"{body}*{L.xor(body.encode()):02X}\n"
        t.module.ack = as_c1
        with self.assertRaisesRegex(L.FirmwareSuperseded, "SUPERSEDED FOR HARDWARE"):
            k.open()
        self.assertNotIn(" ARM ", k.journal.getvalue())

    def test_open_survives_a_lost_first_hello(self):
        k, t = self.link(); k.timeout = 0.3
        real = t.write; dropped = {"n": 0}
        def lossy(data):
            if b"HELLO" in data and not dropped["n"]:
                dropped["n"] = 1; return                         # the first HELLO never reaches the module
            real(data)
        t.write = lossy
        self.assertEqual(k.open()["fw"], L.ACCEPTED_FW)
        import re
        self.assertEqual(len(re.findall(r" HELLO [0-9a-f]{8}\*", k.journal.getvalue())), 2)   # c4 r3: HELLO carries a nonce

    def test_open_refuses_a_stale_session_reply(self):
        """RA-01 (c4 r3): a SESSION reply formatted for a dead connection arrives first, with the same seq. open()
        takes only the SESSION that echoes its own nonce, and then accepts no reply of another session."""
        k, t = self.link(); k.timeout = 0.5
        real = t.write
        def with_leftover(data):
            if b"HELLO" in data and not getattr(t, "_leftover", False):
                t._leftover = True
                stale = L.frame("Z,1,OK,SESSION,fw=p51r2c4r3,exp=RX00,cfg=fb75353a,s=7,e=1")
                t.pending += (stale + "\n").encode()               # already in flight before this host's reply
            real(data)
        t.write = with_leftover
        o = k.open()
        self.assertNotEqual(o["session"], 7)
        self.assertGreaterEqual(k.stale_replies, 1)

    def test_replay_is_marked_and_state_fields_current(self):
        for name, make in devices():
            with self.subTest(name):
                k, t = self.link(make); k.open(); k.arm("n1", 30, ALL)
                k.command("SET", "preset", "RX04"); v = k.command("VALIDATE"); s = k.next_seq()
                a = k.send_raw(L.frame(f"{s} APPLY {v.code.rsplit('_', 1)[1]}"), s); k.pump(0.3)
                b = k.send_raw(L.frame(f"{s} APPLY {v.code.rsplit('_', 1)[1]}"), s)
                self.assertFalse(a.replay); self.assertTrue(b.replay); self.assertEqual(b.code, a.code + ";rep=1")
                self.assertEqual((b.exp, b.cfg), ("RX04", k.status()["cfg"]))

    def test_out_of_scope_not_p51_and_revocation(self):
        k, t = self.link(); k.open()
        t.module.in_scope = False
        self.assertEqual(k.arm("n1", 30, ALL).code, "NOT_P51")
        t.module.in_scope = True; k.arm("n1", 30, ALL); k.apply_preset(4)
        t.module.in_scope = False; k.hold(0.3)
        self.assertIn("REVOKED_SCOPE", [r.code for r in k.revocations]); self.assertFalse(k.armed)

    def test_apply_and_stop_in_one_write_causes_no_restart(self):
        for name, make in devices():
            with self.subTest(name):
                k, t = self.link(make); k.open(); k.arm("n1", 30, ALL)
                k.command("SET", "preset", "RX04"); v = k.command("VALIDATE"); e0 = k.status()["epoch"]
                s = k.next_seq(); k.next_seq()
                k.send_raw(L.frame(f"{s} APPLY {v.code.rsplit('_', 1)[1]}") + "\r\n" + L.frame(f"{s + 1} STOP"), s + 1)
                k.pump(0.5); st = k.status()
                self.assertEqual((st["eff"], st["act"], st["epoch"]), ("RX00", "RX00", e0))


if __name__ == "__main__":
    unittest.main(verbosity=1)
