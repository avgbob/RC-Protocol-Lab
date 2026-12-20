# LIVE-UNVALIDATED: HOPDIAG-NG collection report: Contribution SAYZON P-51 2026-12-19 2327 / S01-20261220-042747. Captured by the IRX4 module with firmware that has not been validated on hardware.

Generated 2026-12-19 23:40:54 by hdng-passive/1. Receive-only.

## Discovered link

| Item | Value | Label |
|---|---|---|
| channel 79 | transmitter alone (bind) | LIVE-UNVALIDATED · MEASURED |

## Findings

| Finding | Label | Statement | Evidence |
|---|---|---|---|
| energy_tx_on | LIVE-UNVALIDATED · MEASURED | energy that appears in phase tx_on: channels [79, 34, 8, 37] (survey 300 ms, -45 dBm) | A003, A004 |
| rate | LIVE-UNVALIDATED · UNRESOLVED | no tested bit rate gave bit-synchronous structure | A014, A015, A016, A017, A018, A019, A020, A021, A022, A023, A024, A025, A026, A028, A029, A030, A031, A032, A033, A034, A035, A036, A037, A038, A039, A040, A042, A043, A044, A045, A046, A047, A048, A049, A050, A051, A052, A053, A054, A055 |
| airtime_ch34 | LIVE-UNVALIDATED · MEASURED | ch 34 bursts: [51.2, 67.8, 1207.3] us (largest classes); repetition 10415.8 | A027 |
| airtime_ch79 | LIVE-UNVALIDATED · MEASURED | ch 79 bursts: [50.7, 67.9, 83.0] us (largest classes); repetition 15913.3 | A013 |
| airtime_ch8 | LIVE-UNVALIDATED · MEASURED | ch 8 bursts: [1208.2, 331.4, 67.8] us (largest classes); repetition 3117.3 | A041 |
| autonomous_collection | LIVE-UNVALIDATED · UNRESOLVED | autonomous receive-only loop: 1 round(s), 0 acquisition(s); established 0 -> 0 of 9 properties; useful 0, insufficient 1, failed 0, instrument-limited 0; stopped: no feasible experiment left: link_channel (abstained/refused), membership_link_rest (abstained/refused), timing (abstained/refused), fields (abstained/refused), byte_roles (abstained/refused), check_coverage (insufficient), inner_check (abstained/refused), frames_startup (abstained/refused), bind_transition (abstained/refused) |  |
| energy_link_rest | LIVE-UNVALIDATED · MEASURED | energy that appears in phase link_rest: channels [39, 63, 49, 12] (survey 150 ms, -70 dBm) | A001, A064 |
| evidence_only | LIVE-UNVALIDATED · MEASURED | no link decoded: 21 guided steps recorded on ch 39 with the XN297 chip preamble for offline analysis |  |
| fast_family | LIVE-UNVALIDATED · UNRESOLVED | no XN297 link established: 10 captures after the preamble 71 0F 55 on channel(s) [79, 34, 8, 37], none passed the frame check. Not excluded: nRF24-native framing (8-bit preamble, needs the address), 2 Mbit/s, or a modulation these chips do not demodulate | A056, A057, A058, A059, A060, A061, A062, A063 |
| followup_evidence | LIVE-UNVALIDATED · UNRESOLVED | follow-up for missing evidence: 0 of 1 planned observations obtained data; findings produced or updated: none; 0 refused, 8 abstained |  |

## Instrument model and limitations

- largest raw capture accepted: 32 bytes
- capture re-arm: 200 us ASSUMED; upper bound from data: 131 us
- clock: UNRESOLVED: one instrument, no time reference; a period measured here and on another instrument differ by the two clocks' ppm offsets

## Decision trail

