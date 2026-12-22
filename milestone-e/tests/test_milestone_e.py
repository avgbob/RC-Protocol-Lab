#!/usr/bin/env python3
"""Milestone E tests on the COMPILED e1 image (and c4 r2 as the reference implementation of the presets).

Expected values come from the independent reference (milestone-e/reference) through the host candidate module, never
from the firmware. RF content is compared as the encoded frames the firmware hands to the radio (rf_trace_emu.py).
    E1_ELF=<e1 firmware.elf> C4_ELF=<c4 r2 firmware.elf> NM=<arm-none-eabi-nm> python3 test_milestone_e.py"""
import os, random, sys, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent / "backend")); sys.path.insert(0, str(ROOT / "takeover/verification"))
import candidates as C                     # noqa: E402
from rf_trace_emu import TraceBoard         # noqa: E402
from usbctl3_emu import Radio, frame       # noqa: E402

NM = os.environ.get("NM", "/home/claude/tc/xpack-arm-none-eabi-gcc-8.3.1-1.4/bin/arm-none-eabi-nm")
IMG = ROOT / "hopdiag-usb-audit/fw/images"


def _elf(env, rel):
    """An explicit ELF, or the stored image's ELF (xz) unpacked once into a cache directory."""
    if os.environ.get(env): return os.environ[env]
    import lzma, tempfile
    out = Path(tempfile.gettempdir()) / "milestone-e-elf" / (rel.replace("/", "_") + ".elf")
    if not out.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(lzma.decompress((IMG / rel / "firmware.elf.xz").read_bytes()))
    return str(out)


E1 = _elf("E1_ELF", "development/e1")
C4 = _elf("C4_ELF", "ctl-on-c4")


def mk(elf, rx=0, ack_after=3, autobind=False):
    b = TraceBoard(elf, NM, ack_after=ack_after); r = Radio(b, rx=rx, autobind=autobind)
    return r, b


class Ctl:
    def __init__(self, r): self.r = r; self.seq = 0
    def __call__(self, body, passes=3):
        self.seq += 1
        return [Radio.code(l) for l in self.r.send(f"{self.seq} {body}", passes=passes)]
    def arm(self, lease=60): self("HELLO"); return self(f"ARM n1 {lease} PMRF")[-1]
    def candidate(self, cand, bind_s=None, passes=4):
        for l in C.wire(cand): assert self(l)[-1] == "REQUESTED_CU", l
        v = self("VALIDATE")[-1]
        if not v.startswith("PENDING_CU_"): return v
        h = v.rsplit("_", 1)[1]
        return self(f"APPLY {h}" + (f" BIND {bind_s}" if bind_s else ""), passes=passes)[-1]
    def preset(self, n, passes=4):
        self(f"SET preset RX{n:02d}"); h = self("VALIDATE")[-1].rsplit("_", 1)[1]
        return self(f"APPLY {h}", passes=passes)[-1]
    def cfg(self): return C.parse_cfg(self("CFG")[-1])


def rf(b, n=140):
    b.trace.clear(); b.a0_seen = 0
    periods = b.run_callbacks(n)
    return [(t["kind"], t["ch"], t["raw"]) for t in b.trace], periods


def cand(id_, a1=14, **kw):
    c = {"format": C.FORMAT, "identity": {"id": id_, "a0": kw.pop("a0", "55")},
         "overrides": {"crc": kw.pop("crc", None), "row": kw.pop("row", None), "order": kw.pop("order", None), "hops": kw.pop("hops", None)},
         "bind": {"a1_count": a1, "grid": kw.pop("grid", False), "listen": kw.pop("listen", False),
                  "cold_a1": kw.pop("cold_a1", False), "reconnect": kw.pop("reconnect", False)}}
    assert not kw, kw
    return c


def assert_cfg(t, got, exp, src):
    t.assertIsNotNone(got)
    t.assertEqual((got["src"], got["address"], got["row"], got["order"], got["hops"], got["a1_count"], got["flags"], got["overrides"]),
                  (src, exp["address"], exp["row"], exp["order"], exp["hops"], exp["a1_count"], exp["flags"], exp["overrides"]))
    t.assertEqual(got["digest"], exp["expected_digest"], "readback digest differs from the independent derivation")


