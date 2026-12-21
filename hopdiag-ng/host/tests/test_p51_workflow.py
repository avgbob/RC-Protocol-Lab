"""Offline P51 integration through the actual application API and evidence store."""
import hashlib
import sys
import os
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "app"
sys.path.insert(0, str(APP))
import hdng_app as app  # noqa: E402
import p51_workflow as p51  # noqa: E402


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

    def test_event_pagination_and_exact_filter(self):
        with tempfile.TemporaryDirectory() as d:
            app.APP['store'] = app.ST.Store(d)
            c = app.APP['store'].create('P51 event pages')
            fixture = p51.fixtures()[0]['id']
            imported = app.api('POST', '/api/p51/import', {}, {'collection': c.id, 'fixture': fixture})
            path = f"/api/p51/session/{c.id}/{imported['session']}"
            first = app.api('GET', path, {'after': ['0'], 'limit': ['1']}, {})
            rest = app.api('GET', path, {'after': ['1'], 'limit': ['1000']}, {})
            self.assertEqual(len(first['events']) + len(rest['events']), first['event_total'])
            event = first['events'][0]['event']
            subset = app.api('GET', path, {'event': [event]}, {})
            self.assertTrue(all(e['event'] == event for e in subset['events']))
            self.assertEqual(subset['unfiltered_total'], first['event_total'])

    def test_invalid_fixture_never_creates_session(self):
        with tempfile.TemporaryDirectory() as d:
            invalid_fixture_never_creates_session(Path(d))

    def test_recording_requires_exact_port_approval(self):
        with tempfile.TemporaryDirectory() as d:
            c = app.ST.Store(d).create("P51")
            with patch.object(p51.subprocess, "Popen") as spawn:
                for approval in ("", "I approve read-only recording on COM5"):
                    with self.assertRaises(ValueError):
                        p51.start_recording(c, "COM4", 7, 60, 0, approval)
                spawn.assert_not_called()
            self.assertEqual(c.sessions(), [])

    def test_workflow_state_is_append_only_and_exported(self):
        with tempfile.TemporaryDirectory() as d:
            c = app.ST.Store(str(Path(d) / "original")).create("P51")
            for action in ("start", "pause", "resume", "complete"):
                state = p51.workflow_action(c, "D1", action)
            self.assertEqual(state["steps"]["D1"], "completed")
            self.assertEqual(len(state["events"]), 4)
            with self.assertRaises(ValueError):
                p51.workflow_action(c, "D1", "complete")
            restored = app.ST.Store(str(Path(d) / "restored")).import_zip(c.export())
            self.assertEqual(p51.workflow_state(restored)["steps"]["D1"], "completed")

    def test_readonly_cancel_requests_graceful_stop(self):
        with tempfile.TemporaryDirectory() as d:
            c = app.ST.Store(d).create('P51')
            p51.ACTIVE = None
            with patch.object(p51.subprocess, 'Popen') as spawn:
                proc = spawn.return_value
                proc.poll.return_value = None
                started = p51.start_recording(c, 'COM4', 0, 5, 0,
                                               'I approve read-only recording on COM4')
                stopped = p51.stop_recording()
                self.assertEqual(stopped['method'], 'graceful_stop_file')
                self.assertTrue((Path(c.session(started['session']).dir)/'STOP_REQUESTED').exists())
                proc.terminate.assert_not_called()
            p51.ACTIVE = None

    def test_background_finalization_without_browser_poll(self):
        import threading
        with tempfile.TemporaryDirectory() as d:
            c = app.ST.Store(d).create('P51')
            session = c.new_session('p51-read-only', {'kind': 'p51-r2'}, {})
            path = Path(session.dir)
            (path/'recorder.log').write_text('done')
            (path/'recording').mkdir()
            (path/'recording'/'summary.json').write_text('{"integrity":"complete"}')
            (path/'recording'/'usb.raw').write_bytes(b'P,')
            class Process:
                def __init__(self): self.done = threading.Event()
                def poll(self): return 0 if self.done.is_set() else None
                def wait(self): self.done.wait(); return 0
            process = Process()
            job = {'process': process, 'collection': c.id, 'session': session.id,
                   'session_obj': session, 'path': session.dir, 'finalized': False,
                   'lock': threading.Lock()}
            session.set_status('running')
            thread = threading.Thread(target=p51._finalize_when_done, args=(job, p51.status))
            thread.start()
            process.done.set()
            thread.join(2)
            self.assertFalse(thread.is_alive())
            self.assertEqual(session.meta()['status'], 'finished')
            self.assertEqual(session.meta()['integrity'], 'complete')

    def test_application_restart_marks_running_session_interrupted(self):
        with tempfile.TemporaryDirectory() as d:
            store = app.ST.Store(d)
            c = store.create('restart')
            s = c.new_session('guided-experiment', {'kind': 'hdng-rx'}, {})
            s.set_status('running')
            self.assertEqual(app.recover_interrupted_sessions(store), 1)
            self.assertEqual(s.meta()['status'], 'interrupted')
            self.assertEqual(app.recover_interrupted_sessions(store), 0)

    def test_guided_port_ownership_blocks_other_workflows(self):
        with tempfile.TemporaryDirectory() as d:
            app.APP['store'] = app.ST.Store(d)
            c = app.APP['store'].create('P51')
            class Guided:
                link = object()
            app.APP['guided'] = Guided()
            try:
                with self.assertRaises(app.ApiError):
                    app.api('POST', '/api/p51/record', {}, {'collection': c.id})
                with self.assertRaises(app.ApiError):
                    app.start_session(c, {'mode': 'sim', 'world': 'demo250k'})
            finally:
                app.APP['guided'] = None

    def test_simulated_control_api_requires_all_four_confirmations(self):
        with tempfile.TemporaryDirectory() as d:
            store = app.ST.Store(d); c = store.create("P51")
            old = app.APP.get("store"); app.APP["store"] = store
            try:
                base = {"collection": c.id, "baseline_seconds": 1, "capture_seconds": 1,
                        "confirm": "I authorize a simulated aircraft-off A0 experiment"}
                for conf in (None, {"P": True, "M": True, "R": True}, {"P": True, "M": True, "R": True, "F": "yes"}):
                    with self.assertRaisesRegex(app.ApiError, "confirmations"):
                        app.api("POST", "/api/control-simulator/start", {}, dict(base, confirmations=conf))
                with self.assertRaisesRegex(app.ApiError, "preset"):
                    app.api("POST", "/api/control-simulator/start", {},
                            dict(base, confirmations={k: True for k in "PMRF"}, preset=10))
            finally:
                app.APP["store"] = old

    def test_superseded_control_is_refused_by_default(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {p51.SUPERSEDED_ENV: ""}):
            c = app.ST.Store(d).create("P51")
            p51.CONTROL_ACTIVE = None
            approval = "I confirm aircraft OFF, motors disconnected, throttle low, and authorize A0 RF on COM4"
            with patch.object(p51.subprocess, "Popen") as spawn:
                with self.assertRaisesRegex(ValueError, "superseded"):
                    p51.start_control(c, "COM4", 1, 1, approval)
                spawn.assert_not_called()

    def test_control_requires_approval_and_emergency_stop_is_signalled(self):
        # The preserved (superseded) implementation, explicitly re-enabled so its gates stay tested.
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {p51.SUPERSEDED_ENV: "1"}):
            c = app.ST.Store(d).create("P51")
            p51.CONTROL_ACTIVE = None
            with patch.object(p51.subprocess, "Popen") as spawn:
                with self.assertRaises(ValueError):
                    p51.start_control(c, "COM4", 1, 1, "yes")
                spawn.assert_not_called()
                process = spawn.return_value
                process.poll.return_value = None
                approval = "I confirm aircraft OFF, motors disconnected, throttle low, and authorize A0 RF on COM4"
                started = p51.start_control(c, "COM4", 1, 1, approval)
                self.assertTrue(started["running"])
                self.assertEqual(spawn.call_args.args[0][1], str(p51.CONTROL_RUNNER))
                p51.stop_control()
                self.assertTrue((Path(c.session(started["session"]).dir) / "STOP_REQUESTED").exists())
            p51.CONTROL_ACTIVE = None


if __name__ == "__main__":
    unittest.main()
