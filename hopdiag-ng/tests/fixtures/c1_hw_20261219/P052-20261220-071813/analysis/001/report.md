# LIVE-UNVALIDATED: HOPDIAG-NG collection report: Contribution SAYZON P-51 2026-12-20 0218 / S01-20261220-071813. Captured by the IRX4 module with firmware that has not been validated on hardware.

Generated 2026-12-20 02:31:24 by hdng-passive/1. Receive-only.

## Discovered link

| Item | Value | Label |
|---|---|---|
| bit_rate | `1000000` | LIVE-UNVALIDATED · MEASURED |
| address_before_block | `"550800B1FD"` | LIVE-UNVALIDATED · DERIVED |
| inner_check | `{"present": false, "distinct_frames": 38}` | LIVE-UNVALIDATED · INFERRED |
| fields | `{"aileron": [4], "elevator": [3], "rudder": [2]}` | LIVE-UNVALIDATED · MEASURED |
| channel 12 | link (operational) | LIVE-UNVALIDATED · MEASURED |
| channel 57 | transmitter alone (bind) | LIVE-UNVALIDATED · MEASURED |
| link_period_us | `31829.0` | LIVE-UNVALIDATED · MEASURED (instrument clock) |

## Findings

| Finding | Label | Statement | Evidence |
|---|---|---|---|
| energy_tx_on | LIVE-UNVALIDATED · MEASURED | energy that appears in phase tx_on: channels [57, 78, 72, 61] (survey 300 ms, -45 dBm) | A003, A004 |
| rate | LIVE-UNVALIDATED · MEASURED | bit rate 1000000 bit/s (frames validated after the XN297 preamble; not found by the blind rate search, which this module cannot run above 500 kbit/s) | A007, A008, A029, A045 |
| check_coverage | LIVE-UNVALIDATED · DERIVED | the XN297 CRC-16 covers address and payload (scrambled, enhanced): it closed on every accepted frame of this session | A052 |
| link_channel | LIVE-UNVALIDATED · MEASURED | bound link frames decode on ch 12 (211 valid, address 550800b1fd) | A052 |
| frames_tx_on | LIVE-UNVALIDATED · DERIVED | tx_on on ch 28: 17 valid XN297 frames of address c7953cbba5, 1 distinct payloads | A048 |
| frames_startup | LIVE-UNVALIDATED · DERIVED | startup on ch 28: 39 valid XN297 frames of address c7953cbba5, 2 distinct payloads; other addresses closing the check: {'550800b1fd': 80} | A049 |
| startup_rare_frames | LIVE-UNVALIDATED · MEASURED | start-up/bind frames not seen with the transmitter alone nor on the link: {'5000000800b1': 1} | A049 |
| fields | LIVE-UNVALIDATED · MEASURED | bytes following each control: {'rudder': [2], 'elevator': [3], 'aileron': [4]}; bytes changing with several controls (checks / mixes): [1] | A081, A083, A085, A087, A089, A091, A093, A095 |
| timing | LIVE-UNVALIDATED · MEASURED | ch 12: revisit time 31829.0 +- 0.4 us (interval between frames on this ONE channel, instrument clock; this is not the packet period when the link hops), 1.83 decoded frames per dwell; capture busy 256 us | A102 |
| link_identity | LIVE-UNVALIDATED · MEASURED | link identity 550800b1fd corroborated: 235 frames on 14 channel(s) {12: 108, 27: 47, 42: 7, 39: 1, 65: 2, 68: 2, 28: 5, 10: 1, 11: 2, 25: 3, 26: 1, 43: 34, 44: 21, 56: 1} in the membership captures (taken after the link capture) | A052 |
| autonomous_collection | LIVE-UNVALIDATED · MEASURED | autonomous receive-only loop: 3 round(s), 4 acquisition(s); established 7 -> 7 of 9 properties; useful 1, insufficient 3, failed 0, instrument-limited 0; stopped: no new information in 2 consecutive rounds | A103, A104, A105, A106 |
| bind_transition | LIVE-UNVALIDATED · MEASURED | after binding the link uses XN297 address 550800b1fd (transmitter alone: c7953cbba5); same framing (scrambled, enhanced, 8 payload bytes); 211 valid frames on ch 12 | A048, A052 |
| energy_link_rest | LIVE-UNVALIDATED · MEASURED | energy that appears in phase link_rest: channels [57, 39, 65, 74] (survey 300 ms, -45 dBm) | A003, A051 |
| family_model | LIVE-UNVALIDATED · MEASURED | sgf22-v13-identity prediction CONFIRMED on the air: channels [12, 42, 27, 57] carry {12: 51, 42: 8, 27: 23, 57: 0} operational frames (1.0 s each); predicted address 550800b1fd = measured | A053, A054, A055, A056 |
| fast_family | LIVE-UNVALIDATED · MEASURED | frames that follow the XN297 preamble 71 0F 55 at 1000000 bit/s pass the XN297 16-bit frame check: 10 receptions of 18 distinct captures (1 distinct payloads) on channel(s) [12, 28, 61, 72] | A007, A008, A029, A045 |
| fast_framing | LIVE-UNVALIDATED · DERIVED | XN297 framing: scrambled, enhanced (with packet control field), address plus payload 13 bytes. Address/payload split not decidable from these captures: 5-byte address c7953cbba5. With the longest address: 5-byte address c7953cbba5, 8 payload bytes; constant payload bytes: [0, 1, 2, 3, 4, 5, 6, 7] | A007, A008, A029, A045 |
| followup_evidence | LIVE-UNVALIDATED · MEASURED | follow-up for missing evidence: 1 of 1 planned observations obtained data; findings produced or updated: none; 0 refused, 0 abstained | A106 |
| frame_classes | LIVE-UNVALIDATED · MEASURED | frame classes of identity 550800b1fd: {0: {'frames': 17, 'distinct': 1}, 1: {'frames': 20, 'distinct': 1}, 9: {'frames': 446, 'distinct': 36}}; operational class 9-byte payloads (most distinct payloads); per channel: {12: {9: 108}, 27: {1: 20, 9: 47, 0: 17}, 42: {9: 7}, 39: {9: 1}, 65: {9: 2}, 68: {9: 2}, 28: {9: 5}, 10: {9: 1}, 11: {9: 2}, 25: {9: 3}, 26: {9: 1}, 43: {9: 34}, 44: {9: 21}, 56: {9: 1}} |  |
| hop_timing | LIVE-UNVALIDATED · UNRESOLVED | revisit time of channel 12 is 31829.0 us; hop channels found: 0 []; the packet period is not established (burst repetition from the energy trace: none). revisit / channels = 31829.0 us would be the packet period only if each channel is used once per tour | A102, A057 |
| membership_link_rest | LIVE-UNVALIDATED · MEASURED | frames of the link on [10, 11, 12, 25, 26, 27, 28, 39, 42, 43, 44, 56, 65, 68]; roles {12: 'primary', 27: 'unresolved', 42: 'unresolved', 28: 'unresolved', 25: 'unresolved', 43: 'unresolved', 44: 'unresolved'}; nothing on [13, 14, 32, 36, 40, 41, 55, 57, 74]; channels whose level rose with the link but were NOT tested: [5, 6, 29, 31, 35, 37, 38, 45, 46, 47, 48, 49, 50, 51, 53, 54, 59, 60, 61, 62, 63, 66, 67, 69, 71, 72, 73, 75, 78, 79, 80, 81, 82, 83] | A057, A058, A059, A060, A061, A062, A063, A064, A065, A066, A067, A068, A069, A070, A071, A072, A073, A074, A075, A076, A077, A078, A079 |
| short_frames | LIVE-UNVALIDATED · MEASURED | 37 frames of the link identity shorter than the link payload (9 bytes): lengths {1: 20, 0: 17} on channels {27: 37}; kept as observations (origin not established: the aircraft's replies are one possibility) |  |

## Interpretations (INFERRED, not measured)

- no embedded check found: none of the tested CRC-16 forms (any contiguous cover, result in any two varying bytes) holds on 38 distinct link frames (follow-up); an untested form cannot be excluded
- constant [5, 6, 7, 8]; variable [0, 1, 2, 3, 4]; state none; dominant-with-variants none (no held-state bytes seen during this sequence)
- throttle: 8-bit little-endian at bit 8 (bytes [1]); rudder: 8-bit little-endian at bit 16 (bytes [2]); encoding not explained for [('elevator', 'bytes [3]'), ('aileron', 'bytes [4]')]; varying bytes not explained [0]; control experiments run: 6
- family model(s) fit the measured address: sgf22-v13-identity -> address 550800b1fd, channels [12, 42, 27, 57]

## Instrument model and limitations

- largest raw capture accepted: 32 bytes
- capture re-arm: 200 us ASSUMED; upper bound from data: 221 us
- clock: UNRESOLVED: one instrument, no time reference; a period measured here and on another instrument differ by the two clocks' ppm offsets

## Decision trail

| # | Question | Phase | Choice | Reason |
|---|---|---|---|---|
| 1 | Q1 energy | tx_on | close-range survey | on/off contrast unclear at -70 dBm (top: ['71:+13dB', '77:+13dB', '54:+18dB']): Wi-Fi and other users dominate; a closer device and a -45 dBm threshold separate it |
| 2 | Q1 energy | tx_on | restore normal distance | close range was only for the energy survey: demodulation captures are taken at the normal distance (level changes between captures would otherwise be confounded with the link) |
| 3 | X1 XN297 scan | tx_on | scan every channel 0..84 (energy-ranked first) | no XN297 frame on the energy-ranked channels [57, 78, 72, 61] |
| 4 | X1 chip-family scan | tx_on | scan stopped at ch 28 (pass 1, 1000000 bit/s), neighbours checked | frames of one XN297 identity accepted (35 scan captures) |
| 5 | X2 XN297 collection | tx_on | continue the guided collection on ch 28 with the XN297 frame check | the chip-family stage validated the framing (XN297 framing: scrambled, enhanced (with packet control field), address plus pay); the link stages decode with it |
| 6 | X2 bind | startup | bind capture 1: bind seen | 39 frames of the transmitter-alone address, 1 new payloads, other addresses {'550800b1fd': 80} |
| 7 | Q1 energy | link_rest | close-range survey | on/off contrast unclear at -70 dBm (top: ['71:+22dB', '27:+17dB', '77:+24dB']): Wi-Fi and other users dominate; a closer device and a -45 dBm threshold separate it |
| 8 | Q1 energy | link_rest | restore normal distance | close range was only for the energy survey: demodulation captures are taken at the normal distance (level changes between captures would otherwise be confounded with the link) |
| 9 | Q6 membership | link_rest | derived configuration on [12, 27, 42, 57, 39, 65, 74, 68, 36, 32, 28, 10, 11, 13, 14, 25, 26, 40, 41, 43, 44, 55, 56] | which energy candidates and advertised channels [12, 42, 27, 28] carry the same frames, and whether they are hop channels or copies; [10, 11, 13, 14, 25, 26, 40, 41, 43, 44, 55, 56] added: beside a candidate and about as strong |
| 10 | Q9 step quality | link_throttle_half | throttle=half: useful | 405 identity frames in the best of 1 attempt(s) on ch 12 |
| 11 | Q9 step quality | link_throttle_full | throttle=full: useful | 399 identity frames in the best of 1 attempt(s) on ch 12 |
| 12 | Q9 step quality | link_elevator_left | elevator=left: useful | 376 identity frames in the best of 1 attempt(s) on ch 12 |
| 13 | Q9 step quality | link_elevator_right | elevator=right: useful | 410 identity frames in the best of 1 attempt(s) on ch 12 |
| 14 | Q9 step quality | link_rudder_left | rudder=left: useful | 392 identity frames in the best of 1 attempt(s) on ch 12 |
| 15 | Q9 step quality | link_rudder_right | rudder=right: useful | 390 identity frames in the best of 1 attempt(s) on ch 12 |
| 16 | Q9 step quality | link_aileron_left | aileron=left: useful | 407 identity frames in the best of 1 attempt(s) on ch 12 |
| 17 | Q9 step quality | link_aileron_right | aileron=right: useful | 405 identity frames in the best of 1 attempt(s) on ch 12 |
| 18 | Q9b control experiment | link_rest | repeat_position throttle -> full | a field seen once could be a coincidence (another state changing at the same time); moving the control away and back must give the same value again |
| 19 | Q9b control experiment | link_throttle_full | intermediate_positions elevator -> half_left | byte(s) [3] follow elevator but the encoding is not explained; more held positions decide |
| 20 | Q9b control experiment | link_elevator_half_left | intermediate_positions elevator -> half_right | byte(s) [3] follow elevator but the encoding is not explained; more held positions decide |
| 21 | Q9b control experiment | link_rest | repeat_position rudder -> right | a field seen once could be a coincidence (another state changing at the same time); moving the control away and back must give the same value again |
| 22 | Q9b control experiment | link_rudder_right | intermediate_positions aileron -> half_left | byte(s) [4] follow aileron but the encoding is not explained; more held positions decide |
| 23 | Q9b control experiment | link_aileron_half_left | intermediate_positions aileron -> half_right | byte(s) [4] follow aileron but the encoding is not explained; more held positions decide |
| 24 | Q10 timing | link_rest | capture 32 bytes on ch 12 | shortest capture holding the whole block (instrument model): least busy time, best chance to see a second frame inside a dwell |

## Acquisitions

| Id | Question | Phase | Setup | Outcome | Lines | Note |
|---|---|---|---|---|---|---|
| A001 | Q1 energy | tx_off | `chip cc2500 / phy 500000 250000 812000 / chplan 2400000000 1000000 / rssiscan 0 83 150 70` | completed | 85 |  |
| A002 | Q1 energy | tx_on | `chip cc2500 / phy 500000 250000 812000 / chplan 2400000000 1000000 / rssiscan 0 83 150 70` | completed | 85 |  |
| A003 | Q1 energy | tx_off | `chip cc2500 / phy 500000 250000 812000 / chplan 2400000000 1000000 / rssiscan 0 83 300 45` | completed | 85 |  |
| A004 | Q1 energy | tx_on | `chip cc2500 / phy 500000 250000 812000 / chplan 2400000000 1000000 / rssiscan 0 83 300 45` | completed | 85 |  |
| A005 | X1 chip-family preamble | tx_on | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A006 | X1 chip-family preamble | tx_on | `chip nrf24 / preset nrf1m / ch 78 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A007 | X1 chip-family preamble | tx_on | `chip nrf24 / preset nrf1m / ch 72 / sync 710f55 / rxraw 32 85` | completed | 4 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A008 | X1 chip-family preamble | tx_on | `chip nrf24 / preset nrf1m / ch 61 / sync 710f55 / rxraw 32 85` | completed | 6 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A009 | X1 chip-family preamble | tx_on | `chip cc2500 / preset nrf250k / ch 57 / sync 0f55 / rxraw 32 85` | completed | 2 | the CC2500 correlates the last 16 bits of the 24-bit sync: captures that only share those 16 bits are possible |
| A010 | X1 chip-family preamble | tx_on | `chip cc2500 / preset nrf250k / ch 78 / sync 0f55 / rxraw 32 85` | completed | 4 | the CC2500 correlates the last 16 bits of the 24-bit sync: captures that only share those 16 bits are possible |
| A011 | X1 chip-family preamble | tx_on | `chip cc2500 / preset nrf250k / ch 72 / sync 0f55 / rxraw 32 85` | completed | 3 | the CC2500 correlates the last 16 bits of the 24-bit sync: captures that only share those 16 bits are possible |
| A012 | X1 chip-family preamble | tx_on | `chip cc2500 / preset nrf250k / ch 61 / sync 0f55 / rxraw 32 85` | completed | 1 | the CC2500 correlates the last 16 bits of the 24-bit sync: captures that only share those 16 bits are possible |
| A013 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A014 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 78 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A015 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 72 / sync 710f55 / rxraw 32 85` | completed | 1 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A016 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 61 / sync 710f55 / rxraw 32 85` | completed | 1 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A017 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 0 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A018 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 1 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A019 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 2 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A020 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 3 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A021 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 4 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A022 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 5 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A023 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 6 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A024 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 7 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A025 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 8 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A026 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 9 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A027 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 10 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A028 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 11 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A029 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 12 / sync 710f55 / rxraw 32 85` | completed | 4 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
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
| A040 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 23 / sync 710f55 / rxraw 32 85` | completed | 1 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A041 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 24 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A042 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 25 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A043 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 26 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A044 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 27 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A045 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 28 / sync 710f55 / rxraw 32 85` | completed | 4 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A046 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 27 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A047 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 29 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A048 | X2 transmitter alone | tx_on | `chip nrf24 / preset nrf1m / ch 28 / sync 710f55 / rxraw 32 75` | completed | 17 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A049 | X2 start-up | startup | `(continued: no stop, no retune)` | completed | 220 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A050 | Q1 energy | link_rest | `chip cc2500 / phy 500000 250000 812000 / chplan 2400000000 1000000 / rssiscan 0 83 150 70` | completed | 85 |  |
| A051 | Q1 energy | link_rest | `chip cc2500 / phy 500000 250000 812000 / chplan 2400000000 1000000 / rssiscan 0 83 300 45` | completed | 85 |  |
| A052 | X2 link | link_rest | `chip nrf24 / preset nrf1m / ch 12 / sync 710f55 / rxraw 32 75` | completed | 211 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A053 | X2 family check | link_rest | `chip nrf24 / preset nrf1m / ch 12 / sync 710f55 / rxraw 32 75` | completed | 51 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A054 | X2 family check | link_rest | `chip nrf24 / preset nrf1m / ch 42 / sync 710f55 / rxraw 32 75` | completed | 8 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A055 | X2 family check | link_rest | `chip nrf24 / preset nrf1m / ch 27 / sync 710f55 / rxraw 32 75` | completed | 36 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A056 | X2 family check | link_rest | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 1 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A057 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 12 / sync 710f55 / rxraw 32 75` | completed | 108 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A058 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 27 / sync 710f55 / rxraw 32 75` | completed | 88 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A059 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 42 / sync 710f55 / rxraw 32 75` | completed | 7 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A060 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 57 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A061 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 39 / sync 710f55 / rxraw 32 75` | completed | 10 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A062 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 65 / sync 710f55 / rxraw 32 75` | completed | 10 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A063 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 74 / sync 710f55 / rxraw 32 75` | completed | 9 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A064 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 68 / sync 710f55 / rxraw 32 75` | completed | 2 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A065 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A066 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 32 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A067 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 28 / sync 710f55 / rxraw 32 75` | completed | 20 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A068 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 10 / sync 710f55 / rxraw 32 75` | completed | 13 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A069 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 11 / sync 710f55 / rxraw 32 75` | completed | 10 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A070 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 13 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A071 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 14 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A072 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 25 / sync 710f55 / rxraw 32 75` | completed | 9 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A073 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 26 / sync 710f55 / rxraw 32 75` | completed | 19 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A074 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 40 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A075 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 41 / sync 710f55 / rxraw 32 75` | completed | 13 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A076 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 43 / sync 710f55 / rxraw 32 75` | completed | 47 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A077 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 44 / sync 710f55 / rxraw 32 75` | completed | 32 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A078 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 55 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A079 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 56 / sync 710f55 / rxraw 32 75` | completed | 3 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A080 | Q9 pre-action | ready_throttle_half | `chip nrf24 / preset nrf1m / ch 12 / sync 710f55 / rxraw 32 75` | completed | 272 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A081 | Q9 fields | link_throttle_half | `(continued: no stop, no retune)` | completed | 631 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A082 | Q9 pre-action | ready_throttle_full | `chip nrf24 / preset nrf1m / ch 12 / sync 710f55 / rxraw 32 75` | completed | 259 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A083 | Q9 fields | link_throttle_full | `(continued: no stop, no retune)` | completed | 399 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A084 | Q9 pre-action | ready_elevator_left | `chip nrf24 / preset nrf1m / ch 12 / sync 710f55 / rxraw 32 75` | completed | 275 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A085 | Q9 fields | link_elevator_left | `(continued: no stop, no retune)` | completed | 377 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A086 | Q9 pre-action | ready_elevator_right | `chip nrf24 / preset nrf1m / ch 12 / sync 710f55 / rxraw 32 75` | completed | 287 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A087 | Q9 fields | link_elevator_right | `(continued: no stop, no retune)` | completed | 410 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A088 | Q9 pre-action | ready_rudder_left | `chip nrf24 / preset nrf1m / ch 12 / sync 710f55 / rxraw 32 75` | completed | 279 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A089 | Q9 fields | link_rudder_left | `(continued: no stop, no retune)` | completed | 393 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A090 | Q9 pre-action | ready_rudder_right | `chip nrf24 / preset nrf1m / ch 12 / sync 710f55 / rxraw 32 75` | completed | 262 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A091 | Q9 fields | link_rudder_right | `(continued: no stop, no retune)` | completed | 391 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A092 | Q9 pre-action | ready_aileron_left | `chip nrf24 / preset nrf1m / ch 12 / sync 710f55 / rxraw 32 75` | completed | 269 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A093 | Q9 fields | link_aileron_left | `(continued: no stop, no retune)` | completed | 407 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A094 | Q9 pre-action | ready_aileron_right | `chip nrf24 / preset nrf1m / ch 12 / sync 710f55 / rxraw 32 75` | completed | 264 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A095 | Q9 fields | link_aileron_right | `(continued: no stop, no retune)` | completed | 405 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A096 | Q9b control experiment | link_throttle_full | `chip nrf24 / preset nrf1m / ch 12 / sync 710f55 / rxraw 32 75` | completed | 211 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A097 | Q9b control experiment | link_elevator_half_left | `chip nrf24 / preset nrf1m / ch 12 / sync 710f55 / rxraw 32 75` | completed | 214 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A098 | Q9b control experiment | link_elevator_half_right | `chip nrf24 / preset nrf1m / ch 12 / sync 710f55 / rxraw 32 75` | completed | 220 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A099 | Q9b control experiment | link_rudder_right | `chip nrf24 / preset nrf1m / ch 12 / sync 710f55 / rxraw 32 75` | completed | 201 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A100 | Q9b control experiment | link_aileron_half_left | `chip nrf24 / preset nrf1m / ch 12 / sync 710f55 / rxraw 32 75` | completed | 224 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A101 | Q9b control experiment | link_aileron_half_right | `chip nrf24 / preset nrf1m / ch 12 / sync 710f55 / rxraw 32 75` | completed | 222 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A102 | Q10 timing | link_rest | `chip nrf24 / preset nrf1m / ch 12 / sync 710f55 / rxraw 32 75` | completed | 438 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A103 | F:L1-byte_roles | link_rest | `chip nrf24 / preset nrf1m / ch 12 / sync 710f55 / rxraw 32 75` | completed | 331 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A104 | F:L1-inner_check | link_rest | `chip nrf24 / preset nrf1m / ch 12 / sync 710f55 / rxraw 32 75` | completed | 433 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A105 | F:L2-byte_roles | link_rest | `chip nrf24 / preset nrf1m / ch 12 / sync 710f55 / rxraw 32 75` | completed | 607 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A106 | F:L3-byte_roles | link_rest | `chip nrf24 / preset nrf1m / ch 12 / sync 710f55 / rxraw 32 75` | completed | 1200 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A107 | Q1 energy | final_off | `chip cc2500 / phy 500000 250000 812000 / chplan 2400000000 1000000 / rssiscan 0 83 150 70` | completed | 85 |  |
