#!/usr/bin/env python3
"""The host tool's first-test procedure, run against the protocol model (no hardware). python3 test_host_tool.py"""
import json, subprocess, sys, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]


class HostTool(unittest.TestCase):
    def test_first_test_selftest_passes(self):
        with tempfile.TemporaryDirectory() as d:
            r = subprocess.run([sys.executable, str(ROOT / "host/p51ctl_host.py"), "--selftest", "first-test", "--out", d], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            rep = json.loads(next(Path(d).glob("p51ctl_report_*.json")).read_text())
            self.assertTrue(rep["selftest"]); self.assertEqual(rep["bad_lines"], 0)
            self.assertIn("not a hardware result", rep["note"])
            self.assertTrue(list(Path(d).glob("p51ctl_capture_*.log")))

    def test_probe_selftest(self):
        with tempfile.TemporaryDirectory() as d:
            r = subprocess.run([sys.executable, str(ROOT / "host/p51ctl_host.py"), "--selftest", "probe", "--out", d], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)


class WrapSignature(unittest.TestCase):
    def test_detects_one_period_late(self):
        sys.path.insert(0, str(ROOT / "host")); import p51ctl_host as H
        P = lambda t, ev: f"P,1,{t},{ev},0,0,0,"
        ls = [P(0, "EPOCH")] + [P(i * 15910 + (32768 if i >= 5 else 0), "A0_SEND") for i in range(10)]
        self.assertEqual(H.wrap_events(ls)["A0_SEND"]["one_period_late"], 1)
        ls = [P(0, "EPOCH")] + [P(i * 15910 + (2 * 15910 if i >= 5 else 0), "A0_SEND") for i in range(10)]   # a dropped record
        self.assertEqual(H.wrap_events(ls)["A0_SEND"]["one_period_late"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=1)
