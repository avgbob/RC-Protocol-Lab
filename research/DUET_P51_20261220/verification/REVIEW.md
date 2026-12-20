# Independent review of the Duet package

This review is separate from the preserved reports. Run `python3 verification/check.py` from the parent directory after fetching the pinned refs and TX commit 6a9cb5a7d3ac3492a857e80bd26a43d5c197c3c3. See results.txt for the calculations. The decoder uses a bit recurrence and CCITT over the unpadded frame, following TX XN297_EMU.ino at 0030585. It imports neither Duet nor the host decoder.

## Directly reproduced

All 85,902 events match as multisets within each session on capture, device time, channel, address, PID and payload. This checks packet bytes, not attribution of the sender. R1 and R2 A0 medians are 15,915 and 15,919 µs (742 and 810 intervals). R1 A045 covers 1,180 of about 2,084 slots. All 2,928 within-capture short bind intervals agree modulo four with the nearest slot count at 15,913 µs. Restricting to recorded channel 28 gives 2,926. P052 A007/A008/A029 include six bind frames labeled 72/61/12. Those labels do not establish transmitter retuning.

R2 A048 shows an empty frame 480 µs after A0, then two A0s and an A1. The last A0 to first A1 interval is 15,878 µs. The empty frame to A1 interval is 47,272 µs. The 51 frame occurs 16,396 µs after the sixth visible A1. P051 A051 shows 50 and 51 with the same identity suffix, 63,655 µs apart. Thus a fixed model-only byte is untenable. State, sequence and distinct event codes remain possible.

## Qualifications and discrepancies

* Only 480 and 474 µs have same-slot transmitter observations. The 483, 482 and 496 µs figures are projections using 15,913 µs. The last becomes 454 µs at 15,915. The addendum's 478 and 490 µs use a fitted grid. The R2 CSV's +2,282 µs uses a global fit with residuals approaching half a slot. These estimates have different origins. A seventh A1 is plausible, unobserved. Modulo-four agreement also allows a free-running counter through silent slots. A differing PID refutes universal echo, without proving an independent counter.
* The addendum's claim that Update_All only runs with 900 µs free is too strong. Multiprotocol.ino lines 775–783 can force an update after ten pending-input iterations before the normal slack check. Whether this happened is unknown. SGF22 lines 435–491 schedule polling at 125 through 600 µs in 25 µs steps, then 700 and 100 µs. Hence 925–1,400 µs are nominal callback offsets conditional on success. They are neither measured air times nor bounds under overruns. The 14th A1 schedules flight state, without a confirmation listen.
* Both source blobs match between the kit's base revision and the analyzed V13 branch. The kit contains images and manifests, no failed-bind trace. A shared base cannot establish the instrumented binaries' exact timing. The stock sequence supports a timing difference. Neither a mandatory two-A0 tail nor a diagnosis of failed P51 binds follows. Stale links, missed observations and acquisition failure remain alternatives. The ranking is a test priority, not a measured likelihood.

## Original pipeline replay

The stock fixture suite passed 19 checks with zero failures. The full seven-step run and separate export and closing checks reproduced all 43 generated data files (42 byte-identical, inventory.json identical after JSON parsing because P050 occurs in a different order). The decision table contributor_log_decision_table.csv is preserved editorial material with no supplied generator. See replay.txt. The kit closing results match byte for byte. P050's original export manifest fails as documented after privacy editing of progress.jsonl. All 86 P050 recording hashes pass. This does not affect the two P51 exports. The recorder ZIP independently matches the pinned decoder and 345 fixture line files.
