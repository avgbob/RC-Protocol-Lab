"""Single-instrument-first requirement (operator 2026-12-21 18:30; SINGLE_INSTRUMENT_ARCHITECTURE.md).

One compatible MultiProtocol module must be sufficient for every core workflow. Supplementary instruments (a second
IRX4, a Sonoff) are optional: their absence is never an error, an incomplete setup or a readiness failure.
These checks fail if a core path starts to depend on a second instrument, or if the GUI presents a missing optional
instrument as a problem."""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for part in ('capture_ng', 'irx4', 'hdcoll'):
    sys.path.insert(0, str(ROOT / 'hopdiag-ng/host' / part))
from experiment_live import LiveExperiment          # noqa: E402
from experiment_plan import recommend_next          # noqa: E402
from simmodule import SimModule, SimTransport, raw_line_source  # noqa: E402
from store import Store                             # noqa: E402

DEF = ROOT / 'p51-v13/contributor-r2-run/p51_transition_capture.experiment.json'
UI = ROOT / 'hopdiag-ng/app/ui.html'


class CorePathIsSingleInstrument(unittest.TestCase):
    def test_every_required_step_uses_one_instrument(self):
        d = json.loads(DEF.read_text())
        for s in d['steps']:
            if len(s['instruments']) > 1:
                self.assertTrue(s.get('optional'), f"step {s['id']} needs {len(s['instruments'])} instruments but is not optional")

    def test_adaptive_decision_never_recommends_a_multi_instrument_step(self):
        d = json.loads(DEF.read_text())
        multi = {s['id'] for s in d['steps'] if len(s['instruments']) > 1}
        valid = lambda order: {'order': order, 'valid': True, 'signature': 'x'}
        for step in [s['id'] for s in d['steps']]:
            for runs in ([], [valid('transmitter_first')], [valid('transmitter_first'), valid('aircraft_first')] * 3):
                dec = recommend_next(d, step, runs)
                if step not in multi:
                    self.assertNotIn(dec.get('step'), multi, (step, dec))

    def test_live_experiment_without_second_port(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = Store(tmp).create('one instrument').new_session('guided-experiment', {'kind': 'sim-hdng-rx'}, {'port': 'SIM'})
            tr = SimTransport(SimModule(raw_line_source(100, 0, 10_000_000, ch=28), host_t0=0), speed=1)
            e = LiveExperiment(s, json.loads(DEF.read_text()), 'SIM', open_transport=tr.factory, now=tr.clock, reader_clock=tr.clock)
            try:
                v = e.connect()
                self.assertEqual(v['instrument']['tx'], 'never')
                self.assertFalse(e.view()['secondary_requested'])
                with self.assertRaisesRegex(ValueError, 'second verified receive-only instrument'):
                    e.choose('D', optional=True)        # the optional study says what it needs, and nothing else changes
                e.choose('A')
                self.assertEqual(e.view()['phase'], 'awaiting_record')
            finally:
                e.close()


class GuiTreatsOptionalInstrumentsAsOptional(unittest.TestCase):
    def setUp(self):
        self.ui = UI.read_text()

    def test_no_missing_optional_instrument_message(self):
        self.assertNotIn('No Sonoff dongle candidate found', self.ui)

    def test_second_instrument_status_only_when_requested(self):
        i = self.ui.index('Second instrument (study D)')
        self.assertIn('v.secondary_requested?', self.ui[i - 120:i])
        self.assertNotRegex(self.ui, r'<b>Second instrument:</b> \$\{v\.secondary_connected')

    def test_two_receiver_caveat_is_scoped_to_study_d(self):
        self.assertIsNone(re.search(r'Two-receiver clock accuracy is unvalidated', self.ui))
        self.assertIn('One receive-only instrument is enough for every step except the optional two-receiver study D', self.ui)


if __name__ == '__main__':
    unittest.main(verbosity=1)
