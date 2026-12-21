#!/usr/bin/env python3
"""The shared contracts hold for both agents' code. python3 contracts/test_contracts.py"""
import os, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(REPO, "hopdiag-ng", "hosted"))
import validate as V  # noqa: E402


class Capture(unittest.TestCase):
    def test_hosted_evidence_manifest_conforms(self):
        """Grok's hosted /api/evidence builds its manifest with server._accept_evidence: it must satisfy the contract."""
        import base64, server, hopdiag_log_analyze as HA
        got = {}

        class Store:
            def add_evidence(self, digest, filename, content, transport, evidence_class, clocks, manifest,
                             contributor=None, owner_id=None):
                got.update(manifest)
                return {"id": "x"}

            def audit(self, *args, **kwargs):
                return None

        lab = type("Lab", (), {"store": Store(), "max_capture": 1 << 20})()
        actor = {"id": "dev-token", "username": "dev-token", "role": "admin"}
        server._accept_evidence(lab, {"confirm": HA.CONFIRM, "content_b64": base64.b64encode(b"H,1*00\n").decode(),
                                      "filename": "a.lines", "transport": "web-serial", "evidence_class": "contributor"},
                                actor)
        self.assertEqual(V.capture_manifest(got), [])

    def test_negative(self):
        good = {"capture_sha256": "0" * 64, "size": 1, "filename": "a", "transport": "replay", "evidence_class": "fixture",
                "class_is_operator_label": True, "clocks": {"firmware_timestamps_are_not_rf_timestamps": True},
                "commands_enabled": False}
        self.assertEqual(V.capture_manifest(good), [])
        for k, v in (("commands_enabled", True), ("transport", "tcp"), ("filename", "../x"), ("capture_sha256", "AB"),
                     ("class_is_operator_label", False), ("clocks", {})):
            self.assertTrue(V.capture_manifest(dict(good, **{k: v})), k)


class Registry(unittest.TestCase):
    def test_kinds(self):
        f = {"id": "f1", "kind": "finding", "summary": "s", "verification": "self-check", "created": "2026-12-21T00:00:00Z",
             "evidence": [{"commit": "abc", "label": "observed"}]}
        self.assertEqual(V.registry_record(f), [])
        self.assertTrue(V.registry_record(dict(f, verification="proven")))
        self.assertTrue(V.registry_record(dict(f, evidence=[{"commit": "abc"}])))
        self.assertTrue(V.registry_record({"kind": "rumour"}))


if __name__ == "__main__":
    unittest.main(verbosity=1)
