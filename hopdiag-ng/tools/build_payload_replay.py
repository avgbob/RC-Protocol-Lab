"""Build deterministic payload replay fixtures without consulting protocol names or labels."""
import hashlib
import json
from pathlib import Path
import sys
import zipfile

from corpus_sources import ROOT, source_path, verified_bytes
sys.path.insert(0, str(ROOT / 'host/imports'))
import formats
import flow


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def scenarios(norm):
    """Simulate observed arrival sequences, with deterministic drops, within one segment.

    The first arrival is the relative origin. No inferred RF or transmitter timing.
    """
    for segment in norm['segments']:
        records = [r for r in norm['records'] if r['seg'] == segment['seg']]
        if len(records) < 8 or any(r['dt_us'] is None for r in records[1:]) or any(r['ch'] is None for r in records):
            continue
        # Bounded arrival excerpt; record hash still covers the complete capture.
        records = records[:64] if len(norm["records"]) > 2000 else records
        elapsed = 0
        events = []
        for index, record in enumerate(records):
            elapsed += record['dt_us'] if index else 0
            events.append({'at_us': elapsed, 'ch': record['ch'], 'data': record['data'], 'line': record['line']})
        yield {'segment': segment['seg'], 'level': 'payload', 'events': events,
               'drop_every_fourth': [e for i, e in enumerate(events, 1) if i % 4]}


def reanalysis(norm):
    """Current blind analysis and explicit digest version; no source labels."""
    blind = flow.blind(norm, {s['seg']: str(s['seg']) for s in norm['segments']})
    return {"format": "observed-payload-reanalysis/1", "analysis": blind, "sha256": digest(blind)}


def freeze_fixture(norm, bounded=False):
    """Freeze bytes-only analysis before attaching source names or label metadata."""
    blind = reanalysis(norm)["analysis"]
    # observed-payload-replay/1 predates the additive packet-period candidate.
    # Keep its original analysis digest reproducible; current import assessments
    # separately exercise the new finding without rewriting the frozen fixture.
    blind["findings"] = [f for f in blind["findings"] if f["id"] != "packet_period_candidate"]
    if bounded:
        observed = next(scenarios(norm), None)
        if observed:
            observed['events'] = observed['events'][:64]
            observed['drop_every_fourth'] = [e for i, e in enumerate(observed['events'], 1) if i % 4]
        arrivals = [observed] if observed else []
    else:
        arrivals = list(scenarios(norm))
    return {'sources': [], 'parsed': norm['quality']['parsed'], 'malformed': norm['quality']['malformed'],
            'records_sha256': digest(norm['records']), 'blind_sha256': digest(blind), 'scenarios': arrivals}


def archived_members(manifest, fixtures):
    """Use manifest member identities; read the ZIP without extracting or modifying it."""
    item = next(i for i in manifest['items'] if i['path'].endswith('SAYZON_F35_REDISCOVERED_XN297DUMP_LOGS_20261002-03.zip'))
    members = []
    archive_path = source_path(item['path'])
    assert hashlib.sha256(archive_path.read_bytes()).hexdigest() == item['sha256']
    with zipfile.ZipFile(archive_path, 'r') as archive:
        entries = [i for i in manifest['items'] if i['source'].get('archive_path') == item['path']]
        assert {i['source']['member'] for i in entries} == set(archive.namelist())
        for entry in entries:
            name = entry['source']['member']
            data = archive.read(name)
            sha = hashlib.sha256(data).hexdigest()
            assert sha == entry['sha256'], name
            member = {'member': name, 'sha256': sha, 'bytes': len(data), 'source_class': entry['source_class'],
                      'level': entry['evidence_level'], 'format': entry['format'], 'duplicate_of': entry['duplicate_of'],
                      'new_to_payload_corpus': entry['new_to_payload_corpus'], 'manifest_path': entry['path']}
            if entry['is_capture']:
                parser, _ = formats.detect(data.decode('utf-8', errors='replace'))
                norm = parser.parse(data.decode('utf-8', errors='replace'))
                assert norm['quality'] == entry['content'], name
                if sha in fixtures:
                    assert entry['duplicate_of'] and digest(norm['records']) == fixtures[sha]['records_sha256']
                else:
                    assert entry['new_to_payload_corpus']
                    fixtures[sha] = freeze_fixture(norm, bounded=True)
                fixtures[sha]['sources'].append(entry['path'])
                member['fixture_sha256'] = sha
            members.append(member)
    return {'path': item['path'], 'sha256': item['sha256'], 'source': item['source'], 'members': members}


def build(manifest=None):
    if manifest is None:
        manifest = json.loads((ROOT / 'corpus/REAL_CAPTURE_MANIFEST.json').read_text())
    fixtures = {}
    for item in manifest['items']:
        if item['evidence_level'] != 'decoded-payload' or 'archive_path' in item['source']:
            continue
        data = verified_bytes(item)
        text = data.decode('utf-8', errors='replace')
        parser, _ = formats.detect(text)
        norm = parser.parse(text)
        if item['sha256'] not in fixtures:
            fixtures[item['sha256']] = freeze_fixture(norm)
        entry = fixtures[item['sha256']]
        entry['sources'].append(item['path'])
    archive = archived_members(manifest, fixtures)
    return {'format': 'observed-payload-replay/1', 'provenance': 'RECORDED payload arrivals; drop variants SIMULATED',
            'limitations': 'Observed tool arrivals only; no RF sync, whitening, FEC, hardware reception, true hop order or control mapping validation.',
            'fixtures': fixtures, 'archive': archive}


if __name__ == '__main__':
    output = ROOT / 'corpus/PAYLOAD_REPLAY.json'
    result = json.dumps(build(), sort_keys=True, indent=1) + '\n'
    if '--check' in sys.argv:
        assert output.read_text() == result
    else:
        output.write_text(result, encoding='utf-8')
