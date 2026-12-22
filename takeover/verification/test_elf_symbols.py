#!/usr/bin/env python3
"""CF-42 (P-14 part B): the emulator reads its symbols from the ELF without a toolchain. The result must be exactly what
`arm-none-eabi-nm -C` gives, for the accepted image and every other stored one.
    NM=<arm-none-eabi-nm> python3 test_elf_symbols.py -v        (NM is needed only for the comparison)"""
import lzma, os, re, subprocess, sys, tempfile, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent; LAB = HERE.parents[1]
sys.path.insert(0, str(HERE))
import usbctl3_emu as E   # noqa: E402
IMG = LAB / "hopdiag-usb-audit/fw/images"
NM = os.environ.get("NM")


def with_nm(elf):
    """What the emulator used before: the first line for each name."""
    sym, every = {}, {}
    for l in subprocess.run([NM, "-C", elf], capture_output=True, text=True, check=True).stdout.splitlines():
        m = re.match(r"([0-9a-f]{8}) (\w) (.*)$", l)
        if m: sym.setdefault(m.group(3), int(m.group(1), 16)); every.setdefault(m.group(3), set()).add(int(m.group(1), 16))
    return sym, every


class Symbols(unittest.TestCase):
    @unittest.skipUnless(NM, "NM is not set: no comparison with nm")
    def test_same_as_nm_on_every_stored_image(self):
        n = 0
        for f in sorted(IMG.rglob("firmware.elf.xz")):
            with self.subTest(image=str(f.parent.relative_to(IMG))), tempfile.TemporaryDirectory() as d:
                elf = Path(d) / "f.elf"; elf.write_bytes(lzma.decompress(f.read_bytes()))
                want, _ = with_nm(str(elf)); got = E.elf_symbols(str(elf)); n += 1
                self.assertEqual(sorted(set(want) ^ set(got)), []); self.assertEqual({k: (want[k], got[k]) for k in want if want[k] != got[k]}, {})
                self.assertGreater(len(got), 500)
        self.assertGreaterEqual(n, 10); print(f"{n} images compared", file=sys.stderr)

    def test_names(self):
        for m, want in {"_ZN9USBSerialcvbEv": "USBSerial::operator bool()", "_ZL6rxHookjPv": "rxHook(unsigned int, void*)",
                        "_ZN13HardwareTimer15attachInterruptEiPFvvE": "HardwareTimer::attachInterrupt(int, void (*)())",
                        "_ZN6p51ctlL14note_effectiveEhPKhS1_hhhhht.constprop.28": "p51ctl::note_effective(unsigned char, unsigned char const*, unsigned char const*, "
                        "unsigned char, unsigned char, unsigned char, unsigned char, unsigned char, unsigned short) [clone .constprop.28]",
                        "_ZN6p51ctlL6revokeENS_3WhyE": "p51ctl::revoke(p51ctl::Why)", "_ZZN6p51ctlL4lineEmE2hx": "p51ctl::line(unsigned long)::hx",
                        "_ZTV9USBSerial": "vtable for USBSerial", "usb_cdcacm_tx.part.1": "usb_cdcacm_tx.part.1", "_Zunknown": "_Zunknown"}.items():
            with self.subTest(m=m): self.assertEqual(E.demangle(m), want)

    def test_runs_without_any_toolchain(self):
        """A board starts and answers with no nm argument and an empty PATH."""
        with tempfile.TemporaryDirectory() as d:
            elf = Path(d) / "f.elf"; elf.write_bytes(lzma.decompress((IMG / "milestone-e-e3/firmware.elf.xz").read_bytes()))
            code = f"import sys; sys.path.insert(0, {str(HERE)!r}); import usbctl3_emu as E; r = E.Radio(E.Board({str(elf)!r})); print(r.send('1 HELLO abc')[-1])"
            env = {k: v for k, v in os.environ.items() if k != "NM"}; env["PATH"] = d
            r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env); self.assertIn("SESSION;hn=abc,fw=p51r2e3", r.stdout, r.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=1)
