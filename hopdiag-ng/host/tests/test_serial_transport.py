#!/usr/bin/env python3
"""The one real USB transport, p51ctl_link.SerialTransport, and Link on top of it (P-14 part A). Offline: a scripted
stand-in for serial.Serial for every failure, pseudo-terminals for exclusive use. No module, no RF; no hardware port is
opened or searched for.      python3 test_serial_transport.py -v"""
import errno, io, os, signal, subprocess, sys, tempfile, time, unittest
from pathlib import Path
HOST = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HOST))
import p51ctl_link as L     # noqa: E402
serial = L._serial_module()
FW = "p51r2e3"
YES = {c: True for c in "PMRF"}


class Module:
    """The answering side of protocol 1, no more than these tests need. Not a model of the firmware."""
    def __init__(self, fw=FW, nonce=True):
        self.fw, self.nonce, self.s, self.armed, self.got, self.buf = fw, nonce, 0, 0, [], b""

    def reply(self, seq, ok, code, s=None):
        b = f"Z,{seq},{'OK' if ok else 'ERR'},{code},fw={self.fw},exp=-,cfg=0,s={self.s if s is None else s},e=1"
        return f"{b}*{L.xor(b.encode()):02X}\n".encode()

    def feed(self, data):
        self.buf += data; out = b""
        while b"\n" in self.buf:
            raw, _, self.buf = self.buf.partition(b"\n"); line = raw.strip().decode()
            if not line: continue
            if not L.checksum_ok(line): out += self.reply(0, False, "BAD_CHECKSUM"); continue
            seq, verb, *a = line.rpartition("*")[0].split(); self.got.append(verb); ok = True
            if verb == "HELLO": self.s += 1; self.armed = 0; code = "SESSION" + (f";hn={a[0]}" if a and self.nonce else "")
            elif verb == "CAPS": code = "CAPS;p=1;pr=0-9;lm=120;lk=2000;cv=1;bw=30"
            elif verb == "VERBS": code = "VERBS;HELLO.PING.STATUS.CAPS.VERBS.ARM.RENEW.DISARM.STOP.SET.VALIDATE.APPLY.CFG"
            elif verb == "ARM": self.armed = 1; code = f"ARMED_{a[1]}"
            elif verb == "STOP": self.armed = 0; code = "STOPPED"
            elif verb == "STATUS": code = f"STATUS;act=RX00;eff=RX00;arm={self.armed};lease=0;opt=2;rst=0"
            else: code = "PONG" if verb == "PING" else verb
            out += self.reply(seq, ok, code)
        return out


class Port:
    """Stand-in for serial.Serial. `fail` maps an operation to an exception, raised from its n-th call on (n, exc)."""
    made = []

    def __init__(self, module, **fail):
        self.m, self.fail, self.out, self.count, self.written, self.closed, self.closes, self.dtr, self.max_read = module, fail, b"", {}, b"", False, 0, None, None

    def factory(self, *a, **k): self.args = (a, k); Port.made.append(self); return self

    def _op(self, op):
        n = self.count[op] = self.count.get(op, 0) + 1
        if op in self.fail and n >= self.fail[op][0]: raise self.fail[op][1]

    @property
    def in_waiting(self): self._op("in_waiting"); return len(self.out)

    def write(self, data): self._op("write"); self.written += data; self.out += self.m.feed(data); return len(data)

    def read(self, n=1):
        self._op("read"); n = min(n, self.max_read or n); r, self.out = self.out[:n], self.out[n:]
        if not r: time.sleep(0.001)
        return r

    def close(self):
        self.closes += 1; self.closed = True
        self._op("close")


def port_error(test, code, f, *a, **k):
    with test.assertRaises(L.PortError) as c: f(*a, **k)
    test.assertEqual(c.exception.code, code, c.exception); test.assertIsInstance(c.exception, OSError); return c.exception


def boom(e):
    def f(*a, **k): raise e
    return f


