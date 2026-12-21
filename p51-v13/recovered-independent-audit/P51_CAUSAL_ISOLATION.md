# P-51 binding: causal-isolation analysis and diagnostic specification

Date: 2026-12-20. Read-only analysis; nothing was modified, built or transmitted.

## 0. The confound

The STOCK_ID experiment (`08 00 14`) bound the P-51. The GENERATED experiment (`41 00 0F`) did not. The generated
identity simultaneously changes the identity bytes, the operational address **and** the hop channels (row 0 vs row 3,
zero overlap). The experiment cannot isolate the cause of failure.

The STOCK_ID success may demonstrate reconnection to a stored identity rather than fresh acceptance.

## 1. Identity structure (from V13 source, L393–404 at 0030585a)

`F35_initialize_identity()` transforms `rx_tx_addr`:

    Before: rx_tx_addr = [?, ?, ID_HIGH, ID_LOW, ?]     (from the radio)
    After:  rx_tx_addr = [0x55, ID_HIGH, 0x00, ID_LOW, CRC8(55,ID_HIGH,00,ID_LOW)]

The 3-byte identity in A0/A1 is `(ID_HIGH, 0x00, ID_LOW)`. **The middle byte is always 0x00** (structural). The
5-byte operational address is deterministic from `(ID_HIGH, ID_LOW)`.

Hop channels at V13 (0030585a) use `F35_set_hops`: `sum = addr[1] + addr[2] + addr[3]`, row = sum % 5, selector =
sum & 3. With the middle byte forced to 0x00, sum = ID_HIGH + ID_LOW, so the row depends on only two bytes.

**At the earlier f192b16 (the firmware that ran the F35 identity tests), `F35_select_identity` called
`SGF22_set_hops(addr[1], addr[3])`, explicitly using only the two outer bytes.** The two formulas give the same
result when the middle byte is 0x00 and diverge when it is not. This matters for interpreting the RX 03 failure
(section 2).

| Identity | ID_HIGH | ID_LOW | Sum | Row | Sel | Channels | Address |
|---|---|---|---|---|---|---|---|
| P-51 stock | 08 | 14 | 28 | 3 | 0 | 21,52,36,68 | `550800148f` |
| F35 stock | 08 | B1 | 185 | 0 | 1 | 12,42,27,57 | `550800b1fd` |
| Generated (diagnostic) | 41 | 0F | 80 | 0 | 0 | 12,42,27,57 | `5541000f72` |

## 2. Historical F35 identity validation (recovered from sayzon-f35-identity-validation branch)

Firmware commit `f192b16`. Operator-reported bench results on Aircraft 1 (F35), Q X7 / IRX4 Plus. No instrumented
trace was supplied. Source: `docs/SAYZON_F35_RX03.md`.

| RX | Identity in A0/A1 | Address | Row (at f192b16) | Channels | Bind | Controls | Reconnect |
|---|---|---|---|---|---|---|---|
| 00 | 08 00 92 | `5508009214` | 4 | 24,55,39,71 | PASS | PASS | PASS |
| 01 | 08 00 B1 | `550800b1fd` | 0 | 12,42,27,57 | PASS | PASS | PASS |
| 02 | 0D 00 92 | `550d0092d4` | 4 | 24,55,39,71 | PASS | PASS | PASS |
| 03 | 08 01 92 | `5508019201` | 4 | 24,55,39,71 | **FAIL** | — | — |
| 04 | 09 00 92 | `550900927f` | 0 | 12,42,27,57 | PASS | PASS | PASS |

The F35's stock identity is 08 00 B1 (row 0). RX 00 (08 00 92, row 4) is not the stock identity: it was chosen as
the baseline for the user's first transmitter. The F35 accepted it on a completely different row from stock.

**What this establishes:**
- The F35 receiver accepts novel identities it has never seen before, on multiple rows (0 and 4). It computes its
  channels from the received identity. Four different identities across two rows all worked, with bind, controls and
  power-cycle reconnect.
