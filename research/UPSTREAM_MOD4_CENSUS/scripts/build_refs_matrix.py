#!/usr/bin/env python3
"""Applicability matrix and reference list (manually curated from the upstream git history and the
GitHub issue/PR/comment snapshot in provenance/). Run from research/UPSTREAM_MOD4_CENSUS."""
import csv
U='https://github.com/pascallanger/DIY-Multiprotocol-TX-Module'
APP = [
 # protocol/subtype, applicability class, basis, stock chronology available, MP runtime traversal, MP vs stock, frozen verdict scope, outstanding
 ('SGF22/F22 (SG F22)','A1 core','shared address C7953CBBA5, 12-byte enhanced, 3x1.55 ms, seq +4/cycle, row=(uint8)(id2+id3)%5','yes: 1F 61 (direct+exclusion); 2A DE (inference)','array order a,a+30/31,a+15,a+45/46 = rank 1324 for every ID; start index 2 (packet_sent=0x26)','1F61/2ADE: exact cycle match (sel 0); other IDs: same membership, traversal unknown/identity-dependent if hypothesis holds','in scope; 2/2 agree (1 direct)','TX2 27 51 / TX3 2B 0C orders never observed'),
 ('SGF22/F22S (ParkTen F22S)','A1 core','same address/payload/timing; bind ch 10; packet[0]+6','membership only (ch45)','array order (1324)','unknown (same membership)','in scope; unresolved','chronology for 29 B4'),
 ('SGF22/J20 (KF700 J20)','A1 core','same address/payload/timing; bind ch 28; packet[0]+3','yes: 00 0B direct+exclusion (new) + PID (prior)','array order (1324)','stock 1423 vs MP 1324: same membership, different traversal; flight acceptance reported in #1018 (issue body, c2378116504)','in scope; match','second J20 identity'),
 ('SGF22/T28 (FMS 410mm T-28)','A1 core','same address/payload; F22S/J20 hybrid per Pascal (#655 c5293244389)','yes: 0D B6 direct (all four)','array order (1324)','stock 1423 vs MP 1324: different traversal; user flight report "flew fantastically" (#655 c5342228301)','in scope; match','second T28 identity'),
 ('SGF22/CX10 (Cheerson CX-10 red, PAN2025B50X)','A1 core (frequency set NOT from the 5-row table)','same address C7953CBBA5, 12-byte NON-enhanced, 3x4.16 ms','yes: 4C D7 direct (artifact sample explained); 50 E1 claimed only','fixed arrays 55,66,71,60 (rank 1342) and 59,75,70,65 (1432)','4C D7: MP 1342 vs stock 1423 = different undirected cycle; MP array copied an artifact-corrupted XN297Dump summary; 4 IDs with all four selectors accepted MP order (#542 c3124756869)','in scope; match (4C D7); 50 E1 unresolved','raw dump for 50 E1; additional CX-10 red TXs'),
 ('SGF22/F35 (SAYZON F35) - PR #1231 only','A2 variant (derivation set)','same bind address, CRC-8 flight address 55 id0 00 id2 crc, 9-byte, 2x3.97 ms, row=(uint8)(id0+id2)%5','yes: 08 00 92 and 08 00 B1 direct','PR #1231 V11: table order (1324) via hopping_frequency[(packet_count>>1)&3]','both stock orders differ from MP table order; bench/flight acceptance reported by user','in scope but NOT independent (hypothesis derived here)','third F35 identity'),
 ('SGF22 FX922 flags','A1 core (flag variant)','flags in SGF22 packet[8]','none','array order','unknown','unresolved','any capture'),
 ('FX/FX8820 SU-35 (#1232)','B unrelated XN297','3 channels b,b+5,b+12; different bind address','author OEM dump (3-ch)','ascending','n/a','not applicable (3 channels)','-'),
 ('FX/FX9630 "J20" (#801)','B unrelated XN297 (name collision)','address 00CE319B73, 7-byte','dumps in #801 (bind/flight)','FX table','n/a','not applicable','-'),
 ('FX/SU35 QF009 (#1103)','B unrelated XN297','address 91A7C0CCCC, 9-byte, 4 ch 19/39/59/79','noisy stock timing: ascending','FX','n/a','not applicable','-'),
 ('WPL (D12/KEI, #1120)','B unrelated XN297','address 69A5374D8B/962AA932B4, 16-byte, ~9.9 ms slots','yes: two IDs, 1243-class cycles','WPL code','n/a','not applicable; demonstrates frozen mapping is not a universal XN297 rule','-'),
 ('YuXiang E190 (#1057)','B unrelated XN297','address B31336DDD9, 9-byte','yes: ascending','YuXiang code','n/a','not applicable','-'),
 ('XK2/P10 (Park10 J3 Cub, #1069)','B unrelated XN297 (brand collision)','CC CC.. addresses, plane-talks-first bind, 9-byte','partial','XK2 code','n/a','not applicable','-'),
 ('Sayzon V214 P-51D / A160 (#1195)','unknown (unsupported; XN297L-compatible TX per photos)','same brand as F35; no dumps yet','none (Pascal requested SPI dumps)','none','n/a','unknown - high-value target','SPI or AUTO dumps'),
 ('Bayang, CX10 green/blue, H8_3D, MJXQ, E016H, Kamtom, XERALL, UDIRC, POTENSIC, JJRC345, H36, MouldKg, Q90C, GW008, SHENQI2, OMP, V911S, JIABAILE, BUGSMINI, EazyRC, GD00X, KF606, V761, XK, DM002, CG023, Hontai, Q303, ZSX (and deleted Tiger, FX816)','B unrelated XN297','different addresses, payloads, channel derivations','not searched for chronology beyond issue corpus','array order / formula','n/a','not applicable','-'),
 ('V2X2 (nRF24L01 native)','C non-XN297 (mathematical precedent)','sum=id1+id2+id3; sum&3 selects 1 of 4 hop tables','n/a','table[sum&3]','n/a','not applicable; precedent for byte-sum&3 selector','-'),
]
with open('PROTOCOL_FAMILY_APPLICABILITY_MATRIX.csv','w',newline='') as fh:
    w=csv.writer(fh); w.writerow(['protocol_or_subtype','applicability_class','basis_for_class','stock_chronology_available','mp_runtime_traversal','mp_vs_stock_compatibility','frozen_hypothesis_scope_and_result','outstanding_evidence']); w.writerows(APP)
