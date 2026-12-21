"""p51_decide.py on SYNTHETIC fixtures (real R2 firmware, modelled aircraft; see fixtures/*/SYNTHETIC.txt) and on
the real R2 hardware captures (hw_evidence/, copied byte-exact from r2-research/evidence).  Run: python3 -m unittest -v test_p51_decide"""
import shutil, tempfile, unittest
from pathlib import Path
import p51_decide as D

HERE = Path(__file__).resolve().parent
FX = HERE / "fixtures"
HW = HERE / "hw_evidence"          # byte-exact usb.raw copies of r2-research/evidence (packaged)


def run(path):
    tmp = Path(tempfile.mkdtemp()); shutil.copy(path / "usb.raw", tmp / "usb.raw")
    try:
        return D.analyse(tmp)
    finally:
        shutil.rmtree(tmp)


class Synthetic(unittest.TestCase):
    def v(self, name):
        self.assertTrue((FX / name / "SYNTHETIC.txt").exists())
        r = run(FX / name); self.assertTrue(r["capture_usable"]); return r["experiments"][-1]

    def test_bind_with_operational_replies(self):
        e = self.v("syn_rx01_bound")
        self.assertEqual(e["verdict"], "OPERATIONAL_REPLIES_AFTER_BIND")
        self.assertEqual((e["acquisition"]["ack_empty"], e["confirmation"]["a1_sent"]), (1, 14))
        self.assertTrue(any("single cause" in c for c in e["cannot_conclude"]))

    def test_confirmation_without_operation_keeps_competing_hypotheses(self):
        e = self.v("syn_rx01_no_operational_replies")
        self.assertEqual(e["verdict"], "NO_OPERATIONAL_REPLIES_AFTER_CONFIRMATION")
        self.assertTrue(any("control initialisation" in c for c in e["cannot_conclude"]))
        self.assertTrue(any("hopping" in c for c in e["cannot_conclude"]))

    def test_no_ack(self):
        self.assertEqual(self.v("syn_rx01_no_ack")["verdict"], "NO_ACK")

    def test_rx04_confirmation_codes_and_caveats(self):
        e = self.v("syn_rx04_bound")
        self.assertEqual(e["confirmation"]["reply_codes"], {"51": e["confirmation"]["a1_replies"]})
        self.assertGreater(e["confirmation"]["echo_ok"], 0)
        self.assertTrue(any("which of its changes" in c for c in e["cannot_conclude"]))
        self.assertTrue(any("does not by itself prove identity commitment" in c for c in e["cannot_conclude"]))

    def test_timer_loss_in_a1_burst_forces_repeat(self):
        e = self.v("syn_rx04_timer_loss")
        self.assertEqual(e["verdict"], "REPEAT_A1_TIMING_BROKEN")
        self.assertEqual([l["phase"] for l in e["lost_timer_revolutions"]], ["A1_burst"])

    def test_reconnect(self):
        self.assertEqual(self.v("syn_rx07_reconnect_replies")["verdict"], "RECONNECT_REPLIES")


class Hardware(unittest.TestCase):
    def test_bind_load_capture(self):
        r = run(HW / "R2-bind-load-rx00-20261220-231839")
        e = r["experiments"][0]
        self.assertEqual((e["verdict"], len(e["lost_timer_revolutions"])), ("NO_ACK", 152))

    def test_epoch_discards_are_not_loss(self):
        self.assertTrue(run(HW / "R2-startup-rx07-20261220-230900")["capture_usable"])

    def test_reconnect_no_replies_carries_handshake_caveat(self):
        e = run(HW / "R2-clean-rx07-20261220-231051")["experiments"][0]
        self.assertEqual(e["verdict"], "RECONNECT_NO_REPLIES")
        self.assertTrue(any("NOT evidence that it is not stored" in c for c in e["cannot_conclude"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
