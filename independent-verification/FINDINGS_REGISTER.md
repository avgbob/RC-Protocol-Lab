# FINDINGS_REGISTER

**Scope**

| Item | Value |
|---|---|
| Branch | `claude/independent-research-verification` |
| Audited commit | `ac04210` (`claude/hopdiag-usb-regression-audit`). The same content is on `claude/unified-protocol-lab-takeover` at `757e9ca` (merge) |
| Evidence labels | **CMP** compiled code; **EMU** compiled code executed in Unicorn; **SRC** source; **HW-HIST** historical bench logs; **INF** inference |
| Physical evidence | None new. No hardware was touched |

**Independence caveat.** The audited USBCTL1 and TFIX1 work was produced earlier in this same conversation by the same assistant. The methods below were chosen to differ from the original ones:
- different disassembler (capstone) and ELF parser (pyelftools);
- the compiled image driven directly, not the PC harness;
- a specification model written from the documents, not the code;
- alternative timer semantics and a weighted cycle model.

That reduces the risk of shared blind spots but does not remove it. A re-run by the takeover session, or a human, is recommended for IV-F001 to IV-F003.

## Summary

| ID | Severity | Component | Status |
|---|---|---|---|
| IV-F001 | High-priority correctness | USBCTL1 glue: restart withdrawal | **Confirmed** (EMU); patch proposed |
| IV-F002 | High-priority correctness (safety-relevant) | USBCTL1: scope of control | **Confirmed** (EMU); patch proposed |
| IV-F003 | High-priority correctness (GUI-facing) | USBCTL1: duplicate replay | **Confirmed** (EMU); patch proposed |
| IV-F004 | Improvement opportunity | USBCTL1: HELLO and duplicate memory | Confirmed behaviour (EMU) |
| IV-F005 | Documentation discrepancy | 430 µs estimate and 500 µs target | Confirmed (analysis) |
| IV-F006 | Experimental methodology | TIMER2 emulator: model dependence | Confirmed (EMU) |
| IV-F007 | Experimental methodology | First hardware test: coverage | Confirmed (analysis) |
| IV-F008 | Evidence integrity | HOPDIAG 3.3 32.768 ms events | Strengthened, not established |
| IV-F009 | Experimental methodology | Original test assumptions (one service call per restart) | Confirmed |
| IV-F010 | Timing or reliability (pre-existing) | MULTI scheduler: periods ≥ 16.384 ms | Confirmed (EMU), unchanged by TFIX1 |
| IV-F011 | Compatibility | Takeover branch carries IV-F001 to IV-F003 | Confirmed (git) |
| IV-F012 | Timing or reliability | Stale USB RX bytes across reconnect | **Confirmed** (SRC libmaple + EMU, faithful stub; DTR-only reconnects). Fixed in takeover USBCTL2 (SELF-CHECK) |
| IV-F015 | Experimental methodology | Emulator USB stub hid stale bytes (`data_available` = 0 without host) | Confirmed (SRC); fixed in `tools/iv_ctl_emu.py` |
| IV-F016 | Correctness (GUI experiment, fails safe) | Two-receiver pairing keys on full 32-byte raw buffers; two physical receivers never match, so step D never retunes | Confirmed (DATA A048 + EMU on real code); TWO_RECEIVER_ALIGNMENT_REVIEW.md |
| IV-F017 | Experimental methodology | Drift slope fitted from ~143 ms cannot bound alignment over a 30 s capture (14-35 ppm at 2-5 µs jitter) | INF (quantitative); same document |
| IV-F013 | Compatibility | IV patch vs takeover host layer and fixtures | Checked: takeover suites pass; 2 firmware tests and `fw_vectors.json` encode the old replay semantics |
| IV-F014 | Documentation discrepancy (mine) | Earlier "GUI does not use protocol" statement | Corrected: it was based on a stale remote ref |

---

### IV-F001: a revocation after APPLY still causes a protocol restart

