# Engineering handoff: two-motor toy aircraft 2.4 GHz link

Package date 2026-12-18. Repository branch `research/hopdiag-ng-auto-discover`.

This package is a standalone handoff. Everything it states was measured **receive-only**, with an off-the-shelf 2.4 GHz receiver (CC2652P dongle running bench receive firmware). Nothing was transmitted while collecting it.

It contains:
- a protocol description;
- reference vectors;
- a host-side reference codec in Python;
- tests;
- timing measurements;
- provenance for every claim.

It contains **no transmitter firmware**. An embedded transmitter implementation, and its acceptance by a real receiver, are **outstanding** and outside this package.

## Labels

Every statement carries one of three labels:

| Label | Meaning |
|---|---|
| **CONFIRMED** | Observed directly in captured frames, or a relation that holds byte-exactly on every captured frame it applies to. Each one is checked by a test in `tests/test_handoff.py`. |
| **INFERRED** | Consistent with all the evidence but not directly observed. Examples: the semantics of a control, a rule tested on only two cases, or chip-level conclusions. |
| **UNRESOLVED** | Open. Either the evidence is missing, or more than one explanation fits it. |

`provenance.json` maps each claim ID used below (such as `3.1_outer_crc`) to its capture files, segments and test. Every capture file is listed with its SHA-256 in `evidence/sources.json`, and the tests re-check those hashes.

## Contents

| Path | What |
|---|---|
| `HANDOFF.md` | This document. |
| `codec.py` | Standalone reference encoder and decoder (standard library only): checks, FEC, interleaver, whitening and frame builders. Host-side only. |
| `vectors/reference_vectors.json` | 16 vectors: plaintext → 30-byte coded block → 36 on-air bytes. All 16 were captured over the air byte-identically. |
| `evidence/observed_frames.json` | All 448 distinct valid frames decoded from the corpora. Each has its count, zero-error count, median RSSI, the captured coded block, its re-encoding, the check results and the source segments. |
| `evidence/timing.json` | Interval and window statistics for each capture segment and frame family (136 records). |
| `evidence/sources.json` | The 36 capture files, with SHA-256 and provenance. |
| `provenance.json` | 31 claims, each with its status and evidence. |
| `build_evidence.py` | Regenerates `evidence/` from the repository corpora. Takes about a minute. |
| `tests/test_handoff.py` | 20 tests: codec, checks, relations, predictions and provenance. |

To reproduce:
```
python build_evidence.py
python tests/test_handoff.py
```
Last run: 20/20 OK.

---

## 1. Devices and identities observed

| Device | Identity | How it was observed | Label |
|---|---|---|---|
| Transmitter 1 (TX1) | bind ID `22E456` | Bind beacons, ch50 | CONFIRMED |
| Transmitter 2 (TX2) | bind ID `43446B` | Paired bind beacons, ch49–53 | CONFIRMED |
| Transmitter 3 (TX3) | bind ID `1AFD28` | Unpaired bind beacons, live blind run | CONFIRMED |
| Aircraft A receiver | `63E1E7` | Receiver frames; also in TX1 and TX2 paired beacons | CONFIRMED |
| Aircraft B receiver | `7825AB` | Receiver frames | CONFIRMED |
| Aircraft 3 receiver (RX3) | `FDB451` | Receiver frames (RX3_SOLO capture) | CONFIRMED |
| Link TX1 × A | operational ID `85C53D` | ch52 operational frames | CONFIRMED |
| Link TX3 × RX3 | operational ID `17B179` | ch52 operational frames | CONFIRMED |

Aircraft 3 and TX3 are a separate set from A/B and TX1/TX2. The operator stated this after the live run; see `results/live_blind1_20261218/RX_IDENTITY_FINDINGS.md`.

## 2. Protocol specification

