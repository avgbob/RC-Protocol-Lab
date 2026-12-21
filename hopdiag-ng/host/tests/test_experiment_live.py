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
