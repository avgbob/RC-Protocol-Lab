#!/usr/bin/env python3
"""Run continuity (coordination finding PG-1), through workbench_http.handle() on the compiled image, emulated.

Rules the backend enforces by itself, whatever the client does:
  1. A run starts only if CFG read at that moment shows the verified candidate (source, digest, bind context) at the
     epoch of its readback.
  2. A run is complete evidence only if CFG at its end equals CFG at its start (source, digest, bind context AND epoch)
     and computer control never ended in between. Returning to the same digest after A -> B -> A is not continuity.
  3. STOP CONTROL, baseline restore, lease expiry, USB loss, a new session, a radio-side change and a replacing APPLY
     each end that continuity.
  4. Interrupted or incomplete runs are kept and labelled with a reason, never dropped; a run left open by a stopped
     backend is listed as incomplete after a restart.
Nothing here is hardware; nothing is flashed or transmitted.
    python3 test_run_continuity.py"""
import json, os, sys, tempfile, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "backend"))
os.environ["WORKBENCH_DIR"] = tempfile.mkdtemp(prefix="wb-cont-")
import workbench as W       # noqa: E402
import workbench_http as H  # noqa: E402

ALL = {"P": True, "M": True, "R": True, "F": True}
A, B = "ref-RX01", "ref-RX04"           # same identity; only CFG tells them apart


def call(m, p, b=None):
    return H.handle(m, "/api/workbench/" + p, b or {})


def fresh():
    H._WB["impl"] = None
    assert call("POST", "session/open", {"mode": "emulated"})["ok"]
    assert call("POST", "session/arm", {"confirmations": ALL, "lease_s": 110})["ok"]
    assert call("POST", "apply", {"candidate_id": A})["final"] == "effective"


def start(cid=A):
    return call("POST", "experiment/start", {"candidate_id": cid, "authorization_text": W.PLACEHOLDER_SENTENCE.format(cid=cid)})


def finish(run_id):
    call("POST", "experiment/stop", {"run_id": run_id})
    return call("GET", "evidence/" + run_id)


class StartNeedsTheConfigurationNow(unittest.TestCase):
    def test_stop_then_arm_again_refuses(self):
        fresh(); call("POST", "stop"); call("POST", "session/arm", {"confirmations": ALL, "lease_s": 110})
        r = start()
        self.assertFalse(r["ok"]); self.assertEqual(r["error"]["code"], "NOT_EFFECTIVE")
        self.assertEqual(call("GET", "state")["transaction"]["revoked"]["reason"], "STOPPED")

    def test_restore_refuses(self):
        fresh(); call("POST", "restore-baseline")
        r = start()
        self.assertEqual(r["error"]["code"], "NOT_EFFECTIVE")
        self.assertEqual(call("GET", "state")["transaction"]["revoked"]["reason"], "RESTORED_BASELINE")

    def test_effective_starts_and_records_start_cfg(self):
        fresh(); r = start()
        self.assertTrue(r["ok"], r)
        rec = json.loads((Path(os.environ["WORKBENCH_DIR"]) / "runs" / (r["run_id"] + ".open.json")).read_text())
        self.assertEqual(rec["continuity"]["start_cfg"]["src"], "CU")


