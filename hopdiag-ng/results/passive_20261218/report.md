# HOPDIAG-NG passive discovery: acceptance replay of the 2026-12-18 captures

Generated 2026-12-18 15:20:16 by hdng-passive/1. Receive-only.

Replay of the acceptance corpus `20261218` (recorded acquisitions; requests the recordings cannot answer are listed as corpus gaps).

## Discovered link

| Item | Value | Label |
|---|---|---|
| bit_rate | `250000` | MEASURED |
| address_before_block | `"E6E7E7E7E7"` | DERIVED |
| sync_word | `"e7e7e7e7"` | DERIVED |
| coding | `{"fec": "rate-1/2 K=3 conv + 4x4 interleave + PN9", "pn9_bit_reversed": true, "coded_bytes": 30, "plaintext_bytes": 15, "outer_check": "crc16_0x1021 big-endian, effective init 0x130F"}` | DERIVED |
| inner_check | `{"crc": "crc16_0x8005_reflected", "hi": 1, "lo": 12, "cover": [5, 12], "init": "0xFFFF"}` | DERIVED |
| fields | `{"throttle": [5], "steering": [8]}` | MEASURED |
| channel 50 | transmitter alone (bind) | MEASURED |
| channel 51 | receiver alone | MEASURED |
| channel 52 | link (operational) | MEASURED |
| link_period_us | `4998.7` | MEASURED (instrument clock) |
| receiver_windows | `{"period_us": 109606.5, "silent_us": 38771}` | MEASURED |
| identity_relations | `[{"relation": "bytewise sum mod 256", "a": "receiver@3", "b": "startup@2", "c": "link@2", "hex": ["63e1e7", "22e456", "85c53d"]}, {"relation": "bytewise sum mod 256", "a": "receiver@3", "b": "tx_on@2", "c": "link@2", "hex": ["63e1e7", "22e456", "85c53d"]}]` | DERIVED (one pairing) |

## Findings

| Finding | Label | Statement | Evidence |
|---|---|---|---|
| energy_tx_on | MEASURED | energy that appears in phase tx_on: channels [50, 39, 58, 66] (survey 300 ms, -45 dBm) | A003, A004 |
| airtime_ch50 | MEASURED | ch 50 bursts: [895.2, 43.1, 797.5] us (largest classes); repetition 995.1 | A005 |
| rate | MEASURED | 250000 bit/s: 139 of 140 captures share a 256-bit constant run | A008 |
| sync | DERIVED | constant run cdcfcfcfcf338fd5e091e37c366daf2b1293fb022d951bfb3bfe6c28ee09ff97; derived 32-bit sync 373f3f3f (self-period 32 bits) | A008 |
| sync_reanchored | DERIVED | sync re-anchored to the 32 bits before the block: e7e7e7e7 (was 373f3f3f); rotations also present in the header: ['cfcfcfcf'] | A037 |
| framing | DERIVED | rate-1/2 K=3 conv + 4x4 interleave + PN9 (bit-reversed), 30 coded / 15 plaintext bytes, crc16_0x1021 big, effective init 0x130F; 33 distinct frames valid, P<=5.9e-151 | A036 |
| check_coverage | DERIVED | the outer check covers the 5 header bytes E6E7E7E7E7 before the block with standard init 0xFFFF (= effective init 0x130F) | A037 |
| inner_check | DERIVED | embedded check: crc16_0x8005_reflected over plaintext bytes 5..11, init 0xFFFF, stored at bytes 1 (hi) and 12 (lo); consistent on 32 distinct frames | A031 |
| link_channel | MEASURED | bound link frames decode on ch 52 (914 valid) | A031 |
| frames_tx_on | DERIVED | tx_on on ch 50: 139 valid frames, 1 distinct (pre-specified (configuration validated on another family)); types ['20:15'] | A021 |
| frames_startup | DERIVED | startup on ch 50: 625 valid frames, 3 distinct (pre-specified (configuration validated on another family)); types ['20:15'] | A025 |
| startup_rare_frames | MEASURED | start-up/bind frames not seen with the transmitter alone: {'207222e45634374d5163e1e7ae21f6': 437, '20cade63e1e7d30000000000003ea0': 2} | A025 |
| fields | MEASURED | bytes following each control: {'throttle': [5], 'steering': [8]}; bytes changing with several controls (checks / mixes): [1, 12] | A051, A053, A054, A055 |
| timing | MEASURED | ch 52: period 4998.7 +- 1.4 us (instrument clock), 1.00 decoded frames per dwell; capture busy 992 us | A056 |
| duplicates | UNRESOLVED | no second frame observed inside a dwell with 31-byte captures: either none is sent, or it falls within capture busy 992 us + re-arm (ASSUMED 200 us, unmeasured) | A056 |
| sync_shift_artifact | MEASURED | sync cfcfcfcf selects the same frames as e7e7e7e7, 1 bit(s) later (371 of 371 decoded frames): configured words inside a repeated byte are alignment-equivalent | A049 |
| receiver_emission | MEASURED | the receiver alone transmits on ch 51 (286 valid frames, -31.0 dBm, frame interval 6363 us; P(chance) <= 1.5e-05): 20cade63e1e7d30000000000003ea0; found at search step 3 | A064 |
| receiver_windows | MEASURED | the receiver transmits in windows: every 109.607 ms (R 0.993), silent 38.8 ms (6.09 frame intervals) between windows | A064 |
| offchannel_copies | MEASURED | the same frames also arrive on ch [50, 52] ([-31.0, -31.0] dB): off-channel copies of one emission (reception gated by a periodic process of 102.320 ms that the primary does not show; reception gated by a periodic process of 102.655 ms that the primary does not show), not further emitters; mechanism UNRESOLVED; nothing on [53, 49]; not answered [] | A060, A062 |
| devices_rx_phase | MEASURED | 1 transmitting device(s) in the receiver-alone phase: [('D1', [51], [6363.0])] | A060, A062, A064, A065, A066 |
| identities | DERIVED | 3-byte identity candidates {'link@0': '20f685', 'link@1': 'f685c5', 'link@2': '85c53d', 'link@3': 'c53d02', 'link@4': '3d0280', 'link@5': '028080', 'link@10': '206016', 'tx_on@0': '205e22', 'tx_on@1': '5e22e4', 'tx_on@2': '22e456', 'tx_on@3': 'e45634', 'tx_on@4': '563437', 'tx_on@7': '4d51ed', 'tx_on@8': '51eded', 'tx_on@10': 'eded4b', 'startup@0': '207222', 'startup@1': '7222e4', 'startup@2': '22e456', 'startup@3': 'e45634', 'startup@4': '563437', 'startup@7': '4d5163', 'startup@8': '5163e1', 'startup@9': '63e1e7', 'startup@10': 'e1e7ae', 'receiver@0': '20cade', 'receiver@1': 'cade63', 'receiver@2': 'de63e1', 'receiver@3': '63e1e7', 'receiver@4': 'e1e7d3'}; shared ['63e1e7 in receiver@3+startup@9', '22e456 in startup@2+tx_on@2', 'e45634 in startup@3+tx_on@3', '563437 in startup@4+tx_on@4']; relations ['bytewise sum mod 256: 63e1e7+22e456=85c53d', 'bytewise sum mod 256: 63e1e7+22e456=85c53d', 'bytewise sum mod 256: 22e456+63e1e7=85c53d', 'bytewise sum mod 256: 63e1e7+22e456=85c53d'] | A031, A021, A025, A064 |
| link_identity | MEASURED | link frame leading bytes 20f685c53d | A031 |
| energy_link_rest | MEASURED | energy that appears in phase link_rest: channels [52, 41, 37, 73] (survey 300 ms, -45 dBm) | A003, A027 |
| framing_link | UNRESOLVED | no validated check in link (400 distinct frames; decodes cleanly but frames are identical: needs content variation) | A031 |
| framing_tx_on | UNRESOLVED | no validated check in tx_on (139 distinct frames; decodes cleanly but frames are identical: needs content variation) | A021 |
| membership_link_rest | MEASURED | frames of the link on [52, 55, 77]; roles {52: 'primary', 55: 'off_channel_copy', 77: 'off_channel_copy'}; nothing on [81] | A038, A044, A046, A048 |

