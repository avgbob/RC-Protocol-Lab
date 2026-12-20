# LIVE-UNVALIDATED: HOPDIAG-NG collection report: Contribution SAYZON P-51 2026-12-20 0032 / S01-20261220-053251. Captured by the IRX4 module with firmware that has not been validated on hardware.

Generated 2026-12-20 00:57:26 by hdng-passive/1. Receive-only.

## Discovered link

| Item | Value | Label |
|---|---|---|
| bit_rate | `1000000` | LIVE-UNVALIDATED · MEASURED |
| address_before_block | `"550800B1FD"` | LIVE-UNVALIDATED · DERIVED |
| inner_check | `{"present": false, "distinct_frames": 17}` | LIVE-UNVALIDATED · INFERRED |
| fields | `{}` | LIVE-UNVALIDATED · UNRESOLVED |
| channel 39 | transmitter alone (bind) | LIVE-UNVALIDATED · INFERRED |
| channel 57 | link (operational) | LIVE-UNVALIDATED · MEASURED |

## Findings

| Finding | Label | Statement | Evidence |
|---|---|---|---|
| rate | LIVE-UNVALIDATED · MEASURED | bit rate 1000000 bit/s (frames validated after the XN297 preamble; not found by the blind rate search, which this module cannot run above 500 kbit/s) | A045 |
| check_coverage | LIVE-UNVALIDATED · DERIVED | the XN297 CRC-16 covers address and payload (scrambled, enhanced): it closed on every accepted frame of this session | A055 |
| link_channel | LIVE-UNVALIDATED · MEASURED | bound link frames decode best on ch 57 (57 frames in a 2 s membership capture, address 550800b1fd) | A056, A057, A058, A059, A060, A061, A062, A063, A064, A065, A066, A067, A068, A069, A070, A071, A072, A073, A074, A075, A076, A077, A078 |
| frames_tx_on | LIVE-UNVALIDATED · DERIVED | tx_on on ch 28: 39 valid XN297 frames of address c7953cbba5, 1 distinct payloads | A048 |
| frames_startup | LIVE-UNVALIDATED · DERIVED | startup on ch 28: 7 valid XN297 frames of address c7953cbba5, 4 distinct payloads; other addresses closing the check: {'550800b1fd': 2} | A051 |
| startup_rare_frames | LIVE-UNVALIDATED · MEASURED | start-up/bind frames not seen with the transmitter alone nor on the link: {'a1000000000800b1': 4, '5000000800b1': 1, '5100000800b1': 1} | A051 |
| fields | LIVE-UNVALIDATED · UNRESOLVED | bytes following each control: {}; bytes changing with several controls (checks / mixes): [0]; ['elevator', 'switch3'] contrasted with rest only (one position answered); 609 frames of another length left out | A082, A088, A092, A106, A108, A114, A128, A134, A138, A144, A146 |
| timing | LIVE-UNVALIDATED · UNRESOLVED | too few decoded frames for a period | A155 |
| link_identity | LIVE-UNVALIDATED · MEASURED | link identity 550800b1fd corroborated: 87 frames on 8 channel(s) {26: 12, 46: 4, 57: 57, 28: 4, 50: 1, 73: 3, 64: 4, 68: 2} in the membership captures (taken after the link capture) | A055 |
| autonomous_collection | LIVE-UNVALIDATED · MEASURED | autonomous receive-only loop: 2 round(s), 6 acquisition(s); established 5 -> 5 of 9 properties; useful 0, insufficient 6, failed 0, instrument-limited 0; stopped: no new information in 2 consecutive rounds | A156, A157, A158, A159, A160, A161 |
| bind_transition | LIVE-UNVALIDATED · MEASURED | after binding the link uses XN297 address 550800b1fd (transmitter alone: c7953cbba5); same framing (scrambled, enhanced, 8 payload bytes); 3 valid frames on ch 49 | A048, A055 |
| control_fields | LIVE-UNVALIDATED · UNRESOLVED | no field follows a control; varying bytes not explained [0]; control experiments run: 8; still needed: [('throttle', 'repeat_steps'), ('elevator', 'repeat_steps'), ('rudder', 'repeat_steps'), ('aileron', 'repeat_steps')] | A082, A088, A092, A106, A108, A114, A128, A134, A138, A144, A146, A147, A148, A149, A150, A151, A152, A153, A154 |
| fast_family | LIVE-UNVALIDATED · MEASURED | frames that follow the XN297 preamble 71 0F 55 at 1000000 bit/s pass the XN297 16-bit frame check: 6 receptions of 6 distinct captures (1 distinct payloads) on channel(s) [28] | A045 |
| fast_framing | LIVE-UNVALIDATED · DERIVED | XN297 framing: scrambled, enhanced (with packet control field), address plus payload 13 bytes. Address/payload split not decidable from these captures: 5-byte address c7953cbba5. With the longest address: 5-byte address c7953cbba5, 8 payload bytes; constant payload bytes: [0, 1, 2, 3, 4, 5, 6, 7] | A045 |
| followup_evidence | LIVE-UNVALIDATED · MEASURED | follow-up for missing evidence: 3 of 3 planned observations obtained data; findings produced or updated: inner_check INFERRED; 0 refused, 0 abstained | A159, A160, A161 |
| membership_link_rest | LIVE-UNVALIDATED · MEASURED | frames of the link on [26, 28, 46, 50, 57, 64, 68, 73]; roles {26: 'unresolved', 46: 'unresolved', 57: 'primary', 28: 'unresolved', 73: 'unresolved', 64: 'unresolved'}; nothing on [7, 41, 47, 49, 51, 65, 66, 67, 69, 70, 71, 72, 79, 82, 83]; channels whose level rose with the link but were NOT tested: [27, 29, 38, 39, 40, 42, 43, 44, 45, 52, 53, 54, 55, 56, 58, 59, 60, 61, 62, 63, 75, 78] | A056, A057, A058, A059, A060, A061, A062, A063, A064, A065, A066, A067, A068, A069, A070, A071, A072, A073, A074, A075, A076, A077, A078 |
| short_frames | LIVE-UNVALIDATED · MEASURED | 56 frames of the link identity shorter than the link payload (9 bytes): lengths {1: 29, 0: 27} on channels {57: 56}; kept as observations (origin not established: the aircraft's replies are one possibility) |  |

## Interpretations (INFERRED, not measured)

- energy that appears in phase tx_on: channels [39, 78, 61, 72] (survey 300 ms, -45 dBm)
- no embedded check found: none of the tested CRC-16 forms (any contiguous cover, result in any two varying bytes) holds on 17 distinct link frames (follow-up); an untested form cannot be excluded
- constant []; variable []; state none; dominant-with-variants none (no held-state bytes seen during this sequence)
- energy that appears in phase link_rest: channels [83, 49, 79, 71] (survey 300 ms, -45 dBm)

## Instrument model and limitations

- largest raw capture accepted: 32 bytes
- capture re-arm: 200 us ASSUMED; upper bound from data: 218 us
- clock: UNRESOLVED: one instrument, no time reference; a period measured here and on another instrument differ by the two clocks' ppm offsets

## Decision trail

| # | Question | Phase | Choice | Reason |
|---|---|---|---|---|
| 1 | Q1 energy | tx_on | close-range survey | on/off contrast unclear at -70 dBm (top: ['28:+25dB', '50:+13dB', '39:+9dB']): Wi-Fi and other users dominate; a closer device and a -45 dBm threshold separate it |
| 2 | Q1 energy | tx_on | restore normal distance | close range was only for the energy survey: demodulation captures are taken at the normal distance (level changes between captures would otherwise be confounded with the link) |
| 3 | X1 XN297 scan | tx_on | scan every channel 0..84 (energy-ranked first) | no XN297 frame on the energy-ranked channels [39, 78, 61, 72] |
| 4 | X1 chip-family scan | tx_on | scan stopped at ch 28 (pass 1, 1000000 bit/s), neighbours checked | frames of one XN297 identity accepted (35 scan captures) |
| 5 | X2 XN297 collection | tx_on | continue the guided collection on ch 28 with the XN297 frame check | the chip-family stage validated the framing (XN297 framing: scrambled, enhanced (with packet control field), address plus pay); the link stages decode with it |
| 6 | X2 bind | startup | bind capture 1: bind NOT seen | 338 frames of the transmitter-alone address, 0 new payloads, other addresses {} |
| 7 | X2 bind | startup | bind capture 2: bind seen | 7 frames of the transmitter-alone address, 3 new payloads, other addresses {'550800b1fd': 2} |
| 8 | Q1 energy | link_rest | close-range survey | on/off contrast unclear at -70 dBm (top: ['71:+13dB', '46:+7dB', '42:+19dB']): Wi-Fi and other users dominate; a closer device and a -45 dBm threshold separate it |
| 9 | Q1 energy | link_rest | restore normal distance | close range was only for the energy survey: demodulation captures are taken at the normal distance (level changes between captures would otherwise be confounded with the link) |
| 10 | Q6 membership | link_rest | derived configuration on [83, 49, 79, 71, 66, 26, 46, 41, 7, 57, 28, 82, 47, 50, 51, 69, 70, 72, 73, 64, 65, 67, 68] | which energy candidates and advertised channels [28] carry the same frames, and whether they are hop channels or copies; [82, 47, 50, 51, 69, 70, 72, 73, 64, 65, 67, 68] added: beside a candidate and about as strong |
| 11 | X2 link channel | link_rest | guided steps on ch 57 | ch 57 carried 57 link frames in the membership captures, ch 49 only 0 |
| 12 | Q9 step quality | link_throttle_half | throttle=half: no_change | 309 identity frames in the best of 3 attempt(s) on ch 57 |
| 13 | Q9 step quality | link_throttle_full | throttle=full: no_change | 368 identity frames in the best of 3 attempt(s) on ch 57 |
| 14 | Q9 channel re-check | link_elevator_left | guided steps on ch 28 | identity frames in 1.5 s: {57: 0, 26: 0, 46: 0, 28: 1} |
| 15 | Q9 step quality | link_elevator_left | elevator=left: no_change | 126 identity frames in the best of 3 attempt(s) on ch 28 |
| 16 | Q9 step quality | link_elevator_right | elevator=right: no_change | 20 identity frames in the best of 3 attempt(s) on ch 28 |
| 17 | Q9 step quality | link_rudder_left | rudder=left: weak | 9 identity frames in the best of 3 attempt(s) on ch 28 |
| 18 | Q9 step quality | link_rudder_right | rudder=right: no_change | 21 identity frames in the best of 3 attempt(s) on ch 28 |
| 19 | Q9 channel re-check | link_aileron_left | guided steps on ch 57 | identity frames in 1.5 s: {28: 0, 57: 2, 26: 1, 46: 0} |
| 20 | Q9 step quality | link_aileron_left | aileron=left: no_change | 12 identity frames in the best of 3 attempt(s) on ch 57 |
| 21 | Q9 step quality | link_aileron_right | aileron=right: weak | 9 identity frames in the best of 3 attempt(s) on ch 57 |
| 22 | Q9 step quality | link_switch3_p1 | switch3=p1: useful | 10 identity frames in the best of 2 attempt(s) on ch 57 |
| 23 | Q9 step quality | link_switch3_p2 | switch3=p2: weak | 6 identity frames in the best of 3 attempt(s) on ch 57 |
| 24 | Q9 step quality | link_switch3_p3 | switch3=p3: useful | 252 identity frames in the best of 1 attempt(s) on ch 57 |
| 25 | Q9b control experiment | offer_other | repeat_steps throttle -> quarter | no field follows throttle yet |
| 26 | Q9b control experiment | link_throttle_quarter | intermediate_positions elevator -> half_left | two held positions show that a field changes, not whether it is linear, signed or offset; an intermediate position decides |
| 27 | Q9b control experiment | link_elevator_half_left | intermediate_positions elevator -> half_right | two held positions show that a field changes, not whether it is linear, signed or offset; an intermediate position decides |
| 28 | Q9b control experiment | link_rest | repeat_position elevator -> right | a field seen once could be a coincidence (another state changing at the same time); moving the control away and back must give the same value again |
| 29 | Q9b control experiment | link_elevator_right | repeat_steps rudder -> half_left | no field follows rudder yet |
| 30 | Q9b control experiment | link_rudder_half_left | repeat_steps rudder -> half_right | no field follows rudder yet |
| 31 | Q9b control experiment | link_rudder_half_right | repeat_steps aileron -> half_left | no field follows aileron yet |
| 32 | Q9b control experiment | link_aileron_half_left | repeat_steps aileron -> half_right | no field follows aileron yet |
| 33 | Q10 timing | link_rest | capture 32 bytes on ch 57 | shortest capture holding the whole block (instrument model): least busy time, best chance to see a second frame inside a dwell |
| 34 | Q1 energy | link_rest | close-range survey | on/off contrast unclear at -70 dBm (top: ['57:+19dB', '63:+12dB', '39:+18dB']): Wi-Fi and other users dominate; a closer device and a -45 dBm threshold separate it |

## Acquisitions

| Id | Question | Phase | Setup | Outcome | Lines | Note |
|---|---|---|---|---|---|---|
| A001 | Q1 energy | tx_off | `chip cc2500 / phy 500000 250000 812000 / chplan 2400000000 1000000 / rssiscan 0 83 150 70` | completed | 85 |  |
| A002 | Q1 energy | tx_on | `chip cc2500 / phy 500000 250000 812000 / chplan 2400000000 1000000 / rssiscan 0 83 150 70` | completed | 85 |  |
| A003 | Q1 energy | tx_off | `chip cc2500 / phy 500000 250000 812000 / chplan 2400000000 1000000 / rssiscan 0 83 300 45` | completed | 85 |  |
| A004 | Q1 energy | tx_on | `chip cc2500 / phy 500000 250000 812000 / chplan 2400000000 1000000 / rssiscan 0 83 300 45` | completed | 85 |  |
| A005 | X1 chip-family preamble | tx_on | `chip nrf24 / preset nrf1m / ch 39 / sync 710f55 / rxraw 32 85` | completed | 1 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A006 | X1 chip-family preamble | tx_on | `chip nrf24 / preset nrf1m / ch 78 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A007 | X1 chip-family preamble | tx_on | `chip nrf24 / preset nrf1m / ch 61 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A008 | X1 chip-family preamble | tx_on | `chip nrf24 / preset nrf1m / ch 72 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A009 | X1 chip-family preamble | tx_on | `chip cc2500 / preset nrf250k / ch 39 / sync 0f55 / rxraw 32 85` | completed | 3 | the CC2500 correlates the last 16 bits of the 24-bit sync: captures that only share those 16 bits are possible |
| A010 | X1 chip-family preamble | tx_on | `chip cc2500 / preset nrf250k / ch 78 / sync 0f55 / rxraw 32 85` | completed | 2 | the CC2500 correlates the last 16 bits of the 24-bit sync: captures that only share those 16 bits are possible |
| A011 | X1 chip-family preamble | tx_on | `chip cc2500 / preset nrf250k / ch 61 / sync 0f55 / rxraw 32 85` | completed | 0 | the CC2500 correlates the last 16 bits of the 24-bit sync: captures that only share those 16 bits are possible |
| A012 | X1 chip-family preamble | tx_on | `chip cc2500 / preset nrf250k / ch 72 / sync 0f55 / rxraw 32 85` | completed | 2 | the CC2500 correlates the last 16 bits of the 24-bit sync: captures that only share those 16 bits are possible |
| A013 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 39 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A014 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 78 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A015 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 61 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A016 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 72 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A017 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 0 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A018 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 1 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A019 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 2 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A020 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 3 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A021 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 4 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A022 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 5 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A023 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 6 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A024 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 7 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A025 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 8 / sync 710f55 / rxraw 32 85` | completed | 1 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A026 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 9 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A027 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 10 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A028 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 11 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A029 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 12 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A030 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 13 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A031 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 14 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A032 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 15 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A033 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 16 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A034 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 17 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A035 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 18 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A036 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 19 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A037 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 20 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A038 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 21 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A039 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 22 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A040 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 23 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A041 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 24 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A042 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 25 / sync 710f55 / rxraw 32 85` | completed | 12 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A043 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 26 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A044 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 27 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A045 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 28 / sync 710f55 / rxraw 32 85` | completed | 6 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A046 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 27 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A047 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 29 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A048 | X2 transmitter alone | tx_on | `chip nrf24 / preset nrf1m / ch 28 / sync 710f55 / rxraw 32 75` | completed | 39 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A049 | X2 start-up | startup | `(continued: no stop, no retune)` | completed | 361 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A050 | X2 receiver alone | rx_only | `chip nrf24 / preset nrf1m / ch 28 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A051 | X2 start-up | startup | `chip nrf24 / preset nrf1m / ch 28 / sync 710f55 / rxraw 32 75` | completed | 59 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A052 | Q1 energy | link_rest | `chip cc2500 / phy 500000 250000 812000 / chplan 2400000000 1000000 / rssiscan 0 83 150 70` | completed | 85 |  |
| A053 | Q1 energy | link_rest | `chip cc2500 / phy 500000 250000 812000 / chplan 2400000000 1000000 / rssiscan 0 83 300 45` | completed | 85 |  |
| A054 | X2 link | link_rest | `chip nrf24 / preset nrf1m / ch 83 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A055 | X2 link | link_rest | `chip nrf24 / preset nrf1m / ch 49 / sync 710f55 / rxraw 32 75` | completed | 13 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A056 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 83 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A057 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 49 / sync 710f55 / rxraw 32 75` | completed | 5 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A058 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 79 / sync 710f55 / rxraw 32 75` | completed | 17 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A059 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 71 / sync 710f55 / rxraw 32 75` | completed | 1 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A060 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 66 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A061 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 26 / sync 710f55 / rxraw 32 75` | completed | 21 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A062 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 46 / sync 710f55 / rxraw 32 75` | completed | 9 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A063 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 41 / sync 710f55 / rxraw 32 75` | completed | 8 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A064 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 7 / sync 710f55 / rxraw 32 75` | completed | 1 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A065 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 59 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A066 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 28 / sync 710f55 / rxraw 32 75` | completed | 12 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A067 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 82 / sync 710f55 / rxraw 32 75` | completed | 1 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A068 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 47 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A069 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 50 / sync 710f55 / rxraw 32 75` | completed | 6 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A070 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 51 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A071 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 69 / sync 710f55 / rxraw 32 75` | completed | 1 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A072 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 70 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A073 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 72 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A074 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 73 / sync 710f55 / rxraw 32 75` | completed | 32 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A075 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 64 / sync 710f55 / rxraw 32 75` | completed | 10 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A076 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 65 / sync 710f55 / rxraw 32 75` | completed | 4 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A077 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 67 / sync 710f55 / rxraw 32 75` | completed | 3 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A078 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 68 / sync 710f55 / rxraw 32 75` | completed | 2 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A079 | Q9 pre-action | ready_throttle_half | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 112 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A080 | Q9 fields | link_throttle_half | `(continued: no stop, no retune)` | completed | 158 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A081 | Q9 pre-action | retry_throttle_half_1 | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 454 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A082 | Q9 fields | link_throttle_half | `(continued: no stop, no retune)` | completed | 311 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A083 | Q9 pre-action | retry_throttle_half_2 | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 92 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A084 | Q9 fields | link_throttle_half | `(continued: no stop, no retune)` | completed | 256 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A085 | Q9 pre-action | ready_throttle_full | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 214 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A086 | Q9 fields | link_throttle_full | `(continued: no stop, no retune)` | completed | 250 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A087 | Q9 pre-action | retry_throttle_full_1 | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 397 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A088 | Q9 fields | link_throttle_full | `(continued: no stop, no retune)` | completed | 380 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A089 | Q9 pre-action | retry_throttle_full_2 | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 373 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A090 | Q9 fields | link_throttle_full | `(continued: no stop, no retune)` | completed | 358 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A091 | Q9 pre-action | ready_elevator_left | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 229 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A092 | Q9 fields | link_elevator_left | `(continued: no stop, no retune)` | completed | 142 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A093 | Q9 pre-action | retry_elevator_left_1 | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 11 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A094 | Q9 fields | link_elevator_left | `(continued: no stop, no retune)` | completed | 4 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A095 | Q9 channel re-check | link_elevator_left | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A096 | Q9 channel re-check | link_elevator_left | `chip nrf24 / preset nrf1m / ch 26 / sync 710f55 / rxraw 32 75` | completed | 7 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A097 | Q9 channel re-check | link_elevator_left | `chip nrf24 / preset nrf1m / ch 46 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A098 | Q9 channel re-check | link_elevator_left | `chip nrf24 / preset nrf1m / ch 28 / sync 710f55 / rxraw 32 75` | completed | 14 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A099 | Q9 pre-action | retry_elevator_left_2 | `chip nrf24 / preset nrf1m / ch 28 / sync 710f55 / rxraw 32 75` | completed | 39 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A100 | Q9 fields | link_elevator_left | `(continued: no stop, no retune)` | completed | 21 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A101 | Q9 pre-action | ready_elevator_right | `chip nrf24 / preset nrf1m / ch 28 / sync 710f55 / rxraw 32 75` | completed | 19 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A102 | Q9 fields | link_elevator_right | `(continued: no stop, no retune)` | completed | 31 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A103 | Q9 pre-action | retry_elevator_right_1 | `chip nrf24 / preset nrf1m / ch 28 / sync 710f55 / rxraw 32 75` | completed | 19 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A104 | Q9 fields | link_elevator_right | `(continued: no stop, no retune)` | completed | 51 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A105 | Q9 pre-action | retry_elevator_right_2 | `chip nrf24 / preset nrf1m / ch 28 / sync 710f55 / rxraw 32 75` | completed | 53 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A106 | Q9 fields | link_elevator_right | `(continued: no stop, no retune)` | completed | 65 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A107 | Q9 pre-action | ready_rudder_left | `chip nrf24 / preset nrf1m / ch 28 / sync 710f55 / rxraw 32 75` | completed | 38 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A108 | Q9 fields | link_rudder_left | `(continued: no stop, no retune)` | completed | 41 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A109 | Q9 pre-action | retry_rudder_left_1 | `chip nrf24 / preset nrf1m / ch 28 / sync 710f55 / rxraw 32 75` | completed | 24 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A110 | Q9 fields | link_rudder_left | `(continued: no stop, no retune)` | completed | 30 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A111 | Q9 pre-action | retry_rudder_left_2 | `chip nrf24 / preset nrf1m / ch 28 / sync 710f55 / rxraw 32 75` | completed | 15 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A112 | Q9 fields | link_rudder_left | `(continued: no stop, no retune)` | completed | 28 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A113 | Q9 pre-action | ready_rudder_right | `chip nrf24 / preset nrf1m / ch 28 / sync 710f55 / rxraw 32 75` | completed | 33 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A114 | Q9 fields | link_rudder_right | `(continued: no stop, no retune)` | completed | 52 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A115 | Q9 pre-action | retry_rudder_right_1 | `chip nrf24 / preset nrf1m / ch 28 / sync 710f55 / rxraw 32 75` | completed | 38 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A116 | Q9 fields | link_rudder_right | `(continued: no stop, no retune)` | completed | 37 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A117 | Q9 pre-action | retry_rudder_right_2 | `chip nrf24 / preset nrf1m / ch 28 / sync 710f55 / rxraw 32 75` | completed | 39 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A118 | Q9 fields | link_rudder_right | `(continued: no stop, no retune)` | completed | 24 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A119 | Q9 pre-action | ready_aileron_left | `chip nrf24 / preset nrf1m / ch 28 / sync 710f55 / rxraw 32 75` | completed | 9 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A120 | Q9 fields | link_aileron_left | `(continued: no stop, no retune)` | completed | 4 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A121 | Q9 channel re-check | link_aileron_left | `chip nrf24 / preset nrf1m / ch 28 / sync 710f55 / rxraw 32 75` | completed | 3 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A122 | Q9 channel re-check | link_aileron_left | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 2 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A123 | Q9 channel re-check | link_aileron_left | `chip nrf24 / preset nrf1m / ch 26 / sync 710f55 / rxraw 32 75` | completed | 3 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A124 | Q9 channel re-check | link_aileron_left | `chip nrf24 / preset nrf1m / ch 46 / sync 710f55 / rxraw 32 75` | completed | 1 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A125 | Q9 pre-action | retry_aileron_left_1 | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 14 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A126 | Q9 fields | link_aileron_left | `(continued: no stop, no retune)` | completed | 12 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A127 | Q9 pre-action | retry_aileron_left_2 | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 10 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A128 | Q9 fields | link_aileron_left | `(continued: no stop, no retune)` | completed | 12 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A129 | Q9 pre-action | ready_aileron_right | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 12 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A130 | Q9 fields | link_aileron_right | `(continued: no stop, no retune)` | completed | 8 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A131 | Q9 pre-action | retry_aileron_right_1 | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 1 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A132 | Q9 fields | link_aileron_right | `(continued: no stop, no retune)` | completed | 5 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A133 | Q9 pre-action | retry_aileron_right_2 | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 2 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A134 | Q9 fields | link_aileron_right | `(continued: no stop, no retune)` | completed | 10 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A135 | Q9 pre-action | ready_switch3_p1 | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 12 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A136 | Q9 fields | link_switch3_p1 | `(continued: no stop, no retune)` | completed | 6 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A137 | Q9 pre-action | retry_switch3_p1_1 | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 3 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A138 | Q9 fields | link_switch3_p1 | `(continued: no stop, no retune)` | completed | 11 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A139 | Q9 pre-action | ready_switch3_p2 | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 9 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A140 | Q9 fields | link_switch3_p2 | `(continued: no stop, no retune)` | completed | 8 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A141 | Q9 pre-action | retry_switch3_p2_1 | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A142 | Q9 fields | link_switch3_p2 | `(continued: no stop, no retune)` | completed | 4 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A143 | Q9 pre-action | retry_switch3_p2_2 | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 2 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A144 | Q9 fields | link_switch3_p2 | `(continued: no stop, no retune)` | completed | 6 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A145 | Q9 pre-action | ready_switch3_p3 | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 178 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A146 | Q9 fields | link_switch3_p3 | `(continued: no stop, no retune)` | completed | 261 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A147 | Q9b control experiment | link_throttle_quarter | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 2 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A148 | Q9b control experiment | link_elevator_half_left | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 4 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A149 | Q9b control experiment | link_elevator_half_right | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 20 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A150 | Q9b control experiment | link_elevator_right | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 7 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A151 | Q9b control experiment | link_rudder_half_left | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 3 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A152 | Q9b control experiment | link_rudder_half_right | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 5 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A153 | Q9b control experiment | link_aileron_half_left | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 8 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A154 | Q9b control experiment | link_aileron_half_right | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 9 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A155 | Q10 timing | link_rest | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 11 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A156 | F:L1-timing | link_rest | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 12 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A157 | F:L1-fields | link_rest | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 11 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A158 | F:L1-inner_check | link_rest | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 9 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A159 | F:L2-timing | link_rest | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 10 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A160 | F:L2-fields | link_rest | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 23 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A161 | F:L2-inner_check | link_rest | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 24 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A162 | Q1 energy | link_rest | `chip cc2500 / phy 500000 250000 812000 / chplan 2400000000 1000000 / rssiscan 0 83 150 70` | completed | 85 |  |
