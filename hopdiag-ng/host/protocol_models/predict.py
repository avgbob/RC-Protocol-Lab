"""Deterministic, source-derived passive RF hypotheses. No transmit or hardware operations.

Input observations require an evidence ID for each supplied identity and channel. Source
predictions are not independent evidence that a stock transmitter behaves this way.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'instruments'))
from f35_observe import flight_from_identity  # reuse the existing F35 oracle-checked rule

SOURCE_REPO = 'https://github.com/pascallanger/DIY-Multiprotocol-TX-Module'
SOURCE_COMMIT = '85810ab2a5cf90950368b2d89505864676cbc62d'
FLYSKY_ROWS = ((0x12, 0x34, 0x56, 0x78), (0x18, 0x27, 0x36, 0x45),
               (0x41, 0x82, 0x36, 0x57), (0x84, 0x13, 0x65, 0x72),
               (0x87, 0x64, 0x15, 0x32), (0x76, 0x84, 0x13, 0x52),
               (0x71, 0x62, 0x84, 0x35), (0x71, 0x86, 0x43, 0x52))

MODELS = (
    ('SGF22/F35', 'F35', 'SGF22_nrf24l01.ino', 'F35_set_hops / F35_initialize_identity', 3,
     'XN297, 1 Mbps; F35 bind A0/A1 identity; four operational channels'),
    ('Bayang', 'Std', 'Bayang_nrf24l01.ino', 'BAYANG_initialize_txid', 5,
     'XN297, 1 Mbps; 15-byte payload; bind channel 0'),
    ('Bayang', 'DHD D4', 'Bayang_nrf24l01.ino', 'BAYANG_initialize_txid', 5,
     'XN297, 1 Mbps; 15-byte payload; subtype-dependent bind'),
    ('CX10', 'common', 'CX10_nrf24l01.ino', 'CX10_initialize_txid', 4,
     'XN297, 1 Mbps; bind channel 2; payload length depends on subtype'),
    ('H8 3D', 'Std', 'H8_3D_nrf24l01.ino', 'H8_3D_initialize_txid', 4,
     'XN297; four identity-derived operational channels'),
    ('FlySky', 'Std', 'FlySky_a7105.ino', 'FLYSKY_init', 4,
     'A7105; 16-channel operational traversal; source packet period 1510 us'),
    ('FlySky', 'CX20', 'FlySky_a7105.ino', 'FLYSKY_init', 4,
     'A7105; 16-channel operational traversal; source packet period 3984 us'),
)


def _identity(obs: dict):
    if 'bind_payload_hex' in obs:
        raw = bytes.fromhex(obs['bind_payload_hex'])
        if len(raw) != 8 or raw[0] not in (0xA0, 0xA1):
            raise ValueError('bind_payload_hex must be an 8-byte F35 A0/A1 packet')
        if not obs.get('bind_evidence_id'):
            raise ValueError('bind_evidence_id required')
        return raw[5:8], obs['bind_evidence_id'], 'f35_bind_payload'
    if 'identity_hex' not in obs:
        return None, None, None
    if not obs.get('identity_evidence_id'):
        raise ValueError('identity_evidence_id required')
    return bytes.fromhex(obs['identity_hex']), obs['identity_evidence_id'], 'observed_identity'


def _flysky(identity: bytes, cx20: bool) -> list[int]:
    last = identity[3]
    if last & 0xF0 > 0x90:
        last = (last - 0x70) & 0xFF
    row, offset = (last & 0x0F) >> 1, last >> 4
    values = [0] * 16
    for i in range(16):
        nibble = FLYSKY_ROWS[row][i >> 2]
        nibble = (nibble & 0x0F) if i & 2 else (nibble >> 4)
        value = nibble * 10 + (0x50 if i & 1 else 0)
        if cx20:
            if value == 0x0A:
                value += 0x37
            elif value == 0xA0:
                value = 0x37 if offset < 4 else 0x2D if offset < 9 else 0x29
        values[15-i if last & 1 else i] = (value - offset) & 0xFF
    return values


def _predict(name: str, subtype: str, identity: bytes):
    if name == 'SGF22/F35':
        if len(identity) != 3:
            return None
        address, channels = flight_from_identity(*identity)
        return address.hex(), channels
    if name == 'Bayang':
        if len(identity) < 4:
            return None
        first = (identity[2] & 7) | 1 if subtype == 'DHD D4' else 0
        second = (identity[3] & 31) + 16
        return identity[:5].hex() if len(identity) >= 5 else None, [first, second, second+32, second+64]
    if name == 'CX10':
        if len(identity) < 4 or identity[1] >= 0x30:
            return None
        return 'cccccccccc', [3+(identity[0]&15), 22+(identity[0]>>4),
                              45+(identity[1]&15), 64+(identity[1]>>4)]
    if name == 'H8 3D':
        if len(identity) < 4:
            return None
        return None, [6+15*i+(((identity[i]>>4)+(identity[i]&15))%15) for i in range(4)]
    if name == 'FlySky':
        if len(identity) < 4:
            return None
        return None, _flysky(identity, subtype == 'CX20')
    raise AssertionError(name)


def assess(observation: dict) -> dict:
    """Return competing hypotheses and passive follow-ups. Never confirm a protocol.

    `identity_hex` is an observed ID, not a filename or label. `bind_payload_hex` is
    narrowly parsed as an F35 candidate. Neither permits automatic protocol selection.
    """
    identity, evidence, kind = _identity(observation)
    if observation.get('data_level', 'UNKNOWN') not in ('RAW_RF', 'DECODED_PAYLOAD', 'SIMULATED', 'UNKNOWN'):
        raise ValueError('invalid data_level')
    channels = observation.get('channels', [])
    for entry in channels:
        if not isinstance(entry.get('channel'), int) or not 0 <= entry['channel'] <= 125 or not entry.get('evidence_id'):
            raise ValueError('each channel requires a 0..125 integer and evidence_id')
        if entry.get('phase') not in ('operational', 'bind', 'unknown'):
            raise ValueError('channel phase must be operational, bind, or unknown')
    candidates = []
    for name, subtype, file, function, needed, framing in MODELS:
        missing = []
        if identity is None:
            missing.append('captured_identity_or_bind_packet')
        elif len(identity) < needed:
            missing.append(f'{needed}_byte_identity')
        pred = _predict(name, subtype, identity) if identity is not None and not missing else None
        if identity is not None and not missing and pred is None:
            missing.append('identity_compatible_with_source_rule')
        address, hops = pred if pred else (None, None)
        contradiction = []
        if hops is not None:
            for entry in channels:
                if entry['phase'] == 'operational' and entry['channel'] not in hops:
                    contradiction.append({'property': 'operational_channel_membership', 'evidence_id': entry['evidence_id'],
                                          'observed': entry['channel'], 'predicted': sorted(set(hops))})
        requests = []
        if missing:
            requests.append({'property': 'transmitter_identity', 'reason': missing[0],
                             'experiment': 'retain a bind packet or repeated identity-bearing packet'})
        elif contradiction:
            requests.append({'property': 'channel_phase', 'reason': 'channel conflicts with source-derived operational set',
                             'experiment': 'capture a phase-resolved packet on the discrepant channel'})
        else:
            requests.append({'property': 'operational_channel_membership', 'reason': 'test source-derived table against independent RF data',
                             'experiment': 'passively check predicted and discriminating off-table channels'})
        if hops and len(hops) > 1:
            requests.append({'property': 'traversal_order', 'reason': 'membership does not establish order',
                             'experiment': 'retain a time-ordered, multi-channel operational sequence'})
        candidates.append({'family': name, 'subtype': subtype, 'status': 'contradicted' if contradiction else 'hypothesis',
                           'source': {'repository': SOURCE_REPO, 'commit': SOURCE_COMMIT,
                                      'file': 'Multiprotocol/' + file, 'function': function},
                           'prediction_evidence': {'kind': 'SOURCE_DERIVED', 'identity_evidence_id': evidence,
                                                   'identity_kind': kind, 'capture_id': observation.get('capture_id'),
                                                   'data_level': observation.get('data_level', 'UNKNOWN'),
                                                   'stock_transmitter_validated': False},
                           'missing_inputs': missing, 'operational_address_hex': address,
                           'candidate_channels': sorted(set(hops)) if hops else None,
                           'predicted_traversal': hops, 'framing_note': framing,
                           'contradictions': contradiction, 'passive_requests': requests})
    eligible = [c for c in candidates if c['candidate_channels'] and not c['contradictions']]
    ranked = []
    if not eligible:
        ranked.append({'rank': 1, 'property': 'transmitter_identity',
                       'experiment': 'passively retain a bind or repeated identity-bearing packet',
                       'reason': 'identity is needed before source rules can distinguish channels'})
    else:
        names = [c['family'] + '/' + c['subtype'] for c in eligible]
        universe = sorted({ch for c in eligible for ch in c['candidate_channels']})
        for ch in universe:
            yes = [names[i] for i, c in enumerate(eligible) if ch in c['candidate_channels']]
            no = [n for n in names if n not in yes]
            if yes and no:
                ranked.append({'property': 'operational_channel_membership', 'channel': ch,
                               'discrimination_score': min(len(yes), len(no)),
                               'supports_if_present': yes, 'contradicts_if_present': no,
                               'experiment': 'passively seek a phase-resolved packet at this channel'})
        ranked.sort(key=lambda x: (-x['discrimination_score'], x['channel']))
        ranked = ranked[:8]
        if not ranked:
            ranked = [{'property': 'operational_channel_membership',
                       'channels': eligible[0]['candidate_channels'],
                       'experiment': 'passively verify predicted operational channels and an off-table channel',
                       'reason': 'source model needs independent RF confirmation'}]
        for i, item in enumerate(ranked, 1):
            item['rank'] = i
    return {'schema': 'hdng-source-prediction/1', 'candidates': candidates,
            'ranked_experiments': ranked,
            'unknown_protocol': {'status': 'open', 'reason': 'source matches cannot exclude an unmodeled protocol'},
            'selected_protocol': None, 'transmission_authorized': False}


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('observation_json', type=Path)
    args = ap.parse_args()
    print(json.dumps(assess(json.loads(args.observation_json.read_text())), indent=2))




