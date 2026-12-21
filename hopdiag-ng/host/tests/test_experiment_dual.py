import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for part in ('capture_ng','irx4','hdcoll'):
    sys.path.insert(0, str(ROOT/'hopdiag-ng/host'/part))
from frames import decode_line
from experiment_live import LiveExperiment
from simmodule import SimModule, SimTransport, replay_line_source
from store import Store


class DualTest(unittest.TestCase):
    def test_two_verified_receivers_retune_after_shared_a0(self):
        fixture = ROOT/'hopdiag-ng/tests/fixtures/c1_hw_20261219/P51-R2-20261220-105630/captures/A048.lines'
        a0 = [line for line in fixture.read_text().splitlines() if line.startswith('@raw') and
              decode_line(line)['class']=='bind_a0'][:30]
        self.assertGreaterEqual(len(a0), 20)
        op = (ROOT/'hopdiag-ng/tests/fixtures/c1_hw_20261219/P51-R2-20261220-105630/captures/A079.lines').read_text().splitlines()[0]
        src1 = [(200_000+i*15_910, line) for i,line in enumerate(a0)]
        src2 = src1 + [(800_000, op)]
        m1 = SimModule(replay_line_source(src1), host_t0=0)
        m2 = SimModule(replay_line_source(src2), host_t0=0)
        t1, t2 = SimTransport(m1), SimTransport(m2)
        with tempfile.TemporaryDirectory() as td:
            c=Store(td).create('two receiver simulation')
            s=c.new_session('guided-experiment', {'kind':'SIMULATED'}, {})
            d=json.loads((ROOT/'p51-v13/contributor-r2-run/p51_transition_capture.experiment.json').read_text())
            e=LiveExperiment(s,d,'SIM1',open_transport=t1.factory,secondary_port='SIM2',open_secondary=t2.factory,
                             now=t1.clock,reader_clock=t1.clock,secondary_clock=t2.clock)
            try:
                self.assertTrue(e.connect()['secondary_connected'])
                self.assertEqual(e.choose('D',optional=True)['phase'],'awaiting_record')
                e.record();e.now_prompt()
                deadline=time.monotonic()+2
                while time.monotonic()<deadline and not e.view().get('alignment'): time.sleep(.02)
                self.assertNotEqual(e.view()['retune'],'r2_on_ch21')
                self.assertNotEqual(e.view()['alignment']['status'],'valid')
                self.assertIsNone(e.view()['alignment']['drift_ppm'])
                time.sleep(.55)
                state=e.finish()
                self.assertEqual(len(s.index()),2)
                self.assertIn('/',state['runs'][0]['capture'])
                evidence=state['runs'][0]['alignment_evidence']
                self.assertEqual(len(evidence['captures']),2)
                self.assertTrue(all(len(x['lines_sha256'])==64 for x in evidence['captures']))
                self.assertNotEqual(evidence['result']['status'],'valid')
                self.assertEqual(evidence['format'],'hdng-alignment-evidence/2')
                self.assertEqual(evidence['result']['format'],'hdng-alignment/2')
                self.assertFalse(evidence['bounds']['timestamp_error_us']['validated'])
                self.assertIsNone(evidence['monitor_error'])
                self.assertTrue(c.verify()['ok'])
            finally:
                e.close()

    def _run(self, src1, src2, *, wait=3.0, patch=None):
        m1 = SimModule(replay_line_source(src1), host_t0=0); m2 = SimModule(replay_line_source(src2), host_t0=0)
        t1, t2 = SimTransport(m1), SimTransport(m2)
        td = tempfile.TemporaryDirectory()
        c=Store(td.name).create('two receiver simulation')
        s=c.new_session('guided-experiment', {'kind':'SIMULATED'}, {})
        d=json.loads((ROOT/'p51-v13/contributor-r2-run/p51_transition_capture.experiment.json').read_text())
        e=LiveExperiment(s,d,'SIM1',open_transport=t1.factory,secondary_port='SIM2',open_secondary=t2.factory,
                         now=t1.clock,reader_clock=t1.clock,secondary_clock=t2.clock)
        import experiment_live
        saved = experiment_live.DA.compute
        if patch: experiment_live.DA.compute = patch
        try:
            e.connect(); e.choose('D',optional=True); e.record(); e.now_prompt()
            deadline=time.monotonic()+wait; last=None
            while time.monotonic()<deadline:
                last=e.view(); time.sleep(.05)
            return e, last, td
        finally:
            experiment_live.DA.compute = saved

    def test_conditional_alignment_never_retunes(self):
        recs=[l for l in (ROOT/'hopdiag-ng/tests/fixtures/c1_hw_20261219/P51-R2-20261220-105630/captures/A048.lines').read_text().splitlines() if l.startswith('@raw')]
        keep=[l for l in recs if decode_line(l)['class'] in ('bind_a0','bind_a1')][-60:]   # A0 run into A1, no ACK
        src=[(200_000+i*15_919, l) for i,l in enumerate(keep)]
        e, v, td = self._run(src, list(src))
        try:
            self.assertEqual(v['alignment']['status'],'conditional', v['alignment']['reason'])
            self.assertFalse(v['alignment']['authorises_automatic_action'])
            self.assertEqual(v['retune'],'blocked_conditional_alignment')
        finally:
            e.close(); td.cleanup()

    def test_monitor_failure_is_visible_and_fails_closed(self):
        def boom(*a, **k): raise RuntimeError('injected failure')
        recs=[l for l in (ROOT/'hopdiag-ng/tests/fixtures/c1_hw_20261219/P51-R2-20261220-105630/captures/A048.lines').read_text().splitlines() if l.startswith('@raw')][:40]
        src=[(200_000+i*15_919, l) for i,l in enumerate(recs)]
        e, v, td = self._run(src, list(src), wait=1.5, patch=boom)
        try:
            self.assertIn('injected failure', v['monitor_error'])
            self.assertEqual(v['retune'],'monitor_failed_no_retune')
            self.assertEqual(v['alignment']['status'],'invalid')
        finally:
            e.close(); td.cleanup()


if __name__=='__main__': unittest.main()
