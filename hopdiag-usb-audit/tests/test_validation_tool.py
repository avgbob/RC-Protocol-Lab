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


class TimingStages(unittest.TestCase):
    """Instrumented timing stages (TIMING_INSTRUMENTATION.md): self-test passes, lost compares are caught on TFIX1-TI,
    the detector must agree with the A0-interval method on R2-TI, and every launcher/tool/image hash agrees."""

    def test_all_timing_stages_pass_selftest(self):
        with tempfile.TemporaryDirectory() as d:
            r = run("--selftest", "--stage", "timing-all", "--out", d)
            self.assertEqual(r.returncode, 0, r.stdout[-2000:])
            for s in V.TI_STAGES:
                res = json.loads(next(Path(d).glob(f"{s}/result_*.json")).read_text())
                self.assertEqual(res["verdict"], "PASS", s)

    def test_lost_compares_fail_tfix1_ti_and_are_counted_on_r2_ti(self):
        with tempfile.TemporaryDirectory() as d:
            r = run("--selftest", "--stage", "ti-tfix1", "--selftest-wraps", "0.054", "--out", d)
            self.assertNotEqual(r.returncode, 0)
            res = json.loads(next(Path(d).glob("ti-tfix1/result_*.json")).read_text())
            self.assertEqual(next(c for c in res["checks"] if c["id"] == "M8")["verdict"], "FAIL")
        with tempfile.TemporaryDirectory() as d:
            r = run("--selftest", "--stage", "ti-r2", "--selftest-wraps", "0.054", "--out", d)
            self.assertEqual(r.returncode, 0, r.stdout[-2000:])
            res = json.loads(next(Path(d).glob("ti-r2/result_*.json")).read_text())
            self.assertGreater(res["data"]["ti_load"]["long_gaps"], 100)

    def test_analyser_on_handwritten_records(self):
        """ti_analyse on hand-written records: windows, cycles to us, signed margin ticks to us."""
        lines = []
        for k in range(3):
            lines += [f"P,{10*k},{1000000*k},LOG_TIMING,230,400,40,", f"P,{10*k+1},{1000000*k},TI_SVC,16600,16000,100,",
                      f"P,{10*k+2},{1000000*k},TI_MARGIN,2400,0,0,", f"P,{10*k+3},{1000000*k},TI_ISR,0,0,0,",
                      f"P,{10*k+4},{1000000*k},TI_CB,0,1145520,0,00000000", f"P,{10*k+5},{1000000*k},TI_INFO,1,72000000,1,"]
        a = V.ti_analyse(lines)
        self.assertEqual(a["windows"], 3); self.assertEqual(a["long_gaps"], 0)
        self.assertAlmostEqual(a["svc_wall_max_us"], 230.56, places=1); self.assertEqual(a["margin_min_us"], 1200)
        # paired probe cost: LOG_TIMING 230 us vs DWT 230.56 us -> -0.56 us, inside the M11 bounds; a 10 us gap is not
        self.assertAlmostEqual(a["dist"]["probe_paired_us"]["p50"], -0.56, places=1)
        lo, hi = V.PAIRED_MEDIAN_US
        self.assertTrue(lo <= a["dist"]["probe_paired_us"]["p50"] <= hi); self.assertFalse(lo <= 10 <= hi)

    def test_launcher_package_and_tool_hashes_agree(self):
        import re
        ps1 = (ROOT / "host/Run-Validation.ps1").read_text()
        rows = dict((m[0].lower(), (m[1], m[2], int(m[3]))) for m in
                    re.findall(r'"([A-Z0-9-]+)"\s*=\s*@\{ File = "([^"]+)";\s*Sha = "([0-9a-f]{64})"; Bytes = (\d+) \}', ps1))
        self.assertEqual(set(rows), set(V.IMAGES))
        for stage, (name, sha, size) in V.IMAGES.items():
            self.assertEqual(rows[stage], (name, sha, size), stage)
        for s, d in (("c3x", "ctl3x-r5"), ("ti-c3x", "ctl3x-r5-ti")):
            name, sha, size = V.IMAGES[s]; f = ROOT / "fw/images/experimental" / d / name
            self.assertEqual((hashlib.sha256(f.read_bytes()).hexdigest(), f.stat().st_size), (sha, size), s)
        vj = json.loads((ROOT / "fw/images/timing/variants.json").read_text())
        by = {r["binary"]: r for r in vj}
        for s in V.TI_STAGES:
            name, sha, size = V.IMAGES[s]
            self.assertEqual((by[name]["sha256"], by[name]["bytes"]), (sha, size), s)
        self.assertIn("ValidateSet(\"USBCTL1\", \"TFIX1\", \"TI-R2\", \"TI-TFIX1\", \"TI-USBCTL2\", \"TI-USBCTL2-LOAD\", \"C3X\", \"TI-C3X\", \"TI-C3X-LOAD\")", ps1)


