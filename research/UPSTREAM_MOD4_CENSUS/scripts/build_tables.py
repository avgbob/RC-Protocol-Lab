#!/usr/bin/env python3
"""Build census, constraint, validation and applicability tables. Run from research/UPSTREAM_MOD4_CENSUS.
Inputs: data/census_raw.json (census_scan.py), data/reconstructed_constraints_from_timing.json (reconstruct_traversal.py).
The frozen hypothesis below is copied verbatim from ../CROSS_FAMILY_MOD4_VALIDATION/FROZEN_HYPOTHESIS.md and is not modified."""
import csv, json
RANK = {0: "1324", 1: "1432", 2: "1234", 3: "1423"}   # FROZEN
def selector(b0, b1, b2): return ((b0 + b1 + b2) & 0xFF) & 3   # FROZEN
def rotations(s):
    return {s[i:]+s[:i] for i in range(4)}
def norm(r):  # rotate so that rank 1 is first
    i = r.index('1'); return r[i:]+r[:i]
def undirected(r):
    r = norm(r); rev = norm(r[::-1]); return min(r, rev)

# ---------------- census ----------------
raw = json.load(open('data/census_raw.json'))
MANUAL = {
 'SGF22_nrf24l01.ino': ('A1 SGF22 core family (+A2 F35 in PR #1231 only)', 'Bind/flight address C7 95 3C BB A5; XN297 1M scrambled; 12-byte payload (enhanced except CX10); 3 packets per dwell @1.55 ms (CX10 4.16 ms); 4-channel row chosen by ((id2<<8|id3)-carry)%5 == (uint8)(id2+id3)%5; MP transmits array order for every ID (XN297_Hopping(packet_sent&3)); FORCE ids 1F61 (TX1) comments TX2 27 51, TX3 2B 0C; CX10 two fixed IDs 4C D7 / 50 E1', 'confirmed family (shared address, payload, timing, sequence +4/cycle)'),
 'REALACC_nrf24l01.ino': ('B XN297 unrelated (name reuse only)', '#407 Realacc R11 (MX5323); 5 channels. rdba2k first SGF22 prototype in #944 was saved under the filename REALACC_nrf24l01.ino (template reuse), not a protocol relationship', 'superficial (filename)'),
 'CX10_nrf24l01.ino': ('B XN297 unrelated', 'Old CX-10 green/blue: 4 channels from ID nibbles (0x03+id0&0x0F, 0x16+id0>>4, ...), address CC..; PR #1122 first prototyped CX-10 red here, then moved to SGF22', 'superficial (product name CX-10 shared with SGF22/CX10)'),
 'Bayang_nrf24l01.ino': ('B XN297 unrelated', '4 channels derived from ID, transmitted in array order', 'none'),
 'H8_3D_nrf24l01.ino': ('B XN297 unrelated', '4 ch from ID; packet[8] is a txid byte-sum checksum (sum arithmetic, not hop order)', 'math only (byte sum used as checksum)'),
 'WPL_nrf24l01.ino': ('B XN297 unrelated (stock captures available)', 'WPL D12/KEI: 69 A5 37 4D 8B / 96 2A A9 32 B4, 16-byte, 4 ch, ~9.9 ms slots; stock chronologies (#1120) are 1243-class cycles for both IDs', 'none'),
 'Yuxiang_nrf24l01.ino': ('B XN297 unrelated (stock capture available)', 'YuXiang E190: 4 ch 50,53,66,73 stock order ascending (#1057)', 'none'),
 'FX_nrf24l01.ino': ('B XN297 unrelated', 'FX620/FX9630/QIDI/FX8820/SU35(QF009)/BM26: 3-4 ch, ID nibble offsets, addresses differ; "J20" in #801 is FX9630, name collision with KF700 J20', 'superficial (J20 name; FX922 flags live in SGF22, FX8820 in FX)'),
 'XK2_ccnrf.ino': ('B XN297 unrelated', 'XK2/P10: Park10-branded J3 Cub (#1069) uses this; num_ch = 0x21+id0-id1+id2', 'superficial (Park10 brand shared with F22S/F35)'),
 'E016H_nrf24l01.ino': ('B XN297 unrelated', '4 ch, index hopping_frequency_no++ & 0x03', 'none'),
 'MJXQ_ccnrf.ino': ('B XN297 unrelated', '4 ch from ID, 2 packets/channel', 'none'),
 'V2X2_nrf24l01.ino': ('C non-XN297 math precedent', 'nRF24L01 native (Deviation port, in MP since <=2016): sum=id1+id2+id3; table=sum&3 selects one of 4 sixteen-channel tables; increment=(sum&0x1e)>>2', 'mathematical precedent only: 8-bit identity byte sum & 3 used as table selector'),
 'KN_nrf24l01.ino': ('C non-XN297 math precedent', 'hopping_frequency[0] = id0+id1+id2+id3 (byte sum)', 'math only'),
 'Losi_cyrf6936.ino': ('C non-XN297 math precedent', '(id0+id1+id2)%8 selects code', 'math only'),
 'E016HV2_cc2500.ino': ('C non-XN297 math precedent', 'rf_ch_num=(id2+id3)%32+42', 'math only'),
 'XN297Dump_nrf24l01.ino': ('Tool', 'AUTO phase-3 order: min-sample summary; packet_count not reset between targets (see audit)', 'instrument'),
}
rows=[]
for r in raw['rows']:
    fam, note, rel = MANUAL.get(r['file'], (('B XN297 unrelated' if r['xn297'] else 'C non-XN297 RF (out of scope)'), '', 'none established'))
    rows.append(dict(file=r['file'], status=r['status'], xn297_api=r['xn297'], enhanced_tx=r['enhanced'], scrambled=r['scrambled'], bitrates=' '.join(r['bitrates']),
        num_rf_channel_defines=' '.join(r['num_rf_channels_defines']), tx_address_literals=' '.join(r['addr_literals']), hop_freq_from_id=r['hop_from_id'], id_byte_sum_in_source=r['id_sum'],
        id_mask_or_mod=' '.join(r['mod_or_mask_on_id']), hop_index_expressions=' ; '.join(r['hop_index_exprs']), resend_repeats=r['resend'], receive_path=r['telemetry_rx'],
        family_class=fam, relationship_to_SGF22=rel, notes=note))