### 2.1 Physical layer
- 250 kbit/s FSK/GFSK. 1 Mbit/s and 500 kbit/s reception gave only noise. **CONFIRMED** (`2.1_phy`).
- On air: preamble `AA`, then the 5-byte address `E6 E7 E7 E7 E7`, then a 30-byte coded block. **CONFIRMED** (`2.1_address`).
- A receiver synchronised on `cfcfcfcf` captures the same frames one bit later. This is a sync-alignment artefact, not a second address. **CONFIRMED** (`2.1_sync_alias`).
- Modulation index, deviation and Gaussian BT: **UNRESOLVED**. The dongle demodulates with its own settings; deviation was not measured.

### 2.2 Coded block (30 bytes ↔ 15-byte plaintext) — CONFIRMED (`2.2_block`)
1. **Plaintext.** 15 bytes `pt[0..14]`. The outer check occupies `pt[13:15]`.
2. **Convolutional code.** Rate 1/2, K = 3, generators 7 (111) and 5 (101).
   - Input is taken MSB-first from `pt[0]`.
   - Encoder state starts at zero; there are no tail bits.
   - Output is 240 coded bits.
3. **Interleaver.** 4×4 bit interleaver on each 16-bit group, written by rows and read by columns (TI DN504 convention).
4. **Whitening.** PN9 (x⁹+x⁵+1, seed 0x1FF), generated as the TI CC1101/CC2500 byte stream. **Each whitening byte is bit-reversed** before being XORed onto the interleaved bytes.
5. **Transmission.** The 30 resulting bytes are sent MSB-first, directly after the address.

All 448 distinct captured frames decode with these rules, and re-encode to the captured block **byte-identically** (`test_c3`).

Three implementations agree on every frame (`test_c5`):
- this package's `codec.py`;
- the repository codec `host/encoding/primitives.py`;
- the vendored Grok decoder.

The decoder corrects bit errors in the expected way (`test_c4`). Of the 45,802 transmitter frames received, 98.9% had zero path errors; of the 15,111 receiver frames, 96.1% did.

### 2.3 On-air frame
`AA E6 E7 E7 E7 E7 <30 coded bytes>` = 36 bytes, about 1.15 ms at 250 kbit/s. **CONFIRMED.**

### 2.4 Plaintext frame families

| Family | Byte layout (`pt[0..14]`) | Seen | Label |
|---|---|---|---|
| TX bind, unpaired | `20` `hi` `TXID[3]` `ch0 ch1 ch2 ch3` `ED ED ED` `lo` `CRC[2]` | TX1, TX3 | CONFIRMED (`2.4_bind_layout`) |
| TX bind, paired | `20` `hi` `TXID[3]` `ch0..ch3` `RXID[3]` `lo` `CRC[2]` | TX1 (A), TX2 (A) | CONFIRMED |
| TX operational | `20` `hi` `OPID[3]` `thr` `80` `80` `steer` `00 20 60` `lo` `CRC[2]` | TX1×A, TX3×RX3 | CONFIRMED (`2.4_op_layout`) |
| Receiver frame | `20` `CA DE` `RXID[3]` `chk` `00×6` `CRC[2]` | A, B, RX3 | CONFIRMED (`2.4_rx_layout`) |

Notes on the operational family:
- **Constant bytes.** `pt[6] = pt[7] = 0x80` in all 441 operational families. **CONFIRMED.** Their meaning (unused channels at centre) is **INFERRED**.
- **Control semantics.** **INFERRED** (`2.4_op_semantics`), from operator stick-position markers rather than motor measurements:
  - `pt[5]` = throttle, `0x00`–`0xFD`;
  - `pt[8]` = steering or differential: about `0x0F` full left, `0x80` centre, about `0xF3` full right.
  - The scaling and the motor mixing performed in the aircraft are **UNRESOLVED**.
- **Tail `pt[9:12]`.** It is `00 20 60` in 98.9% of operational frames, but **not invariant**. **CONFIRMED** (`2.4_op_tail_variants`):
  - `00 20 A0` appeared in 299 frames;
  - `00 1F 60` appeared in 98 frames;
  - both occurred in runs lasting seconds within AUTO_SCAN_01 segments 46–47, while the operator was exercising the controls.
  - The cause was not recorded; trim or mode buttons are suspected. **UNRESOLVED.** This corrects the earlier "invariant" statement.