class CompleteOnlyIfUnbroken(unittest.TestCase):
    def test_uninterrupted_run_is_complete(self):
        fresh(); rid = start()["run_id"]
        ev = finish(rid)["run"]
        self.assertTrue(ev["evidence_complete"]); self.assertFalse(ev["aborted"]); self.assertTrue(ev["continuity"]["unbroken"])

    def test_refused_apply_keeps_the_run_complete(self):
        fresh(); rid = start()["run_id"]
        call("POST", "apply", {"candidate_id": A, "bind_s": 99})
        self.assertTrue(finish(rid)["run"]["evidence_complete"])

    def test_there_and_back_is_not_continuity(self):
        fresh(); rid = start()["run_id"]
        call("POST", "apply", {"candidate_id": B}); call("POST", "apply", {"candidate_id": A})
        ev = finish(rid)["run"]
        self.assertFalse(ev["evidence_complete"]); self.assertTrue(ev["aborted"])
        self.assertIn("REPLACED by " + B, ev["stop_reason"])

    def test_restore_then_back_is_not_continuity(self):
        fresh(); rid = start()["run_id"]
        call("POST", "restore-baseline"); call("POST", "apply", {"candidate_id": A})
        ev = finish(rid)["run"]
        self.assertFalse(ev["evidence_complete"]); self.assertIn("RESTORED_BASELINE", ev["stop_reason"])

    def test_every_ending_transition_keeps_a_labelled_record(self):
        for name, act in (("STOP CONTROL", lambda: call("POST", "stop")),
                          ("lease expiry", lambda: call("POST", "emulator/event", {"event": "lease_expiry"})),
                          ("USB loss", lambda: call("POST", "emulator/event", {"event": "usb_loss"})),
                          ("radio TX change", lambda: call("POST", "emulator/event", {"event": "radio_tx_change"})),
                          ("radio bind", lambda: call("POST", "emulator/event", {"event": "radio_bind"})),
                          ("new session", lambda: call("POST", "session/open", {"mode": "emulated"}))):
            with self.subTest(name):
                fresh(); rid = start()["run_id"]; act()
                ev = finish(rid)
                self.assertTrue(ev["intact"])
                self.assertFalse(ev["run"]["evidence_complete"]); self.assertTrue(ev["run"]["aborted"])
                self.assertNotEqual(ev["run"]["stop_reason"], "operator")

    def test_unpolled_radio_change_is_found_at_the_stop(self):
        fresh(); rid = start()["run_id"]
        m = H._WB["impl"].s["m"]; m.r.radio("model", RX_num=3); m.passes(6)     # the backend has not polled yet
        ev = finish(rid)["run"]
        self.assertFalse(ev["evidence_complete"]); self.assertNotEqual(ev["stop_reason"], "operator")


class CoordinatorCases(unittest.TestCase):
    def test_lease_runs_out_without_any_poll_before_the_stop(self):
        H._WB["impl"] = None
        assert call("POST", "session/open", {"mode": "emulated"})["ok"]
        assert call("POST", "session/arm", {"confirmations": ALL, "lease_s": 2})["ok"]
        assert call("POST", "apply", {"candidate_id": A})["final"] == "effective"
        rid = start()["run_id"]
        import time; time.sleep(3.2)                                     # no request at all until the stop
        ev = finish(rid)["run"]
        self.assertFalse(ev["evidence_complete"]); self.assertTrue(ev["aborted"]); self.assertIn("LEASE", ev["stop_reason"])

    def test_restarted_backend_asked_to_finish_an_old_open_run(self):
        fresh(); rid = start()["run_id"]
        H._WB["impl"] = W.Workbench(os.environ["WORKBENCH_DIR"])         # the backend process restarts, no session
        ev = finish(rid)
        self.assertTrue(ev["intact"]); self.assertFalse(ev["run"]["evidence_complete"]); self.assertTrue(ev["run"]["aborted"])

    def test_second_run_while_one_is_open_is_refused(self):
        fresh(); rid = start()["run_id"]
        r = start()
        self.assertFalse(r["ok"]); self.assertEqual(r["error"]["code"], "RUN_OPEN")
        self.assertTrue(finish(rid)["run"]["evidence_complete"])


class OpenRunsAreKept(unittest.TestCase):
    def test_backend_restart_lists_the_open_run_as_incomplete(self):
        fresh(); rid = start()["run_id"]
        w2 = W.Workbench(os.environ["WORKBENCH_DIR"])
        r = [x for x in w2.runs() if x["run_id"] == rid]
        self.assertEqual(len(r), 1)
        self.assertFalse(r[0]["evidence_complete"]); self.assertFalse(r[0]["sealed"]); self.assertTrue(r[0]["aborted"])
        listed = [x for x in call("GET", "runs")["runs"] if x["run_id"] == rid][0]
        self.assertTrue(listed["open"])                                  # still this backend's open run
        self.assertFalse(listed["evidence_complete"])


if __name__ == "__main__":
    unittest.main()
