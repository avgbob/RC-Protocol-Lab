#!/usr/bin/env python3
"""Protocol-1 aircraft-off control experiment (hopdiag-ng/host/p51ctl_experiment.py), SIMULATED.

Each outcome class is exercised separately: completed, refused (radio option), revoked (radio veto mid-capture),
unconfirmed confirmations (no ARM sent), cancelled. Evidence archives are re-verified from their own manifest.
No serial port, no RF.        python3 hopdiag-ng/host/tests/test_p51ctl_experiment.py"""
import hashlib
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import p51ctl_experiment as E  # noqa: E402
import p51ctl_link as L  # noqa: E402

ALL = {"P": True, "M": True, "R": True, "F": True}


class VetoAt(L.ModelTransport):
    """The radio moves off option 2 (or changes receiver number) at simulated time `at`."""

    def __init__(self, at, **change):
        super().__init__(); self.at = at; self.change = change

    def read(self):
        if self.t >= self.at:
            for k, v in self.change.items():
                setattr(self.module, k, v)
        return super().read()


def verify_archive(test, summary):
    with zipfile.ZipFile(summary["archive"]) as z:
        lines = [x.split("  ") for x in z.read("SHA256SUMS.txt").decode().splitlines() if x]
        test.assertGreaterEqual({n for _, n in lines}, {"usb.raw", "control.journal", "summary.json"})
        for h, n in lines:
            test.assertEqual(hashlib.sha256(z.read(n)).hexdigest(), h, n)
        return json.loads(z.read("summary.json"))


class Experiment(unittest.TestCase):
    def run_(self, transport=None, **kw):
        d = Path(tempfile.mkdtemp()) / "run"
        if transport is None:
            return E.simulate(d, **kw), d
        return E.execute(d, transport, legacy_fw=L.ACCEPTED_FW, arm_without_nonce=True, **kw), d

    def test_completed_with_status_and_log_evidence(self):
        s, d = self.run_(confirmations=ALL, preset=1, baseline_s=1, capture_s=3)
        self.assertEqual(s["status"], "completed", s["steps"])
        self.assertTrue(s["apply"]["effective_confirmed"])
        self.assertEqual(s["effective"]["eff"], "RX00")
        self.assertIn(E.IDENT_FIELD[1], s["idents_after_apply"])       # independent of STATUS: the log
        self.assertIn(E.IDENT_FIELD[0], s["idents_after_stop"])
        self.assertEqual(s["revocations"], [])
        self.assertTrue(s["integrity"]["transport_complete"])
        self.assertEqual(s["provenance"], "SIMULATED")
        on_disk = verify_archive(self, s)
        self.assertEqual(on_disk["status"], "completed")
        journal = (d / "control.journal").read_text()
        self.assertIn(" ARM e1 ", journal); self.assertIn(" STOP*", journal)
        self.assertEqual(journal.count(" APPLY "), 1)

    def test_missing_confirmation_sends_nothing(self):
        for drop in "PMRF":
            c = dict(ALL); c[drop] = False
            d = Path(tempfile.mkdtemp()) / "run"
            with self.assertRaises(L.NotConfirmed):
                E.simulate(d, confirmations=c)
            self.assertFalse(d.exists())                               # refused before any port I/O

    def test_radio_not_on_option_2_is_refused(self):
        s, d = self.run_(confirmations=ALL, option=1)
        self.assertEqual(s["status"], "refused_option")
        self.assertNotIn(" ARM ", (d / "control.journal").read_text())
        self.assertEqual(s["next"]["id"], "set_radio_option_2")
        verify_archive(self, s)

    def test_radio_veto_during_capture_is_revoked_not_completed(self):
        for change, code in (({"option": 1}, "REVOKED_OPTION"), ({"edgetx": 5}, "REVOKED_TX")):
            with self.subTest(code):
                s, d = self.run_(VetoAt(2.5, **change), confirmations=ALL, preset=4, baseline_s=1, capture_s=3)
                self.assertEqual(s["status"], "revoked", s["steps"])
                self.assertIn(code, s["revocations"])
                self.assertEqual(s["next"]["id"], "inspect_revocation")
                verify_archive(self, s)

    def test_cancel_stops_and_archives(self):
        calls = {"n": 0}
        def cancel():
            calls["n"] += 1
            return calls["n"] > 20
        s, d = self.run_(confirmations=ALL, baseline_s=5, capture_s=5, cancel=cancel)
        self.assertEqual(s["status"], "cancelled")
        self.assertIn(" STOP*", (d / "control.journal").read_text())   # armed at cancel time: STOP sent on close
        verify_archive(self, s)

    def test_raw_capture_matches_parsed_replies(self):
        s, d = self.run_(confirmations=ALL, capture_s=2)
        raw = (d / "usb.raw").read_bytes().decode("latin-1")
        z = [x for x in raw.split("\n") if x.startswith("Z,")]
        self.assertTrue(all(L.parse_reply(x.rstrip("\r")) for x in z))
        self.assertEqual(len(z), (d / "control.journal").read_text().count(" z Z,"))


if __name__ == "__main__":
    unittest.main(verbosity=1)
