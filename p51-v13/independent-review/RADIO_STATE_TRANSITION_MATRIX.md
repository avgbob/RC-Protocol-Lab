# Radio-state transition matrix: F35 V13 and the P51 diagnostic

Date: 2026-12-21 (UTC). Independent review in Claude. Analysis only: nothing was built, flashed or transmitted.

**Pinned sources**

| Item | Commit / blob |
|---|---|
| Diagnostic under review | RC-Protocol-Lab `76d1f7c57a55da1d6c5e7cd4d42d96aeeb6e54a7`, `p51-v13/buildsrc/Multiprotocol/` |
| Original diagnostic | `bcb056cc34bed0dfd59768eaa9989cdefae98540` (same radio code; differs only in USB service, see logger audit) |
| Working F35 V13 | DIY-Multiprotocol-TX-Module `0030585a9302fcad39c986c70af89b88bbd3eb58`, `Multiprotocol/SGF22_nrf24l01.ino` |
| `XN297_EMU.ino` | Blob `9cea671f7239826e25d68b141897a5302b5dda6e`. Byte-identical in V13 and in the diagnostic (checked with `git hash-object` and `diff`). |
| `Pins.h` | Identical in V13 and in the diagnostic after newline normalisation |
| Post-pin commits seen | `92f14ea`, `80a675f` (2026-12-21 01:53 UTC, same branch). Noted where they change a conclusion; not reviewed in full. |

**Evidence labels:** SOURCE (read from the pinned files), MEASURED (bench data already in the repository, cited), MODEL (output of the independent executable model in `tests/`), INFERENCE (argued from the above), HYPOTHESIS (consistent with the evidence but not shown).

---

## 1. The contradiction: what `TXRX_OFF` does

**Verdict: Codex's audit claim at `76d1f7c` is wrong. `TXRX_OFF` is a real power-down.**

The claim in `INDEPENDENT_AUDIT_FOLLOWUP.md` at `76d1f7c` was that the nRF branch of the `TXRX_OFF` helper writes PWR_UP|PRIM_RX.

SOURCE, `XN297_EMU.ino` lines 164–197 (nRF branch, selected because `XN297_Configure(…, XN297_1M)` forces `XN297_NRF`):

```c
NRF24L01_WriteReg(NRF24L01_07_STATUS, RX_DR|TX_DS|MAX_RT);   // 171-173: always, every mode
if(mode==TXRX_OFF)                                             // 174
{
    NRF24L01_WriteReg(NRF24L01_00_CONFIG, 0);                  // 176: PWR_UP=0, PRIM_RX=0
    NRF_CE_off;                                                // 177
    return;                                                    // 178: cur_mode is NOT updated
}
```

- The generic `NRF24L01_SetTxRxMode(TXRX_OFF)` (`NRF24l01_SPI.ino` 218–222) also powers down. It writes CONFIG=EN_CRC (0x08), and the F35 path never calls it.
- No code path in either file writes PWR_UP|PRIM_RX for `TXRX_OFF`.
- Codex corrected this after the pin. Commit `92f14ea`/`80a675f` now says: "`TXRX_OFF` clears STATUS, writes CONFIG=0 and lowers CE. It is a real radio power-down." The CE half of that sentence needs the next correction.

**CE is never driven on this hardware.** SOURCE: `Pins.h` lines 254–255, STM32 branch:

```c
#define NRF_CE_on
#define NRF_CE_off
```

Both macros are empty, so every `NRF_CE_off`/`NRF_CE_on` in the driver compiles to nothing. CE is held active by the board. The calibration report states the same thing ("CE is held active on the IRX4 Plus").

Consequences:
- With CONFIG = PWR_UP and PRIM_RX = 0, writing a payload starts a transmission immediately.
- With CONFIG = PWR_UP|PRIM_RX, the radio is actively receiving.
- No standby-I state exists on this board. "PTX with an empty FIFO" means standby-II.

**`cur_mode` has no functional effect.** It only guards a `delayMicroseconds(130)` that is commented out. It is not updated on `TXRX_OFF`.

## 2. Primitive operations (SOURCE)

