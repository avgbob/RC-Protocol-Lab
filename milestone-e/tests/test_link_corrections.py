#!/usr/bin/env python3
"""The link's corrections from the U-8 review (CF-38, LK-01 to LK-08), each with a test and a planted violation.

Emulated module behind a virtual port only; no real port is opened. Plans, policies and records are the invented test
ones of test_module_link_gate.py. Each correction's test runs once as it is, and once more with the fault planted back
(`PlantedFaults`): there it must fail, so that the test is known to see the fault.
    NM=arm-none-eabi-nm python3 test_link_corrections.py"""
import contextlib, datetime as dt, json, os, sys, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from test_module_link_gate import ALL, Bench, H, W, cand   # noqa: E402
import authorization as A   # noqa: E402
import module_link as ML    # noqa: E402

PAST = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=5))


class Modules:
    """Counts the emulated modules created: zero means no port was opened, so nothing was sent."""
    def __enter__(self):
        self.n, self._orig = 0, W.EmulatedModule.__init__
        def init(em, *a, **k):
            self.n += 1; return self._orig(em, *a, **k)
        W.EmulatedModule.__init__ = init
        return self

    def __exit__(self, *exc):
        W.EmulatedModule.__init__ = self._orig


def serial(b):
    return b.call("POST", "session/open", {"mode": "serial", "port": "virtual"})


def started_run(b, name="T1"):
    cid = b.save(name, cand("0C0010")); b.open_arm()
    tx = b.call("POST", "apply", {"candidate_id": cid}); assert tx["final"] == "effective", tx
    rid = b.call("POST", "experiment/start", {"candidate_id": cid, "authorization_text": W.PLACEHOLDER_SENTENCE.format(cid=cid)})["run_id"]
    return cid, rid


class LK01_RefusedBeforeThePort(unittest.TestCase):
    def test_expired_record_never_reaches_the_module(self):
        b = Bench(minutes=-5)
        with Modules() as mods:
            r = serial(b)
        self.assertEqual((r["ok"], r["error"]["rule"]), (False, "expired")); self.assertEqual(mods.n, 0)

    def test_used_record_never_reaches_the_module(self):
        b = Bench(); self.assertTrue(serial(b)["ok"])
        with Modules() as mods:
            r = serial(b)
        self.assertEqual((r["ok"], r["error"]["rule"]), (False, "second-use")); self.assertEqual(mods.n, 0)

    def test_record_for_another_image_never_reaches_the_module(self):
        b = Bench(image="0" * 64)
        with Modules() as mods:
            r = serial(b)
        self.assertEqual((r["ok"], r["error"]["rule"]), (False, "image")); self.assertEqual(mods.n, 0)

    def test_only_the_fw_identity_needs_the_hello(self):
        b = Bench(fw="p51-other")
        with Modules() as mods:
            r = serial(b)
        self.assertEqual((r["ok"], r["error"]["rule"]), (False, "fw")); self.assertEqual(mods.n, 1)


class LK02_EndTimeBeforeEverySend(unittest.TestCase):
    def test_apply_after_the_end_time_sends_nothing(self):
        b = Bench(); cid = b.save("T1", cand("0C0010")); b.open_arm()
        wb = H._WB["impl"]; wb.s["auth"]["not_after"] = PAST                  # the record's end passes while armed
        n = len(wb.s["m"].sent); tx = b.call("POST", "apply", {"candidate_id": cid})
        self.assertEqual((tx["final"], tx["error"]["rule"]), ("refused", "expired"))
        self.assertFalse([x for x in wb.s["m"].sent[n:] if not x.startswith(("PING", "STATUS"))], wb.s["m"].sent[n:])

    def test_run_start_after_the_end_time_is_refused_and_stop_still_works(self):
        b = Bench(); cid = b.save("T1", cand("0C0010")); b.open_arm(); b.call("POST", "apply", {"candidate_id": cid})
        H._WB["impl"].s["auth"]["not_after"] = PAST
        r = b.call("POST", "experiment/start", {"candidate_id": cid, "authorization_text": W.PLACEHOLDER_SENTENCE.format(cid=cid)})
        self.assertFalse(r["ok"]); self.assertEqual(r["error"]["rule"], "expired")
        s = b.call("POST", "stop"); self.assertTrue(s["ok"]); self.assertEqual(s["ownership"], "radio")
        self.assertIn("STOP", H._WB["impl"].s["m"].sent)


class LK03_SecondUseByTheRecordItself(unittest.TestCase):
    def test_same_record_in_another_layout_is_refused(self):
        b = Bench(); self.assertTrue(serial(b)["ok"])
        b.rec.write_text(json.dumps(json.loads(b.rec.read_text()), indent=3))   # same record, other white space
        r = serial(b); self.assertEqual((r["ok"], r["error"]["rule"]), (False, "second-use"))


