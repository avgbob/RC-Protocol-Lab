"""Focused offline regression for source hypotheses, abstention and provenance."""
import hashlib
import json
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / 'protocol_models'))
from build_census import build, OUT  # noqa: E402
from predict import assess  # noqa: E402


def candidate(report, family, subtype):
    return next(c for c in report['candidates'] if c['family'] == family and c['subtype'] == subtype)


class Models(unittest.TestCase):
    def test_stable_host_package_import(self):
        sys.path.insert(0, str(HERE))
        from protocol_models import assess as service_assess
        self.assertEqual(service_assess({'identity_hex': '12213456', 'identity_evidence_id': 'id'})['schema'],
                         'hdng-source-prediction/1')
    def test_census_complete_and_reproducible(self):
        c = build()
        self.assertEqual((c['protocol_count'], c['subtype_record_count']), (107, 280))
        self.assertEqual(json.loads(OUT.read_text(encoding='utf-8')), c)
        self.assertEqual(sum(len(p['subtypes']) for p in c['protocols']), 280)
        self.assertEqual(sum(p['source_review'] == 'function_reviewed' for p in c['protocols']), 9)
        self.assertTrue(all(not p['stock_transmitter_validated'] for p in c['protocols']))

    def test_f35_reuses_identity_rule_and_keeps_unknown(self):
        r = assess({'bind_payload_hex': 'a0000000000800b1', 'bind_evidence_id': 'bind-1'})
        f = candidate(r, 'SGF22/F35', 'F35')
        self.assertEqual(f['operational_address_hex'], '550800b1fd')
        self.assertEqual(f['predicted_traversal'], [12, 57, 42, 27])
        self.assertEqual(f['prediction_evidence']['identity_evidence_id'], 'bind-1')
        self.assertFalse(f['prediction_evidence']['stock_transmitter_validated'])
        self.assertEqual(r['unknown_protocol']['status'], 'open')
        self.assertTrue(r['unknown_protocol']['passive_requests'])
        self.assertIsNone(r['selected_protocol'])
        self.assertFalse(r['transmission_authorized'])

    def test_bayang_variants_and_changed_identity(self):
        a = assess({'identity_hex': '1020304050', 'identity_evidence_id': 'id-a'})
        b = assess({'identity_hex': '1020304150', 'identity_evidence_id': 'id-b'})
        std = candidate(a, 'Bayang', 'Std')
        self.assertEqual(std['predicted_traversal'], [0, 16, 48, 80])
        self.assertEqual(std['operational_address_hex'], '1020304050')
        self.assertEqual(candidate(a, 'Bayang', 'DHD D4')['predicted_traversal'][0], 1)
        self.assertNotEqual(std['candidate_channels'], candidate(b, 'Bayang', 'Std')['candidate_channels'])

    def test_cx10_h8_flysky_distinct_identities(self):
        a = assess({'identity_hex': '12213456', 'identity_evidence_id': 'i1'})
        b = assess({'identity_hex': '23224567', 'identity_evidence_id': 'i2'})
        cx = candidate(a, 'CX10', 'common')
        self.assertEqual(cx['predicted_traversal'], [5, 23, 46, 66])
        self.assertEqual(cx['operational_address_hex'], 'cccccccccc')
        for family, subtype in [('CX10', 'common'), ('H8 3D', 'Std'), ('FlySky', 'Std')]:
            self.assertNotEqual(candidate(a, family, subtype)['predicted_traversal'],
                                candidate(b, family, subtype)['predicted_traversal'])
        self.assertEqual(len(candidate(a, 'FlySky', 'Std')['predicted_traversal']), 16)

    def test_missing_incompatible_wrong_label_and_contradiction(self):
        empty = assess({})
        self.assertTrue(all(c['missing_inputs'] for c in empty['candidates']))
        self.assertTrue(all(c['passive_requests'] for c in empty['candidates']))
        obs = {'identity_hex': '12213456', 'identity_evidence_id': 'i1', 'filename': 'CX10.txt',
               'label': 'CX10', 'channels': [{'channel': 120, 'phase': 'operational', 'domain': 'NRF24_1MHZ_INDEX', 'evidence_id': 'rf-1'}]}
        r = assess(obs)
        self.assertEqual(candidate(r, 'CX10', 'common')['status'], 'contradicted')
        self.assertEqual(candidate(r, 'CX10', 'common')['contradictions'][0]['evidence_id'], 'rf-1')
        self.assertEqual(r, assess({k: v for k, v in obs.items() if k not in ('filename', 'label')}))
        obs['channels'][0]['phase'] = 'bind'
        self.assertEqual(candidate(assess(obs), 'CX10', 'common')['status'], 'hypothesis')
        bad = assess({'identity_hex': '12513456', 'identity_evidence_id': 'i2'})
        self.assertIn('identity_compatible_with_source_rule', candidate(bad, 'CX10', 'common')['missing_inputs'])

    def test_recorded_decoded_payload_bind_is_not_rf_confirmation(self):
        capture = HERE / 'protocol_models/fixtures/recorded_bind_ad513d4f.txt'
        # The original public text is a decoded-payload log. Its filename is never model input.
        self.assertEqual(hashlib.sha256(capture.read_bytes()).hexdigest(),
                         'ad513d4f3d6cfb2c1a52537a004b840e68ae23d70731f249b08fbfd899f3c2a8')
        import re
        match = re.search(r'P\(8\)=\s*(A0(?:\s+[0-9A-F]{2}){7})', capture.read_text(errors='replace'))
        self.assertIsNotNone(match)
        r = assess({'bind_payload_hex': match.group(1).replace(' ', ''), 'bind_evidence_id': 'recorded-bind-1'})
        f = candidate(r, 'SGF22/F35', 'F35')
        self.assertEqual(f['operational_address_hex'], '5508009214')
        self.assertEqual(f['predicted_traversal'], [24, 39, 55, 71])
        self.assertEqual(f['status'], 'hypothesis')
        self.assertFalse(f['prediction_evidence']['stock_transmitter_validated'])
        self.assertTrue(r['ranked_experiments'])
    def test_afhds2a_bind_advertised_table_and_abstention(self):
        packet = bytearray(38)
        packet[0] = 0xBB
        packet[1:5] = bytes.fromhex('11223344')
        table = list(range(1, 97, 6))
        packet[11:27] = bytes(table)
        obs = {'afhds2a_bind_packet_hex': packet.hex(), 'afhds2a_bind_evidence_id': 'bind-a',
               'capture_id': 'cap-a', 'data_level': 'DECODED_PAYLOAD'}
        model = candidate(assess(obs), 'FlySky AFHDS2A', 'bind-advertised table')
        self.assertEqual(model['predicted_traversal'], table)
        self.assertEqual(model['prediction_evidence']['capture_id'], 'cap-a')
        self.assertFalse(model['sequence_phase_known'])
        obs['channels'] = [{'channel': 120, 'phase': 'operational', 'domain': 'A7105_REGISTER_CHANNEL', 'evidence_id': 'rf-a'}]
        self.assertEqual(candidate(assess(obs), 'FlySky AFHDS2A', 'bind-advertised table')['status'], 'contradicted')
        packet[11:27] = b'\xff' * 16
        obs['afhds2a_bind_packet_hex'] = packet.hex()
        model = candidate(assess(obs), 'FlySky AFHDS2A', 'bind-advertised table')
        self.assertIn('bind_phase_1_to_3_channel_table', model['missing_inputs'])
        self.assertIsNone(model['candidate_channels'])
    def test_channel_domains_are_not_compared(self):
        obs = {'identity_hex': '12213456', 'identity_evidence_id': 'id-1',
               'channels': [{'channel': 120, 'phase': 'operational',
                             'domain': 'NRF24_1MHZ_INDEX', 'evidence_id': 'nrf-1'}]}
        r = assess(obs)
        self.assertEqual(candidate(r, 'CX10', 'common')['status'], 'contradicted')
        self.assertEqual(candidate(r, 'FlySky', 'Std')['status'], 'hypothesis')
        self.assertTrue(all(x.get('channel_domain') in ('NRF24_1MHZ_INDEX', 'A7105_REGISTER_CHANNEL')
                            for x in r['ranked_experiments']))
        del obs['channels'][0]['domain']
        with self.assertRaises(ValueError):
            assess(obs)
    def test_seeded_models_require_evidenced_internal_values(self):
        r = assess({})
        for family, subtype in [('KN', 'WL Toys'), ('Redpine', 'source seeded'), ('DSMX', 'DSMX')]:
            self.assertTrue(candidate(r, family, subtype)['missing_inputs'])
            self.assertIsNone(candidate(r, family, subtype)['candidate_channels'])
        obs = {'mprotocol_seed_hex': '12345678', 'mprotocol_seed_evidence_id': 'seed-a',
               'cyrf_mfg_id_hex': '12345678', 'cyrf_mfg_evidence_id': 'mfg-a'}
        r = assess(obs)
        kn = candidate(r, 'KN', 'WL Toys')
        red = candidate(r, 'Redpine', 'source seeded')
        dsm = candidate(r, 'DSMX', 'DSMX')
        self.assertEqual(kn['predicted_traversal'], [49, 7, 15, 3])
        self.assertEqual(len(red['predicted_traversal']), 49)
        self.assertEqual(red['predicted_traversal'][:6], [224, 93, 252, 62, 114, 2])
        self.assertEqual(len(dsm['predicted_traversal']), 23)
        self.assertEqual(dsm['predicted_traversal'][:8], [66, 16, 40, 54, 52, 8, 4, 48])
        self.assertEqual(dsm['source_properties']['crc_seed_ch1'], 0xEDCB)
        self.assertEqual(dsm['source_properties']['sop_column'], 6)
        self.assertEqual(kn['prediction_evidence']['identity_evidence_id'], 'seed-a')
        obs['mprotocol_seed_hex'] = '12345679'
        self.assertNotEqual(candidate(assess(obs), 'KN', 'WL Toys')['predicted_traversal'], kn['predicted_traversal'])
        obs['cyrf_mfg_id_hex'] = '06000000'
        self.assertIn('sop_zero_mutation_requires_rx_tx_addr0', candidate(assess(obs), 'DSMX', 'DSMX')['missing_inputs'])
        del obs['mprotocol_seed_evidence_id']
        with self.assertRaises(ValueError):
            assess(obs)
    def test_feedback_requires_resolution_not_just_more_acquisition(self):
        base = {'identity_hex': '12213456', 'identity_evidence_id': 'id-1',
                'capture_id': 'capture-1', 'data_level': 'DECODED_PAYLOAD'}
        first = assess(base)
        self.assertEqual(candidate(first, 'CX10', 'common')['status'], 'hypothesis')
        self.assertTrue(first['ranked_experiments'])
        with_support = dict(base, channels=[{'channel': 5, 'phase': 'operational',
                                             'domain': 'NRF24_1MHZ_INDEX', 'evidence_id': 'rf-1'}])
        supported = assess(with_support)
        self.assertEqual(candidate(supported, 'CX10', 'common')['status'], 'hypothesis')
        self.assertIsNone(supported['selected_protocol'])
        with_conflict = dict(base, channels=with_support['channels'] +
                             [{'channel': 120, 'phase': 'operational',
                               'domain': 'NRF24_1MHZ_INDEX', 'evidence_id': 'rf-2'}])
        contradicted = assess(with_conflict)
        cx = candidate(contradicted, 'CX10', 'common')
        self.assertEqual(cx['status'], 'contradicted')
        self.assertEqual(cx['contradictions'][0]['evidence_id'], 'rf-2')
        self.assertEqual(contradicted['unknown_protocol']['status'], 'open')
    def test_invalid_evidence_and_determinism(self):
        for obs in ({'identity_hex': '1234'},
                    {'bind_payload_hex': 'a0000000000800b1'},
                    {'identity_hex': '12213456', 'identity_evidence_id': 'i',
                     'channels': [{'channel': 10, 'phase': 'operational', 'domain': 'NRF24_1MHZ_INDEX'}]}):
            with self.assertRaises(ValueError):
                assess(obs)
        obs = {'identity_hex': '12213456', 'identity_evidence_id': 'i'}
        self.assertEqual(hashlib.sha256(json.dumps(assess(obs), sort_keys=True).encode()).hexdigest(),
                         hashlib.sha256(json.dumps(assess(obs), sort_keys=True).encode()).hexdigest())


if __name__ == '__main__':
    unittest.main()













