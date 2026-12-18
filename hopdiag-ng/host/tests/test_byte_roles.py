#!/usr/bin/env python3
"""byte_roles: synthetic cases (seeded) + the real AUTO_SCAN_01 segments 46/47, where a tail byte that is
dominant overall carries episodic variants. The classifier is given no protocol knowledge."""
import os
import random
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.join(HERE, "..", "..")
sys.path[:0] = [os.path.join(REPO, "host", "passive"), os.path.join(REPO, "host", "third_party"),
                os.path.join(REPO, "handoff", "two_motor_toy_aircraft_20261218")]
import byte_roles as BR  # noqa: E402


class Synthetic(unittest.TestCase):
    def test_roles(self):
        rng = random.Random(11)
        fr, t = [], 0
        for k in range(3000):
            t += 5000 * rng.choice((1, 1, 1, 2))
            state = 0x40 if 1200 <= k < 1300 else 0x10           # an episode of 100 frames
            noise = 0x77 if rng.random() < 0.003 else 0x22       # isolated rare values
            fr.append((t, bytes([0xAB, rng.randrange(256), state, noise])))
        r = BR.classify(fr)
        self.assertEqual(r[0]["role"], "constant")
        self.assertEqual(r[1]["role"], "variable")
        self.assertEqual((r[2]["role"], r[2]["variants"]["40"]["kind"]), ("dominant", "episodic"))
        self.assertEqual((r[3]["role"], r[3]["variants"]["77"]["kind"]), ("dominant", "sporadic"))

    def test_state_byte(self):
        fr, t = [], 0
        for k in range(1000):
            t += 5000
            fr.append((t, bytes([0x60 if (k // 250) % 2 == 0 else 0xA0])))   # switch held 1.25 s at a time
        self.assertEqual(BR.classify(fr)[0]["role"], "state")

    def test_gap_breaks_run(self):
        fr = [(i * 5000, b"\x01") for i in range(200)] + [(10**7 + i * 10**6, b"\x02") for i in range(4)]
        r = BR.classify(fr)
        self.assertEqual(r[0]["variants"]["02"]["kind"], "sporadic")   # four frames, one second apart: no run


class RealCorpus(unittest.TestCase):
    def test_auto_scan_tail_variants_are_episodic(self):
        import corpus as cp
        import build_evidence as B
        _, segs = cp.load_corpus(os.path.join(REPO, "tests", "acceptance_corpus", "20261218"))
        fam = []
        for s in segs:
            if s.source == "AUTO_SCAN_01" and s.index in (46, 47):
                for e in s.events:
                    p = e.split()
                    if p[0] != "@raw":
                        continue
                    pt, _, _ = B.find_block(s.config.get("sync"), bytes.fromhex(p[3]))
                    if pt is not None:
                        fam.append((int(p[1]), pt[2:13]))            # family: positions after the header byte
        r = BR.classify(fam)
        roles = {i + 2: v for i, v in r.items()}
        # pt[10] (20 / 1F) and pt[11] (60 / A0): held values, not controls and not constants
        for i, alt in ((10, "1F"), (11, "A0")):
            r = roles[i]
            if r["role"] == "dominant":
                self.assertEqual(r["variants"][alt]["kind"], "episodic")
            else:
                self.assertEqual(r["role"], "state")
                self.assertIn(alt, r["values"])
        self.assertEqual(roles[9]["role"], "constant")
        self.assertEqual(roles[6]["role"], "constant")
        self.assertEqual(roles[5]["role"], "variable")
        print(BR.summary(roles))


if __name__ == "__main__":
    unittest.main(verbosity=1)
