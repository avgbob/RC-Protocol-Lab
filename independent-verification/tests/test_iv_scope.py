#!/usr/bin/env python3
"""IV-F002 scope sweep on a compiled image: for every protocol in the image's table (plus unknown ids), every
sub-protocol 0-7 and option values {0,1,2,3,127,255}, a full authorisation attempt (HELLO, ARM, SET, VALIDATE,
APPLY) and a passive idle period. Only SGF22/F35 with option 2 may reach APPLIED; nothing else may ever raise the
protocol-restart flag.   python3 test_iv_scope.py --elf <firmware.elf(.xz)> [--expect-defect]"""
import argparse, itertools, sys, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE.parent / "tools"))
from iv_ctl_emu import Fw, frame   # noqa: E402
from iv_spec_model import cfg      # noqa: E402
ap = argparse.ArgumentParser(); ap.add_argument("--elf", required=True); ap.add_argument("--expect-defect", action="store_true")
A, REST = ap.parse_known_args()
PROTOCOLS = [14, 30, 63, 97, 0, 1, 255]          # table: Bayang 14, Walkera 30, XN297DP 63, SGF22 97; plus absent ids


def attempt(proto, sub, opt):
    f = Fw(A.elf); f.w8("protocol", proto); f.w8("sub_protocol", sub); f.option(opt)
    for _ in range(5): f.service(1)                     # passive period
    passive_flag = f.restart_pending()
    codes = []
    for i, b in enumerate(["HELLO", "ARM n 60 PMRF", "SET preset RX04", "VALIDATE", f"APPLY {cfg(4)}"], 1):
        f.send(frame(f"{i} {b}")); f.service(3); codes += [r["code"] for r in f.replies() if r["seq"] == i]
    return passive_flag, codes, f.restart_pending()


class Scope(unittest.TestCase):
    def test_sweep(self):
        bad = []
        for proto, sub, opt in itertools.product(PROTOCOLS, range(8), (0, 1, 2, 3, 127, 255)):
            pf, codes, flag = attempt(proto, sub, opt)
            allowed = proto == 97 and sub == 5 and opt == 2
            if pf: bad.append((proto, sub, opt, "passive restart"))
            if allowed and (codes[-1] != "APPLIED_RX04" or not flag): bad.append((proto, sub, opt, "in scope but not applied", codes))
            if not allowed and (flag or "APPLIED_RX04" in codes): bad.append((proto, sub, opt, "out of scope effect", codes))
        if A.expect_defect: self.assertTrue(any(b[3] == "out of scope effect" for b in bad), "defect expected on the original image")
        else: self.assertEqual(bad, [])
        print(f"\n{len(PROTOCOLS) * 8 * 6} combinations; problems: {len(bad)}")


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]] + REST, verbosity=1)