| Call | SPI operations in order | CONFIG after | STATUS | FIFO |
|---|---|---|---|---|
| `XN297_SetTxRxMode(TX_EN)` | W STATUS=0x70; FLUSH_TX; W CONFIG=0x02 | 0x02 (PTX) | RX_DR, TX_DS and MAX_RT cleared | TX flushed |
| `XN297_SetTxRxMode(RX_EN)` | W STATUS=0x70; FLUSH_RX; W CONFIG=0x03 | 0x03 (PRX, receiving because CE is active) | cleared | RX flushed |
| `XN297_SetTxRxMode(TXRX_OFF)` | W STATUS=0x70; W CONFIG=0x00 | 0x00 (power-down) | cleared | **not** flushed |
| `XN297_SendPayload` (via `WriteEnhancedPayload`) | W STATUS=0x70; FLUSH_TX; W_TX_PAYLOAD (17 bytes for A0/A1, 18 for flight) | unchanged | cleared | 1 packet; TX starts if CONFIG=0x02 |
| `XN297_IsPacketSent` | R STATUS, test TX_DS | unchanged | unchanged (read only) | unchanged |
| `XN297_IsRX` | R STATUS, test RX_DR | unchanged | unchanged | unchanged |
| `XN297_SetPower` | W RF_SETUP, only if the power level changed | unchanged | unchanged | unchanged |
| `XN297_SetTXAddr` / `SetRXAddr` (in `F35_start_flight`) | W SETUP_AW=0x03, W TX_ADDR (same preamble bytes); W RX_ADDR_P0, W RX_PW_P0 | unchanged | unchanged | unchanged |

**Every mode call clears STATUS first.** So TX_DS from the previous transmission can be read only until the next `SetTxRxMode` or `SendPayload`. It stays latched until then: no other code touches STATUS.

`EN_AA=0`, `SETUP_RETR=0` and `EN_CRC=0` (`NRF24L01_Initialize`; the XN297 emulation computes its own CRC). TX_DS therefore means only that the radio shifted the packet out (section 9).

## 3. Measured physical behaviour of the installed radio

The task warns against assuming Nordic datasheet timing. The repository has direct bench evidence for this module: `research/F35_TIMING_CALIBRATION_20261217/REPORT.md`, MCU-side times.

| Quantity | Value | Basis |
|---|---|---|
| SEND entry to end of payload write ("launch") | 175–189 µs | MEASURED, report 5.3 |
| Launch to TX_DS visible, from power-down | 318 µs (50 %), 322 µs (100 %) | MEASURED, report 5.4 |
| TX_DS edge relative to the slot deadline | W500–509 | MEASURED; 134,000 cold slots at W520 with 0 missed checks and 0 timeouts |
| Reply RX_DR visible after SEND entry | 930–940 µs | MEASURED, report 5.8 |
| PTX standby between slots ("K=1") | Aircraft stopped acknowledging from the first slot; the effect outlasted the run | MEASURED once, mechanism untested, report 5.9 |

INFERENCE: 318–322 µs equals the datasheet TX settling time (130 µs) plus the on-air frame.

The frame is 1 preamble + 5 address + 18 payload bytes = 24 bytes, or 192 µs at 1 Mbps. A Nordic part leaving power-down would add a crystal start-up of up to 1.5 ms (Tpd2stby), and nothing of that size is visible. Either the installed radio starts much faster, or its "power-down" is shallower.

`NRF24L01_SetPower` sets an "Si24r01 full power" bit, which suggests a clone. Which chip is fitted is not established.

**What this means for cold starts:**
- A transmission from CONFIG=0x00 completes about 500 µs after the slot deadline on this module.
- Every V13 flight and A0 transmission starts from power-down.
- Cold-start latency is the measured normal case, not a risk.

## 4. Working F35 V13: A0 acquisition (SOURCE `0030585a` lines 438–484)

T0 = scheduled A0 deadline. The diagnostic's A0 path is the same apart from event records.

