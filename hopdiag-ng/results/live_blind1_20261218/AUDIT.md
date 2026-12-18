# Audit: first real blind hardware run of the passive engine (PASSIVE_LIVE_20261218_152948)

## About this audit

**Preservation.** The run folder is preserved unchanged in `frozen_PASSIVE_LIVE_20261218_152948/`. It contains
`report.{html,json,md}`, `result.json` and `transcript_dongle0.log`. SHA-256 hashes are in `FREEZE.sha256` and are
verified by `host/tests/test_live_blind1_replay.py`. The original folder on the PC was not modified.

**How the replay works.** The transcript is replayed as acceptance corpus `tests/acceptance_corpus/20261218_live_blind1`.
The phases are taken from the engine's own `operator: [phase]` markers.

**What was checked.**
- All numbers below were recomputed from the transcript.
- The corrected engine was re-run offline (`corrected_offline_replay/`). It needs nothing beyond what was recorded.
- Requests the recording cannot answer are listed as corpus gaps.

## What happened

| Acq | Phase | Capture | Result |
|---|---|---|---|
| A001-A003 | off / transmitter on | survey, trace ch 50 | ch 50 found; bursts 1242 us, repetition 5320 us |
| A004-A016 | transmitter on | 13 rate tests | 250 kbit/s: 137 of 138 captures share a 256-bit run (A010) |
| A017 | transmitter on | ch 50, sync 373F3F3F, 64 B | 163 captures, **all** valid bind frames (`205E1AFD2834374D51EDEDED4B2594`, offset 5, 30 B, init 0x130F) but **one distinct frame** |
| A018 | start-up | ch 50, 64 B, 10 s | **0 captures**: the capture started after the operator had powered the receiver; the bind was already over |
| A019-A021 | link | surveys, close range | ch 52 |
| A022 | link, rest | ch 52, 373F3F3F, 64 B | 798 captures; **3** are link frames (one distinct); 795 have random content |
| A023 | link, throttle held at half | same | 743 captures; **74** link frames (one distinct); 669 random |
| — | | | the engine stopped: no check validated, so `_run` returned |

## Answers to the seven questions

### 1. Why 373F3F3F was selected

The constant run after the 250 k preamble sync was `CDCFCFCFCF338F…`. This is the address `E6E7E7E7E7` seen one bit
late. Every bit was constant, because the bind frames were identical.

The rule took the earliest unique, non-preamble-like 32-bit word with the largest self-period:

| Start bit | Word | Self-period |
|---|---|---|
| 0 | CDCFCFCF | 30 |
| 2 | **373F3F3F** | **32** |
| 7 | E7E7E7E7 | 8 |
| 8 | CFCFCFCF | 8 |

E7E7E7E7 and CFCFCFCF are unique but repeat every 8 bits. An error-tolerant correlator could match them one byte
early or late, so the rule penalises them by design.

373F3F3F lies entirely inside the address. With it the coded block starts 5 bits after the word. **The word did not
cause the failure:**
- 163 of 163 bind captures decoded with it.
- The 77 link frames it caught on ch 52 decoded too.

What it costs is the header: the 40 address bits are not in the capture. Those bits are needed to show what the check
covers, so the engine already takes a separate header capture once a check is validated.

### 2. Would other alignments keep more useful content?

No, not for the coded block. After 373F3F3F the block occupies bits 5..244. After E7E7E7E7 it would occupy bits
0..239. The content is the same.

Only the preamble-type sync (AA/55) keeps the header bits. It does so at the price of more false triggers.

**Corrective rule (kept):**
- The derived word is provisional while all frames are identical, because the boundary between header and body is
  not visible then.
- After a check is validated, the word is re-anchored to the 32 header bits before the block.
- Rotations of that word found in the header are tested for alignment equivalence.

In the offline replay the word was re-anchored to E7E7E7E7, and CFCFCFCF was confirmed as a one-bit-later equivalent.

### 3. Do 64-byte captures add trailing noise that prevents framing and checksum discovery?

