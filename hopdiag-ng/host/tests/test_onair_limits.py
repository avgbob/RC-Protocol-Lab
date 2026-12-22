"""On-air limits from the identity safety review (coordination finding CF-24).

One candidate outside each limit gets a "not allowed on the real module" violation for that limit; K1 (090013) and
K4 (080014) get none. The limits are read from hopdiag-ng/app/onair_limits.json only. Emulated and fixture modes keep
accepting every valid candidate, and nothing here enables serial or authorizes transmission."""
import copy
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "hopdiag-ng/app"))
os.environ["HDNG_WORKBENCH_FIXTURE"] = "1"
import workbench_gui as WB  # noqa: E402

REF = {c["candidate_id"]: c for c in WB.reference_candidates()}


def cand(ident="090013", a0="55", crc=None, hops=None, row=None, order=None):
    c = copy.deepcopy(REF["ref-RX04"])
    c.pop("candidate_id", None)
    c.update(immutable=False, origin={"kind": "new"})
    c["identity"] = {"id": ident, "a0": a0}
    c["overrides"] = {"crc": crc, "row": row, "order": order, "hops": hops}
    return c


def limits_hit(c, bind_s=None):
    return {v["limit"] for v in WB.onair_check(c, bind_s)["violations"]}


class OneCandidateOutsideEachLimit(unittest.TestCase):
    def test_k1_and_k4_have_no_message(self):
        for ident in ("090013", "080014"):
            r = WB.onair_check(cand(ident))
            self.assertTrue(r["allowed_on_real_module"], ident)
            self.assertEqual(r["violations"], [])
        self.assertTrue(WB.onair_check(REF["ref-RX00"])["allowed_on_real_module"])   # K4 080014
        self.assertTrue(WB.onair_check(REF["ref-RX04"])["allowed_on_real_module"])   # K1 090013

    def test_identity_not_a_preset(self):
        self.assertIn("identity", limits_hit(cand("0A0012")))

    def test_identity_k2_blocked(self):
        self.assertIn("identity", limits_hit(REF["ref-RX05"]))                       # 41000F failed on hardware

    def test_middle_byte(self):
        self.assertIn("middle_byte", limits_hit(cand("080114")))
        self.assertNotIn("middle_byte", limits_hit(cand("0A0012")))

    def test_address_byte_0(self):
        self.assertEqual(limits_hit(cand(a0="56")), {"a0"})

    def test_crc_automatic(self):
        self.assertEqual(limits_hit(cand(crc="F1")), {"crc"})

    def test_hops_whole_row_one_of_four_orders(self):
        self.assertEqual(limits_hit(cand(hops=[21, 52, 36, 12])), {"hops"})            # rows mixed
        self.assertEqual(limits_hit(cand(hops=[21, 52, 36, 28])), {"hops"})            # bind channel 28
        ok = WB.onair_check(cand(hops=[15, 45, 30, 61]))                              # K3: row 1, table order
        self.assertTrue(ok["allowed_on_real_module"])
        self.assertIn("hops", {n["limit"] for n in ok["notes"]})                      # still waits for Joseph
        rows = {tuple(WB.CAND.HOP_TABLE[r][i] for i in WB.CAND.ORDERS[o]) for r in range(5) for o in range(4)}
        for h in rows:
            self.assertNotIn("hops", limits_hit(cand(hops=list(h))))

    def test_bind_at_most_5_s(self):
        self.assertEqual(limits_hit(cand(), bind_s=10), {"bind"})
        r = WB.onair_check(cand(), bind_s=5)
        self.assertTrue(r["allowed_on_real_module"])
        self.assertIn("bind", {n["limit"] for n in r["notes"]})

    def test_limits_come_from_one_file(self):
        L = WB.onair_limits()
        self.assertEqual(set(L["identity"]["allowed_first_pass"]), {"080014", "090013"})
        self.assertEqual((L["a0"], L["crc"], L["bind"]["max_s"]), ("55", "auto", 5))


class EmulatedAndFixtureStillAcceptEveryValidCandidate(unittest.TestCase):
    def test_outside_the_limits_still_applies_in_fixture_mode(self):
        with tempfile.TemporaryDirectory() as d:
            api = lambda m, p, b=None: WB.workbench_api(Path(d), m, p.split("/"), b or {})
            c = cand("0A0012", crc=None, hops=[21, 52, 36, 12])
            self.assertFalse(WB.onair_check(c)["allowed_on_real_module"])
            saved = api("POST", "candidates", {"candidate": c})
            self.assertTrue(saved["ok"], saved)
            api("POST", "session/open", {"mode": "fixture", "fixture_profile": "e1"})
            api("POST", "session/arm", {"confirmations": {k: True for k in WB.CONFIRM_KEYS}, "lease_s": 30})
            tx = api("POST", "apply", {"candidate_id": saved["candidate_id"]})
            self.assertEqual(tx["final"], "effective")
            self.assertEqual(tx["mode"], "fixture")
            self.assertFalse(tx["hardware"])
            api("POST", "stop")
            self.assertEqual(api("POST", "session/open", {"mode": "serial"})["error"]["code"], "HARDWARE_NOT_AUTHORIZED")


if __name__ == "__main__":
    unittest.main()
