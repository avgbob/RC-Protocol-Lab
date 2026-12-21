"""Offline P51 integration through the actual application API and evidence store."""
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "app"
sys.path.insert(0, str(APP))
import hdng_app as app  # noqa: E402


def replay_preserves_raw_and_exports(tmp_path):
    app.APP["store"] = app.ST.Store(str(tmp_path / "collections"))
    c = app.APP["store"].create("P51 historical replay")
    fixture = "R2-startup-rx07-20261220-230900"
    src = APP.parents[1] / "p51-v13" / "r2-research" / "evidence" / fixture / "usb.raw"
    imported = app.api("POST", "/api/p51/import", {}, {"collection": c.id, "fixture": fixture})
    session = c.session(imported["session"])
    raw = (Path(session.dir) / "usb.raw").read_bytes()
    assert raw == src.read_bytes()
    assert imported["sha256"] == hashlib.sha256(raw).hexdigest()
    view = app.api("GET", f"/api/p51/session/{c.id}/{session.id}", {}, {})
    assert view["analysis"]["records"] == view["event_total"] == 81
    assert any(e["rx"] == 7 for e in view["analysis"]["experiments"])
    assert c.verify()["ok"]
    restored = app.ST.Store(str(tmp_path / "restored")).import_zip(c.export())
    assert (Path(restored.sessions()[0].dir) / "usb.raw").read_bytes() == raw


def invalid_fixture_never_creates_session(tmp_path):
    app.APP["store"] = app.ST.Store(str(tmp_path))
    c = app.APP["store"].create("P51")
    try:
        app.api("POST", "/api/p51/import", {}, {"collection": c.id, "fixture": "../outside"})
    except ValueError:
        pass
    else:
        assert False, "unlisted fixture accepted"
    assert not c.sessions()


class P51WorkflowTests(unittest.TestCase):
    def test_replay_preserves_raw_and_exports(self):
        with tempfile.TemporaryDirectory() as d:
            replay_preserves_raw_and_exports(Path(d))

    def test_invalid_fixture_never_creates_session(self):
        with tempfile.TemporaryDirectory() as d:
            invalid_fixture_never_creates_session(Path(d))


if __name__ == "__main__":
    unittest.main()
