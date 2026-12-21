import importlib.util
import json
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT/'p51-v13/consolidated-build-r2/bench_recorder.py'


class SilentPort:
    def __init__(self, *args, **kw): pass
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def read(self, n):
        time.sleep(.005)
        return b''


class RecorderLifecycleTest(unittest.TestCase):
    def test_graceful_stop_retains_summary(self):
        spec = importlib.util.spec_from_file_location('bench_recorder_for_test', SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        original_serial = sys.modules.get('serial')
        original_argv = sys.argv
        sys.modules['serial'] = types.SimpleNamespace(Serial=SilentPort, SerialException=OSError)
        try:
            with tempfile.TemporaryDirectory() as td:
                out = Path(td)/'recording'; stop = Path(td)/'STOP_REQUESTED'
                sys.argv = [str(SCRIPT), '--port', 'COM4', '--seconds', '5', '--drain-seconds', '.05',
                            '--rx', '0', '--option', '0', '--out', str(out), '--stop-file', str(stop), '--skip-hash']
                timer = threading.Timer(.04, stop.touch)
                timer.start()
                module.main()
                timer.join()
                summary = json.loads((out/'summary.json').read_text())
                self.assertTrue(summary['operator_cancelled'])
                self.assertEqual(summary['integrity'], 'incomplete_evidence')
                self.assertTrue((out/'usb.raw').is_file())
        finally:
            sys.argv = original_argv
            if original_serial is None: sys.modules.pop('serial', None)
            else: sys.modules['serial'] = original_serial


if __name__ == '__main__': unittest.main()