with open('UPSTREAM_PROTOCOL_CENSUS.csv','w',newline='') as fh:
    w=csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

# ---------------- constraints ----------------
rec = json.load(open('data/reconstructed_constraints_from_timing.json'))
cons=[]
for r in rec:
    cons.append(dict(product=r['product'], identity_raw=r['identity_raw'], channel_set=r['channel_set'], observation_type='DIRECT timing (XN297Dump phase-3 samples, first sample excluded)',
        source_file=r['file'], sha256_prefix=r['sha256_prefix'], provenance=r['provenance'], reference_channel=r['reference_channel'], timed_positions=r['timed_targets'],
        untimed_members=r['untimed_channels'], slot_us=r['nominal_slot_us'], slot_assignment_stable_pm5pct=r['slot_assignment_stable_pm5pct'], xn297dump_printed_summary=r['xn297dump_printed_summary'],
        compatible_directed_cycles=r['compatible_directed_cycles'], compatible_rank_classes=r['compatible_rank_classes'], certainty=r['certainty'], stock_or_mp='stock TX'))
EXTRA = [
 ('SG F22 TX#2','2A DE','21,36,52,68','INFERRED (prior work: image/leakage bursts + sequence on 4 listeners; AUTO order step failed, spurious ref ch18)','in_family_stock/944_15003015_new.3.txt','11c1928fb44b4987','#944 c2059991985 rdba2k','-','-','-','-','-','18:0 (spurious)','21->52->36->68 (prior work)','1324','preferred (strong inference, not re-derived here)'),
 ('KF700 J20 (PID method)','00 0B','15,30,45,61','INFERRED (prior work: enhanced PID per channel across auto.txt, J20TXNobeep, J20TXbeep)','../SGF22_ANCESTRY/primary_sources/captures/1097_19527684_auto.txt','a3cf78dfecbba71a','#1097 c2764765960 rdba2k','-','-','-','-','-','-','15->61->30->45 (prior work)','1423','preferred (independently agrees with new direct timing row)'),
 ('ParkTen F22S','29 B4','15,30,45,61 (row 1 by MP formula; only 45 observed)','MEMBERSHIP only (single-channel ch45 capture)','../SGF22_ANCESTRY/primary_sources/captures/1097_19559351_ch45_f22s.txt','e04880e3fd32a69e','#1097 c2770954534 rdba2k','-','-','15 30 61','-','-','-','all 6','all','unresolved'),
 ('Cheerson CX-10 red (TX B)','50 E1','59,65,70,75','SECONDARY claim: contributor array order 59,75,70,65 (PR #1122 commit 5289eff6); underlying dump never published','-','-','PR #1122 5289eff6 Ettore Forigo/hexwell','-','-','-','-','-','not published','59->75->70->65 (claimed, unverifiable)','1432 (claimed)','unresolved (provenance unverifiable; analogous TX A array was artifact-derived)'),
 ('SG F22 TX2 (code comment)','27 51','12,27,42,57 (row 0 by formula; not observed)','ID only (code comment 4f17f76b/f1171051)','-','-','SGF22 FORCE_ID comments','-','-','-','-','-','-','all 6','all','unresolved'),
 ('SG F22 TX3 (code comment)','2B 0C','12,27,42,57 (row 0 by formula; not observed)','ID only (code comment 4f17f76b)','-','-','SGF22 FORCE_ID comments','-','-','-','-','-','-','all 6','all','unresolved'),
 ('SG F22 receiver-acceptance IDs (rdba2k, MP-generated)','00 00..00 05, 01 00, 02 00, 1F 61..1F 63, many corner IDs','rows 0-4','MEMBERSHIP via MP fixed-channel option scan (aircraft responds); chronology never observed','-','-','#944 c1950959772, c2065683101, c2066977634, c2077726649','-','-','-','-','-','-','not applicable (MP traffic)','-','membership only'),
 ('CX-10 red receiver-acceptance IDs (hexwell, MP-generated)','4C D7, F7 C2, 2D 19, 44 AC work; DF 0C, 81 2A, 56 EB, 84 AF do not (with 55,66,71,60)','55,60,66,71','MEMBERSHIP/acceptance via MP (array order 55,66,71,60)','-','-','#542 c3124679032, c3124756869','-','-','-','-','-','-','not applicable (MP traffic)','-','membership only'),
]
for e in EXTRA:
    cons.append(dict(product=e[0], identity_raw=e[1], channel_set=e[2], observation_type=e[3], source_file=e[4], sha256_prefix=e[5], provenance=e[6], reference_channel=e[7], timed_positions=e[8],
        untimed_members=e[9], slot_us=e[10], slot_assignment_stable_pm5pct=e[11], xn297dump_printed_summary=e[12], compatible_directed_cycles=e[13], compatible_rank_classes=e[14], certainty=e[15],
        stock_or_mp='MP-generated' if 'MP-generated' in e[0] else 'stock TX'))
