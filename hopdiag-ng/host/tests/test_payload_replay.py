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
assert len(fixtures) == 19
assert sum(f['parsed'] for f in fixtures) == 1808
assert sum(f['malformed'] for f in fixtures) == 0
assert sum(len(f['sources']) for f in fixtures) == 23
scenarios = [s for f in fixtures for s in f['scenarios']]
assert len(scenarios) == 8
for scenario in scenarios:
    events = scenario['events']
    assert scenario['level'] == 'payload'
    assert len(events) >= 8 and events[0]['at_us'] == 0
    assert all(a['at_us'] <= b['at_us'] and a['line'] < b['line'] for a, b in zip(events, events[1:]))
    assert scenario['drop_every_fourth'] == [event for i, event in enumerate(events, 1) if i % 4]
print('Frozen replay verified: 19 unique dumps, 1808 records, 8 observed arrival scenarios and 8 loss variants')

# The lab corpus has independently sealed decompressed transcript hashes and operator states.
sys.path.insert(0, str(ROOT / 'hopdiag-ng/host/passive'))
from corpus import load_corpus

for directory in sorted((ROOT / 'hopdiag-ng/tests/acceptance_corpus').iterdir()):
    manifest, segments = load_corpus(str(directory))
    assert segments and all('state' in segment.config for segment in segments)
    print(directory.name, len(manifest['sources']), 'sealed transcripts,', len(segments), 'segments')
