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
            d = want[v].get("image_dir", v)
            img = ROOT / "fw/images" / d / want[v]["binary"]
            self.assertEqual(hashlib.sha256(img.read_bytes()).hexdigest(), want[v]["sha256"])
            new = out / v / want[v]["binary"]
            self.assertEqual(new.read_bytes(), img.read_bytes(), v)
            prov = json.loads((ROOT / "fw/images" / d / "BENCH_PROVENANCE.json").read_text())
            self.assertEqual(prov["sha256"], want[v]["sha256"]); self.assertEqual(prov["hardware_validation"], "not performed")
            sg = [e for e in P.decode(out / v / "firmware.elf", new, A.gcc) if e["name"] == "SGF22"][0]
            self.assertEqual(sg["optionName"], "OPTION_OPTION")


class TimingImages(unittest.TestCase):
    def test_instrumented_images_rebuild_and_differ_only_by_instrumentation(self):
        """fw/images/timing (R2-TI, TFIX1-TI, USBCTL2-TI) rebuild byte-identically; measurement only, never candidates."""
        out = Path(tempfile.mkdtemp())
        subprocess.run([sys.executable, str(ROOT / "fw/build_variants.py"), "--board", A.board, "--gcc", A.gcc, "--out", str(out),
                        "--only", "r2-ti", "tfix-ti", "ctl-ti"], check=True, capture_output=True)
        want = json.loads((ROOT / "fw/images/timing/variants.json").read_text())
        self.assertEqual(sorted(r["variant"] for r in want), ["ctl-ti", "r2-ti", "tfix-ti"])
        for r in want:
            img = ROOT / "fw/images/timing" / r["image_dir"] / r["binary"]
            self.assertEqual(hashlib.sha256(img.read_bytes()).hexdigest(), r["sha256"])
            self.assertEqual((out / r["variant"] / r["binary"]).read_bytes(), img.read_bytes(), r["variant"])
            prov = json.loads((ROOT / "fw/images/timing" / r["image_dir"] / "BENCH_PROVENANCE.json").read_text())
            self.assertEqual(prov["sha256"], r["sha256"]); self.assertEqual(prov["hardware_validation"], "not performed")
            self.assertTrue(prov["source_tree_clean"])
            self.assertIn("MEASUREMENT ONLY", r["status"])


class SupersededC1(unittest.TestCase):
    def test_c1_preserved_and_rebuilds_from_its_source_commit(self):
        """USBCTL1 c1 (510b8ec1) stays committed unchanged and rebuilds bit-exact from git ac04210's control source,
        so the superseded image remains reproducible evidence."""
        want = {r["variant"]: r for r in json.loads((ROOT / "fw/images/variants.json").read_text())}["ctl-on"]["supersedes"]
        img = ROOT / "fw/images/ctl-on/P51_R2_USBCTL1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin"
        self.assertEqual(hashlib.sha256(img.read_bytes()).hexdigest(), want["sha256"])
        with tempfile.TemporaryDirectory() as td:
            arc = subprocess.run(["git", "-C", str(LAB), "archive", want["source_commit"], "hopdiag-usb-audit/fw/control-src"],
                                 capture_output=True, check=True).stdout
            subprocess.run(["tar", "-x", "-C", td], input=arc, check=True)
            src = Path(td) / "hopdiag-usb-audit/fw/control-src/Multiprotocol"
            cfg = src / "_MyConfig.h"; cfg.write_text(cfg.read_text() + "#define P51_USB_CONTROL\n")
            out = Path(td) / "out"
            subprocess.run([sys.executable, str(LAB / "p51-v13/build_bench_reproducible.py"), "--board", A.board, "--gcc", A.gcc,
                            "--out", str(out), "--name", "c1.bin", "--label", "BENCH-ONLY, HARDWARE-UNVALIDATED", "--src", str(src)],
                           check=True, capture_output=True)
            self.assertEqual((out / "c1.bin").read_bytes(), img.read_bytes())


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--board", required=True); ap.add_argument("--gcc", required=True)
    A, rest = ap.parse_known_args()
    unittest.main(argv=[sys.argv[0]] + rest, verbosity=1)