class LK04_PortFailure(unittest.TestCase):
    def test_a_failing_port_ends_the_connection_as_documented(self):
        b = Bench(); cid, rid = started_run(b)
        port = H._WB["impl"].s["m"].port
        def gone(*a):
            raise OSError("test: the port is gone")
        port.read = gone; port.write = gone
        st = b.call("GET", "state"); self.assertTrue(st["ok"]); self.assertEqual((st["connection"], st["ownership"]), ("lost", "radio"))
        ap = b.call("POST", "apply", {"candidate_id": cid}); self.assertEqual((ap["ok"], ap["error"]["code"]), (False, "CONNECTION_LOST"))
        sp = b.call("POST", "stop"); self.assertTrue(sp["ok"])
        ev = b.call("GET", "evidence/" + rid)["run"]
        self.assertFalse(ev["evidence_complete"]); self.assertTrue(ev["aborted"]); self.assertIn("connection lost", ev["stop_reason"])


class LK05_StopBeforeTheLinkCloses(unittest.TestCase):
    def test_new_session_over_an_armed_serial_session_stops_the_old_module(self):
        b = Bench(); cid = b.save("T1", cand("0C0010")); b.open_arm(); b.call("POST", "apply", {"candidate_id": cid})
        old = H._WB["impl"].s["m"]
        self.assertTrue(b.call("POST", "session/open", {"mode": "emulated"})["ok"])
        self.assertIn("STOP", old.sent); self.assertTrue(old.port.closed)
        em = old.em; em.seq = 50000; em.seen = len(em.r.lines)
        status = dict(x.split("=", 1) for x in W.EmulatedModule.code(em.cmd("STATUS")).split(";") if "=" in x)
        self.assertEqual(status.get("arm"), "0", status)


class LK06_RefusalChangesNothing(unittest.TestCase):
    def test_refused_open_over_a_running_serial_session(self):
        b = Bench(); cid, rid = started_run(b); wb = H._WB["impl"]; sid = wb.s["session_id"]; m = wb.s["m"]
        r = serial(b); self.assertEqual((r["ok"], r["error"]["rule"]), (False, "second-use"))
        st = b.call("GET", "state")
        self.assertEqual((st["session_id"], st["connection"], st["ownership"], st["run"]), (sid, "open", "computer", rid))
        self.assertFalse(m.port.closed)
        self.assertTrue(b.call("POST", "experiment/stop", {"run_id": rid})["ok"])
        self.assertTrue(b.call("GET", "evidence/" + rid)["run"]["evidence_complete"])

    def test_failed_open_after_the_port_was_touched_ends_the_earlier_session(self):
        b = Bench(); cid, rid = started_run(b)
        wb = H._WB["impl"]
        os.environ["RC_LAB_AUTHORIZATION"] = str(Bench(fw="p51-other", record_extra={"session": {"id": "test-session-2", "not_after_utc": (dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=60)).strftime("%Y-%m-%dT%H:%M:%SZ")}}).rec)      # a new record that the module's fw won't match
        H._WB["impl"] = wb                                                       # the same backend, with its running session
        r = serial(b); self.assertEqual((r["ok"], r["error"]["rule"]), (False, "fw"))
        st = b.call("GET", "state"); self.assertEqual((st["connection"], st["session_id"]), ("closed", None))
        ev = b.call("GET", "evidence/" + rid)["run"]; self.assertFalse(ev["evidence_complete"])


class LK07_FirmwareCeilings(unittest.TestCase):
    def test_bind_and_lease_over_the_ceilings_are_named(self):
        b = Bench(); cid = b.save("T1", cand("0C0010")); serial(b)
        a = b.call("POST", "session/arm", {"confirmations": ALL, "lease_s": 121})
        self.assertEqual((a["ok"], a["error"]["kind"], a["error"]["rule"]), (False, "firmware_ceiling", "lm"))
        b.call("POST", "session/arm", {"confirmations": ALL, "lease_s": 60})
        tx = b.call("POST", "apply", {"candidate_id": cid, "bind_s": 31})
        self.assertEqual((tx["final"], tx["error"]["kind"], tx["error"]["rule"]), ("refused", "firmware_ceiling", "bw"))

    def test_ceilings_follow_the_module(self):
        b = Bench(); cid = b.save("T1", cand("0C0010")); serial(b)
        H._WB["impl"].s["caps"].update(lm="60", bw="5")                        # as if the module had reported them
        caps = b.call("GET", "capabilities")
        self.assertEqual((caps["ceilings"]["lease_s"]["value"], caps["ceilings"]["bind_s"]["value"]), (60, 5))
        self.assertEqual((caps["control"]["lease_max_s"], caps["control"]["bind_window_max_s"], caps["candidates"]["bind_window_max_s"]), (60, 5, 5))
        n = len(H._WB["impl"].s["m"].sent)
        a = b.call("POST", "session/arm", {"confirmations": ALL, "lease_s": 100})
        self.assertEqual((a["ok"], a["error"]["kind"]), (False, "firmware_ceiling"))
        self.assertFalse([x for x in H._WB["impl"].s["m"].sent[n:] if x.startswith("ARM")])


