# USBCTL3 c4 r2: independent acceptance

**Verdict: REJECTED** for exactly this candidate:
`1fa0363e06946a96c6a09a2798ee4c207bab3c8e5eb6c93fee81717f3007af8a` (`fw=p51r2c4`, 68,964 bytes, source `1dd2fd3`, integration `9d9b248`).

**Why.** Two statements of the authoritative contract (`CONTROL_PROTOCOL.md` §3.2) are false in the compiled image, and both sit in checklist sections B and C. The checklist's verdict rule is "any FAIL in A–C: REJECT".

1. **RA-01 (C4):** replies of an earlier USB connection are delivered to a later one.
2. **RA-02 (B5):** with `\r\n` line ends, which the project's own host library sends, input arriving *after* APPLY can hold the restart back beyond the stated bound.

**How serious.** The rejection is narrow. No test made control transmit when it should not, take a radio-owned restart, survive a revocation, or execute an old connection's command. R-01 to R-04 are genuinely fixed. Both findings look correctable without changing the design. Details and required corrections: `FINDINGS.md`.

## Three separate questions

| Question | Answer |
|---|---|
| Software acceptance | **REJECTED** (RA-01, RA-02) |
| Integration readiness (may Milestone E build on it?) | **Not as a frozen foundation.** The verbs, reply formats and cancellation semantics were sound under test, so work against the interface can continue. Pin nothing to this hash, and do not rely on "no reply crosses connections" |
| Physical validation | **NOT TESTED.** Nothing was flashed and nothing was transmitted |

## Verdicts by area

| Area | Verdict | Basis |
|---|---|---|
| Build reproducibility | **PASS** | Byte-identical rebuild; control-disabled build equals R2 (`BUILD_REPRODUCTION.md`) |
| Historical defect reproduction | **PASS** | R-01 to R-05 and IV-F001/F002/F003/F012 reproduced on the old images |
| Contract correctness | **FAIL** | RA-01 and RA-02 contradict it; RA-05 lists wrong or missing statements |
| Firmware implementation | **FAIL** against the contract | RA-01, RA-02 |
| Adversarial robustness | **FAIL** | RA-01, RA-02. Cancellation, ownership, watchdog, autobind and stale-input cases held |
| Regression integrity | see "Status of long runs" | |
| Offline timing and resources | **PASS as an estimate, with a correction** | RA-04: the published maximum omits the USB driver's own instructions |
| Readiness for single-module hardware validation | **NO** | Needs a corrected candidate and a short re-review |
| Physical hardware validation | **NOT TESTED** | |
| Overall operational readiness | **NOT READY** | |

## Checklist (`USBCTL3_ACCEPTANCE_CHECKLIST.md`)

| Items | Result |
|---|---|
| A1–A7 | PASS |
| B0 | PASS (one authoritative rule exists), with the errors in RA-05 |
| B1–B4, B6–B8 | PASS. B4: a second APPLY over a running preset gives 1 restart, not the table's 0 (RA-05) |
| **B5** | **FAIL** (RA-02) |
| B9 | PASS with RA-04 |
| B10 | PASS with explanation. The findings and scope sweeps pass. The pinned differential **fails as written**; see below |
| C1–C3, C5–C7 | PASS (C7 from the project's own latch suite) |
| **C4** | **FAIL** (RA-01) |
| D1, D3–D5 | PASS |
| D2 | PARTLY SHOWN: held in every case, but both emulators model `Update_All()` and `protocol_init()` instead of running the compiled ones (not a blocking section) |
| E1, E2, E4 | PASS (E1: 10,123 reproduced exactly) |
| E3 | NOT MET (RA-04) |
| F1–F5 | PASS, except that F3's session isolation is affected by RA-01 |
| G1–G3 | G1, G3 PASS. G2: see "Status of long runs" |
| G4 | PASS once A2 and A6 are corrected (`REVIEWER_TEST_CORRECTIONS.md`) |

**The pinned IV differential.** The author attributes c4's differences to two rules added after that model was written. I did not take that on trust. The original keeps only one example per kind, which could hide a third cause, so I added exactly those two rules to the model and counted every disagreement. On 200 streams, 21 disagreeing streams fall to 1. That one is RA-03, which the author had not reported.

## Status of long runs

Still running when this verdict was first published: the combined regression (first 22 suites of 45: all PASS), the full 139-case matrix on c4 r2, and the full-size adversarial run (the quick run is complete, and so is the interrupt group so far). They cannot change the verdict to ACCEPT. Results will be added in a follow-up commit.

## Independence and limits

- The reviewer is a separate Claude session, of the same model family as the author. Shared blind spots are possible.
- The emulator `tools/rv_emu.py` was written for this review. It runs the image's real USB driver code, which the author's emulator replaces with stubs. That difference is how RA-01 was found. RA-01 also reproduces on the author's emulator.
- `Update_All()` and `protocol_init()` are modelled, as they are in the author's emulator.
- Host-controller behaviour, interrupt load, flash wait states and real timing are not established.

## Next authorised step

The author corrects RA-01 and RA-02, amends the contract for RA-04 and RA-05, and submits a **new revision with a new hash**. Re-review can then be limited to section A, B5, C4, the changed functions and one full regression. No flashing before that.
