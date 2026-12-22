"""Preset-campaign identity verdicts on preserved R2 bench captures (coordination findings CF-12, CF-13).

CF-12: RX00, RX08 and RX09 share one identity, so a matching IDENT record proves the identity but not the receiver
number. Only an EPOCH record naming the receiver number makes a run `verified`; otherwise the verdict is
`identity_only` and the campaign does not count the preset as done.
CF-13: bind context bd=2 (radio bind) is never effective.

Read-only: these tests parse preserved captures and call the GUI's fixture backend. No port, no firmware, no RF."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "hopdiag-ng/app"))
os.environ["HDNG_WORKBENCH_FIXTURE"] = "1"
import workbench_gui as WB  # noqa: E402

EV = ROOT / "p51-v13/r2-research/evidence"


def verdicts(capture):
    raw = (EV / capture / "usb.raw").read_bytes()
    refs = {c["candidate_id"]: c for c in WB.reference_candidates()}
    return {n: WB.verify_identity(raw, refs["ref-RX%02d" % n])["verdict"] for n in range(10)}


class SharedIdentityIsNotReceiverNumber(unittest.TestCase):
    def test_load_rx00_verifies_rx00_only(self):
        v = verdicts("R2-load-rx00-20261220-231240")
        self.assertEqual(v[0], "verified")
        self.assertEqual([n for n, x in v.items() if x == "verified"], [0])
        self.assertEqual(v[8], "identity_only")
        self.assertEqual(v[9], "identity_only")

    def test_startup_rx07_never_verifies_rx08_or_rx09(self):
        v = verdicts("R2-startup-rx07-20261220-230900")
        self.assertNotIn(v[8], ("verified",))
        self.assertNotIn(v[9], ("verified",))
        self.assertEqual(v[7], "verified")

    def test_identity_only_is_not_counted_done_in_a_campaign(self):
        sys.path.insert(0, str(ROOT / "hopdiag-ng/host/hdcoll"))
        from store import Store
        import p51_workflow
        with tempfile.TemporaryDirectory() as d:
            st = Store(Path(d))
            coll = st.create("cf12", "test")
            c = {"id": coll.id}
            imp = p51_workflow.import_fixture(coll, "R2-load-rx00-20261220-231240")
            for ref in ("ref-RX08", "ref-RX00"):
                WB.campaign_api(st, "POST", c["id"], ["queue"], {"action": "add", "candidate_id": ref})
            r8 = WB.campaign_api(st, "POST", c["id"], ["runs"], {"candidate_id": "ref-RX08", "session_id": imp["session"]})
            r0 = WB.campaign_api(st, "POST", c["id"], ["runs"], {"candidate_id": "ref-RX00", "session_id": imp["session"]})
            self.assertEqual(r8["run"]["identity_check"]["verdict"], "identity_only")
            self.assertFalse(r8["run"]["evidence_complete"])
            q = {i["candidate_id"]: i for i in WB.campaign_api(st, "GET", c["id"], [], None)["queue"]["items"]}
            self.assertEqual(q["ref-RX08"]["status"], "queued")
            self.assertEqual(q["ref-RX00"]["status"], "recorded")
            self.assertEqual(r0["run"]["identity_check"]["verdict"], "verified")


class RadioBindIsNeverEffective(unittest.TestCase):
    """Backend side of CF-13. The GUI side (a response that says effective with bd=2 is still shown NOT effective) is
    covered in tools/ux/test_workbench_e2e.py with the contract-violating fixture scenario bd2_effective."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.api = lambda m, p, b=None: WB.workbench_api(root, m, p.split("/"), b or {})

    def tearDown(self):
        self.api("POST", "stop")
        self.tmp.cleanup()

    def arm(self):
        r = self.api("POST", "session/arm", {"confirmations": {k: True for k in WB.CONFIRM_KEYS}, "lease_s": 60})
        self.assertTrue(r["ok"], r)

    def apply(self, **extra):
        body = {"candidate_id": "ref-RX04"}
        body.update(extra)
        tx = self.api("POST", "apply", body)              # the transaction itself
        for _ in range(100):
            if tx.get("final"):
                return tx
            import time
            time.sleep(.05)
            tx = self.api("GET", "state")["transaction"]
        return tx

    def test_bd_0_and_1_effective_bd_2_never(self):
        self.assertTrue(self.api("POST", "session/open", {"mode": "fixture", "fixture_profile": "e1"})["ok"])
        self.assertEqual(self.api("GET", "state")["mode"], "fixture")
        self.arm()
        t0 = self.apply()
        self.assertEqual((t0["final"], t0["readback"]["bind_context"]), ("effective", 0))
        t1 = self.apply(bind_s=10)
        self.assertEqual((t1["final"], t1["readback"]["bind_context"]), ("effective", 1))
        self.api("POST", "fixture/inject", {"event": "radio_bind"})
        st = self.api("GET", "state")
        self.assertEqual(st["revoked"]["reason"], "REVOKED_BIND")
        self.assertEqual(st["effective"]["bind_context"], 2)
        self.assertEqual(st["effective"]["src"], "RX00")
        self.assertTrue(st["transaction"]["revoked"])
        self.assertEqual(st["ownership"], "radio")


if __name__ == "__main__":
    unittest.main()
