# HOPDIAG-NG passive discovery report

Generated 2026-12-18 15:37:11 by hdng-passive/1. Receive-only.

## Discovered link

| Item | Value | Label |
|---|---|---|
| bit_rate | `250000` | MEASURED |
| channel 50 | transmitter alone (bind) | MEASURED |

## Findings

| Finding | Label | Statement | Evidence |
|---|---|---|---|
| energy_tx_on | MEASURED | energy that appears in phase tx_on: channels [50, 65, 56] (survey 150 ms, -70 dBm) | A001, A002 |
| airtime_ch50 | MEASURED | ch 50 bursts: [1241.6, 72.0, 1323.0] us (largest classes); repetition 5319.7 | A003 |
| rate | MEASURED | 250000 bit/s: 137 of 138 captures share a 256-bit constant run | A010 |
| sync | DERIVED | constant run cdcfcfcfcf338fd5e07bef5a99056c3b1293fb022d951bfb3bfe6c28ee09ff3b; derived 32-bit sync 373f3f3f (self-period 32 bits) | A010 |
| energy_link_rest | MEASURED | energy that appears in phase link_rest: channels [52, 72, 37, 59] (survey 300 ms, -45 dBm) | A020, A021 |
| framing_link | UNRESOLVED | no validated check in link (400 distinct frames; no clean decode) | A022 |
| framing_link_varied | UNRESOLVED | no validated check in link_varied (400 distinct frames; no clean decode) | A023 |
| framing_tx_on | UNRESOLVED | no validated check in tx_on (163 distinct frames; decodes cleanly but frames are identical: needs content variation) | A017 |

## Instrument model and limitations

- largest raw capture accepted: 64 bytes
- capture re-arm: 200 us ASSUMED; upper bound from data: 1509 us
- clock: UNRESOLVED: one instrument, no time reference; a period measured here and on another instrument differ by the two clocks' ppm offsets

## Decision trail

| # | Question | Phase | Choice | Reason |
|---|---|---|---|---|
| 1 | Q2 airtime | tx_on | trace ch 50 | next candidate: quiet when off, most added busy time |
| 2 | Q3 rate | tx_on | pre16 at 125k | expected information 0.4878 bits, P(positive) 0.2377 |
| 3 | Q3 rate | tx_on | pre16 at 250k | expected information 0.4838 bits, P(positive) 0.2336 |
| 4 | Q3 rate | tx_on | pre16 at 50k | expected information 0.4762 bits, P(positive) 0.226 |
| 5 | Q3 rate | tx_on | pre16 at 500k | expected information 0.398 bits, P(positive) 0.1658 |
| 6 | Q3 rate | tx_on | pre16 at 31k | expected information 0.4112 bits, P(positive) 0.1743 |
| 7 | Q3 rate | tx_on | pre8 at 125k | expected information 0.4266 bits, P(positive) 0.1738 |
| 8 | Q3 rate | tx_on | pre8 at 250k | expected information 0.3965 bits, P(positive) 0.1589 |
| 9 | Q3 rate | tx_on | pre8 at 50k | expected information 0.0792 bits, P(positive) 0.0484 |
| 10 | Q3 rate | tx_on | pre16 at 1M | expected information 0.0485 bits, P(positive) 0.0307 |
| 11 | Q3 rate | tx_on | pre8 at 500k | expected information 0.0472 bits, P(positive) 0.0406 |
| 12 | Q3 rate | tx_on | pre8 at 31k | expected information 0.0432 bits, P(positive) 0.0396 |
| 13 | Q3 rate | tx_on | pre8 at 2M | coverage sweep (planner below its information threshold) |
| 14 | Q3 rate | tx_on | pre8 at 1M | coverage sweep (planner below its information threshold) |
| 15 | Q5 length | tx_on | 64 bytes | burst class 1242 us = 38 bytes at this rate (lower bound: trace threshold); framing captures take 2x, 32..64 bytes |
| 16 | Q7 variation | startup | capture the bind on ch 50 | identical frames cannot validate a check; the bind changes the content |
| 17 | Q1 energy | link_rest | close-range survey | on/off contrast unclear at -70 dBm (top: ['72:+24dB', '9:+13dB', '52:+35dB']): Wi-Fi and other users dominate; a closer device and a -45 dBm threshold separate it |
| 18 | Q7 variation | link_rest | link capture on ch 52 | strongest energy of the bound link (new channel preferred) |
| 19 | Q7 variation | link_rest | move throttle during a capture | link frames at rest decode cleanly but are identical: a moving control changes the content so a check can be validated |