**Claim evaluated.** CONTROL_PROTOCOL.md §3: "An APPLY whose restart has not yet happened is cancelled without any restart."

**Method (EMU).** The compiled USBCTL1 image (`510b8ec1`) runs in Unicorn:
1. `p51_service()` twice, as `loop()` does in one idle pass;
2. then the compiled `SGF22_init()`.

**Evidence.**
- With `5 APPLY <hash>` and `6 STOP` in one USB chunk, the replies are `APPLIED_RX04` and `STOPPED`, but `CHANGE_PROTOCOL_FLAG` stays set.
- The next `Update_All()` restarts the protocol into the radio's own preset RX00.
- The same happens with DISARM and HELLO.
- The random differential found 283 disagreements in 400 streams, all of this class or of IV-F002.

**Counterexample:** `results/iv_counterexamples_usbctl1_ac04210.json`.

**Cause.** The glue raises the shared flag in the same service call that processed APPLY. `revoke()` clears only the core's `restart_req`, not the flag.

**Impact.**
- One unrequested RF re-initialisation: new epoch, flight counter restart. It runs the transmitter's configuration, not a computer one.
- With an aircraft bound, this is a link disturbance caused by a USB command sequence.
- The specification and the GUI handoff promise the opposite.

**Fix (proposed).** `patches/IV-F001-F003_usbctl1.patch`:
- The glue records `cur_protocol[0..2]` and the bind bit when it raises the flag.
- It withdraws the flag only if control no longer needs it **and** none of those changed.
- Every radio-side restart request changes one of them in `update_serial_data()`, and `Update_All()` consumes the flag in the same call. So a radio request is never dropped.

**Rejected first version (preserved in history at 3ffae9e).** It used protocol, sub_protocol and RX_num as the snapshot. That misses a range-check toggle, which raises the flag through the model-change path with all three unchanged. It could have dropped a radio-requested restart.

**Bind-state specification (residual resolved by analysis, SRC + EMU).** The bind bit (`protocol_flags` bit 7) changes only in these places (SGF22 build):

| Change | Where | Interaction with a pending control restart |
|---|---|---|
| Bind button | `setup()` | Before any USB control |
| Startup autobind; bind channel (Multiprotocol.ino 949) | `Update_All()`, which also raises CHANGE_PROTOCOL and consumes it in the same call | The pending restart is consumed with it, so nothing is left to cancel |
| Serial bind bit (1508, 1525) | Same as above | Same as above |
| `F35_start_flight()` → BIND_DONE | Inside `protocol_init` (no pending flag afterwards), or in the callback at the end of an A1 burst | The callback case requires a bind in progress, which makes APPLY return `BIND_ACTIVE` |

So between a control-raised flag and the next `Update_All()`, the bind bit cannot change unless a restart already consumed that flag. **The residual case is unreachable for SGF22/F35 under the APPLY precondition**, and the patch's conservative choice (keep the restart if the bit changed) never applies.

**Specification text proposed for CONTROL_PROTOCOL.md §3:**
> A revocation before the restart withdraws a restart that only the control requested. A restart that the radio requested for any reason (model, range, bind, bind channel) is never withdrawn.

**Tests:**
- `test_bind_paths_leave_no_stale_restart` passes on both images: a radio bind start consumes the flag.
- `test_bind_refused_states`.

**Regression test:** `tests/test_iv_usbctl1_findings.py::test_F001_*`. It is an expected failure on `ac04210` and passes on the patched build (`--fixed`).

### IV-F002: USB control acts outside SGF22/F35

**Claim evaluated.**
- The control's only RF effect is the P-51 preset restart.
- No unsafe USB-triggered RF behaviour.

**Method (EMU).** The compiled image with `protocol` = 14 (Bayang) and option 2.