- **First byte.** `pt[0] = 0x20` in every frame of every family. **CONFIRMED.** Its meaning is **UNRESOLVED**: version, length or type.

## 3. Verified mathematical relationships (checks)

### 3.1 Outer check — CONFIRMED (`3.1_outer_crc`, `test_k1`, `test_k2`)
`CRC-16/CCITT-FALSE(poly 0x1021, init 0xFFFF, no reflection, no xorout)` over `E6 E7 E7 E7 E7 ‖ pt[0:13]`, stored big-endian in `pt[13:15]`.

This holds on all 448 frames. Equivalently, it is the same CRC over `pt[0:13]` alone with initial value `0x130F`.

### 3.2 Inner check (transmitter frames) — CONFIRMED (`3.2_inner_crc`, `test_k3`)
`CRC-16/MODBUS(poly 0x8005 reflected, init 0xFFFF)` over `pt[5:12]`. The high byte goes to `pt[1]` and the low byte to `pt[12]`.

This holds on every bind and operational frame from all three transmitters (445 families). Receiver frames do not carry it.

### 3.3 Receiver check — CONFIRMED (`3.3_rx_check`, `test_k4`)
`pt[6] = (pt[1] + pt[2] + pt[3] + pt[4] + pt[5]) mod 256`. `pt[7:13]` is zero.

| Receiver | ID | Check byte |
|---|---|---|
| A | `63E1E7` | `D3` |
| B | `7825AB` | `F0` |
| RX3 | `FDB451` | `AA` — predicted in advance (section 5) |

## 4. Identity and channel relationships

### 4.1 Operational ID — CONFIRMED on two independent pairings (`4.1_opid_sum`, `test_r1`, `test_r2`)
`OPID[i] = (TXID[i] + RXID[i]) mod 256` for each byte i:
- `22E456 + 63E1E7 → 85C53D`
- `1AFD28 + FDB451 → 17B179`

Competing models are refuted by the data:
- 24-bit addition with carry predicts `86C63D` for pairing 1;
- bytewise XOR predicts `4105B1`.

That the rule holds for every pairing is **INFERRED** (`4.1_opid_general`). It has been tested twice, and TX2's operational IDs have never been captured.

### 4.2 Receiver ID
- **Fixed per aircraft — CONFIRMED** (`4.2_rx_id_persistent`, `test_r4`):
  - it is unchanged across aircraft power cycles (A and B restart captures);
  - the same `63E1E7` is carried by **two different transmitters'** paired beacons (TX1 and TX2).
- **Transmitter bind ID across a transmitter power cycle — UNRESOLVED** (`4.2_tx_id_restart`). It has never been measured on the same transmitter. The earlier claim that it changes was retracted.

### 4.3 Advertised channel table — CONFIRMED (`4.3_channel_table`, `test_r5`)
The table is carried in bind `pt[5:9]`:

| Transmitter | Channels |
|---|---|
| TX1, TX3 | 52, 55, 77, 81 |
| TX2 | 51, 54, 76, 80 |

Relative offsets are identical: 0, +3, +25, +29.

**UNRESOLVED** (`4.3_channel_derivation`): how the base channel is chosen. 1AFD28 and 22E456 share base 52; 43446B has base 51.

## 5. Prospective predictions and outcomes

