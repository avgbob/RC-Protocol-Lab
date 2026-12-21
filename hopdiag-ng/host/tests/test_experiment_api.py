import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for part in ('app', 'host/capture_ng', 'host/irx4', 'host/hdcoll'):
    sys.path.insert(0, str(ROOT / 'hopdiag-ng' / part))
import hdng_app as app
from simmodule import SimModule, SimTransport, raw_line_source
from store import Store


class ExperimentApiTest(unittest.TestCase):
    def test_full_receive_only_api_and_export(self):
        with tempfile.TemporaryDirectory() as td:
            app.APP['store'] = Store(td)
            coll = app.APP['store'].create('passive study')
            mod = SimModule(raw_line_source(120, 0, 10_000_000, ch=28), host_t0=0)
            tr = SimTransport(mod)
            old = app.L.SerialTransport
            app.L.SerialTransport = lambda port: tr.factory()
            try:
                stem = '/api/experiments/p51-a1-to-control-transition-v1/live'
                x = app.api('POST', stem, {}, {'collection': coll.id, 'port': 'COM4', 'props_off': True,
                                               'confirm': 'I approve receive-only capture on COM4'})
                self.assertEqual(x['instrument']['tx'], 'never')
                path = f'{stem}/{coll.id}/{x["session"]}'
                a = lambda name: app.api('POST', path, {}, {'action': name})
                self.assertEqual(a('choose')['assignment']['channel'], 28)
                a('record')
                a('now')
                time.sleep(.2)
                result = a('finish')
                self.assertEqual(len(result['runs']), 1)
                self.assertEqual(len(coll.session(x['session']).index()), 1)
                self.assertEqual(app.api('GET', path, {}, {})['runs'], result['runs'])
                a('pause')
                self.assertEqual(a('stop')['phase'], 'stopped')
                self.assertTrue(coll.verify()['ok'])
                package = coll.export()
                self.assertTrue(Path(package).is_file())
            finally:
                app.L.SerialTransport = old
                if app.APP.get('guided'):
                    app.APP['guided'].close()
                    app.APP['guided'] = None


if __name__ == '__main__': unittest.main()