## Interpretations (INFERRED, not measured)

- frames sent before binding carry the channel numbers [52, 55, 77, 81] (bytes 5..8), including the link channel 52
- the emitter of this family is silent 38.8 ms of every 109.607 ms window period; the silence may be time spent receiving (listening) or on another channel -- not observed directly

## Instrument model and limitations

- largest raw capture accepted: 42 bytes
- capture re-arm: 200 us ASSUMED; upper bound from data: 1680 us
- off-channel response -1 ch: -31 dB (n=1), mechanism UNRESOLVED (instrument selectivity or emitter spectrum; needs a second instrument or a known signal generator)
- off-channel response +1 ch: -31 dB (n=1), mechanism UNRESOLVED (instrument selectivity or emitter spectrum; needs a second instrument or a known signal generator)
- sync cfcfcfcf = e7e7e7e7 shifted 1 bit(s)
- capture window: 54 bytes needed, 38 available (A021)
- capture window: 54 bytes needed, 38 available (A025)
- capture window: 54 bytes needed, 38 available (A031)
- capture window: 54 bytes needed, 32 available (A036)
- clock: UNRESOLVED: one instrument, no time reference; a period measured here and on another instrument differ by the two clocks' ppm offsets
- 36 requests not answerable (corpus gaps / refusals), e.g.: 1 recorded frames: the requested sync is not inside the recorded window (window starts inside the pattern); a shorter sync can be answered; 2154 recorded frames too short for 54 bytes after this sync (recording window); 5194 recorded frames: the requested sync is not inside the recorded window (window starts inside the pattern); a shorter sync can be answered; 278 recorded frames too short for 46 

## Against the manual investigation

Tally: {'REPRODUCED': 12, 'PARTIAL': 2}. Engine effort: {'acquisitions': 66, 'instrument_seconds': 380.2, 'operator_actions': 14, 'corpus_gaps': 36, 'wall_s': 26.9}.

