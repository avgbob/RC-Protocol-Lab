# P-51 forensics: closing addendum (2026-12-20)

This answers the five closing points. It adds no new investigation. `P51_DIAGNOSTIC_FORENSIC_REPORT.md` and every
script under `scripts/` are kept as they were. New material: `scripts/p51_closing_checks.py` (run log
`logs/09_closing_checks.log`, output `data/comparison/closing_checks.json`) and
`data/comparison/contributor_log_decision_table.csv`.

Labels: **OBSERVED** (stock recordings), **SOURCE** (firmware source that was read), **KIT** (read from the
diagnostic kit files without running anything), **INFERENCE**, **SPECULATION**.

## What the diagnostic kit holds

`P51_V13_DIAGNOSTIC_KIT_20261220.zip` (22 entries, 346,669 bytes unpacked, SHA-256 `f54ea7c7…b372`, own checksums OK)
holds four firmware images (STOCK_HANDSHAKE, GENERATED, STOCK_ID, CONFIRM_LISTEN), their build manifests, the
Windows logger (`launcher.py`, `diagnostic.py`) and bundled pySerial. **It has no bind-attempt logs and no firmware
source.** Nothing in it was run.

- KIT: all four manifests name V13 commit `6a9cb5a7`. At that commit `SGF22_nrf24l01.ino`, `Multiprotocol.ino`,
  `XN297_EMU.ino`, `NRF24l01_SPI.ino`, `Multiprotocol.h` and `_Config.h` are byte-identical to the `0030585a` files the
  main report read (SGF22 file SHA-256 `5c5761ea…9461`).
- KIT: the variant changes (the two extra A0, the fixed identity, the A1 listen window and the diagnostic events) are
  only in the binaries. The STOCK_HANDSHAKE source exists only on your machine, so its exact timing **cannot be
  verified from here**. What it does is taken from the kit README.
- KIT: each image prints `P,<seq>,<tick>,<EVENT>,<a>,<b>,<c>*<xor>`. Events per image:

| Image | IDENT | A0_TX_TIMEOUT | A0_LISTEN | ACK_EMPTY | A0_POST_ACK | A0_CONTINUE | A1_SEND | A1_TX_TIMEOUT | A1_REPLY | FLIGHT_START | OP_REPLY |
|---|---|---|---|---|---|---|---|---|---|---|---|
| STOCK_HANDSHAKE | yes | yes | yes | yes | yes | yes | yes | – | – | yes | yes |
| GENERATED | yes | yes | yes | yes | – | – | yes | – | – | yes | yes |
| STOCK_ID | yes | yes | yes | yes | – | – | yes | – | – | yes | yes |
| CONFIRM_LISTEN | yes | yes | yes | yes | – | – | yes | yes | yes | yes | yes |

  `diagnostic.py` defines only some of the fields: IDENT `a` = identity, OP_REPLY `a` = reply length 0 or 1, A1_REPLY
  `a` = length and `b >> 16` = first reply byte (50/51). The meaning of `tick` (probably the module's microsecond
  counter) and of the other fields has to come from the local source.

## 1. Observed stock timing versus a proven receiver requirement

None of the stock behaviours below is proven to be required by the P-51 receiver. Proof needs a contrast: the same
P-51 binding with the behaviour and failing without it, with nothing else changed. No such pair exists yet. The F-35
column shows where V13 already binds a SAYZON aircraft without the stock behaviour, so for the F-35 that behaviour
is not required.

