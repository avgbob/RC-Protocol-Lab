# Reviewer test corrections: A2 and A6

The author's two claims about the reviewer's tests are **both correct**. The originals (`openhands-research/usbctl-review/tools/adv_cases.py` at `c3da4a9`) are unchanged, and their recorded run still reproduces exactly (14 PASS, 5 FAIL). Replacements: `tools/adv_cases_v2.py`.

| Case | Defect in the original | Replacement |
|---|---|---|
| A2 | Requires `PONG`. No image contains that string; PING answers `PING`. It could not pass on any firmware | Requires `SESSION` and `PING` |
| A6a, A6b | Inject at `0x080035AC` and `0x0800351C`, valid only for c3x r1. On c4, 5 of the 6 report `fired: 0`; the sixth fires at an unrelated instruction and passes for the wrong reason | Finds the same two `bl p51ctl_take()` calls in each image. On c3x r1 it asserts they are the original addresses |

**A2's original failure was still a true finding.** On c3x r1 the reply list was *empty*, so R-02 was real even though the pass condition was wrong.

## Results

| Image | A2 v2 | A6a v2 (3) | A6b v2 (3) |
|---|---|---|---|
| c3x r1 | **FAIL** (R-02 detected) | PASS | PASS |
| c3x r5 | **FAIL** (R-02 detected) | PASS | PASS |
| c4 r1 | PASS | PASS | PASS |
| c4 r2 | PASS | PASS | PASS |

**The replacements can fail.** 36 runs with a deliberate fault (the DTR fall hidden, or the latch hook disabled) all fail. For A6b the fault stops the discard loop from being reached and the old STATUS lines execute, which is the outcome the case guards against.

A2 v2 exercises c4's second guard, because this emulator does not run the reset wrap. The wrap itself is exercised by `tools/adversarial.py`.

No original case is removed, and no original failure is counted as a pass.

    IV_TOOLS=<deps/iv-7cb16db> python3 tools/adv_cases_v2.py --tools <usbctl-review/tools> --objdump <objdump> c3xr1=… c4=…
