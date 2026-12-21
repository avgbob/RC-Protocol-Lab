# Execution results (actual commands, exit codes and counts)

**Environment**
- Linux workspace, Python 3.13.18.
- RC-Protocol-Lab cloned from GitHub and checked out detached at `76d1f7c57a55da1d6c5e7cd4d42d96aeeb6e54a7`.
- DIY-Multiprotocol-TX-Module fetched at `0030585a9302fcad39c986c70af89b88bbd3eb58` (blobless clone) and placed as the sibling `verify_stage6.py` expects.
- No firmware was compiled: the pinned xPack ARM GCC 8.3.1-1.4, STM32F1 1.3.1 and `do_version.exe` are not available here.
- No MCU, radio or USB timing was measured.

Full logs are in `logs/`:
- `repo_checks.log`
- `test_p51_independent.log`
- `run_experiments.log`

## 1. The repository's own checks at `76d1f7c`

Command: `P51_ROOT=…/p51-v13 sh tests/run_all.sh`

| Command | Exit | Result |
|---|---|---|
| `python3 verify_stage1.py` | 0 | 9 presets. Addresses and hops as listed below. |
| `python3 verify_stage2.py` | 0 | "Confirmation TX completion, TX timeout, RX timeout and bounded decode paths present" |
| `python3 verify_stage3.py` | 0 | "Logger isolation, six-byte payload, loss report, and option-independent logical RF scheduling: PASS" |
| `python3 verify_stage4.py` | 0 | "Stock-grid A0 tail and RX07/08 operational-only path: PASS" |
| `python3 verify_stage6.py` | 0 | "Original package, signature, reconstructed source and build-object hashes: PASS (61492 bytes; 17 kit files)". It exited 1 on the first try, before the sibling `DIY-Multiprotocol-TX-Module` checkout existed (finding C12). |
| `python3 -m unittest -v test_scheduler_service` | 0 | Ran 8 tests, OK |
| `cd contributor-kit && python3 -m unittest -v test_recorder` | 0 | Ran 8 tests, OK |

`verify_stage1.py` output:

```
RX00: 550800148f row=3 selector=0 hops=(21, 52, 36, 68) A1=14
RX01: 55090013f1 row=3 selector=0 hops=(21, 52, 36, 68) A1=14
RX02: 55090013f1 row=3 selector=0 hops=(21, 52, 36, 68) A1=28
RX03: 55090013f1 row=3 selector=0 hops=(21, 52, 36, 68) A1=28
RX04: 55090013f1 row=3 selector=0 hops=(21, 52, 36, 68) A1=28
RX05: 5541000f72 row=0 selector=0 hops=(12, 42, 27, 57) A1=14
RX06: 5541000f72 row=0 selector=0 hops=(12, 42, 27, 57) A1=28
RX07: 55090013f1 row=3 selector=0 hops=(21, 52, 36, 68) A1=0
RX08: 550800148f row=3 selector=0 hops=(21, 52, 36, 68) A1=0
```

What these checks do:
- `verify_stage2`, `verify_stage3` and `verify_stage4` are static string assertions on the source.
- The two unittest files run behavioural models. `test_scheduler_service.py` models two service calls per gap, which the firmware loop does not do (finding C4).
- `test_recorder.py` feeds hand-made lines that always start at IDENT, so it cannot see finding C1.

## 2. Independent behavioural suite

Command: `P51_ROOT=…/p51-v13 python3 -m unittest -v test_p51_independent`

Result: **exit 0. Ran 27 tests, OK** (8.6 s).

| Class | Tests | Content |
|---|---|---|
| SourceFacts | 4 | `TXRX_OFF` writes CONFIG=0 (lines 174–179); CE macros empty on STM32; debug prints compiled out and the ACK string absent from the shipped binary; the service loop sits inside the repeating `Update_All` loop |
| RadioState | 9 | V13 warm A1 #2–14; diagnostic RX00–02 cold at `76d1f7c`; `80a675f` warm baselines but cold listening presets; no PRX→PTX switch in any variant or preset; hypothetical PRX→PTX failure reproduces the historical 1/13 pattern; passive TX_DS read gives 14/14 with an identical write list; timeout power-down; first bind poll late |
| Logger | 14 | sustained logging; deadline condition; line lengths; backpressure accounting; overflow deferral; disconnect splice; pre-connection discard; RX07/RX08 procedure; tail truncation; logging disabled; sequence wrap; RX07/RX08 classification; pinned versus post-pin recorder on exact-V13 runs |

