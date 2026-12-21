# R-01 (independent review by a separate Claude session; branch name `openhands/qwen-usbctl-review` is historical): reproduced by the author, 2026-12-21

**Status.**

- The c3x **rejection** is reproduced and accepted: do not promote or distribute c3x r1–r5.
- USBCTL2 (c2) shows the same defect under backpressure.
- USB-control hardware validation is **on hold until R-01 is resolved** (operator, 13:59).
- The independent findings branch `openhands/qwen-usbctl-review` was **not on the remote** when this was written: 41 refs, none for OpenHands or Qwen. R-02 to R-05 have therefore not been reproduced from the reviewer's own text yet.

## Reproduction (`repro_r01_backpressure.py`, `results/r01_backpressure.json`)

The test sends `5 APPLY <h>` and `6 STOP` in **one** USB chunk, then counts the radio restarts. The F001 contract
expects **0**. The column headings are the bytes the host takes from the module's USB transmit per service call.

| Image | 64 | 48 | 32 | 16 | 8 |
|---|---:|---:|---:|---:|---:|
| USBCTL2 c2 `5a45c491` | **0** | 2 | 2 | 2 | 2 |
| c3x r4 `8ee0df35` | 2 | 2 | 2 | 2 | 2 |
| c3x r5 `84c3d567` | 2 | 2 | 2 | 2 | 2 |

The author's original F001 reproduction (`repro_usbctl1.py`, tx 64) also **fails on c3x r4 and r5**: the flag is
still pending after the pass, with STOP, DISARM and HELLO alike. It passes on c2.

## Root cause (shared core, `P51_usb_control.h` `poll()`)

A poll executes **at most one line**, and reads **no input while a reply is pending** (`if(S.out_len) return false`).

- APPLY raises the restart in the service call that executes it.
- The same-chunk STOP is read only after APPLY's reply has fully left the module.
- `Update_All()` consumes the restart flag at the end of the pass.

So cancellation holds only if APPLY's reply leaves in one transmit chunk *within the same pass*:

- c2's `APPLIED_RX04` reply is exactly **64 bytes**, one USB chunk, and only when the host takes 64 bytes per call;
- c3x's is **65 bytes** (`fw=p51r2c3x` is one character longer).

c2's F001 pass was **accidental**. It depended on reply length, the USB packet size, and the host's read rate.

## Why the author's acceptance missed it

1. The F001 reproduction on compiled images was run on c1 and c2 only, **never on c3x**.
2. The PC harness (`p51ctl_harness.cpp`) takes every reply instantly, so the backpressure path cannot occur there. The 44-test corpus and the 600-stream differential therefore could not see it.
3. The c3x adversarial test A5 **accepted "0 or 2 restarts"** for a pending APPLY. That tolerance hid exactly this difference.
4. No test varied the host's read rate (`tx_accept`) for state-changing sequences. The emulator default (64) equals the USB packet size, the one value at which c2 happens to pass.

## Fix plan (new candidate, provisional id **USBCTL3** `fw=p51r2c4`; nothing patched yet)

The fix must **not** shorten replies (operator).

- **Commit point (R-01).** APPLY *stages* the restart. The restart reaches the radio only at an explicit, documented commit point that does not depend on output. Proposed:
  - the commit happens at the first service call **after** the call that executed APPLY, provided that call has consumed every byte that was in the receive ring when APPLY executed;
  - revocation verbs (STOP, DISARM, HELLO) and all revocation reasons are processed **before** the commit check in each call, even while a reply is pending, because input reading for revocation scanning must not be blocked by `out_len`;
  - a revocation before the commit point always means 0 restarts; after it, always 2 (apply, then revert).
  - Documented in `CONTROL_PROTOCOL.md` as one authoritative rule.
- **R-02.** Reconnect/reset race discarding valid initial commands: reproduce from the reviewer's text first.
- **R-03.** Connection lifecycle changes must invalidate authorization and require HELLO (c3x semantics), re-derived on top of the corrected core.
- **R-04.** Autobind: make it explicit, keep radio ownership, and add no implicit bind.
- **R-05.** Correct the instruction-count documentation.
- **Tests to add before any fix:**
  - an R-01 matrix over the host read rate and reply lengths, for every state-changing verb and every revocation;
  - the F001 reproduction run on **every** candidate image automatically, in the combined regression;
  - the harness given a configurable host read rate.
- Preserve all images, source and evidence (c1, c2, c3x r1–r5). The next candidate gets a new identifier and goes to the independent Claude reviewer (OpenHands models may verify in parallel) **before** any hardware request.
- TFIX1 stays separate.