class GatedLoadAndOverhead(unittest.TestCase):
    """TI-USBCTL2-LOAD runs only with a separate reviewer's ACCEPT for USBCTL2; overhead is validated across stages."""

    def test_gate(self):
        with tempfile.TemporaryDirectory() as d:
            r = run("--selftest", "--stage", "ti-usbctl2-load", "--out", d)
            self.assertEqual(r.returncode, 2); self.assertIn("accepted-review", r.stderr)
            for text in ("Verdict: REJECT 5a45c491a0625758fe6d90bb1d2376467b9f3ccd165b13ab07f3c938686066e2",
                         "Verdict: ACCEPT 510b8ec18043cf885cc2b214fd402e7f6e239dc70f053851b131fee122d1d1cc"):
                f = Path(d) / "v.md"; f.write_text(text)
                r = run("--selftest", "--stage", "ti-usbctl2-load", "--accepted-review", str(f), "--out", d)
                self.assertEqual(r.returncode, 2, text)
            f.write_text("Verdict: ACCEPT USBCTL2 5a45c491a0625758fe6d90bb1d2376467b9f3ccd165b13ab07f3c938686066e2")
            r = run("--selftest", "--stage", "ti-usbctl2-load", "--accepted-review", str(f), "--out", d)
            self.assertEqual(r.returncode, 0, r.stdout[-1500:])

    def test_c3x_stages_gated_and_pass_selftest(self):
        with tempfile.TemporaryDirectory() as d:
            r = run("--selftest", "--stage", "c3x", "--out", d)
            self.assertEqual(r.returncode, 2)
            f = Path(d) / "v.md"; f.write_text("Verdict: ACCEPT USBCTL2 5a45c491a0625758fe6d90bb1d2376467b9f3ccd165b13ab07f3c938686066e2")
            self.assertEqual(run("--selftest", "--stage", "c3x", "--accepted-review", str(f), "--out", d).returncode, 2,
                             "a USBCTL2 verdict does not open the c3x stages")
            f.write_text("Verdict: ACCEPT c3x r5 " + V.C3X_SHA)
            for s in ("c3x", "ti-c3x", "ti-c3x-load"):
                r = run("--selftest", "--stage", s, "--accepted-review", str(f), "--out", d)
                self.assertEqual(r.returncode, 0, (s, r.stdout[-1500:]))
            res = json.loads(sorted((Path(d) / "c3x").glob("result_*.json"))[-1].read_text())
            ids = {c["id"]: c["verdict"] for c in res["checks"]}
            self.assertEqual((ids.get("R1"), ids.get("R2")), ("PASS", "PASS"))

    def test_overhead_pass_and_fail(self):
        with tempfile.TemporaryDirectory() as d:
            for s in ("tfix1", "ti-tfix1"):
                run("--selftest", "--stage", s, "--out", d)
            rows = json.loads((Path(d) / "overhead_validation.json").read_text())
            row = next(r for r in rows if r["pair"] == ["tfix1", "ti-tfix1"])
            self.assertEqual(row["verdict"], "PASS"); self.assertEqual(row["delta_median_us"], 0)
            # an instrumented build 20 us slower per window fails the gross-overhead guard
            f = sorted((Path(d) / "ti-tfix1").glob("result_*.json"))[-1]
            res = json.loads(f.read_text()); res["data"]["load"]["service_max_series"] = [x + 20 for x in res["data"]["load"]["service_max_series"]]
            f.write_text(json.dumps(res))
            rows = V.overhead_validation(Path(d))
            self.assertEqual(next(r for r in rows if r["pair"] == ["tfix1", "ti-tfix1"])["verdict"], "FAIL")


class SupersededImage(unittest.TestCase):
    def test_c1_module_is_refused_before_anything_is_armed(self):
        import io
        t = V.SelftestTransport(); M = t.M; old = M.FW_ID; M.FW_ID = "p51r2c1"          # a module still running c1
        try:
            st = V.Stage("usbctl1", Path(tempfile.mkdtemp()))
            link = L.Link(t, raw_sink=io.BytesIO(), journal=io.StringIO(), legacy_fw=L.ACCEPTED_FW, arm_without_nonce=True)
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
        link = L.Link(t, raw_sink=io.BytesIO(), journal=io.StringIO(), legacy_fw=L.ACCEPTED_FW, arm_without_nonce=True)
        V.stage_usbctl1(link, op, st)
        ids = {c["id"]: c["verdict"] for c in st.checks}
        self.assertEqual(ids["U3a"], "FAIL"); self.assertNotIn("U3", ids)
        self.assertNotIn(" ARM ", link.journal.getvalue())


if __name__ == "__main__":
    unittest.main(verbosity=1)