with open('ALL_FACTORY_TRAVERSAL_CONSTRAINTS.csv','w',newline='') as fh:
    w=csv.DictWriter(fh, fieldnames=list(cons[0])); w.writeheader(); w.writerows(cons)

# ---------------- frozen validation ----------------
def ident_bytes(s):
    b=[int(x,16) for x in s.split()]
    return (b[0],0,b[1]) if len(b)==2 else tuple(b)
VAL = [
 # product, identity, applicability, evidence quality, observed classes, derivation-set flag, note
 ('SG F22 TX#1','1F 61','A1 core','direct + exclusion (68 untimed)','1324','no (known before freeze)','#1097 TX+airplane+VV'),
 ('SG F22 TX#2','2A DE','A1 core','strong inference','1324','no (known before freeze)','#944 new.3 (prior work)'),
 ('KF700 J20','00 0B','A1 core','direct + exclusion (61 untimed) [new]; PID method agrees','1423','no (known before freeze)','#1097 J20TX+Plane+6v phase 3'),
 ('FMS T28 Dump5','0D B6','A1 core','direct, all four timed','1423','no (known before freeze)','#655 Dump5'),
 ('FMS T28 Dump3','0D B6','A1 core','partial (27 precedes 42)','1234 1423','no','#655 Dump3'),
 ('Cheerson CX-10 red TX A','4C D7','A1 core','direct, all four timed (one artifact sample explained)','1423','no (known before freeze)','#542 GiornoMessed'),
 ('Cheerson CX-10 red TX B','50 E1','A1 core','secondary unverifiable array claim','1432 (claimed)','no','PR #1122 5289eff6'),
 ('ParkTen F22S','29 B4','A1 core','membership only','all','no','#1097 ch45_f22s'),
 ('SG F22 TX2 comment','27 51','A1 core','ID only','all','no','code comment'),
 ('SG F22 TX3 comment','2B 0C','A1 core','ID only','all','no','code comment'),
 ('SAYZON F35 TX1','08 00 92','A2 F35 variant','direct, all four timed','1234','YES (hypothesis derived from F35 work)','PR #1231 attachment 36495742'),
 ('SAYZON F35 TX2','08 00 B1','A2 F35 variant','direct, all four timed','1432','YES (hypothesis derived from F35 work)','PR #1231 attachment 36495741'),
]
vrows=[]
for prod, ids, app, ev, obs, deriv, src in VAL:
    b=ident_bytes(ids); s=(b[0]+b[1]+b[2])&0xFF; sel=s&3; pred=RANK[sel]
    if obs=='all': verdict='unresolved'
    elif '(claimed)' in obs: verdict='unresolved (claimed order agrees; not counted)'
    else:
        classes=obs.split()
        if len(classes)==1: verdict='match' if pred==classes[0] else 'CONTRADICTION'
        else: verdict='partial agreement (prediction among compatible classes)' if pred in classes else 'CONTRADICTION'
    vrows.append(dict(product=prod, identity_raw=ids, id0=f"0x{b[0]:02X}", id1=f"0x{b[1]:02X}", id2=f"0x{b[2]:02X}", byte_sum_8bit=s, selector=sel, predicted_rank_cycle=pred,
        observed_or_compatible=obs, applicability_class=app, evidence_quality=ev, in_hypothesis_derivation_set=deriv, verdict=verdict, source=src))
