# Documented receiver tolerance (upstream evidence)

Labels: **DEMONSTRATED** = a contributor reports the receiver responding/flying under the stated condition (functional, bench or flight; no packet-loss measurement). **SPECULATION** = stated as belief or inference without a test. No claim here is a performance or flight-reliability claim.

## A. Tolerance of a non-stock traversal order

| # | Product | Condition | Evidence | Label |
|---|---|---|---|---|
| A1 | SG F22 | MP fixed order 1324 with many MP identities: 00 00..00 05, 01 00, 02 00, 1F 61..1F 63, corner IDs 00 FF, FF FF, FF EE, FF 00, 7F 00, 7F 4C, 7F 7F, 7F 80, 7F 9D, 80 68, 80 7F, 80 80, 80 9D, 00 80/81/B4, 80 00, 81 00, B4 00. Frozen selectors of these IDs: 0 x10, 1 x8, 2 x5, 3 x7 | #944 c1950959772, c1953216958 ("RX_num from 0 to 4, the code works"), c2065683101, c2077726649 ("they all work") | DEMONSTRATED (bind + control); order mismatch only *if* the frozen hypothesis holds |
| A2 | KF700 J20 | MP 1324 vs stock 1423 (reverse direction) | #1018 issue body ("I test flight the code and it is verified"), c2378116504 ("Test flight of all 3 models under SGF22, all work") | DEMONSTRATED (flight report) |
| A3 | FMS T28 | MP 1324 vs stock 1423 | #655 c5293409692 (binds, controls), c5342228301 ("It flew fantastically") | DEMONSTRATED (flight report) |
| A4 | Cheerson CX-10 red | MP 55,66,71,60 (1342, a different undirected cycle from stock 1423) **and** different timing (1.55 ms/11.95 ms vs 4.16 ms/12.8 ms); four identities 4C D7, F7 C2, 2D 19, 44 AC (selectors 3, 1, 2, 0) all work with the same order | #542 c3124756869, c3127162826 ("works flawlessly") | DEMONSTRATED (bench) |
| A5 | ParkTen F22S | MP 1324; stock order unknown | #1004 c2325418285 ("flight tests ... are good") | DEMONSTRATED (acceptance; mismatch unknown) |
| A6 | FLYBear FX922 | binds with SGF22/F22, servos normal; stock unknown | Discussion #1064 | DEMONSTRATED (acceptance; mismatch unknown) |
| A7 | SAYZON F35 | PR #1231 table order vs stock 1234/1432; ASC/DESC/TABLE all accepted | user's prior retain-one work (RC-Protocol-Lab research/f35-retainone-adversarial-20261217) and #1231 c7782704646 | DEMONSTRATED by the user's own experiments (not upstream contributors) |

## B. Fixed-channel transmission

| # | Evidence | Label |
|---|---|---|
| B1 | Pascal's method (#944 c1948052465, repeated c2063380204 and for CX-10 in #542 c3126400872): replace the hop with `XN297_RFChannel(option)` and scan; "at one point in time you should get control of the plane". rdba2k used it to list the rows for many IDs (c1950959772). The SG F22 receiver therefore gives control while the transmitter never hops. | DEMONSTRATED (SG F22, bench) |
| B2 | "I'm pretty sure the plane will work using a single frequency" (#1231 c7814132833, about F35) | SPECULATION |

## C. Dwell, repeat count, timing, gaps

| # | Evidence | Label |
|---|---|---|
| C1 | CX-10 red: MP sends 3 packets 1.55 ms apart per 11.95 ms dwell; stock sends 3 packets 4.16 ms apart per 12.8 ms slot. Works (A4). | DEMONSTRATED |
| C2 | T28/J20 stock slots 12.13/12.04 ms vs MP 11.95 ms; works (A2, A3). | DEMONSTRATED (small difference) |
| C3 | Intermittent "telemetry lost / recovered" with MP on F22S/J20, "especially ... in aerobatics or ... close to the ground" (#1097 c2776887226, c2816281701); improved by a longer RX wait. | observed, cause not established; not attributable to traversal |

## D. Limits of tolerance (things receivers did NOT accept)

| # | Evidence |
|---|---|
| D1 | Sequence start 0x26 -> 0x02: "Not working" / "would not bind" (#944 c1950560587, c1953155620). The bind exchange is sensitive to the sequence value. |
| D2 | TX address C7 95 3C BB A6 instead of A5, or id3 0x62 instead of 0x61 with the old fixed row: not working (#944 c1947704792). |
| D3 | IDs with the wrong row (before the %5 / carry fixes): not working (#944 c2014625027). Membership is strict; order is not. |
| D4 | CX-10 red: DF 0C, 81 2A, 56 EB, 84 AF do not work with 55,66,71,60 (#542 c3124679032). |

## E. Does tolerance explain why the selector was never discovered?

Demonstrated: every SGF22-family implementation upstream transmits one fixed order; for J20, T28 and CX-10 that order differs from the only stock chronology available, and those receivers were reported working. The SG F22 receiver also works on a single fixed channel. Acceptance tests were the only validation method upstream (#944, #542, #655, #1018), and the XN297Dump order summary was taken at face value (CX-10). Together these are sufficient to explain why a per-identity traversal could exist without being noticed: nothing upstream would have failed.

Not demonstrated: *why* the receivers tolerate it. Candidate mechanisms:

1. **Application-level receiver logic (most consistent with evidence).** The XN297/XN297L is a single-channel transceiver whose channel is set by the host MCU through the RF_CH register; it has no autonomous hopping. Any hop-following, search or re-sync behaviour is therefore receiver firmware. Fixed-channel control (B1) implies the receiver either dwells on a channel until it hears a packet or revisits each channel often enough; the F35 retain-one experiments (user's prior work) showed an internal recovery cycle that matches the stock order. No open-source receiver firmware for this family exists upstream; MP's own Bayang RX and V2x2 RX are unrelated.
2. **RF aliasing.** Prior project work observed off-channel bursts in the nRF24L01-based scanner at fixed offsets (c-15/c-16) and image effects; SGF22 rows are spaced 15/16 channels apart, so aliasing between row members is conceivable. Whether an XN297L receiver has such a response is untested. SPECULATION.
3. **Chip behaviour.** No upstream evidence that XN297 hardware contributes (no auto-ack/hop features are used by SGF22: Enhanced mode with PID, no ACK hopping). Not supported.

Conclusion: tolerance is demonstrated functionally and is application-level by elimination; the specific receiver algorithm is not established from upstream material.