| Manual finding | Verdict | Detail | Engine had it after | Manual |
|---|---|---|---|---|
| M01_energy_channel | REPRODUCED | top channel 50 | 4 acq / 75.6 s | 2026-12-18T15:40:03Z |
| M02_rate | REPRODUCED | rate 250000 | 18 acq / 130.6 s | 2026-12-18T15:49:43Z |
| M03_address | REPRODUCED | covered e6e7e7e7e7 | 37 acq / 260.4 s | 2026-12-18T16:20:53Z |
| M04_sync_shift_artifact | REPRODUCED | cfcfcfcf vs e7e7e7e7, 1 bit | 49 acq / 286.4 s | 2026-12-18T16:21:08Z |
| M05_operational_channel | REPRODUCED | ch 52 | 37 acq / 260.4 s | 2026-12-18T16:11:16Z |
| M06_fec | REPRODUCED | 30 B, PN9 rev True, 0x1021, init 0x130F, coverage True | 36 acq / 256.4 s | offline (Grok 7523828, reproduced independently by HOPDIAG-NG fec_search) |
| M07_fields | REPRODUCED | assigned {'throttle': [5], 'steering': [8]} | 55 acq / 310.4 s | 2026-12-18T16:41:53Z |
| M08_period | REPRODUCED | period 4998.7 us | 56 acq / 318.4 s | offline (Grok b3fd560; V0 4999.7 +- 0.9 us) |
| M09_startup_frames | REPRODUCED | 2 start-up-only frame type(s) | 37 acq / 260.4 s | offline (FEC search with diversity-aware evidence selection) |
| M10_rx_beacon | REPRODUCED | ch 51, id True, interval 6363.0 us | 66 acq / 380.2 s | 2026-12-18T18:59:28Z |
| M11_offchannel_copies | PARTIAL | copies [50, 52], silent [49, 53] (manual: copies [48, 50, 52], silent [49, 53]) | 66 acq / 380.2 s | 2026-12-18T19:00:31Z |
| M12_capture_length | PARTIAL | shortest block-holding capture 31 bytes chosen; duplicate observability stated as UNRESOLVED (the 1312 us spacing is not known to the engine, so the 40-byte claim is not evaluated) | 56 acq / 318.4 s | offline (HOPDIAG-NG verify_ota, commit 84c11f6) |
| M13_ids | REPRODUCED | 4 relation(s) | 66 acq / 380.2 s | offline (Grok b802bcb/b3fd560) |
| M14_inner_check | REPRODUCED | crc16_0x8005_reflected hi 1 lo 12, standard form {'cover': [5, 12], 'init': '0xFFFF'} | 37 acq / 260.4 s | offline (Grok b3fd560) |

## Benchmark: CH51 blind replay

```
{
 "runs": [
  {
   "seed_mode": "evidence",
   "ch51_channel_step": 3,
   "ch51_first_acquisition": "A064",
   "acquisitions_before_ch51": 63,
   "instrument_s_before_ch51": 371.2,
   "reason": "frames ['20cade63e1e7'] were decoded >= 15 dB below the transmitter with identities of no transmitter family (possible second device)",
   "search": [
    [
     50,
     "corpus_gap"
    ],
    [
     50,
     "completed"
    ],
    [
     52,
     "corpus_gap"
    ],
    [
     52,
     "completed"
    ],
    [
     51,
     "corpus_gap"
    ],
    [
     51,
     "completed"
    ],
    [
     53,
     "completed"
    ],
    [
     49,
     "completed"
    ]
   ]
  },
  {
   "seed_mode": "link_only",
   "ch51_channel_step": 3,
   "ch51_first_acquisition": "A063",
   "acquisitions_before_ch51": 62,
   "instrument_s_before_ch51": 368.2,
   "reason": "standing question: does the receiver transmit? (no hint yet; start at the link's channels)",
   "search": [
    [
     52,
     "corpus_gap"
    ],
    [
     52,
     "completed"
    ],
    [
     53,
     "completed"
    ],
    [
     51,
     "corpus_gap"
    ],
    [
     51,
     "completed"
    ],
    [
     50,
     "corpus_gap"
    ],
    [
     50,
     "completed"
    ],
    [
     49,
     "completed"
    ]
   ]
  },
  {
   "seed_mode": "table",
   "ch51_channel_step": 6,
   "ch51_first_acquisition": "A066",
   "acquisitions_before_ch51": 65,
   "instrument_s_before_ch51": 377.2,
   "reason": "standing question: does the receiver transmit? (no hint yet; start at the link's channels)",
   "search": [
    [
     52,
     "corpus_gap"
    ],
    [
     52,
     "completed"
    ],
    [
     55,
     "corpus_gap"
    ],
    [
     77,
     "corpus_gap"
    ],
    [
     81,
     "corpus_gap"
    ],
    [
     53,
     "completed"
    ],
    [
     51,
     "corpus_gap"
    ],
    [
     51,
     "completed"
    ],
    [
     50,
     "corpus_gap"
    ],
    [
     50,
     "completed"
    ],
    [
     49,
     "completed"
    ]
   ]
  }
 ],
 "manual_path": {
  "summary": "operator swept ch 48..53 (sync cfcfcfcf, 40-byte captures) with the receiver alone at 18:58:40-19:00:31Z after the fresh-bind and hop-channel analyses; ch 51 was the 4th channel captured (3 h 25 min after the manual session started at 15:34:01Z). The receiver's frames were already present, weak, in the 15:58Z start-up capture",
  "channel_step": 4,
  "elapsed_from_session_start_h": 3.41
 },
 "limits": [
  "the replay answers only configurations the operator recorded: a planner choice outside ch 48..53 in the receiver-alone phase would be a corpus gap, so the benchmark confirms choices inside the recorded set and their order, not a search the operator never ran",
  "the receiver-alone energy survey was never recorded (corpus gap): an energy-first search cannot be evaluated here",
  "the 32-bit sync was answered with its last 24 bits (the recordings used the one-bit-shifted word); a live run would use the full word"
 ]
}
```