def session(module=None, expect=FW, timeout=0.15, **fail):
    p = Port(module or Module(), **fail); t = L.SerialTransport("COM7", serial_factory=p.factory)
    return p, t, L.Link(t, raw_sink=io.BytesIO(), journal=io.StringIO(), expect_fw=expect, timeout=timeout)


class Opening(unittest.TestCase):
    def test_exactly_the_named_port_exclusive_and_silent(self):
        p = Port(Module()); t = L.SerialTransport("COM7", serial_factory=p.factory)
        a, k = p.args; self.assertEqual(a, ("COM7", 115200)); self.assertEqual(k, {"timeout": 0.02, "write_timeout": 1.0, "exclusive": True})
        self.assertEqual((t.name, p.written, p.dtr), ("COM7", b"", True)); t.close()

    def test_no_name_never_searches(self):
        for name in (None, "", "  "):
            n = len(Port.made); port_error(self, "PORT_NOT_FOUND", L.SerialTransport, name, serial_factory=Port(Module()).factory)
            self.assertEqual(len(Port.made), n, "a port was opened")

    def test_open_failures(self):
        S = serial.SerialException
        win = "could not open port 'COM7': {}"
        for code, e in (("PORT_NOT_FOUND", S(errno.ENOENT, "could not open port")), ("PORT_BUSY", S(errno.EBUSY, "could not open port")),
                        ("PORT_BUSY", S(errno.EAGAIN, "Could not exclusively lock port")), ("PORT_BUSY", S(errno.EACCES, "could not open port")),
                        ("PORT_NOT_FOUND", S(errno.ENXIO, "x")), ("PORT_NOT_FOUND", S(errno.ENODEV, "x")),
                        # Windows: pyserial gives the text of the Windows error only; the message itself is translated
                        ("PORT_NOT_FOUND", S(win.format("FileNotFoundError(2, 'Das System kann die angegebene Datei nicht finden.', None, 2)"))),
                        ("PORT_BUSY", S(win.format("PermissionError(13, 'Zugriff verweigert', None, 5)"))),
                        ("PORT_LOST", S(win.format("OSError(22, 'A device attached to the system is not functioning.', None, 31)"))),
                        ("PORT_NOT_FOUND", FileNotFoundError(errno.ENOENT, "x")), ("PORT_LOST", OSError(errno.EIO, "x"))):
            with self.subTest(e=str(e)): port_error(self, code, L.SerialTransport, "COM7", serial_factory=boom(e))

    def test_missing_real_port(self): port_error(self, "PORT_NOT_FOUND", L.SerialTransport, "/dev/does-not-exist-p51" if os.name == "posix" else "COM250")

    def test_module_bootloader_is_refused_before_opening(self):
        old = L.list_ports; n = len(Port.made)
        L.list_ports = lambda: [{"port": "COM7", "vid_pid": "1EAF:0003"}, {"port": "COM8", "vid_pid": "1EAF:0004"}]
        try:
            for name in ("COM7", "com7") if os.name == "nt" else ("COM7",):
                e = port_error(self, "PORT_NOT_FOUND", L.SerialTransport, name, serial_factory=Port(Module()).factory); self.assertIn("bootloader", str(e))
            self.assertEqual(len(Port.made), n, "the bootloader port was opened")
            L.SerialTransport("COM8", serial_factory=Port(Module()).factory).close()
        finally: L.list_ports = old

    def test_setup_failure_frees_the_port(self):
        class P(Port):
            def __setattr__(self, k, v):
                if k == "dtr" and v: raise OSError(errno.EIO, "gone")
                super().__setattr__(k, v)
        p = P(Module()); port_error(self, "PORT_LOST", L.SerialTransport, "COM7", serial_factory=p.factory); self.assertTrue(p.closed)

    def test_inventory_opens_nothing(self):
        n = len(Port.made); self.assertTrue(all(e["opened"] is False for e in L.list_ports())); self.assertEqual(len(Port.made), n)

    def test_bundled_pyserial(self):
        """Without an installed pyserial the copy in third_party is used."""
        code = ("import sys\nclass B:\n def find_spec(s, n, p=None, t=None):\n"
                "  if n == 'serial' and not any('third_party' in x for x in sys.path): raise ImportError(n)\n"
                "sys.meta_path.insert(0, B()); sys.path = [x for x in sys.path if 'site-packages' not in x and 'dist-packages' not in x]\n"
                f"sys.path.insert(0, {str(HOST)!r}); import p51ctl_link as L; print(L._serial_module().__file__); print(len(L.list_ports()) >= 0)")
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True); self.assertIn("third_party", r.stdout, r.stderr); self.assertIn("True", r.stdout)


