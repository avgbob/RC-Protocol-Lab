#!/bin/sh
# Reproduce the upstream scheduler audit. No hardware, no arm toolchain.
# Run from anywhere. Writes logs/ next to this script's parent.
set -eu
cd "$(dirname "$0")"
gcc -std=c11 -Wall -Wextra -O2 -o /tmp/scheduler_host scheduler_host.c
/tmp/scheduler_host | tee ../logs/scheduler_host.txt
python3 analyze_evidence.py images
python3 analyze_evidence.py hopdiag33
python3 analyze_evidence.py periods
echo OK
