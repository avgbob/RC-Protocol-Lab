#!/usr/bin/env python3
"""The committed BENCH-ONLY images in fw/images rebuild byte-identically from the committed sources with the pinned
recipe, and their protocol tables keep SGF22 OPTION_OPTION.   python3 test_release_images.py --board B --gcc G"""
import argparse, hashlib, json, subprocess, sys, tempfile, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent; ROOT = HERE.parent; LAB = ROOT.parent
A = None


class Release(unittest.TestCase):
    def test_rebuild_and_metadata(self):
        out = Path(tempfile.mkdtemp())
        subprocess.run([sys.executable, str(ROOT / "fw/build_variants.py"), "--board", A.board, "--gcc", A.gcc, "--out", str(out)], check=True, capture_output=True)
        sys.path.insert(0, str(LAB / "p51-v13/tools")); import inspect_protocol_table as P
        want = {r["variant"]: r for r in json.loads((ROOT / "fw/images/variants.json").read_text())}
        for v in ("ctl-on", "tfix"):
            img = ROOT / "fw/images" / v / want[v]["binary"]
            self.assertEqual(hashlib.sha256(img.read_bytes()).hexdigest(), want[v]["sha256"])
            new = out / v / want[v]["binary"]
            self.assertEqual(new.read_bytes(), img.read_bytes(), v)
            prov = json.loads((ROOT / "fw/images" / v / "BENCH_PROVENANCE.json").read_text())
            self.assertEqual(prov["sha256"], want[v]["sha256"]); self.assertEqual(prov["hardware_validation"], "not performed")
            sg = [e for e in P.decode(out / v / "firmware.elf", new, A.gcc) if e["name"] == "SGF22"][0]
            self.assertEqual(sg["optionName"], "OPTION_OPTION")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--board", required=True); ap.add_argument("--gcc", required=True)
    A, rest = ap.parse_known_args()
    unittest.main(argv=[sys.argv[0]] + rest, verbosity=1)