**Evidence.**
- ARM, SET, VALIDATE and APPLY all succeed (`APPLIED_RX04`) and raise `CHANGE_PROTOCOL_FLAG`.
- That restarts whichever protocol the radio selected.
- `p51ctl::init_preset` is never consulted, because only `F35_initialize_identity` calls it.

**Impact.**
- On another protocol whose option field is 2 (for Bayang it is the telemetry option, so 2 can be a normal setting), the USB control is armed-capable.
- A USB command can then restart that protocol's RF.
- It still needs ARM with the four confirmations, and the image is bench-only. That is why the severity is High, not Critical.

**Fix (proposed).**
- Scope gate `p51ctl_in_scope()`, true only when protocol is SGF22 and sub_protocol is F35.
- New code `NOT_P51` and revocation reason `SCOPE`. Both are additions; protocol 1 hosts ignore unknown codes.
- The glue never raises the flag out of scope.

**Regression test:** `test_F002_*`.

### IV-F003: replayed replies carry stale state fields

**Claim evaluated.** §1: "the previous reply is sent again unchanged".

**Evidence (EMU).**
1. APPLY, then the protocol restart.
2. The same APPLY line is retransmitted.
3. The replay is `Z,5,OK,APPLIED_RX04,…,exp=RX00,…,e=1`, while the module runs RX04 in epoch 2.

**Impact.** The specification is followed, but a GUI that updates its display from any `Z` line shows a superseded active configuration. A replay is indistinguishable from a fresh reply.

**Fix (proposed).** A replay repeats the original code plus `;rep=1`, with **current** `fw/exp/cfg/s/e` fields. This is backward compatible: hosts must ignore unknown `;key=value` items.

**Regression test:** `test_F003_*`.

### IV-F004: HELLO clears duplicate memory, so a stale ARM retransmission re-arms

**Evidence (EMU).** The sequence `1 HELLO`, `2 ARM…`, `3 STOP`, `1 HELLO`, `2 ARM…` ends in `ARMED_60`.

**Impact.** It depends on host behaviour (USB CDC is lossless and in-order). The physical confirmations are host assertions anyway.

**Recommendation.** Have the host include its session number in ARM, or make the firmware reject ARM within 1 s of HELLO unless the line is new. Low priority.

**Test:** `test_F004_*` documents the current behaviour.

### IV-F005: the 430 µs estimate and the 500 µs target are not the governing quantities

See `TIMING_BUDGET.md`.
- The 430 µs figure scales the emulated instruction count linearly by R2's hardware 215 µs per 4,396 instructions. The hardware path behind 215 µs was never identified.
- `usb_cdcacm_tx` was stubbed in the emulation, so its cost is outside the counts.
- The governing constraint is the `loop()` guard: each `p51_service()` call starts only with more than 1.5 ms before the deadline. So the requirement is "each call ≤ 1.5 ms minus preemption", not 500 µs.
- Offline bounds put STATUS at 120–600 µs depending on the CPI assumption, which is inside the guard by at least 2.5×.

**Action:** documentation correction, and a hardware stress measurement (EXPERIMENT_RECOMMENDATIONS E-4).

### IV-F006: the timer-loss results depend on the compare model

**Method (EMU, independent emulator `tools/iv_timer_models.py`).** Two compare semantics: EDGE (as the original model) and LEVEL (flag re-set while CNT == CCR1). Two cost models: 1 cycle per instruction, and weighted.

**Evidence.**

| Image | EDGE, 1 cycle | EDGE, weighted | LEVEL (both cost models) |
|---|---|---|---|
| R2 | 34/288 lost | 32/288 | **0**/288 |
| USBCTL1 | identical to R2 | identical to R2 | identical to R2 |
| TFIX1 | 0 | 0 | 0 |

- Wraparound: R2 loses 22/192 under EDGE and 0 under LEVEL. TFIX1 loses 0 in every model.
- Normal start times of TFIX1 equal R2's under both cost models.
- Late recovery keeps the phase in all.

