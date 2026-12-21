#!/usr/bin/env python3
"""The pure-Python model (tools/p51ctl_model.py) replays the shared fixtures fw_vectors.json, which were generated
from the firmware core. A GUI adapter or simulator should run the same fixtures.   python3 test_model_fixtures.py"""
import json, sys, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "tools"))
import p51ctl_model as M  # noqa: E402


def replay(fx):
    m = M.Module(); m.option = fx["option"]; m.edgetx = fx["edgetx_preset"]; got = []
    for s in fx["steps"]:
        if "protocol_init" in s:
            got.append({"protocol_init": m.protocol_init()}); continue
        m.now = s["t_ms"]; m.feed(s["in"] + "\n")
        out = "".join(m.service() for _ in range(4)).strip()
        got.append({"t_ms": s["t_ms"], "in": s["in"], "out": out.split("\n")})
    return got


class Fixtures(unittest.TestCase):
    def test_replay(self):
        fx = json.loads((HERE / "fw_vectors.json").read_text())
        self.assertEqual(replay(fx), fx["steps"])

    def test_hash_table(self):
        known = {0: "fb75353a", 4: "8ac7be0a"}
        for i, h in known.items():
            self.assertEqual(f"{M.cfg_hash(i):08x}", h)


if __name__ == "__main__":
    unittest.main(verbosity=1)
