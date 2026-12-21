# Hardware validation checklist (not executed)

Nothing here has been run, and no item may be reported as validated without the listed measurement.

The executable first step is `FIRST_HARDWARE_TEST.md`. It covers H0, H4 (service_max_us from LOG_TIMING), H5, H6 (link watchdog), lease expiry and H8 (aircraft off, so the throttle is not exercised). H2 and H3 are now offline facts: the compiled-out images equal R2, and only `SGF22_init()` and `p51_service()` differ in the control image.

**Bench:** IRX4 Plus, EdgeTX radio, P-51 restrained, propellers off, motors disconnected. Transmit only on the bench.

| # | Check | Measurement | Pass |
|---|---|---|---|
| H0 | R2 image identity before every run | SHA-256 of the flashed file; `EPOCH` record in the log | e41004b8…652e4 |
| H1 | Case B: unchanged R2 baseline | R2 USB log, 10 min per preset in use; SEND-to-SEND from a receive-only capture | Matches the Phase 5 baseline |
| H2 | Case C1: control compiled out | Image SHA-256 | Byte-identical to R2 |
| H3 | Case C2: compiled in, option ≠ 2 | Same as H1, plus `service_max_us` histogram | No difference from H1 beyond counting noise; no new code on the RF path (function diff, offline) |
| H4 | Case D: option 2, armed, idle | H1 measurements, plus PING every 500 ms | `service_max_us` < 500 µs; no lateness increase |
| H5 | Case E: APPLY RX00→RX04→RX00 | Log EPOCH records; receive-only capture of A0/A1 | One re-init per APPLY; identity and hops match the table |
| H6 | Watchdog | Unplug USB while armed with RX04 active | Revert to the EdgeTX preset within 2.5 s (EPOCH record) |
| H7 | Transmitter veto | Change option 2→0 at the radio while armed | Revert within one service call |
| H8 | Throttle | Radio throttle at minimum throughout D and E; receiver output measured | Throttle never above minimum |
| H9 | Reset | Power-cycle while armed | Comes up disarmed with the EdgeTX preset |
| H10 | Scheduler (separate build) | Count 32,768 µs events per hour, before and after any S-1 fix | Reported separately; not part of USB acceptance |

Record Windows and Linux host results separately. Offline results (this branch) are not hardware validation.
