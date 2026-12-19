"""Regression checks for frozen real-payload replay and simulated packet loss."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
from build_payload_replay import build, reanalysis, freeze_fixture
from corpus_sources import source_path, verified_bytes

expected = json.loads((ROOT / 'corpus/PAYLOAD_REPLAY.json').read_text())
assert build() == expected
fixtures = expected['fixtures'].values()
assert len(fixtures) == 51
assert sum(f['parsed'] for f in fixtures) == 143307
assert sum(f['malformed'] for f in fixtures) == 2
assert sum(len(f['sources']) for f in fixtures) == 56
scenarios = [s for f in fixtures for s in f['scenarios']]
assert len(scenarios) == 180
for scenario in scenarios:
    events = scenario['events']
    assert scenario['level'] == 'payload'
    assert len(events) >= 8 and events[0]['at_us'] == 0
    assert all(a['at_us'] <= b['at_us'] and a['line'] < b['line'] for a, b in zip(events, events[1:]))
    assert scenario['drop_every_fourth'] == [event for i, event in enumerate(events, 1) if i % 4]
print('Frozen replay verified: 51 unique dumps, 143307 records, 180 observed arrival scenarios and 180 loss variants')

# The lab corpus has independently sealed decompressed transcript hashes and operator states.
sys.path.insert(0, str(ROOT / 'host/passive'))
from corpus import load_corpus

for directory in sorted((ROOT / 'tests/acceptance_corpus').iterdir()):
    manifest, segments = load_corpus(str(directory))
    assert segments and all('state' in segment.config for segment in segments)
    print(directory.name, len(manifest['sources']), 'sealed transcripts,', len(segments), 'segments')

# Preservation excerpt: verify original bytes and the failure/zero-payload cases.
import hashlib
import formats
source = ROOT / 'corpus/recovered_dec13/dec13_134425_head60.txt'
assert hashlib.sha256(source.read_bytes()).hexdigest() == '3b3f65096e0ea651e5c97ad916a73bc9760a7a9c427e90fd0ef1ad2b04838d02'
norm = formats.XN297EnhancedText().parse(source.read_text())
assert norm['quality']['parsed'] == 56 and norm['quality']['rejected'] == 4
assert any(r['data'] == '' for r in norm['records'])
assert all(r['dt_us'] is None for r in norm['records'] if r['line'] - 1 in {e['line'] for e in norm['rejected']})

archive = expected['archive']['members']
manifest = json.loads((ROOT / 'corpus/REAL_CAPTURE_MANIFEST.json').read_text())
items = {item['path']: item for item in manifest['items']}
assert len(archive) == 38
assert sum('fixture_sha256' in m for m in archive) == 32
new = [m for m in archive if m['new_to_payload_corpus']]
assert len(new) == 31
assert sum(expected['fixtures'][m['fixture_sha256']]['parsed'] for m in new) == 111900
assert sum(expected['fixtures'][m['fixture_sha256']]['malformed'] for m in new) == 1
for member in archive:
    item = items[member['manifest_path']]
    assert item['sha256'] == member['sha256'] and item['source']['member'] == member['member']
    assert item['source']['archive_sha256'] == expected['archive']['sha256']
    if 'fixture_sha256' in member:
        fixture = expected['fixtures'][member['fixture_sha256']]
        assert item['path'] in fixture['sources']
        assert item['unverified_labels'] and item['source']['ledger_verified']
        assert item['evidence_level'] == 'decoded-payload'
        if member['new_to_payload_corpus']:
            assert len(fixture['scenarios']) == 1
            assert 8 <= len(fixture['scenarios'][0]['events']) <= 64
        else:
            assert member['duplicate_of'] and all(path in fixture['sources'] for path in member['duplicate_of'])
duplicates = [m for m in archive if m['duplicate_of']]
assert len(duplicates) == 1 and duplicates[0]['member'] == 'original_uploads/Pasted text(20261002-023406).txt'
assert duplicates[0]['sha256'] == 'ad513d4f3d6cfb2c1a52537a004b840e68ae23d70731f249b08fbfd899f3c2a8'
# Compare the exact repository blob, independent of Windows checkout conversion.
import zipfile
with zipfile.ZipFile(source_path(expected['archive']['path']), 'r') as zipped:
    duplicate_bytes = zipped.read(duplicates[0]['member'])
assert verified_bytes(items[duplicates[0]['duplicate_of'][0]]) == duplicate_bytes
# Reanalysis has its own version and deterministic digest; the v1 projection
# remains tied to the frozen capture and never substitutes a new approval hash.
parser, _ = formats.detect(duplicate_bytes.decode('utf-8', errors='replace'))
normalized = parser.parse(duplicate_bytes.decode('utf-8', errors='replace'))
new_analysis = reanalysis(normalized)
assert new_analysis == reanalysis(normalized)
assert new_analysis['format'] == 'observed-payload-reanalysis/1'
assert freeze_fixture(normalized)['blind_sha256'] == expected['fixtures'][duplicates[0]['sha256']]['blind_sha256']
assert any(f['id'] == 'packet_period_candidate' for f in new_analysis['analysis']['findings'])
assert new_analysis['sha256'] != expected['fixtures'][duplicates[0]['sha256']]['blind_sha256']
print('Recovery ZIP: 38 member hashes verified, 31 new payload fixtures, one exact alias, six non-payload members')

# Changing the unverified protocol labels cannot change frozen blind analysis,
# normalized record hashes, or arrival/loss fixtures for any archive member.
for item in manifest['items']:
    if 'archive_path' in item['source']:
        item['unverified_labels'] = ['Bayang', 'arbitrary-user-label']
assert build(manifest) == expected
print('Archive blind freeze and replay are invariant under changed labels')

# A command-only session is not an acquisition or an empty RF observation.
import gzip
from corpus import parse_log
stop = next(item for item in manifest['items'] if item['path'].endswith('RX_BEACON_FINAL_STOP.log.gz'))
stop_path = source_path(stop['path'])
assert hashlib.sha256(stop_path.read_bytes()).hexdigest() == stop['sha256']
raw = gzip.decompress(stop_path.read_bytes())
acceptance = json.loads((stop_path.parent.parent / 'manifest.json').read_text())
sealed = next(s for s in acceptance['sources'] if s['id'] == 'RX_BEACON_FINAL_STOP')
assert hashlib.sha256(raw).hexdigest() == sealed['sha256'] == stop['content']['decompressed_sha256']
assert len(raw) == sealed['bytes'] == stop['content']['decompressed_bytes'] == 332
assert stop['content']['commands'] == ['stop'] and stop['content']['acknowledgements'] == ['@ok stop tx=0 rx=0 err=0']
assert stop['content']['acquisition_segments'] == stop['content']['radio_measurements'] == 0
assert not stop['is_capture'] and stop['evidence_level'] == 'instrument-control-only'
assert parse_log(str(stop_path)) == []
print('Stop-only transcript verified: one command, one acknowledgement, zero acquisition segments')