class LK08_RecordShape(unittest.TestCase):
    def check_refused(self, extra=None, plan_bytes=None):
        b = Bench(record_extra=extra)
        if plan_bytes is not None:
            (b.d / "plan.json").write_bytes(plan_bytes)
            rec = json.loads(b.rec.read_text()); rec["plan"]["sha256"] = __import__("hashlib").sha256(plan_bytes).hexdigest(); b.rec.write_text(json.dumps(rec))
        with Modules() as mods:
            r = serial(b)
        self.assertFalse(r["ok"]); self.assertEqual(r["error"]["kind"], "record"); self.assertEqual(mods.n, 0)

    def test_configurations_as_a_mapping(self):
        self.check_refused({"configurations": {"T1": {"name": "T1"}}})

    def test_a_list_as_an_entry(self):
        self.check_refused({"configurations": [["T1"]]})

    def test_a_plan_that_is_not_json(self):
        self.check_refused(plan_bytes=b"not json at all")

    def test_a_plan_outside_the_record_folder(self):
        self.check_refused({"plan": {"path": "/etc/hostname", "sha256": "0" * 64}})


# ------------------------------------------------------------------ the faults, planted back one at a time
@contextlib.contextmanager
def patched(obj, name, value):
    old = getattr(obj, name); setattr(obj, name, value)
    try:
        yield
    finally:
        setattr(obj, name, old)


PLANTS = {
    "LK-01": (lambda: [patched(A, "check_before_open", lambda auth, image, uses, real_port: None),
                       patched(A, "check_identity", (lambda o: (lambda auth, image, fw: (A.check_live(auth), o(auth, image, fw))))(A.check_identity))],
              ["LK01_RefusedBeforeThePort.test_expired_record_never_reaches_the_module"]),
    "LK-02": (lambda: [patched(A, "check_live", lambda auth: None)], ["LK02_EndTimeBeforeEverySend.test_apply_after_the_end_time_sends_nothing"]),
    "LK-03": (lambda: [patched(A, "_use_keys", lambda auth: [auth["sha256"]])], ["LK03_SecondUseByTheRecordItself.test_same_record_in_another_layout_is_refused"]),
    "LK-04": (lambda: [patched(W.Workbench, "handle", lambda self, m, p, b: self._route(m, p, b))],
              ["LK04_PortFailure.test_a_failing_port_ends_the_connection_as_documented"]),
    "LK-05": (lambda: [patched(W.Workbench, "_end_session", (lambda o: (lambda self, reason: (self.s and self.s.update(ownership="radio", transaction=None), o(self, reason))))(W.Workbench._end_session))],
              ["LK05_StopBeforeTheLinkCloses.test_new_session_over_an_armed_serial_session_stops_the_old_module"]),
    "LK-06": (lambda: [patched(A, "check_before_open", (lambda o: (lambda auth, image, uses, real_port: (H._WB["impl"]._end_session("planted"), o(auth, image, uses, real_port))))(A.check_before_open))],
              ["LK06_RefusalChangesNothing.test_refused_open_over_a_running_serial_session"]),
    "LK-07": (lambda: [patched(A, "lease_ceiling", lambda caps: (120, "fixed in the code"))], ["LK07_FirmwareCeilings.test_ceilings_follow_the_module"]),
    "LK-08": (lambda: [patched(A, "load_plan", (lambda o: (lambda rec, path: o(rec, path) if (Path(path).parent / rec["plan"]["path"]).read_bytes()[:1] == b"{" else json.loads(b"x")))(A.load_plan))],
              ["LK08_RecordShape.test_a_plan_that_is_not_json"]),
}


class PlantedFaults(unittest.TestCase):
    """Each correction's test, with its fault planted back, must fail (an error counts as a failure: it is a crash)."""
    def test_each_planted_fault_is_caught(self):
        for lk, (make, names) in PLANTS.items():
            with self.subTest(lk), contextlib.ExitStack() as st:
                for p in make():
                    st.enter_context(p)
                res = unittest.TextTestRunner(stream=open(os.devnull, "w")).run(unittest.defaultTestLoader.loadTestsFromNames(names, sys.modules[__name__]))
                self.assertFalse(res.wasSuccessful(), f"{lk}: the planted fault was not caught")


if __name__ == "__main__":
    unittest.main()
