#!/usr/bin/env python3
"""G-9: the final e1 (fw=p51r2e3, accepted) is the default image and the link's image.

A record for p51r2e3 opens over the emulated module; a record for another image or another fw= is still refused.
The development builds stay selectable by name. Emulated module behind a virtual port only.
    NM=arm-none-eabi-nm python3 test_final_image.py"""
import sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_module_link_gate import Bench, H, W   # noqa: E402

FINAL_BIN = "22e04745d1647f73c186cbda8ecd6a1efb98f66b64516ce9b9c463ad868cecd0"
FINAL_ELF = "79ba372af542b6e259568263d057104124fd260e685e5befd8601b9f3e8cfdb3"


class FinalImage(unittest.TestCase):
    def test_default_image_is_the_final_e1(self):
        _, img = W.load_image(None)
        self.assertEqual((img["name"], img["binary_sha256"], img["elf_sha256"]), ("e3", FINAL_BIN, FINAL_ELF))
        b = Bench(); r = b.call("POST", "session/open", {"mode": "emulated"})
        self.assertEqual((r["ok"], r["capabilities"]["instrument"]["fw"], r["image"]["binary_sha256"]), (True, "p51r2e3", FINAL_BIN))

    def test_a_record_for_the_final_e1_opens_the_link(self):
        b = Bench(fw="p51r2e3", image=FINAL_BIN)
        r = b.call("POST", "session/open", {"mode": "serial", "port": "virtual"})
        self.assertTrue(r["ok"], r.get("error")); self.assertEqual((r["mode"], r["hardware"]), ("serial-virtual", False))
        self.assertEqual((r["capabilities"]["instrument"]["fw"], r["image"]["binary_sha256"]), ("p51r2e3", FINAL_BIN))
        self.assertTrue(H._WB["impl"].s["m"].link_state()["nonce_verified"])

    def test_a_record_for_another_image_is_refused(self):
        _, e2 = W.load_image("e2")
        b = Bench(fw="p51r2e2", image=e2["binary_sha256"])
        r = b.call("POST", "session/open", {"mode": "serial", "port": "virtual"})
        self.assertEqual((r["ok"], r["error"]["code"], r["error"]["rule"]), (False, "FW_MISMATCH", "image"))

    def test_a_record_for_another_fw_is_refused(self):
        b = Bench(fw="p51r2e2", image=FINAL_BIN)
        r = b.call("POST", "session/open", {"mode": "serial", "port": "virtual"})
        self.assertEqual((r["ok"], r["error"]["code"], r["error"]["rule"]), (False, "FW_MISMATCH", "fw"))

    def test_development_builds_stay_selectable_by_name(self):
        for name, fw in (("e1", "p51r2e1"), ("e2", "p51r2e2")):
            b = Bench(); r = b.call("POST", "session/open", {"mode": "emulated", "image": name})
            self.assertEqual((r["ok"], r["capabilities"]["instrument"]["fw"]), (True, fw))


if __name__ == "__main__":
    unittest.main()
