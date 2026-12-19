"""Historical payload assessment fixtures, using the published corpus manifest.
Read-only sources; selected profiles are explicit hypotheses, never file labels.
"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'host/hdcoll'), str(ROOT / 'host/tx'), str(ROOT / 'host/imports')]
import store
import bridge
import protocol_spec as spec
import flow
import formats

manifest = json.loads(subprocess.check_output(['git', 'show', '3ad89dc:hopdiag-ng/corpus/REAL_CAPTURE_MANIFEST.json'], cwd=ROOT))
items = [i for i in manifest['items'] if i['evidence_level'] == 'decoded-payload' and not i.get('duplicate_of')]
# Three additional historical files distinct from the two existing F35/F22 regression inputs.
choices = ['801_10367910_J20.log', '1103_19653584_su35_planeoff.txt', '1120_3115263599_Pencilvestr.txt']
root = Path(tempfile.mkdtemp(prefix='hdng_historical_assessment_'))
c = store.Store(str(root)).create('Additional recorded payload assessment')
for index, name in enumerate(choices):
    item = next(i for i in items if i['path'].endswith('/' + name))
    data = subprocess.check_output(['git', 'show', '3ad89dc:' + item['path']], cwd=ROOT)
    assert bridge.sha(data) == item['sha256']
    path = root / ('anonymous-%d.txt' % index)
    path.write_bytes(data)
    session = flow.import_dump(c, str(path), user_labels='unverified-name')
    report = spec.assess(session, Path(session.latest_analysis()).name, 'sgf22_j20')
    assert report['source']['evidence_level'] == 'payload'
    assert report['decision'] == 'source-regression-only' and report['candidate'] is None
    assert report['identification']['unknown_alternative']
    assert any(m['property'] == 'framing' and 'offline-candidate' in m['blocks'] for m in report['missing_information'])
    print(name, 'payload-only; alternatives', len(report['identification']['consistent']), 'missing', len(report['missing_information']))
# Archive member hashes are recorded without treating unsupported Enhanced logs as parsed by RX.
archive = next(i for i in manifest['items'] if i['path'].endswith('SAYZON_F35_REDISCOVERED_XN297DUMP_LOGS_20261002-03.zip'))
with zipfile.ZipFile(ROOT.parent / archive['path']) as zipped:
    members = [i for i in items if i['source'].get('archive_path') == archive['path']]
    for item in members:
        assert bridge.sha(zipped.read(item['source']['member'])) == item['sha256']
print('Verified additional archive capture hashes:', len(members), '(payload-level; current RX parser integration pending)')
assert c.verify()['ok']
