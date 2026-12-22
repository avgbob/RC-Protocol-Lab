#!/bin/sh
# The bench script's own offline runs. The script is private: BENCH_CHECKS names the program in the private folder that runs
# them. Without it this check fails; it is never skipped.
. "$(dirname "$0")/run_one.inc"
: "${BENCH_CHECKS:?name the private program that runs the bench script offline}"
"$PY" -W ignore "$BENCH_CHECKS"
