"""Capability and stage are two separate results; the stage policy is data (hopdiag-ng/app/STAGE_POLICY_FORMAT.md).

Runs against the EXAMPLE policy in this repository (invented rules) and against policies written here, so the code is
shown to hold no rule of its own. Nothing here authorizes anything; serial stays refused.
    python3 test_stage_policy.py
    python3 test_stage_policy.py --policy FILE --inside ID,ID   (the same checks with another policy file; see main)"""
import copy, hashlib, json, os, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "hopdiag-ng/app"), str(ROOT / "milestone-e/backend")]
os.environ["HDNG_WORKBENCH_FIXTURE"] = "1"
import candidates as C     # noqa: E402
import stage_policy as SP  # noqa: E402
import workbench_gui as WB  # noqa: E402


def cand(ident="0C0010", hops=None, a1=14):
    c = C.reference_candidate(0); c.pop("candidate_id"); c.update(immutable=False, origin={"kind": "new"})
    c["identity"] = {"id": ident, "a0": "55"}; c["overrides"] = {"crc": None, "row": None, "order": None, "hops": hops}
    c["bind"]["a1_count"] = a1
    return c


def rules_hit(r):
    return {x["rule"] for x in r["stage"]["outside"]}


class ExamplePolicy(unittest.TestCase):
    def setUp(self):
        SP.configure("example")

    def test_one_that_fits_is_inside(self):
        r = SP.check(cand(), C)
        self.assertTrue(r["capability"]["valid"]); self.assertEqual(r["stage"]["result"], "inside")
        self.assertTrue(r["stage"]["example"])
        self.assertEqual(SP.check(cand(hops=[10, 30, 40, 50]), C)["stage"]["result"], "inside")   # the selected configuration

    def test_both_results_for_a_candidate_outside_each_rule(self):
        for c, rule in ((cand("0E0030"), "E-1"), (cand(hops=[21, 52, 36, 12]), "E-2"), (cand(a1=30), "E-3")):
            with self.subTest(rule):
                r = SP.check(c, C)
                self.assertTrue(r["capability"]["valid"])                  # capability unaffected by the stage
                self.assertEqual(r["stage"]["result"], "outside"); self.assertEqual(rules_hit(r), {rule})
                self.assertTrue(r["stage"]["outside"][0]["lifted_by"])

    def test_notes_change_nothing_and_the_bind_is_part_of_the_result(self):
        r = SP.check(cand(), C, bind_s=5)
        self.assertEqual(r["stage"]["result"], "inside"); self.assertEqual({n["rule"] for n in r["stage"]["notes"]}, {"E-4"})
        r = SP.check(cand(), C, bind_s=12)                                  # the same candidate with a longer bind
        self.assertEqual((r["stage"]["result"], rules_hit(r)), ("outside", {"E-5"})); self.assertEqual(r["stage"]["bind_s"], 12)

    def test_a_bind_that_is_not_a_whole_number_is_never_inside(self):
        with tempfile.TemporaryDirectory() as d:
            for b in ("30", 30.0, True):
                r = WB.stage_api(Path(d), "POST", ["check"], {"candidate": cand(), "bind_s": b})
                self.assertEqual(r["stage"]["result"], "not_checked", b)

    def test_a_changed_plan_unloads_the_policy(self):
        with tempfile.TemporaryDirectory() as d:
            ex = json.loads(SP.EXAMPLE.read_text()); plan = (SP.EXAMPLE.parent / ex["plan"]["path"]).read_bytes()
            (Path(d) / ex["plan"]["path"]).write_bytes(plan); (Path(d) / "p.json").write_text(json.dumps(ex))
            SP.configure(str(Path(d) / "p.json")); self.assertTrue(SP.status()["loaded"])
            (Path(d) / ex["plan"]["path"]).write_bytes(plan + b" ")             # the plan changes, the policy does not
            self.assertEqual(SP.check(cand(), C)["stage"]["result"], "not_checked"); self.assertIn("SHA-256", SP.status()["error"]); self.assertIn("plan", SP.status()["error"])

    def test_status_names_the_policy_and_its_hash(self):
        st = SP.status()
        self.assertEqual(st["sha256"], hashlib.sha256(SP.EXAMPLE.read_bytes()).hexdigest())
        self.assertEqual(st["file"], SP.EXAMPLE.name); self.assertTrue(st["plan_sha256"])

    def test_capability_alone_decides_validity(self):
        r = SP.check(cand("0C001"), C)                                     # five hex digits: not valid
        self.assertFalse(r["capability"]["valid"]); self.assertEqual(r["stage"]["result"], "not_checked")


