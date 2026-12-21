#!/usr/bin/env python3
"""Static guard for the invariant behind the c2 IV-F001 correction.

Claim: in serial mode, every radio-side protocol-restart request is raised AND consumed inside ONE Update_All() call,
so a CHANGE_PROTOCOL_FLAG still pending when p51_service() runs was raised by the USB control glue. The glue relies
on this to withdraw its own pending restart without a snapshot heuristic.

This test fails if the source tree drifts from that structure:
  1. CHANGE_PROTOCOL_FLAG_on appears only in update_serial_data(), in Update_All() (BIND_CH) and in the P51 glue;
  2. update_serial_data() is called only from Update_All(), protocol_init() only from Update_All() and setup();
  3. in Update_All(), between update_serial_data() and the consumption `if(IS_CHANGE_PROTOCOL_FLAG_on) protocol_init`,
     there is no `return`.
    python3 takeover/verification/test_restart_invariant.py"""
import re
import unittest
from pathlib import Path

LAB = Path(__file__).resolve().parents[2]
TREES = [LAB / "hopdiag-usb-audit/fw/control-src/Multiprotocol"]


def functions(src):
    """Map top-level function name -> (start, end) offsets, by brace matching from each definition."""
    out = {}
    for m in re.finditer(r"(?m)^[A-Za-z_][\w \*&:<>,]*?\b(\w+)\s*\([^;{}]*?\)\s*(?:const\s*)?\{", src):
        name, i, depth = m.group(1), m.end() - 1, 0
        for j in range(i, len(src)):
            if src[j] == "{": depth += 1
            elif src[j] == "}":
                depth -= 1
                if depth == 0:
                    out.setdefault(name, (m.start(), j)); break
    return out


def strip_comments(s):
    """Single pass: blank out // and /* */ comments, never inside string or char literals; keep offsets and newlines.
    (Removing block comments first is wrong: a '//' line containing '/*' would erase real code.)"""
    out = list(s); i, n = 0, len(s); state = None
    while i < n:
        c = s[i]; d = s[i:i + 2]
        if state is None:
            if d == "//": state = "line"; out[i] = out[i + 1] = " "; i += 2; continue
            if d == "/*": state = "block"; out[i] = out[i + 1] = " "; i += 2; continue
            if c in "\"'": state = c
        elif state == "line":
            if c == "\n": state = None
            else: out[i] = " "
        elif state == "block":
            if d == "*/": out[i] = out[i + 1] = " "; state = None; i += 2; continue
            if c != "\n": out[i] = " "
        else:                                           # inside a string or char literal
            if c == "\\": i += 2; continue
            if c == state or c == "\n": state = None
        i += 1
    return "".join(out)


def owner(funcs, pos):
    best = None
    for n, (a, b) in funcs.items():
        if a <= pos <= b and (best is None or a > funcs[best][0]):
            best = n
    return best


class RestartInvariant(unittest.TestCase):
    def test_tree(self):
        for tree in TREES:
            with self.subTest(str(tree.relative_to(LAB))):
                sites, calls_usd, calls_pi = [], [], []
                for f in sorted(tree.glob("*.ino")):
                    src = strip_comments(f.read_text(errors="replace")); fn = functions(src)
                    for m in re.finditer(r"CHANGE_PROTOCOL_FLAG_on\s*;", src):
                        sites.append((f.name, owner(fn, m.start())))
                    for m in re.finditer(r"\bupdate_serial_data\s*\(\s*\)\s*;", src):
                        calls_usd.append((f.name, owner(fn, m.start())))
                    for m in re.finditer(r"\bprotocol_init\s*\(\s*\)\s*;", src):
                        calls_pi.append((f.name, owner(fn, m.start())))
                    if f.name == "Multiprotocol.ino":
                        a, b = fn["Update_All"]; body = src[a:b]
                        i = body.index("update_serial_data()"); k = body.index("IS_CHANGE_PROTOCOL_FLAG_on")
                        self.assertNotIn("return", body[i:k], "early return between update_serial_data and consumption")
                        self.assertRegex(body[k:], r"^IS_CHANGE_PROTOCOL_FLAG_on\s*\)\s*\{[^}]*protocol_init\(\)")
                allowed = {("Multiprotocol.ino", "update_serial_data"), ("Multiprotocol.ino", "Update_All"),
                           ("SGF22_nrf24l01.ino", "p51_ctl_service")}
                self.assertTrue(sites)
                for s in sites:
                    self.assertIsNotNone(s[1], f"restart-raising site outside any recognised function in {s[0]}")
                    self.assertIn(s, allowed, f"new restart-raising site {s}: re-examine the IV-F001 withdrawal")
                self.assertEqual({c for c in calls_usd}, {("Multiprotocol.ino", "Update_All")})
                self.assertLessEqual({c[1] for c in calls_pi}, {"Update_All", "setup"})


if __name__ == "__main__":
    unittest.main(verbosity=1)
