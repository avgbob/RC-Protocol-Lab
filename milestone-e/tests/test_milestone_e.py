#!/usr/bin/env python3
"""Milestone E tests on the COMPILED final build, fw=p51r2e3 (and c4 r3 as the reference implementation of the
presets). E1_ELF selects another image; the first one, fw=p51r2e1, is images/development/e1.

Expected values come from the independent reference (milestone-e/reference) through the host candidate module, never
from the firmware. RF content is compared as the encoded frames the firmware hands to the radio (rf_trace_emu.py).
    E1_ELF=<e1 firmware.elf> C4_ELF=<c4 r3 firmware.elf> NM=<arm-none-eabi-nm> python3 test_milestone_e.py"""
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


E1 = _elf("E1_ELF", "milestone-e-e3")
C4 = _elf("C4_ELF", "ctl-on-c4r3")      # the reference implementation of the presets, and a firmware without candidates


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
        self.assertEqual(c("CAPS")[-1], "CAPS;p=1;pr=0-9;lm=120;lk=2000;cv=1;bw=30"); self.assertIn(".CFG.", c("VERBS")[-1])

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
    implementation (c4 r3) byte for byte in what it hands to the radio, and in timing."""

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


# ======================================================================================================================
def flying(lease=60, rx=0, x=None):
    """A session whose candidate is flying (no bind): the state CF-23 asks every session end to be tested from."""
    r, b = mk(E1, rx=rx); c = Ctl(r); c.arm(lease=lease); x = x or cand("ABCDEF")
    assert c.candidate(x) == "APPLIED_CU"
    b.run_callbacks(30)
    assert c.cfg()["src"] == "CU" and b.trace[-1]["kind"] == "FL"
    return r, b, c


class SessionEndsWhileACandidateFlies(unittest.TestCase):
    """CF-23: every way a session ends, with a CANDIDATE in the air: exactly one restart, back to the EdgeTX preset,
    CFG;src=RXnn with that preset's own digest, frames on its hops, nothing left staged or armed."""

    def ends(self, trigger, note, lease=60, rx=0, after=None, reopen=False, restarts=1):
        r, b, c = flying(lease=lease, rx=rx); r0, n0 = r.restarts, len(r.lines)
        trigger(r, b, c); r.run(5)
        self.assertEqual(r.restarts - r0, restarts)
        if reopen: b.line_state(True); b.enumerate(); r.run(3); c("HELLO")
        want = rx if after is None else after
        assert_cfg(self, c.cfg(), C.preset_expected(want), f"RX{want:02d}")
        st = c("STATUS")[-1]
        for f in (f"act=RX{want:02d}", f"eff=RX{want:02d}", "arm=0", "req=RX--", "pend=RX--", "stg=RX--", "rst=0"):
            self.assertIn(f, st)
        if note: self.assertIn(note, [Radio.code(l) for l in r.lines[n0:]])
        tr, _ = rf(b, 40); hops = C.preset_expected(want)["hops"]
        self.assertEqual({ch for k, ch, _ in tr if k == "FL"}, set(hops))
        r1 = r.restarts; r.run(10); self.assertEqual(r.restarts, r1, "a second restart followed")

    def test_lease_expiry(self): self.ends(lambda r, b, c: r.pass_(ms=1200), "REVOKED_LEASE", lease=1)
    def test_option_leaves_2(self): self.ends(lambda r, b, c: r.radio("option", v=0), "REVOKED_OPTION")
    def test_receiver_number_change(self): self.ends(lambda r, b, c: r.radio("model", RX_num=1), "REVOKED_TX", after=1)
    def test_usb_loss(self): self.ends(lambda r, b, c: b.line_state(False), None, reopen=True)
    def test_usb_bus_reset(self): self.ends(lambda r, b, c: b.bus_reset(), None, reopen=True)
    def test_link_watchdog(self): self.ends(lambda r, b, c: r.pass_(ms=2100), "REVOKED_LINK")
    def test_stop(self): self.ends(lambda r, b, c: c("STOP"), None)
    def test_disarm(self): self.ends(lambda r, b, c: c("DISARM"), None)
    def test_hello(self): self.ends(lambda r, b, c: c("HELLO"), None)
    def test_from_another_receiver_number(self): self.ends(lambda r, b, c: r.pass_(ms=1200), "REVOKED_LEASE", lease=1, rx=4)

    def test_fast_reopen(self):
        def reopen(r, b, c): b.line_state(False); b.line_state(True)
        self.ends(reopen, None, reopen=True)


