#!/usr/bin/env python3
"""Executable checks of the HOPDIAG 3.4.1 USB command layer.

Runs against the unmodified core `Multiprotocol/F35_hopdiag_core.h` at hd/f35-hopdiag341 (b051bf22), compiled for the
PC with the project's own simulator `tools/hopdiag_sim/sim.cpp`. The simulator's intake routine, sim_host_input, is
a copy of the firmware glue F35_hd_host_input; test_intake_copy_matches_firmware_glue checks that they match token
for token. This is offline evidence only: it says nothing about USB timing on hardware.

    python3 test_hopdiag_host_protocol.py --lib <libhdsim.so> --glue <SGF22_nrf24l01.ino at 341> --sim <sim.cpp>
"""
import argparse, ctypes, re, sys, unittest

A = None


def ck(body):
    x = 0
    for c in body.encode():
        x ^= c
    return f"{body}*{x:02X}"


class Sim:
    def __init__(self, path):
        L = ctypes.CDLL(path)
        L.sim_init.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double,
                               ctypes.c_int, ctypes.c_double, ctypes.c_double, ctypes.c_double]
        L.sim_step.argtypes = [ctypes.c_int, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint16, ctypes.POINTER(ctypes.c_uint32), ctypes.c_int]
        L.sim_host.argtypes = [ctypes.c_char_p, ctypes.c_int]
        L.sim_logread.argtypes = [ctypes.c_char_p, ctypes.c_int]
        self.L = L
        self.buf = (ctypes.c_uint32 * 4096)()
        L.sim_init(7, 4, 0.2, 0.9, 0.05, 0.3, 3, 0.0, 0.0, 0.0)
        L.sim_memlog(1)

    def send(self, raw):
        b = raw.encode("latin-1")
        self.L.sim_host(b, len(b))

    def step(self, ms=50, thr=204):
        self.L.sim_step(ms, 1024, 1024, 1024, thr, self.buf, 4096)

    def log(self):
        out = ctypes.create_string_buffer(1 << 22)
        n = self.L.sim_logread(out, 1 << 22)
        return out.raw[:n].decode("latin-1").splitlines()

    def acks(self):
        return [re.sub(r"\*[0-9A-F]{2}$", "", l) for l in self.log() if re.match(r"Z,", l)]


