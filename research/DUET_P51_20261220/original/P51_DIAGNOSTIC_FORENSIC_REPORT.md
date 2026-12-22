# SAYZON P-51 bind forensics: stock baseline vs V13 (analysis only)

Date: 2026-12-20. Offline analysis in a Claude Duet task. No firmware was modified, compiled or flashed; nothing was
transmitted; no hardware was touched.

Evidence labels used throughout: **OBSERVED** (read directly from a recording), **SOURCE** (read from firmware source),
**INFERENCE** (follows from observed or source facts by a stated argument), **SPECULATION** (plausible, not supported
by the data at hand).

## 0. Status: the V13 diagnostic run logs were not available

The request names "attached" P-51 diagnostic logs, a `STOCK_HANDSHAKE` mode and the branch `codex/p51-v13-experiment`.
None of these could be found:

| Looked for | Where | Result |
|---|---|---|
| Attached log files | task uploads, shared project folder | none arrived |
| `codex/p51-v13-experiment` | branch list of avgbob/RC-Protocol-Lab and avgbob/DIY-Multiprotocol-TX-Module (all heads and tags, 2026-12-20 16:10 UTC) | branch does not exist on GitHub (probably local and not pushed) |
| `STOCK_HANDSHAKE`, P-51 | all 23 distinct `SGF22_nrf24l01.ino` versions across 52 fork branches and tags; `research/hopdiag-ng-irx4-beta` | no occurrence |
| Recordings of a MULTI/V13 bind attempt on a P-51 | `research/hopdiag-ng-irx4-beta` fixtures and docs | none; every recording is of a stock transmitter |

So objectives 2, 3 and 5 cannot be completed for the failing V13 attempts: there is no record of them. This report
does everything that does not need those logs: integrity inventory, a stock bind baseline from five stock sessions,
an exact source reading of V13 (and all other F35 firmware variants), a stock-vs-V13 state table, ranked hypotheses,
and a table saying which line in the missing logs would confirm or reject each hypothesis.

### 0a. Addendum: the two exports supplied later on 2026-12-20

Two HOPDIAG-NG contribution exports were supplied after the first version of this report
(`supplied/20261220-100101-...-export-20261220-105137.zip`, 305 entries, and
`supplied/20261220-105630-...-export-20261220-112934.zip`, 247 entries). `scripts/p51_verify_exports.py` compared every
file in them with the repository fixtures (`logs/08_verify_supplied_exports.log`):

- **OBSERVED:** all 305 and 247 files are byte-identical to `P51-R1-20261220-100101` and `P51-R2-20261220-105630`;
  the only difference is the fixture's added `SOURCE.md`. Both exports pass their own `SHA256SUMS.txt` and record
  `verify ok=True` (143 and 114 captures).
- **OBSERVED:** both describe a stock SAYZON mode 1 transmitter. "V13" appears only as the name of the recorder's
  identity model (`sgf22-v13-identity`), which predicts the stock address 550800148f; no file records MULTI or V13
  transmitting, and `STOCK_HANDSHAKE` does not occur.

So they are the stock P-51 sessions already analysed in sections 1 and 2. They add no V13 bind-attempt record, and
nothing in sections 2 to 6 changes.

## 1. Inventory and integrity (objective 1)

Recordings: `hopdiag-ng/tests/fixtures/c1_hw_20261219` on `research/hopdiag-ng-irx4-beta` @ `63c8ff0`, IRX4 Plus with
hdng-rx 0.3.1 (receive-only). The repository's own regression `test_c1_hw_p51.py` was rerun first: 19 PASS, 0 FAIL
(`logs/01_existing_test_c1_hw_p51.log`).

| Session | Transmitter | Captures (hash OK) | Export manifest | Raw lines | Decoded frames | Captures with USB loss | USB bytes lost |
|---|---|---:|---|---:|---:|---:|---:|
| P51-R1 (100101) | stock P-51, identity 08 00 14 | 143/143 | 303/303 OK | 51,734 | 44,352 | 30 | 2,531,430 |
| P51-R2 (105630) | stock P-51, identity 08 00 14 | 114/114 | 245/245 OK | 26,583 | 26,093 | 15 | 1,452,420 |
| P051 (053251) | stock F-35, identity 08 00 b1 | 162/162 | 341/341 OK | 5,916 | 4,875 | 0 | 0 |
| P052 (071813) | stock F-35, identity 08 00 b1 | 107/107 | 231/231 OK | 10,856 | 10,573 | 0 | 0 |
| P050 (042747) | stock F-35 | 86/86 | 187 entries, fails: progress.jsonl was edited for privacy (documented in its SOURCE.md) | 1,185 | 9 | 0 | 0 |

OBSERVED. P050 decodes almost nothing in the SGF22 framing and is not used further.

Decoder: the repository's pinned `xn297_py.py` (sha256 `d424ead0…`), restricted to enhanced, scrambled, 5-byte
address. On a deterministic 1-in-25 sample (4,052 lines) it agrees with the repository's full `probe()` on every line
(`data/integrity/inventory.json`). Frame totals for both P-51 runs equal those in the earlier data-mining report.

