# Historical reproduction

`python3 takeover/alignment-repair/iv_align_check.py --lab .` executes the original `LiveExperiment._monitor_d` with A048 stock A0 lines. Output: `initial_reproduction.log`. The independent source script was copied from research commit `76b12e5` for reproducibility. It compares identical 32-byte buffers, independent receiver tails, and a missed first A0. This is simulated instrument behavior using preserved bytes, not a physical two-receiver measurement.

The corrected dual-receiver negative assertion was run against an isolated checkout of the unmodified takeover baseline `df0ceca`. It failed as expected: the old implementation retuned receiver 2 to channel 21 on repeated A048 replay despite unsupported alignment. Raw output is preserved in `historical_negative_test.log.gz`. The same test passes on this branch. The isolated baseline test file was restored afterward.
