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
if __package__:
    from .seeded import kn_wltoys, redpine, dsmx
else:
    from seeded import kn_wltoys, redpine, dsmx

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
    capture_sha = observation.get('capture_sha256')
    if capture_sha is not None and (len(capture_sha) != 64 or any(c not in '0123456789abcdefABCDEF' for c in capture_sha)):
        raise ValueError('capture_sha256 must be 64 hex digits')
    if observation.get('data_level', 'UNKNOWN') not in ('RAW_RF', 'DECODED_PAYLOAD', 'SIMULATED', 'UNKNOWN'):
        raise ValueError('invalid data_level')
    channels = observation.get('channels', [])
    for entry in channels:
        if not isinstance(entry.get('channel'), int) or not 0 <= entry['channel'] <= 255 or not entry.get('evidence_id'):
            raise ValueError('each channel requires a 0..255 integer and evidence_id')
        if entry.get('domain') not in ('NRF24_1MHZ_INDEX', 'A7105_REGISTER_CHANNEL', 'CC2500_REGISTER_CHANNEL', 'CYRF6936_REGISTER_CHANNEL'):
            raise ValueError('channel domain required')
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
        domain = 'A7105_REGISTER_CHANNEL' if name == 'FlySky' else 'NRF24_1MHZ_INDEX'
        contradiction = []
        if hops is not None:
            for entry in channels:
                if entry['phase'] == 'operational' and entry['domain'] == domain and entry['channel'] not in hops:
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
                                                   'capture_sha256': capture_sha,
                                                   'data_level': observation.get('data_level', 'UNKNOWN'),
                                                   'stock_transmitter_validated': False},
                           'missing_inputs': missing, 'operational_address_hex': address,
                           'candidate_channels': sorted(set(hops)) if hops else None, 'channel_domain': domain,
                           'predicted_traversal': hops, 'framing_note': framing,
                           'contradictions': contradiction, 'passive_requests': requests})
    # AFHDS2A publishes the 16-channel table in bind phases 1-3. Phase 4
    # clears those bytes to 0xff; it is not an operational table.
    bind_hex = observation.get('afhds2a_bind_packet_hex')
    bind_ev = observation.get('afhds2a_bind_evidence_id')
    bind_missing = []
    bind_contradictions = []
    bind_hops = None
    if bind_hex is None:
        bind_missing.append('AFHDS2A_bind_phase_1_to_3_packet')
    elif not bind_ev:
        raise ValueError('afhds2a_bind_evidence_id required')
    else:
        packet = bytes.fromhex(bind_hex)
        if len(packet) < 38 or packet[0] not in (0xBB, 0xBC):
            bind_contradictions.append({'property': 'bind_packet_structure', 'evidence_id': bind_ev,
                                        'reason': 'not a 38-byte AFHDS2A bind packet'})
        else:
            table = list(packet[11:27])
            if all(ch == 0xFF for ch in table):
                bind_missing.append('bind_phase_1_to_3_channel_table')
            elif len(set(table)) != 16 or not all(1 <= ch <= 164 for ch in table):
                bind_contradictions.append({'property': 'bind_channel_table', 'evidence_id': bind_ev,
                                            'reason': 'source rule requires 16 distinct channels in 1..164'})
            else:
                bind_hops = table
    if bind_hops is not None:
        for entry in channels:
            if entry['phase'] == 'operational' and entry['domain'] == 'A7105_REGISTER_CHANNEL' and entry['channel'] not in bind_hops:
                bind_contradictions.append({'property': 'operational_channel_membership',
                                            'evidence_id': entry['evidence_id'], 'observed': entry['channel'],
                                            'predicted': sorted(bind_hops)})
    candidates.append({'family': 'FlySky AFHDS2A', 'subtype': 'bind-advertised table',
                       'status': 'contradicted' if bind_contradictions else 'hypothesis',
                       'source': {'repository': SOURCE_REPO, 'commit': SOURCE_COMMIT,
                                  'file': 'Multiprotocol/AFHDS2A_a7105.ino',
                                  'function': 'AFHDS2A_build_bind_packet / AFHDS2A_callback'},
                       'prediction_evidence': {'kind': 'SOURCE_DERIVED_FROM_OBSERVED_BIND',
                                               'identity_evidence_id': bind_ev,
                                               'capture_id': observation.get('capture_id'),
                                                   'capture_sha256': capture_sha,
                                               'data_level': observation.get('data_level', 'UNKNOWN'),
                                               'stock_transmitter_validated': False},
                       'missing_inputs': bind_missing, 'operational_address_hex': None,
                       'candidate_channels': sorted(bind_hops) if bind_hops else None,
                       'channel_domain': 'A7105_REGISTER_CHANNEL',
                       'predicted_traversal': bind_hops, 'sequence_phase_known': False,
                       'framing_note': 'A7105; 38-byte bind packet; bytes 11..26 advertise 16 channels in bind phases 1-3',
                       'contradictions': bind_contradictions,
                       'passive_requests': [{'property': 'bind_channel_table' if bind_missing else 'operational_channel_membership',
                                             'reason': 'capture table-bearing bind phase' if bind_missing else 'test advertised channels independently',
                                             'experiment': 'passively retain bind phases 1-3' if bind_missing else
                                             'passively check a phase-resolved operational packet on an advertised channel'}]})
    seed_hex = observation.get('mprotocol_seed_hex')
    seed_ev = observation.get('mprotocol_seed_evidence_id')
    if seed_hex is not None:
        if not seed_ev or len(seed_hex) != 8:
            raise ValueError('MProtocol_id seed requires 8 hex digits and evidence ID')
        seed = int(seed_hex, 16)
    else:
        seed = None
    mfg_hex = observation.get('cyrf_mfg_id_hex')
    mfg_ev = observation.get('cyrf_mfg_evidence_id')
    if mfg_hex is not None:
        if not mfg_ev or len(mfg_hex) != 8:
            raise ValueError('CYRF manufacturer ID requires 8 hex digits and evidence ID')
        mfg = bytes.fromhex(mfg_hex)
    else:
        mfg = None
    seeded_specs = (
        ('KN', 'WL Toys', 'KN_nrf24l01.ino', 'kn_calculate_freqency_hopping_channels',
         'NRF24_1MHZ_INDEX', seed, seed_ev, kn_wltoys, 'MProtocol_id_seed'),
        ('Redpine', 'source seeded', 'Redpine_cc2500.ino', 'REDPINE_init',
         'CC2500_REGISTER_CHANNEL', seed, seed_ev, redpine, 'MProtocol_id_seed'),
        ('DSMX', 'DSMX', 'DSM.ino', 'DSM_calc_dsmx_channel / DSM_set_sop_data_crc',
         'CYRF6936_REGISTER_CHANNEL', mfg, mfg_ev, dsmx, 'CYRF_manufacturer_ID'),
    )
    for family, subtype, file, function, domain, supplied, evidence_id, rule, needed in seeded_specs:
        missing = [needed] if supplied is None else []
        extra = None
        if supplied is not None:
            try:
                result = rule(supplied)
            except ValueError as exc:
                missing.append(str(exc))
                result = None
            if isinstance(result, dict):
                extra = {key: val for key, val in result.items() if key != 'channels'}
                hops = result['channels']
            else:
                hops = result
        else:
            hops = None
        contradictions = []
        if hops is not None:
            for entry in channels:
                if entry['phase'] == 'operational' and entry['domain'] == domain and entry['channel'] not in hops:
                    contradictions.append({'property': 'operational_channel_membership', 'evidence_id': entry['evidence_id'],
                                           'observed': entry['channel'], 'predicted': sorted(hops)})
        candidates.append({'family': family, 'subtype': subtype,
                           'status': 'contradicted' if contradictions else 'hypothesis',
                           'source': {'repository': SOURCE_REPO, 'commit': SOURCE_COMMIT,
                                      'file': 'Multiprotocol/' + file, 'function': function},
                           'prediction_evidence': {'kind': 'SOURCE_DERIVED', 'identity_evidence_id': evidence_id,
                                                   'capture_id': observation.get('capture_id'),
                                                   'capture_sha256': capture_sha,
                                                   'data_level': observation.get('data_level', 'UNKNOWN'),
                                                   'stock_transmitter_validated': False},
                           'missing_inputs': missing, 'operational_address_hex': None,
                           'candidate_channels': sorted(set(hops)) if hops else None,
                           'channel_domain': domain, 'predicted_traversal': hops,
                           'source_properties': extra, 'framing_note': 'source seed rule; packet format needs separate review',
                           'contradictions': contradictions,
                           'passive_requests': [{'property': needed if missing else 'operational_channel_membership',
                                                 'reason': missing[0] if missing else 'independent RF confirmation needed',
                                                 'experiment': 'retain seed-bearing identity/bind evidence' if missing else
                                                 'passively check phase-resolved predicted and off-table channels'}]})
    eligible = [c for c in candidates if c['candidate_channels'] and not c['contradictions']]
    ranked = []
    if not eligible:
        ranked.append({'property': 'transmitter_identity',
                       'experiment': 'passively retain a bind or repeated identity-bearing packet',
                       'reason': 'identity or table is needed before source rules can predict channels'})
    else:
        for domain in sorted({c['channel_domain'] for c in eligible}):
            group = [c for c in eligible if c['channel_domain'] == domain]
            names = [c['family'] + '/' + c['subtype'] for c in group]
            universe = sorted({ch for c in group for ch in c['candidate_channels']})
            for ch in universe:
                yes = [names[i] for i, c in enumerate(group) if ch in c['candidate_channels']]
                no = [n for n in names if n not in yes]
                if yes and no:
                    ranked.append({'property': 'operational_channel_membership', 'channel_domain': domain,
                                   'channel': ch, 'discrimination_score': min(len(yes), len(no)),
                                   'supports_if_present': yes, 'contradicts_if_present': no,
                                   'experiment': 'passively seek a phase-resolved packet at this channel'})
            if len(group) == 1:
                ranked.append({'property': 'operational_channel_membership', 'channel_domain': domain,
                               'channels': group[0]['candidate_channels'], 'discrimination_score': 0,
                               'experiment': 'passively verify predicted channels and an off-table channel',
                               'reason': 'one source model in this channel domain needs independent confirmation'})
        ranked.sort(key=lambda x: (-x['discrimination_score'], x['channel_domain'], x.get('channel', -1)))
        ranked = ranked[:8]
    for i, item in enumerate(ranked, 1):
        item['rank'] = i
    return {'schema': 'hdng-source-prediction/1', 'candidates': candidates,
            'ranked_experiments': ranked,
            'unknown_protocol': {'status': 'open', 'reason': 'source matches cannot exclude an unmodeled protocol',
                                 'passive_requests': [{'property': 'unmodeled_rf_behavior',
                                                       'experiment': 'retain phase-resolved raw RF or decoded packets with channel and timing provenance'}]},
            'selected_protocol': None, 'transmission_authorized': False}


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('observation_json', type=Path)
    args = ap.parse_args()
    print(json.dumps(assess(json.loads(args.observation_json.read_text(encoding='utf-8-sig'))), indent=2))













