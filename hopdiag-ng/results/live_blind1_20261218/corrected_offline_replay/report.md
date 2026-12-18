# Corrected engine, offline replay of the frozen live run PASSIVE_LIVE_20261218_152948

Generated 2026-12-18 15:58:27 by hdng-passive/1. Receive-only.

Replay of the acceptance corpus `20261218_live_blind1` (recorded acquisitions; requests the recordings cannot answer are listed as corpus gaps).

## Discovered link

| Item | Value | Label |
|---|---|---|
| bit_rate | `250000` | MEASURED |
| sync_word | `"e7e7e7e7"` | DERIVED |
| coding | `{"fec": "rate-1/2 K=3 conv + 4x4 interleave + PN9", "pn9_bit_reversed": true, "coded_bytes": 30, "plaintext_bytes": 15, "outer_check": "crc16_0x1021 big-endian, effective init 0x130F"}` | DERIVED |
| fields | `{"throttle": [1, 5, 12]}` | INFERRED |
| channel 50 | transmitter alone (bind) | MEASURED |
| channel 52 | link (operational) | MEASURED |
| identity_relations | `[]` | DERIVED (one pairing) |

## Findings

| Finding | Label | Statement | Evidence |
|---|---|---|---|
| energy_tx_on | MEASURED | energy that appears in phase tx_on: channels [50, 65, 56] (survey 150 ms, -70 dBm) | A001, A002 |
| airtime_ch50 | MEASURED | ch 50 bursts: [1241.6, 72.0, 1323.0] us (largest classes); repetition 5319.7 | A003 |
| rate | MEASURED | 250000 bit/s: 137 of 138 captures share a 256-bit constant run | A006 |
| sync | DERIVED | constant run cdcfcfcfcf338fd5e07bef5a99056c3b1293fb022d951bfb3bfe6c28ee09ff3b; derived 32-bit sync 373f3f3f (self-period 32 bits) | A006 |
| sync_reanchored | DERIVED | sync re-anchored to the 32 bits before the block: e7e7e7e7 (was 373f3f3f); rotations also present in the header: ['cfcfcfcf'] | A015 |
| framing | DERIVED | rate-1/2 K=3 conv + 4x4 interleave + PN9 (bit-reversed), 30 coded / 15 plaintext bytes, crc16_0x1021 big, effective init 0x130F; 3 distinct frames valid, P<=1.8e-06 | A017 |
| link_channel | MEASURED | bound link frames decode on ch 52 (76 valid) | A015 |
| frames_tx_on | DERIVED | tx_on on ch 50: 162 valid frames, 1 distinct (pre-specified (configuration validated on another family)); types ['20:15'] | A010 |
| frames_startup | UNRESOLVED | startup on ch 50: 0 valid frames, 0 distinct (pre-specified (configuration validated on another family)); types [] | A011 |
| timing | UNRESOLVED | too few decoded frames for a period | A036 |
| sync_shift_artifact | MEASURED | sync cfcfcfcf selects the same frames as e7e7e7e7, 1 bit(s) later (3 of 3 decoded frames): configured words inside a repeated byte are alignment-equivalent | A031 |
| receiver_emission | UNRESOLVED | receiver-alone phase not answered (no capture of it: corpus gaps / instrument errors on [50, 52, 51, 49, 48, 53, 47, 54, 55]) | A039, A040, A041, A042, A043, A044, A045, A046, A047 |
| identities | MEASURED | 3-byte identity candidates {'link@0': '20f617', 'link@1': 'f617b1', 'link@2': '17b179', 'link@3': 'b17904', 'link@4': '790480', 'link@5': '048080', 'link@10': '206070', 'tx_on@0': '205e1a', 'tx_on@1': '5e1afd', 'tx_on@2': '1afd28', 'tx_on@3': 'fd2834', 'tx_on@7': '4d51ed', 'tx_on@8': '51eded', 'tx_on@10': 'eded4b'}; shared []; relations none | A015, A010 |
| link_identity | MEASURED | link frame leading bytes 20f617b179 | A015 |
| energy_link_rest | MEASURED | energy that appears in phase link_rest: channels [52, 72, 37, 59] (survey 300 ms, -45 dBm) | A013, A014 |
| framing_link | UNRESOLVED | no validated check in link: the dominant family (3 of 545 captures) decodes cleanly but holds too few distinct frames to validate a check: needs content variation | A015 |
| framing_tx_on | UNRESOLVED | no validated check in tx_on: the dominant family (162 of 162 captures) decodes cleanly but holds too few distinct frames to validate a check: needs content variation | A010 |
| membership_link_rest | MEASURED | frames of the link on [52]; roles {}; nothing on [] | A019 |

