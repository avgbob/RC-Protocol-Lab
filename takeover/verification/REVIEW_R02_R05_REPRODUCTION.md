# Author reproduction of the independent review's R-02 to R-05 (2026-12-21, 14:10–14:25)

**Review:** branch `openhands/qwen-usbctl-review` @ `ecb13d2` (reports and verdict) on `1c02e90` (logs, harness, results). It was written by **an independent Claude session**; the branch name is historical.
**Author:** the takeover session. This is developer reproduction, not acceptance.
**Raw output:** `takeover/verification/results/review_repro_20261221/` (pinned run: `adv_cases.txt`, `results_adv.json`, `adv_cost.txt`, `elf_hashes.txt`; r4/r5: `run_review_c3x_ctl3x-r4.txt`, `-r5.txt`).

## Environment

| Item | Value |
|---|---|
| Takeover head | `b943927` |
| xPack gcc 8.3.1-1.4 tarball | `31338c3b…46597`, **downloaded and hash-verified** |
| Board package 1.3.1 tarball | `1b95420a…ffece3`, **hash-verified** (from a clone of `pascallanger/DIY-Multiprotocol-TX-Module-Boards`); `platform.txt` `a82b073a…4323` |
| Rebuild at head | USBCTL2 `5a45c491…` and c3x r5 `84c3d567…` byte-identical |
| ELFs under test | the committed `firmware.elf.xz` of c2 (`ctl-on-c2`), c3x r1 (`experimental/ctl3x`), r4, r5 |
| Reviewer tools | **Authoritative run (14:15):** the reviewer's portable scripts at `c3da4a9`, i.e. `setup_deps.sh` (pinned IV dependency **`7cb16db`**, blobs verified) and `run_review.sh`. Result: **REPRODUCED**: the ELF hashes `c546df2c…`/`416e4b97…`, 19 results with 5 FAIL, and the costs 9,315/9,643 are all identical to the recorded run (`results/review_repro_20261221/adv_cases.txt`, `adv_cost.txt`, `elf_hashes.txt`). r4 and r5 ran through the same pinned path with `C3X_ELF=` (`run_review_c3x_ctl3x-r{4,5}.txt`; "NOT REPRODUCED" there only means a different image from the recorded one). An earlier run at 14:10 used the unpinned IV head `76b12e5` through a symlink. Its case results were the same, but it is **superseded**, because the reviewer states that later IV commits change the USB stub. |

## Important scope fact

The review's c3x is **r1** (`27309597…`, source `1941df03`), not the r5 candidate (`84c3d567…`). Each case was therefore run against r1, r4 and r5.

## Results

| Finding | Reviewer's claim | c3x r1 | c3x r4 | c3x r5 | c2 | Author verdict |
|---|---|---|---|---|---|---|
| **R-01** A1 APPLY+STOP same write | 2 restarts when the APPLY reply exceeds 64 B | FAIL (65 B, 67 B) | FAIL | FAIL | PASS at s=1 (64 B), **FAIL at s=10 (66 B)** | **Reproduced** (also by `repro_r01_backpressure.py`, `963a274`) |
| **R-02** bus reset after the DTR-rise latch | the next host's `1 HELLO`, `2 PING` are discarded; 19 B still owed; no reply | FAIL, exactly as stated (42 / 42 / 19, `replies: []`) | **FAIL, identical** | **FAIL, identical** | n/a | **Reproduced; still present in r5.** r3's `note_absent()` re-bases `cut` only if a service call *observes* the absence, which a fast reset-then-reattach does not guarantee |
| **R-03** unplug/replug with no DTR edge | `gen` stays 1, ARM accepted without HELLO | FAIL, exactly as stated | PASS (`gen` 1→2, `NEED_HELLO`) | PASS | PASS (W_USB revoke) | **Reproduced on r1; already fixed by r3** (`p51ctl_note_absent` clears `dtr_prev`). The reviewer did not see r3–r5. The condition it relies on (a service call sees `!Serial`) is itself an R-02-class assumption; USBCTL3 must not rely on it |
| **R-04** autobind: `protocol_init()` returns with `CHANGE_PROTOCOL_FLAG` still set | `WAIT_FOR_BIND` + `ENABLE_BIND_CH` compiled in; early `return` at `Multiprotocol.ino:1329–1332` | — | — | — | — | **Reproduced statically** in `control-src` and `control3x-src`: `_Config.h:58` `ENABLE_BIND_CH`, `:65` `WAIT_FOR_BIND`; the block at `Multiprotocol.ino:1328–1334` does `WAIT_BIND_on; return;` before `CHANGE_PROTOCOL_FLAG_off`. `test_restart_invariant.py` checks only `Update_All`. A dynamic test is added with USBCTL3 (`test_usbctl3_matrix.py`, R-04 cases) |
| **R-05** worst-case instructions per `p51_service()` | 9,315 (c2) / 9,643 (c3x) | **9,643** | 9,696 | 9,696 | **9,315** | **Reproduced exactly.** New: r4/r5 are 9,696. All maxima are the `STATUS` duplicate path. Estimates only (CPI 1–2, 72 MHz: 129–269 µs) |

Other cases: A4, A5, A7, A8 pass on every image, as reported.

### Harness artefact found during reproduction (not a firmware result)

A6a and A6b inject the DTR-fall interrupt at **fixed r1 addresses** (`0x080035AC`, `0x0800351C`). On r4 and r5 those addresses are not the same instructions, the interrupt never fires (`fired: 0`), and the cases report FAIL. These six failures on r4/r5 are **not evidence about r4/r5**. The USBCTL3 tests locate injection sites from the ELF's symbols and the disassembly, and assert that the injection fired.

## Consequences for USBCTL3

1. R-01: needs the commit-point design (operator 14:03). Replies are not shortened.
2. R-02: the boundary must be detected from evidence the bus reset cannot erase. The reviewer's signal (`stale_left() > data_available()`, read masked) is exact: stale bytes leave the ring only through the sketch or through a reset.
3. R-03: keep r3's rule, but do not depend on a service call observing the absence (see 2).
4. R-04: make autobind explicit. The firmware cannot read the radio's autobind setting except through `IS_AUTOBIND_FLAG_on`; ARM is refused with `AUTOBIND` while it is set, and a pending computer restart is never withdrawn while `WAIT_BIND` holds the radio's flag.
5. R-05: report the maximum over states for every image, including USBCTL3.
6. Harness: no fixed addresses; every injection asserts that it fired.
