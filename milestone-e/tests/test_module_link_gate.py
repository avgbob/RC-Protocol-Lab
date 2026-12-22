#!/usr/bin/env python3
"""The gate in front of the module link (G-5, J-30): capability, stage and authorization, each refused on its own.

Emulated module behind a virtual port only; no real port is opened. Every plan, stage policy and authorization record
here is INVENTED and marked as a test: T1, T3 and T4 play the parts of named plan configurations, 0C0010 and 0D0020 the
identities a stage allows. The code under test holds none of these values.
    NM=arm-none-eabi-nm python3 test_module_link_gate.py"""
import copy, datetime as dt, hashlib, json, os, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE.parent / "backend"), str(ROOT / "hopdiag-ng/app")]
os.environ["WORKBENCH_DIR"] = tempfile.mkdtemp(prefix="wb-gate-")
import candidates as C      # noqa: E402
import stage_policy as SP   # noqa: E402
import workbench as W       # noqa: E402
import workbench_http as H  # noqa: E402

ALL = {"P": True, "M": True, "R": True, "F": True}
T3_HOPS = [15, 45, 30, 61]


def cand(ident, hops=None, row=None, order=None):
    c = C.reference_candidate(0); c.pop("candidate_id"); c.update(immutable=False, origin={"kind": "new"}, label="test")
    c["identity"] = {"id": ident, "a0": "55"}; c["overrides"] = {"crc": None, "row": row, "order": order, "hops": hops}
    c["bind"]["a1_count"] = 14
    return c


def entry(c, ident):
    d = C.derived(c)
    return {"id": ident, "a0": "55", "address": d["address"], "hops": d["hops"], "digest": d["expected_digest"]}


PLAN = {"format": "rc-lab-experiment-plan/1", "description": "TEST plan, invented",
        "configurations": {"T1": entry(cand("0C0010"), "0C0010"), "T3": entry(cand("0C0010", T3_HOPS), "0C0010"),
                           "T4": entry(cand("0D0020"), "0D0020")}}


def policy(bind_max=7, identities=("0C0010", "0D0020"), selected=("T1", "T3", "T4")):
    return {"format": SP.FORMAT, "stage": "Test stage", "version": "t", "example": True, "plan": {"path": "plan.json", "sha256": None},
            "configurations": list(selected),
            "rules": [{"id": "T-1", "kind": "in", "field": "identity.id", "values": list(identities), "effect": "outside", "text": "test identities"},
                      {"id": "T-2", "kind": "always", "when": {"set": "bind_s"}, "effect": "note", "text": "test go-ahead"},
                      {"id": "T-3", "kind": "at_most", "field": "bind_s", "value": bind_max, "effect": "outside", "text": f"test bind at most {bind_max} s"},
                      {"id": "T-4", "kind": "selected_configuration", "fields": ["hops"], "when": {"set": "overrides.hops"}, "effect": "outside", "text": "test hop rows"}]}