| # | Question | Phase | Choice | Reason |
|---|---|---|---|---|
| 1 | Q1 energy | tx_on | close-range survey | on/off contrast unclear at -70 dBm (top: ['39:+20dB', '61:+14dB', '77:+8dB']): Wi-Fi and other users dominate; a closer device and a -45 dBm threshold separate it |
| 2 | Q1 energy | tx_on | restore normal distance | close range was only for the energy survey: demodulation captures are taken at the normal distance (level changes between captures would otherwise be confounded with the link) |
| 3 | Q2 airtime | tx_on | trace ch 79 | next candidate: quiet when off, most added busy time |
| 4 | Q3 rate | tx_on | pre16 at 2M | expected information 0.5433 bits, P(positive) 0.3318 |
| 5 | Q3 rate | tx_on | pre8 at 2M | expected information 0.6523 bits, P(positive) 0.3778 |
| 6 | Q3 rate | tx_on | pre16 at 1M | expected information 0.4714 bits, P(positive) 0.2214 |
| 7 | Q3 rate | tx_on | pre8 at 1M | expected information 0.5533 bits, P(positive) 0.2547 |
| 8 | Q3 rate | tx_on | pre16 at 500k | expected information 0.2836 bits, P(positive) 0.1066 |
| 9 | Q3 rate | tx_on | pre16 at 250k | expected information 0.0999 bits, P(positive) 0.0437 |
| 10 | Q3 rate | tx_on | pre8 at 500k | expected information 0.0941 bits, P(positive) 0.0521 |
| 11 | Q3 rate | tx_on | pre16 at 125k | expected information 0.0701 bits, P(positive) 0.036 |
| 12 | Q3 rate | tx_on | pre16 at 31k | expected information 0.0712 bits, P(positive) 0.0362 |
| 13 | Q3 rate | tx_on | pre16 at 50k | expected information 0.0723 bits, P(positive) 0.0365 |
| 14 | Q3 rate | tx_on | pre8 at 250k | expected information 0.0271 bits, P(positive) 0.0359 |
| 15 | Q3 rate | tx_on | pre8 at 125k | coverage sweep (planner below its information threshold) |
| 16 | Q3 rate | tx_on | pre8 at 50k | coverage sweep (planner below its information threshold) |
| 17 | Q2 airtime | tx_on | trace ch 34 | next candidate: quiet when off, most added busy time |
| 18 | Q3 rate | tx_on | pre16 at 2M | expected information 0.5455 bits, P(positive) 0.3414 |
| 19 | Q3 rate | tx_on | pre8 at 2M | expected information 0.6563 bits, P(positive) 0.3884 |
| 20 | Q3 rate | tx_on | pre16 at 1M | expected information 0.4691 bits, P(positive) 0.2193 |
| 21 | Q3 rate | tx_on | pre8 at 1M | expected information 0.5503 bits, P(positive) 0.2522 |
| 22 | Q3 rate | tx_on | pre16 at 500k | expected information 0.2456 bits, P(positive) 0.091 |
| 23 | Q3 rate | tx_on | pre16 at 125k | expected information 0.083 bits, P(positive) 0.0392 |
| 24 | Q3 rate | tx_on | pre16 at 250k | expected information 0.0845 bits, P(positive) 0.0396 |
| 25 | Q3 rate | tx_on | pre16 at 31k | expected information 0.086 bits, P(positive) 0.04 |
| 26 | Q3 rate | tx_on | pre16 at 50k | expected information 0.0876 bits, P(positive) 0.0404 |
| 27 | Q3 rate | tx_on | pre8 at 500k | expected information 0.0814 bits, P(positive) 0.0489 |
| 28 | Q3 rate | tx_on | pre8 at 125k | expected information 0.0222 bits, P(positive) 0.0348 |
| 29 | Q3 rate | tx_on | pre8 at 250k | expected information 0.0223 bits, P(positive) 0.0349 |
| 30 | Q3 rate | tx_on | pre8 at 31k | expected information 0.0224 bits, P(positive) 0.0349 |
| 31 | Q2 airtime | tx_on | trace ch 8 | next candidate: quiet when off, most added busy time |
| 32 | Q3 rate | tx_on | pre16 at 125k | expected information 0.485 bits, P(positive) 0.2348 |
| 33 | Q3 rate | tx_on | pre16 at 250k | expected information 0.4851 bits, P(positive) 0.2349 |
| 34 | Q3 rate | tx_on | pre16 at 50k | expected information 0.4662 bits, P(positive) 0.2166 |
| 35 | Q3 rate | tx_on | pre16 at 500k | expected information 0.4024 bits, P(positive) 0.1686 |
| 36 | Q3 rate | tx_on | pre16 at 31k | expected information 0.3948 bits, P(positive) 0.1637 |
| 37 | Q3 rate | tx_on | pre8 at 125k | expected information 0.4164 bits, P(positive) 0.1686 |
| 38 | Q3 rate | tx_on | pre8 at 250k | expected information 0.3911 bits, P(positive) 0.1563 |
| 39 | Q3 rate | tx_on | pre8 at 50k | expected information 0.3404 bits, P(positive) 0.1337 |
| 40 | Q3 rate | tx_on | pre16 at 1M | expected information 0.2519 bits, P(positive) 0.0935 |
| 41 | Q3 rate | tx_on | pre8 at 1M | expected information 0.2856 bits, P(positive) 0.112 |
| 42 | Q3 rate | tx_on | pre8 at 500k | expected information 0.253 bits, P(positive) 0.1002 |
| 43 | Q3 rate | tx_on | pre16 at 2M | expected information 0.195 bits, P(positive) 0.0726 |
| 44 | Q3 rate | tx_on | pre8 at 31k | expected information 0.2294 bits, P(positive) 0.0921 |
| 45 | Q3 rate | tx_on | pre8 at 2M | expected information 0.2312 bits, P(positive) 0.0927 |
| 46 | X3 evidence only | link_rest | record the guided steps on ch 39 without a decoded link | no link was established; the steps are recorded for offline analysis (strongest energy of the bound link) |

