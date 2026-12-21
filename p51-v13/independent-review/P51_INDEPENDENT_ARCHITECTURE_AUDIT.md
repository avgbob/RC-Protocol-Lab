# P51 diagnostic: independent architecture and radio-state review

- **Date:** 2026-12-21 (UTC).
- **Reviewer:** Claude, working directly. Nothing was delegated.
- **Scope:** RC-Protocol-Lab branch `codex/p51-configurable-diagnostic-audit` at pinned commit `76d1f7c57a55da1d6c5e7cd4d42d96aeeb6e54a7`.
- **Compared with:** the original diagnostic `bcb056cc34bed0dfd59768eaa9989cdefae98540` and the working F35 V13 at DIY-Multiprotocol-TX-Module `0030585a9302fcad39c986c70af89b88bbd3eb58`.
- **Post-pin commits:** `92f14ea` and `80a675f` (2026-12-21 01:53 UTC) were checked only for whether they close a finding.
- **What was done:** no production firmware was changed; nothing was flashed, transmitted, merged or published.

| Deliverable | Content |
|---|---|
| `RADIO_STATE_TRANSITION_MATRIX.md` | Phase 1 in full |
| `LOGGER_TIMING_AND_INTEGRITY_AUDIT.md` | Phase 3 |
| `P51_CAUSAL_HYPOTHESIS_MATRIX.md` | Phase 5 |
| `MINIMAL_BENCH_VALIDATION_PLAN.md` | Phase 6 |
| `CODEX_ACTIONABLE_FINDINGS.md` | Prioritised list for Codex |
| `EXECUTION_RESULTS.md`, `tests/`, `logs/` | Phase 4 |

## Executive summary

1. **`TXRX_OFF` is a real power-down (CONFIG=0).** Codex's claim at the pin was wrong; it was corrected after the pin.
   - CE is never driven on this board: the STM32 `NRF_CE_on` and `NRF_CE_off` macros are empty.
   - Every "CE low/high" step in the driver, and in Codex's description, is a no-op.
   - So mode changes take effect at the CONFIG write, and a payload write starts a transmission at once.

2. **Power-down is V13's normal inter-slot state, and on this module it costs no measurable start-up time.**
   - Every A0 and flight frame launches from power-down.
   - Measured on the repository's bench: TX_DS at W500–509, 0 timeouts in 134,000 cold slots.
   - The diagnostic does not add a cold-start timing problem.
   - What it changed at the pin was the radio *state* between A1 slots. V13 leaves the radio powered in PTX standby between A1 #2–14, and the diagnostic powered it down.

3. **Only one measurement on this aircraft family bears on that state, and it bears hard.**
   - The calibration's K=1 condition (PTX standby between slots) stopped all F-35 acknowledgements.
   - The only P-51 diagnostic run with content shows A1 #1 completing and A1 #2–14 never completing.
   - A PRX→PTX switch without a power-down reproduces that pattern exactly in the model.
   - Neither V13 nor the pinned diagnostic ever makes that switch.
   - Inter-A1 radio state (H6) therefore needs an explicit control.

4. **The post-pin restoration (`80a675f`) is right for RX00/01/02/05 but leaves a new confound.**
   - The listening presets still power down between A1s, so RX02 versus RX03 now differs in two factors.
   - The fix is small: no power-down on timeout; after the window, `TXRX_OFF` then `TX_EN`.

5. **A1 completion can be observed with no change to radio state.**
   - TX_DS stays latched until the next A1's `TX_EN`.
   - One read-only STATUS access per slot gives 14/14 evidence with a write sequence identical to V13 (model-verified).

6. **The logger has one P0 integrity defect, introduced at the pin.**
   - Records made before the port opens are discarded and reported as overflow, so every capture is labelled "DATA LOSS".
   - RX07/RX08 cannot be classified under the instructed procedure.
   - Separately, the "at most two calls per interval" analysis is wrong: the loop allows many more.
   - The real deadline condition is that a single service call stays under 1,500 µs.

7. **Hypotheses.**
   - Nothing yet shows that unmodified V13 fails on the P-51 *with the stock identity*.
   - The cheapest decisive steps are RX08 (stock identity, reconnect, no bind) and then RX00 (stock identity, exact V13).
   - Identity, count, timing and power-state contrasts come after those.

## Phase 1: radio-state forensic audit

Full traces for all six paths are in `RADIO_STATE_TRANSITION_MATRIX.md` sections 4–7. Each lists CONFIG, PWR_UP, PRIM_RX, CE, STATUS, FIFO operations, `cur_mode`, scheduled delays and completion checks.