# ======================================================================================================================
class RevocationDuringTheA1Burst(unittest.TestCase):
    """CF-27, contract 2.1 step 4: a revocation in the A1 burst of a computer bind ends the bind before its next A1,
    then one restart reverts to the EdgeTX preset. Every bind behaviour, from every callback position in the burst."""
    KINDS = {"plain": {}, "grid": {"grid": True}, "listen": {"listen": True}, "cold": {"cold_a1": True},
             "grid+listen": {"grid": True, "listen": True}, "grid+cold": {"grid": True, "cold_a1": True}}

    def burst(self, kind, extra, a1=8, lease=30, bind=5):
        r, b = mk(E1, rx=0, ack_after=1); c = Ctl(r); c.arm(lease=lease)
        self.assertEqual(c.candidate(cand("ABCDEF", a1=a1, **self.KINDS[kind]), bind_s=bind, passes=1), f"APPLIED_CU;bind={bind}")
        r.pass_()
        for _ in range(60):
            if any(t["kind"] == "A1" for t in b.trace): break
            b.run_callbacks(1)
        else: self.fail("no A1 burst")
        b.run_callbacks(extra)
        return r, b, c

    def finish(self, r, b, c, r0, cut, reopen=False):
        for _ in range(12): b.run_callbacks(4); r.pass_()
        if reopen: r.run(2); c("HELLO")
        after = b.trace[cut:]
        self.assertEqual(sum(t["kind"] == "A1" for t in after), 0, "A1 frames after the revocation")
        self.assertEqual(sum(t["kind"] == "A0" for t in after), 0)
        self.assertEqual(r.restarts - r0, 1)
        self.assertTrue(r.flags() & 0x80, "still binding")
        assert_cfg(self, c.cfg(), C.preset_expected(0), "RX00")
        hops = set(C.preset_expected(0)["hops"])
        self.assertTrue([t for t in after if t["kind"] == "FL"][-8:] and all(t["ch"] in hops for t in [t for t in after if t["kind"] == "FL"][-8:]))

    def test_stop_at_every_position(self):
        for kind in self.KINDS:
            for extra in range(0, 7):
                with self.subTest(kind=kind, callbacks_after_first_a1=extra):
                    r, b, c = self.burst(kind, extra); self.assertFalse(r.flags() & 0x80, "burst already over")
                    r0 = r.restarts; b.host_write(frame("900 STOP").encode() + b"\r\n"); r.pass_(); r.pass_()
                    self.assertEqual(Radio.code(r.lines[-1]), "STOPPED")
                    self.finish(r, b, c, r0, len(b.trace))

    def test_every_other_revocation(self):
        def send(v): return lambda r, b: (b.host_write(frame(f"900 {v}").encode() + b"\r\n"), r.pass_())
        ev = {"disarm": (send("DISARM"), False), "hello": (send("HELLO"), False),
              "lease": (lambda r, b: r.pass_(ms=3100), False), "link": (lambda r, b: r.pass_(ms=2100), False),
              "option": (lambda r, b: r.radio("option", v=0), False),
              "bus_reset": (lambda r, b: (b.bus_reset(), b.enumerate()), True),
              "reopen": (lambda r, b: (b.line_state(False), b.line_state(True)), True)}
        for name, (f, reopen) in ev.items():
            for kind in ("plain", "grid+listen", "cold"):
                with self.subTest(event=name, kind=kind):
                    r, b, c = self.burst(kind, 2, lease=3 if name == "lease" else 30, bind=2 if name == "lease" else 5)
                    r0 = r.restarts; f(r, b); r.pass_(); self.finish(r, b, c, r0, len(b.trace), reopen)

    def test_end_of_window_alone_lets_the_burst_finish(self):
        """Contract 2.1 step 2: the window bounds acquisition. A burst that has started is completed, control stays armed."""
        r, b, c = self.burst("plain", 1, a1=10, bind=1); r0 = r.restarts
        r.pass_(ms=1100); c("PING"); b.run_callbacks(30)
        self.assertEqual(sum(t["kind"] == "A1" for t in b.trace), 10)
        got = c.cfg(); self.assertEqual((got["src"], got["bind_context"]), ("CU", 1))
        self.assertIn("arm=1", c("STATUS")[-1]); self.assertEqual(r.restarts, r0)

    def test_a_later_bind_is_complete_again(self):
        r, b, c = self.burst("plain", 2); r0 = r.restarts; c("STOP", passes=2); self.finish(r, b, c, r0, len(b.trace))
        c.arm(); b.trace.clear(); b.a0_seen = 0
        c.candidate(cand("ABCDEF", a1=8), bind_s=5, passes=1); r.pass_(); b.run_callbacks(40)
        self.assertEqual(sum(t["kind"] == "A1" for t in b.trace), 8)

    def test_radio_bind_burst_is_never_cut(self):
        """Control has nothing to end in a radio bind: a STOP leaves the radio's own burst whole."""
        r, b = mk(E1, rx=0, ack_after=1); r.radio("model", bind=True); r.pass_(); c = Ctl(r)
        while not any(t["kind"] == "A1" for t in b.trace): b.run_callbacks(1)
        c("STOP"); b.run_callbacks(60)
        self.assertEqual(sum(t["kind"] == "A1" for t in b.trace), C.preset_expected(0)["a1_count"])


