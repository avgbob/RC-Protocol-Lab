# Experiment recommendations (ranked by expected information)

All experiments run aircraft-off or bench-restrained, executed by the operator. None is executed here.

## E-0 (offline, do first): H-T against existing P-51 logs

| Field | Content |
|---|---|
| 1. Question | Did a 32.768 ms wrap occur during A0/A1 in failing vs successful runs? |
| 2. Hypotheses | H-T vs not |
| 3. Controlled | The preserved logs as they are |
| 4. Independent variable | The run (success, ACK-only) |
| 5. Expected | H-T: wrap signatures concentrated in failing runs. Not H-T: none, or evenly spread |
| 6. Evidence | A0_SEND / A1_SEND tick intervals (`wrap_events`) |
| 7. Accept / reject | Reject H-T if any failing run has no wrap in its A1 phase, or the stored-identity success has one |
| 8. Inconclusive | Logs lacking A1 records |
| 9–11 | No repetitions or physical requirements |

**Status: done** (E0_RESULTS.md). No wrap signature in any of the 91 A1 intervals, the A0 sequences, or the 2,001 operational-reply intervals of the successful run. **H-T is rejected for these runs.**

## E-1: RX01 bind (novel address, same row and order as stock); the existing D-2

| Field | Content |
|---|---|
| 1. Question | Can any novel identity reach OP/CTRL? |
| 2. Hypotheses | H-S vs H-R (H-I, H-C as secondary) |
| 3. Controlled | R2 image; hop row 3 and order 0 (identity sum 28, as stock); bench and power-on order fixed (transmitter first); same aircraft |
| 4. Independent variable | Address and CRC only |
| 5. Expected | H-S: ACK, no OP. H-R: OP and CTRL |
| 6. Evidence | R2 log (ACK, A1_REPLY, OP_REPLY), operator LED, surfaces |
| 7. Accept / reject | OP ≥ 100 replies plus surface response = novel identity commits (rejects H-S). ACK with 0 OP in 3 attempts = supports H-S, does not prove it |
| 8. Inconclusive | No ACK at all (an acquisition problem, not commitment) |
| 9. Repetitions | 3 attempts, each with an aircraft power cycle |
| 10. Stopping | Stop at the first OP success. Stop after 3 ACK-only results |
| 11. Physical | Bind press, aircraft power cycles, prop off |

## E-1b: RX04 (stock handshake on row 3); only if E-1 is ACK-only

Same template, with handshake as the independent variable.
- **Accept H-C:** CONF (50/51) and OP where E-1 had none.
- **Inconclusive:** CONF without OP. Then H-I is next.

## E-2: A1→operation transition capture (receive-only)

Codex commit `4e11088` ("measured A0 alignment" for two receivers, on `codex/unified-protocol-lab-gui` and merged into the takeover branch) appears to address part of the clock-alignment concern below. **Not yet reviewed here.**

**Review of `p51_transition_capture.experiment.json`** (Codex-corrected version, now on the takeover branch):
- It correctly marks a 75% blind fraction and unvalidated clock alignment.
- **Confound:** with one receiver per channel and unvalidated clocks, the "first operational channel" cannot be ordered across receivers to better than the clock error. Validate alignment first: record the stock transmitter's A1 burst on ch 28 with **all** receivers tuned to ch 28 at once, then compare timestamps of the same frames.
- **Repetition semantics:** a capture per power cycle is one sample of the start. If the stock start is deterministic, 3 captures that agree suffice. If they disagree, the start is variable and ≥ 10 are needed to describe it.
- **Negative results:** absence of frames in a blind interval is not absence of transmission.
- **Fewer, better runs:** do the clock-alignment run plus 3 transmitter-first captures before any aircraft-first captures. Power-on order is a second factor; adding it only doubles the runs if the first three disagree.

## E-3 / E-3b: USBCTL1 first test plus the IV-F001 check

See HARDWARE_METHOD_REVIEW.md.

## E-4: USBCTL1 service-time stress (10 min)

| Field | Content |
|---|---|
| Question | Per-call wall time under load |
| Independent variable | Load: STATUS every 50 ms + logging backlog (bind loop) vs idle |
| Accept | Criteria of TIMING_BUDGET.md §6 |
| Inconclusive | Fewer than 300 LOG_TIMING reports |
| Physical | One Bind press |

## E-5: Lost-compare rate, R2 vs TFIX1 (receive-only RF gap count)

| Field | Content |
|---|---|
| Question | Does TFIX1 remove the 32.768 ms transmission gaps? |
| Hypotheses | TFIX1 effective vs not (or EDGE semantics wrong) |
| Controlled | Aircraft off; same radio model settings; same instrument channel (an operational channel); same duration; module only |
| Independent variable | Image (R2, TFIX1) |
| Evidence | Instrument timestamps of operational frames on one channel. A wrap is an inter-frame gap exceeding the normal revisit by 32,768 ± 300 µs |
| Sample size | If R2 shows k wraps in time T, TFIX1 needs the same T. Zero TFIX1 events with k ≥ 10 gives p < 0.001 (Poisson) that TFIX1 has the same rate. If R2 shows k < 5, extend both runs |
| Stopping | Stop when R2 has ≥ 10 events and TFIX1 has run the same duration |
| Inconclusive | R2 shows 0 events (the race is load-dependent: add MULTI serial frames, i.e. a powered radio, which Phase 5 showed phase-locks the events) |
| Caveat | The event frequency is not a failure rate in flight. It depends on lateness distribution, load and model semantics |