Main points:
- `cur_mode` only guards a commented-out 130 µs delay. It has no effect and is not updated on `TXRX_OFF`.
- Every mode call clears STATUS first. A completion can be read only until the next mode call or payload write.
- `F35_elapsed` is a scheduled offset. The first bind poll always runs about 55 µs late, because the measured send path takes about 180 µs against the 125 µs return.
- V13 cuts nothing short on a TX timeout: it neither powers down nor listens. The `76d1f7c` diagnostic powers down on timeout and can truncate a late transmission.
- In V13, `F35_start_flight`'s address writes land while A1 #14 is in settling or on air (unchanged TX values). In the diagnostic they land after completion.
- Transmitter-side TX_DS, aircraft ACK, 50/51 confirmation, operational replies and binding acceptance are separated in matrix section 9.
  - OP_REPLY at the stock identity cannot tell a fresh bind from a stored one. RX00/RX08 need the RX08-first ordering in the bench plan.

## Phase 2: experimental validity

### Matrix as built at `76d1f7c`

`verify_stage1.py` output; validity is this review's assessment.

| Preset | Identity (row/order) | A1 | Listen | Grid | Reconnect | Isolates | Valid at 76d1f7c | Valid at 80a675f |
|---|---|---|---|---|---|---|---|---|
| RX00 | 08 00 14, stock (3/0) | 14 | — | — | — | V13 with the stock identity | No: cold A1s (5 differences, matrix 7a) | Yes (warm, exact) |
| RX01 | 09 00 13 (3/0) | 14 | — | — | — | identity | No | Yes |
| RX02 | 09 00 13 (3/0) | 28 | — | — | — | A1 count | No | Yes |
| RX03 | 09 00 13 (3/0) | 28 | yes | — | — | listening, 50/51 | Partly: cold between A1s | Confounded with RX02 (power state) |
| RX04 | 09 00 13 (3/0) | 28 | yes | yes | — | stock hand-over (2 extra A0 + grid) | Partly | Partly; versus RX03 fine once both are fixed |
| RX05 | 41 00 0F (0/0) | 14 | — | — | — | novel identity on another row | No | Yes |
| RX06 | 41 00 0F (0/0) | 28 | yes | yes | — | combined | Partly | Partly |
| RX07 | 09 00 13 | 0 | — | — | yes | stored novel identity | Radio: yes. Recorder: no (C1). | Recorder: no |
| RX08 | 08 00 14 | 0 | — | — | yes | stored stock identity, operational link | Radio: yes. Recorder: no (C1). | Recorder: no |

**RX00–RX02 as positive controls.** At the pin they did not reproduce V13's confirmation. They added:
1. A power-down between A1s.
2. A cold first flight frame.
3. Power-down truncation of any A1 still transmitting at 600 µs.
4. Relocated address writes.
5. Up to 19 polling callbacks per A1 (about 15 at the measured completion time).

A success or failure in RX00 could not be attributed to V13 behaviour. Codex's restoration at `80a675f` fixes this for RX00/01/02/05. The model confirms the write sequence equals V13 apart from records.

### The answers asked for

| Question | Answer |
|---|---|
| Can A1 completion be observed without changing radio state? | **Yes.** TX_DS is latched and nothing in the exact path touches STATUS until the next `TX_EN`. One SPI read (2 bytes, about 4 µs) at the next A1 callback, and at the first flight send for the last A1. |
| Can STATUS be inspected before later operations clear it? | **Yes**, at those two points. That is the last moment before `XN297_SetTxRxMode` writes 0x70. |
| Can passive observation replace intrusive polling? | **Yes, for completion.** It cannot give latency, only "completed within the 15.9 ms slot". Latency is already characterised for this module (W500–509), so polling adds nothing that is not known. |
| Can the original A1 timing and transitions stay unchanged? | **Yes.** The write list stays identical to V13 (model). The A1 start times come from the compare register and do not depend on the extra read. |
| How should deliberately unobserved completion be classed? | As its own class, `unobserved`, never folded into success or failure, and never a data-integrity problem. With the passive read: `latched`, `not_latched` (negative bind inference invalid) or `unobserved` (logging off or capture boundary). The pinned recorder wrongly reports an exact-V13 run as "Confirmation delivery is unverified … Do not use this run as a negative binding test" (test). `80a675f` adds `deliberately_unobserved`, but C3 removes the need for it. |
| Is an additional preset genuinely necessary? | **One:** RX09 = RX00 with power-down after each A1. It is the only contrast for H6, the only hypothesis with a measured effect on this family (K=1). It goes in the same image and runs only if RX00 fails. Nothing else is needed. |

### Smallest correction, listening presets

`SGF22_nrf24l01.ino` 724–768 at `80a675f`:

```c
// CONFIRM_WAIT_TX, timeout branch: record only. V13 never interrupts an A1.
p51_log(A1_TX_TIMEOUT, ...);
/* no XN297_SetTxRxMode(TXRX_OFF) here */

// CONFIRM_LISTEN, after reading the window:
XN297_SetTxRxMode(TXRX_OFF);   // existing: power-down (the transition V13 uses before every TX)
XN297_SetTxRxMode(TX_EN);      // new: PTX standby-II, V13's inter-A1 state; never PRX->PTX directly

// CONFIRM_A1 entry, every preset with an A1 before (C3):
if(a1_sent) p51_log(A1_TX_LATCHED, index-1, NRF24L01_ReadReg(NRF24L01_07_STATUS) & _BV(NRF24L01_07_TX_DS), 0);
```