| # | Prediction | Made before the evidence? | Outcome | Label |
|---|---|---|---|---|
| P1 | RX3 ID = `17B179 − 1AFD28` (bytewise) = `FDB451` | Yes: in commit `bb651fd` (`AUDIT.md` line 186, `profiles/…json`), committed 16:00, before RX3_SOLO was captured (16:15) | `FDB451` observed (322 frames) | CONFIRMED (`5_P1_rx3_id`) |
| P2 | RX3 check byte `AA`, and the full 30-byte coded frame `99C71625…3C839A4F` | Yes: frozen by Grok, bundle SHA-256 `9902f33b593209fa49bfba7d228eb579fc31300d9b8c94597cb52c5d677bf0a1` | Byte-identical to the captured block | CONFIRMED (`5_P2_rx3_frame`) |
| P3 | RX3 carries no inner CRC; `pt[7:13]` is zero | Yes (implied by the A/B receiver layout) | Holds | CONFIRMED |
| P4 | 24-bit-carry and XOR models give `FCB451`/`FDB350`/`0D4C51` for RX3 | Yes (Grok's competing models) | Not observed: models refuted | CONFIRMED (refutation) |
| P5 | TX2 × aircraft A operates as `A62552` | Frozen | Not yet captured | UNRESOLVED (`5_P5_tx2_rxA`) |
| P6 | TX2 × aircraft B operates as `BB6916` | Frozen | Not yet captured | UNRESOLVED (`5_P6_tx2_rxB`) |

P5 and P6 are the cheapest next tests of the identity rule. Each needs one receive-only capture on the operational channel after binding TX2.

## 6. Measured timing distributions

The figures are from `evidence/timing.json`.

Clock note: microseconds are measured on the dongle's clock. That clock reads about 0.05% fast or slow relative to other instruments: XN297Dump on the IRX4 measured 5002.6 µs where the dongle measured 5000.3 µs.

| Quantity | Measured | Segments | Label |
|---|---|---|---|
| Operational frame spacing | **5.00 ms**: per-segment median 4.985–5.011 ms (21 segments); gaps are integer multiples (receiver re-arm losses) | V0 run2, AUTO_SCAN_01 #45–#61, HOP_CHANNEL_VALIDATION | CONFIRMED (`6_op_period`) |
| TX3 operational spacing (live run, 64-byte captures) | Mixture of 5.0 ms multiples and a 5.40–5.48 ms cluster (74 frames) | LIVE_BLIND1 #22 | UNRESOLVED (capture artefact vs. per-transmitter period) |
| Duplicate frame offset | +1312 µs (TX1), +1316 µs (TX3), reported by Grok | Grok validation files | INFERRED (not re-derived in this package) |
| TX bind beacons, paired only (TX2) | 5.340 ms (median 5340–5343 µs on ch49/50/53) | RX_BEACON_144641 | CONFIRMED (`6_bind_period`) |
| TX bind beacons, unpaired + paired alternating (TX1) | Each family 10.64–10.69 ms, i.e. a 5.32–5.35 ms combined slot | AUTO_SCAN_01 #29, #33, #48 | CONFIRMED |
| TX3 unpaired beacons alone | 10.64 ms; the alternate slot was not decoded | LIVE_BLIND1 #16 | UNRESOLVED (second family not captured) |
| Receiver frame spacing inside a window | 6.383–6.411 ms (median 6.388 ms, 11 segments) | ch51 segments, A, B, RX3 | CONFIRMED |
| Receiver window period (steady state) | 109.59–109.75 ms; Rayleigh R 0.95–0.996 | RX_BEACON_04_CH51, 144641/145955 CH51, A, B, A/B restart | CONFIRMED (`6_rx_windows`) |
| Receiver active / silent part | Active 77.19–77.33 ms (10–12 frames); silent 38.77–38.82 ms (≈ 6.1 frame slots; period ≈ 17.2 slots) | Same | CONFIRMED |
| RX3 window period | 110.25 ms (R 0.83): confounded by power-on during the capture | RX3_SOLO | CONFIRMED as measured; the steady-state value is UNRESOLVED (`6_rx3_startup`) |
| Two aircraft at once | Window analysis gives two interleaved series (54.8 ms sub-period, lower R) | RX_ID_ISOLATION 04_BOTH | CONFIRMED (two independent emitters) |
| What the receiver does in its silences | Listens for the transmitter | — | INFERRED (`6_rx_listen`) |
| Receiver copies on ch50/52 | ~97 ms base interval in short captures | RX_BEACON_*_CH50/52 | CONFIRMED as measured. Earlier channel-confidence analysis derived ~102.4 ms gating on a longer corpus. The two values are not reconciled: **UNRESOLVED** |

**Channels — CONFIRMED** (`6_bind_channel`, `6_op_channel`, `6_offchannel`):
- **Bind.** Transmitter bind beacons appear on ch50. Receiver frames are strongest on ch51 (split bind channels).
- **Operational.** TX1 and TX3 operate on ch52. During hop validation, TX1 frames were also received on 55 and 77, and on 63, which is not in the table.
- **Leakage copies.** Copies of the same frame appear on neighbouring channels:
  - receiver: about −31 dB at ±1 channel, −26 dB at −3, with a notch at ±2;
  - transmitter bind: −31 dB on 49 and 51, −27 dB on 53.
  - These are receiver-side leakage, not additional emitters.

**UNRESOLVED** (`6_hopping`): does the operational link hop over the advertised table, or sit on the base channel and use the other channels only occasionally? The ch63 reception is also unexplained.

## 7. Known uncertainties and competing explanations

| Topic | Explanations still in play | What would decide it |
|---|---|---|
| Operational hopping | (a) Hops over 52/55/77/81 in a pattern the 4-channel validation under-sampled. (b) Fixed on ch52; 55/77 copies are occasional retries or leakage. | Simultaneous captures on two table channels with a common clock (needs a second receiver). |
| Non-decoded ch52 lines | (a) The sync detector false-matched inside other data (my reading). (b) DC-biased bleed-through of the strong neighbour (Grok's reading). | Captures at reduced RSSI with a raw 64-byte window and preamble sync. |
| Tail bytes `1F`/`A0` | Trim buttons, a rate/mode switch, or a low-battery flag. | A receive-only capture with a logged, single button press per marker. |
| `pt[0] = 0x20` | Packet type, version, or length field. | A different product or firmware revision. |
| Base-channel choice | Derived from the transmitter ID, fixed per transmitter model, or chosen by scanning. | More transmitters' bind tables, plus a capture of the same transmitter after a power cycle. |
| Transmitter ID persistence | Fixed per transmitter, or regenerated on power-up. | One transmitter, two power cycles, receive-only bind captures. |
| Receiver ID origin | Factory constant (supported by restart persistence) vs. stored at first bind. | Not needed for operation; a factory reset, if one exists, would test it. |
| TX3 operational spacing 5.42 ms | 64-byte capture-timestamp latency, or a per-transmitter period. | Same transmitter on 40-byte captures with e7e7e7e7 sync. |
| Receiver window gating ~97 vs ~102.4 ms | Different measurement windows, start-up, or two gating mechanisms. | A long single-channel capture of one aircraft, powered up before capture starts. |
| Failsafe and link-loss behaviour | Unknown | Receive-only capture while the transmitter is switched off mid-session (aircraft side observed passively). |

## 8. Hardware compatibility assessment

This section is descriptive only: what each radio class can receive or represent. It gives no transmitter configuration.

| Hardware | Assessment | Label |
|---|---|---|
| TI CC2652P (ZBDongle-P) with bench receive firmware | Receives and timestamps the link; used for every capture here. FEC, interleaving and whitening are undone in host software. | CONFIRMED |
| nRF24L01 / XN297-class receivers at 250 kbit/s | The on-air structure fits the nRF24 framing rule: preamble `AA`, because the first address bit is 1. The coded block can be carried as a raw 30-byte payload with the chip's CRC and auto-ack disabled. An earlier XN297Dump session on the IRX4 received the operational frames (5002.6 µs spacing). | INFERRED for this package (that capture is not in this package's corpus) |
| TI CC2500 / CC1101-class | The FEC, 4×4 interleaver and PN9 whitening are exactly TI's hardware DN504 scheme. The bit-reversed whitening bytes are consistent with a byte-order difference between that hardware and the receiving chain. Hardware compatibility depends on rate, packet length and modulation settings, which have not been checked against the datasheet here. | INFERRED |
| Which chip the stock transmitter or aircraft actually uses | No teardown was done. | UNRESOLVED |
| Jumper/iRangeX IRX4 Plus (4-in-1 module) | Carries CC2500, nRF24L01, A7105 and CYRF6936 radios, so it holds both candidate radio classes above. Receive-only use was demonstrated with the nRF24 path (XN297Dump). | INFERRED; transmission was not tested and is not authorised |

## 9. Motor-disconnected validation checklist

This is a procedure for whoever later validates any implementation against the stock aircraft. Every check uses this package's vectors and the receive-only monitor. Nothing in it requires this package to transmit.

**Safety preconditions**
1. Disconnect both motors electrically at the aircraft, or remove the propellers if the motors cannot be disconnected. Restrain the airframe.
2. The aircraft battery should be the only power source on the aircraft. Keep a way to unplug it within reach.
3. Use the stock transmitter as the reference. Keep a stock aircraft and transmitter pair available for comparison captures.
4. Do not activate any radio transmission that the owner has not explicitly authorised. Follow the owner's standing rule: no flashing or transmission without approval.

**Receive-only monitor setup**
5. CC2652P dongle running the bench receive firmware, logging raw captures with timestamps and RSSI.
6. Before the test, record a reference capture of the stock transmitter on ch50 (bind) and ch52 (operational). Confirm that the decoded frames match `vectors/reference_vectors.json` and `evidence/observed_frames.json` byte for byte.

**Frame acceptance (unit under test observed by the monitor)**
7. Every frame decodes with zero or few path errors. Outer CRC, inner CRC (transmitter frames) and receiver additive check are all valid (`codec.decode_block`).
8. The bind beacon layout matches section 2.4: the channel table offsets are 0/3/25/29, and the receiver ID appears after pairing.
9. The operational ID equals the bytewise sum of the transmitter ID and the aircraft's receiver ID (section 4.1).
10. Timing:
    - operational spacing 5.00 ms ± 0.05 ms on the monitor clock;
    - bind slot about 5.34 ms;
    - duplicate frame, if used, at about +1.31 ms.
11. The constant bytes `pt[6] = pt[7] = 0x80` and the tail `00 20 60` match the stock transmitter in neutral.

**Aircraft response (motors disconnected)**
12. Observe the aircraft's receiver frames on ch51 during bind. The aircraft's receiver ID should appear in the unit's paired beacon.
13. With motors disconnected, measure motor-driver output (for example with an oscilloscope or LED load) in this order:
    - neutral;
    - low throttle;
    - full-left and full-right steering at low throttle.
    Compare with the stock transmitter at the same stick positions.
14. Link-loss check: switch off the unit and record how long the driver outputs take to return to zero. Compare with stock; this is still unmeasured (section 7).
15. Stop immediately on any unexpected motor-driver output. Unplug the aircraft battery first.

**Records**
16. Keep every capture with its SHA-256, a one-line marker for each operator action, and the decoded frame list. Add confirmed new facts to `provenance.json` with their capture IDs.

## 10. Status of outstanding work
- **Embedded transmitter implementation and acceptance by a real receiver: OUTSTANDING** (not part of this package).
- **Receive-only captures that would close open items:**
  - TX2 operational after binding to A or B (P5/P6);
  - same-transmitter power-cycle bind;
  - two-channel simultaneous operational capture;
  - a logged-button tail-byte capture;
  - a long single-aircraft beacon capture with the aircraft powered up before capture starts.

## Sources
- **Captures.** The `tests/acceptance_corpus/20261218*` corpora in this repository, listed with SHA-256 in `evidence/sources.json`.
- **Grok's validation and prediction files.** Branch `research/hopdiag-protocol-fingerprint-db` (commit 4f392f92). The 8 implementation vectors are vendored at `tests/fixtures/encoding_vectors/implementation_test_vectors.json` (SHA-256 `f97d0a22…`).
- **Audit and identity findings.** `results/live_blind1_20261218/AUDIT.md` and `RX_IDENTITY_FINDINGS.md`.