| Stock behaviour | What the recordings show | Evidence that it is required |
|---|---|---|
| A0 every ~15.91 ms on ch 28 | OBSERVED in every stock bind (median 15,915 / 15,919 us, uncalibrated clock) | none; V13 uses 15,910 us and binds the F-35 |
| Empty reply ~474–496 us after the A0 slot | OBSERVED, 5 replies (recorder clock; frame-start vs frame-end not known) | this is the aircraft's timing; it limits when the TX must listen, it is not a TX requirement |
| Two more A0 after the empty reply | OBSERVED once (P-51 R2 A048). In the F-35 bind P051 A051 slots 1–3 were not logged, so the hand-over there is unknown | none; V13 sends no extra A0 and binds the F-35. For the P-51 it is one sample |
| A1 on the A0 15.91 ms grid | OBSERVED in R2 (A0 to A1 15,878 us) and P051 | none; V13 puts A1 0.93–1.40 ms off the grid and binds the F-35 |
| A1 continues while the aircraft sends 50/51 | OBSERVED (R2, P051) | none; V13 does not listen during A1 and binds the F-35 |
| More than 14 A1 | INFERENCE: in P051 the 51 came in the 15th–18th A1-phase slot (section 2) | contradicted for the F-35: V13 stops after 14 and binds |
| Identity first byte 0x08 | OBSERVED in all three stock transmitters (08 00 14, 08 00 b1) | contradicted for the F-35: it accepts the V13 identity 2F 00 6A |

So "stock does X" is established for each row. "The P-51 needs X" is not established for any row.

## 2. Do the F-35 captures contradict the current reading of 50/51?

The F-35 captures add one confirmation, two contradictions and one open question (`closing_checks.json`).

| Recording | Reply | Its slot | Position in the A1 phase | TX logged in that slot |
|---|---|---|---|---|
| F-35 P051 A051 | `50 00 00 08 00 b1` | 14 (+478 us) | 11th–14th A1 (A1 start not logged, slot 1–4) | A1 |
| F-35 P051 A051 | `51 00 00 08 00 b1` | 18 (+490 us) | 15th–18th A1-phase slot | not logged |
| F-35 P052 A049 | `50 00 00 08 00 b1` | 632 | unknown: no A1 logged; the 20 slots before the reply were not logged | not logged |
| P-51 R2 A048 | `51 00 00 08 00 14` | 1304 (+483 us, local measure) | 7th A1 | not logged |

- **Confirmed (OBSERVED):** the frame is `[50|51] 00 00 id1 00 id3`. The last three bytes equal identity bytes 5–7 of
  the A1 the transmitter sent (08 00 b1 on the F-35, 08 00 14 on the P-51). The reply echoes the identity it received.
- **Contradiction 1 (OBSERVED):** 51 is not P-51-specific, and the first byte is not an aircraft type. The F-35 sent
  50 and then 51 in one bind (about 64 ms apart). That bind went on to operational frames on the new identity
  (`C1_P051_ANALYSIS.md`), so 51 did not mean refusal there.
- **Contradiction 2 (INFERENCE):** "the transmitter must hear 51 within the 14 A1" does not hold for the F-35. Stock
  P051 was still in its bind phase on ch 28 at the 15th–18th A1-phase slot when the 51 came. V13 stops A1 after 14,
  never listens, and the F-35 still binds. This weakens hypothesis H3 for the F-35. It does not settle it for the
  P-51.
- **Open (OBSERVED gap):** the P-51 sent 51 at the 7th A1 with no 50 logged, but that capture lost 1,170 USB bytes.
  P052 logged a 50 with no A1 and no 51 logged around it. Missing 50s and 51s are unknown, not absent. Whether 50
  means "identity received" and 51 "accepted" is SPECULATION.

## 3. Exact V13 ACK-to-A1 timing from the source, with scheduler delays

Source: `Multiprotocol/SGF22_nrf24l01.ino` (`F35_callback`, lines 420–491) and `Multiprotocol/Multiprotocol.ino`
(`loop`, lines 740–811, and `End_Bind`, lines 814–824), identical at `0030585a` and `6a9cb5a7`. This is V13
(GENERATED, STOCK_ID and CONFIRM_LISTEN per the kit README), not STOCK_HANDSHAKE.

**Scheduler (SOURCE).** Each callback returns a delay in us. `loop()` adds it to the previous compare value
(`OCR1A += next_callback << 1`, timer at 0.5 us per tick). It does not add it to the moment the callback finished.
So every step below is exact on the module clock, quantised to 0.5 us. The real start lags only by the busy-wait
poll on the compare flag (a few us). If a callback runs past the next compare, the next callback runs at once, late,
and the grid catches up afterwards. A "Short CB" line is printed only in DEBUG_SERIAL builds. `Update_All()` (serial
input from the radio) runs only when at least 900 us are free. It can therefore run in the ~15 ms gaps before an A0
or an A1. It never runs between ACK and A1, or inside the 25/125/700/100 us steps. A long update can make an A0 or
A1 late. It cannot shift the ACK-to-A1 step.