- The F35 is not limited to its stock identity or its stock row. This is strong evidence.
- RX 03 (`08 01 92`, nonzero middle byte) is the only failure. At f192b16, it computed row 4 (same as RX 00); the
  channels were identical. The only differences from RX 00 were: the middle identity byte (01 vs 00), and the
  operational address (CRC8 differs: `01` vs `14`). The channels were the same. So the receiver checks something
  about the identity or address beyond the channels.

**What this does NOT establish:**
- Whether RX 03 failed because the receiver checks the middle byte, or because the operational address `5508019201`
  was rejected (the address suffix `01` appears in the last byte, which could be a collision or reserved value).
  The RX03 doc's own section notes this is not disambiguated.
- Whether the F35 results generalise to the P-51. The F35 receiver accepted novel identities. If the P-51 receiver
  is the same family (same firmware/chip), it should too. If it differs, it may not.

**What needs correction from the first version of this document:**
- I previously stated "We cannot verify the F35 V13 binding identity." The f192b16 identity-validation experiments
  are more informative: they tested four distinct identities on two hop rows, with controls and reconnect verified.
  Whether V13's generated identity fell on the same row as the F35 stock is no longer the critical question, because
  the f192b16 tests already proved the F35 accepts identities on multiple rows.
- I previously stated the F35 evidence "cannot be generalised." It can be: the F35 demonstrably accepts novel
  identities on novel rows. This is the strongest available evidence for receiver behaviour. Generalisation to the
  P-51 is a reasonable prior, not a certainty.

## 3. Revised hypothesis table

| Rank | ID | Hypothesis | Status | Key evidence |
|---|---|---|---|---|
| 1 | H_persist | The P-51 receiver stored 08 00 14 from its stock transmitter. The STOCK_ID success is reconnection, not fresh acceptance. A novel identity would work on a fresh aircraft. | **Open, highest priority** | The STOCK_ID success used the same identity the aircraft already knew. No fresh-aircraft test exists. The F35 accepted novel identities, so if the P-51 is the same family, fresh acceptance should work — but was not tested. |
| 2 | H_id_check | The P-51 receiver checks the identity bytes in A0/A1 and rejects unfamiliar ones (unlike the F35). | **Open, testable** | No direct evidence. Contradicted by the F35 evidence if the receivers are the same family. Would mean the P-51 receiver is genuinely different from the F35. |
| 3 | H_address | The P-51 receiver checks the operational address and rejects addresses that don't match a stored or expected value. | **Open, entangled** | The F35 RX 03 failure may be an address issue (suffix `01`), not a middle-byte issue. For the P-51, the generated address `5541000f72` differs in every byte from stock `550800148f`. Cannot be separated from identity or channels without firmware override. |
| 4 | H_a1_duration | The P-51 requires more A1 confirmations than V13's 14 packets, or requires the transmitter to listen during A1. | **Weakened but not eliminated** | STOCK_ID succeeded with V13's 14 A1 and no listen window. But STOCK_ID may be reconnection (H_persist), in which case A1 requirements for a fresh bind remain unknown. |
| 5 | H_channels | The P-51 has fixed channels. | **Weakened** | The F35 computes channels from the received identity (tested across rows 0 and 4). If the P-51 is the same family, it does too. |
| 6 | H_sequence | The A0→A1 handover timing or extra A0s are required. | **Eliminated for the stock ID** | STOCK_ID succeeded with V13's unchanged immediate transition. STOCK_HANDSHAKE failure does not prove sequencing requirements: it only proves the tested sequencing was insufficient with a generated identity, which also changed the channels. |

**H_persist is now the highest-priority hypothesis** because: (a) the F35 evidence shows the receiver family accepts
novel identities; (b) the only P-51 success used the stored stock identity; (c) no fresh-P-51 test exists.

## 4. Separation of operational address and hop row

Multiple identities naturally produce the same hop row and selector while generating different operational addresses.
For the P-51 stock row 3, selector 0 (sum = 28):