class NoPolicy(unittest.TestCase):
    def test_not_checked_and_never_the_example(self):
        SP.configure(None)
        for c in (cand(), cand("0E0030")):
            r = SP.check(c, C)
            self.assertEqual(r["stage"]["result"], "not_checked"); self.assertFalse(r["stage"]["checked"])
        self.assertFalse(SP.status()["loaded"]); self.assertIn("No stage policy loaded", SP.status()["text"])

    def test_broken_policy_is_not_loaded(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "p.json"
            f.write_text(json.dumps({"format": SP.FORMAT, "stage": "s", "version": "1",
                                     "rules": [{"id": "Z", "kind": "denylist", "effect": "outside"}]}))
            SP.configure(str(f))
            self.assertEqual(SP.check(cand(), C)["stage"]["result"], "not_checked")
            self.assertIn("unknown kind", SP.status()["error"])


class SwappedPolicyNoCodeChange(unittest.TestCase):
    def test_a_wider_policy_opens_the_same_candidates(self):
        hard = [cand("0E0030"), cand(hops=[21, 52, 36, 12]), cand(a1=30)]
        SP.configure("example")
        self.assertTrue(all(SP.check(c, C)["stage"]["result"] == "outside" for c in hard))
        with tempfile.TemporaryDirectory() as d:
            ex = json.loads(SP.EXAMPLE.read_text())
            plan = (SP.EXAMPLE.parent / ex["plan"]["path"]).read_bytes()
            (Path(d) / "plan.json").write_bytes(plan)
            wide = dict(ex, stage="Wider stage", version="2", plan={"path": "plan.json", "sha256": hashlib.sha256(plan).hexdigest()},
                        rules=[r for r in ex["rules"] if r["effect"] == "note"])   # the same file without its outside rules
            (Path(d) / "wide.json").write_text(json.dumps(wide))
            SP.configure(str(Path(d) / "wide.json"))
            for c in hard:
                r = SP.check(c, C)
                self.assertEqual((r["stage"]["result"], r["stage"]["stage"]), ("inside", "Wider stage"))


class EmulationAcceptsEveryValidCandidate(unittest.TestCase):
    def test_outside_still_applies_in_the_fixture_and_serial_stays_refused(self):
        SP.configure("example")
        with tempfile.TemporaryDirectory() as d:
            WB._BACKEND["impl"] = None                     # a fresh fixture backend in this test's folder
            api = lambda m, p, b=None: WB.workbench_api(Path(d), m, p.split("/"), b or {})
            c = cand("0E0030", hops=[21, 52, 36, 12], a1=30)
            self.assertEqual(SP.check(c, C)["stage"]["result"], "outside")
            saved = api("POST", "candidates", {"candidate": c}); self.assertTrue(saved["ok"], saved)
            api("POST", "session/open", {"mode": "fixture", "fixture_profile": "e1"})
            api("POST", "session/arm", {"confirmations": {k: True for k in WB.CONFIRM_KEYS}, "lease_s": 30})
            self.assertEqual(api("POST", "apply", {"candidate_id": saved["candidate_id"]})["final"], "effective")
            api("POST", "stop")
            self.assertEqual(api("POST", "session/open", {"mode": "serial"})["error"]["code"], "HARDWARE_NOT_AUTHORIZED")


class RunRecordNamesTheStage(unittest.TestCase):
    def test_the_sealed_record_names_policy_rules_and_result(self):
        SP.configure("example")
        with tempfile.TemporaryDirectory() as d:
            WB._BACKEND["impl"] = None                     # a fresh fixture backend in this test's folder
            api = lambda m, p, b=None: WB.workbench_api(Path(d), m, p.split("/"), b or {})
            c = cand("0E0030"); cid = api("POST", "candidates", {"candidate": c})["candidate_id"]
            api("POST", "session/open", {"mode": "fixture", "fixture_profile": "e1"})
            api("POST", "session/arm", {"confirmations": {k: True for k in WB.CONFIRM_KEYS}, "lease_s": 30})
            api("POST", "apply", {"candidate_id": cid})
            rid = api("POST", "experiment/start", {"candidate_id": cid, "authorization_text": WB.PLACEHOLDER_SENTENCE.format(cid=cid)})["run_id"]
            api("POST", "experiment/stop", {"run_id": rid})
            st = api("GET", "evidence/" + rid)["run"]["stage"]
            self.assertEqual((st["policy"]["stage"], st["policy"]["example"]), ("Example stage", True))
            self.assertEqual(st["policy"]["sha256"], hashlib.sha256(SP.EXAMPLE.read_bytes()).hexdigest())
            self.assertIn("E-1", st["rules"]); self.assertEqual(st["result"]["result"], "outside")
            api("POST", "stop")


def main():
    if "--policy" in sys.argv:          # the same evaluation with a policy file given at run time (no code change)
        f = sys.argv[sys.argv.index("--policy") + 1]
        inside = sys.argv[sys.argv.index("--inside") + 1].split(",") if "--inside" in sys.argv else []
        SP.configure(f); st = SP.status()
        print(json.dumps({k: st.get(k) for k in ("loaded", "stage", "version", "example", "error")}))
        ok = st["loaded"]
        for ident in inside + ["0E0030", "41000F"]:
            r = SP.check(cand(ident), C)
            print(ident, "capability:", "valid" if r["capability"]["valid"] else "invalid", "stage:", r["stage"]["result"],
                  [x["rule"] for x in r["stage"]["outside"]])
            if ident in inside and r["stage"]["result"] != "inside":
                ok = False
        print("OK" if ok else "FAILED"); sys.exit(0 if ok else 1)
    unittest.main()


if __name__ == "__main__":
    main()