They add noise but **do not prevent** discovery. After 373F3F3F a 64-byte capture holds 512 bits; the frame takes 245
of them and 267 are after the frame.

Measured on the family-isolated frames of A017+A022+A023:

| Capture length | Fast pass | Exhaustive pass | Result |
|---|---|---|---|
| 64 B | 15,936 configurations, 5.3 s | 111,840 configurations, 17.2 s | accepted (offset 5, 30 B, 0x130F) |
| 40 B | 9,216, 2.5 s | 39,456, 4.8 s | accepted |
| 32 B | 6,976, 1.2 s | 23,520, 2.2 s | accepted |

The tail costs search time (about 3.5× from 32 to 64 bytes) but not correctness.

**Corrective rule:** once the burst airtime bounds the frame, framing captures use the shortest length that holds the
frame plus a margin. The first framing capture may still use a longer length, because the burst trace only gives a
lower bound.

### 4. Why the planner did not return to the successful preamble-based acquisition

The engine had no step that went back to earlier configurations. The preamble-sync captures from the rate test (32 B)
could not hold header plus block: they need about 287 bits and had 256.

**Corrective rule (implemented, `framing_alternatives`):** before a check is declared unresolved, the engine runs:
- **A1:** a 64-byte capture after the preamble-type sync on the link channel. Its dominant family is searched; header
  and block are in the same capture.
- **A2:** a rotation of the derived word.

Experiments the run cannot answer are listed as the next acquisitions.

### 5. Why failing to validate a checksum ended discovery

`_run` returned as soon as no check was validated. The real causes were three, and none of them was handled:

1. **Mixture.** On ch 52, only 3 of 798 (A022) and 74 of 743 (A023) captures were link frames. The rest were 32-bit
   sync matches with random content.
   - They arrive 1.3–1.8 ms after a link frame, repeat every 5 ms, and are about 25 dB weaker (median −55 dBm).
   - They have no decodable structure at any offset (about 25 path errors per 240 coded bits).
   - The FEC search screens a few frames spread over the set, so it screened mostly these and rejected every
     configuration.
2. **Too few distinct frames.** Bind frames, link frames at rest and link frames with the throttle *held* gave one
   distinct plaintext each.
3. **No pooling.** Those three distinct frames, all taken after the same sync, together validate the check:
   P ≤ 1.8·10⁻⁶ after Bonferroni.

**Corrective rules (implemented):**
- **R1, family isolation:** captures are grouped by the first 24 bits after the sync, and framing runs on the
  dominant family. The share of the capture set it represents is reported.
- **R2, pooled validation:** distinct frames of every family taken after the same sync are pooled before a check is
  declared unresolved.
- **R6, variation by sweep:** the operator is asked to move a control continuously during the capture. Holding a
  control at one position gives one new frame. If the sweep cannot be answered, the engine falls back to held
  positions.
- **R3, no termination:** if framing is still open, the engine records the next acquisitions and continues with
  questions that do not need decoding: structural timing, and a structural receiver-alone search.

### 6. Why the receiver-only phase was not reached

That phase comes after framing in the plan, and the early return (question 5) skipped it.

Separately, the start-up capture (A018) was empty. The engine prompted the operator first and started capturing about
24 s after that prompt. The receiver had bound within that time and the transmitter had already left ch 50.

**Corrective rule R4 (implemented): arm, then prompt.** For a transient phase the capture starts first. The operator
is asked to act while it runs, and the capture lasts 20 s. On a recording, the phase is set first.

### 7. "Clean but identical" next to "no clean decode"

The two statements were made on different sets:
- the transmitter-alone set was pure: 162 of 162 captures in one family, which decodes cleanly;
- the ch 52 set was a mixture: 3 of 798 captures in the family.

The report did not say that the second statement was about a mixture.

**Corrective rule R7 (implemented):** framing statements are made per structural family and give its share. "No clean
decode" is used only when the dominant family itself does not decode. The offline replay now reports: *"the dominant
family (3 of 545 captures) decodes cleanly but holds too few distinct frames to validate a check"*.

