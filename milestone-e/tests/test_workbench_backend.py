#!/usr/bin/env python3
"""Workbench backend, emulated mode (GUI_BACKEND_INTERFACE.md): one full transaction and every documented behaviour,
through workbench_http.handle() exactly as the GUI calls it. The firmware is the compiled image (default e1 development
image; WORKBENCH_FIRMWARE_ELF overrides). Nothing here is hardware.
    python3 test_workbench_backend.py"""
import os, sys, tempfile, time, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "backend"))
os.environ.setdefault("WORKBENCH_DIR", tempfile.mkdtemp(prefix="wb-test-"))
import candidates as C      # noqa: E402
import workbench_http as H  # noqa: E402

ALL = {"P": True, "M": True, "R": True, "F": True}


def call(m, p, b=None):
    return H.handle(m, "/api/workbench/" + p, b or {})


def fresh(lease=90, image=None):
    H._WB["impl"] = None
    o = call("POST", "session/open", {"mode": "emulated", **({"image": image} if image else {})})
    assert o["ok"], o
    if lease:
        a = call("POST", "session/arm", {"confirmations": ALL, "lease_s": lease}); assert a["ok"], a
    return o


def cand(id_="0A0012", a1=28, grid=True, listen=True):
    c = {"format": C.FORMAT, "label": "test " + id_, "identity": {"id": id_, "a0": "55"},
         "overrides": {"crc": None, "row": None, "order": None, "hops": None},
         "bind": {"a1_count": a1, "grid": grid, "listen": listen, "cold_a1": False, "reconnect": False}}
    r = call("POST", "candidates", {"candidate": c}); assert r["ok"], r
    return r


class Labels(unittest.TestCase):
    def test_every_response_is_labelled_emulated(self):
        for r in (call("GET", "capabilities"), fresh(), call("GET", "state"), call("POST", "apply", {"candidate_id": "nope"})):
            self.assertEqual((r["mode"], r["hardware"]), ("emulated", False))

    def test_serial_refused(self):
        r = call("POST", "session/open", {"mode": "serial"})
        self.assertEqual((r["ok"], r["error"]["code"], r["_status"]), (False, "HARDWARE_NOT_AUTHORIZED", 403))

    def test_no_session_capabilities(self):
        H._WB["impl"] = None
        c = call("GET", "capabilities")
        self.assertEqual((c["instrument"], c["candidates"]["supported"]), (None, False))

    def test_image_reported_and_hashed_at_load(self):
        o = fresh(lease=None); img = o["image"]
        binf = Path(H.W.ROOT, img["elf"]).parent / img["binary"]
        import hashlib
        self.assertEqual(img["binary_sha256"], hashlib.sha256(binf.read_bytes()).hexdigest())
        self.assertEqual(o["capabilities"]["instrument"]["firmware_sha256"], img["binary_sha256"])


class Transaction(unittest.TestCase):
    def test_full_transaction_with_computer_bind(self):
        o = fresh(); c = cand()
        t = call("POST", "apply", {"candidate_id": c["candidate_id"], "bind_s": 10})
        self.assertEqual(t["final"], "effective", t)
        self.assertEqual([s["state"] for s in t["states"]], ["requested", "validated", "pending", "staged", "applied", "effective"])
        d = C.derived({k: v for k, v in c.items() if not k.startswith("derived")})
        self.assertEqual((t["readback"]["src"], t["readback"]["address"], t["readback"]["hops"], t["readback"]["digest"], t["readback"]["bind_context"]),
                         ("CU", d["address"], d["hops"], d["expected_digest"], 1))
        self.assertEqual((t["session_id"], t["bind"]), (o["session_id"], {"requested_s": 10, "context": 1}))
        self.assertEqual(call("GET", "state")["effective"]["digest"], d["expected_digest"])
        # during the bind window the firmware refuses another APPLY
        self.assertEqual(call("POST", "apply", {"candidate_id": "ref-RX04"})["error"]["code"], "BIND_ACTIVE")

    def test_second_candidate_after_bind_window(self):
        fresh(); c = cand()
        call("POST", "apply", {"candidate_id": c["candidate_id"], "bind_s": 2}); time.sleep(2.6)
        t = call("POST", "apply", {"candidate_id": "ref-RX04"})
        self.assertEqual((t["final"], t["readback"]["bind_context"]), ("effective", 0), t.get("error"))

    def test_bind_window_bounds(self):
        fresh(lease=5); c = cand()
        e = call("POST", "apply", {"candidate_id": c["candidate_id"], "bind_s": 31})["error"]      # over the firmware's ceiling (CF-38, LK-07)
        self.assertEqual((e["code"], e["kind"], e["rule"]), ("BIND_OVER_CEILING", "firmware_ceiling", "bw"))
        self.assertEqual(call("POST", "apply", {"candidate_id": c["candidate_id"], "bind_s": 0})["error"]["code"], "SYNTAX")
        self.assertEqual(call("POST", "apply", {"candidate_id": c["candidate_id"], "bind_s": 8})["error"]["code"], "BIND_EXCEEDS_LEASE")

    def test_not_armed_and_prereq(self):
        fresh(lease=None)
        self.assertEqual(call("POST", "apply", {"candidate_id": "ref-RX04"})["error"]["code"], "NOT_ARMED")
        self.assertEqual(call("POST", "session/arm", {"confirmations": {"P": True}, "lease_s": 30})["error"]["code"], "PREREQ_MISSING")

    def test_stop_is_not_rf_off(self):
        fresh(); call("POST", "apply", {"candidate_id": "ref-RX04"})
        r = call("POST", "stop")
        st = call("GET", "state")
        self.assertEqual((r["ownership"], st["revoked"]["reason"], st["effective"]["src"]), ("radio", "STOPPED", "RX00"))
        self.assertIn("not RF off", r["note"])

    def test_keepalive_across_idle(self):
        fresh(lease=30); time.sleep(2.5)
        st = call("GET", "state")
        self.assertEqual((st["ownership"], st["status"]["arm"]), ("computer", "1"))


