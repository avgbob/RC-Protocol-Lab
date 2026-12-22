#!/bin/sh
# Reproduce the upstream scheduler audit. No hardware, no arm toolchain.
# Run from anywhere. Writes logs/ next to this script's parent.
set -eu
cd "$(dirname "$0")"
gcc -std=c11 -Wall -Wextra -O2 -o /tmp/scheduler_host scheduler_host.c
/tmp/scheduler_host | tee ../logs/scheduler_host.txt
gcc -std=c11 -Wall -Wextra -O2 -o /tmp/usa_d_bound usa_d_bound.c
/tmp/usa_d_bound | tee ../logs/usa_d_bound.txt
gcc -std=c11 -Wall -Wextra -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer -o /tmp/usa_d_xn297 usa_d_xn297.c
ASAN_OPTIONS=detect_leaks=0:abort_on_error=1:halt_on_error=1 /tmp/usa_d_xn297 | tee ../logs/usa_d_xn297.txt
python3 analyze_evidence.py images
python3 analyze_evidence.py hopdiag33
python3 analyze_evidence.py periods
echo OK