| Identity | Address | Sum | Row | Sel | Channels | Same as stock? |
|---|---|---|---|---|---|---|
| 08 00 14 (stock) | `550800148f` | 28 | 3 | 0 | 21,52,36,68 | — |
| 09 00 13 | `55090013f1` | 28 | 3 | 0 | 21,52,36,68 | Same row, sel, channels. Different address and ID bytes. |
| 0A 00 12 | `550a00124b` | 28 | 3 | 0 | 21,52,36,68 | Same. |
| 10 00 0C | `5510000c34` | 28 | 3 | 0 | 21,52,36,68 | Same. |
| 41 00 DB | `554100db50` | 28 | 3 | 0 | 21,52,36,68 | Same. Address bytes maximally different. |

These identities share the row but have distinct operational addresses (the CRC8 byte differs because the input bytes
differ). A test with `09 00 13` does not "prove the receiver ignores identity bytes" — a successful bind could mean
(a) the receiver accepts any identity and derives channels, (b) the receiver accepted a novel identity and replaced
the stored one, or (c) the receiver is row-locked and responds to any identity on row 3. All three are consistent
with success. What success eliminates is: a strict byte-match check against 08 00 14, and the specific address
`550800148f` being required.

Similarly, failure with `09 00 13` does not prove identity checking alone. It could also mean the receiver filters by
address (since the address changed), or the receiver's stored binding is preventing a new one.

## 5. Can initial binding be distinguished from reconnection?

The critical experimental problem: the P-51 aircraft has already been paired with its stock transmitter (08 00 14).
Every subsequent bind attempt contends with a possible stored identity.

Methods to establish a fresh bind:
1. **Factory reset the aircraft.** No documented procedure exists. Candidates: hold throttle high during power-on,
   hold the bind button (if any) during power-on, rapid battery cycling. Must be tested empirically.
2. **New, unboxed aircraft.** Eliminates all prior pairing history.
3. **Successful bind with a novel identity.** If `09 00 13` binds and controls work, that is itself a fresh bind
   (the aircraft has never seen `09 00 13`). Then testing a second novel identity would be on an aircraft that last
   knew `09 00 13`, not `08 00 14`.
4. **Power-cycle isolation.** After a successful novel-ID bind, power-cycle the aircraft and check: does it reconnect
   to the novel ID without re-binding? If yes, it stored the new identity. Then: without re-binding, switch back to
   the stock ID and check reconnect. If the stock ID no longer reconnects, the aircraft replaced its stored identity.

## 6. Diagnostic firmware specification: identity `09 00 13`

One diagnostic build. No production F35 changes. Identity `09 00 13` hardcoded.

### 6.1 Identity and RF parameters

| Parameter | Value | Derivation |
|---|---|---|
| Identity bytes (A0/A1 bytes 5-7) | `09 00 13` | Hardcoded |
| Operational address | `55 09 00 13 F1` | 0x55 + identity + CRC8(0x07, init 0, over `55 09 00 13`) = 0xF1 |
| Hop row | 3 | (0x09 + 0x00 + 0x13) & 0xFF = 28; 28 % 5 = 3 |
| Hop selector | 0 | 28 & 3 = 0 |
| Hop channels | 21, 52, 36, 68 | SGF22_HOP[3], order[0] |
| Traversal order | 21 → 52 → 36 → 68 | Same as P-51 stock |
| Bind address | C7 95 3C BB A5 | Unchanged |
| Bind channel | 28 | Unchanged |
| A0 payload | A0 09 0B 81 00 09 00 13 | Type A0 + fixed prefix + identity |
| A1 payload | A1 00 00 00 00 09 00 13 | Type A1 + zeroes + identity |
| Bit rate | 1 Mbit/s enhanced scrambled | Unchanged |

**Independent verification required** before building: confirm that the V13 code at the build commit produces these
exact values from identity input `(0x09, 0x13)`. Run `F35_initialize_identity` and `F35_set_hops` in a host test with
rx_tx_addr[2]=0x09, rx_tx_addr[3]=0x13.

### 6.2 Bind sequence

Phase 1 — Acquisition (A0):
- Transmit A0 on bind channel 28 at bind address, every 15,910 µs (V13 unchanged).
- After each A0, poll TX completion at 125 µs, then every 25 µs up to 600 µs.
- On TX complete, switch to RX and listen for 700 µs.
- Accept a zero-length enhanced-mode payload with valid CRC as the A0 acknowledgement.
- **Log every A0_LISTEN event** (whether ACK received or timeout).
- **Log ACK_EMPTY** with the firmware tick when an empty acknowledgement is received.
- On ACK: do NOT immediately transition to A1. Enter a **tail phase**.

