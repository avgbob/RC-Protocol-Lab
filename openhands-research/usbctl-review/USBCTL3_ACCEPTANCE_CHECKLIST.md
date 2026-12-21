# USBCTL3 acceptance checklist (independent reviewer)

**Source requirements.**
- `CURRENT_HANDOFF.md`, "EXACT RESUME POINT (operator 14:03)", at `b94392723e2e07aa0bb32a5a37230a7601529f08` on `claude/unified-protocol-lab-takeover`.
- `takeover/verification/R01_FINDING_AND_PLAN.md` at the same commit.
- This review's findings R-01 to R-07 (`FINDINGS.md`).

**Scope.**
- Candidate `fw=p51r2c4` ("USBCTL3"), submitted as a review package.
- Offline only: no flashing, no RF.
- The reviewer writes no competing firmware correction. Reviewer-side test tooling (harnesses, cases) may be extended.

**How to read this.**
- Every item needs evidence that the reviewer can **re-run**. Every pass criterion is an **exact** value.
- "0 or 2" style tolerances fail the item (b943927 step 2).
- Each item is marked PASS, FAIL or NOT SHOWN in the review report. Any FAIL or NOT SHOWN in sections A–C blocks ACCEPT.

## A. Identity, provenance, preservation (b943927 steps 4, 6; R-06)

| # | Requirement | Reviewer check | Pass criterion |
|---|---|---|---|
| A1 | New identifier `fw=p51r2c4`; new tree or revision | Read source and `BENCH_PROVENANCE.json` | fw id in the image strings; source commit named; tree clean |
| A2 | Byte-identical rebuild | `build_variants.py` (or the named script) with xPack 8.3.1-1.4, board 1.3.1 (`platform.txt` `a82b073a…`) | Rebuilt bin SHA-256 = committed = package |
| A3 | ELF corresponds to bin | `objcopy -O binary` of the ELF | Byte-identical prefix; only the 24-byte MULTI signature follows |
| A4 | c1, c2, c3x r1–r5 and TFIX1 preserved | Hash the committed images | c1 `510b8ec1…`, c2 `5a45c491…`, TFIX1 `b3be0d35…`, c3x `27309597…`, r4 `8ee0df35…`, r5 `84c3d567…` unchanged; ELFs and source present |
| A5 | TFIX1 separate | Binary diff vs R2 | USBCTL3's diff vs c2 touches no `loop()` timer code, unless declared and reviewed separately |
| A6 | Review package | Package manifest and verifier (`review-packages/usbctl-comparative` style) | Manifest verifies; package hash recorded; the contents match the repo |
| A7 | Change surface | Binary diff USBCTL3 vs c2 (`iv_binary.py`) | Only the declared functions differ; nothing reachable from `SGF22_callback` or interrupt vectors except a declared USB hook |

## B. R-01: APPLY commit point and cancellation (b943927 steps 2, 3; R-01 plan)

**B0.** The contract is written as one authoritative rule in `CONTROL_PROTOCOL.md`:
- the commit point;
- the bounded input snapshot;
- the precedence list;
- the behaviour when the output queue is full or the host stops reading.

The reviewer reads the rule, then checks that each test below asserts exactly that rule.

| # | Case (on the compiled image; reviewer re-runs and adds its own) | Pass criterion |
|---|---|---|
| B1 | APPLY + STOP in one chunk, host read rate 0, 1, 8, 16, 32, 48, 64 B/call | Exactly the number of restarts the rule predicts for each rate (expected: 0 for a revocation before commit), same at every rate |
| B2 | Reply length across the 64-byte boundary: `s=9→10`, `s=99→100`, `e=9→10`, `e=99→100`; fw-id length as built | Outcome independent of reply length; no reply shortened (operator) |
| B3 | Every revocation mechanism immediately **before** the commit point: STOP, DISARM, HELLO, Option veto, lease expiry, link watchdog, scope change, bind, USB loss (`!Serial`), reconnect (DTR fall/rise), bus reset | 0 restarts; reply/notice as specified |
| B4 | The same mechanisms immediately **after** the commit point | Exactly 2 restarts (apply, revert), or the number the rule states, never a mix |
| B5 | Fragmented and coalesced input; continuous incoming traffic during the snapshot | Commit within the stated bound (number of calls); continuous input never postpones it indefinitely |
| B6 | Full output queue; host stops reading (read rate 0) | Cancellation still processed; no deadlock; defined behaviour of pending replies |
| B7 | Cancellation read independently of reply progress | Revocation verbs and reasons processed while `out_len` ≠ 0 |
| B8 | Radio-originated configuration change while a USB APPLY is staged or cancelled | Radio restart preserved, never withdrawn; USB one cancelled as specified |
| B9 | Scheduler cost of the revocation pre-scan | Per-call max instructions reported; within the timing criterion (section E) |
| B10 | Regression of the original contract | `repro_usbctl1.py` IV-F001 cases and the IV `run_regression.sh` (findings `--fixed`, scope sweep, differential) PASS on USBCTL3 |