### Also corrected

- **R5:** after a close-range survey the operator is asked to put the devices back at their normal distance before
  demodulation captures.
- Advertised channels are now reported as the maximal channel-range run, with the boundary ambiguity stated. In this
  run TX-ID byte `0x28` = 40 happens to be in range, so the run is [40, 52, 55, 77, 81].

## Offline replay with the corrected engine (from the frozen recording only)

**Resolved offline:**

| Item | Result | Basis |
|---|---|---|
| bit rate | 250 kbit/s | A010 |
| framing / outer check | conv K=3 + 4×4 + PN9 (bit-reversed), 30/15 B, CRC-16/CCITT, effective init 0x130F, P ≤ 1.8·10⁻⁶ | pooled A017+A022+A023, family-isolated |
| sync | re-anchored to E7E7E7E7; CFCFCFCF = one bit later | header bits in the captures, rotation test |
| bind frame | `205E1AFD2834374D51EDEDED…`: **TX bind ID 1AFD28** (earlier sessions: 22E456), channel bytes 52, 55, 77, 81 | A017 |
| link frame | `20F617B17904808080002060…`: **operational ID 17B179** (earlier: 85C53D) | A022/A023 |
| throttle | byte 5 (rest 0x04 → half 0x59); bytes 1 and 12 also change, consistent with the inner check, which cannot be validated from 2 frames | A023 vs A022, INFERRED |

**Not answerable from the recording:**

| Item | Why |
|---|---|
| what the check covers (address) | needs ≥ 40 header bits before the block; no long preamble-sync capture on ch 52 |
| inner check | needs ≥ 4 distinct link frames (2 recorded) |
| steering byte; throttle full | not captured |
| link period / duplicates | only 77 link frames, sparse in 64-byte captures |
| bind handshake (paired bind, RX ID in the bind-confirm) | start-up capture empty |
| receiver emission, receiver ID | receiver-alone phase not captured |
| the weaker signal 1.3–1.8 ms after each link frame | content after the 32-bit word is random; its own header was never captured |

**Identity relation: UNTESTED by this run.** The operator states that this run used a third aircraft and transmitter,
not aircraft A (63E1E7) or B (7825AB). Its receiver ID was not captured, so the bytewise-sum hypothesis
(*operational ID = TX bind ID + RX ID*) can be neither supported nor contradicted here. It held on one earlier pairing
and stays untested beyond it. (An earlier version of this section compared this run against aircraft A's ID; that
comparison does not apply and is withdrawn.)

**Update (16:15).** The receiver-alone capture of this run's aircraft (RX3_SOLO) shows RX ID FDB451. With it,
1AFD28 + FDB451 = 17B179: the relation holds on this second, independent pairing. See RX_IDENTITY_FINDINGS.md.

## Minimum additional passive captures

Four captures, about 60 s of instrument time in all. All are receive-only, with the transmitter at its normal
distance. Run them in this order:

| # | Phase and operator action | Capture | Answers |
|---|---|---|---|
| N1 | transmitter on, receiver OFF; start the capture, then power the receiver about 5 s in | ch 50, sync `e7e7e7e7`, `rxraw 32 75`, 25 s | bind handshake, paired-bind frame with the RX ID, the receiver's frames during the bind |
| N2 | bound link, controls at rest | ch 52, sync `aa 55`, `rxraw 64 75`, 8 s | header bits (what the check covers), and the header of the weaker signal 1.3–1.8 ms after each frame |
| N3 | bound link; sweep THROTTLE slowly over its range, then STEERING | ch 52, sync `e7e7e7e7`, `rxraw 32 75`, 20 s | many distinct frames (inner check, both control bytes) and dense timing (period, frames per dwell) |
| N4 (done: RX3_SOLO, ch 51) | transmitter OFF, this run's (third) receiver on | ch 51, then 50 and 52, sync `e7e7e7e7`, `rxraw 32 75`, 6 s each | receiver emission, its ID (tests 1AFD28 + RX ID = 17B179), superframe, off-channel copies |