Phase 2 — Tail (post-ACK A0, stock-inspired):
- Send 2 more A0 packets at the bind period, as observed in the stock trace.
- **Log A0_POST_ACK** for each tail A0.
- After the tail: transition to A1 on the next bind-period boundary (full-slot transition, not the V13 immediate
  100 µs transition). **Log the tick of the first A1_SEND.**

Phase 3 — Confirmation (A1 with listen):
- Send A1 packets on the bind channel at the bind period.
- After each A1, wait for TX completion, then listen for 700 µs with a 6-byte receive buffer.
- **Log every A1_SEND** with its sequence number (1 through N).
- **Log every A1_REPLY** with: the firmware tick, the received byte count, and the raw received bytes (up to 6).
  If a 50 or 51 response, log which identity bytes it echoes.
- **Log A1_TX_TIMEOUT** when no reply is received in the listen window.
- Initial confirmation count: **14 A1 packets** (V13 standard).
- **Extended confirmation fallback:** if 14 A1 packets produce no A1_REPLY containing a 50 or 51 response, do NOT
  enter flight. Continue sending A1 with listen for an additional 14 packets (28 total). **Log the extension
  decision as A1_EXTEND.** This is a separately controlled fallback: the first 14 packets preserve the V13 baseline;
  the extension tests whether more confirmations are needed.
- If any A1_REPLY with a 50 or 51 is received during the first 14 or the extension, **log A1_CONFIRMED** with the
  A1 number and the reply content, then complete the remaining A1 packets in the current batch and enter flight.
  Do not gate on 50/51: enter flight regardless after the batch completes.
- If 28 A1 packets produce no 50/51 reply, enter flight anyway and **log A1_NO_CONFIRM**.

Phase 4 — Operational:
- Switch to the operational address and hop channels.
- Transmit control packets (V13 unchanged payload builder, V13 unchanged timing).
- Listen for status replies (V13 unchanged).
- **Log every OP_REPLY** with: the firmware tick, the reply length, and the first reply byte.
- Continue for the requested capture duration.

### 6.3 Diagnostic events (USB output)

Format: `P,<seq>,<tick>,<EVENT>,<a>,<b>,<c>*<xor>` (same as the existing diagnostic kit).

| Event | a | b | c |
|---|---|---|---|
| IDENT | identity (3 bytes packed) | CRC8 | hop bytes (4 channels packed) |
| A0_LISTEN | A0 count | ACK flag (0=timeout, 1=empty ACK) | bind period |
| A0_TX_TIMEOUT | elapsed µs | 0 | 0 |
| ACK_EMPTY | A0 count at which ACK received | bind period | 0 |
| A0_POST_ACK | tail count (1 or 2) | 0 | 0 |
| A1_SEND | A1 number (1–28) | remaining in batch | 0 |
| A1_REPLY | received length | raw bytes 0–1 (packed) | raw bytes 2–3 (packed) |
| A1_TX_TIMEOUT | remaining | listen duration µs | 0 |
| A1_EXTEND | 0 | 0 | 0 |
| A1_CONFIRMED | A1 number | reply type (50 or 51) | echoed identity (packed) |
| A1_NO_CONFIRM | total A1 sent | 0 | 0 |
| FLIGHT_START | hop channel 0 | A1 total sent | A1 replies received |
| OP_REPLY | reply length (0 or 1) | reply byte | tick delta from last TX |

### 6.4 What this experiment tests and does not test

**Changes from stock P-51:** identity bytes (09 vs 08 in byte 0, 13 vs 14 in byte 2), operational address
(`55090013f1` vs `550800148f`).

**Preserved from stock P-51:** channel membership {21,52,36,68}, traversal order (21→52→36→68), bind address,
bind channel, bit rate, payload format, A0/A1 structure, middle byte (0x00).

**Predicted outcomes:**

