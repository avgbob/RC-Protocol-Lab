import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for part in ('capture_ng', 'irx4', 'hdcoll'):
    sys.path.insert(0, str(ROOT / 'hopdiag-ng/host' / part))
from experiment_live import LiveExperiment
from simmodule import SimModule, SimTransport, raw_line_source
from store import Store


class LiveTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.coll = Store(self.tmp.name).create('guided experiment')
        self.s = self.coll.new_session('guided-experiment', {'kind': 'sim-hdng-rx'}, {'port': 'SIM'})
        self.d = json.loads((ROOT / 'p51-v13/contributor-r2-run/p51_transition_capture.experiment.json').read_text())
        mod = SimModule(raw_line_source(100, 0, 10_000_000, ch=28), host_t0=0)
        self.tr = SimTransport(mod, speed=1)
        self.e = LiveExperiment(self.s, self.d, 'SIM', open_transport=self.tr.factory,
                                now=self.tr.clock, reader_clock=self.tr.clock)

    def tearDown(self):
        if self.e.link:
            self.e.close()
        self.tmp.cleanup()

    def test_run_and_persistence(self):
        self.assertEqual(self.e.connect()['instrument']['tx'], 'never')
        self.e.choose()
        self.e.record()
        self.e.now_prompt()
        time.sleep(.25)
        v = self.e.finish()
        self.assertEqual(v['phase'], 'awaiting_setup')
        self.assertEqual(len(v['runs']), 1)
        self.assertEqual(len(self.s.index()), 1)
        rec, lines = self.s.capture('A001')
        self.assertGreater(len(lines), 0)
        self.assertEqual(rec['request']['power_on_order'], 'transmitter_first')
        self.assertEqual(rec['provenance'], 'LIVE-UNVALIDATED')
        self.assertTrue(self.coll.verify()['ok'])
        self.e.pause()
        self.assertEqual(self.e.view()['phase'], 'paused')
        self.assertEqual(json.loads((Path(self.s.dir)/'experiment_state.json').read_text())['runs'], v['runs'])

    def test_disconnect_reconnect_degrades_capture(self):
        self.e.connect()
        self.e.choose()
        self.e.record()
        self.e.now_prompt()
        time.sleep(.08)
        self.tr.cut()
        time.sleep(.24)
        result = self.e.finish()
        rec, _ = self.s.capture('A001')
        self.assertFalse(result['runs'][0]['valid'])
        self.assertGreaterEqual(rec['quality']['loss'].get('disconnects', 0), 1)
        # A subsequent run must reverify the new epoch before choosing.
        self.assertEqual(self.e.choose()['phase'], 'awaiting_record')
        self.assertEqual(self.e.verified_epoch, self.e.link.reader.epoch)

    def test_duration_limit_finishes_without_browser_poll(self):
        self.d['steps'][0]['capture']['max_seconds'] = .15
        self.e = LiveExperiment(self.s, self.d, 'SIM', open_transport=self.tr.factory,
                                now=self.tr.clock, reader_clock=self.tr.clock)
        self.e.connect()
        self.e.choose()
        self.e.record()
        self.e.now_prompt()
        time.sleep(.85)  # no browser request; timer owns finalization
        self.assertEqual(len(self.s.index()), 1)
        self.assertEqual(self.e.view()['runs'][0]['reason'], 'duration_limit')

    def test_browser_closure_does_not_stop_reader(self):
        self.e.connect()
        self.e.choose()
        self.e.record()
        self.e.now_prompt()
        before = self.e.view()['reader_stats']['bytes']
        time.sleep(.15)  # no UI calls: the reader is independent of the page
        self.assertGreater(self.e.view()['reader_stats']['bytes'], before)
        self.e.finish()

    def test_partial_tail_is_preserved_at_close(self):
        self.e.connect()
        self.e.link.reader.core.feed(b'@raw 123 28 deadbeef', self.tr.clock())
        self.tr.cut()
        time.sleep(.03)
        state = self.e.close()
        self.assertFalse(state['transport_tail_clean'])
        self.assertEqual(state['partial_lines'], 1)
        self.assertIn('deadbeef', (Path(self.s.dir)/'raw_store.jsonl').read_text())
        self.assertFalse(self.s.meta()['transport_tail_clean'])

    def test_interrupted_run_recovery(self):
        self.e.connect()
        self.e.choose()
        self.e.record()
        self.e.now_prompt()
        # Simulate a process restart: durable state is loaded, incomplete run is not counted.
        recovered = LiveExperiment(self.s, self.d, 'SIM', open_transport=self.tr.factory,
                                   now=self.tr.clock, reader_clock=self.tr.clock)
        self.assertEqual(recovered.view()['phase'], 'paused')
        self.assertEqual(recovered.view()['interrupted_phase'], 'recording')
        self.assertEqual(recovered.view()['runs'], [])
        self.e.close()
        self.e = recovered


if __name__ == '__main__': unittest.main()