OOF = [
 ('WPL D12/KEI ID A','69 A5 37 4D 8B (addr)','B unrelated XN297','direct x2 (#1120 c3115296657, c3124470371)','1243','n/a','NOT APPLICABLE - but shows a cycle class (1243) the frozen mapping can never output'),
 ('WPL D12/KEI ID B','96 2A A9 32 B4 (addr)','B unrelated XN297','direct x3 (#1120 c3115301119, c3115263599, c3122177968)','1342','n/a','NOT APPLICABLE - 1342 is the reverse of 1243; also outside the mapping range'),
 ('YuXiang E190','B3 13 36 DD D9 (addr)','B unrelated XN297','direct (#1057 body)','1234','n/a','NOT APPLICABLE'),
 ('FX/SU35 (QF009)','91 A7 C0 CC CC (addr)','B unrelated XN297','noisy direct (#1103 su35_planeoff)','1234','n/a','NOT APPLICABLE'),
]
for prod, ids, app, ev, obs, deriv, note in OOF:
    vrows.append(dict(product=prod, identity_raw=ids, id0='', id1='', id2='', byte_sum_8bit='', selector='', predicted_rank_cycle='not computed (identity-byte mapping undefined outside family)',
        observed_or_compatible=obs, applicability_class=app, evidence_quality=ev, in_hypothesis_derivation_set=deriv, verdict=note, source=ev))
with open('FROZEN_MOD4_UPSTREAM_VALIDATION.csv','w',newline='') as fh:
    w=csv.DictWriter(fh, fieldnames=list(vrows[0])); w.writeheader(); w.writerows(vrows)
for v in vrows: print(v['product'], v['selector'], v['predicted_rank_cycle'][:6], v['observed_or_compatible'], '->', v['verdict'][:60])
print('mapping undirected classes:', {RANK[k]: undirected(RANK[k]) for k in RANK})