**Sequence, with T0 = the scheduled start of the A0 callback (SOURCE):**

| Step | Time after T0 | Note |
|---|---|---|
| A0 written, radio from power-down to TX (`XN297_SetTxRxMode(TX_EN)`, no software 130 us delay) | 0 | RF start follows by radio start-up plus PLL settle (hardware, not in source) |
| TX-done checks | 125, then every 25 us up to 600 | T_d = first check that sees TX_DS: 125, 150 … 600 (20 values) |
| TX timeout | 600 with no TX_DS | no listen; next A0 at T0 + 15,910 |
| RX enabled | T_d | from standby; the receiver is live about 130 us later (nRF24 datasheet, not source) |
| Listen check | T_d + 700 | ACK = zero-length enhanced payload, valid CRC, on c7953cbba5 |
| No ACK | next A0 at T0 + 15,910 | stays on the A0 grid |
| ACK: A1 #1 written | **T_d + 800 = T0 + 925 … 1,400 us** | 100 us after the listen check; the radio was powered down in between |
| A1 #k | A1 #1 + (k−1) × 15,910, k = 1…14 | no receive window during A1 |
| Flight | with A1 #14 | `F35_start_flight()` runs in the same callback |

- The bench comment in the same file ("TX completes before ~502 us", 9-byte flight frame) puts T_d for the 8-byte A0
  at about 500 or 525 us (INFERENCE). That gives A1 #1 ≈ T0 + 1,300 to 1,325 us, so the A1 grid sits about 1.3 ms
  after the A0 grid instead of on it. The ACK itself reaches the module somewhere in [T_d + ~130, T_d + 700]. The
  gap from the aircraft's ACK to the first A1 is therefore between about 100 us and about 670 us, never a whole slot.
- **End_Bind (SOURCE):** when the radio clears its bind flag, `End_Bind()` caps `bind_counter` at 2. Before an ACK,
  the module enters flight after two more periods with no A1. During the A1 burst, it sends at most two more A1
  before flight. So fewer than 14 A1_SEND before FLIGHT_START means the radio ended the bind; it is not a firmware
  fault.
- **Diagnostic builds (KIT + INFERENCE):** the four images print event lines over USB inside the protocol path. If a
  print outlasts a 25, 100 or 700 us step, that step runs late (see the scheduler note). The tick fields, read
  against the table above, will show it.
- STOCK_HANDSHAKE: the README says it sends two more A0 "at normal ~15.91 ms cadence" and then V13's unchanged 14 A1.
  From the source alone it cannot be told whether A1 #1 then follows the last extra A0 by T_d + 800 (off grid, as
  V13) or by a full slot (on grid, as stock). The ticks of A0_POST_ACK and A1_SEND will show it (decision table, D4).

## 4. Diagnostic events that separate the four ranked hypotheses

H1 A0→A1 hand-over timing; H2 ACK not recognised; H3 confirmation (50/51); H4 identity.

| Hypothesis | Supported by | Weakened by | Images that can test it |
|---|---|---|---|
| H2 ACK not recognised | Many A0_LISTEN, 0 ACK_EMPTY, 0 A0_TX_TIMEOUT, with the aircraft powered and in bind | ≥1 ACK_EMPTY | any; compare GENERATED or STOCK_HANDSHAKE with STOCK_ID |
| H4 identity | STOCK_ID reaches ACK_EMPTY or OP_REPLY where GENERATED (same transition) does not | GENERATED and STOCK_ID behave the same | STOCK_ID vs GENERATED |
| H1 hand-over timing | STOCK_HANDSHAKE reaches OP_REPLY where GENERATED (same identity) does not, with ACK_EMPTY and 14 A1_SEND in both | both fail the same way after ACK_EMPTY and 14 A1 | STOCK_HANDSHAKE vs GENERATED; CONFIRM_LISTEN differs in two ways and cannot separate H1 |
| H3 confirmation | CONFIRM_LISTEN: ACK_EMPTY, 14 A1_SEND, no A1_REPLY with 50 or 51 | A1_REPLY 50/51 seen, then no OP_REPLY (the aircraft confirmed; the fault is later) | CONFIRM_LISTEN only |

