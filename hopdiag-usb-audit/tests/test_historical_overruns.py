#!/usr/bin/env python3
"""Regenerates the historical overrun scan and asserts the findings in the matrix (S-1h).

    python3 test_historical_overruns.py --tar <f35bridge_tree_20261217.tar.xz>"""
import argparse, json, subprocess, sys, tempfile, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
A = None; R = None


def setUpModule():
    global R
    with tempfile.TemporaryDirectory() as td:
        o = Path(td) / "o.json"
        subprocess.run([sys.executable, str(HERE.parent / "tools/historical_overrun_scan.py"), "--tar", A.tar, "--out", str(o)], check=True, capture_output=True)
        R = {Path(k).name: v for k, v in json.loads(o.read_text()).items()}


class Hist(unittest.TestCase):
    def test_revolution_events_only_in_33_session(self):
        ev = {k: len(v["timer2_revolution_events"]) for k, v in R.items()}
        self.assertEqual(ev.pop("raw_20261217_123617.log"), 4)
        self.assertEqual(set(ev.values()), {0})

    def test_event_pair_sums(self):
        for e in R["raw_20261217_123617.log"]["timer2_revolution_events"]:
            self.assertIn(e["sum"], (32767, 32768))
            self.assertTrue(32440 <= e["dev"] <= 32444 and 320 <= e["dev_prev"] <= 330)

    def test_firmware_labels(self):
        self.assertEqual(R["raw_20261217_123617.log"]["fw"], "hopdiag 3.3-usb")
        self.assertEqual(R["raw_20261217_160400.log"]["last_status"], {"ovr_total": 23, "txto_total": 11})


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--tar", required=True)
    A, rest = ap.parse_known_args()
    unittest.main(argv=[sys.argv[0]] + rest, verbosity=1)