## Benchmark: Channel-confidence corpus (Grok 4eb1dee, 41 observations)

```
{
 "raw_observations": 16,
 "feature_observations": 25,
 "agree": 39,
 "unresolved": 2,
 "contradicted": [],
 "derived": {
  "ch51_superframe_us": 109663.8,
  "ch51_silence_us": 38765,
  "copy_gating_periods_us": [
   102397.2,
   102393.3,
   102410.7,
   102382.6
  ],
  "superframe_ok": true,
  "silence_ok": true,
  "gating_ok": true
 },
 "not_agreeing": [
  {
   "observation": "cum_seg08_ch81",
   "basis": "RAW",
   "grok": "gated_off_channel_bleedthrough",
   "hdng": "unresolved",
   "verdict": "unresolved",
   "why": "10 raw captures, none valid: content cannot be attributed",
   "derived_gating_period_us": null
  },
  {
   "observation": "cum_seg12_ch55",
   "basis": "FEATURE",
   "grok": "gated_off_channel_bleedthrough",
   "hdng": "unresolved",
   "verdict": "unresolved",
   "why": "level -8.0 dB: comparable level needs timing evidence (raw arrivals)",
   "derived_gating_period_us": null
  }
 ]
}
```

## Benchmark: Held-out synthetic emitter scenarios (100 draws each)

```
{
 "gated_copy": 1.0,
 "ungated_copy": 1.0,
 "hopping": 0.98,
 "intermittent": 1.0,
 "overlap_two": 1.0,
 "overlap_one": 1.0,
 "hop_plus_copies": 0.96,
 "role_confusion": {
  "hop_channel -> hop_channel": 895,
  "hop_channel -> off_channel_copy": 1,
  "hop_channel -> primary": 1,
  "hop_channel -> unresolved": 7,
  "off_channel_copy -> off_channel_copy": 700,
  "primary -> primary": 500
 }
}
```

## Benchmark: Unseen simulated transmitters (live code path, emulated bench)

```
[
 {
  "world": "gfsk250k",
  "fails": 0,
  "truth": {
   "rate": 250000,
   "channels": [
    6,
    9,
    15,
    25,
    31,
    38,
    44,
    48,
    52,
    61,
    70,
    77
   ],
   "crc": "crc16 poly 0x8005 init 0xFFFF over length+payload"
  },
  "found": {
   "rate": "250000 bit/s: 466 of 2405 captures share a 39-bit constant run",
   "framing": "uncoded frame, crc16_0x8005 (pn9) init 0xFFFF over 88 bits; 30 of 30 distinct frames close, P<=7.8e-140; sync re-anchored to the 32 bits before the checked region: 9b3c5e21 (was 6cf17887)",
   "membership": "frames of the link on [9, 25, 31, 38, 44, 48, 52, 61, 70, 77]; roles {48: 'hop_channel', 31: 'hop_channel', 38: 'hop_channel', 44: 'hop_channel', 61: 'hop_channel', 70: 'hop_channel', 25: 'hop_channel', 77: 'hop_channel', 52: 'hop_channel', 9: 'hop_channel'}; nothing on []",
   "timing": "ch 48: period 108000.0 +- 0.1 us (instrument clock), 1.00 decoded frames per dwell; capture busy 448 us",
   "receiver": "no frames of the link's framing with the receiver alone on [1, 25, 48, 26, 24, 27, 23, 28, 22, 49, 47, 50, 46, 51]"
  },
  "effort": {
   "acquisitions": 40,
   "instrument_seconds": 244.2,
   "operator_actions": 7,
   "corpus_gaps": 0,
   "wall_s": 123.7
  }
 },
 {
  "world": "esb2m",
  "fails": 0,
  "truth": {
   "rate": 2000000,
   "channels": [
    17,
    29,
    42,
    66
   ],
   "crc": "crc16 ccitt init 0xFFFF over address+PCF+payload (ESB, 9-bit PCF)"
  },
  "found": {
   "rate": "2000000 bit/s: 5017 of 6717 captures share a 47-bit constant run",
   "framing": "uncoded frame, crc16_0x1021 (plain) init 0xFFFF over 129 bits starting +0 bits from the preamble end; 30 of 30 distinct frames close, P<=9.3e-140; the checked region starts right after the preamble, so captures keep the preamble sync aa/55 (was f65883e0)",
   "membership": "frames of the link on [17, 29, 42, 66]; roles {29: 'hop_channel', 42: 'hop_channel', 66: 'hop_channel', 17: 'hop_channel'}; nothing on []",
   "timing": "ch 42: period 20000.0 +- 0.0 us (instrument clock), 2.00 decoded frames per dwell; capture busy 84 us",
   "receiver": "no frames of the link's framing with the receiver alone on [12, 15, 29, 42, 30, 28, 31, 27, 32, 26, 43, 41, 44, 40]"
  },
  "effort": {
   "acquisitions": 41,
   "instrument_seconds": 199.8,
   "operator_actions": 7,
   "corpus_gaps": 0,
   "wall_s": 154.4
  }
 }
]
```

