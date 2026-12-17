# MultiProtocol runtime traversal audit (upstream master 85810ab2 + PR #1231 head 7c1116f9, read-only)

Rank notation: channels sorted ascending get ranks 1..4; a cycle is written from rank 1. Cycles that are rotations are identical; reversal is not. The frozen mapping only ever outputs two undirected cycles: {1324, 1423} (interleaved, the two directions) and {1234, 1432} (sorted, the two directions). The third undirected 4-cycle {1243, 1342} is never output.

## 1. SGF22 (sub protocols F22, F22S, J20, CX10, T28) - master

Source: `Multiprotocol/SGF22_nrf24l01.ino` at 85810ab2.

| Item | Code fact | Consequence |
|---|---|---|
| Frequency membership | `SGF22_initialize_txid()`: `val = ((id2<<8)|id3) - (id2 > 0xFF-id3)`, `val %= 5`, row `hop[val]`; rows `{a, a+30/31, a+15, a+45/46}` for a = 12,15,18,21,24 | identity-derived membership. Algebraically `val == (uint8_t)(id2+id3) % 5` (256 = 1 mod 5; the carry correction is exactly the 8-bit wrap), as stated in PR #1231's comment |
| Index progression | `XN297_Hopping(packet_sent & 0x03)` once per dwell; `packet_sent++`; wrap `if(packet_sent > 0x7B) packet_sent = 0` | array index 0->1->2->3 ascending; wrap period 0x7C = 124 = 31 x 4, so no phase slip at wrap |
| Start phase | `SGF22_init`: `packet_sent = packet_count = 0x26` | first flight dwell uses array index 2 |
| Sequence byte | `if((packet_sent & 3) == 2) packet_count = packet_sent`; `packet[1] = packet_count` | value constant over 4 dwells, +4 when entering array index 2; always = 2 mod 4 (0x26, 0x2A, ...). Prior work reports the stock counter changes at a different hop position (e.g. "increments on entering 68" for 2A DE); not re-verified here |
| Repeats / dwell | DATA1 send, DATA2 and DATA3 `XN297_ReSendPayload()`, 1550 us apart; RX window; return `SGF22_PACKET_PERIOD - 3*1550` | 3 identical packets per channel, 11,950 us per channel, 47.8 ms cycle, for all sub protocols including CX10 |
| Traversal produced | row r = (a, a+30/31, a+15, a+45/46) in array order | rank cycle **1324 for every identity and every row** (e.g. row 0: 12->42->27->57) |
| CX10 | `FORCE_SGF22_CX10_ORIGINAL_ID` (enabled): `rx_tx_addr[3]&1` picks 4C D7 + `{55,66,71,60}` or 50 E1 + `{59,75,70,65}` | 4C D7 traversal rank cycle 1342 (undirected class {1243,1342}); 50 E1 traversal 1432 |
| Address-derived channel math | none beyond the row | no permutation is computed from the identity |

### Comparison with independently established stock order

| Product / identity | Stock order (this study) | MP traversal | Compatibility class |
|---|---|---|---|
| SG F22 1F 61 (sel 0) | 21->52->36->68 = 1324 (68 by exclusion) | 1324 | exact factory cycle match (same membership, same direction). Phase/sequence alignment not re-verified |
| SG F22 2A DE (sel 0) | 1324 (inference) | 1324 | match on inferred order |
| KF700 J20 00 0B (sel 3) | 15->61->30->45 = 1423 | 1324 (15->45->30->61) | same membership, **different traversal** (exact reverse direction of the same undirected cycle) |
| FMS T28 0D B6 (sel 3) | 12->57->27->42 = 1423 | 1324 | same membership, **different traversal** (reverse direction); stock slot 12.13 ms vs MP 11.95 ms |
| CX-10 red 4C D7 (sel 3) | 55->71->60->66 = 1423 | 55->66->71->60 = 1342 | same membership, **different undirected cycle**; **different timing** (stock 3 x 4.16 ms per 12.8 ms slot; MP 3 x 1.55 ms per 11.95 ms) |
| CX-10 red 50 E1 (sel 1) | unknown (only the contributor array) | 1432 | unresolved |
| ParkTen F22S 29 B4 | unknown (membership only) | 1324 | unresolved |
| Any MP-generated identity | n/a | 1324 | identity-dependent mismatch **if** the frozen hypothesis is right: MP's fixed 1324 equals the predicted stock cycle only for S&3 = 0 (about 1/4 of identities) |

### Historical runtime