RX09 uses the `76d1f7c` behaviour (power-down after each A1) with RX00's parameters.

## Phase 3: USB logger architecture

See `LOGGER_TIMING_AND_INTEGRITY_AUDIT.md`. Short version:

| Item | Assessment |
|---|---|
| Worst-case production | 251.9 records/s in flight (OP_REPLY only); bind about 251/s |
| Length distribution | Real lines 24–45 bytes, OP_REPLY 34–39; 9.8 kB/s. The 82-byte worst case is not reachable with real field values. |
| Record boundary, partial writes | Correct |
| Backpressure | About 260 ms of full-rate replies are absorbed (CDC 255 B + 63 records) |
| Disconnect / reconnect | **P0 (C1).** Pre-connection discard. **P1 (C6).** The in-flight line is lost uncounted, and its stale CDC prefix is spliced into the next line. |
| Overflow accounting | Sequence gaps are complete. LOG_OVERFLOW and LOG_METRICS are deferred indefinitely under load (C5). |
| `snprintf` cost, USB interrupts, `Update_All` | Unmeasured. Measure with TCNT1 counters (C5). |
| RF deadline protection | Holds if one call stays under 1,500 µs. The two-call budget is not the real bound (C4). |
| Existing implementations | The direct `usb_cdcacm_tx` primitive (HOPDIAG-NG, HOPDIAG) is the right one. No new architecture. |
| Binary records | Not justified unless measured service time exceeds about 300 µs |

## Phase 4: independent executable verification

See `EXECUTION_RESULTS.md`.
- The repository's checks: 5 stage scripts plus 16 unit tests, all exit 0.
- The independent suite: 27 tests, exit 0, of which 7 are characterisation tests that pass because the defect is present.
- The model ports the source line by line. Assumptions are named. Nothing is an MCU measurement.

## Phase 5: revisit the original P51 failure

See `P51_CAUSAL_HYPOTHESIS_MATRIX.md`.

The P-51 acknowledged an A0 carrying a generated identity, so any identity filtering acts after acquisition.

Ordering by cost and decisiveness:
1. **RX08:** stored stock identity, writes nothing to the aircraft.
2. **RX00:** unmodified V13 bind at the stock identity.
3. **RX01 and RX07/RX08:** novel identity accepted, and whether it persists.
4. **Only if needed:** RX09 (power state), RX03/RX04 (hand-over and 50/51), RX02 (count).

## Phase 6: minimal hardware validation

See `MINIMAL_BENCH_VALIDATION_PLAN.md`:
- One flash.
- Transmitter-only steps first, using SPI logic-analyzer transcripts plus firmware counters, with no aircraft.
- Measurable acceptance criteria for:
  - logger time (≤500 µs target, ≤1,300 µs hard);
  - lateness (logging on ≤ off + 5 µs);
  - USB throughput (≥15 kB/s, 200 ms pause with 0 drops);
  - completeness (all loss accounted for);
  - confirmation fidelity (SPI write sequence identical to V13, 14/14 latched).
- Then at most four to eight aircraft power cycles, ordered so that it stops at the first decisive result.

## Where this review disagrees with Codex, and where it agrees

| Codex statement | Verdict |
|---|---|
| `TXRX_OFF` keeps PWR_UP\|PRIM_RX (76d1f7c) | Wrong. Corrected post-pin. |
| `TXRX_OFF` "lowers CE" (80a675f) | Wrong on this board: CE is never driven |
| At most two `p51_service` calls per interval; one record per packet maximum | Wrong: the outer loop repeats (model: up to 80 calls) |
| Two calls ≤ 1,000 µs is the timing budget | Not the binding constraint. One call under 1,500 µs is. |
| Discarding the ring while disconnected (76d1f7c) | Regression: every capture is labelled data loss |
| The 5,000 µs gate starved operational USB (bcb056c) | Agree |
| RX00–02 were not exact V13 controls | Agree. The restoration is right, but the listening presets now confound power state. |
| Use the existing nonblocking `usb_cdcacm_tx`; no new USB architecture | Agree |
| Worst-case line 82 bytes | Agree syntactically; real lines are ≤45 bytes |
| The historical CONFIRM_LISTEN timeouts cannot justify a timeout change | Agree. They point to a radio-state transition, not a timeout value (hypothesis, testable without an aircraft). |

## Limitations

- No firmware was compiled or run. Timing figures are either measured values quoted from the repository's calibration report or model outputs.
- The STM32F1 core's USB code is not in the repository. Its behaviour is taken from Codex's quotations.
- The historical CONFIRM_LISTEN source and export are not available. Their description comes from the DeepSeek audit.
- Only one stock P-51 hand-over has been recorded.
