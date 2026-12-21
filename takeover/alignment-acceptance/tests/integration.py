#!/usr/bin/env python3
"""Integration probes through the real LiveExperiment with two SIMULATED receivers (no port, no hardware)."""
import json, sys, tempfile, time
from pathlib import Path
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[2]
for p in ('capture_ng', 'irx4', 'hdcoll'): sys.path.insert(0, str(ROOT/'hopdiag-ng/host'/p))
from frames import decode_line
import experiment_live as EL, dual_alignment as D
from simmodule import SimModule, SimTransport, replay_line_source
from store import Store
FX = ROOT/'hopdiag-ng/tests/fixtures/c1_hw_20261219/P51-R2-20261220-105630/captures/A048.lines'
L = [(decode_line(l), l) for l in FX.read_text().splitlines() if l.startswith('@raw')]
seq = [d['class'] for d, _ in L]; ia1 = seq.index('bind_a1'); iack = seq.index('bind_ack_empty')
out = {'A048_order': {'index_first_ack': iack, 'index_first_a1': ia1, 'ack_before_first_a1_us': L[ia1][0]['t_us']-L[iack][0]['t_us'], 'tail_classes': seq[-14:]}}
sel = L[max(0, iack-70):]; t0 = sel[0][0]['t_us']
real = [(200_000+d['t_us']-t0, l) for d, l in sel]; noack = [(t, l) for (t, l), (d, _) in zip(real, sel) if d['class'] != 'bind_ack_empty']
exp = json.loads((ROOT/'p51-v13/contributor-r2-run/p51_transition_capture.experiment.json').read_text())
orig = D.resolve
def calibrated(on):
    """what the system would do if every bound had been measured and marked validated"""
    D.TIMESTAMP_ERROR['validated'] = on; D.DRIFT_BOUND['validated'] = on
    def f(*a, **k):
        q = orig(*a, **k)
        if on and q['exclusion']: q['exclusion'] = {**q['exclusion'], 'validated': True}
        return q
    D.resolve = f
def go(name, s1, s2, cal, wait=6):
    calibrated(cal)
    m = [SimModule(replay_line_source(s), host_t0=0) for s in (s1, s2)]; t = [SimTransport(z) for z in m]
    with tempfile.TemporaryDirectory() as td:
        c = Store(td).create('acceptance simulation'); s = c.new_session('guided-experiment', {'kind': 'SIMULATED'}, {})
        e = EL.LiveExperiment(s, exp, 'SIM1', open_transport=t[0].factory, secondary_port='SIM2', open_secondary=t[1].factory, now=t[0].clock, reader_clock=t[0].clock, secondary_clock=t[1].clock)
        try:
            e.connect(); e.choose('D', optional=True); e.record(); e.now_prompt(); end = time.monotonic()+wait
            while time.monotonic() < end and e.view()['retune'] not in ('r2_on_ch21', 'ack_before_shared_threshold'): time.sleep(.05)
            v = e.view(); f = e.finish(); run = f['runs'][0]; ev = run['alignment_evidence']
            out[name] = dict(calibrated=cal, retune=v['retune'], live_status=(v['alignment'] or {}).get('status'), live_reason=((v['alignment'] or {}).get('reason') or '')[:140],
                             post_hoc_status=ev['result']['status'], post_hoc_reason=ev['result']['reason'], post_hoc_bind_frames=[z['bind_frames'] for z in ev['result'].get('receivers_observed', [])], authorises=ev['result'].get('authorises_automatic_action'), run_valid=run['valid'],
                             evidence_keys=sorted(ev), result_has_input_hash='sha256' in json.dumps(ev['result']), captures=ev['captures'], capture_integrity=[z.get('quality', {}).get('integrity') for z in s.index()],
                             store_verify=c.verify()['ok'])
        finally: e.close(); calibrated(False)
    print(name, json.dumps({k: v for k, v in out[name].items() if k != 'captures'})[:560])
go('L1_real_order_today', real, real, False); go('L2_real_order_fully_calibrated', real, real, True); go('L3_no_ack_fully_calibrated', noack, noack, True); go('L4_no_ack_today', noack, noack, False)
print(out['A048_order'])
(HERE.parent/'results/integration.json').write_text(json.dumps(out, indent=1, default=str))
