#!/usr/bin/env python3
"""BR-1: the operator's transmitter configuration is recorded with the Collection (operator-declared) and every new
session keeps an immutable copy.   python3 hopdiag-ng/host/tests/test_transmitter_evidence.py"""
import json, os, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
from hdcoll import store as S  # noqa: E402

GOOD = {"profile": "frsky-qx7", "mode": 2, "channelOrder": "AETR", "module": "IRX4 Plus",
        "custom": {"throttle": {"stick": "left", "axis": "y"}}}


class Transmitter(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(); self.st = S.Store(self.root)
        self.c = self.st.create("tx test", "", [["throttle", "oneway"]])

    def test_recorded_and_snapshotted(self):
        m = self.c.set_transmitter(GOOD)
        self.assertEqual(m["transmitter"]["config"], GOOD)
        self.assertEqual(m["transmitter"]["state"], "operator-declared")
        self.assertEqual(m["history"][-1]["event"], "transmitter configuration recorded")
        s1 = self.c.new_session("capture", "sim", {})
        self.c.set_transmitter(dict(GOOD, mode=1))
        s2 = self.c.new_session("capture", "sim", {})
        j1 = json.load(open(os.path.join(s1.dir, "session.json"))); j2 = json.load(open(os.path.join(s2.dir, "session.json")))
        self.assertEqual(j1["transmitter"]["config"]["mode"], 2, "an existing session keeps the configuration it ran with")
        self.assertEqual(j2["transmitter"]["config"]["mode"], 1)

    def test_no_configuration_is_recorded_as_none(self):
        s = self.c.new_session("capture", "sim", {})
        self.assertIsNone(json.load(open(os.path.join(s.dir, "session.json")))["transmitter"])

    def test_rejected(self):
        for bad in ({}, dict(GOOD, profile="spektrum"), dict(GOOD, mode=5), dict(GOOD, channelOrder="XYZW"),
                    dict(GOOD, module="x" * 41), dict(GOOD, custom={"Throttle": {"stick": "left", "axis": "y"}}),
                    dict(GOOD, custom={"t": {"stick": "middle", "axis": "y"}}), "frsky-qx7"):
            with self.assertRaises(ValueError, msg=bad):
                self.c.set_transmitter(bad)
        self.assertNotIn("transmitter", self.c.meta())

    def test_extra_fields_are_not_stored(self):
        m = self.c.set_transmitter(dict(GOOD, evil="<script>"))
        self.assertNotIn("evil", m["transmitter"]["config"])

    def test_profiles_match_the_ui(self):
        js = open(os.path.join(HERE, "..", "..", "app", "ux", "transmitter.js")).read()
        for p in S.TX_PROFILES:
            self.assertIn('"%s": {' % p, js)
        self.assertIn('CHANNEL_ORDERS = ["AETR", "TAER", "RETA"]', js)


if __name__ == "__main__":
    unittest.main(verbosity=1)
