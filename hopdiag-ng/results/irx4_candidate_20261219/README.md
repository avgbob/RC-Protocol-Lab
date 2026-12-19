# Results of the 0.2.1 pre-hardware candidate (2026-12-19)

| File | Content |
|---|---|
| `test_results.txt` | full test set from a fresh clone (Linux, Python 3.13), with the pinned mpm-v2 checkout for the earlier dongle tests: 26 run, 26 pass (one after a fix and rerun, noted in the file), 5 not run |
| `regression_after_0.1.0_engine_changes.txt` | earlier tests and corpus replay tally (12 reproduced, 2 partial) after the 0.1.0 engine corrections |
| `heldout_first_run.json` | pre-registered held-out evaluation, first and only run |

Also run on Python 3.11 and 3.12: application self-test, `test_collections`, `test_irx4_families`, `test_irx4_link`,
`test_irx4_firmware_sim`, and `test_app_gui` with the server on that version: all pass. One run of
`test_irx4_firmware_sim` failed one check while five other test programs ran at the same time; it passes alone
(it paces a simulation against the wall clock).

Not run: five F35-engine tests that need host binaries built from the production driver; 0.2.1 on Windows (0.2.0 completed a simulated session on the operator's PC); anything
on an IRX4 module. Firmware: built, not flashed.
