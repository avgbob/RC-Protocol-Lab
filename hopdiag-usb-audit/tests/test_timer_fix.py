#!/usr/bin/env python3
"""TFIX1 (P51_TIMER_FIX) regression tests on COMPILED code: the linked loop() of R2 and of the TFIX1 image run in the
Unicorn emulator against a TIMER2 model (tools/emu_scheduler.py), plus an instruction-sequence inspection.
Offline. Nothing here is hardware validation.
    python3 test_timer_fix.py --board <STM32F1/1.3.1> --gcc <xpack bin> [--results <dir>]"""
import argparse, json, re, subprocess, sys, tempfile, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent; ROOT = HERE.parent
A = None; OUT = None; S = None


def setUpModule():
    global OUT, S
    OUT = Path(tempfile.mkdtemp())
    subprocess.run([sys.executable, str(ROOT / "fw/build_variants.py"), "--board", A.board, "--gcc", A.gcc, "--out", str(OUT),
                    "--only", "r2", "tfix-off", "tfix"], check=True, capture_output=True)
    subprocess.run([sys.executable, str(ROOT / "tools/emu_scheduler.py"), "--elf", f"r2={OUT}/r2/firmware.elf", "--elf",
                    f"tfix={OUT}/tfix/firmware.elf", "--nm", str(Path(A.gcc) / "arm-none-eabi-nm"), "--out", str(OUT / "sched.json")],
                   check=True, capture_output=True)
    S = json.loads((OUT / "sched.json").read_text())
    if A.results:
        (Path(A.results) / "timer_fix_scheduler.json").write_text((OUT / "sched.json").read_text())
        (Path(A.results) / "timer_fix_variants.json").write_text((OUT / "variants.json").read_text())


def loop_text(name):
    gcc = Path(A.gcc); elf = OUT / name / "firmware.elf"
    a = [l for l in subprocess.run([str(gcc / "arm-none-eabi-nm"), str(elf)], capture_output=True, text=True).stdout.splitlines() if l.endswith(" T loop")][0].split()[0]
    d = subprocess.run([str(gcc / "arm-none-eabi-objdump"), "-d", "--no-show-raw-insn", f"--start-address=0x{a}",
                        f"--stop-address={int(a, 16) + 0x120:#x}", str(elf)], capture_output=True, text=True).stdout
    return [re.sub(r"\s*;.*$", "", l.split("\t", 1)[1]).strip() for l in d.splitlines() if re.match(r"\s+[0-9a-f]+:\t", l)]


class Builds(unittest.TestCase):
    def test_separate_and_compiled_out_identical(self):
        v = {r["variant"]: r for r in json.loads((OUT / "variants.json").read_text())}
        self.assertEqual(v["tfix-off"]["sha256"], v["r2"]["sha256"])
        self.assertNotEqual(v["tfix"]["sha256"], v["r2"]["sha256"])

    def test_no_control_code_in_tfix(self):
        nm = subprocess.run([str(Path(A.gcc) / "arm-none-eabi-nm"), "-C", str(OUT / "tfix/firmware.elf")], capture_output=True, text=True).stdout
        self.assertNotIn("p51ctl", nm)


class Instructions(unittest.TestCase):
    def test_vulnerable_order_removed(self):
        r2, tf = "\n".join(loop_text("r2")), "\n".join(loop_text("tfix"))
        vuln = re.compile(r"str\tr\d+, \[r(\d+), #52\]\nmovw\tr\d+, #7773\nstr\tr\d+, \[r\1, #16\]")
        self.assertRegex(r2, vuln)
        self.assertNotRegex(tf, vuln)
        # TFIX1: SR cleared, then CCR1 written, then CNT read
        self.assertRegex(tf, r"movw\tr(\d+), #7773\nstr\tr\1, \[r(\d+), #16\]\nldr\tr\d+, \[r\2, #52\]\n(?:.*\n){0,2}?str\tr\d+, \[r\2, #52\]")


class Emulated(unittest.TestCase):
    def test_compare_event_between_update_and_clear(self):
        self.assertGreater(S["r2"]["race_sweep"]["lost"], 0)        # the R2 machine code loses the compare
        self.assertEqual(S["tfix"]["race_sweep"]["lost"], 0)

    def test_zero_difference(self):
        self.assertGreater(S["r2"]["zero_diff"]["cases"], 0)
        self.assertGreater(S["r2"]["zero_diff"]["lost"], 0)
        self.assertEqual(S["tfix"]["zero_diff"]["lost"], 0)

    def test_wraparound(self):
        self.assertEqual(S["tfix"]["wraparound"]["lost"], 0); self.assertGreater(S["tfix"]["wraparound"]["cases"], 100)

    def test_late_callback_recovery(self):
        for v in ("r2", "tfix"):
            self.assertEqual(S[v]["late_recovery"]["lost"], []); self.assertTrue(S[v]["late_recovery"]["deadline_phase_kept"])
        self.assertEqual(S["r2"]["late_recovery"]["intervals"], S["tfix"]["late_recovery"]["intervals"])

    def test_interrupt_timing(self):
        self.assertEqual(S["tfix"]["interrupt_injection"]["lost"], 0); self.assertGreater(S["tfix"]["interrupt_injection"]["cases"], 1000)

    def test_normal_scheduling_equivalence(self):
        self.assertEqual(S["r2"]["normal"]["starts"], S["tfix"]["normal"]["starts"])
        self.assertEqual(S["tfix"]["normal"]["intervals"], [7000])


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--board", required=True); ap.add_argument("--gcc", required=True)
    ap.add_argument("--results", default=None)
    A, rest = ap.parse_known_args()
    unittest.main(argv=[sys.argv[0]] + rest, verbosity=1)
