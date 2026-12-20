# LIVE-UNVALIDATED: HOPDIAG-NG collection report: Contribution SAYZON P-51 2026-12-20 2101 / S01-20261220-100101. Captured by the IRX4 module with firmware that has not been validated on hardware.

Generated 2026-12-20 21:49:53 by hdng-passive/1. Receive-only.

## Discovered link

| Item | Value | Label |
|---|---|---|
| bit_rate | `1000000` | LIVE-UNVALIDATED · MEASURED |
| address_before_block | `"550800148F"` | LIVE-UNVALIDATED · DERIVED |
| inner_check | `{"present": false, "distinct_frames": 100}` | LIVE-UNVALIDATED · INFERRED |
| fields | `{"shoulderlong": [0, 6], "switch3": [5]}` | LIVE-UNVALIDATED · INFERRED |
| channel 27 | transmitter alone (bind) | LIVE-UNVALIDATED · MEASURED |
| channel 36 | link (operational) | LIVE-UNVALIDATED · MEASURED |
| link_period_us | `31860.0` | LIVE-UNVALIDATED · MEASURED (instrument clock) |

## Findings

| Finding | Label | Statement | Evidence |
|---|---|---|---|
| energy_tx_on | LIVE-UNVALIDATED · MEASURED | energy that appears in phase tx_on: channels [27, 64, 74, 14] (survey 150 ms, -70 dBm) | A001, A002 |
| rate | LIVE-UNVALIDATED · MEASURED | bit rate 1000000 bit/s (frames validated after the XN297 preamble; not found by the blind rate search, which this module cannot run above 500 kbit/s) | A041 |
| check_coverage | LIVE-UNVALIDATED · DERIVED | the XN297 CRC-16 covers address and payload (scrambled, enhanced): it closed on every accepted frame of this session | A049 |
| link_channel | LIVE-UNVALIDATED · MEASURED | bound link frames decode best on ch 36 (156 frames in a 2 s membership capture, address 550800148f) | A054, A055, A056, A057, A058, A059, A060, A061, A062, A063, A064, A065, A066, A067, A068, A069, A070 |
| frames_tx_on | LIVE-UNVALIDATED · DERIVED | tx_on on ch 28: 146 valid XN297 frames of address c7953cbba5, 1 distinct payloads | A044 |
| frames_startup | LIVE-UNVALIDATED · DERIVED | startup on ch 28: 3 valid XN297 frames of address c7953cbba5, 2 distinct payloads; other addresses closing the check: {'550800148f': 1} | A047 |
| startup_rare_frames | LIVE-UNVALIDATED · MEASURED | start-up/bind frames not seen with the transmitter alone nor on the link: {'a100000000080014': 2} | A047 |
| timing | LIVE-UNVALIDATED · MEASURED | ch 36: revisit time 31860.0 +- 0.3 us (interval between frames on this ONE channel, instrument clock; this is not the packet period when the link hops), 2.32 decoded frames per dwell; capture busy 256 us | A138 |
| link_identity | LIVE-UNVALIDATED · MEASURED | link identity 550800148f corroborated: 551 frames on 5 channel(s) {36: 156, 52: 110, 21: 128, 68: 135, 20: 22} in the membership captures (taken after the link capture) | A049 |
| autonomous_collection | LIVE-UNVALIDATED · MEASURED | autonomous receive-only loop: 3 round(s), 4 acquisition(s); established 7 -> 7 of 9 properties; useful 1, insufficient 3, failed 0, instrument-limited 0; stopped: no new information in 2 consecutive rounds | A139, A140, A141, A142 |
| bind_transition | LIVE-UNVALIDATED · MEASURED | after binding the link uses XN297 address 550800148f (transmitter alone: c7953cbba5); same framing (scrambled, enhanced, 8 payload bytes); 270 valid frames on ch 21 | A044, A049 |
| byte_roles | LIVE-UNVALIDATED · MEASURED | constant []; variable [0, 1, 4, 7, 8]; state ['5=18/10/14/08', '6=00/20']; dominant-with-variants ["2=80 (96.4%; episodic ['64', '01', 'FF', '87']; sporadic ['38', '04', '85', 'BB', 'A1', 'C5'])", "3=80 (99.6%; episodic ['39', '01', '81']; sporadic ['5F'])"] | A072, A078, A080, A090, A096, A098, A102, A104, A106, A108, A110, A112, A114, A116, A118, A120, A122, A124, A126, A128, A130 |
| control_fields | LIVE-UNVALIDATED · UNRESOLVED | no field follows a control; flags [('throttle', 'byte 1 bit 4'), ('throttle', 'byte 1 bit 6')]; varying bytes not explained [0, 2, 3, 4, 6]; control experiments run: 7; still needed: [('throttle', 'repeat_steps'), ('elevator', 'repeat_steps'), ('rudder', 'repeat_steps'), ('aileron', 'repeat_steps')] | A072, A078, A080, A090, A096, A098, A102, A104, A106, A108, A110, A112, A114, A116, A118, A120, A122, A124, A126, A128, A130, A131, A132, A133, A134, A135, A136, A137 |
| energy_link_rest | LIVE-UNVALIDATED · MEASURED | energy that appears in phase link_rest: channels [22, 68, 52, 64] (survey 150 ms, -70 dBm) | A001, A048 |
| family_model | LIVE-UNVALIDATED · MEASURED | sgf22-v13-identity prediction CONFIRMED on the air: channels [21, 52, 36, 68] carry {21: 64, 52: 66, 36: 78, 68: 60} operational frames (1.0 s each); predicted address 550800148f = measured | A050, A051, A052, A053 |
| fast_family | LIVE-UNVALIDATED · MEASURED | frames that follow the XN297 preamble 71 0F 55 at 1000000 bit/s pass the XN297 16-bit frame check: 23 receptions of 23 distinct captures (1 distinct payloads) on channel(s) [28] | A041 |
| fast_framing | LIVE-UNVALIDATED · DERIVED | XN297 framing: scrambled, enhanced (with packet control field), address plus payload 13 bytes. Address/payload split not decidable from these captures: 5-byte address c7953cbba5. With the longest address: 5-byte address c7953cbba5, 8 payload bytes; constant payload bytes: [0, 1, 2, 3, 4, 5, 6, 7] | A041 |
| followup_evidence | LIVE-UNVALIDATED · MEASURED | follow-up for missing evidence: 1 of 1 planned observations obtained data; findings produced or updated: none; 0 refused, 0 abstained | A142 |
| frame_classes | LIVE-UNVALIDATED · MEASURED | frame classes of identity 550800148f: {0: {'frames': 8, 'distinct': 1}, 1: {'frames': 17, 'distinct': 1}, 9: {'frames': 802, 'distinct': 60}}; operational class 9-byte payloads (most distinct payloads); per channel: {36: {9: 156}, 52: {9: 110}, 21: {9: 128, 0: 2, 1: 4}, 68: {9: 135}, 20: {9: 22}} |  |
| hop_timing | LIVE-UNVALIDATED · UNRESOLVED | revisit time of channel 36 is 31860.0 us; hop channels found: 0 []; the packet period is not established (burst repetition from the energy trace: none). revisit / channels = 31860.0 us would be the packet period only if each channel is used once per tour | A138, A054 |
| membership_link_rest | LIVE-UNVALIDATED · MEASURED | frames of the link on [20, 21, 36, 52, 68]; roles {36: 'primary', 52: 'unresolved', 21: 'unresolved', 68: 'unresolved', 20: 'unresolved'}; nothing on [6, 22, 26, 28, 35, 37, 42, 44, 64, 69, 71, 72]; channels whose level rose with the link but were NOT tested: [0, 5, 8, 13, 18, 19, 23, 24, 29, 43, 49, 50, 51, 53, 54, 55, 65, 66, 67, 75, 77, 78, 82, 83] | A054, A055, A056, A057, A058, A059, A060, A061, A062, A063, A064, A065, A066, A067, A068, A069, A070 |
| short_frames | LIVE-UNVALIDATED · MEASURED | 6 frames of the link identity shorter than the link payload (9 bytes): lengths {0: 2, 1: 4} on channels {21: 6}; kept as observations (origin not established: the aircraft's replies are one possibility) |  |

## Interpretations (INFERRED, not measured)

- no embedded check found: none of the tested CRC-16 forms (any contiguous cover, result in any two varying bytes) holds on 100 distinct link frames (follow-up); an untested form cannot be excluded
- bytes following each control: {'shoulderlong': [0, 6], 'switch3': [5]}; bytes changing with several controls (checks / mixes): [1]; ['shoulder', 'shoulderlong'] contrasted with rest only (one position answered); bytes [2, 8] differ between two captures but are spread over the same values in both (counter-like): not attributed
- family model(s) fit the measured address: sgf22-v13-identity -> address 550800148f, channels [21, 52, 36, 68]

## Instrument model and limitations

- largest raw capture accepted: 32 bytes
- capture re-arm: 200 us ASSUMED; upper bound from data: 117 us
- clock: UNRESOLVED: one instrument, no time reference; a period measured here and on another instrument differ by the two clocks' ppm offsets

## Decision trail

| # | Question | Phase | Choice | Reason |
|---|---|---|---|---|
| 1 | X1 XN297 scan | tx_on | scan every channel 0..84 (energy-ranked first) | no XN297 frame on the energy-ranked channels [27, 64, 74, 14] |
| 2 | X1 chip-family scan | tx_on | scan stopped at ch 28 (pass 1, 1000000 bit/s), neighbours checked | frames of one XN297 identity accepted (33 scan captures) |
| 3 | X2 XN297 collection | tx_on | continue the guided collection on ch 28 with the XN297 frame check | the chip-family stage validated the framing (XN297 framing: scrambled, enhanced (with packet control field), address plus pay); the link stages decode with it |
| 4 | X2 bind | startup | bind capture 1: bind NOT seen | 1180 frames of the transmitter-alone address, 0 new payloads, other addresses {} |
| 5 | X2 bind | startup | bind capture 2: bind seen | 3 frames of the transmitter-alone address, 1 new payloads, other addresses {'550800148f': 1} |
| 6 | Q6 membership | link_rest | derived configuration on [36, 52, 21, 68, 22, 64, 72, 6, 42, 28, 35, 37, 20, 69, 71, 44, 26] | which energy candidates and advertised channels [21, 28] carry the same frames, and whether they are hop channels or copies; [35, 37, 20, 69, 71, 44, 26] added: beside a candidate and about as strong |
| 7 | X2 link channel | link_rest | guided steps on ch 36 | ch 36: 127 strong / 156 operational frames in the membership captures, ch 21: 127 / 128 (adjacent channels grouped, the group's best channel used) |
| 8 | Q9 step quality | link_throttle_half | throttle=half: no_change | 588 identity frames in the best of 3 attempt(s) on ch 36 |
| 9 | Q9 step quality | link_throttle_full | throttle=full: useful | 587 identity frames in the best of 1 attempt(s) on ch 36 |
| 10 | Q9 step quality | link_elevator_left | elevator=left: no_change | 592 identity frames in the best of 3 attempt(s) on ch 36 |
| 11 | Q9 step quality | link_elevator_right | elevator=right: no_change | 567 identity frames in the best of 3 attempt(s) on ch 36 |
| 12 | Q9 step quality | link_rudder_left | rudder=left: useful | 533 identity frames in the best of 3 attempt(s) on ch 36 |
| 13 | Q9 step quality | link_rudder_right | rudder=right: useful | 554 identity frames in the best of 1 attempt(s) on ch 36 |
| 14 | Q9 step quality | link_aileron_left | aileron=left: useful | 566 identity frames in the best of 2 attempt(s) on ch 36 |
| 15 | Q9 step quality | link_aileron_right | aileron=right: useful | 565 identity frames in the best of 1 attempt(s) on ch 36 |
| 16 | Q9 step quality | link_switch3_p1 | switch3=p1: useful | 589 identity frames in the best of 1 attempt(s) on ch 36 |
| 17 | Q9 step quality | link_switch3_p2 | switch3=p2: useful | 584 identity frames in the best of 1 attempt(s) on ch 36 |
| 18 | Q9 step quality | link_switch3_p3 | switch3=p3: useful | 594 identity frames in the best of 1 attempt(s) on ch 36 |
| 19 | Q9 step quality | link_shoulder_press | shoulder=press: useful | 725 identity frames in the best of 1 attempt(s) on ch 36 |
| 20 | Q9 step quality | link_shoulderlong_hold | shoulderlong=hold: useful | 691 identity frames in the best of 1 attempt(s) on ch 36 |
| 21 | Q9 step quality | link_trimthr_away | trimthr=away: useful | 857 identity frames in the best of 1 attempt(s) on ch 36 |
| 22 | Q9 step quality | link_trimthr_back | trimthr=back: useful | 865 identity frames in the best of 1 attempt(s) on ch 36 |
| 23 | Q9 step quality | link_trimele_away | trimele=away: useful | 874 identity frames in the best of 1 attempt(s) on ch 36 |
| 24 | Q9 step quality | link_trimele_back | trimele=back: useful | 869 identity frames in the best of 1 attempt(s) on ch 36 |
| 25 | Q9 step quality | link_trimrud_away | trimrud=away: useful | 873 identity frames in the best of 1 attempt(s) on ch 36 |
| 26 | Q9 step quality | link_trimrud_back | trimrud=back: useful | 909 identity frames in the best of 1 attempt(s) on ch 36 |
| 27 | Q9 step quality | link_trimail_away | trimail=away: useful | 868 identity frames in the best of 1 attempt(s) on ch 36 |
| 28 | Q9 step quality | link_trimail_back | trimail=back: useful | 883 identity frames in the best of 1 attempt(s) on ch 36 |
| 29 | Q9b control experiment | offer_other | repeat_steps throttle -> quarter | no field follows throttle yet |
| 30 | Q9b control experiment | link_throttle_quarter | repeat_steps elevator -> half_left | no field follows elevator yet |
| 31 | Q9b control experiment | link_elevator_half_left | repeat_steps elevator -> half_right | no field follows elevator yet |
| 32 | Q9b control experiment | link_elevator_half_right | repeat_steps rudder -> half_left | no field follows rudder yet |
| 33 | Q9b control experiment | link_rudder_half_left | repeat_steps rudder -> half_right | no field follows rudder yet |
| 34 | Q9b control experiment | link_rudder_half_right | repeat_steps aileron -> half_left | no field follows aileron yet |
| 35 | Q9b control experiment | link_aileron_half_left | repeat_steps aileron -> half_right | no field follows aileron yet |
| 36 | Q10 timing | link_rest | capture 32 bytes on ch 36 | shortest capture holding the whole block (instrument model): least busy time, best chance to see a second frame inside a dwell |

## Acquisitions

| Id | Question | Phase | Setup | Outcome | Lines | Note |
|---|---|---|---|---|---|---|
| A001 | Q1 energy | tx_off | `chip cc2500 / phy 500000 250000 812000 / chplan 2400000000 1000000 / rssiscan 0 83 150 70` | completed | 85 |  |
| A002 | Q1 energy | tx_on | `chip cc2500 / phy 500000 250000 812000 / chplan 2400000000 1000000 / rssiscan 0 83 150 70` | completed | 85 |  |
| A003 | X1 chip-family preamble | tx_on | `chip nrf24 / preset nrf1m / ch 27 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A004 | X1 chip-family preamble | tx_on | `chip nrf24 / preset nrf1m / ch 64 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A005 | X1 chip-family preamble | tx_on | `chip nrf24 / preset nrf1m / ch 74 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A006 | X1 chip-family preamble | tx_on | `chip nrf24 / preset nrf1m / ch 14 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A007 | X1 chip-family preamble | tx_on | `chip cc2500 / preset nrf250k / ch 27 / sync 0f55 / rxraw 32 85` | completed | 0 | the CC2500 correlates the last 16 bits of the 24-bit sync: captures that only share those 16 bits are possible |
| A008 | X1 chip-family preamble | tx_on | `chip cc2500 / preset nrf250k / ch 64 / sync 0f55 / rxraw 32 85` | completed | 0 | the CC2500 correlates the last 16 bits of the 24-bit sync: captures that only share those 16 bits are possible |
| A009 | X1 chip-family preamble | tx_on | `chip cc2500 / preset nrf250k / ch 74 / sync 0f55 / rxraw 32 85` | completed | 0 | the CC2500 correlates the last 16 bits of the 24-bit sync: captures that only share those 16 bits are possible |
| A010 | X1 chip-family preamble | tx_on | `chip cc2500 / preset nrf250k / ch 14 / sync 0f55 / rxraw 32 85` | completed | 0 | the CC2500 correlates the last 16 bits of the 24-bit sync: captures that only share those 16 bits are possible |
| A011 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 27 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A012 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 64 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A013 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 74 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A014 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 14 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A015 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 0 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A016 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 1 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A017 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 2 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A018 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 3 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A019 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 4 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A020 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 5 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A021 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 6 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A022 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 7 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A023 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 8 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A024 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 9 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A025 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 10 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A026 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 11 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A027 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 12 / sync 710f55 / rxraw 32 85` | completed | 2 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A028 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 13 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A029 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 15 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A030 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 16 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A031 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 17 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A032 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 18 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A033 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 19 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A034 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 20 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A035 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 21 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A036 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 22 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A037 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 23 / sync 710f55 / rxraw 32 85` | completed | 2 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A038 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 24 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A039 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 25 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A040 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 26 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A041 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 28 / sync 710f55 / rxraw 32 85` | completed | 23 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A042 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 27 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A043 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 29 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A044 | X2 transmitter alone | tx_on | `chip nrf24 / preset nrf1m / ch 28 / sync 710f55 / rxraw 32 75` | completed | 146 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A045 | X2 start-up | startup | `(continued: no stop, no retune)` | completed | 1181 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A046 | X2 receiver alone | rx_only | `chip nrf24 / preset nrf1m / ch 28 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A047 | X2 start-up | startup | `chip nrf24 / preset nrf1m / ch 28 / sync 710f55 / rxraw 32 75` | completed | 5 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A048 | Q1 energy | link_rest | `chip cc2500 / phy 500000 250000 812000 / chplan 2400000000 1000000 / rssiscan 0 83 150 70` | completed | 85 |  |
| A049 | X2 link | link_rest | `chip nrf24 / preset nrf1m / ch 21 / sync 710f55 / rxraw 32 75` | completed | 274 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A050 | X2 family check | link_rest | `chip nrf24 / preset nrf1m / ch 21 / sync 710f55 / rxraw 32 75` | completed | 67 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A051 | X2 family check | link_rest | `chip nrf24 / preset nrf1m / ch 52 / sync 710f55 / rxraw 32 75` | completed | 86 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A052 | X2 family check | link_rest | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 90 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A053 | X2 family check | link_rest | `chip nrf24 / preset nrf1m / ch 68 / sync 710f55 / rxraw 32 75` | completed | 77 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A054 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 175 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A055 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 52 / sync 710f55 / rxraw 32 75` | completed | 149 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A056 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 21 / sync 710f55 / rxraw 32 75` | completed | 135 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A057 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 68 / sync 710f55 / rxraw 32 75` | completed | 154 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A058 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 22 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A059 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 64 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A060 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 72 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A061 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 6 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A062 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 42 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A063 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 28 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A064 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 35 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A065 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 37 / sync 710f55 / rxraw 32 75` | completed | 15 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A066 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 20 / sync 710f55 / rxraw 32 75` | completed | 64 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A067 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 69 / sync 710f55 / rxraw 32 75` | completed | 1 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A068 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 71 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A069 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 44 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A070 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 26 / sync 710f55 / rxraw 32 75` | completed | 1 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A071 | Q9 pre-action | ready_throttle_half | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 417 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A072 | Q9 fields | link_throttle_half | `(continued: no stop, no retune)` | completed | 662 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 47790 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A073 | Q9 pre-action | retry_throttle_half_1 | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 1038 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A074 | Q9 fields | link_throttle_half | `(continued: no stop, no retune)` | completed | 675 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 146070 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A075 | Q9 pre-action | retry_throttle_half_2 | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 1869 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A076 | Q9 fields | link_throttle_half | `(continued: no stop, no retune)` | completed | 679 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 267750 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A077 | Q9 pre-action | ready_throttle_full | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 432 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A078 | Q9 fields | link_throttle_full | `(continued: no stop, no retune)` | completed | 666 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 51210 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A079 | Q9 pre-action | ready_elevator_left | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 418 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A080 | Q9 fields | link_elevator_left | `(continued: no stop, no retune)` | completed | 687 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 51750 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A081 | Q9 pre-action | retry_elevator_left_1 | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 1256 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A082 | Q9 fields | link_elevator_left | `(continued: no stop, no retune)` | completed | 699 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 196380 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A083 | Q9 pre-action | retry_elevator_left_2 | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 1003 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A084 | Q9 fields | link_elevator_left | `(continued: no stop, no retune)` | completed | 718 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 162270 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A085 | Q9 pre-action | ready_elevator_right | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 466 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A086 | Q9 fields | link_elevator_right | `(continued: no stop, no retune)` | completed | 695 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 61110 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A087 | Q9 pre-action | retry_elevator_right_1 | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 1068 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A088 | Q9 fields | link_elevator_right | `(continued: no stop, no retune)` | completed | 723 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 163260 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A089 | Q9 pre-action | retry_elevator_right_2 | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 1312 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A090 | Q9 fields | link_elevator_right | `(continued: no stop, no retune)` | completed | 717 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 199170 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A091 | Q9 pre-action | ready_rudder_left | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 478 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A092 | Q9 fields | link_rudder_left | `(continued: no stop, no retune)` | completed | 700 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 67770 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A093 | Q9 pre-action | retry_rudder_left_1 | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 1027 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A094 | Q9 fields | link_rudder_left | `(continued: no stop, no retune)` | completed | 691 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 155160 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A095 | Q9 pre-action | retry_rudder_left_2 | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 312 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A096 | Q9 fields | link_rudder_left | `(continued: no stop, no retune)` | completed | 656 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 35640 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A097 | Q9 pre-action | ready_rudder_right | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 466 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A098 | Q9 fields | link_rudder_right | `(continued: no stop, no retune)` | completed | 700 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 62640 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A099 | Q9 pre-action | ready_aileron_left | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 444 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A100 | Q9 fields | link_aileron_left | `(continued: no stop, no retune)` | completed | 681 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 56790 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A101 | Q9 pre-action | retry_aileron_left_1 | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 754 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A102 | Q9 fields | link_aileron_left | `(continued: no stop, no retune)` | completed | 653 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 98820 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A103 | Q9 pre-action | ready_aileron_right | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 438 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A104 | Q9 fields | link_aileron_right | `(continued: no stop, no retune)` | completed | 677 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 56880 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A105 | Q9 pre-action | ready_switch3_p1 | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 410 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A106 | Q9 fields | link_switch3_p1 | `(continued: no stop, no retune)` | completed | 648 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 47520 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A107 | Q9 pre-action | ready_switch3_p2 | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 431 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A108 | Q9 fields | link_switch3_p2 | `(continued: no stop, no retune)` | completed | 656 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 48330 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A109 | Q9 pre-action | ready_switch3_p3 | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 426 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A110 | Q9 fields | link_switch3_p3 | `(continued: no stop, no retune)` | completed | 647 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 46710 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A111 | Q9 pre-action | ready_shoulder_press | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 430 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A112 | Q9 fields | link_shoulder_press | `(continued: no stop, no retune)` | completed | 813 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 49680 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A113 | Q9 pre-action | ready_shoulderlong_hold | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 432 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A114 | Q9 fields | link_shoulderlong_hold | `(continued: no stop, no retune)` | completed | 800 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 49140 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A115 | Q9 pre-action | ready_trimthr_away | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 431 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A116 | Q9 fields | link_trimthr_away | `(continued: no stop, no retune)` | completed | 964 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 57240 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A117 | Q9 pre-action | ready_trimthr_back | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 409 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A118 | Q9 fields | link_trimthr_back | `(continued: no stop, no retune)` | completed | 967 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 46530 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A119 | Q9 pre-action | ready_trimele_away | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 432 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A120 | Q9 fields | link_trimele_away | `(continued: no stop, no retune)` | completed | 1001 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 55260 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A121 | Q9 pre-action | ready_trimele_back | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 410 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A122 | Q9 fields | link_trimele_back | `(continued: no stop, no retune)` | completed | 987 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 48060 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A123 | Q9 pre-action | ready_trimrud_away | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 429 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A124 | Q9 fields | link_trimrud_away | `(continued: no stop, no retune)` | completed | 979 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 49770 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A125 | Q9 pre-action | ready_trimrud_back | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 425 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A126 | Q9 fields | link_trimrud_back | `(continued: no stop, no retune)` | completed | 1014 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 50940 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A127 | Q9 pre-action | ready_trimail_away | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 422 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A128 | Q9 fields | link_trimail_away | `(continued: no stop, no retune)` | completed | 1010 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 51570 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A129 | Q9 pre-action | ready_trimail_back | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 432 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A130 | Q9 fields | link_trimail_back | `(continued: no stop, no retune)` | completed | 982 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 50220 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A131 | Q9b control experiment | link_throttle_quarter | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 325 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A132 | Q9b control experiment | link_elevator_half_left | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 323 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A133 | Q9b control experiment | link_elevator_half_right | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 344 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A134 | Q9b control experiment | link_rudder_half_left | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 330 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A135 | Q9b control experiment | link_rudder_half_right | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 316 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A136 | Q9b control experiment | link_aileron_half_left | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 332 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A137 | Q9b control experiment | link_aileron_half_right | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 342 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A138 | Q10 timing | link_rest | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 672 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A139 | F:L1-fields | link_rest | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 519 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A140 | F:L1-inner_check | link_rest | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 688 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A141 | F:L2-fields | link_rest | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 1022 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A142 | F:L3-fields | link_rest | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 2010 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A143 | Q1 energy | final_off | `chip cc2500 / phy 500000 250000 812000 / chplan 2400000000 1000000 / rssiscan 0 83 150 70` | completed | 85 |  |
