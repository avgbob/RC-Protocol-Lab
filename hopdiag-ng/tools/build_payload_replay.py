"""Build deterministic payload replay fixtures without consulting protocol names or labels."""
import hashlib
import json
from pathlib import Path
import sys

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
        if len(records) < 8 or any(r['dt_us'] is None or r['ch'] is None for r in records):
            continue
        elapsed = 0
        events = []
        for index, record in enumerate(records):
            elapsed += record['dt_us'] if index else 0
            events.append({'at_us': elapsed, 'ch': record['ch'], 'data': record['data'], 'line': record['line']})
        yield {'segment': segment['seg'], 'level': 'payload', 'events': events,
               'drop_every_fourth': [e for i, e in enumerate(events, 1) if i % 4]}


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
        norm = formats.XN297DumpText().parse(data.decode('utf-8', errors='replace'))
        blind = flow.blind(norm, {s['seg']: str(s['seg']) for s in norm['segments']})
        entry = fixtures.setdefault(item['sha256'], {'sources': [], 'parsed': norm['quality']['parsed'],
            'malformed': norm['quality']['malformed'], 'records_sha256': digest(norm['records']),
            'blind_sha256': digest(blind), 'scenarios': list(scenarios(norm))})
        entry['sources'].append(item['path'])
    return {'format': 'observed-payload-replay/1', 'provenance': 'RECORDED payload arrivals; drop variants SIMULATED',
            'limitations': 'Observed tool arrivals only; no RF sync, whitening, FEC, hardware reception, true hop order or control mapping validation.',
            'fixtures': fixtures}


if __name__ == '__main__':
    output = ROOT / 'hopdiag-ng/corpus/PAYLOAD_REPLAY.json'
    result = json.dumps(build(), sort_keys=True, indent=1) + '\n'
    if '--check' in sys.argv:
        assert output.read_text() == result
    else:
        output.write_text(result, encoding='utf-8')
