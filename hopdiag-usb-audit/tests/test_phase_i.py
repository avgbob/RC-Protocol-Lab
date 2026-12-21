#!/usr/bin/env python3
"""Phase I differential cases on COMPILED firmware. Builds the variants with the pinned recipe, then:
  B/C  r2 and ctl-off byte-identical; ctl-on differs from R2 only in SGF22_init() and p51_service() (layout-normalised
       function comparison of the linked ELFs; RF callback, scheduler loop and radio drivers identical)
  C/D/E the compiled p51_service() executed in the Unicorn emulator: output integrity, replies equal to the Python
       model, watchdog, bounded instruction counts.
Offline only. Instruction counts are exact for the emulated paths; time is an estimate.
    python3 test_phase_i.py --board <STM32F1/1.3.1> --gcc <xpack bin>"""
import argparse, json, subprocess, sys, tempfile, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent; ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "tools"))
A = None; OUT = None; EMU = None; DIFF = None
R2 = "e41004b8e0a93db663ab6face0e4a4c754fa98b18d29dbd6f3e4f7fd675652e4"
INSTR_LIMIT = 20000          # per service call; ~280-560 us estimated at 72 MHz, inside the 1.5 ms guard


def setUpModule():
    global OUT, EMU, DIFF
    OUT = Path(tempfile.mkdtemp())
    subprocess.run([sys.executable, str(ROOT / "fw/build_variants.py"), "--board", A.board, "--gcc", A.gcc, "--out", str(OUT),
                    "--only", "r2", "ctl-off", "ctl-on"], check=True, capture_output=True)
    nm = str(Path(A.gcc) / "arm-none-eabi-nm")
    subprocess.run([sys.executable, str(ROOT / "tools/emu_service.py"), "--elf", f"r2={OUT}/r2/firmware.elf", "--elf",
                    f"ctl={OUT}/ctl-on/firmware.elf", "--nm", nm, "--out", str(OUT / "emu.json")], check=True, capture_output=True)
    subprocess.run([sys.executable, str(ROOT / "tools/elf_fndiff.py"), "--a", f"{OUT}/r2/firmware.elf", "--b", f"{OUT}/ctl-on/firmware.elf",
                    "--gcc", A.gcc, "--out", str(OUT / "fndiff.json")], check=True, capture_output=True)
    EMU = json.loads((OUT / "emu.json").read_text()); DIFF = json.loads((OUT / "fndiff.json").read_text())
    if A.results:
        for f in ("emu.json", "fndiff.json", "variants.json"):
            (Path(A.results) / f"phase_i_{f}").write_text((OUT / f).read_text())


class CaseC_Static(unittest.TestCase):
    def test_compiled_out_identical(self):
        v = {r["variant"]: r for r in json.loads((OUT / "variants.json").read_text())}
        self.assertEqual(v["r2"]["sha256"], R2); self.assertEqual(v["ctl-off"]["sha256"], R2)
        self.assertLess(v["ctl-on"]["bytes"], 120808)

    def test_only_init_and_service_changed(self):
        self.assertEqual(DIFF["only_a"], [])
        self.assertEqual(DIFF["changed"], ["SGF22_init()", "p51_service()"])
        self.assertTrue(all(DIFF["data_tables_equal"].values()))
        for f in ("SGF22_callback()", "loop"):
            self.assertNotIn(f, DIFF["changed"] + DIFF["only_b"])

    def test_added_functions_are_control_and_libc(self):
        for n in DIFF["only_b"]:
            self.assertTrue(n.startswith("p51ctl::") or n.startswith("p51ctl_") or n in ("strchr", "strcmp", "strcpy", "strrchr", "strtok", "__strtok_r"), n)


class CaseCDE_Executed(unittest.TestCase):
    def test_integrity_everywhere(self):
        for v in ("r2", "ctl"):
            for k in ("log_drain_63", "partial_and_backpressure"):
                self.assertEqual(EMU[v][k]["integrity"]["n_bad"], 0, (v, k))
        for k in ("commands", "interleave_backlog"):
            self.assertEqual(EMU["ctl"][k]["integrity"]["n_bad"], 0, k)
        self.assertEqual(EMU["ctl"]["interleave_backlog"]["z_lines"], 5)

    def test_logger_output_unchanged_by_control(self):
        for k in ("log_drain_63",):
            self.assertEqual(EMU["r2"][k]["usb_bytes"], EMU["ctl"][k]["usb_bytes"])
            self.assertEqual(EMU["r2"][k]["service_calls"], EMU["ctl"][k]["service_calls"])

    def test_bounded_cost(self):
        for v in ("r2", "ctl"):
            for k, r in EMU[v].items():
                if isinstance(r, dict) and "max" in r: self.assertLess(r["max"]["instructions"], INSTR_LIMIT, (v, k))
        for c in EMU["ctl"]["commands"]["per_command"]:
            self.assertLess(c["service_max"]["instructions"], INSTR_LIMIT, c["cmd"])

    def test_compiled_replies_equal_model(self):
        import re, p51ctl_model as M
        m = M.Module(); m.active = M.NOSEL; m.epoch = 0; m.option = 2
        got = [l for l in EMU["ctl"]["commands"]["replies"]]
        script = ["1 HELLO", "2 CAPS", "3 ARM n1 60 PMRF", "4 SET preset RX04", "5 VALIDATE", None, "7 STATUS", "8 STOP", "9 STATUS"]
        exp = []
        for i, b in enumerate(script):
            if b is None: b = "6 APPLY " + re.search(r"PENDING_RX04_([0-9a-f]{8})", "".join(exp)).group(1)
            m.now = 3000 + i * 100; m.feed(M.frame(b) + "\n")
            exp.append("".join(m.service() for _ in range(6)))
        self.assertEqual(got, [l for l in "".join(exp).split("\n") if l])

    def test_watchdog_on_compiled_code(self):
        self.assertEqual(EMU["ctl"]["link_watchdog"], {"armed_before": 1, "armed_after": 0})

    def test_option1_cost_and_silence(self):
        self.assertEqual(EMU["ctl"]["idle_option1"]["usb_bytes"], 0)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--board", required=True); ap.add_argument("--gcc", required=True)
    ap.add_argument("--results", default=None)
    A, rest = ap.parse_known_args()
    unittest.main(argv=[sys.argv[0]] + rest, verbosity=1)
