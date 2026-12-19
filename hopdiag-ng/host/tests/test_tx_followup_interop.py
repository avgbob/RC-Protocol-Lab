"""TX missing evidence -> RX follow-up -> sealed reassessment (simulation only)."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'host/hdcoll'), str(ROOT / 'host/tx')]
import store
import runner
import followup
import protocol_spec as spec


def tree_hash(path):
    return {str(p.relative_to(path)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in Path(path).rglob('*') if p.is_file()}


controls = [('throttle', 'oneway'), ('steering', 'centred')]
c = store.Store(tempfile.mkdtemp(prefix='hdng_tx_feedback_')).create('TX feedback simulation', controls=controls)
parent = c.new_session('sim', {'kind': 'irx4-sim', 'world': 'demo250k'}, {'seconds': 2.0})
r = runner.Runner(parent, 'sim', controls=controls, seconds=2, world='demo250k', auto_operator=True)
r.run()
assert r.status == 'finished', r.error
before = tree_hash(Path(parent.dir))
initial = spec.assess(parent, Path(parent.latest_analysis()).name, 'two_motor_toy_aircraft')
assert initial['candidate'] is None
requests = followup.read_requests(initial)
assert requests and all(q['resolves'] and not q['request']['params'] for q in requests)
plan = followup.plan(requests, 'sim')
# without the parent's findings the planner may abstain instead of refusing (followup-plan/2; RX_TX_INTERFACE.md C5)
assert plan['actions'] and (plan['refused'] or plan['abstained']), plan
assert all(q['action']['engine'] in ('survey', 'rssitrace', 'rxraw', 'none') for q in plan['actions'])  # 'none': resolved from existing findings
child = c.new_session('sim', {'kind': 'irx4-sim', 'world': 'demo250k'}, {'seconds': 2.0, 'followup_of': parent.id})
r2 = runner.Runner(child, 'sim', controls=controls, seconds=2, world='demo250k', auto_operator=True,
                   parent=parent, followup=requests)
r2.run()
assert r2.status == 'finished', r2.error
assert tree_hash(Path(parent.dir)) == before
updated = spec.reassess(initial, child, Path(child.latest_analysis()).name)
assert updated['candidate'] is None and updated['source']['result_sha256'] != initial['source']['result_sha256']
assert updated['reassessment']['fresh_review_required']
assert updated['observations']['followup_evidence']['value']['results']
progress = updated['reassessment']['property_dispositions']
# every property still missing after the follow-up is accounted for by an RX refusal or an explicit RX abstention
abst = {a['resolves'] for a in updated['observations']['followup_evidence']['value'].get('abstained', [])}
assert all(p['refusals'] or p['property'] in abst for p in progress if p['disposition'] == 'still_missing'), progress
# acquisition success is not resolution: a property with data obtained may still be only inferred, never confirmed
assert any(p['evidence_obtained'] and p['finding_status'] != 'measured' for p in progress), progress
assert not any(p['resolution_confirmed'] for p in progress)
print('Acquisition success remains distinct from property resolution')
assert any(x['session'] == child.id for x in updated['observations']['followup_evidence']['captures'])
assert any(x['session'] == parent.id for o in updated['observations'].values() for x in o['captures'])
assert c.verify()['ok']
print('PASS: TX requests', len(requests), 'RX actions', len(plan['actions']), 'refused', len(plan['refused']),
      'new captures', len(child.index()), 'reassessment', updated['decision'])
print('Collection:', c.dir)