class Failing(unittest.TestCase):
    def test_read_error_kills_the_object(self):
        for e in (serial.SerialException("ClearCommError failed"), OSError(errno.EIO, "x"), TypeError("fd is None")):
            with self.subTest(e=repr(e)):
                p = Port(Module(), read=(2, e)); t = L.SerialTransport("COM7", serial_factory=p.factory); t.read()
                port_error(self, "PORT_LOST", t.read); p.fail.clear(); n = len(Port.made)
                port_error(self, "PORT_LOST", t.read); port_error(self, "PORT_LOST", t.write, b"x")
                self.assertEqual((len(Port.made), p.written), (n, b""), "it reopened or wrote"); t.now(); t.idle(); t.close(); self.assertTrue(p.closed)

    def test_in_waiting_error(self):
        t = L.SerialTransport("COM7", serial_factory=Port(Module(), in_waiting=(1, OSError(errno.EIO, "x"))).factory); port_error(self, "PORT_LOST", t.read)

    def test_write_error(self):
        t = L.SerialTransport("COM7", serial_factory=Port(Module(), write=(1, serial.SerialException("WriteFile failed"))).factory)
        port_error(self, "PORT_LOST", t.write, b"x"); port_error(self, "PORT_LOST", t.read)

    def test_write_timeout_is_not_a_loss(self):
        p = Port(Module(), write=(1, serial.SerialTimeoutException("Write timeout"))); t = L.SerialTransport("COM7", serial_factory=p.factory)
        port_error(self, "PORT_TIMEOUT", t.write, b"x"); p.fail.clear(); t.write(b"\r\n"); t.read()

    def test_short_write(self):
        p = Port(Module()); p.write = lambda d: len(d) - 1; t = L.SerialTransport("COM7", serial_factory=p.factory); port_error(self, "PORT_TIMEOUT", t.write, b"xyz")

    def test_close_twice_and_never_raises(self):
        p = Port(Module(), close=(1, OSError("x"))); t = L.SerialTransport("COM7", serial_factory=p.factory); t.close(); t.close()
        self.assertEqual(p.closes, 1); port_error(self, "PORT_LOST", t.write, b"x"); port_error(self, "PORT_LOST", t.read)

    def test_bytes_before_the_loss_are_kept(self):
        """The port goes away in the middle of a reply: what had arrived is delivered and in the raw log; no reply is made up."""
        p, t, k = session(); k.open(); p.out = p.m.reply(99, True, "PONG")[:20]; p.fail["in_waiting"] = (p.count["in_waiting"] + 2, OSError(errno.EIO, "x"))
        n = len(k.replies); before = len(k.raw_sink.getvalue())
        port_error(self, "PORT_LOST", k.pump, 0.5)
        self.assertEqual(k.raw_sink.getvalue()[before:], p.m.reply(99, True, "PONG")[:20]); self.assertEqual(len(k.replies), n)


    def test_loss_inside_one_read_keeps_its_first_byte(self):
        p = Port(Module()); t = L.SerialTransport("COM7", serial_factory=p.factory)
        p.read = lambda n=1: b"Z"; p.fail["in_waiting"] = (2, OSError(errno.EIO, "x"))      # waiting: 0; one byte; then gone
        self.assertEqual(t.read(), b"Z"); port_error(self, "PORT_LOST", t.read)