# ======================================================================================================================
class ComputerBindStarts(unittest.TestCase):
    """The bind the computer asked for starts whatever the timing: line end, how the line is split into packets, which of
    the service calls of a loop pass reads it (the loop runs 0-2 after each Update_All), and what follows it."""
    def staged(self, svc=2):
        r, b = mk(E1, rx=0, ack_after=999); c = Ctl(r); c.arm()
        for l in C.wire(cand("ABCDEF")): c(l)
        h = c("VALIDATE")[-1].rsplit("_", 1)[1]; b.svc_per_pass = svc
        return r, b, frame(f"900 APPLY {h} BIND 5").encode()

    def test_every_timing(self):
        for svc in (1, 2, 3):
            for end in (b"\n", b"\r\n", b"\r"):
                for call in range(svc):
                    for later in (b"", b"901 PI"):
                        for split in (False, True):
                            with self.subTest(svc=svc, end=end, call=call, later=later, split=split):
                                r, b, line = self.staged(svc); r0, n0 = r.restarts, len(r.lines)
                                first, second = (line[:20], line[20:] + end) if split else (line + end, b"")
                                r.pass_(between=lambda i: b.host_write(first) if i == call else None)
                                if split: r.pass_(between=lambda i: b.host_write(second) if i == call else None)
                                r.pass_(between=lambda i: b.host_write(later) if i == call and later else None)   # APPLY has executed
                                r.run(4)
                                codes = [Radio.code(l) for l in r.lines[n0:]]
                                self.assertEqual(codes[:1], ["APPLIED_CU;bind=5"]); self.assertNotIn("REVOKED_BIND", codes)
                                self.assertEqual(r.restarts - r0, 1); self.assertFalse(r.flags() & 0x80, "not binding")
                                b.host_write(b"\r\n"); r.run(1); c = Ctl(r); c.seq = 950
                                got = c.cfg(); self.assertEqual((got["src"], got["bind_context"]), ("CU", 1))
                                self.assertIn("arm=1", c("STATUS")[-1])

    def test_partial_line_inside_the_snapshot_holds_it(self):
        """Base contract 3.2.2: a partial line that was already received when APPLY executed is part of its snapshot."""
        r, b, line = self.staged(); r0 = r.restarts; b.host_write(line + b"\r\n901 PI"); r.run(6)
        self.assertEqual(r.restarts, r0); b.host_write(b"\r\n"); r.run(3)
        self.assertEqual(r.restarts - r0, 1); self.assertFalse(r.flags() & 0x80)

    def test_a_radio_bind_in_the_same_pass_wins(self):
        """D2: the radio's bind request arrives in any pass around the computer's: the EdgeTX preset is bound, never the
        candidate, and control is revoked."""
        for svc in (1, 2, 3):
            for end in (b"\n", b"\r\n"):
                for passes in range(0, 4):
                    with self.subTest(svc=svc, end=end, passes_before_radio=passes):
                        r, b, line = self.staged(svc); b.host_write(line + end); r.run(passes)
                        r.radio("model", bind=True); r.run(4); c = Ctl(r); c.seq = 950; got = c.cfg()
                        self.assertEqual((got["src"], got["bind_context"], got["address"]), ("RX00", 2, C.preset_expected(0)["address"]))
                        self.assertIn("arm=0", c("STATUS")[-1]); self.assertIn("REVOKED_BIND", [Radio.code(l) for l in r.lines])

    def test_stop_right_behind_it(self):
        """STOP in the same write cancels; STOP one service call later ends or withdraws it. Never a bind left running."""
        for svc in (1, 2, 3):
            for end in (b"\n", b"\r\n"):
                for delay in (0, 1, 2):
                    with self.subTest(svc=svc, end=end, delay=delay):
                        r, b, line = self.staged(svc); r0 = r.restarts; stop = frame("901 STOP").encode() + end
                        b.host_write(line + end + (b"" if delay else stop))
                        r.run(delay)
                        if delay: b.host_write(stop)
                        r.run(3)
                        for _ in range(8): b.run_callbacks(3); r.pass_()
                        self.assertTrue(r.flags() & 0x80, "still binding"); c = Ctl(r); c.seq = 950
                        self.assertEqual(c.cfg()["src"], "RX00"); self.assertIn(r.restarts - r0, (0, 2) if delay else (0,))