## C. Reconnect, reset, lifecycle (R-02, R-03; b943927 steps 2, 3)

These apply if USBCTL3 carries a connection latch, as c3x does. If it is based on c2 without one, N1 and N2 apply instead, and the reviewer re-examines them.

| # | Case | Pass criterion |
|---|---|---|
| C1 | R-02: DTR-rise latch, then a bus reset before the stale discard, then a new host's `HELLO`/`PING` (review case A2) | New host's bytes read; `SESSION`, `PING` replied; no residual stale count |
| C2 | R-02 variants: bus reset at 0, partial and complete discard; a reset without any prior latch; a reset during a pending APPLY | Same; pending APPLY never commits after the reset |
| C3 | R-03: unplug/replug while the port is open, with no DTR edge reaching the device (review case A3) | New connection recognised: authorization invalidated, HELLO required, duplicate memory cleared |
| C4 | R-03: every lifecycle change (DTR fall/rise, `!Serial`, configured→unconfigured, bus reset) | Authorization invalid; handshake required; no reply from an earlier connection delivered to a new one |
| C5 | Double and rapid reconnects between polls; counter wrap at 2^32; interrupt-delivered DTR edges inside the read loop and the discard (review A4–A6) | As recorded for c3x (all PASS), on USBCTL3 |
| C6 | Bytes written before DTR | Behaviour documented; consistent with the host layer (U-5) |
| C7 | Bootloader resets (Maple 1200-baud/DTR-fall, "1EAF") | B1/B2 differential identical to c2 |

## D. R-04: autobind and radio ownership (b943927 step 3)

| # | Requirement | Pass criterion |
|---|---|---|
| D1 | Autobind behaviour explicit in `CONTROL_PROTOCOL.md` | Stated rule: what ARM/APPLY do when the model's autobind bit is set |
| D2 | No implicit bind | With autobind on and the bind channel low, no control action leaves RF stopped or starts a bind; executed on the compiled `loop()`/`Update_All()`/`protocol_init()`, not only argued |
| D3 | Radio ownership | A radio-raised restart is never withdrawn, including the `protocol_init()` early-return path (`WAIT_FOR_BIND`) |
| D4 | Invariant test covers `protocol_init` | `test_restart_invariant.py` (or a successor) fails if a return inside `protocol_init` can leave the flag set without a matching rule |
| D5 | Autobind on and off in the B/C matrices | Both settings run; exact outcomes |

## E. R-05: timing and cost (b943927 step 5)

| # | Requirement | Pass criterion |
|---|---|---|
| E1 | Per-call instruction counts on the compiled image, maximum over states | The reviewer's `adv_cost.py` (extended for USBCTL3 paths) reproduces the author's maximum ±0 |
| E2 | Estimates kept apart from measurements | Documents label every time figure as an emulated estimate; no physical claim |
| E3 | Instruction-count documentation corrected | No single-state figure is presented as the maximum; c2 9,315 and c3x 9,643 are cited correctly |
| E4 | Budget | Estimated maximum per call at CPI 2 and 72 MHz < 500 µs; the 1,500 µs start guard is unchanged or a change is justified |

## F. R-07 and protocol hygiene (b943927 step 3)

| # | Requirement | Pass criterion |
|---|---|---|
| F1 | Duplicate handling (review A8) | Replay `;rep=1` with current fields; `SEQ_REUSED`; read-only verbs re-executed: unchanged from c2 unless the rule says otherwise |
| F2 | R-07: last-command-only memory | Documented as a host obligation, or extended; ARM retransmission after another command has defined behaviour |
| F3 | Sequence correlation, reply ordering, session isolation | No reply carries another session's `s=`; ordering preserved under backpressure |
| F4 | Scope gate (F002) | 336-combination sweep PASS |
| F5 | Overlong lines, malformed lines (review A7) | `LINE_TOO_LONG`, then the next line executes |

## G. Test process (b943927 step 2)

| # | Requirement | Pass criterion |
|---|---|---|
| G1 | Tests written first, failing where the defect exists | New tests FAIL on c2 and c3x r4/r5 with exact expected values, PASS on USBCTL3; the failure list is recorded |
| G2 | Whole applicable suite on every image | Combined regression runs F001/R-01 cases on c1, c2, c3x r1–r5 and USBCTL3; historical expected failures listed separately from new regressions |
| G3 | Harness read rate configurable | Emulator and PC harness both accept a host read rate; the PC harness no longer takes every reply instantly |
| G4 | The reviewer's own cases | `run_review.sh` with `C2_ELF=<USBCTL3>`: A1 and A2/A3 (if a latch is present) PASS; the differences from the recorded run are exactly the intended fixes |

## Verdict rule

| Verdict | When |
|---|---|
| ACCEPT | All of A–G PASS |
| ACCEPT WITH CONDITIONS | A–C PASS, and the open items in D–G are documentation or bench preconditions with an owner |
| REJECT | Any FAIL in A–C, any exact-value test that holds only under a tolerance, or a hidden change surface (A7) |

Hardware validation stays on hold until the verdict, and its own steps (T3/A) remain separate.