| t (scheduled) | Callback | Operations | CONFIG | STATUS / completion | Next return |
|---|---|---|---|---|---|
| T0 | `ACQUIRE_SEND_A0` | SetPower (bind power `NRF_POWER_0`), TX_EN, SendPayload(A0) | 0x00→0x02 (cold) | cleared twice; TX starts at the payload write | 125 |
| T0+125 | `ACQUIRE_WAIT_TX` | R STATUS | 0x02 | TX_DS? | 25 per poll until 600 |
| | | The 125 µs callback really runs about 55 µs late, because the send callback takes about 180 µs (MEASURED launch). `F35_elapsed` is a scheduled offset, not elapsed time (MODEL E5). | | | |
| T0+b (b≈500–525) | TX_DS seen | RX_EN | 0x02→0x03 | TX_DS **cleared**: completion evidence erased by design | 700 |
| T0+600, no TX_DS | timeout | none. **No power-down:** the radio stays PTX and the transmission continues | 0x02 | — | 15,910−600 |
| T0+b+700 | `ACQUIRE_LISTEN` | R STATUS; if RX_DR then R_RX_PAYLOAD (4 bytes); TXRX_OFF | 0x03→0x00 | ACK = zero-length, CRC-valid frame | ACK: **100** (A1 #1); otherwise 15,910−elapsed |

`debugln("F35 bind ACK detected")` sits before `return 100` (line 475). In the P51 build `_MyConfig.h` redefines `debugln` as empty, and the string is absent from the shipped binary (checked). It costs nothing there.

## 5. Working F35 V13: A1 confirmation (lines 486–491)

| A1 # | Starts from | Operations | CONFIG | Observations | Return |
|---|---|---|---|---|---|
| 1 | Power-down, 100 µs after the ACK listen | SetPower, TX_EN, SendPayload(A1) | 0x00→0x02 | none | 15,910 |
| 2–14 | **PTX standby-II**, left powered by the previous A1 (CE active, FIFO empty) | TX_EN (clears the previous A1's TX_DS unread, FLUSH_TX, CONFIG 0x02→0x02), SendPayload | 0x02→0x02 | none: no poll and no RX | 15,910 |
| 14 | as above | after the payload write, `F35_start_flight`: SETUP_AW, TX_ADDR, RX_ADDR_P0 and RX_PW_P0 written **while A1 #14 is settling or on air** (TX values unchanged) | 0x02 | none | 15,910 |
| first flight frame | **PTX standby-II** (warm) | RF_CH (hop 0), SetPower (bind power → flight power), TX_EN, SendPayload | 0x02→0x02 | TX_DS polled at 520 | 520 |

Facts that matter later:
- A1 #2–14 and the first flight frame are the **only** V13 transmissions not launched from power-down.
- Between A1 slots the radio sits powered in PTX for about 15.9 ms with CE active. That is the same radio state as the K=1 condition (section 3).
- The TX_DS of A1 #k stays latched for about 15.9 ms until A1 #k+1's `TX_EN` clears it, so it can be read without changing anything (MODEL test `test_tx_ds_of_each_v13_a1_is_still_latched_at_next_callback`: 14/14, identical write sequence).

## 6. Working F35 V13: operational transmission and telemetry (lines 493–507)

| t | Callback | Operations | CONFIG | Notes | Return |
|---|---|---|---|---|---|
| Tn | `FLIGHT_SEND` | RF_CH on even packets, SetPower, TX_EN, SendPayload (9-byte control) | 0x00→0x02 (cold) | launch at about 180 µs | 520 |
| Tn+520 | `FLIGHT_WAIT_TX` | R STATUS | 0x02 | TX_DS seen at the first check in 134,000/134,000 measured slots | 700 (TX_DS) or 95-µs polls up to 600 |
| | | if TX_DS: RX_EN | 0x02→0x03 | TX_DS cleared | |
| | | timeout at 600: no RX, **no power-down** | 0x02 | | 3,970−600 |
| Tn+1,220 | `FLIGHT_LISTEN` | R STATUS; if RX_DR then R_RX_PAYLOAD (5 bytes) and telemetry decode; TXRX_OFF | 0x03→0x00 | reply RX_DR at about 930–940 µs (MEASURED) | 2,750 |

Every V13 transition into PTX comes either from power-down or, in the A1 phase, from PTX itself. V13 never switches from active PRX to PTX: each RX window ends with `TXRX_OFF`. MODEL test `test_no_path_switches_prx_to_ptx_without_power_down` covers V13 and all nine diagnostic presets.

## 7. Diagnostic at `76d1f7c`

### 7a. RX00, RX01, RX02 (and RX05): confirmation without listening (SGF22 lines 705–750)

| A1 # | Starts from | Operations | CONFIG | Observation | Return |
|---|---|---|---|---|---|
| 1 | power-down (100 µs after the listen) | record A1_SEND, SetPower, TX_EN, SendPayload | 0x00→0x02 | — | 125 |
| | `CONFIRM_WAIT_TX` | R STATUS every 25 µs from 125 to 600 | 0x02 | A1_TX_DONE(b) | |
| | TX_DS seen | **TXRX_OFF** | 0x02→0x00 | STATUS cleared | 15,910−elapsed |
| | 600 with no TX_DS | record A1_TX_TIMEOUT, **TXRX_OFF**: powers down a transmission that may still be running | 0x02→0x00 | | 15,910−elapsed |
| 2–N | **power-down** | as A1 #1 | 0x00→0x02 | | |
| last | as above | `F35_start_flight` runs after TX_DS (or the timeout) with the radio powered down | 0x00 | | 15,910−elapsed |
| first flight frame | **power-down** | as V13 flight | 0x00→0x02 | | 520 |

The A1 start times are unchanged: the scheduler adds return values to the compare register, and every path returns `15,910 − elapsed`. Five things differ from V13:

1. Inter-A1 radio state: power-down instead of PTX standby-II.
2. The first flight frame starts cold instead of warm.
3. A transmission still running at 600 µs is cut off. V13 never interrupts an A1.
4. The `start_flight` register writes are moved out of A1 #14's airtime.
5. Up to 19 extra polling callbacks per A1, about 15 at the measured completion time. These use CPU time only; STATUS reads do not change state.

MODEL E6:

```
v13    RX00  A1#1=00 A1#2+=[02]  first CTRL=02
diag   RX00  A1#1=00 A1#2+=[00]  first CTRL=00
```

### 7b. RX03, RX04, RX06: confirmation listening (lines 724–768)

| Step | Operations | CONFIG |
|---|---|---|
| after the ACK | RX03: A1 #1 after 100 µs. RX04/06: two more A0 cycles (A0_POST_ACK), then A1 #1 on the A0 grid. RX address set to the bind address, RX_PW=10. | 0x00 |
| A1 #k send | record, TX_EN, SendPayload | 0x00→0x02 (always cold) |
| polls | R STATUS, 125–600 µs | 0x02 |
| TX_DS | record A1_TX_DONE; RX_EN | 0x02→0x03 |
| +700 | `CONFIRM_LISTEN`: R STATUS; if RX_DR then R_RX_PAYLOAD (10 bytes) and bounded decode; **TXRX_OFF** | 0x03→0x00 |
| timeout | record; TXRX_OFF (no listen) | 0x02→0x00 |

The RX window covers the slot's reply time: it opens at about TX_DS + 130 µs (about 650 µs) and closes at about 1,225 µs. Replies become visible at about 930–970 µs (MEASURED for flight; 6-byte replies are about 40 µs longer). This path never switches from PRX straight to PTX.

### 7c. RX07, RX08: operational-only reconnect (lines 583–589)

`F35_init` records IDENT and RECONNECT, then calls `F35_start_flight`. There is no A0 or A1.

The radio is in the post-init state CONFIG=0x0E (`NRF24L01_Initialize` → `NRF24L01_SetTxRxMode(TX_EN)`). The first `TX_EN` writes 0x02.

Every later slot is the V13 flight cycle of section 6 with identical register traffic. V13 takes the same path when bind is not in progress (`if(!IS_BIND_IN_PROGRESS) F35_start_flight()`).

The only additions are FLIGHT_START and OP_REPLY records. Their callback cost is a few µs and has not been measured.

### 7d. Summary

| Path | Radio state between confirmation slots | First flight frame | PRX→PTX without power-down | TX interrupted at 600 µs | TX_DS of A1 observable |
|---|---|---|---|---|---|
| V13 | PTX standby-II, powered | warm | never | never | latched for about 15.9 ms but never read |
| Diag 76d1f7c RX00/01/02/05 | power-down | cold | never | yes | yes, by polling |
| Diag 76d1f7c RX03/04/06 | power-down (after the RX window) | cold | never | yes | yes, by polling |
| Diag 76d1f7c RX07/08 | — (no A1) | same as V13's non-bind start | never | — | — |
| Post-pin 80a675f RX00/01/02/05 | PTX standby-II (V13 restored) | warm | never | never | **no** (deliberately unobserved) |
| Post-pin 80a675f RX03/04/06 | **power-down** | cold | never | yes | yes |
| Proposed (section 8) | PTX standby-II in every preset except RX09 | warm | never | never | yes: one read-only STATUS access per slot |

## 8. Why V13 tolerates its power-downs, and whether the diagnostic adds a cold-start problem

**Why V13 tolerates them.** In V13 power-down is the normal state between transmissions, not an exception.
- Every A0 and every flight frame launches from CONFIG=0x00.
- On this module the measured completion (W500–509) leaves 11–20 µs of margin to the single 520 µs flight check and about 90 µs to the 600 µs limit.
- The calibration campaign had 0 timeouts in 134,000 cold slots.
- The physical start-up penalty that a Nordic datasheet would predict is not visible (section 3).

**Does the diagnostic introduce a cold-start timing problem?** Not on the evidence available.
- A diagnostic A1 is a cold start of the same 17-byte frame, on the same channel (28), at the same bind power, as every A0. A0s complete in all recorded diagnostic runs.
- MODEL: with the measured 500 µs completion, 14/14 (or 28/28) A1_TX_DONE are seen at b = 500. The 600 µs timeout is never reached.
- INFERENCE: the historical CONFIRM_LISTEN run cannot be explained by cold start either. Its A1 #1 completed, and it was the coldest A1 (100 µs after a power-down). Only A1 #2–14 timed out.

What the diagnostic does change is the **state** between A1 slots, not the start-up timing. Whether that state matters to the aircraft is open. The only measurement of "PTX standby between slots" on this module and aircraft family is K=1, and it coincided with a complete and persistent loss of acknowledgements on the F-35.

That is a reason to keep an explicit power-state contrast (a cold-A1 preset). It is not a reason to believe the diagnostic broke anything.

**The historical 13 A1 TX timeouts.** HYPOTHESIS: the image is not available, so this cannot be checked. One mechanism reproduces the exact pattern (A1 #1 completes; A1 #2–14 all time out): the old image did not power down after its A1 listen or its timeout, and the installed radio does not transmit after a PRX→PTX switch while CE stays active.

MODEL test `test_hypothetical_prx_to_ptx_failure_reproduces_historical_confirm_listen_pattern` gives 14 sent, 1 done, 13 timeouts under those two assumptions, and 14/14 done for the pinned source under the same radio assumption.

It also fits K=1, which left the radio switching from the RX window to PTX standby without a power-down. It does not explain K=1's failed cold first slot.

USB printing inside callbacks, which `DIAGNOSTIC_AUDIT.md` proposed, cannot clear a latched TX_DS. It can delay a poll but not hide a completion. **This hypothesis is testable on the bench without an aircraft** (bench plan T4).

## 9. TX completion, aircraft acknowledgement and binding acceptance are different events

| Event | What establishes it | What it does **not** establish |
|---|---|---|
| TX_DS (A0_TX_DONE, A1_TX_DONE) | The transmitter's FIFO packet was shifted out (EN_AA=0, no retransmit) | That anything was radiated at the expected power or frequency, or that anything received it |
| Empty ACK (ACK_EMPTY) | The aircraft received the A0 and answered on the bind address with a zero-length, CRC-valid frame in the 700 µs window | That it accepted the identity in the A0 payload for storage |
| A1_REPLY 50/51 with an echo | The aircraft decoded an A1 and echoes identity bytes 5–7 (stock: 50 then 51). V13 never listens for these. | That the bind is complete, or that it persists |
| OP_REPLY (1-byte status) | The aircraft answers flight frames at the transmitter's address and hops | That the aircraft acts on the controls. It also cannot tell a fresh bind from a stored identity that happens to match: RX00/RX08 use the stock identity 08 00 14. |
| Binding acceptance | OP_REPLY after a bind **plus** control response **plus** reconnection to the new identity after a power cycle without a rebind | — |

## 10. Reproduction

- `tests/p51_sim.py` ports the functions above line by line.
- `tests/test_p51_independent.py` covers SourceFacts (4 tests), RadioState (9) and Logger (14).
- `tests/run_experiments.py` E6 prints the CONFIG each transmission starts from.

Commands, exit codes and outputs are in `EXECUTION_RESULTS.md`.