# ======================================================================================================================
class PresetBind(unittest.TestCase):
    """CF-02, contract 2: only a candidate can be bound by the computer."""
    def test_refused_and_nothing_happens(self):
        for n in range(10):
            with self.subTest(preset=n):
                r, b = mk(E1); c = Ctl(r); c.arm(); c(f"SET preset RX{n:02d}"); h = c("VALIDATE")[-1].rsplit("_", 1)[1]; r0 = r.restarts
                self.assertEqual(c(f"APPLY {h} BIND 5")[-1], "SYNTAX")
                r.run(5); self.assertEqual(r.restarts, r0); self.assertTrue(r.flags() & 0x80)
                self.assertIn(f"pend=RX{n:02d}", c("STATUS")[-1])                  # still pending: a plain APPLY works
                self.assertEqual(c(f"APPLY {h}")[-1], f"APPLIED_RX{n:02d}")

    def test_candidate_bind_still_works(self):
        r, _ = mk(E1); c = Ctl(r); c.arm()
        self.assertEqual(c.candidate(C.reference_candidate(0), bind_s=5), "APPLIED_CU;bind=5")

    def test_nothing_pending(self):
        r, _ = mk(E1); c = Ctl(r); c.arm(); self.assertEqual(c("APPLY 00000000 BIND 5")[-1], "APPLY_REFUSED")