# ======================================================================================================================
class Capabilities(unittest.TestCase):
    def test_e1_advertises_candidates(self):
        r, _ = mk(E1); c = Ctl(r); c("HELLO")
        self.assertIn(";cv=1", c("CAPS")[-1]); self.assertIn(".CFG.", c("VERBS")[-1])

    def test_c4_does_not(self):
        r, _ = mk(C4); c = Ctl(r); c("HELLO"); c.arm()
        self.assertNotIn("cv=", c("CAPS")[-1])
        self.assertEqual(c("CFG")[-1], "UNKNOWN_VERB")
        self.assertEqual(c("SET id 080014")[-1], "SYNTAX")

    def test_unknown_param_and_verb(self):
        r, _ = mk(E1); c = Ctl(r); c.arm()
        self.assertEqual(c("SET slot 3970")[-1], "UNKNOWN_PARAM")
        self.assertEqual(c("FROB")[-1], "UNKNOWN_VERB")

    def test_readback_at_power_up_is_the_edgetx_preset(self):
        for rx in (0, 4):
            r, _ = mk(E1, rx=rx); c = Ctl(r); c("HELLO")
            assert_cfg(self, c.cfg(), C.preset_expected(rx), f"RX{rx:02d}")


# ======================================================================================================================
class ReferenceEquivalence(unittest.TestCase):
    """Every compiled preset, as an immutable reference candidate through the runtime path, reproduces the reference
    implementation (c4 r2) byte for byte in what it hands to the radio, and in timing."""

    def test_flight_start_paths(self):
        for n in range(10):
            with self.subTest(preset=n):
                r4, b4 = mk(C4); c4 = Ctl(r4); c4.arm(); self.assertEqual(c4.preset(n), f"APPLIED_RX{n:02d}")
                tr4 = rf(b4, 60)
                re, be = mk(E1); ce = Ctl(re); ce.arm(); self.assertEqual(ce.candidate(C.reference_candidate(n)), "APPLIED_CU")
                tre = rf(be, 60)
                self.assertTrue(tr4[0], "no RF frames from the reference")
                self.assertEqual(tre, tr4)
                assert_cfg(self, ce.cfg(), C.derived(C.reference_candidate(n)), "CU")

    def test_bind_paths(self):
        """Reference: the radio binds preset n through EdgeTX (receiver number n). Candidate: computer-initiated bind of
        the reference candidate. The bind sequences (A0, A1 count and grid, listen, cold, reconnect) and the flight that
        follows must be identical."""
        for n in range(10):
            with self.subTest(preset=n):
                r4, b4 = mk(C4, rx=n); r4.radio("model", bind=True); r4.pass_()
                tr4 = rf(b4)
                re, be = mk(E1); ce = Ctl(re); ce.arm()
                self.assertEqual(ce.candidate(C.reference_candidate(n), bind_s=20, passes=1), "APPLIED_CU;bind=20")
                re.pass_()                                  # the restart raised by control
                tre = rf(be)
                self.assertTrue(tr4[0])
                self.assertEqual(tre, tr4)

    def test_preset_path_unchanged_in_e1(self):
        for n in range(10):
            with self.subTest(preset=n):
                r4, b4 = mk(C4, rx=n); r4.radio("model", bind=True); r4.pass_(); tr4 = rf(b4)
                re, be = mk(E1, rx=n); re.radio("model", bind=True); re.pass_(); tre = rf(be)
                self.assertEqual(tre, tr4)
                ce = Ctl(re); ce("HELLO"); got = ce.cfg()
                assert_cfg(self, {**got, "digest": got["digest"]}, {**C.preset_expected(n)}, f"RX{n:02d}") if got["bind_context"] == 2 else None
                self.assertEqual(got["bind_context"], 2)      # a radio bind, reported as such