Firmware variants (SOURCE, `data/firmware/sgf22_variants.json`): 22 distinct F35-capable `SGF22_nrf24l01.ino`
versions. Every one uses bind channel 28, bind period 15,910 us and a fixed 14-packet A1 burst, and none listens
during A1. V11 upstream candidate, V13 experimental and the V13 integration test branch share one identical source
blob (`5b1602aa`, branch tip `0030585a`). The V13 tree also carries a rewritten `XN297_EMU.ino` (LFSR scrambler)
that differs from the fork's master. No variant was assumed to have been tested.

## 2. Stock bind baseline (objectives 3, 4)

Timing uses the receiver's microsecond counter (unwrapped, uncalibrated). Host/USB arrival times are not used for
RF timing. Missing frames are treated as unknown, not as absent.

**2.1 Cadence.** OBSERVED: A0 every 15,915 us (R1 median, n=742) and 15,919 us (R2, n=810); 5th-95th percentile
15,906-15,927. V13: 15,910. The 0.03-0.06 % difference is within the uncalibrated clock and is not a finding.

**2.2 Missing slots are reception loss, not silence.** OBSERVED: the stock XN297 PID advances by exactly one per
15.9 ms slot in 2,928 of 2,928 bind-frame pairs (gaps up to 64 slots, four sessions). INFERENCE: the stock
transmitter sends in every slot, including the 30-45 % of slots the receiver never logged. R1's main bind capture
(A045) logged only 1,180 of 2,084 slots with zero USB loss, so the sniffer itself misses frames even without USB
drops.

**2.3 The four bind events with replies** (all on c7953cbba5, ch 28; `data/bind/*.bind_timeline.csv`):

| Recording | Sequence (slots of ~15.9 ms) | Reply timing |
|---|---|---|
| P51-R2 A048 (P-51) | A0 … A0, **empty reply**, A0, A0, A1 ×6, [A1 not logged] **51 00 00 08 00 14**, A1 ×3, capture ends | empty 480 us, 51 483 us after slot |
| P051 A051 (F-35) | A0, [3 slots not logged], A1, A1, …, A1, **50 00 00 08 00 b1**, A1, …, **51 00 00 08 00 b1** | 474 and 482 us |
| P052 A049 (F-35) | sparse A0s, then **50 …** 21 slots after the last logged A0 | ~496 us (extrapolated) |
| P51-R1 A047 (P-51) | A0, [3 slots], A1, A1; no reply logged | — |

OBSERVED facts from these:
- The reply to A0 is an empty enhanced frame; replies come 474-496 us after the transmitter's slot (n=5).
- After the first logged empty reply the stock P-51 sent **two more A0s**, then A1 (R2). INFERENCE: we cannot say the
  logged reply was the first one the transmitter heard.
- **A1 stays on the A0 grid**: the A0→A1 interval is 15,878 us and every A1 is within 50 us of the A0 grid.
- The 6-byte confirmation is `5x 00 00 id1 00 id3`. On the F-35 the same bind produced **50 first, then 51** four
  slots later (P051). So the first byte is a sequence value (50, 51), not an identity or model code. This corrects
  the earlier reading that tied 50 and 51 to different transmitter identities.
- The stock transmitter keeps sending A1 after the 51 (R2: three more A1s before the capture ended).
- PID: in R2 the slot holding the 51 has no logged A1, but the PID sequence (…2, [3], 0…) shows an A1 was sent there
  (INFERENCE). The aircraft's reply PID is its own counter, not a copy of the transmitter's.
- A1 length: in P051 the 51 came 14 slots after the first logged A1, and the transmitter was still in bind there.
  In the P-51 trace (R2), where the first A1 is directly after a logged A0, the 51 came at A1 index 6.

**2.4 Operational phase** (OBSERVED, consistent with the earlier report): 9-byte frames, neutral b7 = 0x10 and
b8 = 0x42, b5 = 0x10/0x14/0x18, idle throttle b1 = 0x01; P-51 channels 21, 52, 36, 68 (predicted by the V13 rule for
08 00 14); 1-byte status d0/e0 and empty replies ~489 us after control frames. No recording captures the first
operational frames right after a P-51 bind, so the bind-to-flight hand-over itself is not observed for the P-51.

## 3. V13 source (objective 4)

SOURCE (`SGF22_nrf24l01.ino` @ `0030585a`, `data/comparison/v13_source_timeline.json`):
- Identity: address `55 id1 00 id3 crc8` (poly 0x07, init 0). For 08 00 14 this gives `550800148f`, which is the
  address seen on the air. id1 and id3 come from the MULTI ID; id1 is not fixed.
- A0 every 15,910 us. After each A0 the code polls TX-done at 125 us, then every 25 us up to 600 us, then opens a
  700 us RX window. An ACK is any zero-length, CRC-valid enhanced frame on the bind address.
- On ACK: A1 starts 100 us after the listen ends, that is **0.93-1.40 ms after the acked A0**, then repeats every
  15,910 us. Exactly 14 A1s are sent; flight starts with the 14th. RX is off for the whole A1 phase.
