# Stage 2 focused regression (interrupted by a pause request)

Same tests on the branch (s2_new_*) and on the baseline 63c8ff0 in a separate git worktree (baseline_63c8ff0/).
Each file is one run's full output. "fail=1" in a summary counts the line "FAILURES: 0".

| test | branch | baseline |
|---|---|---|
| test_frame_classes | FAILURES: 0 | FAILURES: 0 |
| test_irx4_link | FAILURES: 0 | FAILURES: 0 |
| test_irx4_continuous | FAILURES: 0 | FAILURES: 0 |
| test_engine | IndexError at start (same on baseline: needs an argument; not a regression) | same |
| test_c1_hw_p51 | stopped mid-run for the pause | stopped mid-run for the pause |

Not yet run: test_runner_handles, test_contrib_recorder (runner now opens the live module through ReaderLink).