# ======================================================================================================================
class ArbitraryIdentities(unittest.TestCase):
    def ids(self):
        rnd = random.Random(20261221)
        fixed = ["000000", "FFFFFF", "FF0001", "800080", "010203", "0000FF", "FE0002"]
        fixed += [f"{s:02X}0000" for s in range(5)] + [f"{s:02X}0000" for s in (8, 9, 10, 11)]   # every row, every order
        return fixed + [f"{rnd.randrange(1 << 24):06X}" for _ in range(24)]

    def test_readback_matches_reference(self):
        r, _ = mk(E1); c = Ctl(r); c.arm(lease=120)
        for i, id_ in enumerate(self.ids()):
            with self.subTest(id=id_):
                x = cand(id_, a1=1 + i % 40, grid=bool(i & 1), listen=bool(i & 2) and not (i & 4), cold_a1=bool(i & 4) and not (i & 2))
                self.assertEqual(c.candidate(x), "APPLIED_CU")
                assert_cfg(self, c.cfg(), C.derived(x), "CU")

    def test_flight_frames_follow_the_derived_hops(self):
        for id_ in ("3A7C91", "FF0001", "000000"):
            with self.subTest(id=id_):
                r, b = mk(E1); c = Ctl(r); c.arm(); x = cand(id_)
                c.candidate(x); tr, _ = rf(b, 40)
                chans = [ch for k, ch, _ in tr if k == "FL"]
                hops = C.derived(x)["hops"]
                self.assertEqual(chans[:8], [hops[0], hops[0], hops[1], hops[1], hops[2], hops[2], hops[3], hops[3]])

    def test_bind_frames_carry_the_candidate_identity(self):
        r, b = mk(E1); c = Ctl(r); c.arm(); x = cand("C0FFEE", a1=3)
        c.candidate(x, bind_s=10, passes=1); r.pass_()
        b.trace.clear(); b.run_callbacks(40)
        a0 = [t for t in b.trace if t["kind"] == "A0"]; a1 = [t for t in b.trace if t["kind"] == "A1"]
        self.assertTrue(a0 and all(t["plain"] == "a0090b8100c0ffee" and t["ch"] == 28 for t in a0))
        self.assertEqual(len(a1), 3)
        self.assertEqual(c.cfg()["bind_context"], 1)


# ======================================================================================================================
class Overrides(unittest.TestCase):
    def test_each_override(self):
        r, b = mk(E1); c = Ctl(r); c.arm(lease=120)
        cases = [cand("090013", crc="00"), cand("090013", row=4), cand("090013", order=2), cand("090013", row=0, order=3),
                 cand("090013", hops=[10, 20, 30, 40]), cand("090013", a0="AA"), cand("090013", a0="AA", crc="5A", hops=[3, 2, 1, 0])]
        for x in cases:
            with self.subTest(ov=x["overrides"], a0=x["identity"]["a0"]):
                self.assertEqual(c.candidate(x), "APPLIED_CU")
                assert_cfg(self, c.cfg(), C.derived(x), "CU")

    def test_hop_override_is_what_is_transmitted(self):
        r, b = mk(E1); c = Ctl(r); c.arm(); x = cand("090013", hops=[5, 77, 40, 12])
        c.candidate(x); tr, _ = rf(b, 40)
        self.assertEqual([ch for k, ch, _ in tr if k == "FL"][:8], [5, 5, 77, 77, 40, 40, 12, 12])

    def test_auto_clears_an_override(self):
        r, _ = mk(E1); c = Ctl(r); c.arm()
        for l in C.wire(cand("090013", row=4)): c(l)
        c("SET row auto"); h = c("VALIDATE")[-1].rsplit("_", 1)[1]
        self.assertEqual(h, C.derived(cand("090013"))["candidate_hash"])


# ======================================================================================================================
class Invalid(unittest.TestCase):
    def test_host_and_firmware_agree(self):
        bad = [(cand("090013", a1=0), "INVALID_A1"), (cand("090013", a1=5, reconnect=True), "INVALID_A1"),
               (cand("090013", listen=True, cold_a1=True), "INVALID_COMBO"), (cand("090013", a1=0, reconnect=True, grid=True), "INVALID_COMBO"),
               (cand("090013", hops=[10, 10, 20, 30]), "INVALID_HOPS")]
        r, _ = mk(E1); c = Ctl(r); c.arm()
        for x, code in bad:
            with self.subTest(code=code):
                self.assertIn(code, [e["code"] for e in C.validate(x)])
                self.assertEqual(c.candidate(x), code)

    def test_no_identity(self):
        r, _ = mk(E1); c = Ctl(r); c.arm(); c("SET a1 20")
        self.assertEqual(c("VALIDATE")[-1], "INVALID_NOID")

    def test_field_level_errors(self):
        r, _ = mk(E1); c = Ctl(r); c.arm()
        for line, code in (("SET row 5", "PARAM_RANGE"), ("SET ord 4", "PARAM_RANGE"), ("SET a1 41", "PARAM_RANGE"),
                           ("SET hop 0A141E54", "PARAM_RANGE"), ("SET id 12345", "SYNTAX"), ("SET id 12345G", "SYNTAX"),
                           ("SET crc 1", "SYNTAX"), ("SET grid 2", "PARAM_RANGE"), ("SET from RX10", "PRESET_RANGE")):
            with self.subTest(line=line):
                self.assertEqual(c(line)[-1], code)

    def test_not_armed_and_scope_gates_unchanged(self):
        r, _ = mk(E1); c = Ctl(r); c("HELLO")
        self.assertEqual(c("SET id 090013")[-1], "NOT_ARMED")
        self.assertEqual(c("CFG")[-1].split(";")[0], "CFG")             # read-only: always answered

    def test_bind_window_bounds(self):
        r, _ = mk(E1); c = Ctl(r); c.arm(lease=5)
        for l in C.wire(cand("090013")): c(l)
        h = c("VALIDATE")[-1].rsplit("_", 1)[1]
        self.assertEqual(c(f"APPLY {h} BIND 31")[-1], "SYNTAX")
        self.assertEqual(c(f"APPLY {h} BIND 6")[-1], "BIND_EXCEEDS_LEASE")
        self.assertEqual(c(f"APPLY {h} BOND 3")[-1], "SYNTAX")


