# Regression results

Reviewed merge commit: `63b7ffa23f7f54171a881f84fd46551c633b6e90` (documentation commit will follow; no tested product content changed). Python 3.12.14.

- All standalone hosted scripts under `hopdiag-ng/hosted/tests/test_*.py` passed after installing the Playwright headless shell. Their first browser attempts failed solely because that executable was absent; the rerun logs replace those initial attempts.
- `sh hopdiag-ng/hosted/compose-smoke.sh` passed after checkout file permissions were made world-readable for Docker COPY. The first two attempts failed because this workspace's clone had source mode `0600`; the second reached a failed analysis due to unreadable copied analyzer files. The successful third run includes queued analysis and cleanup. See `logs/compose-smoke.log.gz`.
- Disposable PostgreSQL 16.6 store test passed with `REQUIRE_POSTGRES=1`, an actual local container, and psycopg 3.3.10. See `logs/postgres-disposable.log.gz`.
- `takeover/run_combined_regression.sh`: 35 PASS, 2 FAIL, 1 SKIPPED on its initial run (see `combined/SUMMARY.txt`). `verify_stage6` passed separately after fetching pinned upstream commit `0030585a9302fcad39c986c70af89b88bbd3eb58`; see `logs/verify_stage6-rerun.log.gz`. The host harness failure was reproduced with its focused test on the untouched takeover baseline, so it is inherited, but still a failing mandatory regression. The USB audit was skipped because pinned `GCC_BIN` and `BOARD` are unavailable. No skip is counted as a pass.
- Shared contracts, HOPDIAG log analysis and differential, transmitter evidence, control states, P51 workflows, scheduler, UX workflows, GUI browser, extracted package, manifest check and other individual suites are listed with exact statuses in `combined/SUMMARY.txt` and their raw logs. `node --test hopdiag-ng/app/ux/tests/test_guidance_units.js` passed separately.

No GitHub Actions run against the final documentation commit is recorded here yet. CI must run on that exact SHA before acceptance.

Hosted CI on product-identical review commit `bd27fa4d65890afe0b628a0b9d122bfe058087a7`: Phase 3 run 50882650326 passed all three jobs; Docker run 50882654658 passed both jobs. A documentation-only final commit follows and will be dispatched separately against its exact SHA.