## Audit of the 11 configurable research parameters (original: `SGF22_INIT_EVIDENCE.md`, "Parameters for the optional USB-control interface")

| Parameter | Purpose meaningful? | Semantics supported? | Default correct? | Range valid? | Interactions / ambiguity | Verdict |
|---|---|---|---|---|---|---|
| `op_counter_start` | Yes (H-K) | SRC: V13 counter 0–119 | 0 ✓ | 0–119 ✓ | Determines byte 0 **and** the hop index | Keep |
| `op_first_hop_index` | Only as derived | The hop is `(c>>1)&3` | Derived ✓ | Independent values create packets whose byte 0 and channel disagree, which no stock transmitter produces | Redundant with `op_counter_start`; mixing them makes results ambiguous | **Drop as independent; keep derived only** |
| `op_seq_flag_initial` (byte-0 bit 7) | Weak | DIRECT: bit 7 is cleared during the session with CH6 | 1 ✓ | 0/1 ✓ | Depends on CH6 at the radio | Low priority |
| `op_start_delay_us` | Yes (H-I) | Transition unobserved | V13 grid ✓ | 0–50,000 ✓ | Interacts with `a1_on_a0_grid` | Keep, after E-2 |
| `op_slot_us` | Weak | Stock ≈ 3,980 µs is an uncalibrated measurement | 3,970 ✓ | 3,960–3,990 | The instrument clock is unvalidated, so the 10 µs difference is within the measurement doubt | **Defer until clock calibration (E-2 alignment run)** |
| `a1_count` | Yes (H-A, H-D) | Observed 2 vs ≥ 9 | 14 ✓ | 1–40 ✓ | Interacts with listen | Keep |
| `post_ack_extra_a0` | Yes (H-C) | Stock shows 2 | 0 ✓ | 0–4 ✓ | Already covered by preset RX04 (stock grid) | Bundle with `a1_on_a0_grid` as one "stock handshake" switch first |
| `a1_on_a0_grid` | Yes (H-C) | Recorded | 0 ✓ | 0/1 ✓ | As above | Bundle |
| `a1_listen_window_us` | Yes (CONF) | 50/51 seen once | 0 ✓ | 0–1,500 ✓ | A listen powers the radio down afterwards, which brings in the A0 wake mechanism (H-W) | Keep; log power-down explicitly |
| `inter_a1_power_down` | Weak (H-D) | RX09 exists | 0 ✓ | 0/1 ✓ | Confounded with the wake delay | Low priority |
| `bind_identity` | Essential (H-S, H-R) | | generated | any | **The identity sum sets row and order.** Every identity must be reported with its row and order, and same-sum pairs used to isolate the address | Keep; enforce derived-row reporting |

**Revision (operator direction, 2026-12-21).** The platform is for protocol discovery and causal isolation, not only stock reproduction. No capability is removed. Each parameter gets a **tier**:

| Tier | Meaning | Parameters |
|---|---|---|
| **S: stock-compatible, validated semantics** | Physical execution allowed after normal review | `bind_identity` (with row and order reported), `a1_count`, `post_ack_extra_a0`, `a1_on_a0_grid`, `a1_listen_window_us`, `op_counter_start` |
| **X: advanced experimental** | Preserved and implemented; physical execution **disabled** until the named precondition is met | `op_first_hop_index` **as an independent value**: may emit packets whose byte 0 and channel disagree, which is useful to test receiver hop/counter coupling. Precondition: an explicit experiment definition naming that hypothesis. `op_slot_us`: precondition is instrument clock calibration (E-2 alignment run) so that the stock value is known within less than 10 µs. `op_start_delay_us`: precondition is E-2 evidence of the transition timing. `op_seq_flag_initial`, `inter_a1_power_down`: precondition is a hypothesis that needs them |

Rules:
- X parameters are reported as `X` in CAPS/PARAM listings.
- The firmware or host refuses physical runs while the precondition flag is unset.
- Every run records which tier each non-default parameter belongs to.

The earlier wording "drop as independent / defer" is withdrawn. The concern (ambiguity when byte 0 and channel are changed together without intent) is kept as a validation rule: an X-tier run must state which coupling it is testing.

**Missing parameters justified by evidence:** none. Power-on order matters (H-A), but it is an operator variable, not firmware.

**Introduction order:**
1. `bind_identity` (existing presets suffice for E-1);
2. the stock-handshake bundle;
3. `a1_count`;
4. `op_counter_start`;
5. `op_start_delay_us`;
6. the rest, only on new evidence.

**Firmware-architecture note for the development session:** implement PARAM as a validated, hashed set applied at the restart, as CONTROL_PROTOCOL.md §6 already reserves. No independent first-hop field.
