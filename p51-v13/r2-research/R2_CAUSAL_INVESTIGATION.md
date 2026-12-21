# R2 A0 alternation and 32.768 ms timer anomaly: consolidated causal report and handoff

**Scope.**
- Branch: `claude/p51-r2-a0-timer-research`, based on R2 artifact commit 897aca5.
- Firmware analysed: `e41004b8…52e4`.
- Production V13 reference: `0030585a`.
- Offline only. No firmware was changed or built, and nothing was flashed or transmitted.

This document replaces the seven separate reports the request listed. It is one report plus the executable evidence below.

**Labels used:**
- **PROVEN**: follows from compiled code, the board package or the raw hardware capture.
- **STRONG**: strong inference; a statistical or source-level argument with no tested alternative left.
- **MODEL**: a result from the executable model (real firmware, modelled hardware).
- **OPEN**: unresolved.

## 1. Answers

| Question | Answer | Status |
|---|---|---|
| What is the 32,768 µs anomaly? | One full revolution of TIMER2 (16-bit counter, 0.5 µs ticks, ARR 0xFFFF): a scheduler compare deadline is **lost** and the callback runs one revolution later. | PROVEN (arithmetic, compiled code, data) |
| Real delay or timestamp artifact? | **Real delay.** Timestamps come from `micros()` (SysTick), independent of TIMER2. The A0 schedule itself shifts: SEND→SEND becomes 48,678 = 15,910 + 32,768 µs. | PROVEN |
| Mechanism of the loss | Compiled `loop()` (0x8006fbe–0x8006fe0, interrupts disabled) runs `CCR1 += 2·ret` (no preload) → `SR = 0x1E5D` (clears CC1IF) → `diff = uxth(CCR1 − CNT)`. If the counter reaches the new compare value between the CCR1 store and the CNT read, the flag is cleared and `diff == 0`. That is not the "negative → Short CB" case, so the wait loop spins on CC1IF until the next match, 65,536 ticks later. | Path PROVEN in compiled code; that it is the path taken on hardware is STRONG |
| Why only some attempts, always at elapsed 200? | After the long A0 SEND callback (lateness about 41 µs at the first poll) the 25 µs polls run back-to-back to catch up. The end of the 175 poll lands within about a microsecond of the 200 µs deadline: a knife edge. Wraps happen only when asynchronous interrupts shift that end point onto the race window. | STRONG (data) + MODEL |
| Which interrupts? | MULTI serial frames from the radio: per-byte USART2 RX ISRs (120 µs per byte), then the TIMER3 end-of-frame ISR. The wrap times lock to a **6,999.5 µs** period (Rayleigh z = 52.6, about 7 ms; `MULTI_SYNC` is off, so the radio's frames run free). **145 of 152 wraps** fall in a 3.6 ms window of that cycle. The rate is 9–15% inside the window and 0.5% outside. The lag-1 clustering (20 observed vs 8.2 if independent) follows from phase: +32,768 µs ≡ −318 µs mod 7 ms, so 87% of attempts after a wrap land in the window again. | STRONG (hardware statistics) |
| Does the lateness metric see the loss? | **No.** `p51_note_callback` computes `(uint16)(TCNT1 − OCR1A)`. After a lost revolution the callback runs exactly at the match, so lateness reads ≈0. R2 reported a late_max of 42 µs while losing 152 × 32.8 ms. Executable test: the real hook reports < 100 µs while revolutions are lost. | PROVEN (code) + MODEL |
| Cause of the A0 DONE/TIMEOUT alternation | A state asymmetry in the shared A0 state machine. After **DONE** it runs RX_EN, listens 700 µs, then **TXRX_OFF**, which writes CONFIG = 0 (power-down). After **TIMEOUT** it never powers down. So the next A0 starts either from power-down or from a powered-up standby state. Starting from power-down, TX_DS is not seen within 600 µs; starting powered up, it is seen at about 475 µs. | Code asymmetry PROVEN; that power-down start-up exceeds 600 µs on this module is STRONG (it is the only tested hypothesis that fits) |
| Does it explain the whole transition matrix? | Yes, with no fitted transition parameter. TIMEOUT→TIMEOUT = 0 and DONE-475→DONE-475 = 0 because the radio state strictly alternates. DONE-200→DONE-475 = 0 because DONE-200 is a DONE and powers down. DONE-200 can follow either state because 32.8 ms is enough for any start-up. The wrap probability is the same after TIMEOUT (4.8%) as after DONE-475 (5.1%), so the two anomalies are **independent**: the scheduler loss overrides whichever radio outcome was coming. | PROVEN (data) + MODEL (real firmware: H-R0 produces no timeouts; power-down start-up reproduces every zero) |
| Actual TX failure, or TX_DS not seen? | Not decided offline. The model predicts the timed-out A0 is transmitted late (about 1.5–2 ms after the write, outside any listen window) and its TX_DS stays latched until the next send's STATUS clear. | OPEN, see §4 |
| Production V13 affected? | **Both mechanisms are present in V13 source.** `XN297_EMU.ino` and `NRF24l01_SPI.ino` are byte-identical. The V13 A0 code has the same DONE→power-down and TIMEOUT→no-power-down structure. V13's `loop()` race code is identical; R2 adds only the USB-service block inside the `diff > 1800` branch. No V13 hardware log of A0 outcomes exists, so it is **not proven that V13 shows them on hardware**. The wrap needs the knife-edge timing, and V13 lacks the logging cost in the SEND callback, so its rate may differ, possibly to zero. | Source PROVEN; hardware OPEN |
| Introduced by diagnostics? | The alternation is not: it is in V13's shared code. The 32.768 ms loss is a latent stock-MULTI scheduler race. Its **trigger** depends on callback durations, which the instrumentation changes. | STRONG |
| Bearing on the historical P51 failure | **Probably none.** Every historical P51 run logged an empty ACK, including the failures (`hopdiag-ng/docs/hardware/INVENTORY.md`, 66e4365). STOCK_ID 080014, built on the same V13 A0 code, bound and flew (2,002 replies). The failing generated identity 41000F has zero hop-channel overlap with the stock identity. A0 alternation and lost compares did not stop acquisition. Re-examine the A1 confirmation only if a P51 run fails *after* ACK with a lost compare inside the A1 burst. | STRONG |

The user's correction is recorded: 42 µs of bind-poll lateness is **within** the original R-2 criterion (50–65 µs allowed for bind polls). The 32.768 ms loss is a separate defect, and lateness criteria cannot detect it.

## 2. Evidence reproduction (raw `usb.raw`, independent parser `r2_evidence.py`)

All figures below are reproduced exactly from the raw capture:
- **Lines:** 7,287, every checksum valid; 0 sequence issues; 1 SESSION; EPOCH 27 (RX 0, 0 discarded).
- **Tail:** a 2-byte `P,` fragment.
- **Outcomes:** DONE-475 1,306, DONE-200 152, TIMEOUT-600 1,371, from 2,830 SENDs. The last SEND has no terminal.
- **Transition matrix:** identical to the spec; alternation 2,742 / 2,828.
- **DONE-200 excess:** 32,767 (9), 32,768 (140), 32,769 (3) µs.

Every gap between 20 and 40 ms in the record stream is SEND→DONE inside a DONE-200 attempt (152 of 152). No revolution is lost anywhere else.

**Summary versus raw.** The summary's 2,828 / 1,457 / 1,370 exclude the 5 records the recorder read after capture end (`lines_after_capture_end = 5`, seq 7196–7200), plus the trailing fragment.

The other 8 captures contain no A0 workload and no 32.7 ms gaps.

## 3. Executable verification (`tests/test_r2_research.py`, 19 tests, all pass; `results/tests.log`)

**Real firmware, modelled hardware.** `harness/a0_harness.cpp` is a research copy of the host harness with an nRF24 power-state model added; `harness/a0sim.py` is the scheduler with the compiled race order, a 16-bit counter and periodic serial ISRs.

**Model results:**
- H-R0 (no start-up delay) produces no timeouts, so it is rejected.
- Power-down start-up (H-R1a and H-R1b) reproduces every observed zero in the matrix, including for the V13 source.
- The real lateness hook conceals lost revolutions.
- A parameter sweep (`results/sweep.json`) gives only DONE-200 at elapsed 200, an excess of exactly 32,768 µs, and wraps confined to the frame window.

**Fitted parameters** (honest list):
- SEND and poll CPU costs, fitted to the hardware lateness counters (late_max 41 µs, 1.55 callbacks >25 µs late per attempt);
- the TX launch delay, 460 µs, fitted to DONE-475;
- ISR costs and jitter, from the sweep.

The model **does not predict** the 5.4% wrap rate. A passing model is not hardware validation.

**Compiled facts:**
- PSC 35 and ARR 0xFFFF; APB1 HCLK/2, so the timer clock is ×2.
- Output compare without preload (`timer.c` flags 0).
- The disassembled `loop()` order is checked against the committed ELF when `P51_GCC` is set.

## 4. Smallest discriminating hardware experiment

Use the existing R2 image (no firmware change), **transmitter only, aircraft off**, with a logic analyzer on nRF SPI: CSN, SCK, MOSI and MISO.

Every SPI command returns STATUS as its first MISO byte, so:
1. **A0 (RX00, Bind held, 10 s).** At the first transaction of the send after each TIMEOUT (`W STATUS = 70`), the MISO byte shows TX_DS:
   - **0x2E / bit 5 set**: the timed-out A0 was transmitted late. It was a power-up delay, not a failure.
   - **bit 5 clear**: it was never transmitted.
   The poll STATUS bytes also give TX_DS timing for DONE attempts.
2. **Flight (RX07 reconnect, 10 s).** Flight packets also start from power-down, about 2.8 ms after the previous listen.
   - If the 520 µs poll shows TX_DS on **every** packet: start-up depends on how long the radio was powered down (H-R1b; consistent with V13 commit 266791e "TX completes before ~502 µs").
   - If it shows on **alternate** packets: start-up is fixed (H-R1a). Flight telemetry replies would then be halved too.
3. **Optional timer confirmation.** Probe nothing new. The 32.8 ms SPI silence inside a DONE-200 attempt between poll 175 and poll 200 shows directly that the loss lies in that wait.

Expected transcripts per path: `results/trace_paths.json`. Model predictions per hypothesis: `results/flight_predict.json`.

**If no logic analyzer is available:** a second module running `hdng-rx` (receive-only HOPDIAG-NG) on the bind channel can timestamp A0 packets on air. A late A0 shows as a packet about 1.5–2 ms after the expected slot.

## 5. Diagnostic-infrastructure findings (separate from the RF/timer causes)

| Finding | Evidence | Status |
|---|---|---|
| A rapid RX change counts intentional EPOCH discards as sequence gaps. The EPOCH record's sequence number jumps by exactly its `discarded` count, and the recorder reports `corrupt_or_overflow`. | `R2-startup-rx07`: both gaps are at EPOCH with `missing == discarded == 1` | PROVEN |
| A missing SESSION after reopening COM4. The firmware detects a disconnect only if a `p51_service()` call sees `Serial` false (`connected && configured && DTR`). If the host never presents an observed DTR-low interval, no SESSION is emitted. | `R2-load-rx00-231240`: no SESSION; stale ring content, then 17 s-old queued records | PROVEN mechanism; which host behaviour (driver keeps DTR, or reopen faster than the service call) is OPEN |
| `integrity = incomplete_evidence` on a zero-loss capture. It means "no FLIGHT_START", which is an experiment-completeness label, not capture integrity. | bind capture: `data_loss` false, `tail_verified` true | PROVEN |
| Lateness metrics cannot detect lost revolutions, so acceptance criteria L/R based on lateness do not exclude 32.768 ms losses. Add a per-callback interval check, e.g. scheduled versus actual on SysTick. | §1 | PROVEN |
| Tail verification proves only that records queued at the final LOG_METRICS were delivered. It says nothing about records created after that marker, or about CDC ring content at a disconnect. | `diagnostic.py` `_marker` | PROVEN |
| `late25` counts lateness **> 25 µs**, not ≥ 25 µs as the spec wording says. | `SGF22_nrf24l01.ino` `p51_note_callback` | PROVEN (naming) |
| Forensic decision rule D3 ("A0_TX_TIMEOUT > 0 → radio or setup problem") is unsound. The shared V13 A0 path times out about once per two attempts by design. | §1 | STRONG |
| The B-4 expectation "OP_REPLY about 250/s" in `OPERATOR_VALIDATION_CONSOLIDATED.md` has no hardware source. Under H-R1a it would be about half. | repository search | PROVEN (unsupported) |

## 6. Fix directions (NOT implemented; for review after §4)

- **Scheduler race** (stock MULTI code, affects every protocol with short polls): treat `diff == 0`, or a set flag before the clear, as due. For example, test `CNT − CCR1 < 0x8000` after the clear, or read SR before clearing.
- **A0 asymmetry:** decide after the §4 test whether TXRX_OFF after the listen, or the 600 µs timeout, should change.

**Do not patch** before the SPI capture.

## 7. Reusable infrastructure (locations only; integration audit deferred)

| Component | Location | Relevance |
|---|---|---|
| HOPDIAG 3.x USB control: checksummed commands, ACK, idempotent retransmit, runtime config, interlocks | `research/F35_SGF22_FINAL_20261217/firmware/patches/series_7c1116f9_to_0acc1a85/0005-HOPDIAG3.2-bench-only-USB-computer-control-gated-INI.patch`; refinements in 0007 and 0013–0014 (INIT/AUTO, bindid) | Basis of the single-flash command interface |
| Host agents: `hdconsole`, `hdagent`, `hdlab` (live feed, verdicts) | patches 0008–0012, 0015–0020 | Adaptive host-side experiment loop |
| HOPDIAG-NG app, receive-only allowlist, identification states, evidence store, operator prompts, autoloop/follow-up planner, export | `hopdiag-ng/app/hdng_app.py`, `host/irx4/{link,identify,ports,hwdiag}.py`, `host/hdcoll/{store,runner,autoloop,followup,contrib,derive}.py`, `host/capture_ng/{reader,readerlink,guided,segments}.py`, `gui/guided_server.py` | GUI, sessions, evidence. A firmware-diagnostics adapter must be **separate** from `link.ALLOWED`; `identify.py` already classifies transmit-capable firmware |
| P51 recorder and analysis | `p51-v13/consolidated-build-r2/{bench_recorder,analyze_capture}.py`, `contributor-kit/diagnostic.py`, `r2-research/r2_evidence.py` | Parser and integrity logic. Fix the §5 issues first |

## 8. Continuation (exact next steps)

1. Run the §4 SPI capture: R2 image, RX00 bind 10 s and RX07 flight 10 s, aircraft off. Decode MISO byte 0 of each `W STATUS = 70` and each STATUS read.
2. Compare the capture with `results/trace_paths.json` and `results/flight_predict.json`. Record which of H-R1a, H-R1b or "never transmitted" holds.
3. Only then design the scheduler-race and A0-state fixes, as one authorised build. Add a SysTick-based lost-revolution counter to the logger, since lateness cannot see it.
4. Fix the recorder issues in §5: the EPOCH gap allowance, an explicit SESSION request instead of DTR inference, and splitting the `integrity` and completeness labels.
5. Regenerate everything with `python3 run_all.py` (about 80 s). The tests are `python3 -m unittest tests/test_r2_research.py`; set `P51_GCC` for the ELF test. Inputs and outputs are hashed in `results/MANIFEST.json`.
