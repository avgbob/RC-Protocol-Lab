"""Source-anchored census from the pinned MultiProtocol fingerprint extract."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DB = ROOT / 'host/third_party/hopdiag_fingerprints_db/protocol_fingerprints.json'
OUT = Path(__file__).with_name('census.json')
REVIEWS = json.loads(Path(__file__).with_name('reviewed_rules.json').read_text(encoding='utf-8-sig'))


def build() -> dict:
    db = json.loads(DB.read_text(encoding='utf-8'))
    upstream = db['metadata']['upstream_commit']
    subtypes = {}
    for item in db['subtypes']:
        subtypes.setdefault(item['protocol_name'], []).append(item)
    records = []
    assigned = set()
    for p in db['protocols']:
        name = p['protocol_name']
        owned = [] if name in assigned else subtypes.get(name, [])
        assigned.add(name)
        hop = p['features']['frequency_hopping']
        address = p['features']['addresses']
        review = REVIEWS.get(name)
        records.append({
            'protocol_id': p['protocol_id'], 'name': name,
            'source': {'repository': db['metadata']['upstream_repository'], 'commit': upstream,
                       'file': p['source_file'], 'init_function': p['init_function'],
                       'callback_function': p['callback_function']},
            'subtypes': [{'record_id': s['record_id'], 'index': s['subtype_index'],
                          'name': s['subtype_name'], 'rf_chipset': s['rf_chipset'],
                          'emulated_chipset': s['emulated_chipset']} for s in owned],
            'classification': review['classification'] if review else ['unknown_or_unsupported'],
            'source_review': 'function_reviewed' if review else 'pending',
            'reviewed_function': review['reviewed_function'] if review else None,
            'predictor': review['predictor'] if review else None,
            'reviewed_subtype_scope': review['subtype_scope'] if review else [],
            'extractor_hints': {'hopping_status': hop['status'],
                                'hopping_algorithm': (hop.get('value') or {}).get('hopping_algorithm'),
                                'address_status': address['status']},
            'required_inputs': review['required_inputs'] if review else ['source_rule_review_pending'],
            'evidence_level': 'MULTIPROTOCOL_SOURCE_DERIVED' if review else 'SOURCE_EXTRACT_ONLY',
            'stock_transmitter_validated': False,
        })
    return {'schema': 'hdng-protocol-census/1', 'source_database_sha256': hashlib.sha256(DB.read_bytes()).hexdigest(),
            'source_commit': upstream, 'protocol_count': len(records),
            'subtype_record_count': sum(len(r['subtypes']) for r in records), 'protocols': records}


if __name__ == '__main__':
    census = build()
    OUT.write_text(json.dumps(census, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    print(f'{OUT}: {census["protocol_count"]} protocols, {census["subtype_record_count"]} subtype records')