# ======================================================================================================================
class NoCompiledStageLimit(unittest.TestCase):
    """The first bench session's temporary limits are data outside the firmware. The image takes configurations far
    outside them: any identity, channel, CRC, address byte 0, and binds up to its own ceilings (30 s bind, 120 s lease)."""
    def test_accepted_applied_and_transmitted(self):
        for x in (cand("41000F"), cand("123456"), cand("FFFFFF", a0="00", crc="FF"), cand("000000", hops=[28, 0, 83, 41]),
                  cand("C0FFEE", a0="AA", crc="00", hops=[83, 28, 1, 60], a1=40), cand("0F1E2D", row=4, order=3)):
            with self.subTest(x=x):
                r, b = mk(E1); c = Ctl(r); self.assertEqual(c.arm(lease=120), "ARMED_120")
                self.assertEqual(c.candidate(x), "APPLIED_CU"); exp = C.derived(x); assert_cfg(self, c.cfg(), exp, "CU")
                tr, _ = rf(b, 40); self.assertEqual({ch for k, ch, _ in tr if k == "FL"}, set(exp["hops"]))

    def test_ceilings(self):
        r, _ = mk(E1); c = Ctl(r); self.assertEqual(c.arm(lease=121), "LEASE_RANGE"); self.assertEqual(c.arm(lease=120), "ARMED_120")
        self.assertEqual(c.candidate(cand("123456"), bind_s=31), "SYNTAX")
        r, _ = mk(E1); c = Ctl(r); c.arm(lease=120); self.assertEqual(c.candidate(cand("123456"), bind_s=30), "APPLIED_CU;bind=30")


# ======================================================================================================================
class Identity(unittest.TestCase):
    """CF-20: the rebuilt image can be told from every earlier one by asking it."""
    def test_unique(self):
        import re
        fw = {}
        for d in sorted(p.parent for p in IMG.rglob("firmware.elf.xz")):
            import lzma
            ids = set(re.findall(rb",fw=(p51r2[0-9a-z]+),|\0(p51r2[0-9a-z]+)\0", lzma.decompress((d / "firmware.elf.xz").read_bytes())))
            for i in ids: fw.setdefault((i[0] or i[1]).decode(), set()).add(str(d.relative_to(IMG)))
        self.assertEqual(fw.get("p51r2e3"), {"milestone-e-e3"}, fw)
        self.assertEqual(fw.get("p51r2e2"), {"development/e2"}, fw)
        self.assertEqual(fw.get("p51r2e1"), {"development/e1"}, fw)

    def test_reported(self):
        r, _ = mk(E1); line = r.send("1 HELLO abc123")[-1]
        self.assertEqual((Radio.field(line, "fw"), Radio.code(line)), ("p51r2e3", "SESSION;hn=abc123"))


