# Results of the 0.1.0-beta candidate (2026-12-19)

| File | Content |
|---|---|
| `test_results.txt` | full test set run from a fresh clone (Linux, Python 3.13), with the pinned mpm-v2 checkout for the earlier dongle tests |
| `regression_existing_tests.txt` | the earlier tests after the engine changes, and the acceptance-corpus replay tally (12 reproduced, 2 partial: unchanged) |
| `heldout_first_run.json` | the pre-registered held-out evaluation, first and only run |

Firmware build: `hdng-rx-irx4plus-0.1.0-beta-UNTESTED.bin`, 25,016 bytes program, built twice with identical SHA-256
`6f78047c662ba0f21c41c9c506c2345462598af21c5a22e32ebda506acc42201`. Not flashed.

Not run: five F35-engine tests that need host binaries built from the production driver; anything on a Windows
computer; anything on an IRX4 module.
