#!/usr/bin/env python3
"""BR-3: requested / acknowledged / confirmed / refused / unknown are kept distinct for every APPLY.
Against the protocol-1 model (ModelTransport) where it can produce the state; synthetic records for the rest.
    python3 hopdiag-ng/host/tests/test_control_state.py"""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import p51ctl_link as L  # noqa: E402
CONF = {k: True for k in "PMRF"}


def armed_link(**kw):
    link = L.Link(L.ModelTransport(**kw), legacy_fw=L.ACCEPTED_FW, arm_without_nonce=True); link.open(); link.arm("n1", 60, CONF)
    return link


class States(unittest.TestCase):
    def test_confirmed(self):
        rec = armed_link().apply_preset(4)
        self.assertEqual(rec["state"]["state"], "confirmed", rec["state"])

    def test_acknowledged_when_readback_has_not_shown_it_yet(self):
        link = armed_link(); link.settle_s = 0.0
        rec = link.apply_preset(4)
        self.assertIn(rec["state"]["state"], ("acknowledged", "confirmed"))
        if not rec["effective_confirmed"]:
            self.assertEqual(rec["state"]["state"], "acknowledged")

    def test_refused_when_not_armed(self):
        link = L.Link(L.ModelTransport(), legacy_fw=L.ACCEPTED_FW, arm_without_nonce=True); link.open()
        rec = link.apply_preset(4)
        self.assertEqual(rec["state"]["state"], "refused"); self.assertIn("SET answered", rec["state"]["basis"])

    def test_refused_out_of_range(self):
        rec = armed_link().apply_preset(12)
        self.assertEqual(rec["state"]["state"], "refused")

    def test_unknown_when_apply_unanswered(self):
        rec = {"requested": "RX04", "sent": ["set", "validate", "apply"], "ok": {"set": True, "validate": True},
               "status": {"act": "RX00", "eff": "RX00", "rst": 0}, "effective_confirmed": False}
        self.assertEqual(L.control_state(rec)["state"], "unknown")

    def test_unknown_when_readback_contradicts(self):
        rec = {"requested": "RX04", "sent": ["set", "validate", "apply"], "ok": {"set": True, "validate": True, "apply": True},
               "status": {"act": "RX00", "eff": "RX00", "rst": 0}, "effective_confirmed": False}
        self.assertEqual(L.control_state(rec)["state"], "unknown")

    def test_requested_in_flight(self):
        rec = {"requested": "RX04", "sent": [], "ok": {}, "status": None, "effective_confirmed": False}
        self.assertEqual(L.control_state(rec)["state"], "requested")

    def test_never_confirmed_without_readback(self):
        rec = {"requested": "RX04", "sent": ["set", "validate", "apply"], "ok": {"set": True, "validate": True, "apply": True},
               "status": None, "effective_confirmed": False}
        self.assertEqual(L.control_state(rec)["state"], "acknowledged")


if __name__ == "__main__":
    unittest.main(verbosity=1)
