# LIVE-UNVALIDATED: HOPDIAG-NG collection report: Contribution SAYZON P-51 2026-12-20 2156 / S01-20261220-105630. Captured by the IRX4 module with firmware that has not been validated on hardware.

Generated 2026-12-20 22:29:27 by hdng-passive/1. Receive-only.

## Discovered link

| Item | Value | Label |
|---|---|---|
| bit_rate | `1000000` | LIVE-UNVALIDATED · MEASURED |
| address_before_block | `"550800148F"` | LIVE-UNVALIDATED · DERIVED |
| inner_check | `{"present": false, "distinct_frames": 104}` | LIVE-UNVALIDATED · INFERRED |
| fields | `{"aileron": [4], "switch3": [5]}` | LIVE-UNVALIDATED · MEASURED |
| channel 21 | link (operational) | LIVE-UNVALIDATED · MEASURED |
| channel 27 | transmitter alone (bind) | LIVE-UNVALIDATED · MEASURED |
| link_period_us | `31855.6` | LIVE-UNVALIDATED · MEASURED (instrument clock) |

## Findings

| Finding | Label | Statement | Evidence |
|---|---|---|---|
| energy_tx_on | LIVE-UNVALIDATED · MEASURED | energy that appears in phase tx_on: channels [27, 58, 70, 61] (survey 300 ms, -45 dBm) | A003, A004 |
| rate | LIVE-UNVALIDATED · MEASURED | bit rate 1000000 bit/s (frames validated after the XN297 preamble; not found by the blind rate search, which this module cannot run above 500 kbit/s) | A044 |
| check_coverage | LIVE-UNVALIDATED · DERIVED | the XN297 CRC-16 covers address and payload (scrambled, enhanced): it closed on every accepted frame of this session | A050 |
| link_channel | LIVE-UNVALIDATED · MEASURED | bound link frames decode on ch 21 (274 valid, address 550800148f) | A050 |
| frames_tx_on | LIVE-UNVALIDATED · DERIVED | tx_on on ch 28: 188 valid XN297 frames of address c7953cbba5, 1 distinct payloads | A047 |
| frames_startup | LIVE-UNVALIDATED · DERIVED | startup on ch 28: 928 valid XN297 frames of address c7953cbba5, 4 distinct payloads | A048 |
| startup_rare_frames | LIVE-UNVALIDATED · MEASURED | start-up/bind frames not seen with the transmitter alone nor on the link: {'': 1, 'a100000000080014': 9, '510000080014': 1} | A048 |
| fields | LIVE-UNVALIDATED · MEASURED | bytes following each control: {'aileron': [4], 'switch3': [5]}; bytes changing with several controls (checks / mixes): []; bytes [1] differ between two captures but are spread over the same values in both (counter-like): not attributed | A079, A081, A083, A089, A093, A095, A097, A099, A101, A103, A105 |
| timing | LIVE-UNVALIDATED · MEASURED | ch 21: revisit time 31855.6 +- 0.3 us (interval between frames on this ONE channel, instrument clock; this is not the packet period when the link hops), 1.99 decoded frames per dwell; capture busy 256 us | A112 |
| link_identity | LIVE-UNVALIDATED · MEASURED | link identity 550800148f corroborated: 563 frames on 6 channel(s) {36: 146, 21: 127, 52: 105, 68: 108, 20: 39, 53: 38} in the membership captures (taken after the link capture) | A050 |
| autonomous_collection | LIVE-UNVALIDATED · MEASURED | autonomous receive-only loop: 1 round(s), 1 acquisition(s); established 8 -> 8 of 9 properties; useful 1, insufficient 0, failed 0, instrument-limited 0; stopped: every property is established or settled | A113 |
| bind_transition | LIVE-UNVALIDATED · MEASURED | after binding the link uses XN297 address 550800148f (transmitter alone: c7953cbba5); same framing (scrambled, enhanced, 8 payload bytes); 274 valid frames on ch 21 | A047, A050 |
| byte_roles | LIVE-UNVALIDATED · MEASURED | constant [6, 7, 8]; variable [0, 1, 2, 3, 4]; state ['5=18/10/14']; dominant-with-variants none | A079, A081, A083, A089, A093, A095, A097, A099, A101, A103, A105 |
| energy_link_rest | LIVE-UNVALIDATED · MEASURED | energy that appears in phase link_rest: channels [67, 20, 51, 62] (survey 150 ms, -70 dBm) | A001, A049 |
| family_model | LIVE-UNVALIDATED · MEASURED | sgf22-v13-identity prediction CONFIRMED on the air: channels [21, 52, 36, 68] carry {21: 70, 52: 66, 36: 73, 68: 63} operational frames (1.0 s each); predicted address 550800148f = measured | A051, A052, A053, A054 |
| fast_family | LIVE-UNVALIDATED · MEASURED | frames that follow the XN297 preamble 71 0F 55 at 1000000 bit/s pass the XN297 16-bit frame check: 28 receptions of 28 distinct captures (1 distinct payloads) on channel(s) [28] | A044 |
| fast_framing | LIVE-UNVALIDATED · DERIVED | XN297 framing: scrambled, enhanced (with packet control field), address plus payload 13 bytes. Address/payload split not decidable from these captures: 5-byte address c7953cbba5. With the longest address: 5-byte address c7953cbba5, 8 payload bytes; constant payload bytes: [0, 1, 2, 3, 4, 5, 6, 7] | A044 |
| followup_evidence | LIVE-UNVALIDATED · MEASURED | follow-up for missing evidence: 1 of 1 planned observations obtained data; findings produced or updated: inner_check INFERRED; 0 refused, 0 abstained | A113 |
| frame_classes | LIVE-UNVALIDATED · MEASURED | frame classes of identity 550800148f: {0: {'frames': 24, 'distinct': 1}, 1: {'frames': 30, 'distinct': 1}, 9: {'frames': 815, 'distinct': 60}}; operational class 9-byte payloads (most distinct payloads); per channel: {36: {9: 146}, 21: {9: 127, 0: 8, 1: 7}, 52: {9: 105}, 68: {9: 108}, 20: {9: 39}, 37: {1: 4, 0: 4}, 53: {1: 7, 9: 38, 0: 2}} |  |
| hop_timing | LIVE-UNVALIDATED · UNRESOLVED | revisit time of channel 21 is 31855.6 us; hop channels found: 0 []; the packet period is not established (burst repetition from the energy trace: none). revisit / channels = 31855.6 us would be the packet period only if each channel is used once per tour | A112, A055 |
| membership_link_rest | LIVE-UNVALIDATED · MEASURED | frames of the link on [20, 21, 36, 37, 52, 53, 68]; roles {36: 'primary', 21: 'unresolved', 52: 'unresolved', 68: 'unresolved', 20: 'unresolved', 37: 'unresolved', 53: 'unresolved'}; nothing on [15, 22, 23, 28, 35, 38, 51, 54, 61, 62, 64, 67, 69, 70, 74, 76]; channels whose level rose with the link but were NOT tested: [0, 1, 4, 9, 10, 11, 12, 13, 14, 16, 17, 18, 19, 24, 25, 31, 34, 39, 43, 48, 49, 55, 56, 57, 58, 59, 65, 66, 71, 73, 75, 79, 82, 83] | A055, A056, A057, A058, A059, A060, A061, A062, A063, A064, A065, A066, A067, A068, A069, A070, A071, A072, A073, A074, A075, A076, A077 |
| short_frames | LIVE-UNVALIDATED · MEASURED | 32 frames of the link identity shorter than the link payload (9 bytes): lengths {0: 14, 1: 18} on channels {21: 15, 37: 8, 53: 9}; kept as observations (origin not established: the aircraft's replies are one possibility) |  |

## Interpretations (INFERRED, not measured)

- no embedded check found: none of the tested CRC-16 forms (any contiguous cover, result in any two varying bytes) holds on 104 distinct link frames (follow-up); an untested form cannot be excluded
- throttle: 8-bit little-endian at bit 8 (bytes [1]) [follows]; aileron: 8-bit little-endian at bit 32 (bytes [4]); varying bytes not explained [0, 2, 3]; control experiments run: 6; still needed: [('throttle', 'repeat_position'), ('elevator', 'repeat_steps'), ('rudder', 'repeat_steps')]
- family model(s) fit the measured address: sgf22-v13-identity -> address 550800148f, channels [21, 52, 36, 68]

## Instrument model and limitations

- largest raw capture accepted: 32 bytes
- capture re-arm: 200 us ASSUMED; upper bound from data: 215 us
- clock: UNRESOLVED: one instrument, no time reference; a period measured here and on another instrument differ by the two clocks' ppm offsets

## Decision trail

| # | Question | Phase | Choice | Reason |
|---|---|---|---|---|
| 1 | Q1 energy | tx_on | close-range survey | on/off contrast unclear at -70 dBm (top: ['12:+36dB', '9:+7dB', '56:+38dB']): Wi-Fi and other users dominate; a closer device and a -45 dBm threshold separate it |
| 2 | Q1 energy | tx_on | restore normal distance | close range was only for the energy survey: demodulation captures are taken at the normal distance (level changes between captures would otherwise be confounded with the link) |
| 3 | X1 XN297 scan | tx_on | scan every channel 0..84 (energy-ranked first) | no XN297 frame on the energy-ranked channels [27, 58, 70, 61] |
| 4 | X1 chip-family scan | tx_on | scan stopped at ch 28 (pass 1, 1000000 bit/s), neighbours checked | frames of one XN297 identity accepted (34 scan captures) |
| 5 | X2 XN297 collection | tx_on | continue the guided collection on ch 28 with the XN297 frame check | the chip-family stage validated the framing (XN297 framing: scrambled, enhanced (with packet control field), address plus pay); the link stages decode with it |
| 6 | X2 bind | startup | bind capture 1: bind seen | 928 frames of the transmitter-alone address, 3 new payloads, other addresses {} |
| 7 | Q6 membership | link_rest | derived configuration on [36, 21, 52, 68, 67, 20, 51, 62, 76, 15, 28, 35, 37, 38, 22, 23, 53, 54, 69, 70, 61, 64, 74] | which energy candidates and advertised channels [21, 52, 36, 68, 28] carry the same frames, and whether they are hop channels or copies; [35, 37, 38, 22, 23, 53, 54, 69, 70, 61, 64, 74] added: beside a candidate and about as strong |
| 8 | Q9 step quality | link_throttle_half | throttle=half: useful | 533 identity frames in the best of 1 attempt(s) on ch 21 |
| 9 | Q9 step quality | link_throttle_full | throttle=full: useful | 534 identity frames in the best of 1 attempt(s) on ch 21 |
| 10 | Q9 step quality | link_elevator_left | elevator=left: useful | 538 identity frames in the best of 1 attempt(s) on ch 21 |
| 11 | Q9 step quality | link_elevator_right | elevator=right: useful | 532 identity frames in the best of 3 attempt(s) on ch 21 |
| 12 | Q9 step quality | link_rudder_left | rudder=left: useful | 529 identity frames in the best of 2 attempt(s) on ch 21 |
| 13 | Q9 step quality | link_rudder_right | rudder=right: useful | 525 identity frames in the best of 1 attempt(s) on ch 21 |
| 14 | Q9 step quality | link_aileron_left | aileron=left: useful | 522 identity frames in the best of 1 attempt(s) on ch 21 |
| 15 | Q9 step quality | link_aileron_right | aileron=right: useful | 527 identity frames in the best of 1 attempt(s) on ch 21 |
| 16 | Q9 step quality | link_switch3_p1 | switch3=p1: useful | 529 identity frames in the best of 1 attempt(s) on ch 21 |
| 17 | Q9 step quality | link_switch3_p2 | switch3=p2: useful | 526 identity frames in the best of 1 attempt(s) on ch 21 |
| 18 | Q9 step quality | link_switch3_p3 | switch3=p3: useful | 539 identity frames in the best of 1 attempt(s) on ch 21 |
| 19 | Q9b control experiment | link_rest | repeat_position throttle -> full | a field seen once could be a coincidence (another state changing at the same time); moving the control away and back must give the same value again |
| 20 | Q9b control experiment | link_throttle_full | repeat_steps elevator -> half_left | no field follows elevator yet |
| 21 | Q9b control experiment | link_elevator_half_left | repeat_steps elevator -> half_right | no field follows elevator yet |
| 22 | Q9b control experiment | link_elevator_half_right | repeat_steps rudder -> half_left | no field follows rudder yet |
| 23 | Q9b control experiment | link_rudder_half_left | repeat_steps rudder -> half_right | no field follows rudder yet |
| 24 | Q9b control experiment | link_rest | repeat_position aileron -> right | a field seen once could be a coincidence (another state changing at the same time); moving the control away and back must give the same value again |
| 25 | Q10 timing | link_rest | capture 32 bytes on ch 21 | shortest capture holding the whole block (instrument model): least busy time, best chance to see a second frame inside a dwell |

## Acquisitions

| Id | Question | Phase | Setup | Outcome | Lines | Note |
|---|---|---|---|---|---|---|
| A001 | Q1 energy | tx_off | `chip cc2500 / phy 500000 250000 812000 / chplan 2400000000 1000000 / rssiscan 0 83 150 70` | completed | 85 |  |
| A002 | Q1 energy | tx_on | `chip cc2500 / phy 500000 250000 812000 / chplan 2400000000 1000000 / rssiscan 0 83 150 70` | completed | 85 |  |
| A003 | Q1 energy | tx_off | `chip cc2500 / phy 500000 250000 812000 / chplan 2400000000 1000000 / rssiscan 0 83 300 45` | completed | 85 |  |
| A004 | Q1 energy | tx_on | `chip cc2500 / phy 500000 250000 812000 / chplan 2400000000 1000000 / rssiscan 0 83 300 45` | completed | 85 |  |
| A005 | X1 chip-family preamble | tx_on | `chip nrf24 / preset nrf1m / ch 27 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A006 | X1 chip-family preamble | tx_on | `chip nrf24 / preset nrf1m / ch 58 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A007 | X1 chip-family preamble | tx_on | `chip nrf24 / preset nrf1m / ch 70 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A008 | X1 chip-family preamble | tx_on | `chip nrf24 / preset nrf1m / ch 61 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A009 | X1 chip-family preamble | tx_on | `chip cc2500 / preset nrf250k / ch 27 / sync 0f55 / rxraw 32 85` | completed | 0 | the CC2500 correlates the last 16 bits of the 24-bit sync: captures that only share those 16 bits are possible |
| A010 | X1 chip-family preamble | tx_on | `chip cc2500 / preset nrf250k / ch 58 / sync 0f55 / rxraw 32 85` | completed | 0 | the CC2500 correlates the last 16 bits of the 24-bit sync: captures that only share those 16 bits are possible |
| A011 | X1 chip-family preamble | tx_on | `chip cc2500 / preset nrf250k / ch 70 / sync 0f55 / rxraw 32 85` | completed | 0 | the CC2500 correlates the last 16 bits of the 24-bit sync: captures that only share those 16 bits are possible |
| A012 | X1 chip-family preamble | tx_on | `chip cc2500 / preset nrf250k / ch 61 / sync 0f55 / rxraw 32 85` | completed | 1 | the CC2500 correlates the last 16 bits of the 24-bit sync: captures that only share those 16 bits are possible |
| A013 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 27 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A014 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 58 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A015 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 70 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A016 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 61 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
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
| A029 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 12 / sync 710f55 / rxraw 32 85` | completed | 3 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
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
| A042 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 25 / sync 710f55 / rxraw 32 85` | completed | 1 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A043 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 26 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A044 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 28 / sync 710f55 / rxraw 32 85` | completed | 28 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A045 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 27 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A046 | X1 chip-family scan | tx_on | `chip nrf24 / preset nrf1m / ch 29 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A047 | X2 transmitter alone | tx_on | `chip nrf24 / preset nrf1m / ch 28 / sync 710f55 / rxraw 32 75` | completed | 188 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A048 | X2 start-up | startup | `(continued: no stop, no retune)` | completed | 928 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 1170 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A049 | Q1 energy | link_rest | `chip cc2500 / phy 500000 250000 812000 / chplan 2400000000 1000000 / rssiscan 0 83 150 70` | completed | 85 |  |
| A050 | X2 link | link_rest | `chip nrf24 / preset nrf1m / ch 21 / sync 710f55 / rxraw 32 75` | completed | 277 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A051 | X2 family check | link_rest | `chip nrf24 / preset nrf1m / ch 21 / sync 710f55 / rxraw 32 75` | completed | 77 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A052 | X2 family check | link_rest | `chip nrf24 / preset nrf1m / ch 52 / sync 710f55 / rxraw 32 75` | completed | 94 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A053 | X2 family check | link_rest | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 88 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A054 | X2 family check | link_rest | `chip nrf24 / preset nrf1m / ch 68 / sync 710f55 / rxraw 32 75` | completed | 90 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A055 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 36 / sync 710f55 / rxraw 32 75` | completed | 178 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A056 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 21 / sync 710f55 / rxraw 32 75` | completed | 146 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A057 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 52 / sync 710f55 / rxraw 32 75` | completed | 149 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A058 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 68 / sync 710f55 / rxraw 32 75` | completed | 147 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A059 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 67 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A060 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 20 / sync 710f55 / rxraw 32 75` | completed | 78 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A061 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 51 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A062 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 62 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A063 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 76 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A064 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 15 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A065 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 28 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A066 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 35 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A067 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 37 / sync 710f55 / rxraw 32 75` | completed | 29 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A068 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 38 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A069 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 22 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A070 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 23 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A071 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 53 / sync 710f55 / rxraw 32 75` | completed | 65 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A072 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 54 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A073 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 69 / sync 710f55 / rxraw 32 75` | completed | 1 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A074 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 70 / sync 710f55 / rxraw 32 75` | completed | 1 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A075 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 61 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A076 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 64 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A077 | Q6 membership | link_rest | `chip nrf24 / preset nrf1m / ch 74 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A078 | Q9 pre-action | ready_throttle_half | `chip nrf24 / preset nrf1m / ch 21 / sync 710f55 / rxraw 32 75` | completed | 346 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A079 | Q9 fields | link_throttle_half | `(continued: no stop, no retune)` | completed | 579 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 28890 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A080 | Q9 pre-action | ready_throttle_full | `chip nrf24 / preset nrf1m / ch 21 / sync 710f55 / rxraw 32 75` | completed | 369 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A081 | Q9 fields | link_throttle_full | `(continued: no stop, no retune)` | completed | 567 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 31590 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A082 | Q9 pre-action | ready_elevator_left | `chip nrf24 / preset nrf1m / ch 21 / sync 710f55 / rxraw 32 75` | completed | 3235 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A083 | Q9 fields | link_elevator_left | `(continued: no stop, no retune)` | completed | 559 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 379260 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A084 | Q9 pre-action | ready_elevator_right | `chip nrf24 / preset nrf1m / ch 21 / sync 710f55 / rxraw 32 75` | completed | 917 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A085 | Q9 fields | link_elevator_right | `(continued: no stop, no retune)` | completed | 570 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 98550 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A086 | Q9 pre-action | retry_elevator_right_1 | `chip nrf24 / preset nrf1m / ch 21 / sync 710f55 / rxraw 32 75` | completed | 1109 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A087 | Q9 fields | link_elevator_right | `(continued: no stop, no retune)` | completed | 564 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 121770 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A088 | Q9 pre-action | retry_elevator_right_2 | `chip nrf24 / preset nrf1m / ch 21 / sync 710f55 / rxraw 32 75` | completed | 511 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A089 | Q9 fields | link_elevator_right | `(continued: no stop, no retune)` | completed | 574 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 47250 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A090 | Q9 pre-action | ready_rudder_left | `chip nrf24 / preset nrf1m / ch 21 / sync 710f55 / rxraw 32 75` | completed | 347 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A091 | Q9 fields | link_rudder_left | `(continued: no stop, no retune)` | completed | 561 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 29430 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A092 | Q9 pre-action | retry_rudder_left_1 | `chip nrf24 / preset nrf1m / ch 21 / sync 710f55 / rxraw 32 75` | completed | 1211 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A093 | Q9 fields | link_rudder_left | `(continued: no stop, no retune)` | completed | 572 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 137430 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A094 | Q9 pre-action | ready_rudder_right | `chip nrf24 / preset nrf1m / ch 21 / sync 710f55 / rxraw 32 75` | completed | 352 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A095 | Q9 fields | link_rudder_right | `(continued: no stop, no retune)` | completed | 573 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 28620 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A096 | Q9 pre-action | ready_aileron_left | `chip nrf24 / preset nrf1m / ch 21 / sync 710f55 / rxraw 32 75` | completed | 2498 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A097 | Q9 fields | link_aileron_left | `(continued: no stop, no retune)` | completed | 570 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 304020 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A098 | Q9 pre-action | ready_aileron_right | `chip nrf24 / preset nrf1m / ch 21 / sync 710f55 / rxraw 32 75` | completed | 355 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A099 | Q9 fields | link_aileron_right | `(continued: no stop, no retune)` | completed | 574 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 34830 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A100 | Q9 pre-action | ready_switch3_p1 | `chip nrf24 / preset nrf1m / ch 21 / sync 710f55 / rxraw 32 75` | completed | 1303 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A101 | Q9 fields | link_switch3_p1 | `(continued: no stop, no retune)` | completed | 591 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 149670 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A102 | Q9 pre-action | ready_switch3_p2 | `chip nrf24 / preset nrf1m / ch 21 / sync 710f55 / rxraw 32 75` | completed | 349 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A103 | Q9 fields | link_switch3_p2 | `(continued: no stop, no retune)` | completed | 588 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 30870 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A104 | Q9 pre-action | ready_switch3_p3 | `chip nrf24 / preset nrf1m / ch 21 / sync 710f55 / rxraw 32 75` | completed | 345 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A105 | Q9 fields | link_switch3_p3 | `(continued: no stop, no retune)` | completed | 573 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm); the module dropped 29070 bytes of output lines during this acquisition (USB): missing frames are not evidence of absence |
| A106 | Q9b control experiment | link_throttle_full | `chip nrf24 / preset nrf1m / ch 21 / sync 710f55 / rxraw 32 75` | completed | 273 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A107 | Q9b control experiment | link_elevator_half_left | `chip nrf24 / preset nrf1m / ch 21 / sync 710f55 / rxraw 32 75` | completed | 279 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A108 | Q9b control experiment | link_elevator_half_right | `chip nrf24 / preset nrf1m / ch 21 / sync 710f55 / rxraw 32 75` | completed | 275 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A109 | Q9b control experiment | link_rudder_half_left | `chip nrf24 / preset nrf1m / ch 21 / sync 710f55 / rxraw 32 75` | completed | 287 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A110 | Q9b control experiment | link_rudder_half_right | `chip nrf24 / preset nrf1m / ch 21 / sync 710f55 / rxraw 32 75` | completed | 260 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A111 | Q9b control experiment | link_aileron_right | `chip nrf24 / preset nrf1m / ch 21 / sync 710f55 / rxraw 32 75` | completed | 255 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A112 | Q10 timing | link_rest | `chip nrf24 / preset nrf1m / ch 21 / sync 710f55 / rxraw 32 75` | completed | 567 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A113 | F:L1-inner_check | link_rest | `chip nrf24 / preset nrf1m / ch 21 / sync 710f55 / rxraw 32 75` | completed | 555 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A114 | Q1 energy | final_off | `chip cc2500 / phy 500000 250000 812000 / chplan 2400000000 1000000 / rssiscan 0 83 150 70` | completed | 85 |  |
