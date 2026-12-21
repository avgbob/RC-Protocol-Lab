#!/bin/sh
# Full regression for the consolidated image. Run from p51-v13:  sh consolidated-build/run_regression.sh
# Needs: python3, g++, a DIY-Multiprotocol-TX-Module checkout with 0030585a (P51_MULTI_REPO or sibling).
set -u
echo "# commit: $(git rev-parse HEAD)  tree clean: $(test -z "$(git status --porcelain -- buildsrc)" && echo yes || echo no)"
echo "# python: $(python3 --version 2>&1)  g++: $(g++ --version | head -1)"
run() { echo; echo "\$ $*"; "$@"; echo "exit=$?"; }
run python3 verify_stage1.py
run python3 verify_stage2.py
run python3 verify_stage3.py
run python3 verify_stage4.py
run python3 verify_stage6.py
run python3 -m unittest -v test_scheduler_service
run python3 -m unittest -v test_option_logging
cd contributor-kit && run python3 -m unittest -v test_recorder && cd ..
cd host-harness && run python3 -m unittest -v test_firmware_harness test_bench_recorder && cd ..