class Sessions(unittest.TestCase):
    def test_open_arm_stop_close(self):
        p, t, k = session(); self.assertEqual((k.open()["fw"], k.nonce_verified), (FW, True)); self.assertTrue(k.arm("n1", 60, YES).ok)
        self.assertTrue(k.close()); self.assertEqual((p.m.got[-1], p.m.armed, p.closed, k.stop_confirmed), ("STOP", 0, True, True))

    def test_close_unarmed_sends_nothing(self):
        p, t, k = session(); k.open(); w = p.written; self.assertIsNone(k.close()); self.assertEqual((p.written, k.stop_confirmed), (w, None))

    def test_byte_by_byte(self):
        p, t, k = session(timeout=3); p.max_read = 1; self.assertEqual(k.open()["fw"], FW)

    def test_new_session_after_a_loss_with_old_replies_arriving(self):
        p, t, k = session(); k.open(); k.arm("n1", 60, YES); p.fail["read"] = (1, OSError(errno.EIO, "x")); p.fail["in_waiting"] = (1, OSError(errno.EIO, "x"))
        port_error(self, "PORT_LOST", k.command, "STATUS"); self.assertFalse(k.close()); self.assertTrue(p.closed)
        m = p.m; old = m.s; q = Port(m); late = m.reply(3, True, "STATUS;act=RX09;eff=RX09;arm=1;lease=9;opt=2;rst=0") + m.reply(1, True, "SESSION;hn=deadbeef") + m.reply(0, True, "REVOKED_USB")
        q.out = late[7:]                                # the first old reply is cut, as after a real loss
        k2 = L.Link(L.SerialTransport("COM7", serial_factory=q.factory), expect_fw=FW, timeout=0.3); o = k2.open()
        self.assertEqual((o["session"], k2.nonce_verified, k2.armed), (old + 1, True, False)); self.assertEqual(k2.revocations, [])
        q.out += m.reply(k2.seq + 1, True, "STATUS;act=RX09;eff=RX09;arm=1;lease=9;opt=2;rst=0", s=old)
        st = k2.status(); self.assertEqual((st["act"], st["arm"]), ("RX00", False)); self.assertGreater(k2.stale_replies, 0)

    def test_identity(self):
        for fw, e in (("p51r2c4r3", L.FirmwareChanged), ("p51r2e2", L.FirmwareChanged), ("p51r2e1", L.FirmwareSuperseded), ("p51r2x9", L.UnknownFirmware)):
            with self.subTest(fw=fw):
                p, t, k = session(Module(fw)); self.assertRaises(e, k.open); self.assertNotIn("ARM", p.m.got); k.close(); self.assertTrue(p.closed)

    def test_no_nonce(self):
        p, t, k = session(Module(nonce=False)); self.assertRaises(L.ProtocolError, k.open); self.assertEqual(set(p.m.got), {"HELLO"}); k.close(); self.assertTrue(p.closed)


class StopWhileThePortFails(unittest.TestCase):
    def armed(self, **fail):
        p, t, k = session(); k.open(); k.arm("n1", 60, YES)
        for op, e in fail.items(): p.fail[op] = (p.count.get(op, 0) + 1, e)
        return p, t, k

    def test_not_confirmed_but_freed(self):
        for name, fail in (("write lost", {"write": serial.SerialException("x")}), ("write timeout", {"write": serial.SerialTimeoutException("x")}),
                           ("read lost", {"in_waiting": OSError(errno.EIO, "x")})):
            with self.subTest(name=name):
                p, t, k = self.armed(**fail); self.assertIs(k.close(), False); self.assertEqual((k.stop_confirmed, p.closed), (False, True)); self.assertTrue(k.uncertain)
                self.assertIn("NOT_CONFIRMED", k.journal.getvalue())

    def test_no_reply_to_stop(self):
        p, t, k = self.armed(); p.m.feed = lambda d: b""; self.assertIs(k.close(), False); self.assertTrue(p.closed)

    def test_one_timeout_then_stop_goes_out(self):
        p, t, k = self.armed(); n = p.count["write"]; real = p.write
        def once(d):
            if p.count["write"] == n: p.count["write"] += 1; p.m.buf += d[:4]; raise serial.SerialTimeoutException("x")
            return real(d)
        p.write = once; self.assertIs(k.close(), True); self.assertEqual(p.m.armed, 0)

    def test_failed_arm_still_stops_at_close(self):
        """ARM whose write timed out may have reached the module: close() must send STOP although no reply said ARMED."""
        p, t, k = session(); k.open(); p.fail["write"] = (p.count["write"] + 1, serial.SerialTimeoutException("x"))
        port_error(self, "PORT_TIMEOUT", k.arm, "n1", 60, YES); self.assertTrue(k.uncertain); p.fail.clear()
        self.assertIs(k.close(), True); self.assertEqual(p.m.got[-1], "STOP")

    def test_close_twice(self):
        p, t, k = self.armed(); self.assertIs(k.close(), True); self.assertIs(k.close(), True); self.assertEqual(p.m.got.count("STOP"), 1)