**Conclusions.**
1. The R2 defect is real only under EDGE-like hardware semantics.
2. The hardware wraps (Phase 5, 152 events) and the HOPDIAG 3.3 analysis (IV-F008) favour EDGE. The datasheet does not settle it.
3. TFIX1 is correct under both.
4. The "34/288" and "508/2,604" figures are model- and grid-dependent counts, **not rates**.

### IV-F007: the 25-second first hardware test cannot establish timing or the timer fix

See `HARDWARE_METHOD_REVIEW.md`.
- It covers lifecycle, the restart path and framing on real hardware.
- It does **not** cover worst-case service time: low logging load, no concurrent bind phase.
- It says nothing about TFIX1. The USB log records per-packet times only in the bind phase (A0/A1). Operational-phase wraps are invisible in the USB log, and R2's `late_max_us` cannot show a lost compare.

### IV-F008: the HOPDIAG 3.3 events: discriminating reanalysis

**Method (HW-HIST):** `tools/iv_hist_33.py`, output `results/iv_hist_33.json`.

**Prediction P1.** A lost revolution in MULTI's 16-bit deadline scheduler does **not** catch up: arithmetic modulo 65,536 hides a full revolution, so the timeline stays shifted.
- Observed: the 4 event tours last 64,201–64,204 µs (31,760 + 32,441 to 32,444).
- Every later tour is normal (31,760 µs).
- Only one tour shorter than 20 ms exists in the whole log.
- Consistent.

**Prediction P2.** The race needs the deadline within about one tick of the compare update, a precise coincidence.
- Observed: all 4 events follow a late SEND of +324 to +327 µs.
- 32 late SENDs fall in 323–328 µs out of 197 in 300–350 µs.
- The chance that 4 independent events all land in that band is 7×10⁻⁴.

**Alternative still standing.** Any stall longer than `next + 16.4 ms` before the difference is computed produces the same +32,768 µs shift. The narrow precondition band argues against random stalls but does not exclude a deterministic stall of that length.

**Statistics, revised for post-hoc selection** (`tools/iv_stats_33.py`, output `results/iv_stats_33.json`):
- **T1 (not post hoc).** Do all events follow a logged late SEND in the immediately preceding slot? 1,403 of 1,651,832 slots carry an O record. All 4 events do: exact binomial p ≈ 5×10⁻¹³. Events are strongly associated with preceding lateness, and are **not** independent random stalls.
- **T2 (corrects the earlier post-hoc 323–328 µs band, p 7×10⁻⁴, which is withdrawn).** The statistic is the spread of the 4 preceding values (3 µs). Null: 4 draws from all 701 positive late-SEND values. p ≈ 1.5×10⁻⁵ (200,000 draws).
- **T2b (conditioning on structure).** Three of four events are at `slot_abs mod 8 = 0`, after a late slot 7, and ~325 µs late SENDs cluster at slot 7 (17 of 32 in 323–328 µs). With the null pool restricted to slot-7 late SENDs (173), p ≈ 6.5×10⁻⁵.
- **Caveats:**
  - 4 events is a small sample.
  - Independence is assumed.
  - The tight value partly reflects a **deterministic per-tour lateness**: HOPDIAG's tour-end work runs inside the callback. That supports "deterministic timing coincidence", which the race requires. It equally fits a **deterministic stall** at the tour boundary, if one long enough existed. Formatting work of milliseconds is far short of the ≥ 16.4 ms such a stall would need, which makes the stall alternative implausible, but it is not excluded by measurement.
- These are statistics of logged events, not failure rates.

**Status:** supported, not established. No hardware register capture exists. The decisive test is the silicon probe (TIMER_SEMANTICS_AUDIT.md §5), plus E-5.

### IV-F009: original test assumption that hid IV-F001

`hopdiag-usb-audit/harness` and `tests/test_p51ctl_firmware.py` model a protocol restart as happening after every glue call. The real `loop()` runs **two** `p51_service()` calls per idle pass before `Update_All()`.

