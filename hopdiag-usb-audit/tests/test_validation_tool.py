#!/usr/bin/env python3
"""Consolidated hardware-validation tool (host/p51_validation.py), offline.

1. The analyser reproduces the R2 hardware baseline from the preserved raw capture (152/2829 lost compares,
   median 15,910 us, service max 234 us, late max 42 us). This is the documented reason R2 is not re-run.
2. Both stages pass end to end against the protocol model (selftest), and the evidence ZIP verifies.
3. Negative controls: R2-rate wraps make TFIX1 fail; a missing confirmation stops USBCTL1 before ARM.
No hardware.     python3 hopdiag-usb-audit/tests/test_validation_tool.py"""
import hashlib, json, subprocess, sys, tempfile, unittest, zipfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT.parent
sys.path.insert(0, str(ROOT / "host"))
import p51_validation as V  # noqa: E402
import p51ctl_link as L  # noqa: E402
TOOL = ROOT / "host" / "p51_validation.py"
R2RAW = LAB / "p51-v13/r2-research/evidence/R2-bind-load-rx00-20261220-231839/usb.raw"


def run(*args):
    return subprocess.run([sys.executable, "-W", "ignore", str(TOOL), *args], capture_output=True, text=True,
                          input="", timeout=600)


class Baseline(unittest.TestCase):
    def test_r2_baseline_reproduced_from_raw_capture(self):
        raw = R2RAW.read_bytes()
        sums = (LAB / "p51-v13/r2-research/EVIDENCE_SHA256SUMS").read_text()
        self.assertIn(hashlib.sha256(raw).hexdigest(), sums)                     # the preserved artifact, unchanged
        p = [x for x in L.LineAssembler().feed(raw) if x.startswith("P,") and L.checksum_ok(x)]
        a = V.analyse(p)
        b = V.R2_BASELINE
        self.assertEqual((a["a0_intervals"], a["a0_one_period_late"], a["a0_median_us"]),
                         (b["a0_intervals"], b["a0_one_period_late"], b["a0_median_us"]))
        self.assertEqual((a["service_max_us"], a["late_max_us"]), (b["service_max_us"], b["late_max_us"]))
        self.assertGreaterEqual(a["a0_intervals"], V.CRIT["min_a0_intervals"])    # a 60 s bind load meets the minimum


class Selftest(unittest.TestCase):
    def test_both_stages_pass_and_package_verifies(self):
        with tempfile.TemporaryDirectory() as d:
            r = run("--selftest", "--stage", "all", "--out", d)
            self.assertEqual(r.returncode, 0, r.stdout[-3000:] + r.stderr[-2000:])
            res = {json.loads(p.read_text())["stage"]: json.loads(p.read_text()) for p in Path(d).glob("*/result_*.json")}
            self.assertEqual(sorted(res), ["tfix1", "usbctl1"])
            for s in res.values():
                self.assertEqual(s["verdict"], "PASS"); self.assertIn("SELFTEST", s["provenance"])
            ids = {c["id"]: c["verdict"] for c in res["usbctl1"]["checks"]}
            for k in ("U1", "U2", "U3", "U4", "U4b", "U5", "U5b", "U6"):
                self.assertEqual(ids[k], "PASS", k)
            with zipfile.ZipFile(Path(d) / "P51-validation-evidence.zip") as z:
                lines = [l.split("  ") for l in z.read("SHA256SUMS.txt").decode().splitlines()]
                for h, n in lines:
                    self.assertEqual(hashlib.sha256(z.read(n)).hexdigest(), h, n)
                self.assertTrue(any(n.endswith(".raw") for _, n in lines))

    def test_r2_rate_wraps_fail_tfix1(self):
        with tempfile.TemporaryDirectory() as d:
            r = run("--selftest", "--stage", "tfix1", "--selftest-wraps", "0.054", "--out", d)
            self.assertNotEqual(r.returncode, 0)
            res = json.loads(next(Path(d).glob("tfix1/result_*.json")).read_text())
            t3 = next(c for c in res["checks"] if c["id"] == "T3")
            self.assertEqual(t3["verdict"], "FAIL")
            late, n = map(int, t3["measured"].split("/"))
            self.assertAlmostEqual(late / n, 0.054, delta=0.01)

    def test_image_hash_checked(self):
        with tempfile.TemporaryDirectory() as d:
            img = ROOT / "fw/images/tfix/P51_R2_TFIX1_BENCH_ONLY_HW_UNVALIDATED_AETR.bin"
            r = run("--selftest", "--stage", "tfix1", "--image", str(img), "--out", d)
            self.assertEqual(r.returncode, 0, r.stdout[-2000:])
            wrong = Path(d) / "wrong.bin"; wrong.write_bytes(img.read_bytes()[:-1] + b"\0")
            r = run("--selftest", "--stage", "tfix1", "--image", str(wrong), "--out", str(Path(d) / "w"))
            self.assertNotEqual(r.returncode, 0)

    def test_hardware_stage_all_refused(self):
        r = run("--port", "COM99", "--stage", "all")
        self.assertEqual(r.returncode, 2); self.assertIn("selftest only", r.stderr)


class SupersededImage(unittest.TestCase):
    def test_c1_module_is_refused_before_anything_is_armed(self):
        import io
        t = V.SelftestTransport(); M = t.M; old = M.FW_ID; M.FW_ID = "p51r2c1"          # a module still running c1
        try:
            st = V.Stage("usbctl1", Path(tempfile.mkdtemp()))
            link = L.Link(t, raw_sink=io.BytesIO(), journal=io.StringIO())
            with self.assertRaisesRegex(L.FirmwareSuperseded, "SUPERSEDED FOR HARDWARE"):
                V.stage_usbctl1(link, V.SimOperator(None, t), st)
            self.assertNotIn(" ARM ", link.journal.getvalue())
        finally:
            M.FW_ID = old


class Confirmations(unittest.TestCase):
    def test_missing_confirmation_stops_before_arm(self):
        t = V.SelftestTransport(); op = V.SimOperator(None, t)
        op.yes = lambda q: not q.startswith("Motors")
        st = V.Stage("usbctl1", Path(tempfile.mkdtemp()))
        import io
        link = L.Link(t, raw_sink=io.BytesIO(), journal=io.StringIO())
        V.stage_usbctl1(link, op, st)
        ids = {c["id"]: c["verdict"] for c in st.checks}
        self.assertEqual(ids["U3a"], "FAIL"); self.assertNotIn("U3", ids)
        self.assertNotIn(" ARM ", link.journal.getvalue())


if __name__ == "__main__":
    unittest.main(verbosity=1)