## Decision trail

| # | Question | Phase | Choice | Reason |
|---|---|---|---|---|
| 1 | Q1 energy | tx_on | close-range survey | on/off contrast unclear at -70 dBm (top: ['11:+7dB', '29:+7dB', '25:+7dB']): Wi-Fi and other users dominate; a closer device and a -45 dBm threshold separate it |
| 2 | Q2 airtime | tx_on | trace ch 50 | next candidate: quiet when off, most added busy time |
| 3 | Q3 rate | tx_on | pre16 at 250k | expected information 0.4204 bits, P(positive) 0.1806 |
| 4 | Q3 rate | tx_on | pre16 at 125k | expected information 0.4182 bits, P(positive) 0.1791 |
| 5 | Q3 rate | tx_on | pre8 at 250k | expected information 0.4888 bits, P(positive) 0.2091 |
| 6 | Q3 rate | tx_on | pre8 at 125k | expected information 0.1067 bits, P(positive) 0.0555 |
| 7 | Q3 rate | tx_on | pre16 at 2M | expected information 0.0718 bits, P(positive) 0.0364 |
| 8 | Q3 rate | tx_on | pre8 at 2M | expected information 0.0789 bits, P(positive) 0.0483 |
| 9 | Q3 rate | tx_on | pre16 at 500k | expected information 0.0575 bits, P(positive) 0.0329 |
| 10 | Q3 rate | tx_on | pre8 at 500k | expected information 0.0629 bits, P(positive) 0.0443 |
| 11 | Q3 rate | tx_on | pre16 at 50k | expected information 0.0415 bits, P(positive) 0.0291 |
| 12 | Q3 rate | tx_on | pre8 at 50k | expected information 0.0452 bits, P(positive) 0.0401 |
| 13 | Q3 rate | tx_on | pre16 at 1M | expected information 0.0332 bits, P(positive) 0.0272 |
| 14 | Q3 rate | tx_on | pre8 at 31k | coverage sweep (planner below its information threshold) |
| 15 | Q3 rate | tx_on | pre8 at 1M | coverage sweep (planner below its information threshold) |
| 16 | Q5 length | tx_on | 54 bytes | burst class 895 us = 27 bytes at this rate (lower bound: trace threshold); framing captures take 2x, 32..64 bytes |
| 17 | Q7 variation | startup | capture the bind on ch 50 | identical frames cannot validate a check; the bind changes the content |
| 18 | Q1 energy | link_rest | close-range survey | on/off contrast unclear at -70 dBm (top: ['52:+33dB', '41:+26dB', '37:+19dB']): Wi-Fi and other users dominate; a closer device and a -45 dBm threshold separate it |
| 19 | Q7 variation | link_rest | link capture on ch 52 | strongest energy of the bound link (new channel preferred) |
| 20 | Q7 variation | link_rest | move throttle during a capture | link frames at rest decode cleanly but are identical: a moving control changes the content so a check can be validated |
| 21 | Q6 framing | link_rest | header capture on ch 52 | the block is known; a capture after the preamble-type sync shows every header bit before it (what the check covers, best sync) |
| 22 | Q6 membership | link_rest | derived configuration on [52, 41, 37, 73, 66, 55, 77, 81] | which energy candidates and advertised channels [52, 55, 77, 81] carry the same frames, and whether they are hop channels or copies |
| 23 | Q4 sync | link_rest | test rotated sync cfcfcfcf | the derived word repeats inside the constant run with a 1-bit rotation: two configured words could select the same frames at different alignments |
| 24 | Q10 timing | link_rest | capture 31 bytes on ch 52 | shortest capture holding the whole block (instrument model): least busy time, best chance to see a second frame inside a dwell |
| 25 | Q11 emitters | link_rest | receiver-alone phase, search from ch [50, 52] | frames ['20cade63e1e7'] were decoded >= 15 dB below the transmitter with identities of no transmitter family (possible second device) |
| 26 | Q1 energy | rx_only | close-range survey | on/off contrast unclear at -70 dBm (top: []): Wi-Fi and other users dominate; a closer device and a -45 dBm threshold separate it |
| 27 | Q1 energy | rx_only | no new energy in phase rx_only | surveys gave no candidate |

## Acquisitions