class DamagedReply(unittest.TestCase):
    """CF-40 (P-13): the board model sets the CRC defaults of protocol_init(), so the image refuses a damaged XN297 reply
    in emulation too. The reply is made by the image's own encoder; the aircraft model hands it over after an A1."""
    def replies(self, damage):
        r, b = mk(E1, rx=3); b.a1_reply = True; sink = []; keep = r.collect
        def collect():
            for l in bytes(b.host_in).split(b"\n")[:-1]:
                if b",A1_REPLY," in l: sink.append(l.decode("latin-1"))
            keep()
        r.collect = collect
        r.radio("model", bind=True); r.pass_(); ident = bytes(b.u.mem_read(b.sym["rx_tx_addr"], 5)); pk = b.sym["packet"]
        # the bind address is transmit and receive address here, so the image's encoder makes a frame it must accept
        enc = next(n for n in b.sym if n.startswith("XN297_WriteEnhancedPayload") and "::" not in n)
        old = bytes(b.u.mem_read(pk, 16)); b.u.mem_write(pk, bytes([0x50, 0, 0]) + ident[1:4]); n0 = len(b.trace); b.call(enc, 6, 0)
        frame_ok = bytes.fromhex(b.trace[-1]["raw"])[b.r8("xn297_addr_len"):]; del b.trace[n0:]; b.u.mem_write(pk, old)
        x = bytearray(frame_ok)
        if damage is not None: x[damage // 8] ^= 0x80 >> (damage % 8)
        def recv(uc):
            from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1
            n = (uc.reg_read(UC_ARM_REG_R1) & 0xFF) + (2 if b.r8("xn297_crc") else 0)
            uc.mem_write(uc.reg_read(UC_ARM_REG_R0), bytes(x[:n]).ljust(n, b"\0")); return 0
        b.stub[b.sym["XN297_ReceivePayload(unsigned char*, unsigned char)"]] = ("ReceivePayload", recv)
        for _ in range(12): b.run_callbacks(6); r.pass_(ms=1)
        r.run(30); return {l.split(",A1_REPLY,")[1].split(",")[0] for l in sink}

    def test_intact_reply_is_read(self): self.assertEqual(self.replies(None), {"6"})

    def test_every_damaged_bit_is_refused(self):
        for bit in range(74):                       # the frame is 74 bits long
            with self.subTest(bit=bit): self.assertEqual(self.replies(bit), {"255"})

    def test_model_sets_the_firmware_defaults(self):
        src = (ROOT / "hopdiag-usb-audit/fw/control5-src/Multiprotocol/Multiprotocol.ino").read_text(errors="replace")
        self.assertIn("crc16_polynomial = 0x1021;", src); self.assertIn("crc8_polynomial  = 0x31;", src)
        r, b = mk(E1); real = b.call; seen = []
        def call(name, *a, **k):
            if name == "SGF22_init()": seen.append((b.r16("crc16_polynomial"), b.r8("crc8_polynomial")))
            return real(name, *a, **k)
        b.call = call; r.init_protocol(); self.assertEqual(seen, [(0x1021, 0x31)])
        self.assertEqual((b.r16("crc16_polynomial"), b.r8("crc8_polynomial")), (0x1021, 0x07))   # SGF22_init sets its own CRC-8


class HostLibrary(unittest.TestCase):
    """CF-07, CF-20: hopdiag-ng/host/p51ctl_link.py against the image itself, USB transmit driver executed."""
    def test_session_capability_and_readback(self):
        import test_usbctl3_r3 as R3
        L = R3._link_module(); R3.ELF = E1; r, b = R3.drv(); k = L.Link(R3.EmuTransport(r, b), expect_fw="p51r2e3")
        o = k.open(); self.assertEqual((o["fw"], o["nonce_verified"], o["caps"]["cv"], o["caps"]["bw"]), ("p51r2e3", True, 1, 30))
        got = k.cfg(); assert_cfg(self, got, C.preset_expected(0), "RX00"); self.assertTrue(got["nonce_verified"])
        self.assertTrue(k.arm("n1", 60, {c: True for c in "PMRF"}).ok); x = cand("3A7C91", a1=20, hops=[28, 5, 77, 40])
        for l in C.wire(x): self.assertEqual(k.command(*l.split()).code, "REQUESTED_CU")
        h = k.command("VALIDATE").code.rsplit("_", 1)[1]; self.assertEqual(k.command("APPLY", h).code, "APPLIED_CU")
        k.pump(0.1); got = k.cfg(); assert_cfg(self, got, C.derived(x), "CU"); self.assertEqual(got["epoch"], b.r16("p51_epoch"))
        self.assertEqual(k.status()["act"], "RXCU"); self.assertEqual(k.stop().code, "STOPPED")
        k.pump(0.1); assert_cfg(self, k.cfg(), C.preset_expected(0), "RX00")

    def test_another_identity_is_expected(self):
        import test_usbctl3_r3 as R3
        L = R3._link_module(); R3.ELF = E1; r, b = R3.drv()
        with self.assertRaises(L.FirmwareChanged): L.Link(R3.EmuTransport(r, b), expect_fw="p51r2c4r3").open()


if __name__ == "__main__":
    unittest.main(verbosity=1)