* 31a9f686 (2024-02-15): single fixed array `{0x15,0x34,0x24,0x44}` = 21,52,36,68, comment "Original dump=>21,52,36,68" - order taken from one stock TX (1F 61).
* rdba2k prototypes (#944 att. 14275169 and 14299990): `XN297_Hopping(hopping_frequency_no); hopping_frequency_no++; %= RF_NUM_CHANNELS`, same array; 14299990 adds `hop = packet_count & 0x03; // there could be an offset (0,1,2,3)`.
* 5f9ac82e (2024-02-19) and rdba2k 14324125: 5-row table; every row written in the 1F 61 interleave. Membership for the other rows came from the fixed-channel option scan (#944 c1950959772); chronology for those rows was never observed.
* f1171051 -> 9d383432 (2024-03/04): row formula corrected (`&0x7F` quick fix, then carry correction). Order unchanged.
* d004eb03/35f28476 (2025-07): CX10 arrays copied from the contributor's dump summaries; MP timing not adapted to the stock 4.16 ms spacing.
* 1fa5452c/9354abe5 (2026-08): T28 added with the table order.
* No upstream commit ever changed traversal direction or computed a permutation.

## 2. SGF22/F35 - PR #1231 only (user's own work; not modified)

`F35_initialize_identity()`: address `{0x55, id0, 0x00, id2, crc8}`, row `SGF22_set_hops(id0, id2)` = `(uint8_t)(id0+id2) % 5`; flight hop `hopping_frequency[(packet_count >> 1) & 3]` (2 packets per channel), i.e. table order 1324. Stock: TX1 08 00 92 row 4 = 1234, TX2 08 00 B1 row 0 = 1432. Both differ from the PR traversal; functional acceptance only (user bench/flight reports; prior retain-one work).

## 3. Instrument audit - XN297Dump AUTO phase 3 (source of most "Channel order" claims upstream)

Code: `XN297Dump_nrf24l01.ino` case 3 (introduced 86778c59, 2020-01-12; unchanged in substance through 91199e14).

1. For each target channel the tool waits for a packet on the reference channel (even `packet_count`), switches to the target, and records the time to the first target packet (odd `packet_count`); the printed "Channel order" sorts targets by the **minimum** recorded time.
2. `packet_count` is reset only when it exceeds 24, not when the scan moves to the next target. If a target block ends by timeout with an odd count, the first packet of the next block, received on the **reference** channel, is booked as the target's arrival and produces a spurious short time. Because the summary uses the minimum, one such sample reorders the summary.
3. The first sample of every block can start from a later packet of the reference dwell and is short by one or two intra-dwell intervals.
4. Channels below the packet-count cutoff are dropped from phase 3 (SG F22 68, J20 61 untimed). Pascal noted a related limitation in #655 c5291919397.

Worked case, #542 CX-10 4C D7: block 55->60 has 9 samples (count 18 then one more reference packet before timeout = 19, odd); block 55->66 then books a reference packet at 2,636 us, followed by 38,065 and 38,044 us; after count 25 the block ends with exactly 3 samples, and block 55->71 starts at 0 with 9 samples, all as the mechanism predicts. The printed summary "55, 66 (2636), 71, 60" is the artifact. PR #1122 commit 5289eff6 hard-coded `{55,66,71,60}`, i.e. the corrupted summary, and it is still in master. The robust per-target medians give 71 = 1 slot, 60 = 2 slots, 66 = 3 slots: 55->71->60->66.

Consequence: XN297Dump "Channel order" summaries cannot be taken as chronology without checking the per-sample lists. `scripts/xn297dump_order_parser.py` reports both.

## 4. Compatibility matrix (summary)

| Class | Members |
|---|---|
| Exact factory cycle match | SGF22/F22 with 1F 61 (and 2A DE on inferred order) |
| Same membership, different traversal | J20 00 0B, T28 0D B6, F35 TX1 and TX2 (PR), CX-10 4C D7 (different undirected cycle) |
| Different timing | CX-10 (1.55 vs 4.16 ms packet spacing; 11.95 vs 12.8 ms slot); T28 and J20 minor (12.13/12.04 vs 11.95 ms) |
| Identity-dependent behaviour | stock side: different cycles per identity (observed for F35 08 00 92 vs 08 00 B1; for T28/J20/CX10 vs SG F22 1F 61). MP side: none (fixed order) |
| Receiver compatibility only from functional testing | every MP-generated identity for F22, F22S, J20, T28, CX10; F35 in PR |
| Outstanding uncertainty | F22S, CX-10 50 E1, SG F22 27 51 / 2B 0C, every MP-generated identity's factory order; sequence-phase alignment |

Binding or flight success is not treated as reproduction of the stock protocol anywhere in this table.