## Acquisitions

| Id | Question | Phase | Setup | Outcome | Lines | Note |
|---|---|---|---|---|---|---|
| A001 | Q1 energy | tx_off | `chip cc2500 / phy 500000 250000 812000 / chplan 2400000000 1000000 / rssiscan 0 83 150 70` | completed | 85 |  |
| A002 | Q1 energy | tx_on | `chip cc2500 / phy 500000 250000 812000 / chplan 2400000000 1000000 / rssiscan 0 83 150 70` | completed | 85 |  |
| A003 | Q1 energy | tx_off | `chip cc2500 / phy 500000 250000 812000 / chplan 2400000000 1000000 / rssiscan 0 83 300 45` | completed | 85 |  |
| A004 | Q1 energy | tx_on | `chip cc2500 / phy 500000 250000 812000 / chplan 2400000000 1000000 / rssiscan 0 83 300 45` | completed | 85 |  |
| A005 | X1 chip-family preamble | tx_on | `chip nrf24 / preset nrf1m / ch 79 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A006 | X1 chip-family preamble | tx_on | `chip nrf24 / preset nrf1m / ch 34 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A007 | X1 chip-family preamble | tx_on | `chip nrf24 / preset nrf1m / ch 8 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A008 | X1 chip-family preamble | tx_on | `chip nrf24 / preset nrf1m / ch 37 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A009 | X1 chip-family preamble | tx_on | `chip cc2500 / preset nrf250k / ch 79 / sync 0f55 / rxraw 32 85` | completed | 2 | the CC2500 correlates the last 16 bits of the 24-bit sync: captures that only share those 16 bits are possible |
| A010 | X1 chip-family preamble | tx_on | `chip cc2500 / preset nrf250k / ch 34 / sync 0f55 / rxraw 32 85` | completed | 5 | the CC2500 correlates the last 16 bits of the 24-bit sync: captures that only share those 16 bits are possible |
| A011 | X1 chip-family preamble | tx_on | `chip cc2500 / preset nrf250k / ch 8 / sync 0f55 / rxraw 32 85` | completed | 5 | the CC2500 correlates the last 16 bits of the 24-bit sync: captures that only share those 16 bits are possible |
| A012 | X1 chip-family preamble | tx_on | `chip cc2500 / preset nrf250k / ch 37 / sync 0f55 / rxraw 32 85` | completed | 4 | the CC2500 correlates the last 16 bits of the 24-bit sync: captures that only share those 16 bits are possible |
| A013 | Q2 airtime | tx_on | `chip cc2500 / phy 500000 250000 812000 / ch 79 / rssitrace 3000 70 30` | completed | 544 |  |
| A014 | Q3 rate | tx_on | `` | refused | 0 | instrument limit: the nRF24L01 needs a sync of at least 24 bits; a 16-bit preamble capture at 2000000 bit/s is not possible on this module |
| A015 | Q3 rate | tx_on | `` | refused | 0 | instrument limit: the nRF24L01 needs a sync of at least 24 bits; a 8-bit preamble capture at 2000000 bit/s is not possible on this module |
| A016 | Q3 rate | tx_on | `` | refused | 0 | instrument limit: the nRF24L01 needs a sync of at least 24 bits; a 16-bit preamble capture at 1000000 bit/s is not possible on this module |
| A017 | Q3 rate | tx_on | `` | refused | 0 | instrument limit: the nRF24L01 needs a sync of at least 24 bits; a 8-bit preamble capture at 1000000 bit/s is not possible on this module |
| A018 | Q3 rate | tx_on | `chip cc2500 / phy 500000 250000 / ch 79 / sync aaaa / rxraw 32 75 / chip cc2500 / phy 500000 250000 / ch 79 / sync 5555 / rxraw 32 75` | completed | 0 | two sync words captured one after the other (2.0 s each): one correlator |
| A019 | Q3 rate | tx_on | `chip cc2500 / preset nrf250k / ch 79 / sync aaaa / rxraw 32 75 / chip cc2500 / preset nrf250k / ch 79 / sync 5555 / rxraw 32 75` | completed | 0 | two sync words captured one after the other (2.0 s each): one correlator |
| A020 | Q3 rate | tx_on | `chip cc2500 / phy 500000 250000 / ch 79 / sync none / rxraw 61 75` | completed | 0 | carrier-sense capture (2 bursts, 2 without the sync): bursts weaker than the chip's carrier-sense threshold are not captured |
| A021 | Q3 rate | tx_on | `chip cc2500 / phy 125000 62500 / ch 79 / sync aaaa / rxraw 32 75 / chip cc2500 / phy 125000 62500 / ch 79 / sync 5555 / rxraw 32 75` | completed | 0 | two sync words captured one after the other (2.0 s each): one correlator |
| A022 | Q3 rate | tx_on | `chip cc2500 / phy 31250 15625 / ch 79 / sync aaaa / rxraw 32 75 / chip cc2500 / phy 31250 15625 / ch 79 / sync 5555 / rxraw 32 75` | completed | 0 | two sync words captured one after the other (2.0 s each): one correlator |
| A023 | Q3 rate | tx_on | `chip cc2500 / phy 50000 25000 / ch 79 / sync aaaa / rxraw 32 75 / chip cc2500 / phy 50000 25000 / ch 79 / sync 5555 / rxraw 32 75` | completed | 0 | two sync words captured one after the other (2.0 s each): one correlator |
| A024 | Q3 rate | tx_on | `chip cc2500 / preset nrf250k / ch 79 / sync none / rxraw 61 75` | completed | 0 | carrier-sense capture (0 bursts, 0 without the sync): bursts weaker than the chip's carrier-sense threshold are not captured |
| A025 | Q3 rate | tx_on | `chip cc2500 / phy 125000 62500 / ch 79 / sync none / rxraw 61 75` | completed | 0 | carrier-sense capture (0 bursts, 0 without the sync): bursts weaker than the chip's carrier-sense threshold are not captured |
| A026 | Q3 rate | tx_on | `chip cc2500 / phy 50000 25000 / ch 79 / sync none / rxraw 61 75` | completed | 0 | carrier-sense capture (0 bursts, 0 without the sync): bursts weaker than the chip's carrier-sense threshold are not captured |
| A027 | Q2 airtime | tx_on | `chip cc2500 / phy 500000 250000 812000 / ch 34 / rssitrace 3000 70 30` | completed | 641 |  |
| A028 | Q3 rate | tx_on | `` | refused | 0 | instrument limit: the nRF24L01 needs a sync of at least 24 bits; a 16-bit preamble capture at 2000000 bit/s is not possible on this module |
| A029 | Q3 rate | tx_on | `` | refused | 0 | instrument limit: the nRF24L01 needs a sync of at least 24 bits; a 8-bit preamble capture at 2000000 bit/s is not possible on this module |
| A030 | Q3 rate | tx_on | `` | refused | 0 | instrument limit: the nRF24L01 needs a sync of at least 24 bits; a 16-bit preamble capture at 1000000 bit/s is not possible on this module |
| A031 | Q3 rate | tx_on | `` | refused | 0 | instrument limit: the nRF24L01 needs a sync of at least 24 bits; a 8-bit preamble capture at 1000000 bit/s is not possible on this module |
| A032 | Q3 rate | tx_on | `chip cc2500 / phy 500000 250000 / ch 34 / sync aaaa / rxraw 32 75 / chip cc2500 / phy 500000 250000 / ch 34 / sync 5555 / rxraw 32 75` | completed | 1 | two sync words captured one after the other (2.0 s each): one correlator |
| A033 | Q3 rate | tx_on | `chip cc2500 / phy 125000 62500 / ch 34 / sync aaaa / rxraw 32 75 / chip cc2500 / phy 125000 62500 / ch 34 / sync 5555 / rxraw 32 75` | completed | 1 | two sync words captured one after the other (2.0 s each): one correlator |
| A034 | Q3 rate | tx_on | `chip cc2500 / preset nrf250k / ch 34 / sync aaaa / rxraw 32 75 / chip cc2500 / preset nrf250k / ch 34 / sync 5555 / rxraw 32 75` | completed | 0 | two sync words captured one after the other (2.0 s each): one correlator |
| A035 | Q3 rate | tx_on | `chip cc2500 / phy 31250 15625 / ch 34 / sync aaaa / rxraw 32 75 / chip cc2500 / phy 31250 15625 / ch 34 / sync 5555 / rxraw 32 75` | completed | 0 | two sync words captured one after the other (2.0 s each): one correlator |
| A036 | Q3 rate | tx_on | `chip cc2500 / phy 50000 25000 / ch 34 / sync aaaa / rxraw 32 75 / chip cc2500 / phy 50000 25000 / ch 34 / sync 5555 / rxraw 32 75` | completed | 0 | two sync words captured one after the other (2.0 s each): one correlator |
| A037 | Q3 rate | tx_on | `chip cc2500 / phy 500000 250000 / ch 34 / sync none / rxraw 61 75` | completed | 232 | carrier-sense capture (613 bursts, 381 without the sync): bursts weaker than the chip's carrier-sense threshold are not captured |
| A038 | Q3 rate | tx_on | `chip cc2500 / phy 125000 62500 / ch 34 / sync none / rxraw 61 75` | completed | 39 | carrier-sense capture (76 bursts, 37 without the sync): bursts weaker than the chip's carrier-sense threshold are not captured |
| A039 | Q3 rate | tx_on | `chip cc2500 / preset nrf250k / ch 34 / sync none / rxraw 61 75` | completed | 95 | carrier-sense capture (188 bursts, 93 without the sync): bursts weaker than the chip's carrier-sense threshold are not captured |
| A040 | Q3 rate | tx_on | `chip cc2500 / phy 31250 15625 / ch 34 / sync none / rxraw 61 75` | completed | 0 | carrier-sense capture (1 bursts, 1 without the sync): bursts weaker than the chip's carrier-sense threshold are not captured |
| A041 | Q2 airtime | tx_on | `chip cc2500 / phy 500000 250000 812000 / ch 8 / rssitrace 3000 70 30` | completed | 1096 |  |
| A042 | Q3 rate | tx_on | `chip cc2500 / phy 125000 62500 / ch 8 / sync aaaa / rxraw 32 75 / chip cc2500 / phy 125000 62500 / ch 8 / sync 5555 / rxraw 32 75` | completed | 0 | two sync words captured one after the other (2.0 s each): one correlator |
| A043 | Q3 rate | tx_on | `chip cc2500 / preset nrf250k / ch 8 / sync aaaa / rxraw 32 75 / chip cc2500 / preset nrf250k / ch 8 / sync 5555 / rxraw 32 75` | completed | 1 | two sync words captured one after the other (2.0 s each): one correlator |
| A044 | Q3 rate | tx_on | `chip cc2500 / phy 50000 25000 / ch 8 / sync aaaa / rxraw 32 75 / chip cc2500 / phy 50000 25000 / ch 8 / sync 5555 / rxraw 32 75` | completed | 0 | two sync words captured one after the other (2.0 s each): one correlator |
| A045 | Q3 rate | tx_on | `chip cc2500 / phy 500000 250000 / ch 8 / sync aaaa / rxraw 32 75 / chip cc2500 / phy 500000 250000 / ch 8 / sync 5555 / rxraw 32 75` | completed | 0 | two sync words captured one after the other (2.0 s each): one correlator |
| A046 | Q3 rate | tx_on | `chip cc2500 / phy 31250 15625 / ch 8 / sync aaaa / rxraw 32 75 / chip cc2500 / phy 31250 15625 / ch 8 / sync 5555 / rxraw 32 75` | completed | 0 | two sync words captured one after the other (2.0 s each): one correlator |
| A047 | Q3 rate | tx_on | `chip cc2500 / phy 125000 62500 / ch 8 / sync none / rxraw 61 75` | completed | 19 | carrier-sense capture (24 bursts, 5 without the sync): bursts weaker than the chip's carrier-sense threshold are not captured |
| A048 | Q3 rate | tx_on | `chip cc2500 / preset nrf250k / ch 8 / sync none / rxraw 61 75` | completed | 190 | carrier-sense capture (352 bursts, 162 without the sync): bursts weaker than the chip's carrier-sense threshold are not captured |
| A049 | Q3 rate | tx_on | `chip cc2500 / phy 50000 25000 / ch 8 / sync none / rxraw 61 75` | completed | 18 | carrier-sense capture (31 bursts, 13 without the sync): bursts weaker than the chip's carrier-sense threshold are not captured |
| A050 | Q3 rate | tx_on | `` | refused | 0 | instrument limit: the nRF24L01 needs a sync of at least 24 bits; a 16-bit preamble capture at 1000000 bit/s is not possible on this module |
| A051 | Q3 rate | tx_on | `` | refused | 0 | instrument limit: the nRF24L01 needs a sync of at least 24 bits; a 8-bit preamble capture at 1000000 bit/s is not possible on this module |
| A052 | Q3 rate | tx_on | `chip cc2500 / phy 500000 250000 / ch 8 / sync none / rxraw 61 75` | completed | 236 | carrier-sense capture (517 bursts, 281 without the sync): bursts weaker than the chip's carrier-sense threshold are not captured |
| A053 | Q3 rate | tx_on | `` | refused | 0 | instrument limit: the nRF24L01 needs a sync of at least 24 bits; a 16-bit preamble capture at 2000000 bit/s is not possible on this module |
| A054 | Q3 rate | tx_on | `chip cc2500 / phy 31250 15625 / ch 8 / sync none / rxraw 61 75` | completed | 0 | carrier-sense capture (0 bursts, 0 without the sync): bursts weaker than the chip's carrier-sense threshold are not captured |
| A055 | Q3 rate | tx_on | `` | refused | 0 | instrument limit: the nRF24L01 needs a sync of at least 24 bits; a 8-bit preamble capture at 2000000 bit/s is not possible on this module |
| A056 | X1 chip-family preamble | tx_on | `chip nrf24 / preset nrf1m / ch 79 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A057 | X1 chip-family preamble | tx_on | `chip nrf24 / preset nrf1m / ch 34 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A058 | X1 chip-family preamble | tx_on | `chip nrf24 / preset nrf1m / ch 8 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A059 | X1 chip-family preamble | tx_on | `chip nrf24 / preset nrf1m / ch 37 / sync 710f55 / rxraw 32 85` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A060 | X1 chip-family preamble | tx_on | `chip cc2500 / preset nrf250k / ch 79 / sync 0f55 / rxraw 32 85` | completed | 3 | the CC2500 correlates the last 16 bits of the 24-bit sync: captures that only share those 16 bits are possible |
| A061 | X1 chip-family preamble | tx_on | `chip cc2500 / preset nrf250k / ch 34 / sync 0f55 / rxraw 32 85` | completed | 2 | the CC2500 correlates the last 16 bits of the 24-bit sync: captures that only share those 16 bits are possible |
| A062 | X1 chip-family preamble | tx_on | `chip cc2500 / preset nrf250k / ch 8 / sync 0f55 / rxraw 32 85` | completed | 4 | the CC2500 correlates the last 16 bits of the 24-bit sync: captures that only share those 16 bits are possible |
| A063 | X1 chip-family preamble | tx_on | `chip cc2500 / preset nrf250k / ch 37 / sync 0f55 / rxraw 32 85` | completed | 1 | the CC2500 correlates the last 16 bits of the 24-bit sync: captures that only share those 16 bits are possible |
| A064 | Q1 energy | link_rest | `chip cc2500 / phy 500000 250000 812000 / chplan 2400000000 1000000 / rssiscan 0 83 150 70` | completed | 85 |  |
| A065 | X3 evidence | link_throttle_half | `chip nrf24 / preset nrf1m / ch 39 / sync 710f55 / rxraw 32 75` | completed | 2 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A066 | X3 evidence | link_throttle_full | `chip nrf24 / preset nrf1m / ch 39 / sync 710f55 / rxraw 32 75` | completed | 1 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A067 | X3 evidence | link_elevator_left | `chip nrf24 / preset nrf1m / ch 39 / sync 710f55 / rxraw 32 75` | completed | 22 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A068 | X3 evidence | link_elevator_right | `chip nrf24 / preset nrf1m / ch 39 / sync 710f55 / rxraw 32 75` | completed | 10 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A069 | X3 evidence | link_rudder_left | `chip nrf24 / preset nrf1m / ch 39 / sync 710f55 / rxraw 32 75` | completed | 2 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A070 | X3 evidence | link_rudder_right | `chip nrf24 / preset nrf1m / ch 39 / sync 710f55 / rxraw 32 75` | completed | 1 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A071 | X3 evidence | link_aileron_left | `chip nrf24 / preset nrf1m / ch 39 / sync 710f55 / rxraw 32 75` | completed | 1 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A072 | X3 evidence | link_aileron_right | `chip nrf24 / preset nrf1m / ch 39 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A073 | X3 evidence | link_switch3_p1 | `chip nrf24 / preset nrf1m / ch 39 / sync 710f55 / rxraw 32 75` | completed | 104 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A074 | X3 evidence | link_switch3_p2 | `chip nrf24 / preset nrf1m / ch 39 / sync 710f55 / rxraw 32 75` | completed | 82 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A075 | X3 evidence | link_switch3_p3 | `chip nrf24 / preset nrf1m / ch 39 / sync 710f55 / rxraw 32 75` | completed | 69 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A076 | X3 evidence | link_shoulder_press | `chip nrf24 / preset nrf1m / ch 39 / sync 710f55 / rxraw 32 75` | completed | 2 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A077 | X3 evidence | link_shoulderlong_hold | `chip nrf24 / preset nrf1m / ch 39 / sync 710f55 / rxraw 32 75` | completed | 23 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A078 | X3 evidence | link_trimthr_away | `chip nrf24 / preset nrf1m / ch 39 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A079 | X3 evidence | link_trimthr_back | `chip nrf24 / preset nrf1m / ch 39 / sync 710f55 / rxraw 32 75` | completed | 1 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A080 | X3 evidence | link_trimele_away | `chip nrf24 / preset nrf1m / ch 39 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A081 | X3 evidence | link_trimele_back | `chip nrf24 / preset nrf1m / ch 39 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A082 | X3 evidence | link_trimrud_away | `chip nrf24 / preset nrf1m / ch 39 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A083 | X3 evidence | link_trimrud_back | `chip nrf24 / preset nrf1m / ch 39 / sync 710f55 / rxraw 32 75` | completed | 0 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A084 | X3 evidence | link_trimail_away | `chip nrf24 / preset nrf1m / ch 39 / sync 710f55 / rxraw 32 75` | completed | 6 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A085 | X3 evidence | link_trimail_back | `chip nrf24 / preset nrf1m / ch 39 / sync 710f55 / rxraw 32 75` | completed | 1 | no level reading on the nRF24L01 (rpd=1: above about -64 dBm) |
| A086 | Q1 energy | final_off | `chip cc2500 / phy 500000 250000 812000 / chplan 2400000000 1000000 / rssiscan 0 83 150 70` | completed | 85 |  |
