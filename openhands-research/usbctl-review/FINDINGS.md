# Findings and verdict: independent review of USBCTL2 (c2) and c3x

| Field | Value |
|---|---|
| Reviewed at | commit `4251129` |
| c2 image | `5a45c491…`, source `765e009` |
| c3x image | `27309597…`, source `1941df03` |
| Scope | offline only; no hardware, no RF, no firmware modified, nothing pushed |

Tags:
- **[OBS]** direct observation in source or binary;
- **[REP]** reproduced by executing the compiled image;
- **[INF]** inference;
- **[HYP]** unverified hypothesis.

## Verdict on REVIEWER_HANDOFF_USBCTL2 §6

| # | Question | Verdict | Basis |
|---|---|---|---|
| 1 | F001: invariant-based withdrawal | **ACCEPT WITH CONDITIONS** | The mechanism works and all F001 tests pass on c2 [REP]. But the stated invariant is false under autobind + WAIT_FOR_BIND (R-04) [OBS], and the same-write cancellation that the c2 tests demonstrate holds only while the APPLY reply fits in 64 bytes (R-01) [REP] |
| 2 | F003: re-execute read-only verbs, replay others with `;rep=1` and current fields | **ACCEPT** | A8 [REP]. The verbs re-executed have no side effect except refreshing the link timer [OBS]. Compared with the IV proposal (replay everything), c2 gives the host current data; it is at least as good [INF] |
| 3 | F002: scope gate `PROTO_SGF22 && SGF22_F35` | **ACCEPT** | 336-combination sweep and differential pass on c2; F002 holds on c3x [REP]. Nothing raises or keeps ownership out of scope [OBS] |
| 4 | N1/N2 and §4 judgement for USBCTL2 | **ACCEPT WITH CONDITIONS** for an aircraft-off bench | dtr_race 7 OK [REP]. The host rules G3/G4/G6 must be in the host used (they are in `p51ctl_link`) [OBS]. Add R-01's operator note |
| 4b | c3x to replace USBCTL2 | **REJECT (in its current form)**. Bench-test USBCTL2 | c3x fails the author's own IV-F001 repro and the IV regression (R-01) [REP]. Its latch desynchronises after a USB bus reset (R-02) [REP] and does not see an unplug/replug (R-03) [REP]. The bootloader differential B1/B2 passes [REP], so the chained-hook approach itself is sound |
| 5 | Timing criteria (STATUS 8,976; 1,500 µs guard) | **ACCEPT WITH CONDITIONS** | The criteria are the right ones. Restate the emulated maximum as 9,315 (c2) / 9,643 (c3x) instructions over all states (R-05) [REP]. The <500 µs per call must be measured (T3) |
| 6 | Validation package | **ACCEPT WITH CONDITIONS**: `b6b64ab66410463d321d6ef551a3b1f1a489042ff8a034050686280ca9f05041`, 462,759 B | Hash matches `CURRENT_HANDOFF.md`; internal manifest 33/33; USBCTL2 image identical to the committed, reproducible build [REP]. Conditions: the bench model must have **autobind off** (R-04), and operators must not rely on STOP cancelling an APPLY sent in the same write (R-01) |

**Overall.**
- **USBCTL2 (c2): ACCEPT WITH CONDITIONS** for steps T3 and A on an aircraft-off bench.
- **c3x: REJECT** until R-01, R-02 and R-03 are fixed and re-reviewed.

## Findings

### R-01: Cancelling an APPLY with STOP, DISARM or HELLO depends on the reply length (c2 and c3x)

Severity: **Medium** (contract weaker than evidence suggests).

**Observed.**
- [REP] APPLY and STOP written together:
  - c2, session 1: 0 restarts;
  - c2, session 10: 2 restarts;
  - c3x, session 1 and session 10: 2 restarts (`ADVERSARIAL_CASES.md` A1).
- [REP] The author's harness `repro_usbctl1.py` reports `contract_holds: false` for IV-F001 STOP, DISARM and HELLO on c3x (`logs/repro_c3x.txt`).
- [REP] The IV regression fails `test_F001…` on c3x (`logs/iv_regression_c3x.txt`).

**Mechanism.**
- [OBS] The reply is sent in 64-byte chunks, one per call (`SGF22_nrf24l01.ino` c2:240).
- [OBS] `poll()` reads no input while a reply is pending (`P51_usb_control.h:255`).
- [OBS] `Update_All` runs first in the next pass.
- [INF] An `APPLIED_…` reply of 65 bytes or more therefore lets the restart run before STOP is read. STOP then restores the EdgeTX preset, which is a second restart.
- [INF] The `fw=p51r2c3x` string is one character longer than `p51r2c2`; on c2, a two-digit `s=` or `e=` does the same.

**Effect.**
- [INF] Two RF restarts instead of none.
- [INF] The literal contract ("an APPLY whose restart has not yet happened is cancelled") is still met, because the restart had happened before STOP was read. The c2 acceptance test passes only because its APPLY reply is exactly 64 bytes.

**Fix options (untested):**
- (a) parametrise the F001 tests over session and epoch widths and over the fw-id length, and document the guarantee as "a revocation processed before the next pass";
- (b) let `poll()` pre-read a revocation verb while a reply drains;
- (c) send the whole reply when the TX ring has space. Its timing cost must be re-measured.