REF = [
 # ref_type, ref, date, author, url, topic, finding, relevance
 ('commit','31a9f686','2024-02-15','pascallanger',U+'/commit/31a9f686','SGF22 introduced','hop array copied from one stock dump: "Original dump=>21,52,36,68" (1F 61)','one stock TX supplied initial order'),
 ('commit','5f9ac82e','2024-02-19','pascallanger',U+'/commit/5f9ac82e','SGF22.5 multiple IDs, 1 set of frequencies','5-row table: every row uses the 1F 61 interleave a,a+30/31,a+15,a+45/46','single order reused for all identities'),
 ('commit','f1171051','2024-03-21','pascallanger',U+'/commit/f1171051','Fix none working IDs','&0x7F quick fix; comment TX2 27 51','additional stock identity (ID only)'),
 ('commit','4f17f76b','2024-03-29','pascallanger',U+'/commit/4f17f76b','SGF22 new flag','comment TX3 2B 0C, TX2/TX3 start seq 0x26','additional stock identity (ID only)'),
 ('commit','9d383432','2024-04-24','pascallanger',U+'/commit/9d383432','carry-corrected %5 row','row = ((id2<<8|id3) - (id2>0xFF-id3)) % 5 == (uint8)(id2+id3) % 5','8-bit identity byte sum already implicit upstream'),
 ('commit','64ea7111','2024-09-02','pascallanger',U+'/commit/64ea7111','F22S sub protocol','reuses SGF22 table order','membership-only reuse'),
 ('commit','f58f7800','2024-09-26','rdba2k',U+'/commit/f58f7800','J20 (#1023)','reuses SGF22 table order','membership-only reuse'),
 ('commit','5289eff6','2025-07-26','Ettore Forigo (hexwell)',U+'/commit/5289eff6','PR #1122 first CX-10 red','hard-coded 4C D7: 55,66,71,60 and 50 E1: 59,75,70,65','array = XN297Dump printed summary order (artifact for 4C D7)'),
 ('commit','35f28476','2025-07-28','pascallanger',U+'/commit/35f28476','SGF22/CX10','"Only 2 IDs"','fixed arrays'),
 ('commit','1fa5452c','2026-08-14','pascallanger',U+'/commit/1fa5452c','SGF22/T28','T28 = F22S/J20 hybrid, table order','membership-only reuse'),
 ('commit','86778c59','2020-01-12','pascallanger',U+'/commit/86778c59','XN297Dump new auto mode','phase-3 min-sample "Channel order"; packet_count not reset between target channels','instrument artifact mechanism'),
 ('commit','85810ab2','2026-12-16','MRC3742',U+'/commit/85810ab2','upstream master HEAD inspected','FX8820 added (#1232)','coverage anchor'),
 ('commit','3a47599e','2026-12-14','avgbob',U+'/pull/1231/commits/3a47599e','PR #1231 F35','comment "Row = (uint8_t)(high+low) % 5 ... since 256 = 1 mod 5"','first explicit byte-sum formulation (user own work; not modified)'),
 ('commit','87de5b53 / bd92f5b1','2016-12','pascallanger / tipouic',U+'/blob/master/Multiprotocol/V2X2_nrf24l01.ino','V2X2 hop table selection','sum=id1+id2+id3; sum&0x03 selects one of 4 tables','mathematical precedent (non-XN297)'),
 ('issue_comment','#944 c1943052880','2024-02-14','rdba2k',U+'/issues/944#issuecomment-1943052880','first prototype REALACC_nrf24l01.ino (att 14275169, now recovered)','fixed array 21,52,36,68 from original dump','one stock TX supplied order'),
 ('issue_comment','#944 c1945911193','2024-02-15','pascallanger',U+'/issues/944#issuecomment-1945911193','timing','3 packets every 1550 us, 11950 us between channels; sequence constant over 4 channels then +4','dwell/sequence model'),
 ('issue_comment','#944 c1948052465','2024-02-16','pascallanger',U+'/issues/944#issuecomment-1948052465','fixed-channel option scan method','XN297_RFChannel(option): "at one point you should get control of the plane"','fixed-channel control used to find membership'),
 ('issue_comment','#944 c1950959772','2024-02-18','rdba2k',U+'/issues/944#issuecomment-1950959772','membership per ID (rows)','IDs 00 00..1F 63 -> rows listed in table order','other identities supplied membership, not chronology'),
 ('issue_comment','#944 c1951424555','2024-02-18','rdba2k',U+'/issues/944#issuecomment-1951424555','5-row table code (att 14324125, now recovered)','switch(temp%5) rows all in 1F 61 interleave','order reused'),
 ('issue_comment','#944 c2014625027','2024-03-22','pascallanger',U+'/issues/944#issuecomment-2014625027','IDs >0x80 fail','E5 F2 etc. do not work -> quick fix','row formula correction history'),
 ('issue_comment','#944 c2059991985','2024-04-16','rdba2k',U+'/issues/944#issuecomment-2059991985','second SG F22 TX 2A DE capture (new.3.txt)','AUTO order step failed (spurious ref ch18)','partial chronology'),
 ('issue_comment','#944 c2066977634','2024-04-19','rdba2k',U+'/issues/944#issuecomment-2066977634','carry modifier discovery','modifier=1 when [2]>0x7F && [3]>0x7F (refined to overflow)','byte-sum structure'),
 ('issue_comment','#944 c2073825970','2024-04-24','rdba2k',U+'/issues/944#issuecomment-2073825970','carry fix code (att 15084770)','tmp = id2 > 0xFF-id3','byte-sum structure'),
 ('issue_comment','#542 c2891963251','2025-05-19','hexwell',U+'/issues/542#issuecomment-2891963251','CX-10 red stock AUTO dump (paste GiornoMessed)','printed summary 55,66,71,60','stock capture'),
 ('issue_comment','#542 c3124679032','2025-07-27','hexwell',U+'/issues/542#issuecomment-3124679032','%5 rule fails for CX-10 red','DF 0C, 81 2A, 56 EB, 84 AF do not work with 55,66,71,60','membership not from SGF22 rows'),
 ('issue_comment','#542 c3124756869','2025-07-27','hexwell',U+'/issues/542#issuecomment-3124756869','acceptance of MP order','4C D7, F7 C2, 2D 19, 44 AC all work with 55,66,71,60 (selectors 3,1,2,0)','receiver tolerance of a fixed non-stock order across identities'),
 ('issue_comment','#542 c3127162826','2025-07-28','hexwell',U+'/issues/542#issuecomment-3127162826','"works flawlessly"','bench functional acceptance','functional test only'),
 ('pull_request','#1122','2025-07-26','hexwell',U+'/pull/1122','CX-10 red prototype','"Algorithm to calculate channels from TX ID. Two examples included"','origin of 50 E1 array'),
 ('issue_comment','#655 c5291919397','2026-08-14','pascallanger',U+'/issues/655#issuecomment-5291919397','XN297Dump limitation','"one channel is repeating quickly which makes it ignore everything else"; would need to change xn297dump to capture order and timing','instrument limitation acknowledged'),
 ('issue_comment','#655 c5293004645','2026-08-14','wiilover22',U+'/issues/655#issuecomment-5293004645','T28 Dump5 (stock)','12,57,27,42 timing','stock capture'),
 ('issue_comment','#655 c5293244389','2026-08-14','pascallanger',U+'/issues/655#issuecomment-5293244389','T28 = F22S/J20 mix','SGF22/T28 created','family membership'),
 ('issue_comment','#655 c5303267202','2026-08-15','wiilover22',U+'/issues/655#issuecomment-5303267202','T28 channels','"using CH12, 27, 42, and 57 ... PID=0"','membership'),
 ('issue_comment','#655 c5342228301','2026-08-19','wiilover22',U+'/issues/655#issuecomment-5342228301','flight report','"It flew fantastically" with MP table order (1324) vs stock 1423','flight report treated as confirmation'),
 ('issue_comment','#1097 c2764358369','2025-03-30','rdba2k',U+'/issues/1097#issuecomment-2764358369','SG F22 1F 61 AUTO dump','21->52 1 slot, 21->36 2 slots','stock capture'),
 ('issue_comment','#1097 c2764365218','2025-03-30','rdba2k',U+'/issues/1097#issuecomment-2764365218','J20 low-voltage AUTO dump','15->30 2 slots, 15->45 3 slots (new direct evidence)','stock capture'),
 ('issue_comment','#1097 c2770954534','2025-04-02','rdba2k',U+'/issues/1097#issuecomment-2770954534','F22S ch45','membership only','stock capture'),
 ('issue','#1195','2026-10-05','rise2Bfree-mh',U+'/issues/1195','Sayzon V214 P-51D / A160 unsupported','XN297L-compatible TX; Pascal requests SPI dumps (c6021164671); Hilly13 plans capture (c7472858686)','future target'),
 ('pr_comment','#1231 c7799682322','2026-12-17','pascallanger',U+'/pull/1231#issuecomment-7799682322','F35 order','"scrambled and not even following the same pattern"; no convention offered','no prior documentation of selector'),
 ('pr_comment','#1231 c7804768840','2026-12-17','avgbob',U+'/pull/1231#issuecomment-7804768840','F35 AUTO raw dumps attached','TX2 file hash 4f911532... = previously missing TX2 raw','recovered primary capture'),
 ('pr_comment','#1231 c7814132833','2026-12-17','pascallanger',U+'/pull/1231#issuecomment-7814132833','receiver-interrogation proposal','channel-drop test; "pretty sure the plane will work using a single frequency" (speculation)','HOPDIAG design input; tolerance speculation'),
 ('issue','#1069','2025-01-31','bad-andy-rc',U+'/issues/1069','Park10 J3 Cub','resolved as XK2 variant','brand != family'),
 ('issue','#801','2023-01','richardclli',U+'/issues/801','FX9630 "J20"','FX family, not KF700 J20','name != family'),
 ('issue_comment','#1120 c3115296657 / c3124470371','2025-07','Pencilvestr',U+'/issues/1120#issuecomment-3115296657','WPL KEI stock order ID A','23->37->70->54 (1243 class)','out-of-family; non-universality'),
 ('issue_comment','#1120 c3115301119 / c3115263599 / c3122177968','2025-07','Pencilvestr',U+'/issues/1120#issuecomment-3115301119','WPL KEI stock order ID B','61->29->12->42 (1342 = reverse 1243)','out-of-family; non-universality'),
 ('issue','#1057','2025-01-10','pascallanger',U+'/issues/1057','E190 stock order','50->53->66->73 ascending','out-of-family'),
 ('discussion','#1064','2025-01-24','yawarts1',U+'/discussions/1064','FLYBear FX922','binds with SGF22/F22; modes added as flags 1.3.4.22/23','additional A1 product; no capture'),
 ('rcgroups','post 52092565 (thread 2165676 p.1657)','2024-02','rdba2k','https://www.rcgroups.com/forums/showpost.php?p=52092565','SG F22 note.txt, TX photos','NOT RETRIEVED (HTTP 402 to fetcher; curl got a 202 proof-of-work challenge page)','unresolved reference'),
]
with open('ALL_RELEVANT_UPSTREAM_REFERENCES.csv','w',newline='') as fh:
    w=csv.writer(fh); w.writerow(['ref_type','reference','date','author','url','topic','finding','relevance']); w.writerows(REF)
print(len(APP), len(REF))