- No ACK: A0 continues until the radio ends bind; flight then starts with no A1 at all.
- The `debugln("F35 bind ACK detected")` sits in the time-critical path before the 100 us return.

## 4. Earliest demonstrable divergence (objective 5)

Everything up to and including the ACK matches (channel, address, A0 payload, period, PID behaviour, enhanced
framing). **The earliest point where V13's source and the stock recordings disagree is the A0→A1 hand-over:** V13
leaves A0 about 1 ms after the first ACK it recognises and moves its A1 burst off the A0 grid by 0.93-1.40 ms; the
stock transmitter sends at least two more A0s and keeps A1 on the A0 grid. The second divergence follows at once:
stock A1 continues through the aircraft's 50/51 replies, V13 cannot hear them and stops after 14.

This is a source-versus-stock divergence. Whether a failed P-51 bind diverges there, or earlier (no ACK recognised),
can only be read from the missing V13 run logs.

## 5. Ranked hypotheses (objective 6)

Full text, support and contradictions: `data/comparison/hypotheses.json`.

1. **Transition timing (A0→A1).** For: the divergence in section 4 is real and specific. Against: the F-35 binds with
   the same code, and only one stock trace shows the hand-over. Effect on the P-51: SPECULATION.
2. **ACK not recognised.** V13's RX opens only after TX-done is polled plus radio settling; the source's own bench note
   says a 9-byte flight TX can take ~502 us, while stock replies land ~480 us after the slot. If no ACK is seen, V13
   enters flight with no A1, which the F-35 may tolerate and the P-51 may not. Against: timestamp semantics are
   unknown, so the margin cannot be measured from recordings. SOURCE + INFERENCE.
3. **Confirmation (50/51).** Stock ends bind on the aircraft's confirmation, V13 on a fixed count. Against: in the only
   P-51 trace the 51 came at A1 index 6, well inside 14. Weakened for the P-51 specifically.
4. **Identity.** All three stock identities seen start with 0x08; V13 takes that byte from the MULTI ID. Against: the
   F-35 accepts the V13 identity 2F 00 6A; three samples is thin. A STOCK_HANDSHAKE run with 08 00 14 would settle it.
5. **Hopping / operational.** Against: channels, order, payload and neutral bytes all match; the 0.25 % period gap is
   within the uncalibrated clock. Weak.
6. **Diagnostic instrumentation.** USB logging inside the bind path could move the 100 us A1 return. Cannot be judged
   without the diagnostic source. SPECULATION.

Existing hypothesis challenged: the 50/51 first byte is not tied to a transmitter identity (section 2.3). The earlier
idea that the stock "keeps sending A0 after the first ACK" still holds, but only one trace shows it.

`data/comparison/log_discrimination_table.csv` lists, for each hypothesis, the log line that would confirm or reject
it (ACK count per attempt, number of A1 sent, ACK-to-A1 time, 50/51 seen, status replies after bind, USB loss).

## 6. Recommended next action

**Read the existing V13 / STOCK_HANDSHAKE diagnostic logs and the `codex/p51-v13-experiment` source before anything
else.** This is not a new capture: the logs already exist on the bench machine or in Codex's local workspace. Every
ranked hypothesis turns on fields those logs already contain (was an ACK recognised, how many A1 were sent and when,
did a 50/51 arrive, did status replies follow). The scripts here take them as soon as they are supplied; only a
parser for the diagnostic log format needs adding.

**Firmware changes are not warranted yet.** The Codex prompt below is for use only after the logs confirm H1 or H3.

## 7. Limits

No failed-run record; no calibrated clock; reply direction inferred from timing and size; first P-51 operational
frames after bind never recorded; R2 bind capture lost 1,170 USB bytes; P-51 stock sample is two sessions with one
visible hand-over. P050's manifest mismatch is a documented privacy edit, not corruption.

## 8. Codex handoff (conditional)

```
Context: SAYZON P-51 does not bind with V13 (SGF22 F35 sub-protocol, avgbob/DIY-Multiprotocol-TX-Module
0030585a). Read P51_DIAGNOSTIC_FORENSIC_REPORT.md sections 2-5 and data/comparison/*.csv first. Use this prompt
only if the V13 diagnostic logs show the ACK is recognised but the bind still fails (H1/H3).

Task (diagnostic variant only, separate branch, no change to V10/V11/V13 releases or PRs #1231/#1235):
1. After the first recognised empty ACK, keep sending A0 for 2 more 15,910 us slots (configurable 0-4).
2. Keep A1 on the A0 grid: schedule the first A1 at the next A0 slot boundary, not 100 us after the listen.
3. During A1, open the same RX window as for A0 and record any 6-byte 5x 00 00 id1 00 id3 frame with its slot index.
4. End A1 either after the fixed count (current 14) or N slots after a 0x51 reply (N configurable, default 3),
   selectable at build time; log which rule ended bind.
5. Log per attempt: ACK slot, A0 slots after ACK, A1 slots sent, 50/51 slots, first status reply in flight.
Keep the F-35 path byte-identical when the option is off. Do not change identity derivation, hop selection or
payload layout. Provide a host-side test against the stock timelines in data/bind/.
```
