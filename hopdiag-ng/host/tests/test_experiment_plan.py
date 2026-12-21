import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / 'hopdiag-ng/host/capture_ng'), str(ROOT / 'hopdiag-ng/host/irx4')]
from experiment_plan import validate, next_run, recommend_next
from link import check_command


class PlanTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = validate(json.loads((ROOT / 'p51-v13/contributor-r2-run/p51_transition_capture.experiment.json').read_text()), check_command)

    def test_allowlist_and_workload(self):
        self.assertEqual(next_run(self.d, 'A', [])['order'], 'transmitter_first')
        r = [{'step': 'A', 'order': o, 'valid': True, 'signature': 'x'} for o in self.d['factors']['power_on_order']]
        self.assertEqual(next_run(self.d, 'A', r)['state'], 'sufficient')
        self.assertEqual(self.d['steps'][-1]['blind'].startswith('three of four'), True)

    def test_adaptive_stop(self):
        r = [{'step': 'B21', 'order': o, 'valid': True, 'signature': 'same'} for o in self.d['factors']['power_on_order'] for _ in range(2)]
        self.assertEqual(next_run(self.d, 'B21', r)['state'], 'sufficient')
        r[-1]['signature'] = 'different'
        self.assertEqual(next_run(self.d, 'B21', r)['state'], 'capture')
        self.assertEqual(next_run(self.d, 'B21', r + r[:2])['state'], 'max_reached')

    def test_required_advance_and_optional_opt_in(self):
        r = [{'step': 'A', 'order': o, 'valid': True, 'signature': 'same'} for o in self.d['factors']['power_on_order']]
        self.assertEqual(recommend_next(self.d, 'A', r)['step'], 'B21')
        b = [{'step': 'B21', 'order': o, 'valid': True, 'signature': 'same'} for o in self.d['factors']['power_on_order'] for _ in range(2)]
        self.assertEqual(recommend_next(self.d, 'B21', r+b)['state'], 'optional')
        self.assertEqual(next_run(self.d, 'B52', r+b)['state'], 'optional')
        self.assertEqual(next_run(self.d, 'B52', r+b, opt_in=True)['state'], 'capture')

    def test_invalid_capture_not_counted(self):
        r = [{'step': 'A', 'order': 'transmitter_first', 'valid': False, 'signature': 'x'}]
        self.assertEqual(next_run(self.d, 'A', r)['order'], 'transmitter_first')

    def test_reject_tx_command(self):
        d = json.loads(json.dumps(self.d))
        d['instrument_commands_used'].append('bind')
        with self.assertRaises(Exception): validate(d, check_command)


if __name__ == '__main__': unittest.main()