## Interpretations (INFERRED, not measured)

- frames sent before binding carry channel-range bytes [40, 52, 55, 77, 81] (bytes 4..8) including the link channel 52; the run's ends may include identity bytes in range (boundary not determined from one identity)
- bytes following each control: {'throttle': [1, 5, 12]}; bytes changing with several controls (checks / mixes): []; ['throttle'] contrasted with rest only (one position answered)

## Instrument model and limitations

- largest raw capture accepted: 64 bytes
- capture re-arm: 200 us ASSUMED; upper bound from data: 1843 us
- sync cfcfcfcf = e7e7e7e7 shifted 1 bit(s)
- clock: UNRESOLVED: one instrument, no time reference; a period measured here and on another instrument differ by the two clocks' ppm offsets
- 27 requests not answerable (corpus gaps / refusals), e.g.: 24 recorded frames too short for 32 bytes after this sync (recording window); 276 recorded frames: the requested sync is not inside the recorded window (window starts inside the pattern); a shorter sync can be answered; no recorded energy survey in phase rx_only; no recorded raw capture at 250000 bit/s on ch 11 in phase link_rest; no recorded raw capture at 250000 bit/s on ch 24 in phase link_rest

## Benchmark: audit numbers

```
{
 "sync_candidates_32": [
  {
   "start_bit": 0,
   "hex": "cdcfcfcf",
   "unique": true,
   "self_period": 30
  },
  {
   "start_bit": 1,
   "hex": "9b9f9f9f",
   "unique": true,
   "self_period": 31
  },
  {
   "start_bit": 2,
   "hex": "373f3f3f",
   "unique": true,
   "self_period": 32
  },
  {
   "start_bit": 3,
   "hex": "6e7e7e7e",
   "unique": true,
   "self_period": 31
  },
  {
   "start_bit": 4,
   "hex": "dcfcfcfc",
   "unique": true,
   "self_period": 32
  },
  {
   "start_bit": 5,
   "hex": "b9f9f9f9",
   "unique": true,
   "self_period": 31
  },
  {
   "start_bit": 6,
   "hex": "73f3f3f3",
   "unique": true,
   "self_period": 29
  },
  {
   "start_bit": 7,
   "hex": "e7e7e7e7",
   "unique": true,
   "self_period": 8
  },
  {
   "start_bit": 8,
   "hex": "cfcfcfcf",
   "unique": true,
   "self_period": 8
  },
  {
   "start_bit": 9,
   "hex": "9f9f9f9e",
   "unique": true,
   "self_period": 30
  },
  {
   "start_bit": 10,
   "hex": "3f3f3f3c",
   "unique": true,
   "self_period": 30
  },
  {
   "start_bit": 11,
   "hex": "7e7e7e79",
   "unique": true,
   "self_period": 30
  }
 ],
 "trailing_test": {
  "64": {
   "const_bits": 26,
   "fast_accepted": 1,
   "fast_configs": 15936,
   "fast_s": 5.3,
   "exh_accepted": [
    [
     5,
     30,
     "0x130F"
    ]
   ],
   "exh_configs": 111840,
   "exh_s": 17.2
  },
  "40": {
   "const_bits": 26,
   "fast_accepted": 1,
   "fast_configs": 9216,
   "fast_s": 2.5,
   "exh_accepted": [
    [
     5,
     30,
     "0x130F"
    ]
   ],
   "exh_configs": 39456,
   "exh_s": 4.8
  },
  "32": {
   "const_bits": 26,
   "fast_accepted": 1,
   "fast_configs": 6976,
   "fast_s": 1.2,
   "exh_accepted": [
    [
     5,
     30,
     "0x130F"
    ]
   ],
   "exh_configs": 23520,
   "exh_s": 2.2
  }
 }
}
```

## Decision trail