class Bench:
    """A temporary folder with plan, policy and record, and a fresh backend in its own workbench folder."""
    def __init__(self, names=("T1", "T3", "T4"), bind_s=7, pol=None, record_extra=None, fw=None, image=None, minutes=60, test=True):
        self.d = Path(tempfile.mkdtemp(prefix="gate-")); plan = json.dumps(PLAN).encode()
        (self.d / "plan.json").write_bytes(plan); ph = hashlib.sha256(plan).hexdigest()
        p = pol or policy(); p["plan"]["sha256"] = ph; (self.d / "policy.json").write_text(json.dumps(p))
        SP.configure(str(self.d / "policy.json"))
        _, img = W.load_image("e2")                               # the serial link opens e2, the image that echoes the nonce
        rec = {"format": "rc-lab-authorization/1", "test": test, "issued_by": "test", "image_sha256": image or img["binary_sha256"],
               "fw": fw or self.fw(), "session": {"id": "test-session", "not_after_utc": (dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")},
               "plan": {"path": "plan.json", "sha256": ph}, "configurations": list(names), "bind_s": bind_s}
        rec.update(record_extra or {})
        self.rec = self.d / "record.json"; self.rec.write_text(json.dumps(rec)); os.environ["RC_LAB_AUTHORIZATION"] = str(self.rec)
        H._WB["impl"] = W.Workbench(self.d / "wb")
        self.ids = {}

    @staticmethod
    def fw():
        if not hasattr(Bench, "_fw"):
            H._WB["impl"] = W.Workbench(tempfile.mkdtemp()); r = H.handle("POST", "/api/workbench/session/open", {"mode": "emulated", "image": "e2"})
            Bench._fw = r["capabilities"]["instrument"]["fw"]
        return Bench._fw

    def call(self, m, p, b=None):
        return H.handle(m, "/api/workbench/" + p, b or {})

    def save(self, name, c):
        r = self.call("POST", "candidates", {"candidate": c}); assert r["ok"], r; self.ids[name] = r["candidate_id"]; return r["candidate_id"]

    def open_arm(self):
        r = self.call("POST", "session/open", {"mode": "serial", "port": "virtual"})
        if not r["ok"]:
            return r
        a = self.call("POST", "session/arm", {"confirmations": ALL, "lease_s": 110}); assert a["ok"], a
        return r

    def sent(self):
        return list(H._WB["impl"].s["m"].sent)


class Sent(unittest.TestCase):
    def test_named_configurations_are_sent(self):
        b = Bench()
        ids = [b.save("T1", cand("0C0010")), b.save("T3", cand("0C0010", T3_HOPS)), b.save("T4", cand("0D0020"))]
        r = b.open_arm(); self.assertEqual((r["mode"], r["hardware"]), ("serial-virtual", False))
        for cid, name in zip(ids, ("T1", "T3", "T4")):
            tx = b.call("POST", "apply", {"candidate_id": cid})
            self.assertEqual(tx["final"], "effective", tx.get("error")); self.assertEqual(tx["authorized"]["configuration"], name)

    def test_row_override_that_gives_t3_is_t3(self):
        b = Bench(); cid = b.save("T3row", cand("0C0010", row=1, order=0)); b.open_arm()
        tx = b.call("POST", "apply", {"candidate_id": cid})
        self.assertEqual((tx["final"], tx["authorized"]["configuration"]), ("effective", "T3"))

    def test_run_record_names_record_configuration_and_plan(self):
        b = Bench(); cid = b.save("T1", cand("0C0010")); b.open_arm(); b.call("POST", "apply", {"candidate_id": cid})
        rid = b.call("POST", "experiment/start", {"candidate_id": cid, "authorization_text": W.PLACEHOLDER_SENTENCE.format(cid=cid)})["run_id"]
        b.call("POST", "experiment/stop", {"run_id": rid}); rec = b.call("GET", "evidence/" + rid)["run"]["authorization_record"]
        self.assertEqual(rec["sha256"], hashlib.sha256(b.rec.read_bytes()).hexdigest())
        self.assertEqual((rec["configuration"], rec["test"]), ("T1", True)); self.assertTrue(rec["plan_sha256"])


class RefusedBeforeAnyLine(unittest.TestCase):
    def refused(self, b, cid, kind, bind_s=None):
        b.open_arm(); n0 = len(b.sent())
        body = {"candidate_id": cid}
        if bind_s is not None:
            body["bind_s"] = bind_s
        tx = b.call("POST", "apply", body)
        self.assertEqual(tx["final"], "refused"); self.assertEqual(tx["error"].get("kind"), kind, tx["error"])
        self.assertEqual(b.sent()[n0:], [], "nothing of the refused request reached the module")
        return tx["error"]

    def test_inside_the_stage_but_not_named(self):
        b = Bench(); cid = b.save("x", cand("0D0020", T3_HOPS))          # inside the test stage (identity and hop row), named nowhere
        self.assertEqual(SP.check(cand("0D0020", T3_HOPS), C)["stage"]["result"], "inside")
        self.refused(b, cid, "session_authorization")
        b = Bench(); cid = b.save("y", cand("0C0010", row=2, order=0))  # another row by row override
        self.refused(b, cid, "session_authorization")

    def test_t3_when_the_record_names_only_t1_and_t4(self):
        b = Bench(names=("T1", "T4")); cid = b.save("T3", cand("0C0010", T3_HOPS))
        e = self.refused(b, cid, "session_authorization"); self.assertEqual(e["code"], "CONFIGURATION_NOT_AUTHORIZED")

    def test_bind_over_the_stage_is_refused_naming_the_rule_and_runs_in_emulation(self):
        b = Bench(bind_s=10); cid = b.save("T1", cand("0C0010"))
        e = self.refused(b, cid, "stage_policy", bind_s=8); self.assertIn("T-3", e["rule"])
        H._WB["impl"] = W.Workbench(b.d / "emu")
        b.call("POST", "candidates", {"candidate": cand("0C0010")})
        b.call("POST", "session/open", {"mode": "emulated"}); b.call("POST", "session/arm", {"confirmations": ALL, "lease_s": 110})
        cid2 = [c for c in b.call("GET", "candidates")["candidates"]][0]["candidate_id"]
        self.assertEqual(b.call("POST", "apply", {"candidate_id": cid2, "bind_s": 8})["final"], "effective")

    def test_bind_over_the_record(self):
        b = Bench(bind_s=3, pol=policy(bind_max=30)); cid = b.save("T1", cand("0C0010"))
        e = self.refused(b, cid, "session_authorization", bind_s=4); self.assertEqual(e["code"], "BIND_NOT_AUTHORIZED")

    def test_bind_over_the_firmware_ceiling(self):
        b = Bench(bind_s=60, pol=policy(bind_max=60)); cid = b.save("T1", cand("0C0010"))
        b.open_arm(); tx = b.call("POST", "apply", {"candidate_id": cid, "bind_s": 31})
        self.assertEqual(tx["final"], "refused")                       # the firmware's own 1 to 30 s bound, before the record

    def test_bind_time_not_a_whole_number(self):
        for v in ("30", 30.0, True):
            b = Bench(); cid = b.save("T1", cand("0C0010")); b.open_arm(); n0 = len(b.sent())
            tx = b.call("POST", "apply", {"candidate_id": cid, "bind_s": v})
            self.assertEqual(tx["final"], "refused", v); self.assertEqual(b.sent()[n0:], [])

    def test_stage_not_checked_is_refused(self):
        b = Bench(); cid = b.save("T1", cand("0C0010")); SP.configure(None)
        e = self.refused(b, cid, "stage_policy"); self.assertEqual(e["code"], "STAGE_NOT_CHECKED")


class RecordRefused(unittest.TestCase):
    def open_code(self, b):
        r = b.call("POST", "session/open", {"mode": "serial", "port": "virtual"}); self.assertFalse(r["ok"]); return r["error"]

    def test_no_record_and_unreadable(self):
        b = Bench(); os.environ.pop("RC_LAB_AUTHORIZATION")
        self.assertEqual(self.open_code(b)["code"], "HARDWARE_NOT_AUTHORIZED")
        b = Bench(); b.rec.write_text("{not json")
        self.assertEqual(self.open_code(b)["rule"], "unreadable")

    def test_name_not_in_plan_value_inside_record(self):
        self.assertEqual(self.open_code(Bench(names=("T1", "T9")))["rule"], "unknown-name")
        self.assertEqual(self.open_code(Bench(record_extra={"hops": [1, 2, 3, 4]}))["rule"], "defines-values")

    def test_plan_changed_before_and_after_start(self):
        b = Bench(); (b.d / "plan.json").write_text("{}")
        self.assertEqual(self.open_code(b)["rule"], "plan-hash")
        b = Bench(); A = sys.modules["authorization"]; auth = A.load()         # loaded, then the plan changes before open
        (b.d / "plan.json").write_bytes((b.d / "plan.json").read_bytes() + b" ")
        self.assertEqual(self.open_code(b)["rule"], "plan-hash")

    def test_fw_expired_second_use_real_port(self):
        self.assertEqual(self.open_code(Bench(fw="p51r2zz"))["code"], "FW_MISMATCH")
        self.assertEqual(self.open_code(Bench(minutes=-1))["rule"], "expired")
        b = Bench(); self.assertTrue(b.open_arm()["ok"])
        self.assertEqual(self.open_code(b)["rule"], "second-use")
        b = Bench(); r = b.call("POST", "session/open", {"mode": "serial", "port": "/dev/ttyACM0"})
        self.assertEqual((r["ok"], r["error"]["rule"]), (False, "real-port"))

    def test_emulation_needs_no_record(self):
        b = Bench(); os.environ.pop("RC_LAB_AUTHORIZATION"); b.save("x", cand("0E0030", [21, 52, 36, 12]))
        r = b.call("POST", "session/open", {"mode": "emulated"}); self.assertEqual((r["ok"], r["mode"]), (True, "emulated"))
        b.call("POST", "session/arm", {"confirmations": ALL, "lease_s": 60})
        self.assertEqual(b.call("POST", "apply", {"candidate_id": b.ids["x"], "bind_s": 30})["final"], "effective")


class ContinuityOnTheLink(unittest.TestCase):
    """G-6 holds on the serial link too: a lost port, a radio-side revocation or a new session ends continuity."""
    def run_then(self, event):
        b = Bench(); cid = b.save("T1", cand("0C0010")); b.open_arm(); self.assertEqual(b.call("POST", "apply", {"candidate_id": cid})["final"], "effective")
        rid = b.call("POST", "experiment/start", {"candidate_id": cid, "authorization_text": W.PLACEHOLDER_SENTENCE.format(cid=cid)})["run_id"]
        event(b); b.call("POST", "experiment/stop", {"run_id": rid})
        return b, b.call("GET", "evidence/" + rid)["run"]

    def test_uninterrupted_run_is_complete(self):
        _, ev = self.run_then(lambda b: None)
        self.assertTrue(ev["evidence_complete"]); self.assertEqual(ev["authorization_record"]["configuration"], "T1")

    def test_usb_loss_ends_it(self):
        _, ev = self.run_then(lambda b: b.call("POST", "emulator/event", {"event": "usb_loss"}))
        self.assertFalse(ev["evidence_complete"]); self.assertTrue(ev["aborted"])

    def test_radio_revocation_reaches_the_run_through_the_link(self):
        b, ev = self.run_then(lambda b: b.call("POST", "emulator/event", {"event": "radio_tx_change"}))
        self.assertFalse(ev["evidence_complete"]); self.assertIn("REVOKED", ev["stop_reason"])
        self.assertIn("REVOKED_TX", H._WB["impl"].s["m"].link_state()["revocations"])

    def test_a_new_session_ends_it_and_the_record_is_not_reused(self):
        def reopen(b):
            r = b.call("POST", "session/open", {"mode": "serial", "port": "virtual"})
            self.assertEqual((r["ok"], r["error"]["rule"]), (False, "second-use"))
            b.call("POST", "session/open", {"mode": "emulated"})
        _, ev = self.run_then(reopen)
        self.assertFalse(ev["evidence_complete"]); self.assertTrue(ev["aborted"])


class WiderRecordNoCodeChange(unittest.TestCase):
    def test_the_same_candidates_with_a_wider_record_and_policy(self):
        wide = policy(bind_max=30, identities=("0C0010", "0D0020"), selected=("T1", "T3", "T4"))
        b = Bench(names=("T1", "T3", "T4"), bind_s=20, pol=wide)
        for name, c in (("x", cand("0D0020", T3_HOPS)),):
            PLAN2 = copy.deepcopy(PLAN); PLAN2["configurations"]["T5"] = entry(c, "0D0020")
            data = json.dumps(PLAN2).encode(); (b.d / "plan.json").write_bytes(data); h = hashlib.sha256(data).hexdigest()
            rec = json.loads(b.rec.read_text()); rec["plan"]["sha256"] = h; rec["configurations"].append("T5"); b.rec.write_text(json.dumps(rec))
            p = json.loads((b.d / "policy.json").read_text()); p["plan"]["sha256"] = h; p["configurations"].append("T5")
            (b.d / "policy.json").write_text(json.dumps(p)); SP.configure(str(b.d / "policy.json"))
            cid = b.save(name, c); b.open_arm()
            tx = b.call("POST", "apply", {"candidate_id": cid, "bind_s": 6})
            self.assertEqual((tx["final"], tx["authorized"]["configuration"]), ("effective", "T5"))


if __name__ == "__main__":
    unittest.main()