Things that make a run unreadable for all four: A0_TX_TIMEOUT > 0, sequence gaps or invalid lines (events were lost),
IDENT not matching the image, FLIGHT_START without ACK_EMPTY (the radio ended the bind), and OP_REPLY in STOCK_ID
without a fresh ACK_EMPTY. That last case could be the P-51 still answering an identity it already knew from the
stock transmitter. The F-35 records say a bind ACK alone does not establish a new identity.

## 5. Decision table for the contributor logs

`data/comparison/contributor_log_decision_table.csv` is the same table, machine-readable. Read each run in this order
and stop at the first row that matches. Counts are per bind attempt. Times use `tick` from the firmware, never the
USB arrival times in `chunks.jsonl`.

| # | Check | If true | Reading |
|---|---|---|---|
| D0 | Sequence gaps, invalid lines, or `usb.raw` longer than the decoded events | yes | Events were lost: anything missing is unknown. Read only what is present |
| D1 | IDENT differs from the image (STOCK_ID must show 080014) | yes | Wrong file flashed; the run says nothing |
| D2 | No A0_LISTEN and no A0_TX_TIMEOUT | yes | No bind attempt was recorded |
| D3 | A0_TX_TIMEOUT > 0 | yes | The module did not finish sending A0; radio or setup problem, not H1–H4 |
| D4 | A0_LISTEN > 0, ACK_EMPTY = 0 | GENERATED or STOCK_HANDSHAKE | H2 or H4. If STOCK_ID also has 0: not identity alone, so H2 (or the aircraft was not in bind). If STOCK_ID has ACK: H4 |
| D5 | FLIGHT_START with ACK_EMPTY = 0 | any | The radio ended the bind (End_Bind); not a bind |
| D6 | ACK_EMPTY ≥ 1, A1_SEND < 14, then FLIGHT_START | any | The radio ended the bind during A1; the A1 burst was cut short |
| D7 | STOCK_HANDSHAKE: A0_POST_ACK per ACK ≠ 2 | yes | Hand-over not as described; check the local source before reading further |
| D8 | STOCK_HANDSHAKE: tick(A1_SEND #1) − tick(last A0_POST_ACK) ≈ 15,910 us vs ≈ 1 ms | measure | ≈ 15,910: A1 on the A0 grid, like stock. ≈ 1 ms: A1 off the grid, like V13; then H1 is only half tested |
| D9 | GENERATED: tick(A1_SEND #1) − tick(ACK_EMPTY) | measure | Expect ≈ 100 us after the listen-end event per the source. Much larger means the scheduler ran late (diagnostic output or update) |
| D10 | ACK_EMPTY, 14 A1_SEND, FLIGHT_START, OP_REPLY > 0 | any | The RF link answers. Any remaining fault is activation or operational (LED, beeps, surfaces), not bind |
| D11 | ACK_EMPTY, 14 A1_SEND, FLIGHT_START, OP_REPLY = 0 | STOCK_HANDSHAKE ok, GENERATED not | H1 supported |
| D12 | same as D11 | STOCK_ID ok, GENERATED not | H4 supported (check D0 and the identity caveat above) |
| D13 | CONFIRM_LISTEN: A1_REPLY with 50 or 51, OP_REPLY = 0 | yes | The aircraft confirmed; H3 weakened; the fault is after A1. Note the A1 number of the first 50/51 (stock P-51: 7th) |
| D14 | CONFIRM_LISTEN: ACK_EMPTY, 14 A1_SEND, no 50/51 | yes | H3 or H1 (A1 off the grid not heard). Cannot be split without D11 |
| D15 | Same result in every image | yes | None of H1–H4 alone explains it; look at the operational phase |

Nothing here asks for new captures or firmware changes. The table reads the contributor logs that are coming.