## Acquisitions

| Id | Question | Phase | Setup | Outcome | Lines | Note |
|---|---|---|---|---|---|---|
| A001 | Q1 energy | tx_off | `preset nrf1m / chplan 2400000000 1000000 / rssiscan 0 83 150 70` | completed | 85 |  |
| A002 | Q1 energy | tx_on | `preset nrf1m / chplan 2400000000 1000000 / rssiscan 0 83 150 70` | completed | 85 |  |
| A003 | Q2 airtime | tx_on | `preset nrf1m / ch 50 / rssitrace 3000 70 30` | completed | 291 |  |
| A004 | Q3 rate | tx_on | `preset nrf1m / phy 125000 62500 89 / ch 50 / sync aaaa 5555 / rxraw 32 75` | completed | 0 |  |
| A005 | Q3 rate | tx_on | `preset nrf250k / ch 50 / sync aaaa 5555 / rxraw 32 75` | completed | 0 |  |
| A006 | Q3 rate | tx_on | `preset nrf1m / phy 50000 25000 89 / ch 50 / sync aaaa 5555 / rxraw 32 75` | completed | 0 |  |
| A007 | Q3 rate | tx_on | `preset nrf1m / phy 500000 250000 89 / ch 50 / sync aaaa 5555 / rxraw 32 75` | completed | 0 |  |
| A008 | Q3 rate | tx_on | `preset nrf1m / phy 31250 15625 89 / ch 50 / sync aaaa 5555 / rxraw 32 75` | completed | 0 |  |
| A009 | Q3 rate | tx_on | `preset nrf1m / phy 125000 62500 89 / ch 50 / sync aa 55 / rxraw 32 75` | completed | 0 |  |
| A010 | Q3 rate | tx_on | `preset nrf250k / ch 50 / sync aa 55 / rxraw 32 75` | completed | 138 |  |
| A011 | Q3 rate | tx_on | `preset nrf1m / phy 50000 25000 89 / ch 50 / sync aa 55 / rxraw 32 75` | completed | 1 |  |
| A012 | Q3 rate | tx_on | `preset nrf1m / ch 50 / sync aaaa 5555 / rxraw 32 75` | completed | 2 |  |
| A013 | Q3 rate | tx_on | `preset nrf1m / phy 500000 250000 89 / ch 50 / sync aa 55 / rxraw 32 75` | completed | 0 |  |
| A014 | Q3 rate | tx_on | `preset nrf1m / phy 31250 15625 89 / ch 50 / sync aa 55 / rxraw 32 75` | completed | 0 |  |
| A015 | Q3 rate | tx_on | `preset nrf2m / ch 50 / sync aa 55 / rxraw 32 75` | completed | 113 |  |
| A016 | Q3 rate | tx_on | `preset nrf1m / ch 50 / sync aa 55 / rxraw 32 75` | completed | 28 |  |
| A017 | Q6 framing | tx_on | `preset nrf250k / ch 50 / sync 373f3f3f / rxraw 64 75` | completed | 163 |  |
| A018 | Q7 variation | startup | `preset nrf250k / ch 50 / sync 373f3f3f / rxraw 64 75` | completed | 0 |  |
| A019 | Q1 energy | link_rest | `preset nrf1m / chplan 2400000000 1000000 / rssiscan 0 83 150 70` | completed | 85 |  |
| A020 | Q1 energy | tx_off | `preset nrf1m / chplan 2400000000 1000000 / rssiscan 0 83 300 45` | completed | 85 |  |
| A021 | Q1 energy | link_rest | `preset nrf1m / chplan 2400000000 1000000 / rssiscan 0 83 300 45` | completed | 85 |  |
| A022 | Q6 framing | link_rest | `preset nrf250k / ch 52 / sync 373f3f3f / rxraw 64 75` | completed | 798 |  |
| A023 | Q7 variation | link_throttle_half | `preset nrf250k / ch 52 / sync 373f3f3f / rxraw 64 75` | completed | 742 |  |