The original assertion `restart_req == 0` after STOP was true; the flag was never checked.

**Action:** add the two-call-per-pass case to the firmware harness tests, i.e. port `test_F001`.

### IV-F010: pre-existing: callbacks that overrun a period ≥ 16.384 ms lose a revolution (R2 and TFIX1 alike)

- The `!(next_callback & 0x8000)` term disables late detection for periods ≥ 0x8000 ticks (EMU: 206/206 overrun cases in both images).
- Not reachable in P-51 R2: the longest period is 15,910 µs, which is 31,820 ticks.
- Reachable in principle in HOPDIAG frozen gaps (30 ms), but only if a callback overran its own 30 ms period.

**Action:** document it; no change.

### IV-F011: the takeover branch integrated `ac04210` unchanged

`claude/unified-protocol-lab-takeover` at `757e9ca` merges `ac04210`, so it carries IV-F001 to IV-F003 in USBCTL1 and in `CONTROL_PROTOCOL.md`.

**Action:** see DEVELOPER_ACTIONS.md.

### IV-F012 (suspected): USB RX bytes left from a previous host session are processed after reconnect

- The core clears its line buffer on disconnect, but bytes already in libmaple's CDC receive buffer are not drained. In emulation they are processed after reconnect.
- Whether libmaple flushes on DTR change was not verified (INF).
- **Effect:** the first line of a new session can be corrupted (BAD_CHECKSUM), or a stale full line can execute. Such a line can include an ARM, which would re-arm without the new host's confirmations, if option 2 is still set.
- **Recommendation:** the host sends `\r\n` before HELLO; the firmware discards input for 50 ms after reconnect.

### IV-F013: compatibility of the IV patch with the takeover implementation

**Method.** In a temporary, unpushed worktree of `origin/claude/unified-protocol-lab-takeover` at `878127c`:
1. apply `patches/IV-F001-F003_usbctl1.patch` to `hopdiag-usb-audit/fw/control-src`;
2. add `p51ctl_in_scope()` (true) to the PC harness;
3. run the takeover's own suites.

**Result:**
- `hopdiag-ng/host/tests/test_p51ctl_link.py`: 18 OK, against the patched compiled core and the model.
- `test_p51ctl_experiment.py`: 6 OK.
- `hopdiag-usb-audit/tests/test_p51ctl_firmware.py`: 2 failures, both encoding the old replay semantics (`test_retransmission_replays_without_reexecution`, `test_vectors_current`). They must be updated together with `fw_vectors.json` and `tools/p51ctl_model.py` (D-2).
- The host layer's retransmission of PING/STATUS/CAPS/VERBS (`p51ctl_link.py` lines 281–292) receives `;rep=1` replies that it parses correctly. After the patch, a replayed STATUS carries current fields.
- **A GCC fortify warning** in the first patch revision (replay code buffer 112 bytes for 118 possible) was fixed in the current patch: the buffer is now sized from `rcode`.

### IV-F014: correction of my earlier Unified Protocol Lab statement

- In round 1 I wrote that the takeover GUI did not use the control protocol. That was checked against `origin/claude/unified-protocol-lab-takeover` **without fetching**, i.e. at `757e9ca`. It was true there.
- After fetching, the branch head was `878127c`. Milestone C is:
  - **`36a9161`:** the shared protocol-1 host layer `hopdiag-ng/host/p51ctl_link.py`, with a real serial transport (`serial.Serial` at line 412), used by the CLI (`0e8f311`) and the validation runner.
  - **`a4d7fde`:** **GUI integration on the simulator only.** The GUI's control job runs the protocol-1 experiment on the Python model. The live P51_CTRL_1 path is disabled.
- **Distinction:** shared host-layer integration (real serial, CLI and runner) is done. Actual GUI-to-hardware control does not exist yet: the GUI is simulated. That matches the takeover handoff's own wording ("GUI simulator now uses protocol 1").
