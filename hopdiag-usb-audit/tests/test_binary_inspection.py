#!/usr/bin/env python3
"""Checks on the compiled images (historical HOPDIAG, V11REF, R2). Regenerates the inspection, then asserts the findings.

    python3 test_binary_inspection.py --gcc <xpack gcc bin dir>
"""
import argparse, json, subprocess, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
A = None
R = None


def setUpModule():
    global R
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "b.json"
        subprocess.run([sys.executable, str(HERE.parent / "tools" / "inspect_binaries.py"), "--gcc", A.gcc, "--out", str(out)], check=True, capture_output=True)
        R = {r["name"]: r for r in json.loads(out.read_text())}


class Binaries(unittest.TestCase):
    def test_all_images_present(self):
        self.assertEqual(len(R), 14)

    def test_scheduler_race_sequence_in_every_image(self):
        for n, r in R.items():
            self.assertTrue(r["scheduler_loop"]["ccr1_store_sr_clear_ccr1_cnt_read"], n)

    def test_usb_control_only_in_32_and_later_usb_images(self):
        want = {"HOPDIAG32_USB", "HOPDIAG33_USB", "HOPDIAG34_USB", "HOPDIAG341_USB"}
        have = {n for n, r in R.items() if all(r["usb_control_strings_present"].values())}
        self.assertEqual(have, want)
        for n, r in R.items():
            if n not in want:
                self.assertFalse(any(r["usb_control_strings_present"].values()), n)

    def test_undefined_symbols_only_unused_irq_vectors(self):
        for n, r in R.items():
            self.assertTrue(all(s.startswith("__irq_") for s in r["undefined_symbols_in_linked_elf"]), n)

    def test_sgf22_option_type(self):
        for n, r in R.items():
            sg = [e for e in r["protocol_table"] if e["name"] == "SGF22"]
            self.assertEqual(len(sg), 1, n)
            self.assertEqual(sg[0]["optionName"], "OPTION_OPTION" if n == "R2" else "OPTION_NONE", n)

    def test_r2_unchanged(self):
        self.assertEqual(R["R2"]["sha256"], "e41004b8e0a93db663ab6face0e4a4c754fa98b18d29dbd6f3e4f7fd675652e4")
        self.assertEqual(R["HOPDIAG341_USB"]["sha256"], "b543dba4876fd94242b6e352382b05190e8aac538d8483d682d399a6b4441a19")

    def test_r2_preset_table_matches_source(self):
        import re
        lab = HERE.parents[1]
        src = (lab / "p51-v13/buildsrc/Multiprotocol/SGF22_nrf24l01.ino").read_text(encoding="latin-1")
        rows = re.findall(r"\{(0x[0-9A-Fa-f]{2}), (0x[0-9A-Fa-f]{2}),\s*(\d+), (true|false),\s*(true|false),\s*(true|false),\s*(true|false)\s*\}", src)
        want = b"".join(bytes([int(r[0], 16), int(r[1], 16), int(r[2])] + [1 if x == "true" else 0 for x in r[3:]]) for r in rows)
        nm = subprocess.run([str(Path(A.gcc) / "arm-none-eabi-nm"), "-S", str(lab / "p51-v13/consolidated-build-r2/firmware.elf")], capture_output=True, text=True).stdout
        a, sz = [(int(l.split()[0], 16), int(l.split()[1], 16)) for l in nm.splitlines() if "p51_configs" in l][0]
        img = (lab / "p51-v13/consolidated-build-r2/P51_BENCH_CONSOLIDATED_R2_UNVALIDATED_AETR.bin").read_bytes()
        self.assertEqual(len(rows), 10)
        self.assertEqual(img[a - 0x08002000:a - 0x08002000 + sz], want)

    def test_flash_headroom_positive(self):
        for n, r in R.items():
            self.assertGreater(r["flash_headroom_bytes"], 0, n)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--gcc", required=True)
    A, rest = ap.parse_known_args()
    unittest.main(argv=[sys.argv[0]] + rest, verbosity=2)