HOLD = """import sys, time; sys.path.insert(0, {host!r}); import p51ctl_link as L
t = L.SerialTransport({port!r}); print("open", flush=True); sys.stdin.readline(); {end}"""


@unittest.skipUnless(os.name == "posix", "pseudo-terminals")
class PseudoTerminal(unittest.TestCase):
    def setUp(self):
        import pty, tty
        self.master, slave = pty.openpty(); tty.setraw(slave); self.port = os.ttyname(slave); self.slave = slave
    def tearDown(self):
        for f in (self.master, self.slave):
            try: os.close(f)
            except OSError: pass

    def hold(self, end="t.close()"):
        h = subprocess.Popen([sys.executable, "-c", HOLD.format(host=str(HOST), port=self.port, end=end)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.addCleanup(lambda: (h.poll() is None and h.kill(), h.wait(), h.stdin.close(), h.stdout.close())); self.assertEqual(h.stdout.readline(), "open\n"); return h

    def test_two_programs(self):
        for how in ("close", "end without close", "exception", "kill"):
            with self.subTest(first_program_ends_by=how):
                h = self.hold({"end without close": "pass", "exception": "raise SystemExit(3)"}.get(how, "t.close()"))
                port_error(self, "PORT_BUSY", L.SerialTransport, self.port)
                if how == "kill": h.send_signal(signal.SIGKILL)
                else: h.stdin.write("\n"); h.stdin.flush()
                h.wait(10); L.SerialTransport(self.port).close()

    def test_same_program_twice(self):
        t = L.SerialTransport(self.port); port_error(self, "PORT_BUSY", L.SerialTransport, self.port); t.close(); L.SerialTransport(self.port).close()

    def test_opening_sends_nothing(self):
        t = L.SerialTransport(self.port); time.sleep(0.05); os.set_blocking(self.master, False)
        self.assertRaises(BlockingIOError, os.read, self.master, 10); t.close()

    def test_a_session_and_then_the_other_end_goes_away(self):
        import threading
        m = Module(); stop = threading.Event(); os.set_blocking(self.master, False)
        def serve():
            while not stop.is_set():
                try: d = os.read(self.master, 4096)
                except BlockingIOError: time.sleep(0.001); continue
                except OSError: return
                os.write(self.master, m.feed(d))
        th = threading.Thread(target=serve); th.start()
        try:
            k = L.Link(L.SerialTransport(self.port), expect_fw=FW, timeout=1.0); self.assertEqual(k.open()["fw"], FW); self.assertTrue(k.arm("n1", 60, YES).ok)
        finally: stop.set(); th.join()
        os.close(self.slave); os.close(self.master); port_error(self, "PORT_LOST", k.pump, 1.0); self.assertIs(k.close(), False)

    def test_write_timeout_on_a_full_port(self):
        t = L.SerialTransport(self.port, write_timeout=0.1); t0 = time.monotonic()
        port_error(self, "PORT_TIMEOUT", t.write, b"x" * 1_000_000); self.assertLess(time.monotonic() - t0, 3); t.close()


if __name__ == "__main__":
    unittest.main(verbosity=1)