# ======================================================================================================================
class Transactions(unittest.TestCase):
    def test_serialization_hash_matches_host(self):
        r, _ = mk(E1); c = Ctl(r); c.arm()
        for x in (cand("3A7C91", a1=20, grid=True), cand("000000", a1=0, reconnect=True), cand("ABCDEF", crc="11", order=1)):
            for l in C.wire(x): c(l)
            self.assertEqual(c("VALIDATE")[-1], "PENDING_CU_" + C.derived(x)["candidate_hash"])

    def test_repeated_changes_without_reflash(self):
        r, _ = mk(E1); c = Ctl(r); c.arm(lease=120); r0 = r.restarts
        seq = [cand("111111"), cand("222222", a1=28, grid=True, listen=True), cand("111111"), C.reference_candidate(5)]
        for i, x in enumerate(seq):
            self.assertEqual(c.candidate(x), "APPLIED_CU")
            assert_cfg(self, c.cfg(), C.derived(x), "CU")
            self.assertEqual(r.restarts - r0, i + 1)

    def test_same_candidate_twice_does_not_restart(self):
        r, _ = mk(E1); c = Ctl(r); c.arm(); x = cand("111111")
        c.candidate(x); r0 = r.restarts; c.candidate(x)
        self.assertEqual(r.restarts, r0)

    def test_stop_while_staged_never_applies(self):
        r, b = mk(E1); c = Ctl(r); c.arm(); before = c.cfg(); r0 = r.restarts
        for l in C.wire(cand("424242")): c(l)
        h = c("VALIDATE")[-1].rsplit("_", 1)[1]
        r.b.host_write(frame(f"90 APPLY {h}").encode() + b"\r\n" + frame("91 STOP").encode() + b"\r\n"); r.run(6)
        self.assertEqual(r.restarts, r0); self.assertEqual(c.cfg(), before)

    def test_disconnect_and_bus_reset_while_pending(self):
        for ev in ("dtr", "reset"):
            with self.subTest(ev=ev):
                r, b = mk(E1); c = Ctl(r); c.arm(); before = c.cfg(); r0 = r.restarts
                for l in C.wire(cand("424242")): c(l)
                h = c("VALIDATE")[-1].rsplit("_", 1)[1]
                b.host_write(frame(f"90 APPLY {h}").encode() + b"\r\n" + b"7 PI"); r.run(2)   # stage held by a partial line
                if ev == "dtr": b.line_state(False); b.line_state(True)
                else: b.bus_reset(); b.enumerate()
                r.run(4); self.assertEqual(r.restarts, r0)
                c.seq = 200; self.assertEqual(c("ARM n1 60 PMRF")[-1], "NEED_HELLO")
                self.assertEqual(c.cfg(), before)

    def test_backpressure_host_reads_one_byte_per_call(self):
        r, b = mk(E1); c = Ctl(r); c.arm(); x = cand("5A5A5A", a1=7)
        for l in C.wire(x): c(l)
        h = c("VALIDATE")[-1].rsplit("_", 1)[1]
        b.rate = 1; c(f"APPLY {h}", passes=150); b.rate = 64; r.run(20)
        assert_cfg(self, c.cfg(), C.derived(x), "CU")

    def test_baseline_restoration(self):
        r, _ = mk(E1, rx=0); c = Ctl(r); c.arm(lease=120)
        c.candidate(cand("777777")); self.assertEqual(c.preset(0), "APPLIED_RX00")
        assert_cfg(self, c.cfg(), C.preset_expected(0), "RX00")
        c.candidate(cand("777777")); c("STOP", passes=4)
        assert_cfg(self, c.cfg(), C.preset_expected(0), "RX00")

    def test_evidence_association_epoch(self):
        r, b = mk(E1); c = Ctl(r); c.arm(); c.candidate(cand("ABC123"))
        line = r.send(f"{c.seq + 1} CFG")[-1]; c.seq += 1
        self.assertEqual(int(Radio.field(line, "e")), b.r16("p51_epoch"))


