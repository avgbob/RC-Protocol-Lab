import hashlib
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from control_experiment import simulate, recommend


class ControlExperimentTest(unittest.TestCase):
    def test_full_simulated_lifecycle_and_export(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)/'run'
            s = simulate(out, authorized=True)
            self.assertEqual(s['status'], 'completed')
            self.assertEqual(s['provenance'], 'SIMULATED')
            self.assertIn('SIM_P51_CTRL_2', s['capabilities'])
            self.assertEqual(s['requested'], {'rx': 0, 'baseline_option': 1, 'logged_option': 0})
            self.assertEqual([r['option'] for r in s['runs']], [1, 0])
            self.assertEqual(s['effective']['run'], 0)
            self.assertTrue(s['integrity']['transport_complete'])
            self.assertTrue(s['integrity']['evidence_sufficient_for_a0'])
            self.assertEqual(s['next']['id'], 'review_before_aircraft_on')
            self.assertFalse(s['next']['automatic_rf'])
            with zipfile.ZipFile(s['archive']) as z:
                for line in z.read('SHA256SUMS.txt').decode().splitlines():
                    digest, name = line.split('  ', 1)
                    self.assertEqual(hashlib.sha256(z.read(name)).hexdigest(), digest)
            self.assertEqual(json.loads((out/'summary.json').read_text())['status'], 'completed')

    def test_approval_and_adaptive_evidence_limits(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)/'no-run'
            with self.assertRaises(PermissionError): simulate(out, authorized=False)
            self.assertFalse(out.exists())
        self.assertEqual(recommend({'capture_usable': False})['id'], 'inspect_capture_integrity')
        self.assertEqual(recommend({'capture_usable': True, 'experiments': []})['id'], 'repeat_aircraft_off_a0')

    def test_emergency_stop_preserves_error_summary(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)/'cancelled'
            with self.assertRaises(Exception): simulate(out, authorized=True, cancel=lambda: True)
            summary = json.loads((out/'summary.json').read_text())
            self.assertEqual(summary['status'], 'error')
            self.assertTrue((out/'usb.raw').exists())


if __name__ == '__main__': unittest.main()
