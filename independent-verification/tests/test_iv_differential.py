#!/usr/bin/env python3
"""Short adversarial differential (compiled image vs independent specification model) as a pass/fail test.
    python3 test_iv_differential.py --elf <elf> [--expect-defect] [--streams N]"""
import argparse, json, subprocess, sys, tempfile, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
ap = argparse.ArgumentParser(); ap.add_argument("--elf", required=True); ap.add_argument("--expect-defect", action="store_true")
ap.add_argument("--streams", type=int, default=150); A, REST = ap.parse_known_args()


class Differential(unittest.TestCase):
    def test_streams(self):
        out = Path(tempfile.mkdtemp()) / "c.json"
        subprocess.run([sys.executable, str(HERE.parent / "tools/iv_differential.py"), "--elf", A.elf, "--streams", str(A.streams),
                        "--seed", "11", "--out", str(out)], check=True, capture_output=True)
        kinds = {c["kind"].split("|")[0] for c in json.loads(out.read_text())}
        if A.expect_defect:
            self.assertTrue({"restart_not_allowed_by_spec", "usb_restart_of_non_sgf22_protocol"} & kinds, kinds)
        else:
            self.assertEqual(kinds, set())


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]] + REST, verbosity=1)