| Id | Question | Phase | Setup | Outcome | Lines | Note |
|---|---|---|---|---|---|---|
| A001 | Q1 energy | tx_off | `preset nrf1m / chplan 2400000000 1000000 / rssiscan 0 83 150 70` | completed | 84 | channels not in the recording: [83] |
| A002 | Q1 energy | tx_on | `preset nrf1m / chplan 2400000000 1000000 / rssiscan 0 83 150 70` | completed | 84 | channels not in the recording: [83] |
| A003 | Q1 energy | tx_off | `preset nrf1m / chplan 2400000000 1000000 / rssiscan 0 83 300 45` | completed | 84 | channels not in the recording: [83] |
| A004 | Q1 energy | tx_on | `preset nrf1m / chplan 2400000000 1000000 / rssiscan 0 83 300 45` | completed | 84 | channels not in the recording: [83] |
| A005 | Q2 airtime | tx_on | `preset nrf1m / ch 50 / rssitrace 3000 70 30` | completed | 601 |  |
| A006 | Q3 rate | tx_on | `preset nrf250k / ch 50 / sync aaaa 5555 / rxraw 32 75` | corpus_gap | 0 | 4 recorded frames too short for 32 bytes after this sync (recording window); recording threshold -35 dBm is above the requested -75 dBm; 274 recorded frames: the requested sync is not inside the recorded window (window starts inside the pattern); a shorter sync can be answered |
| A007 | Q3 rate | tx_on | `preset nrf1m / phy 125000 62500 89 / ch 50 / sync aaaa 5555 / rxraw 32 75` | corpus_gap | 0 | no recorded raw capture at 125000 bit/s on ch 50 in phase tx_on |
| A008 | Q3 rate | tx_on | `preset nrf250k / ch 50 / sync aa 55 / rxraw 32 75` | completed | 140 | recording threshold -35 dBm is above the requested -75 dBm |
| A009 | Q3 rate | tx_on | `preset nrf1m / phy 125000 62500 89 / ch 50 / sync aa 55 / rxraw 32 75` | corpus_gap | 0 | no recorded raw capture at 125000 bit/s on ch 50 in phase tx_on |
| A010 | Q3 rate | tx_on | `preset nrf2m / ch 50 / sync aaaa 5555 / rxraw 32 75` | corpus_gap | 0 | no recorded raw capture at 2000000 bit/s on ch 50 in phase tx_on |
| A011 | Q3 rate | tx_on | `preset nrf2m / ch 50 / sync aa 55 / rxraw 32 75` | corpus_gap | 0 | no recorded raw capture at 2000000 bit/s on ch 50 in phase tx_on |
| A012 | Q3 rate | tx_on | `preset nrf1m / phy 500000 250000 89 / ch 50 / sync aaaa 5555 / rxraw 32 75` | corpus_gap | 0 | no recorded raw capture at 500000 bit/s on ch 50 in phase tx_on |
| A013 | Q3 rate | tx_on | `preset nrf1m / phy 500000 250000 89 / ch 50 / sync aa 55 / rxraw 32 75` | corpus_gap | 0 | no recorded raw capture at 500000 bit/s on ch 50 in phase tx_on |
| A014 | Q3 rate | tx_on | `preset nrf1m / phy 50000 25000 89 / ch 50 / sync aaaa 5555 / rxraw 32 75` | corpus_gap | 0 | no recorded raw capture at 50000 bit/s on ch 50 in phase tx_on |
| A015 | Q3 rate | tx_on | `preset nrf1m / phy 50000 25000 89 / ch 50 / sync aa 55 / rxraw 32 75` | corpus_gap | 0 | no recorded raw capture at 50000 bit/s on ch 50 in phase tx_on |
| A016 | Q3 rate | tx_on | `preset nrf1m / ch 50 / sync aaaa 5555 / rxraw 32 75` | completed | 4 |  |
| A017 | Q3 rate | tx_on | `preset nrf1m / phy 31250 15625 89 / ch 50 / sync aa 55 / rxraw 32 75` | corpus_gap | 0 | no recorded raw capture at 31250 bit/s on ch 50 in phase tx_on |
| A018 | Q3 rate | tx_on | `preset nrf1m / ch 50 / sync aa 55 / rxraw 32 75` | completed | 14 |  |
| A019 | Q6 framing | tx_on | `preset nrf250k / ch 50 / sync 373f3f3f / rxraw 54 75` | corpus_gap | 0 | 278 recorded frames too short for 54 bytes after this sync (recording window); recording threshold -35 dBm is above the requested -75 dBm |
| A020 | Q6 framing | tx_on | `preset nrf250k / ch 50 / sync 373f3f3f / rxraw 46 75` | corpus_gap | 0 | 278 recorded frames too short for 46 bytes after this sync (recording window); recording threshold -35 dBm is above the requested -75 dBm |
| A021 | Q6 framing | tx_on | `preset nrf250k / ch 50 / sync 373f3f3f / rxraw 38 75` | completed | 139 | 1 recorded frames too short for 38 bytes after this sync (recording window); recording threshold -35 dBm is above the requested -75 dBm |
| A022 | Q7 variation | startup | `preset nrf250k / ch 50 / sync 373f3f3f / rxraw 54 75` | corpus_gap | 0 | 626 recorded frames too short for 54 bytes after this sync (recording window); recording threshold -60 dBm is above the requested -75 dBm; 1 recorded frames: the requested sync is not inside the recorded window (window starts inside the pattern); a shorter sync can be answered |
| A023 | Q7 variation | startup | `preset nrf250k / ch 50 / sync 3f3f3f / rxraw 54 75` | corpus_gap | 0 | 626 recorded frames too short for 54 bytes after this sync (recording window); recording threshold -60 dBm is above the requested -75 dBm; 1 recorded frames: the requested sync is not inside the recorded window (window starts inside the pattern); a shorter sync can be answered |
| A024 | Q7 variation | startup | `preset nrf250k / ch 50 / sync 3f3f3f / rxraw 46 75` | corpus_gap | 0 | 626 recorded frames too short for 46 bytes after this sync (recording window); recording threshold -60 dBm is above the requested -75 dBm; 1 recorded frames: the requested sync is not inside the recorded window (window starts inside the pattern); a shorter sync can be answered |
| A025 | Q7 variation | startup | `preset nrf250k / ch 50 / sync 3f3f3f / rxraw 38 75` | completed | 625 | 1 recorded frames too short for 38 bytes after this sync (recording window); recording threshold -60 dBm is above the requested -75 dBm |
| A026 | Q1 energy | link_rest | `preset nrf1m / chplan 2400000000 1000000 / rssiscan 0 83 150 70` | completed | 84 | channels not in the recording: [83] |
| A027 | Q1 energy | link_rest | `preset nrf1m / chplan 2400000000 1000000 / rssiscan 0 83 300 45` | completed | 84 | channels not in the recording: [83] |
| A028 | Q6 framing | link_rest | `preset nrf250k / ch 52 / sync 373f3f3f / rxraw 54 75` | corpus_gap | 0 | 2154 recorded frames too short for 54 bytes after this sync (recording window); 5194 recorded frames: the requested sync is not inside the recorded window (window starts inside the pattern); a shorter sync can be answered |
| A029 | Q6 framing | link_rest | `preset nrf250k / ch 52 / sync 3f3f3f / rxraw 54 75` | corpus_gap | 0 | 7348 recorded frames too short for 54 bytes after this sync (recording window) |
| A030 | Q6 framing | link_rest | `preset nrf250k / ch 52 / sync 3f3f3f / rxraw 46 75` | corpus_gap | 0 | 7348 recorded frames too short for 46 bytes after this sync (recording window) |
| A031 | Q6 framing | link_rest | `preset nrf250k / ch 52 / sync 3f3f3f / rxraw 38 75` | completed | 550 | 14 recorded frames too short for 38 bytes after this sync (recording window) |
| A032 | Q7 variation | link_throttle_half | `preset nrf250k / ch 52 / sync 373f3f3f / rxraw 54 75` | corpus_gap | 0 | recording threshold -35 dBm is above the requested -75 dBm; 804 recorded frames: the requested sync is not inside the recorded window (window starts inside the pattern); a shorter sync can be answered |
| A033 | Q7 variation | link_throttle_half | `preset nrf250k / ch 52 / sync 3f3f3f / rxraw 54 75` | corpus_gap | 0 | 804 recorded frames too short for 54 bytes after this sync (recording window); recording threshold -35 dBm is above the requested -75 dBm |
| A034 | Q7 variation | link_throttle_half | `preset nrf250k / ch 52 / sync 3f3f3f / rxraw 46 75` | corpus_gap | 0 | 804 recorded frames too short for 46 bytes after this sync (recording window); recording threshold -35 dBm is above the requested -75 dBm |
| A035 | Q7 variation | link_throttle_half | `preset nrf250k / ch 52 / sync 3f3f3f / rxraw 38 75` | corpus_gap | 0 | 804 recorded frames too short for 38 bytes after this sync (recording window); recording threshold -35 dBm is above the requested -75 dBm |
| A036 | Q7 variation | link_throttle_half | `preset nrf250k / ch 52 / sync 3f3f3f / rxraw 32 75` | completed | 416 | recording threshold -35 dBm is above the requested -75 dBm |
| A037 | Q6 framing | link_rest | `preset nrf250k / ch 52 / sync aa 55 / rxraw 42 75` | completed | 752 | 9 recorded frames too short for 42 bytes after this sync (recording window) |
| A038 | Q6 membership | link_rest | `preset nrf250k / ch 52 / sync e7e7e7e7 / rxraw 32 75` | completed | 278 |  |
| A039 | Q6 membership | link_rest | `preset nrf250k / ch 41 / sync e7e7e7e7 / rxraw 32 75` | corpus_gap | 0 | no recorded raw capture at 250000 bit/s on ch 41 in phase link_rest |
| A040 | Q6 membership | link_rest | `preset nrf250k / ch 37 / sync e7e7e7e7 / rxraw 32 75` | corpus_gap | 0 | no recorded raw capture at 250000 bit/s on ch 37 in phase link_rest |
| A041 | Q6 membership | link_rest | `preset nrf250k / ch 73 / sync e7e7e7e7 / rxraw 32 75` | corpus_gap | 0 | no recorded raw capture at 250000 bit/s on ch 73 in phase link_rest |
| A042 | Q6 membership | link_rest | `preset nrf250k / ch 66 / sync e7e7e7e7 / rxraw 32 75` | corpus_gap | 0 | no recorded raw capture at 250000 bit/s on ch 66 in phase link_rest |
| A043 | Q6 membership | link_rest | `preset nrf250k / ch 55 / sync e7e7e7e7 / rxraw 32 75` | corpus_gap | 0 | 41 recorded frames: the requested sync is not inside the recorded window (window starts inside the pattern); a shorter sync can be answered |
| A044 | Q6 membership | link_rest | `preset nrf250k / ch 55 / sync e7e7e7 / rxraw 32 75` | completed | 41 |  |
| A045 | Q6 membership | link_rest | `preset nrf250k / ch 77 / sync e7e7e7e7 / rxraw 32 75` | corpus_gap | 0 | 51 recorded frames: the requested sync is not inside the recorded window (window starts inside the pattern); a shorter sync can be answered |
| A046 | Q6 membership | link_rest | `preset nrf250k / ch 77 / sync e7e7e7 / rxraw 32 75` | completed | 51 |  |
| A047 | Q6 membership | link_rest | `preset nrf250k / ch 81 / sync e7e7e7e7 / rxraw 32 75` | corpus_gap | 0 | 1 recorded frames: the requested sync is not inside the recorded window (window starts inside the pattern); a shorter sync can be answered |
| A048 | Q6 membership | link_rest | `preset nrf250k / ch 81 / sync e7e7e7 / rxraw 32 75` | completed | 1 |  |
| A049 | Q4 sync | link_rest | `preset nrf250k / ch 52 / sync cfcfcfcf / rxraw 32 75` | completed | 401 | 2 recorded frames too short for 32 bytes after this sync (recording window) |
| A050 | Q9 fields | link_throttle_half | `preset nrf250k / ch 52 / sync e7e7e7e7 / rxraw 32 75` | corpus_gap | 0 | recording threshold -35 dBm is above the requested -75 dBm; 804 recorded frames: the requested sync is not inside the recorded window (window starts inside the pattern); a shorter sync can be answered |
| A051 | Q9 fields | link_throttle_half | `preset nrf250k / ch 52 / sync e7e7e7 / rxraw 32 75` | completed | 416 | recording threshold -35 dBm is above the requested -75 dBm |
| A052 | Q9 fields | link_throttle_full | `preset nrf250k / ch 52 / sync e7e7e7e7 / rxraw 32 75` | corpus_gap | 0 | recording threshold -35 dBm is above the requested -75 dBm; 712 recorded frames: the requested sync is not inside the recorded window (window starts inside the pattern); a shorter sync can be answered |
| A053 | Q9 fields | link_throttle_full | `preset nrf250k / ch 52 / sync e7e7e7 / rxraw 32 75` | completed | 329 | recording threshold -35 dBm is above the requested -75 dBm |
| A054 | Q9 fields | link_steering_left | `preset nrf250k / ch 52 / sync e7e7e7e7 / rxraw 32 75` | completed | 711 | recording threshold -35 dBm is above the requested -75 dBm |
| A055 | Q9 fields | link_steering_right | `preset nrf250k / ch 52 / sync e7e7e7e7 / rxraw 32 75` | completed | 641 | recording threshold -35 dBm is above the requested -75 dBm |
| A056 | Q10 timing | link_rest | `preset nrf250k / ch 52 / sync e7e7e7e7 / rxraw 31 75` | completed | 1107 |  |
| A057 | Q1 energy | rx_only | `preset nrf1m / chplan 2400000000 1000000 / rssiscan 0 83 150 70` | corpus_gap | 0 | no recorded energy survey in phase rx_only |
| A058 | Q1 energy | rx_only | `preset nrf1m / chplan 2400000000 1000000 / rssiscan 0 83 300 45` | corpus_gap | 0 | no recorded energy survey in phase rx_only |
| A059 | Q11 emitters | rx_only | `preset nrf250k / ch 50 / sync e7e7e7e7 / rxraw 32 75` | corpus_gap | 0 | 73 recorded frames: the requested sync is not inside the recorded window (window starts inside the pattern); a shorter sync can be answered |
| A060 | Q11 emitters | rx_only | `preset nrf250k / ch 50 / sync e7e7e7 / rxraw 32 75` | completed | 38 |  |
| A061 | Q11 emitters | rx_only | `preset nrf250k / ch 52 / sync e7e7e7e7 / rxraw 32 75` | corpus_gap | 0 | 36 recorded frames: the requested sync is not inside the recorded window (window starts inside the pattern); a shorter sync can be answered |
| A062 | Q11 emitters | rx_only | `preset nrf250k / ch 52 / sync e7e7e7 / rxraw 32 75` | completed | 36 |  |
| A063 | Q11 emitters | rx_only | `preset nrf250k / ch 51 / sync e7e7e7e7 / rxraw 32 75` | corpus_gap | 0 | 286 recorded frames: the requested sync is not inside the recorded window (window starts inside the pattern); a shorter sync can be answered |
| A064 | Q11 emitters | rx_only | `preset nrf250k / ch 51 / sync e7e7e7 / rxraw 32 75` | completed | 286 |  |
| A065 | Q11 emitters | rx_only | `preset nrf250k / ch 53 / sync e7e7e7e7 / rxraw 32 75` | completed | 0 |  |
| A066 | Q11 emitters | rx_only | `preset nrf250k / ch 49 / sync e7e7e7e7 / rxraw 32 75` | completed | 0 |  |