| # | Question | Phase | Choice | Reason |
|---|---|---|---|---|
| 1 | Q2 airtime | tx_on | trace ch 50 | next candidate: quiet when off, most added busy time |
| 2 | Q3 rate | tx_on | pre16 at 125k | expected information 0.4878 bits, P(positive) 0.2377 |
| 3 | Q3 rate | tx_on | pre16 at 250k | expected information 0.4838 bits, P(positive) 0.2336 |
| 4 | Q3 rate | tx_on | pre8 at 250k | expected information 0.5693 bits, P(positive) 0.2682 |
| 5 | Q3 rate | tx_on | pre16 at 50k | expected information 0.0783 bits, P(positive) 0.038 |
| 6 | Q3 rate | tx_on | pre16 at 500k | expected information 0.0466 bits, P(positive) 0.0303 |
| 7 | Q3 rate | tx_on | pre16 at 31k | expected information 0.0427 bits, P(positive) 0.0293 |
| 8 | Q5 length | tx_on | 64 bytes | burst class 1242 us = 38 bytes at this rate (lower bound: trace threshold); framing captures take 2x, 32..64 bytes |
| 9 | Q7 variation | tx_on | capture the bind on ch 50, armed before the receiver is powered | identical frames cannot validate a check; the bind changes the content; a bind can complete in under a second, so the capture runs before and during the operator action |
| 10 | Q1 energy | link_rest | close-range survey | on/off contrast unclear at -70 dBm (top: ['72:+24dB', '9:+13dB', '52:+35dB']): Wi-Fi and other users dominate; a closer device and a -45 dBm threshold separate it |
| 11 | Q1 energy | link_rest | restore normal distance | close range was only for the energy survey: demodulation captures are taken at the normal distance (level changes between captures would otherwise be confounded with the link) |
| 12 | Q7 variation | link_rest | link capture on ch 52 | strongest energy of the bound link (new channel preferred) |
| 13 | Q6 framing | link_rest | isolate the dominant family (3 of 545 captures) | the capture set is a mixture (sync false matches or other emitters): framing is searched on a structural family, not on the mixture |
| 14 | Q7 variation | link_rest | sweep throttle during a capture | frames at rest are identical: a control moved continuously during the capture gives many distinct frames for check validation |
| 15 | Q6 framing | link_rest | isolate the dominant family (73 of 1041 captures) | the capture set is a mixture (sync false matches or other emitters): framing is searched on a structural family, not on the mixture |
| 16 | Q6 framing | link_rest | pooled validation | distinct frames of 3 acquisitions taken after the same sync, family-isolated |
| 17 | Q6 framing | link_rest | header capture on ch 52 | the block is known; a capture after the preamble-type sync shows every header bit before it (what the check covers, best sync) |
| 18 | Q6 membership | link_rest | derived configuration on [52, 72, 37, 59, 66, 46, 24, 11, 40, 55, 77, 81] | which energy candidates and advertised channels [40, 52, 55, 77, 81] carry the same frames, and whether they are hop channels or copies |
| 19 | Q4 sync | link_rest | test rotated sync cfcfcfcf | the derived word repeats inside the constant run with a 1-bit rotation: two configured words could select the same frames at different alignments |
| 20 | Q10 timing | link_rest | capture 31 bytes on ch 52 | shortest capture holding the whole block (instrument model): least busy time, best chance to see a second frame inside a dwell |
| 21 | Q11 emitters | link_rest | receiver-alone phase, search from ch [50, 52] | standing question: does the receiver transmit? (no hint yet; start at the link's channels) |
| 22 | Q1 energy | rx_only | close-range survey | on/off contrast unclear at -70 dBm (top: []): Wi-Fi and other users dominate; a closer device and a -45 dBm threshold separate it |
| 23 | Q1 energy | rx_only | restore normal distance | close range was only for the energy survey: demodulation captures are taken at the normal distance (level changes between captures would otherwise be confounded with the link) |
| 24 | Q1 energy | rx_only | no new energy in phase rx_only | surveys gave no candidate |

## Acquisitions

| Id | Question | Phase | Setup | Outcome | Lines | Note |
|---|---|---|---|---|---|---|
| A001 | Q1 energy | tx_off | `preset nrf1m / chplan 2400000000 1000000 / rssiscan 0 83 150 70` | completed | 85 |  |
| A002 | Q1 energy | tx_on | `preset nrf1m / chplan 2400000000 1000000 / rssiscan 0 83 150 70` | completed | 85 |  |
| A003 | Q2 airtime | tx_on | `preset nrf1m / ch 50 / rssitrace 3000 70 30` | completed | 291 |  |
| A004 | Q3 rate | tx_on | `preset nrf1m / phy 125000 62500 89 / ch 50 / sync aaaa 5555 / rxraw 32 75` | completed | 0 |  |
| A005 | Q3 rate | tx_on | `preset nrf250k / ch 50 / sync aaaa 5555 / rxraw 32 75` | corpus_gap | 0 | 24 recorded frames too short for 32 bytes after this sync (recording window); 276 recorded frames: the requested sync is not inside the recorded window (window starts inside the pattern); a shorter sync can be answered |
| A006 | Q3 rate | tx_on | `preset nrf250k / ch 50 / sync aa 55 / rxraw 32 75` | completed | 138 | 1 recorded frames too short for 32 bytes after this sync (recording window) |
| A007 | Q3 rate | tx_on | `preset nrf1m / phy 50000 25000 89 / ch 50 / sync aaaa 5555 / rxraw 32 75` | completed | 0 |  |
| A008 | Q3 rate | tx_on | `preset nrf1m / phy 500000 250000 89 / ch 50 / sync aaaa 5555 / rxraw 32 75` | completed | 0 |  |
| A009 | Q3 rate | tx_on | `preset nrf1m / phy 31250 15625 89 / ch 50 / sync aaaa 5555 / rxraw 32 75` | completed | 0 |  |
| A010 | Q6 framing | tx_on | `preset nrf250k / ch 50 / sync 373f3f3f / rxraw 64 75` | completed | 162 | 3 recorded frames too short for 64 bytes after this sync (recording window) |
| A011 | Q7 variation | startup | `preset nrf250k / ch 50 / sync 373f3f3f / rxraw 64 75` | completed | 0 |  |
| A012 | Q1 energy | link_rest | `preset nrf1m / chplan 2400000000 1000000 / rssiscan 0 83 150 70` | completed | 85 |  |
| A013 | Q1 energy | tx_off | `preset nrf1m / chplan 2400000000 1000000 / rssiscan 0 83 300 45` | completed | 85 |  |
| A014 | Q1 energy | link_rest | `preset nrf1m / chplan 2400000000 1000000 / rssiscan 0 83 300 45` | completed | 85 |  |
| A015 | Q6 framing | link_rest | `preset nrf250k / ch 52 / sync 373f3f3f / rxraw 64 75` | completed | 545 |  |
| A016 | Q7 variation | link_throttle_sweep | `preset nrf250k / ch 52 / sync 373f3f3f / rxraw 64 75` | corpus_gap | 0 | no recorded raw capture at 250000 bit/s on ch 52 in phase link_throttle_sweep |
| A017 | Q7 variation | link_throttle_half | `preset nrf250k / ch 52 / sync 373f3f3f / rxraw 64 75` | completed | 496 |  |
| A018 | Q6 framing | link_rest | `preset nrf250k / ch 52 / sync aa 55 / rxraw 42 75` | completed | 346 | 155 recorded frames too short for 42 bytes after this sync (recording window) |
| A019 | Q6 membership | link_rest | `preset nrf250k / ch 52 / sync e7e7e7e7 / rxraw 32 75` | completed | 265 |  |
| A020 | Q6 membership | link_rest | `preset nrf250k / ch 72 / sync e7e7e7e7 / rxraw 32 75` | corpus_gap | 0 | no recorded raw capture at 250000 bit/s on ch 72 in phase link_rest |
| A021 | Q6 membership | link_rest | `preset nrf250k / ch 37 / sync e7e7e7e7 / rxraw 32 75` | corpus_gap | 0 | no recorded raw capture at 250000 bit/s on ch 37 in phase link_rest |
| A022 | Q6 membership | link_rest | `preset nrf250k / ch 59 / sync e7e7e7e7 / rxraw 32 75` | corpus_gap | 0 | no recorded raw capture at 250000 bit/s on ch 59 in phase link_rest |
| A023 | Q6 membership | link_rest | `preset nrf250k / ch 66 / sync e7e7e7e7 / rxraw 32 75` | corpus_gap | 0 | no recorded raw capture at 250000 bit/s on ch 66 in phase link_rest |
| A024 | Q6 membership | link_rest | `preset nrf250k / ch 46 / sync e7e7e7e7 / rxraw 32 75` | corpus_gap | 0 | no recorded raw capture at 250000 bit/s on ch 46 in phase link_rest |
| A025 | Q6 membership | link_rest | `preset nrf250k / ch 24 / sync e7e7e7e7 / rxraw 32 75` | corpus_gap | 0 | no recorded raw capture at 250000 bit/s on ch 24 in phase link_rest |
| A026 | Q6 membership | link_rest | `preset nrf250k / ch 11 / sync e7e7e7e7 / rxraw 32 75` | corpus_gap | 0 | no recorded raw capture at 250000 bit/s on ch 11 in phase link_rest |
| A027 | Q6 membership | link_rest | `preset nrf250k / ch 40 / sync e7e7e7e7 / rxraw 32 75` | corpus_gap | 0 | no recorded raw capture at 250000 bit/s on ch 40 in phase link_rest |
| A028 | Q6 membership | link_rest | `preset nrf250k / ch 55 / sync e7e7e7e7 / rxraw 32 75` | corpus_gap | 0 | no recorded raw capture at 250000 bit/s on ch 55 in phase link_rest |
| A029 | Q6 membership | link_rest | `preset nrf250k / ch 77 / sync e7e7e7e7 / rxraw 32 75` | corpus_gap | 0 | no recorded raw capture at 250000 bit/s on ch 77 in phase link_rest |
| A030 | Q6 membership | link_rest | `preset nrf250k / ch 81 / sync e7e7e7e7 / rxraw 32 75` | corpus_gap | 0 | no recorded raw capture at 250000 bit/s on ch 81 in phase link_rest |
| A031 | Q4 sync | link_rest | `preset nrf250k / ch 52 / sync cfcfcfcf / rxraw 32 75` | completed | 393 |  |
| A032 | Q9 fields | link_throttle_half | `preset nrf250k / ch 52 / sync e7e7e7e7 / rxraw 32 75` | completed | 496 |  |
| A033 | Q9 fields | link_throttle_full | `preset nrf250k / ch 52 / sync e7e7e7e7 / rxraw 32 75` | corpus_gap | 0 | no recorded raw capture at 250000 bit/s on ch 52 in phase link_throttle_full |
| A034 | Q9 fields | link_steering_left | `preset nrf250k / ch 52 / sync e7e7e7e7 / rxraw 32 75` | corpus_gap | 0 | no recorded raw capture at 250000 bit/s on ch 52 in phase link_steering_left |
| A035 | Q9 fields | link_steering_right | `preset nrf250k / ch 52 / sync e7e7e7e7 / rxraw 32 75` | corpus_gap | 0 | no recorded raw capture at 250000 bit/s on ch 52 in phase link_steering_right |
| A036 | Q10 timing | link_rest | `preset nrf250k / ch 52 / sync e7e7e7e7 / rxraw 31 75` | completed | 545 |  |
| A037 | Q1 energy | rx_only | `preset nrf1m / chplan 2400000000 1000000 / rssiscan 0 83 150 70` | corpus_gap | 0 | no recorded energy survey in phase rx_only |
| A038 | Q1 energy | rx_only | `preset nrf1m / chplan 2400000000 1000000 / rssiscan 0 83 300 45` | corpus_gap | 0 | no recorded energy survey in phase rx_only |
| A039 | Q11 emitters | rx_only | `preset nrf250k / ch 50 / sync e7e7e7e7 / rxraw 32 75` | corpus_gap | 0 | no recorded raw capture at 250000 bit/s on ch 50 in phase rx_only |
| A040 | Q11 emitters | rx_only | `preset nrf250k / ch 52 / sync e7e7e7e7 / rxraw 32 75` | corpus_gap | 0 | no recorded raw capture at 250000 bit/s on ch 52 in phase rx_only |
| A041 | Q11 emitters | rx_only | `preset nrf250k / ch 51 / sync e7e7e7e7 / rxraw 32 75` | corpus_gap | 0 | no recorded raw capture at 250000 bit/s on ch 51 in phase rx_only |
| A042 | Q11 emitters | rx_only | `preset nrf250k / ch 49 / sync e7e7e7e7 / rxraw 32 75` | corpus_gap | 0 | no recorded raw capture at 250000 bit/s on ch 49 in phase rx_only |
| A043 | Q11 emitters | rx_only | `preset nrf250k / ch 48 / sync e7e7e7e7 / rxraw 32 75` | corpus_gap | 0 | no recorded raw capture at 250000 bit/s on ch 48 in phase rx_only |
| A044 | Q11 emitters | rx_only | `preset nrf250k / ch 53 / sync e7e7e7e7 / rxraw 32 75` | corpus_gap | 0 | no recorded raw capture at 250000 bit/s on ch 53 in phase rx_only |
| A045 | Q11 emitters | rx_only | `preset nrf250k / ch 47 / sync e7e7e7e7 / rxraw 32 75` | corpus_gap | 0 | no recorded raw capture at 250000 bit/s on ch 47 in phase rx_only |
| A046 | Q11 emitters | rx_only | `preset nrf250k / ch 54 / sync e7e7e7e7 / rxraw 32 75` | corpus_gap | 0 | no recorded raw capture at 250000 bit/s on ch 54 in phase rx_only |
| A047 | Q11 emitters | rx_only | `preset nrf250k / ch 55 / sync e7e7e7e7 / rxraw 32 75` | corpus_gap | 0 | no recorded raw capture at 250000 bit/s on ch 55 in phase rx_only |