class Events(unittest.TestCase):
    """C-12 in emulated mode: the event is raised in the radio or USB model; the firmware's own reaction is reported."""

    def test_radio_tx_change(self):
        fresh(); call("POST", "apply", {"candidate_id": "ref-RX04"})
        st = call("POST", "emulator/event", {"event": "radio_tx_change"})
        self.assertEqual((st["ownership"], st["revoked"]["reason"]), ("radio", "REVOKED_TX"))

    def test_radio_bind_never_reports_the_candidate(self):
        fresh(); call("POST", "apply", {"candidate_id": "ref-RX04"})
        st = call("POST", "emulator/event", {"event": "radio_bind"})
        self.assertEqual((st["revoked"]["reason"], st["effective"]["src"], st["effective"]["bind_context"]), ("REVOKED_BIND", "RX00", 2))
        self.assertEqual(st["transaction"]["revoked"]["reason"], "REVOKED_BIND")

    def test_usb_loss(self):
        fresh(); st = call("POST", "emulator/event", {"event": "usb_loss"})
        self.assertEqual((st["connection"], st["revoked"]["reason"]), ("lost", "REVOKED_USB"))
        self.assertEqual(call("POST", "apply", {"candidate_id": "ref-RX04"})["error"]["code"], "CONNECTION_LOST")

    def test_lease_expiry(self):
        fresh(lease=20); call("POST", "apply", {"candidate_id": "ref-RX04"})
        st = call("POST", "emulator/event", {"event": "lease_expiry"})
        self.assertEqual((st["ownership"], st["revoked"]["reason"], st["effective"]["src"]), ("radio", "REVOKED_LEASE", "RX00"))

    def test_capabilities_change_after_reconnect(self):
        a = fresh(lease=None); b = call("POST", "session/open", {"mode": "emulated", "image": "c4"})
        self.assertTrue(a["capabilities"]["candidates"]["supported"]); self.assertFalse(b["capabilities"]["candidates"]["supported"])
        self.assertEqual(b["capabilities"]["instrument"]["fw"], "p51r2c4")


class Runs(unittest.TestCase):
    def test_run_sealed_with_evidence(self):
        fresh(); c = cand(); t = call("POST", "apply", {"candidate_id": c["candidate_id"]})
        cid = c["candidate_id"]
        bad = call("POST", "experiment/start", {"candidate_id": cid, "authorization_text": "yes"})
        self.assertEqual(bad["error"]["code"], "AUTHORIZATION_REQUIRED")
        r = call("POST", "experiment/start", {"candidate_id": cid, "authorization_text": f"I authorize this aircraft-off run of {cid}"})
        call("POST", "experiment/observation", {"run_id": r["run_id"], "kind": "note", "value": "emulated"})
        s = call("POST", "experiment/stop", {"run_id": r["run_id"]})["run"]
        e = call("GET", f"evidence/{r['run_id']}")
        self.assertTrue(e["intact"]); self.assertEqual(s["transaction"]["readback"]["digest"], t["readback"]["digest"])
        self.assertEqual(call("GET", "runs")["runs"][-1]["final"], "effective")

    def test_revocation_seals_the_run_aborted(self):
        fresh(); call("POST", "apply", {"candidate_id": "ref-RX04"})
        r = call("POST", "experiment/start", {"candidate_id": "ref-RX04", "authorization_text": "I authorize this aircraft-off run of ref-RX04"})
        call("POST", "emulator/event", {"event": "radio_tx_change"})
        run = call("GET", f"evidence/{r['run_id']}")["run"]
        self.assertEqual((run["aborted"], run["stop_reason"]), (True, "revoked: REVOKED_TX"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
