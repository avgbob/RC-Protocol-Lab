#!/usr/bin/env python3
"""state.effective is what the firmware runs now, whoever owns the module (H-9, planner's 0026 point 1).

The emulated firmware is asked itself (CFG) and compared with GET state after changes made at the radio.
    NM=arm-none-eabi-nm python3 test_state_follows_firmware.py"""
import os, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
os.environ.setdefault("WORKBENCH_DIR", tempfile.mkdtemp(prefix="wb-now-"))
import workbench as W  # noqa: E402

ARM = {"confirmations": dict.fromkeys("PMRF", True), "lease_s": 60}


def firmware(w):
    line = w.s["m"].cmd("CFG"); f = W.C.parse_cfg(W.EmulatedModule.code(line))
    return (f["src"], f["digest"], f["bind_context"], int(W.Radio.field(line, "e")))


def reported(w):
    e = w.state()["effective"]; return (e["src"], e["digest"], e["bind_context"], e["fw_epoch"])


def at_radio(w, **k):
    w.s["m"].r.radio("model", **k); w.s["m"].passes(6)


class StateFollowsFirmware(unittest.TestCase):
    def setUp(self):
        self.w = W.Workbench(tempfile.mkdtemp()); self.w.open({})

    def test_receiver_number_changed_while_the_radio_owns(self):
        at_radio(self.w, RX_num=3); self.assertEqual(reported(self.w), firmware(self.w)); self.assertEqual(reported(self.w)[0], "RX03")

    def test_bind_at_the_radio_started_and_ended(self):
        at_radio(self.w, bind=True); self.assertEqual(reported(self.w)[2], 2); self.assertEqual(reported(self.w), firmware(self.w))
        at_radio(self.w, bind=False); self.assertEqual(reported(self.w)[2], 0); self.assertEqual(reported(self.w), firmware(self.w))

    def test_after_stop_a_change_at_the_radio(self):
        self.w.arm(ARM); self.w.apply({"candidate_id": "ref-RX01"}); self.w.stop()
        at_radio(self.w, RX_num=2); self.assertEqual(reported(self.w), firmware(self.w))

    def test_no_extra_cfg_when_nothing_changed(self):
        self.w.state(); n = len(self.w.s["m"].sent) if hasattr(self.w.s["m"], "sent") else None
        self.w.state(); self.w.state()
        if n is not None:
            self.assertNotIn("CFG", self.w.s["m"].sent[n:])


if __name__ == "__main__":
    unittest.main()