| Outcome | What it means | What it eliminates |
|---|---|---|
| Binds, controls work, OP_REPLY present | The P-51 accepts a novel identity on its stock row. Combined with the F35 evidence, this confirms the receiver family computes channels from the identity. | Strict identity checking (H_id_check). |
| Binds, controls work, power-cycle reconnects to 09 00 13 | The P-51 replaced its stored identity. The stock ID success was not special. | H_persist as a blocker: the receiver can be re-paired. |
| Binds, controls work, power-cycle reconnects to 08 00 14 (not 09 00 13) | The P-51 accepted the novel identity for one session but reverted to its stored identity. | Nothing definitively: a transient bind may suffice for MULTI use. |
| A0 acknowledged, A1 sent, no OP_REPLY | The receiver acknowledged A0 (as it does for any identity) but did not complete the bind. Possible causes: identity rejection after A0, A1 not heard (but channels are correct), A1 insufficient. | If the extended A1 (28 packets) also fails: more A1 alone does not solve it. |
| A0 not acknowledged | The receiver did not respond. Possible causes: not in bind mode, RF problem, firmware error. | Nothing: the experiment is invalid. |

**Contamination risks:**
- If this experiment binds, the aircraft may store `09 00 13` and no longer reconnect to `08 00 14`. The stock
  transmitter would need to re-pair the aircraft. This is acceptable for a bench test but should be noted.
- If this experiment fails, the aircraft's stored identity is unchanged (it was never accepted). The next test can
  proceed without contamination.

### 6.5 Extended confirmation as a separate variable

The confirmation extension (14 → 28 A1 packets) is not activated simultaneously with the identity change. It is a
conditional fallback: the first 14 A1 packets use the V13 baseline exactly (preserving comparability with the
STOCK_ID success). The extension runs only if the baseline 14 produce no 50/51 reply, and it is logged as a separate
event (A1_EXTEND). This means:

- If the bind succeeds during the first 14 A1: the result is directly comparable to STOCK_ID and to V13.
- If the bind succeeds during A1 15–28: the extension was necessary, and 14 is insufficient for this identity.
- If the bind fails after 28: more A1 alone is not the answer.

The alternative (a separate build with exactly 14 A1 and no extension) is redundant: the first 14 A1 of this build
are that experiment. The extension adds information without changing the first 14.

### 6.6 Build constraints

- Base: V13 commit `0030585a` (or `6a9cb5a7`; the SGF22 source is byte-identical at both).
- Target: `multi4in1:STM32F1:multistm32f103cb:debug_option=native` (IRX4 Plus).
- Change only: identity selection (hardcode `09 00 13`), A0 tail (2 extra A0 after ACK), A1 listen window (700 µs
  after each A1 with 6-byte decode), A1 extension (conditional 14 more), and USB diagnostic events.
- Do not change: `F35_set_hops`, `F35_build_bind_packet` (beyond identity), `F35_build_control_packet`,
  `F35_start_flight`, `F35_process_status`, `SGF22_RF_init`, or any production F35/SGF22 code path.
- Do not add a P51 subtype in this diagnostic build. It is a single-purpose diagnostic, not a production change.
- The binary should end in the standard MULTI signature.

### 6.7 Bench procedure

1. Keep the stock P-51 transmitter **OFF** throughout.
2. Keep motors disconnected or propeller removed.
3. Keep the known-good module firmware on the SD card.
4. Flash the diagnostic build via EdgeTX "Flash external module".
5. Set external module: MULTI / SGF22 / F35 (subtype 5) / AETR.
6. Power on the aircraft with throttle low.
7. Start a fresh EdgeTX bind.
8. Start the diagnostic logger (the existing kit's `Start-P51-Diagnostic.cmd`, or a standalone capture).
9. Record for 60 seconds minimum.
10. Note: LED behaviour, any beeps, any surface movement.
11. If bind succeeds (controls work): power-cycle the aircraft WITHOUT re-binding and check whether controls resume
    (reconnect test). Then power-cycle again and switch to the stock identity (08 00 14, the STOCK_ID build from
    the existing kit) WITHOUT re-binding to test whether the aircraft still reconnects to stock.
12. Export all logs.
13. Restore the known-good module firmware.