**Seven `test_DEFECT_*` characterisation tests pass.** Passing means the defect is present at `76d1f7c`:

```
test_DEFECT_complete_capture_with_unsent_tail ... ok
test_DEFECT_disconnect_mid_line_loses_record_uncounted_and_splices_next_capture ... ok
test_DEFECT_more_than_two_service_calls_per_operational_gap ... ok
test_DEFECT_overflow_report_is_deferred_while_replies_continue ... ok
test_DEFECT_pinned_recorder_reports_exact_v13_baseline_as_unverified ... ok
test_DEFECT_records_before_port_open_mark_every_bind_capture_as_data_loss ... ok
test_DEFECT_rx07_rx08_procedure_cannot_produce_a_clean_reconnect_classification ... ok
```

One candidate defect was **not** reproduced, and its test was removed rather than kept:
- The candidate: replying captures are labelled partial because of a trailing fragment.
- With one line per USB packet, the model always ended on a line boundary.
- It is listed as low risk in the logger audit.

During development, the model's first versions failed 5 tests, which were then corrected:
- Two showed model errors: the launch time origin and the host packetisation.
- Two showed that a test needed a different phase or a different preset to reach the condition: the deadline-overrun test, and the 14-A1 historical image.
- One was the trailing-fragment candidate above, refuted rather than fixed.

The final suite is the one recorded in `logs/test_p51_independent.log`.

## 3. Model experiments

Command: `python3 run_experiments.py`. Exit 0. Full output in `logs/run_experiments.log`.

| Experiment | Result | Defaults or assumptions |
|---|---|---|
| E1, service calls per 2,750 µs gap | 68–80 (50 µs format), 48–74 (120 µs), 12–66 (250 µs), 3–48 (500 µs), 2–14 (1,000 µs); 0 overruns | format cost assumed; Update_All 25 µs assumed |
| E2, line lengths | OP_REPLY 34–39 bytes; all real events max 45; median 38; synthetic worst 82; OP_REPLY stream 9,824 B/s | — |
| E3, host drain threshold | losses below about 16 kB/s; at 8 kB/s, 2,117 lost with **0** LOG_OVERFLOW | host rate is the variable |
| E4, host stall | 50–250 ms: 0 drops; 300 ms: 6; 500 ms: 57; 1,000 ms: 182; one LOG_OVERFLOW each | 200 kB/s host |
| E5, A0_TX_DONE `b` | always 500 (scheduled offset); first poll 55 µs late | send cost 180 µs (MEASURED, calibration) |
| E6, CONFIG before each transmission | V13: A1#1 00, A1#2+ 02, first CTRL 02. Diagnostic `76d1f7c` RX00/03/04: all 00. `80a675f` RX00 like V13; RX03 all 00. | — |
| E7, records made before the port opens | `76d1f7c`: `corrupt_or_overflow`, "DATA LOSS". `bcb056c` behaviour: `complete_capture`. RX07/RX08 as instructed: identity None, 756 replies, "DATA LOSS". | — |

## 4. Limitations

- No measurements on the MCU, radio, USB host or aircraft. All timing figures are either MEASURED values quoted from the repository's calibration report or MODEL outputs under named assumptions.
- The STM32F1 core (`usb_cdcacm.c`, `usb_serial.cpp`) is not in the repository. Its behaviour is taken from Codex's quotations in `LOGGER_REVIEW_CHECKPOINT.md`, including that `usb_cdcacm_tx` never waits, that the ring holds 255 bytes, and what `Serial`'s truth value means. None of it was read directly.
- The historical CONFIRM_LISTEN image and its raw export are not available. The DeepSeek audit's description was used and is marked as such.
- `80a675f` was checked only for whether it closes the findings; it was not reviewed line by line.
