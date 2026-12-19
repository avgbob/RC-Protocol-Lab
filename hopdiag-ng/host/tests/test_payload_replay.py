"""Regression checks for frozen real-payload replay and simulated packet loss."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'hopdiag-ng/tools'))
from build_payload_replay import build

expected = json.loads((ROOT / 'hopdiag-ng/corpus/PAYLOAD_REPLAY.json').read_text())
assert build() == expected
fixtures = expected['fixtures'].values()
assert len(fixtures) == 20
assert sum(f['parsed'] for f in fixtures) == 31407
assert sum(f['malformed'] for f in fixtures) == 1
assert sum(len(f['sources']) for f in fixtures) == 24
scenarios = [s for f in fixtures for s in f['scenarios']]
assert len(scenarios) == 149
for scenario in scenarios:
    events = scenario['events']
    assert scenario['level'] == 'payload'
    assert len(events) >= 8 and events[0]['at_us'] == 0
    assert all(a['at_us'] <= b['at_us'] and a['line'] < b['line'] for a, b in zip(events, events[1:]))
    assert scenario['drop_every_fourth'] == [event for i, event in enumerate(events, 1) if i % 4]
print('Frozen replay verified: 20 unique dumps, 31407 records, 149 observed arrival scenarios and 149 loss variants')

# The lab corpus has independently sealed decompressed transcript hashes and operator states.
sys.path.insert(0, str(ROOT / 'hopdiag-ng/host/passive'))
from corpus import load_corpus

for directory in sorted((ROOT / 'hopdiag-ng/tests/acceptance_corpus').iterdir()):
    manifest, segments = load_corpus(str(directory))
    assert segments and all('state' in segment.config for segment in segments)
    print(directory.name, len(manifest['sources']), 'sealed transcripts,', len(segments), 'segments')

# Preservation excerpt: verify original bytes and the failure/zero-payload cases.
import hashlib
import formats
source = ROOT / 'hopdiag-ng/corpus/recovered_dec13/dec13_134425_head60.txt'
assert hashlib.sha256(source.read_bytes()).hexdigest() == '3b3f65096e0ea651e5c97ad916a73bc9760a7a9c427e90fd0ef1ad2b04838d02'
norm = formats.XN297EnhancedText().parse(source.read_text())
assert norm['quality']['parsed'] == 56 and norm['quality']['rejected'] == 4
assert any(r['data'] == '' for r in norm['records'])
assert all(r['dt_us'] is None for r in norm['records'] if r['line'] - 1 in {e['line'] for e in norm['rejected']})

archive = expected['archive']['members']
assert len(archive) == 35
assert sum('quality' in m for m in archive) == 32
assert sum(m.get('quality', {}).get('parsed', 0) for m in archive) == 112173
assert sum(m.get('quality', {}).get('malformed', 0) for m in archive) == 1
assert sum(bool(m.get('scenario')) for m in archive) == 32
for member in archive:
    if scenario := member.get('scenario'):
        assert 8 <= len(scenario['events']) <= 64
        assert scenario['drop_every_fourth'] == [e for i, e in enumerate(scenario['events'], 1) if i % 4]
print('Recovery ZIP: 35 original member hashes verified, 32 parsed, 3 unsupported or notes')