class HostProtocol(unittest.TestCase):
    def setUp(self):
        self.s = Sim(A.lib)
        self.s.step(200)
        self.s.log()

    def cmd(self, body, ms=50):
        self.s.send(ck(body) + "\n")
        self.s.step(ms)
        return self.s.acks()

    def test_ping_ack_carries_version(self):
        a = self.cmd("1 PING")
        self.assertTrue(any(",1,OK,hopdiag 3.4.1-usb" in l for l in a), a)

    def test_bad_and_missing_checksum_rejected_with_host_seq_zero(self):
        self.s.send("2 PING*00\n"); self.s.step(50)
        self.s.send("3 PING\n"); self.s.step(50)
        a = self.s.acks()
        self.assertTrue(any(l.endswith(",0,ERR,BAD_CHECKSUM") for l in a), a)
        self.assertTrue(any(l.endswith(",0,ERR,NO_CHECKSUM") for l in a), a)
        # finding T-2: the rejection carries host seq 0, so the host cannot tell which request was rejected

    def test_reused_seq_with_different_command_is_acked_but_not_executed(self):
        # finding T-1: duplicate detection compares only the sequence number, not the command text
        self.cmd("5 SET rounds 3")
        a = self.cmd("5 SET rounds 4")
        self.assertEqual(self.s.L.sim_cfg(4), 3)
        self.assertTrue(any(",5,OK,rounds=3" in l for l in a), a)

    def test_overlong_line_rejected(self):
        self.s.send("9 PING " + "X" * 70 + "*00\n"); self.s.step(50)
        self.assertTrue(any(l.endswith("0,ERR,LINE_TOO_LONG") for l in self.s.acks()))

    def test_one_line_per_service_call(self):
        self.s.send(ck("11 PING") + "\n" + ck("12 PING") + "\n")
        self.s.L.sim_step(1, 1024, 1024, 1024, 204, self.s.buf, 4096)
        first = self.s.acks()
        self.s.step(100)
        rest = self.s.acks()
        self.assertEqual(sum(",11,OK" in l for l in first + rest), 1)
        self.assertEqual(sum(",12,OK" in l for l in first + rest), 1)
        self.assertFalse(any(",12,OK" in l for l in first), first)

    def test_init_refused_without_motors_confirmation(self):
        a = self.cmd("20 INIT")
        self.assertTrue(any(",20,ERR,REFUSED INIT" in l for l in a), a)
        self.assertEqual(self.s.L.sim_init_open(), 0)

    def test_init_auto_makes_module_generate_throttle(self):
        # finding R-3: after MOTORS_DISCONNECTED CONFIRMED, INIT AUTO makes the module send a throttle byte the
        # transmitter did not command (radio throttle stays at minimum throughout this test)
        self.cmd("30 MOTORS_DISCONNECTED CONFIRMED")
        a = self.cmd("31 INIT AUTO", ms=200)
        self.assertTrue(any(",31,OK,INIT AUTO" in l for l in a), a)
        self.s.step(1000)
        self.assertGreater(self.s.L.sim_thr(2), 0)            # max throttle byte sent
        self.assertLessEqual(self.s.L.sim_thr(2), 51)         # never above INIT_CAP
        self.assertEqual(self.s.L.sim_thr(0), 0)              # never outside the INIT window

    def test_throttle_zero_without_init(self):
        self.s.step(2000, thr=1800)                           # radio throttle high
        self.assertEqual(self.s.L.sim_thr(2), 0)

    def test_bind_from_usb_starts_reacquisition(self):
        # finding R-1: a USB command alone changes identity and restarts acquisition (A0 bind packets) while idle
        a = self.cmd("40 BIND 1", ms=100)
        self.assertTrue(any(",40,OK,BIND 1" in l for l in a), a)
        self.s.L.sim_step(1, 1024, 1024, 1024, 204, self.s.buf, 4096)
        self.assertIn(self.s.L.sim_state(), (1, 2))          # S_BIND or S_ACQ: no transmitter action involved

    def test_lowercase_hex_and_signed_checksum_accepted(self):
        body = "50 PING"; x = 0
        for c in body.encode(): x ^= c
        self.s.send(f"{body}*{x:02x}\n"); self.s.step(50)
        self.assertTrue(any(",50,OK" in l for l in self.s.acks()))

    def test_intake_copy_matches_firmware_glue(self):
        g = open(A.glue, encoding="latin-1").read()
        s = open(A.sim, encoding="latin-1").read()
        g = g[g.index("static void F35_hd_host_input(bool throttle_low)"):g.index("static char F35_hd_out[")]
        s = s[s.index("static void sim_host_input(bool thr_low)"):s.index("static uint32_t sim_drops()")]
        s = re.sub(r"//[^\n]*", "", s); g = re.sub(r"//[^\n]*", "", g)
        for a, b in (("F35_hd_host_input", "INTAKE"), ("sim_host_input", "INTAKE"), ("throttle_low", "thr_low"),
                     ("F35_hd_inover", "hinover"), ("F35_hd_inlen", "hinlen"), ("F35_hd_in", "hin"), ("Serial && ", ""),
                     ("usb_cdcacm_data_available()", "!hostin.empty()"),
                     ("uint8_t ch; usb_cdcacm_rx(&ch, 1);", "char ch = hostin[0]; hostin.erase(0, 1);"), ("(char)ch", "ch")):
            g = g.replace(a, b); s = s.replace(a, b)
        norm = lambda t: re.sub(r"\s+", "", t)
        # the only intended difference: the firmware also stops when no USB host is attached (Serial false)
        self.assertEqual(norm(g), norm(s))

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--lib", required=True); ap.add_argument("--glue", required=True); ap.add_argument("--sim", required=True)
    A, rest = ap.parse_known_args()
    unittest.main(argv=[sys.argv[0]] + rest, verbosity=2)
