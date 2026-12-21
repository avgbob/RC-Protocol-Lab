#!/bin/sh
# Full regression for the R2 image. Run from p51-v13:  sh consolidated-build-r2/run_regression.sh
# Needs python3 and g++, a DIY-Multiprotocol-TX-Module checkout with 0030585a (P51_MULTI_REPO or sibling).
# Compiled-build fidelity tests also need P51_BOARD (STM32F1/1.3.1) and P51_GCC (xPack 8.3.1-1.4 bin);
# without them those tests are reported as skipped.
set -u
echo "# commit: $(git rev-parse HEAD)  tree clean: $(test -z "$(git status --porcelain)" && echo yes || echo no)"
echo "# python: $(python3 --version 2>&1)  g++: $(g++ --version | head -1)"
echo "# P51_BOARD=${P51_BOARD:-unset}  P51_GCC=${P51_GCC:-unset}"
run() { echo; echo "\$ $*"; "$@"; echo "exit=$?"; }
run python3 tools/test_build_fidelity.py
run python3 verify_stage1.py
run python3 verify_stage2.py
run python3 verify_stage3.py
run python3 verify_stage4.py
run python3 verify_stage6.py
run python3 -m unittest -v test_scheduler_service
run python3 -m unittest -v test_option_logging
cd contributor-kit && run python3 -m unittest -v test_recorder && cd ..
cd host-harness && run python3 -m unittest -v test_firmware_harness test_bench_recorder && cd ..
