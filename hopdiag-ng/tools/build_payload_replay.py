"""Build deterministic payload replay fixtures without consulting protocol names or labels."""
import csv
import hashlib
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'hopdiag-ng/host/imports'))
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


def archived_members(manifest):
    """Read the preserved issue #1196 ZIP in place; verify its member ledger."""
    item = next(i for i in manifest['items'] if i['path'].endswith('SAYZON_F35_REDISCOVERED_XN297DUMP_LOGS_20261002-03.zip'))
    members = []
    with zipfile.ZipFile(ROOT / item['path']) as archive:
        ledger = dict((name, sha) for sha, name in (line.split('  ', 1) for line in archive.read('SHA256SUMS.txt').decode().splitlines() if line.strip()))
        inventory = {row['filename']: row for row in csv.DictReader(archive.read('capture_inventory.csv').decode().splitlines())}
        for name, sha in sorted(ledger.items()):
            data = archive.read(name)
            assert hashlib.sha256(data).hexdigest() == sha, name
            row = inventory[Path(name).name]
            assert int(row['size_bytes']) == len(data) and row['sha256'] == sha
            entry = {'member': name, 'sha256': sha, 'bytes': len(data), 'source_class': row['classification'],
                     'level': None, 'format': 'unsupported or non-capture'}
            if row['classification'] != 'analysis or embedded notes':
                text = data.decode('utf-8', errors='replace')
                parser, _ = formats.detect(text)
                if parser:
                    norm = parser.parse(text)
                    blind = flow.blind(norm, {s['seg']: str(s['seg']) for s in norm['segments']})
                    observed = next(scenarios(norm), None)
                    if observed:
                        observed['events'] = observed['events'][:64]
                        observed['drop_every_fourth'] = [e for i, e in enumerate(observed['events'], 1) if i % 4]
                    entry.update(level=norm['level'], format=norm['format'], quality=norm['quality'],
                                 records_sha256=digest(norm['records']), blind_sha256=digest(blind), scenario=observed)
            members.append(entry)
    return {'path': item['path'], 'sha256': item['sha256'], 'source': item['source'], 'members': members}


def build():
    manifest = json.loads((ROOT / 'hopdiag-ng/corpus/REAL_CAPTURE_MANIFEST.json').read_text())
    fixtures = {}
    for item in manifest['items']:
        if item['evidence_level'] != 'decoded-payload':
            continue
        path = ROOT / item['path']
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != item['sha256']:
            data = data.replace(b'\r\n', b'\n')
        assert hashlib.sha256(data).hexdigest() == item['sha256'], path
        text = data.decode('utf-8', errors='replace')
        parser, _ = formats.detect(text)
        norm = parser.parse(text)
        blind = flow.blind(norm, {s['seg']: str(s['seg']) for s in norm['segments']})
        entry = fixtures.setdefault(item['sha256'], {'sources': [], 'parsed': norm['quality']['parsed'],
            'malformed': norm['quality']['malformed'], 'records_sha256': digest(norm['records']),
            'blind_sha256': digest(blind), 'scenarios': list(scenarios(norm))})
        entry['sources'].append(item['path'])
    return {'format': 'observed-payload-replay/1', 'provenance': 'RECORDED payload arrivals; drop variants SIMULATED',
            'limitations': 'Observed tool arrivals only; no RF sync, whitening, FEC, hardware reception, true hop order or control mapping validation.',
            'fixtures': fixtures, 'archive': archived_members(manifest)}


if __name__ == '__main__':
    output = ROOT / 'hopdiag-ng/corpus/PAYLOAD_REPLAY.json'
    result = json.dumps(build(), sort_keys=True, indent=1) + '\n'
    if '--check' in sys.argv:
        assert output.read_text() == result
    else:
        output.write_text(result, encoding='utf-8')