**Reproduce:** `tools/adv_cases.py` (A1); `repro_usbctl1.py --elf c3x.elf`.

### R-02: c3x discards the next host's input after a USB bus reset

Severity: **Medium** (c3x only).

**Observed.**
- [OBS] `usbReset` empties the ring and calls no hook (`usb_cdcacm.c:664`).
- [OBS] `p51ctl_cut` is not re-based.
- [REP] Sequence A2: 42 stale bytes, DTR fall and rise (latched: `cut - taken` = 42), bus reset, then the new host sends `1 HELLO`, `2 PING`. Both lines are discarded as stale, 19 bytes are still owed, and there is no reply.

**Likelihood.**
- [INF] Needs a bus reset between a DTR rise and the loop's discard, a window of a few service calls.
- [HYP] It is rare in practice. When it happens it is silent, and the host's HELLO times out.

**Fix (untested).**
- [INF] Stale bytes can leave the ring only through the loop or through a bus reset. So `stale_left() > usb_cdcacm_data_available()`, read with interrupts masked, is an exact signal that a reset happened; then set `cut = taken`.

### R-03: c3x does not detect an unplug and replug while the port is open

Severity: **Low.** c3x's documented guarantee does not hold in this case.

**Observed.**
- [OBS] `line_dtr_rts` survives `usbReset`, and `p51ctl_dtr_prev` is never cleared.
- [REP] Sequence A3:
  - while unplugged, c3x revokes ownership through the c2 path (`REVOKED_USB`);
  - after the replug, `gen` stays 1, `need_hello` stays false, and `ARM` is accepted without HELLO;
  - duplicate memory is not cleared.

**Dependency.**
- [HYP] The outcome depends on whether the host driver sends `SET_CONTROL_LINE_STATE(0)` at enumeration. Not verified for Windows usbser or Linux cdc-acm.

**Fix (untested).**
- In `tick()`, when `!p51ctl_host_present()`, also set `need_hello = true` and `have_last = false`.
- Treat the absent-to-present transition as a new generation.

### R-04: Autobind models: a control restart stops RF and the F001 invariant is false

Severity: **Medium**, conditional on the model's autobind setting.

**Observed.**
- [OBS] `WAIT_FOR_BIND` and `ENABLE_BIND_CH` are compiled in (`_Config.h:58,65`).
- [OBS] `protocol_init()` returns with `WAIT_BIND_on` and `CHANGE_PROTOCOL_FLAG` still set when autobind is on and the bind channel is low (`Multiprotocol.ino:1329–1332`).
- [OBS] `remote_callback = 0` runs first.

**Effect.**
- [INF] On a model with autobind set, every control restart leaves the module without RF output until the pilot raises the bind channel, which then starts a bind:
  - APPLY;
  - the restore after STOP, DISARM, a lease expiry or a link loss.
- [INF] Stock firmware does the same on a model change, but nothing in `CONTROL_PROTOCOL.md` or the hardware plan mentions it. `grep -i autobind` over the docs finds nothing [OBS].
- [INF] "Every radio-side restart request is raised and consumed inside one `Update_All()`" is false in this configuration. `test_restart_invariant.py` does not check returns inside `protocol_init`.
- [INF] The withdrawal can then clear a flag that the radio also needs. By analysis this is harmless, because the wait loop re-raises it on the bind channel. Not executed.

**Fix (untested):**
- refuse ARM with a new code when `IS_AUTOBIND_FLAG_on`;
- or document "autobind off" as a precondition;
- extend the invariant test to `protocol_init`.

### R-05: Timing figure understated; criteria sound

Severity: **Info.**
- [REP] The maximum per `p51_service()` call is 9,315 instructions on c2 and 9,643 on c3x (`logs/adv_cost.txt`). The handoff gives STATUS 8,976.
- [INF] 129–268 µs at CPI 1–2 and 72 MHz, inside the <500 µs per-call criterion.
- [HYP] On silicon, flash wait states and interrupt load are unmeasured.

### R-06: Evidence integrity confirmed

Severity: **Info.**
- [REP] All images rebuild byte-identically at HEAD.
- [REP] The committed ELFs correspond to the committed bins: the bin is the ELF plus the 24-byte MULTI signature.
- [REP] The package hash and its manifest verify.
- [REP] Every firmware-related suite of `run_combined_regression.sh` passes.
- [OBS] The 5 failing suites need Playwright or an external MULTI checkout (`REPRODUCTION.md`).

### R-07: Duplicate memory covers only the last command

Severity: **Low.**
- [OBS] A retransmission that arrives after another command is executed again.
- [INF] For ARM this re-arms and extends the lease.
- [INF] Acceptable while the host retransmits only its latest command, as `p51ctl_link` does. Document it as a host obligation.

## What this review did not establish

See `UNVERIFIED_ASSUMPTIONS.md`. In particular:
- no USB interrupt or packet timing was executed on silicon;
- the host-driver DTR behaviour at enumeration is unknown;
- the R-02, R-03 and R-04 fixes are proposals, not built or tested.