# ======================================================================================================================
class Ownership(unittest.TestCase):
    def test_radio_bind_never_silently_substitutes(self):
        """D2: a radio bind while a candidate runs revokes control and runs the EdgeTX identity; CFG says so."""
        r, _ = mk(E1, rx=0); c = Ctl(r); c.arm(); c.candidate(cand("ABCDEF"))
        self.assertEqual(c.cfg()["src"], "CU")
        r.radio("model", bind=True); r.run(3)
        got = c.cfg()
        self.assertEqual((got["src"], got["bind_context"], got["address"]), ("RX00", 2, C.preset_expected(0)["address"]))
        codes = [Radio.code(l) for l in r.lines]
        self.assertIn("REVOKED_BIND", codes)

    def test_radio_bind_during_a_computer_bind(self):
        r, b = mk(E1, rx=0, ack_after=999); c = Ctl(r); c.arm(); c.candidate(cand("ABCDEF"), bind_s=20, passes=1); r.pass_()
        b.run_callbacks(5)
        r.radio("model", bind=True); r.run(3)
        got = c.cfg(); self.assertEqual((got["src"], got["bind_context"]), ("RX00", 2))

    def test_computer_bind_window_is_bounded(self):
        """The aircraft never answers. The bind ends at its window through End_Bind (acquiring) and flight starts
        with the candidate; control stays armed."""
        r, b = mk(E1, ack_after=999); c = Ctl(r); c.arm(); x = cand("ABCDEF")
        c.candidate(x, bind_s=2, passes=1); r.pass_()
        for i in range(30):
            b.run_callbacks(20); r.pass_(ms=100)
            if i % 5 == 4: c("STATUS")                      # keep the link alive (2 s watchdog), as any host does
        self.assertTrue(r.flags() & 0x80, "still binding after its window")
        self.assertTrue(any(t["kind"] == "FL" for t in b.trace))
        got = c.cfg(); self.assertEqual((got["src"], got["bind_context"]), ("CU", 1))

    def test_stop_during_computer_bind_ends_it_then_reverts(self):
        r, b = mk(E1, rx=0, ack_after=999); c = Ctl(r); c.arm(); c.candidate(cand("ABCDEF"), bind_s=20, passes=1); r.pass_()
        r0 = r.restarts; b.run_callbacks(5)
        c("STOP", passes=2)
        for _ in range(10):
            b.run_callbacks(10); r.pass_()
        self.assertTrue(r.flags() & 0x80, "the computer bind did not end after STOP")
        assert_cfg(self, c.cfg(), C.preset_expected(0), "RX00")
        self.assertEqual(r.restarts - r0, 1)                     # exactly the revert

    def test_link_watchdog_during_computer_bind(self):
        r, b = mk(E1, rx=0, ack_after=999); c = Ctl(r); c.arm(); c.candidate(cand("ABCDEF"), bind_s=20, passes=1); r.pass_()
        r.run(1, ms=2100)
        for _ in range(10):
            b.run_callbacks(10); r.pass_()
        self.assertEqual(c.cfg()["src"], "RX00")
        self.assertIn("REVOKED_LINK", [Radio.code(l) for l in r.lines])

    def test_autobind_still_refused(self):
        r, _ = mk(E1, autobind=True); r.radio("bind_ch_up"); r.run(2); r.radio("bind_end"); r.run(2)
        c = Ctl(r); c("HELLO"); self.assertEqual(c("ARM n1 60 PMRF")[-1], "AUTOBIND")

    def test_stop_is_not_rf_off(self):
        """D1: STOP returns ownership; the module keeps transmitting the EdgeTX configuration."""
        r, b = mk(E1, rx=0); c = Ctl(r); c.arm(); c.candidate(cand("ABCDEF")); c("STOP", passes=4)
        tr, _ = rf(b, 20)
        self.assertTrue(any(k == "FL" for k, _, _ in tr))
        self.assertEqual(c.cfg()["src"], "RX00")


if __name__ == "__main__":
    unittest.main(verbosity=1)
